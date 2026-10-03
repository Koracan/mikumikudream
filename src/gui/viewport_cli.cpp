#include "gui/viewport_cli.h"

#include "gui/screenshot.h"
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

//   拒绝的那一句只有一处措辞（gui/entries.cpp 的 refuse_entry），这里是它的一个薄壳：入口名、
//   退出码与文本都从那一份来，本文件只负责说清「哪一个参数、为什么」。
ViewportArgs refuse_for(const Entry& entry, const std::string& detail, const std::string& because)
{
    const EntryArgs refused = refuse_entry(entry, detail, because);
    ViewportArgs args;
    args.entry = entry.name;
    args.refused = true;
    args.exit_code = refused.exit_code;
    args.message = refused.message;
    return args;
}

//   后端名的接受集合与判定读的是同一份名单（gui/rhi_names.h 的那一份实现），这里不抄第二遍；
//   这一对函数只是把「它收不收这个名字」与「那一列长什么样」摆出来，好让拒绝文本按新口径渲染。
bool backend_accepted(const std::string& name)
{
    std::string wanted = name;
    for (char& c : wanted) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    for (const std::string& accepted : rhi_names()) {
        if (wanted == accepted) return true;
    }
    return false;
}

std::string accepted_backends_text()
{
    std::string text;
    for (const std::string& accepted : rhi_names()) {
        if (!text.empty()) text += " / ";
        text += accepted;
    }
    return text;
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

void print_backend_notes(const ViewportArgs &args) {
    std::printf("[INFO] gui viewport: requested_backend=%s (%s) %s\n", args.request.name.c_str(),
                args.request.source.c_str(), rhi_environment_report().c_str());
    const std::string env_error = rhi_environment_error(args.request.api);
    if (!env_error.empty()) {
        std::printf("[WARN] %s\n", env_error.c_str());
        std::printf("[WARN] （viewport_dump 不建 RHI，所以这份数据不受影响；"
                    "但上面那条会拦住 viewport_render / 裸窗口的启动。）\n");
    }
}

}  // namespace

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

//   旧形态的用法段：这一族的解析器已经删掉（三个形态都是入口，参数表由 "--help <入口>" 渲染），
//   这段**暂留**是因为整块「用法文本拼接」由整条命令面改造的收尾那一段统一收走；收走之前它仍被 --help 拼出去。
std::string viewport_usage_text() {
    std::string names;
    for (const std::string &name : rhi_names()) {
        if (!names.empty()) names += "|";
        names += name;
    }
    return std::string(
"  --viewport-dump <file.json>   无头数据路径：相机语义参数与 view/projection、每实例的实例变换与矩阵、\n"
"                               顶点数/三角形数、顶点值，以及上传字节的 sha256 指纹\n"
"  --viewport-render             渲染路径：真窗口 + QRhiWidget，initialize() 断言 D3D11 与真 GPU 设备；\n"
"                               不是就点名并以非零码退出\n"
"  --viewport-shot <file.png>    只在 --viewport-render 下：把帧缓冲截图存成 PNG（给眼睛用的，不是验收）\n"
"  --rhi-probe                   无头探针：按 --rhi 建一个不绑窗口的渲染后端并跑同一个后端判定\n"
"  --rhi <name>                  请求的后端（默认 d3d11）。接受：\n"
               ) +
           names +
           std::string(
"\n"
"  --model <pmx>                 模型（视口的几何来自求值器的蒙皮结果）。读一次、放两个实例\n"
"  --motion <vmd>                动作（可选；其中的相机段也当相机来源）\n"
"  --camera <vmd>                相机动作（可选；覆盖 --motion 里的相机段）\n"
"  --frame <n>                   要显示的帧（默认 0）\n"
"  --start <n>                   求值起点（默认 0）\n"
"  --instances <spec>            两个实例的摆放。默认 \n"
               ) +
           std::string(kDefaultInstancesSpec) +
           std::string(
" = 实例 1 沿 x +30\n"
"  --viewport-size WxH           视口像素（默认 1280x800）。它只影响相机矩阵的 aspect\n"
"  --viewport-print-vertices <n> dump 里每个实例打几个顶点（默认 8；0 = 全打）\n"
               );
}

