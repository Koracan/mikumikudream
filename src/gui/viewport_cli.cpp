// 票 14：视口命令行外壳的实现（设计理由见 viewport_cli.h）。
#include "gui/viewport_cli.h"

#include "gui/screenshot.h"   // parse_screenshot_size：WxH 的**唯一**判据（票 28 的实现，不另写一份）
#include "gui/shell.h"
#include "gui/viewport.h"

#include <QtCore/QBuffer>
#include <QtCore/QByteArray>
#include <QtCore/QCoreApplication>
#include <QtCore/QEventLoop>
#include <QtCore/QCryptographicHash>
#include <QtCore/QDir>
#include <QtCore/QElapsedTimer>
#include <QtCore/QFile>
#include <QtCore/QFileInfo>
#include <QtCore/QSaveFile>
#include <QtCore/QSet>
#include <QtCore/QSize>
#include <QtCore/QThread>
#include <QtGui/QColor>
#include <QtGui/QGuiApplication>
#include <QtGui/QImage>
#include <QtWidgets/QApplication>

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

constexpr int kRenderWaitMillis = 15000;   // initialize()+两帧的上限（真窗口下实测是毫秒级）
constexpr int kRenderFrames = 2;           // 至少画两帧：第一帧建资源、第二帧证明稳态

bool parse_int_arg(const std::string &text, long long *out) {
    if (text.empty()) return false;
    char *end = nullptr;
    const long long value = std::strtoll(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0') return false;
    *out = value;
    return true;
}

std::string int_text(long long value) { return std::to_string(value); }

bool write_text_file(const QString &path, const std::string &text, std::string *error) {
    const QString absolute = QFileInfo(path).absoluteFilePath();
    std::ofstream out(absolute.toStdString(), std::ios::binary | std::ios::trunc);
    if (!out) {
        *error = "[FAIL] viewport: 打不开输出文件 '" + absolute.toStdString() + "'（写不进去）";
        return false;
    }
    out.write(text.data(), static_cast<std::streamsize>(text.size()));
    out.flush();
    if (!out) {
        *error = "[FAIL] viewport: 写 '" + absolute.toStdString() + "' 失败（可能盘满 / 只读）";
        return false;
    }
    return true;
}


void print_scene_log(const ViewportScene &scene) {
    for (const std::string &line : scene.log) {
        std::printf("%s\n", line.c_str());
    }
}

// 数据路径的统一收口：建 scene、打日志、失败点名。成功返回 true。
bool prepare_scene(const ViewportArgs &args, ViewportScene *scene) {
    *scene = build_viewport_scene(args.scene);
    print_scene_log(*scene);
    if (!scene->ok) {
        std::fprintf(stderr, "%s\n", scene->error.c_str());
        std::fprintf(stderr, "[FAIL] gui viewport: 数据路径建不起来（上面点名了原因）\n");
        std::fflush(stderr);
        return false;
    }
    return true;
}

std::string scene_summary(const ViewportScene &scene) {
    std::size_t vertices = 0;
    std::size_t triangles = 0;
    for (const ViewportInstanceData &data : scene.instances) {
        vertices += data.vertex_count;
        triangles += data.triangle_count;
    }
    return "frame=" + int_text(scene.frame) + " camera_source=" + scene.camera_source +
           " instances=" + int_text(static_cast<long long>(scene.instances.size())) +
           " vertices=" + int_text(static_cast<long long>(vertices)) +
           " triangles=" + int_text(static_cast<long long>(triangles)) +
           " fingerprint=" + scene.fingerprint;
}

// 数据路径里那些**环境变量**的如实回显：dump 不建 RHI，所以这些不改变退出码，但必须说出来
// （"我没被带偏"这句话要有字据）。
void print_backend_notes(const ViewportArgs &args) {
    std::printf("[INFO] gui viewport: requested_backend=%s (%s) %s\n", args.request.name.c_str(),
                args.request.source.c_str(), rhi_environment_report().c_str());
    const std::string env_error = rhi_environment_error(args.request.api);
    if (!env_error.empty()) {
        std::printf("[WARN] %s\n", env_error.c_str());
        std::printf("[WARN] （--viewport-dump 不建 RHI，所以这份数据不受影响；"
                    "但上面那条会拦住 --viewport-render/裸窗口的启动。）\n");
    }
}

}  // namespace

