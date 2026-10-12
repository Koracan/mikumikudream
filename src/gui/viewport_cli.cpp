#include "gui/viewport_cli.h"

#include "core/sha256.h"
#include "gui/screenshot.h"
#include "gui/shell.h"
#include "gui/viewport.h"

#include <QtCore/QBuffer>
#include <QtCore/QByteArray>
#include <QtCore/QCoreApplication>
#include <QtCore/QEventLoop>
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
        *error = "[FAIL] viewport: cannot open the output file '" + absolute.toStdString() + "' (cannot write into it)";
        return false;
    }
    out.write(text.data(), static_cast<std::streamsize>(text.size()));
    out.flush();
    if (!out) {
        *error = "[FAIL] viewport: writing '" + absolute.toStdString() + "' failed (disk full / read-only?)";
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
        std::fprintf(stderr, "[FAIL] gui viewport: the data path cannot be built (the reason is named above)\n");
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
        std::printf("[WARN] (viewport_dump builds no RHI, so this data is unaffected;"
                    " but the one above stops viewport_render / the bare window from starting.)\n");
    }
}

}  // namespace

FramebufferShot save_framebuffer_png(const QImage &image, const QString &path,
                                          const QString &flag) {
    FramebufferShot outcome;
    if (path.isEmpty()) {
        outcome.failure = QString::fromUtf8("[FAIL] ") + flag + QString::fromUtf8(" no output path given");
        return outcome;
    }
    if (image.isNull() || image.width() <= 0 || image.height() <= 0) {
        outcome.failure = QString::fromUtf8(
            "[FAIL] ") + flag + QString::fromUtf8(": grabFramebuffer() returned an empty image (the RHI did not draw the viewport?)");
        return outcome;
    }
    const QImage converted = image.convertToFormat(QImage::Format_ARGB32);
    QByteArray bytes;
    QBuffer buffer(&bytes);
    if (!buffer.open(QIODevice::WriteOnly) || !converted.save(&buffer, "PNG")) {
        outcome.failure = QString::fromUtf8("[FAIL] ") + flag + QString::fromUtf8(": PNG encoding failed");
        return outcome;
    }
    buffer.close();

    const QString absolute = QFileInfo(path).absoluteFilePath();
    const QString display = QDir::toNativeSeparators(absolute);
    QSaveFile file(absolute);
    if (!file.open(QIODevice::WriteOnly)) {
        outcome.failure = QString::fromUtf8("[FAIL] ") + flag + QString::fromUtf8(": cannot write %1 (%2)")
                              .arg(display, file.errorString());
        return outcome;
    }
    if (file.write(bytes) != static_cast<qint64>(bytes.size()) || !file.commit()) {
        file.cancelWriting();
        outcome.failure = QString::fromUtf8("[FAIL] ") + flag + QString::fromUtf8(": cannot write %1 (%2; the half product has been discarded)")
                              .arg(display, file.errorString());
        return outcome;
    }

    QFile readback(absolute);
    if (!readback.open(QIODevice::ReadOnly)) {
        QFile::remove(absolute);
        outcome.failure = QString::fromUtf8("[FAIL] ") + flag + QString::fromUtf8(": the product cannot be read back %1 (%2)")
                              .arg(display, readback.errorString());
        return outcome;
    }
    const QByteArray on_disk = readback.readAll();
    readback.close();
    if (on_disk.size() != bytes.size()) {
        QFile::remove(absolute);
        outcome.failure = QString::fromUtf8("[FAIL] ") + flag + QString::fromUtf8(": the product is incomplete %1").arg(display);
        return outcome;
    }
    QSet<QRgb> seen;
    for (int y = 0; y < converted.height(); ++y) {
        const QRgb *row = reinterpret_cast<const QRgb *>(converted.constScanLine(y));
        for (int x = 0; x < converted.width(); ++x) seen.insert(row[x]);
    }
    Sha256 hasher;
    if (!on_disk.isEmpty()) hasher.update(on_disk.constData(), static_cast<std::size_t>(on_disk.size()));
    const QByteArray sha256 = QByteArray::fromStdString(hasher.hex_digest());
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
    //   「这个入口没有模型就装不出场景」是**这个入口自己的事实**，所以它在这里点名拒绝，而不
    //   是靠共享声明里那个所有族共用的 required bool（那句话说的是名字与含义，不是「这个入口
    //   能不能没有它」）。视口这几条路都在装配之前，所以这是「什么都没做」那一档。
    //   只判**声明了 --model 的那两条入口**：后端探针不声明它，也就不存在「缺了它」这件事
    //   （这一段不靠入口名做判断 —— 读的是那张声明表）。
    bool declares_model = false;
    for (const EntryParam &param : entry.params) {
        if (param.name == "model") declares_model = true;
    }
    if (declares_model && parsed.value("model").empty()) {
        return refuse_for(entry, "requires --model <file.pmx>",
                          "the geometry it reports is the evaluator's own skinning result, and with no"
                              " model there is nothing to assemble");
    }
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
                         "[FAIL] gui rhi probe: the requested backend '%s' did not pass the verdict (see the ones named above, one by one)\n",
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
                     "[FAIL] gui viewport render: no viewport widget with objectName=mmdm_viewport in the main window\n");
        return 1;
    }
    viewport->set_rhi_policy(args.request, /*enforce=*/true);
    viewport->set_scene(scene);
    window.resize(args.scene.width, args.scene.height);
    window.show();

    //   「RHI 永远不会来」的**前置判断**（rhi_can_arrive）：平台集成自报没有 RhiBasedRendering
    //   能力时，QRhiWidget 的 ensureRhi() 那一关就退回来，Viewport::initialize() 一次都不会跑
    //   —— 下面那笔预算等的是一件**不会发生**的事，所以不进循环，直接落到下面那一段判否上。
    //   **kRenderWaitMillis 一个字没动**：自报有能力的平台上一分不少地照等（那是给慢机器留的
    //   余量，是产品行为）；判否的措辞 / rc=1 / 不留产物全部由下面那一段照旧负责。
    int submitted = 0;
    QObject::connect(viewport, &QRhiWidget::frameSubmitted, viewport, [&submitted] { submitted++; });
    if (rhi_can_arrive()) {
        QElapsedTimer timer;
        timer.start();
        while (timer.elapsed() < kRenderWaitMillis) {
            app.processEvents(QEventLoop::AllEvents, 50);
            if (viewport->report().attempted && viewport->report().frames >= kRenderFrames) break;
            viewport->update();   // 主动要下一帧（真窗口下 WM_PAINT 不是必然来的）
            QThread::msleep(5);
        }
    }

    const Viewport::Report &report = viewport->report();
    if (!report.ok) {
        const std::string failure =
            (report.attempted || !report.failure.empty())
                ? report.failure
                : std::string("[FAIL] gui viewport render: initialize() was never called before the timeout - the top-level window of platform ") +
                      QGuiApplication::platformName().toStdString() +
                      " has no RHI at all (that is what an offscreen platform plugin without the RhiBasedRendering capability looks like:"
                      " QRhiWidget fails and returns as soon as ensureRhi() gets no rhi(), and our hook never ran once)."
                      " requested backend " +
                      args.request.name + " (source " + args.request.source + "). " +
                      rhi_environment_report();
        std::fprintf(stderr, "%s", failure.c_str());
        if (!failure.empty() && failure.back() != '\n') std::fprintf(stderr, "\n");
        std::fprintf(stderr,
                     "[FAIL] gui viewport render: the backend assertion did not hold => the viewport drew NOT ONE PIXEL (rc=1;"
                     " requested %s, source %s)\n",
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
        std::printf("[INFO] gui viewport render: the same data was also written to %s (bytes=%zu)\n",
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
            std::fprintf(stderr, "[FAIL] gui viewport render: the screenshot failed (the rendering itself is fine, see the previous line)\n");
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
    std::printf("[INFO] gui viewport render: the upload fingerprint is the IDENTITY of that batch (frame / start frame /"
    " preview / session sequence / edit version / counts) - it answers 'is this the batch that was just handed over', and"
    " computing it feeds NOT ONE byte to sha256. 'Are these bytes byte-for-byte the same' is another question: it has to be"
    " NAMED (the probe's per-op reading, the appearance command's batch sha256, --viewport-dump's batch_sha256).\n");
    std::fflush(stdout);
    return 0;
}

}  // namespace gui
}  // namespace mmdm