//   argv 的这一段已经由**声明表**按声明收过（没声明的名字在解析期就 rc=2 了，退出码与那句
//   点名问的是同一份映射）。这里做的是剩下的那半：取值合不合法、够不够用、够不够成一份场景。
ViewportArgs viewport_args_from_entry(const Entry& entry, const EntryArgs& parsed) {
    ViewportArgs args;
    args.entry = entry.name;
    args.scene.instances_spec = kDefaultInstancesSpec;
    args.scene.width = kDefaultScreenshotWidth;
    args.scene.height = kDefaultScreenshotHeight;
    if (const char *corrupt = std::getenv("MMDM_VIEWPORT_CORRUPT_VERTEX")) {
        args.scene.corrupt_vertex = corrupt;
    }

    args.dump_path = QString::fromStdString(parsed.value("output"));
    args.shot_path = QString::fromStdString(parsed.value("shot"));
    args.scene.model_path = parsed.value("model");
    args.scene.motion_path = parsed.value("motion");
    args.scene.camera_path = parsed.value("camera");
    //   不给就是那一份默认值（kDefaultInstancesSpec：帮助句、装配与脚本读的是同一个常量）。
    if (!parsed.value("instances").empty()) args.scene.instances_spec = parsed.value("instances");

    long long number = 0;
    for (const char *frame_parameter : {"start", "frame"}) {
        const std::string name = frame_parameter;
        if (parsed.value(name).empty()) continue;
        if (!parse_int_arg(parsed.value(name), &number)) {
            return refuse_for(entry, name + " needs a decimal integer, got '" + parsed.value(name) + "'",
                              "a frame is a whole number");
        }
        if (number < 0) {
            return refuse_for(entry, name + " is " + int_text(number) + ", and frames are never negative",
                              "the frame to evaluate from and the frame to show both start at 0");
        }
        if (name == "start") args.scene.start_frame = static_cast<int>(number);
        else args.scene.frame = static_cast<int>(number);
    }
    if (args.scene.frame < args.scene.start_frame) {
        return refuse_for(entry, "--frame " + int_text(args.scene.frame) + " is before --start " +
                                       int_text(args.scene.start_frame),
                          "the frame to show has to be evaluated first");
    }

    if (!parsed.value("print-vertices").empty()) {
        if (!parse_int_arg(parsed.value("print-vertices"), &number)) {
            return refuse_for(entry,
                              "--print-vertices needs a decimal integer, got '" +
                                  parsed.value("print-vertices") + "'",
                              "how many vertices to write is a whole number");
        }
        if (number < 0) {
            return refuse_for(entry, "--print-vertices is " + int_text(number) + ", and it is never negative",
                              "0 already means all of them");
        }
        args.scene.print_vertices = static_cast<int>(number);
    }

    const std::string size = parsed.value("viewport-size");
    if (!size.empty()) {
        QString why;
        if (!parse_screenshot_size(QString::fromStdString(size), &args.scene.width, &args.scene.height,
                                   &why)) {
            return refuse_for(entry, "--viewport-size " + size + " is not a size: " + why.toStdString(),
                              "write it as width x height, both sides above zero");
        }
    }

    //   后端：判定问 resolve_rhi_request（渲染后端的选择逻辑不归这一段改），**文本**在这里按
    //   新口径渲染：接受集合来自那一份名单，写错的名字点名拒绝，绝不静默退化成默认后端。
    const char *env_rhi = std::getenv("MMDM_RHI_BACKEND");
    const std::string env_name = env_rhi == nullptr ? std::string() : std::string(env_rhi);
    const std::string cli_name = parsed.value("backend");
    const bool cli_given = parsed.has("backend");
    const RhiArgs resolved =
        resolve_rhi_request(cli_name, cli_given, env_name, env_rhi != nullptr);
    if (!resolved.ok) {
        const std::string accepted = accepted_backends_text();
        if (cli_given && !backend_accepted(cli_name)) {
            return refuse_for(entry, "--backend " + cli_name + " is not a render backend this build accepts",
                              "it accepts " + accepted +
                                  ", and a misspelled name is never quietly turned into the default one");
        }
        if (env_rhi != nullptr && !backend_accepted(env_name)) {
            return refuse_for(entry,
                              "$MMDM_RHI_BACKEND " + env_name + " is not a render backend this build accepts",
                              "it accepts " + accepted +
                                  ", and a misspelled name is never quietly turned into the default one");
        }
        return refuse_for(entry, "--backend " + cli_name + " and $MMDM_RHI_BACKEND " + env_name +
                                       " ask for two different backends",
                          "neither source is allowed to win by guessing; give only one of them (" +
                              accepted + ")");
    }
    args.request = resolved.request;
    //   来源那句也按新口径说（它会被打进 [INFO] 那一行：requested_backend=d3d11 (<source>)）。
    if (cli_given) args.request.source = "the --backend parameter";
    if (!cli_given && env_rhi != nullptr) args.request.explicit_request = true;
    return args;
}

int run_viewport_mode(const ViewportArgs &args, int argc, char **argv) {
    if (args.entry == "viewport_dump") {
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

    if (args.entry == "rhi_probe") {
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
            save_framebuffer_png(image, args.shot_path, QString::fromUtf8("the --shot parameter"));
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
                "这两个 vector 本身（上传之后按同一批字节再算一次）⇒ 与 viewport_dump 的 "
                "fingerprint 逐字相同才是「同一份数据」。\n");
    std::fflush(stdout);
    return 0;
}

}  // namespace gui
}  // namespace mmdm