// 票 18：上面那个函数现在是**导出**的（票 14 的 --viewport-shot 与票 18 的 --gizmo-shot 共用它）。
// PNG 落盘（与票 28 的截图**同一条纪律**：先编到内存、QSaveFile 原子落盘、从盘上读回来算 sha256/
// 颜色数，失败要么响亮要么什么都不留）。这不是 --screenshot：这里存的是 **QRhiWidget 的
// grabFramebuffer()**，也就是 D3D11 真的画出来的那张图（窗口 grab() 拿不到 RHI 纹理的内容）。
FramebufferShot save_framebuffer_png(const QImage &image, const QString &path,
                                          const QString &flag) {
    FramebufferShot outcome;
    if (path.isEmpty()) {
        outcome.failure = QString::fromUtf8("[FAIL] ") + flag + QString::fromUtf8(" 没有给输出路径");
        return outcome;
    }
    if (image.isNull() || image.width() <= 0 || image.height() <= 0) {
        outcome.failure = QString::fromUtf8(
            "[FAIL] ") + flag + QString::fromUtf8("：grabFramebuffer() 给的是空图（RHI 没把视口画出来？）");
        return outcome;
    }
    const QImage converted = image.convertToFormat(QImage::Format_ARGB32);
    QByteArray bytes;
    QBuffer buffer(&bytes);
    if (!buffer.open(QIODevice::WriteOnly) || !converted.save(&buffer, "PNG")) {
        outcome.failure = QString::fromUtf8("[FAIL] ") + flag + QString::fromUtf8("：PNG 编码失败");
        return outcome;
    }
    buffer.close();

    const QString absolute = QFileInfo(path).absoluteFilePath();
    const QString display = QDir::toNativeSeparators(absolute);
    QSaveFile file(absolute);
    if (!file.open(QIODevice::WriteOnly)) {
        outcome.failure = QString::fromUtf8("[FAIL] ") + flag + QString::fromUtf8("：写不进去 %1（%2）")
                              .arg(display, file.errorString());
        return outcome;
    }
    if (file.write(bytes) != static_cast<qint64>(bytes.size()) || !file.commit()) {
        file.cancelWriting();
        outcome.failure = QString::fromUtf8("[FAIL] ") + flag + QString::fromUtf8("：写不进去 %1（%2；半成品已丢弃）")
                              .arg(display, file.errorString());
        return outcome;
    }

    QFile readback(absolute);
    if (!readback.open(QIODevice::ReadOnly)) {
        QFile::remove(absolute);
        outcome.failure = QString::fromUtf8("[FAIL] ") + flag + QString::fromUtf8("：产物读不回来 %1（%2）")
                              .arg(display, readback.errorString());
        return outcome;
    }
    const QByteArray on_disk = readback.readAll();
    readback.close();
    if (on_disk.size() != bytes.size()) {
        QFile::remove(absolute);
        outcome.failure = QString::fromUtf8("[FAIL] ") + flag + QString::fromUtf8("：产物不完整 %1").arg(display);
        return outcome;
    }
    QSet<QRgb> seen;
    for (int y = 0; y < converted.height(); ++y) {
        const QRgb *row = reinterpret_cast<const QRgb *>(converted.constScanLine(y));
        for (int x = 0; x < converted.width(); ++x) seen.insert(row[x]);
    }
    const QByteArray sha256 = QCryptographicHash::hash(on_disk, QCryptographicHash::Sha256).toHex();
    outcome.ok = true;
    outcome.line = QString::fromUtf8(
                       "[OK] gui viewport shot: path=%1 size=%2x%3 bytes=%4 sha256=%5 colors=%6 "
                       "nonblank=%7 platform=%8")
                       .arg(display)
                       .arg(converted.width())
                       .arg(converted.height())
                       .arg(static_cast<qulonglong>(on_disk.size()))
                       .arg(QString::fromUtf8(sha256))
                       .arg(seen.size())
                       .arg(seen.size() > 1 ? QString::fromUtf8("true") : QString::fromUtf8("false"))
                       .arg(QGuiApplication::platformName());
    return outcome;
}

std::string viewport_usage_text() {
    std::string names;
    for (const std::string &name : rhi_names()) {
        if (!names.empty()) names += "|";
        names += name;
    }
    return std::string(
               "  --viewport-dump <file.json>   票 14 的**数据路径**出口（无头、不建窗口）：相机语义参数与\n"
               "                                view/projection、每实例的实例变换与矩阵、顶点数/三角形数、\n"
               "                                顶点值、以及**上传字节的 sha256 指纹**——渲染路径上传的就是这一份\n"
               "  --viewport-render             票 14 的**渲染路径**：真窗口 + QRhiWidget，initialize() 断言\n"
               "                                D3D11 + 真 GPU 设备；不是就点名并以非零码退出\n"
               "  --viewport-shot <file.png>    只在 --viewport-render 下：把 grabFramebuffer()（D3D11 画出来的\n"
               "                                那张图）存成 PNG。★给眼睛用的，不是验收\n"
               "  --rhi-probe                   无头探针：按 --rhi 建一个不绑窗口的 QRhi 并跑**同一个**后端判定\n"
               "                                （offscreen 下 QRhiWidget 拿不到 RHI，反证走这条）\n"
               "  --rhi <name>                  请求的后端（默认 d3d11；也可用 $MMDM_RHI_BACKEND，测试/反证用）。\n"
               "                                接受：") +
           names +
           std::string(
               "\n"
               "  --model <pmx>                 模型（视口的几何来自求值器的蒙皮结果）。读一次、放**两个**实例\n"
               "  --motion <vmd>                动作（可选；其中的相机段也当相机来源）\n"
               "  --camera <vmd>                相机动作（可选；覆盖 --motion 里的相机段）\n"
               "  --frame <n>                   要显示的帧（默认 0）\n"
               "  --start <n>                   求值起点（默认 0；与 dump_bones 的 --start 同义）\n"
               "  --instances <spec>            两个实例的摆放（instance_transform_parse 的语法）。默认 ") +
           std::string(kDefaultInstancesSpec) +
           std::string(
               " = 实例 1 沿 x +30\n"
               "  --viewport-size WxH           视口像素（默认 1280x800）。它只影响相机矩阵的 aspect\n"
               "  --viewport-print-vertices <n> dump 里每个实例打几个顶点（默认 8；0 = 全打）\n"
               "  $MMDM_VIEWPORT_CORRUPT_VERTEX=<实例号>:<顶点号>:<dx>,<dy>,<dz>\n"
               "                                测试注入：把那个**蒙皮**顶点挪一下（票 14 的反证②），\n"
               "                                语法写错会点名报错\n");
}

ViewportArgs parse_viewport_args(int argc, char **argv) {
    ViewportArgs args;
    args.scene.instances_spec = kDefaultInstancesSpec;
    args.scene.width = 1280;
    args.scene.height = 800;
    if (const char *corrupt = std::getenv("MMDM_VIEWPORT_CORRUPT_VERTEX")) {
        args.scene.corrupt_vertex = corrupt;
    }

    bool has_dump = false;
    bool has_render = false;
    bool has_probe = false;
    for (int i = 1; i < argc; ++i) {
        const std::string arg(argv[i]);
        if (arg == "--viewport-dump") has_dump = true;
        if (arg == "--viewport-render") has_render = true;
        if (arg == "--rhi-probe") has_probe = true;
    }
    if (!has_dump && !has_render && !has_probe) return args;   // 完全不管命令行（既有形状不变）
    args.requested = true;

    bool cli_rhi_given = false;
    std::string cli_rhi;
    for (int i = 1; i < argc; ++i) {
        const std::string arg(argv[i]);
        const auto value = [&](const char *what, std::string *out) -> bool {
            if (i + 1 >= argc) {
                args.error = true;
                args.message = std::string("[FAIL] ") + what + " 需要一个值（" + arg + " 后面什么都没有）";
                return false;
            }
            *out = argv[++i];
            return true;
        };
        std::string text;
        if (arg == "--viewport-dump") {
            if (!args.dump_path.isEmpty()) {
                args.error = true;
                args.message = "[FAIL] --viewport-dump 给了两次（只认一个输出路径）";
                return args;
            }
            if (!value("--viewport-dump", &text)) return args;
            args.dump_path = QString::fromLocal8Bit(text.c_str());
            continue;
        }
        if (arg == "--viewport-render") {
            if (args.mode != ViewportMode::None) {
                args.error = true;
                args.message = "[FAIL] --viewport-render 与别的视口模式不能同时用（一次只做一个）";
                return args;
            }
            args.mode = ViewportMode::Render;
            continue;
        }
        if (arg == "--rhi-probe") {
            
            if (args.mode == ViewportMode::Render || !args.dump_path.isEmpty()) {
                args.error = true;
                args.message = "[FAIL] --rhi-probe 与别的视口模式不能同时用（一次只做一个）";
                return args;
            }
            args.mode = ViewportMode::RhiProbe;
            continue;
        }
        if (arg == "--viewport-shot") {
            if (!value("--viewport-shot", &text)) return args;
            args.shot_path = QString::fromLocal8Bit(text.c_str());
            continue;
        }
        if (arg == "--model") {
            if (!value("--model", &args.scene.model_path)) return args;
            continue;
        }
        if (arg == "--motion") {
            if (!value("--motion", &args.scene.motion_path)) return args;
            continue;
        }
        if (arg == "--camera") {
            if (!value("--camera", &args.scene.camera_path)) return args;
            continue;
        }
        if (arg == "--instances") {
            if (!value("--instances", &args.scene.instances_spec)) return args;
            continue;
        }
        if (arg == "--rhi") {
            if (!value("--rhi", &cli_rhi)) return args;
            cli_rhi_given = true;
            continue;
        }
        if (arg == "--frame" || arg == "--start" || arg == "--viewport-print-vertices") {
            if (!value(arg.c_str(), &text)) return args;
            long long number = 0;
            if (!parse_int_arg(text, &number)) {
                args.error = true;
                args.message = "[FAIL] " + arg + " 需要一个十进制整数，拿到 '" + text + "'";
                return args;
            }
            if (arg == "--frame") args.scene.frame = static_cast<int>(number);
            if (arg == "--start") args.scene.start_frame = static_cast<int>(number);
            if (arg == "--viewport-print-vertices") {
                if (number < 0) {
                    args.error = true;
                    args.message = "[FAIL] --viewport-print-vertices 必须 >= 0（0 = 全打）";
                    return args;
                }
                args.scene.print_vertices = static_cast<int>(number);
            }
            continue;
        }
        if (arg == "--viewport-size") {
            if (!value("--viewport-size", &text)) return args;
            QString why;
            int width = 0;
            int height = 0;
            if (!parse_screenshot_size(QString::fromLocal8Bit(text.c_str()), &width, &height, &why)) {
                args.error = true;
                args.message = "[FAIL] --viewport-size：" + why.toStdString();
                return args;
            }
            args.scene.width = width;
            args.scene.height = height;
            continue;
        }
        if (arg == "--help" || arg == "-h") {
            args.help = true;
            continue;
        }
        if (arg == "--version" || arg == "-v" || arg == "--self-test" || arg == "--smoke-test" ||
            arg == "--python" || arg == "--screenshot" || arg == "--screenshot-size") {
            args.error = true;
            args.exit_code = 1;
            args.message = "[FAIL] " + arg +
                           " 不能与视口模式同时用（视口模式只认 --viewport-dump / --viewport-render / "
                           "--rhi-probe 与它们的数据参数；各模式见 --help）";
            return args;
        }
        args.error = true;
        args.exit_code = 2;
        args.message = "[FAIL] 未知参数：" + arg;
        return args;
    }

    if (args.help) return args;
    if (args.mode == ViewportMode::None) {
        // --viewport-dump 可以**单独**当模式（无头数据路径），也可以与 --viewport-render 合用
        // （渲染路径把**它上传的那一份**也写成 JSON ⇒ 两条路的指纹可以直接比）。
        if (!args.dump_path.isEmpty()) {
            args.mode = ViewportMode::Dump;
        } else {
            args.error = true;
            args.message = "[FAIL] 视口模式参数不完整：--viewport-dump <file> / --viewport-render / --rhi-probe 三选一";
            return args;
        }
    }
    if (!args.shot_path.isEmpty() && args.mode != ViewportMode::Render) {
        args.error = true;
        args.exit_code = 1;
        args.message = "[FAIL] --viewport-shot 只在 --viewport-render 下有意义"
                       "（--viewport-dump 只写 JSON、--rhi-probe 连窗口都没有）";
        return args;
    }
    if (args.mode != ViewportMode::RhiProbe && args.scene.model_path.empty()) {
        args.error = true;
        args.exit_code = 1;
        args.message = "[FAIL] 视口需要 --model <pmx>：几何来自求值器自己的蒙皮结果，没有模型就没有几何";
        return args;
    }
    if (args.scene.start_frame < 0 || args.scene.frame < 0) {
        args.error = true;
        args.exit_code = 1;
        args.message = "[FAIL] --start/--frame 不许是负数";
        return args;
    }
    if (args.scene.frame < args.scene.start_frame) {
        args.error = true;
        args.exit_code = 1;
        args.message = "[FAIL] --frame (" + int_text(args.scene.frame) + ") 早于 --start (" +
                       int_text(args.scene.start_frame) + ")";
        return args;
    }

    const char *env_rhi = std::getenv("MMDM_RHI_BACKEND");
    const std::string env_name = env_rhi == nullptr ? std::string() : std::string(env_rhi);
    const RhiArgs resolved =
        resolve_rhi_request(cli_rhi, cli_rhi_given, env_name, env_rhi != nullptr);
    if (!resolved.ok) {
        args.error = true;
        args.exit_code = 2;
        args.message = resolved.error;
        return args;
    }
    args.request = resolved.request;
    if (!cli_rhi_given && env_rhi != nullptr) args.request.explicit_request = true;
    return args;
}

int run_viewport_mode(const ViewportArgs &args, int argc, char **argv) {
    if (args.mode == ViewportMode::Dump) {
        // 数据路径**不需要** QApplication：不建窗口、不建 RHI，纯求值 + JSON（无头友好）。
        ViewportScene scene;
        if (!prepare_scene(args, &scene)) return 1;
        const std::string json = viewport_scene_json(scene, args.scene);
        std::string error;
        if (!write_text_file(args.dump_path, json, &error)) {
            std::fprintf(stderr, "%s\n", error.c_str());
            return 1;
        }
        print_backend_notes(args);
        std::printf("[OK] gui viewport dump: path=%s %s bytes=%zu\n",
                    QDir::toNativeSeparators(QFileInfo(args.dump_path).absoluteFilePath())
                        .toStdString()
                        .c_str(),
                    scene_summary(scene).c_str(), json.size());
        std::fflush(stdout);
        return 0;
    }

    if (args.mode == ViewportMode::RhiProbe) {
        // 探针要一个 QApplication（平台插件/线程相关的东西在 Qt 里是懒建的）；offscreen 也能跑，
        // 因为它**不**建窗口、不碰顶层窗口的 RHI。
        QApplication app(argc, argv);
        std::printf("[INFO] gui rhi probe: requested=%s (%s) %s\n", args.request.name.c_str(),
                    args.request.source.c_str(), rhi_environment_report().c_str());
        const RhiProbeResult probe = probe_rhi(args.request);
        if (!probe.ok) {
            std::fprintf(stderr, "%s", probe.failure.c_str());
            if (!probe.failure.empty() && probe.failure.back() != '\n') std::fprintf(stderr, "\n");
            std::fprintf(stderr,
                         "[FAIL] gui rhi probe: 请求的后端 '%s' 没有通过判定（见上面逐条点名）\n",
                         args.request.name.c_str());
            std::fflush(stderr);
            return 1;
        }
        std::printf("%s\n", probe.line.c_str());
        std::fflush(stdout);
        return 0;
    }

    // ---- --viewport-render：真窗口 + QRhiWidget（断言在 initialize() 里）----
    QApplication app(argc, argv);
    ViewportScene scene;
    if (!prepare_scene(args, &scene)) return 1;
    print_backend_notes(args);

    MainWindow window;
    Viewport *viewport = window.viewport();
    if (viewport == nullptr) {
        std::fprintf(stderr,
                     "[FAIL] gui viewport render: 主窗口里找不到 objectName=mmdm_viewport 的视口控件\n");
        return 1;
    }
    viewport->set_rhi_policy(args.request, /*enforce=*/true);
    viewport->set_scene(scene);
    window.resize(args.scene.width, args.scene.height);
    window.show();

    QElapsedTimer timer;
    timer.start();
    int submitted = 0;
    QObject::connect(viewport, &QRhiWidget::frameSubmitted, viewport, [&submitted] { submitted++; });
    while (timer.elapsed() < kRenderWaitMillis) {
        app.processEvents(QEventLoop::AllEvents, 50);
        if (viewport->report().attempted && viewport->report().frames >= kRenderFrames) break;
        viewport->update();   // 主动要下一帧（真窗口下 WM_PAINT 不是必然来的）
        QThread::msleep(5);
    }

    const Viewport::Report &report = viewport->report();
    if (!report.ok) {
        // 超时 = initialize() 一次都没被调用。最像的原因就是**顶层窗口根本没有 RHI**
        // （QRhiWidget::paintEvent 在 ensureRhi() 拿不到 rhi() 时直接 renderFailed() 返回，
        // 连我们的钩子都不进）—— 点名它，并把环境回显带上。
        const std::string failure =
            (report.attempted || !report.failure.empty())
                ? report.failure
                : std::string("[FAIL] gui viewport render: initialize() 到超时都没被调用 —— 平台 ") +
                      QGuiApplication::platformName().toStdString() +
                      " 的顶层窗口根本没有 RHI（offscreen 平台插件没有 RhiBasedRendering 能力就是这种："
                      "QRhiWidget 在 ensureRhi() 拿不到 rhi() 时直接失败返回，我们的钩子一次都没进）。"
                      "请求后端 " +
                      args.request.name + "（来源 " + args.request.source + "）。 " +
                      rhi_environment_report();
        std::fprintf(stderr, "%s", failure.c_str());
        if (!failure.empty() && failure.back() != '\n') std::fprintf(stderr, "\n");
        std::fprintf(stderr,
                     "[FAIL] gui viewport render: 后端断言没过 ⇒ 视口**一个像素都没画**（rc=1；"
                     "请求 %s，来源 %s）\n",
                     args.request.name.c_str(), args.request.source.c_str());
        std::fflush(stderr);
        return 1;
    }

    std::printf("%s\n", report.line.c_str());

    if (!args.dump_path.isEmpty()) {
        const std::string json = viewport_scene_json(scene, args.scene);
        std::string error;
        if (!write_text_file(args.dump_path, json, &error)) {
            std::fprintf(stderr, "%s\n", error.c_str());
            return 1;
        }
        std::printf("[INFO] gui viewport render: 同一份数据也写到了 %s（bytes=%zu）\n",
                    QDir::toNativeSeparators(QFileInfo(args.dump_path).absoluteFilePath())
                        .toStdString()
                        .c_str(),
                    json.size());
    }

    if (!args.shot_path.isEmpty()) {
        const QImage image = viewport->grabFramebuffer();
        const FramebufferShot shot =
            save_framebuffer_png(image, args.shot_path, QString::fromUtf8("--viewport-shot"));
        if (!shot.ok) {
            std::fprintf(stderr, "%s\n", shot.failure.toStdString().c_str());
            std::fprintf(stderr, "[FAIL] gui viewport render: 截图失败（渲染本身是好的，见上一行）\n");
            return 1;
        }
        std::printf("%s\n", shot.line.toStdString().c_str());
    }

    std::printf("[OK] gui viewport render: platform=%s size=%dx%d backend=%s frames=%d submitted=%d "
                "uploaded_fingerprint=%s viewport_pixels=%dx%d aspect=%s\n",
                QGuiApplication::platformName().toStdString().c_str(), window.width(), window.height(),
                args.request.name.c_str(), report.frames, submitted, report.fingerprint.c_str(),
                viewport->width(), viewport->height(),
                std::to_string(static_cast<double>(viewport->width()) /
                               std::max(1, viewport->height()))
                    .c_str());
    std::printf("[INFO] gui viewport render: 上传指纹来自 ViewportScene::instances[i].vertices/indices "
                "这两个 vector 本身（上传之后按同一批字节再算一次）⇒ 与 --viewport-dump 的 "
                "fingerprint 逐字相同才是「同一份数据」。\n");
    std::fflush(stdout);
    return 0;
}

}  // namespace gui
}  // namespace mmdm
