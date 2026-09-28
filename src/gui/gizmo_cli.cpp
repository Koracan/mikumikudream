// 票 16：命令行外壳的实现（设计与两个模式的判据写在 gizmo_cli.h）。
#include "gui/gizmo_cli.h"

#include "gui/screenshot.h"   // parse_screenshot_size：WxH 的唯一判据（票 28 的实现，不另写一份）
#include "gui/shell.h"
#include "gui/viewport.h"
#include "io/json_writer.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QEventLoop>
#include <QtWidgets/QApplication>

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

bool parse_int_arg(const std::string &text, long long *out) {
    if (text.empty()) return false;
    char *end = nullptr;
    const long long value = std::strtoll(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0') return false;
    *out = value;
    return true;
}

bool parse_float_arg(const std::string &text, float *out) {
    if (text.empty()) return false;
    char *end = nullptr;
    const float value = std::strtof(text.c_str(), &end);
    if (end == nullptr || *end != '\0') return false;
    *out = value;
    return true;
}

bool write_text_file(const QString &path, const std::string &text, std::string *error) {
    std::ofstream out(path.toStdString(), std::ios::binary | std::ios::trunc);
    if (!out) {
        *error = "[FAIL] gizmo: 打不开输出文件 '" + path.toStdString() + "'（写不进去）";
        return false;
    }
    out.write(text.data(), static_cast<std::streamsize>(text.size()));
    out.flush();
    if (!out) {
        *error = "[FAIL] gizmo: 写 '" + path.toStdString() + "' 失败（可能盘满 / 只读）";
        return false;
    }
    return true;
}

// 一行 op 结果。tag 由调用方给（[OK] gizmo probe widget / [OK] gizmo probe twin）——
// 探针的两串结果因此是**同形**的，测试用同一个正则就能把两边都抽出来。
std::string op_result_line(int index, const GizmoOpResult &result, const std::string &tag) {
    if (!result.ok) {
        return tag + "op " + std::to_string(index) + " " + result.kind + ": " + result.error;
    }
    const std::string pick_text =
        (result.picked && !result.source.empty())
            ? ("bone #" + std::to_string(result.bone) + " '" + result.bone_name + "' via " + result.source +
               " t=" + json::number(result.t))
            : (result.bone >= 0 ? ("bone #" + std::to_string(result.bone) + " '" + result.bone_name + "'")
                                : std::string("未命中"));
    std::string line = tag + "op " + std::to_string(index) + " " + result.kind + ": " + pick_text;
    if (!result.transform_sha256.empty()) {
        line += " transform_sha256=" + result.transform_sha256;
    }
    if (result.edit.attempted) {
        line += " edit[operator=" + result.edit.operator_name +
                " found=" + (result.edit.operator_found ? "1" : "0") +
                " status=" + result.edit.status +
                " wrote_edit=" + (result.edit.wrote_edit ? "1" : "0") + "]";
    }
    return line;
}

// 两个 op 结果"必须是同一个结果"的那些字段（票面第 5 条：给定同样的射线与变换，两条路给出相同结果）。
struct Comparison {
    bool same = false;
    std::string difference;
};

Comparison compare_op_results(const GizmoOpResult &left, const GizmoOpResult &right) {
    Comparison comparison;
    const auto differ = [&](const std::string &field, const std::string &a, const std::string &b) {
        comparison.difference = field + "：控件=" + a + " 无头=" + b;
        return comparison;
    };
    if (left.kind != right.kind) return differ("kind", left.kind, right.kind);
    if (left.ok != right.ok) return differ("ok", left.ok ? "1" : "0", right.ok ? "1" : "0");
    if (left.picked != right.picked) return differ("picked", left.picked ? "1" : "0", right.picked ? "1" : "0");
    if (left.bone != right.bone)
        return differ("bone", std::to_string(left.bone), std::to_string(right.bone));
    if (left.source != right.source) return differ("source", left.source, right.source);
    if (left.t != right.t) return differ("t", json::number(left.t), json::number(right.t));
    if (left.transform_sha256 != right.transform_sha256)
        return differ("transform_sha256", left.transform_sha256, right.transform_sha256);
    if (left.edit.status != right.edit.status)
        return differ("edit.status", left.edit.status, right.edit.status);
    if (left.edit.operator_found != right.edit.operator_found)
        return differ("edit.operator_found", left.edit.operator_found ? "1" : "0",
                      right.edit.operator_found ? "1" : "0");
    if (left.edit.wrote_edit != right.edit.wrote_edit)
        return differ("edit.wrote_edit", left.edit.wrote_edit ? "1" : "0",
                      right.edit.wrote_edit ? "1" : "0");
    if (left.edit.before_sha256 != right.edit.before_sha256)
        return differ("edit.before_sha256", left.edit.before_sha256, right.edit.before_sha256);
    if (left.edit.after_sha256 != right.edit.after_sha256)
        return differ("edit.after_sha256", left.edit.after_sha256, right.edit.after_sha256);
    comparison.same = true;
    return comparison;
}

void settle_layout(QApplication &app, QWidget &window) {
    QSize previous;
    for (int round = 0; round < 8; round++) {
        app.processEvents(QEventLoop::AllEvents);
        const QSize current = window.size();
        if (current == previous && !current.isEmpty()) return;
        previous = current;
    }
}

}  // namespace

std::string gizmo_usage_text() {
    return std::string(
               "  --gizmo-dump <file.json>   票 16 的选择/操作器**数据路径**（无头）：\n"
               "                             把 --gizmo-op 里的脚本逐条跑一遍，报「命中了哪根骨、\n"
               "                             走的是哪个判据（bone/bounds）、拖拽输出变换的指纹、\n"
               "                             写回缝（票 32 的算子 motion_set_key / motion_delete_key，\n"
               "                             票 33 起走它们的 invoke 入口）的结论与**产物字节的 sha256**，\n"
               "                             并写成 JSON\n"
               "  --gizmo-probe              票 16 的**控件路径**（无头）：同一棵骨架 + 真的 QMouseEvent\n"
               "                             喂给视口控件，然后再跑一次无头孪生并**逐位对照**指纹\n"
               "                             （只跑鼠标 op：pick / select / drag —— 数据路径的 op 没有\n"
               "                             控件那一路，给了会点名拒绝）\n"
               "  --gizmo-op <op>            脚本 op（可重复、按顺序执行）：\n"
               "                               pick:<x>,<y>\n"
               "                               select:<骨下标>\n"
               "                               drag:<handle>:<space>:<constraint>:<snap>:<x0>,<y0>:<x1>,<y1>\n"
               "                               scrub:<帧>\n"
               "                               setkey:<骨名>:<帧>:<tx,ty,tz>:<rx,ry,rz,rw>\n"
               "                               delkey:<骨名>:<帧>\n"
               "                             handle=" + gizmo_handle_list() + " space=world|local constraint=axis|plane|view\n"
               "                             snap=0 表示不吸附（否则是平移步长 / 旋转度数的步长）\n"
               "                             setkey/delkey 的参数与 CLI 的 motion_set_key / motion_delete_key\n"
               "                             **逐字同源**（这是「同一条编辑请求」那条判据的字面意思）\n"
               "  --gizmo-radius <f>         骨骼胶囊半径（MMD 单位；默认 " + json::number(kBonePickRadius) + "）\n"
               "  --model/--motion/--start/--end/--frame/--profile/--substeps/--viewport-size  与票 15 同义\n"
               "                             （--frame 默认 = --start；--profile 默认 none = 纯 FK 求值）\n");
}

GizmoArgs parse_gizmo_args(int argc, char **argv) {
    GizmoArgs args;
    bool has_dump = false;
    bool has_probe = false;
    for (int i = 1; i < argc; ++i) {
        const std::string arg(argv[i]);
        if (arg == "--gizmo-dump") has_dump = true;
        if (arg == "--gizmo-probe") has_probe = true;
    }
    if (!has_dump && !has_probe) return args;   // 完全不管命令行（既有形状一个字都不变）
    args.requested = true;
    args.session.frame = 0;
    bool frame_given = false;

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
        if (arg == "--gizmo-dump") {
            if (has_dump && !args.dump_path.isEmpty()) {
                args.error = true;
                args.message = "[FAIL] --gizmo-dump 给了两次（只认一个输出路径）";
                return args;
            }
            if (!value("--gizmo-dump", &text)) return args;
            args.dump_path = QString::fromLocal8Bit(text.c_str());
            args.mode = GizmoMode::Dump;
            continue;
        }
        if (arg == "--gizmo-probe") {
            if (args.mode == GizmoMode::Dump) {
                args.error = true;
                args.exit_code = 1;
                args.message = "[FAIL] --gizmo-probe 与 --gizmo-dump 不能同时用（一次只做一个）";
                return args;
            }
            args.mode = GizmoMode::Probe;
            continue;
        }
        if (arg == "--gizmo-op") {
            if (!value("--gizmo-op", &text)) return args;
            GizmoOp op;
            std::string why;
            if (!parse_gizmo_op(text, &op, &why)) {
                args.error = true;
                args.message = "[FAIL] --gizmo-op：" + why;
                return args;
            }
            args.session.ops.push_back(op);
            continue;
        }
        if (arg == "--gizmo-radius") {
            if (!value("--gizmo-radius", &text)) return args;
            if (!parse_float_arg(text, &args.session.radius) || !(args.session.radius > 0.0f)) {
                args.error = true;
                args.message = "[FAIL] --gizmo-radius 需要一个 > 0 的数（拿到 '" + text + "'）";
                return args;
            }
            continue;
        }
        if (arg == "--model") {
            if (!value("--model", &args.session.model_path)) return args;
            continue;
        }
        if (arg == "--motion") {
            if (!value("--motion", &args.session.motion_path)) return args;
            continue;
        }
        if (arg == "--profile") {
            if (!value("--profile", &args.session.profile)) return args;
            continue;
        }
        if (arg == "--start" || arg == "--end" || arg == "--frame" || arg == "--substeps") {
            if (!value(arg.c_str(), &text)) return args;
            long long number = 0;
            if (!parse_int_arg(text, &number)) {
                args.error = true;
                args.message = "[FAIL] " + arg + " 需要一个十进制整数，拿到 '" + text + "'";
                return args;
            }
            if (arg == "--start") args.session.start_frame = static_cast<int>(number);
            if (arg == "--end") args.session.end_frame = static_cast<int>(number);
            if (arg == "--frame") {
                args.session.frame = static_cast<int>(number);
                frame_given = true;
            }
            if (arg == "--substeps") args.session.substeps = static_cast<int>(number);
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
            args.session.width = width;
            args.session.height = height;
            continue;
        }
        if (arg == "--help" || arg == "-h") {
            args.help = true;
            continue;
        }
        if (arg == "--version" || arg == "-v" || arg == "--self-test" || arg == "--smoke-test" ||
            arg == "--screenshot" || arg == "--screenshot-size" || arg == "--python" ||
            arg == "--viewport-dump" || arg == "--viewport-render" || arg == "--rhi-probe" ||
            arg == "--timeline-dump" || arg == "--timeline-scrub" || arg == "--timeline-play" ||
            arg == "--timeline-window" || arg == "--timeline-probe" || arg == "--no-frame-cache" ||
            arg == "--rhi") {
            args.error = true;
            args.exit_code = 1;
            args.message = "[FAIL] " + arg +
                           " 不能与选择/操作器模式同时用（本模式只认 --gizmo-dump / --gizmo-probe 与它们"
                           "的数据参数；各模式见 --help）";
            return args;
        }
        args.error = true;
        args.exit_code = 2;
        args.message = "[FAIL] 未知参数：" + arg;
        return args;
    }
    if (!frame_given) args.session.frame = args.session.start_frame;
    if (args.session.start_frame < 0) {
        args.error = true;
        args.message = "[FAIL] --start 不许是负数（时间轴是整数帧，拿到 " +
                       std::to_string(args.session.start_frame) + "）";
        return args;
    }
    // ★ 票 33：探针只跑**鼠标 op** ★ —— 它比的是"控件那一路与无头那一路"，而 scrub/setkey/delkey
    // 是数据路径的 op（会话级，没有控件那一路）。给了就点名拒绝：不许"顺手帮它跑一下"然后拿一个
    // 缺了半边的东西当"两路相同"的证据。
    if (args.mode == GizmoMode::Probe) {
        for (const GizmoOp &op : args.session.ops) {
            if (op.kind == GizmoOp::Kind::Scrub || op.kind == GizmoOp::Kind::SetKey ||
                op.kind == GizmoOp::Kind::DeleteKey) {
                args.error = true;
                args.message = "[FAIL] --gizmo-probe 不接数据路径的 op（scrub / setkey / delkey）："
                               "探针比的是控件那一路与无头那一路，而这三种 op 是会话级的、没有控件那一路。"
                               "要跑它们用 --gizmo-dump。";
                return args;
            }
        }
    }
    if (args.session.ops.empty() && !args.help) {
        args.error = true;
        args.message = "[FAIL] 一个 --gizmo-op 都没给：要说清楚拾取哪几个像素、拖哪个手柄、"
                       "或者在哪个（骨, 帧）上写/删一个键（见 --help）";
        return args;
    }
    return args;
}

namespace {

// 控件这一路的 op 结果（真 QMouseEvent -> 会话）逐条打印。
void print_op_results(const std::string &tag, const std::vector<GizmoOpResult> &results) {
    for (const GizmoOpResult &result : results) {
        std::printf("[OK] %s\n", op_result_line(result.index, result, tag).c_str());
    }
}

}  // namespace

int run_gizmo_mode(const GizmoArgs &args, int argc, char **argv) {
    if (args.mode == GizmoMode::Dump) {
        const GizmoRun run = run_gizmo_session(args.session);
        std::printf("%s\n", gizmo_run_summary(run).c_str());
        if (!args.dump_path.isEmpty()) {
            std::string error;
            if (!write_text_file(args.dump_path, gizmo_run_json(run), &error)) {
                std::fprintf(stderr, "%s\n", error.c_str());
                return 1;
            }
            std::printf("[INFO] gizmo dump: JSON 落在 '%s'（schema %s）\n",
                        args.dump_path.toStdString().c_str(), kGizmoSchema);
        }
        if (!run.ok) {
            std::fprintf(stderr, "[FAIL] gizmo dump: %s\n", run.error.c_str());
            std::fprintf(stderr, "[FAIL] gizmo dump: 上面点名的那条没过（rc=1；JSON 仍然落盘，"
                                 "它就是红在哪里的字据）\n");
            return 1;
        }
        std::printf("[OK] gui gizmo dump: model='%s' frame=%d/%d..%d viewport=%dx%d ops=%d "
                    "write_back_operator=%s\n",
                    run.model_name.c_str(), run.frame, run.start_frame, run.end_frame, run.width,
                    run.height, static_cast<int>(run.results.size()), kEditOperatorName);
        for (int i = 0; i < 2; i++) {
            std::fflush(i == 0 ? stdout : stderr);
        }
        return 0;
    }

    // ---- --gizmo-probe：控件路径（无头）+ 无头孪生 + 逐位对照 ----
    if (qEnvironmentVariableIsEmpty("QT_QPA_PLATFORM")) {
        qputenv("QT_QPA_PLATFORM", "offscreen");
    }
    QApplication app(argc, argv);
    MainWindow window;
    window.show();
    settle_layout(app, window);
    Viewport *viewport = window.viewport();
    if (viewport == nullptr) {
        std::fprintf(stderr, "[FAIL] gizmo probe: 骨架里没有视口控件（shell.h 的 MainWindow::viewport()）\n");
        return 1;
    }

    // 视口像素：把控件**先钉到请求的那个尺寸**（--viewport-size，默认 1280x800），再读回它的真实几何。
    // 为什么要钉：GUI 路径与无头孪生必须喂**同一组像素**；而 offscreen 布局给视口的尺寸取决于窗口与
    // dock 的排布（实测自然尺寸是 790x665），拿它当"两条路一致"的前提等于把一个偶然值写进判据。
    // 钉不住就**点名失败** —— 不许拿另一个尺寸悄悄跑。
    viewport->setFixedSize(args.session.width, args.session.height);
    settle_layout(app, window);
    if (viewport->width() != args.session.width || viewport->height() != args.session.height) {
        std::fprintf(stderr,
                     "[FAIL] gizmo probe: 视口控件的几何钉不住（要求 %dx%d，实际 %dx%d）："
                     "GUI 路径与无头孪生会喂不同的像素，这条对账就没有意义了\n",
                     args.session.width, args.session.height, viewport->width(), viewport->height());
        return 1;
    }

    GizmoSessionRequest request = args.session;
    request.width = viewport->width();
    request.height = viewport->height();
    GizmoSession session;
    std::string error;
    if (!session.open(request, &error)) {
        std::fprintf(stderr, "[FAIL] gizmo probe: %s\n", error.c_str());
        return 1;
    }
    viewport->set_gizmo_session(&session);
    const std::vector<GizmoOpResult> widget_results = viewport->run_gizmo_ops(request.ops);
    viewport->set_gizmo_session(nullptr);

    // 无头孪生：同一个实现、同样两个像素数（控件的真实尺寸）。
    const GizmoRun twin = run_gizmo_session(request);
    if (!twin.ok && twin.results.empty()) {
        std::fprintf(stderr, "[FAIL] gizmo probe: 无头孪生跑不起来：%s\n", twin.error.c_str());
        return 1;
    }

    std::printf("[INFO] gizmo probe: platform=%s window=%dx%d viewport=%dx%d（控件自己的像素；"
                "会话与孪生都用这两个数）控件这一路喂了 %d 个鼠标事件\n",
                qPrintable(QGuiApplication::platformName()), window.width(), window.height(),
                request.width, request.height, viewport->gizmo_events().events);
    const Viewport::GizmoEvents &events = viewport->gizmo_events();
    std::printf("[INFO] gizmo probe: 控件留下的事件字据（最近一次鼠标事件的三份结果）："
                "press(ok=%d picked=%d bone=%d) move(ok=%d) release(ok=%d) events=%d\n",
                events.press.ok ? 1 : 0, events.press.picked ? 1 : 0, events.press.bone,
                events.move.ok ? 1 : 0, events.release.ok ? 1 : 0, events.events);
    std::printf("[INFO] gizmo probe: —— 控件这一路（deliver_gizmo_mouse -> mousePressEvent/Move/Release）——\n");
    print_op_results("gizmo probe widget | ", widget_results);
    std::printf("[INFO] gizmo probe: —— 无头孪生（同一个 GizmoSession 实现、同一组像素）——\n");
    print_op_results("gizmo probe twin   | ", twin.results);

    const std::size_t count = widget_results.size() < twin.results.size() ? widget_results.size()
                                                                         : twin.results.size();
    if (widget_results.size() != twin.results.size()) {
        std::fprintf(stderr, "[FAIL] gizmo probe: 两条路的 op 条数不同（控件 %d / 无头 %d）\n",
                     static_cast<int>(widget_results.size()), static_cast<int>(twin.results.size()));
        return 1;
    }
    for (std::size_t i = 0; i < count; i++) {
        const Comparison comparison = compare_op_results(widget_results[i], twin.results[i]);
        if (!comparison.same) {
            std::fprintf(stderr, "[FAIL] gizmo probe: 第 %d 个 op 两路**不是**同一个结果 —— %s\n",
                         static_cast<int>(i), comparison.difference.c_str());
            std::fprintf(stderr, "[FAIL] gizmo probe: 控件这一路 print=%s\n",
                         op_result_line(static_cast<int>(i), widget_results[i], "gizmo probe widget | ").c_str());
            std::fprintf(stderr, "[FAIL] gizmo probe: 无头这一路 print=%s\n",
                         op_result_line(static_cast<int>(i), twin.results[i], "gizmo probe twin   | ").c_str());
            return 1;
        }
    }
    for (const GizmoOpResult &result : widget_results) {
        if (!result.ok) {
            std::fprintf(stderr, "[FAIL] gizmo probe: 控件这一路第 %d 个 op 自己就失败了：%s\n", result.index,
                         result.error.c_str());
            return 1;
        }
    }
    std::printf("[OK] gui gizmo probe: 无头 == GUI（%d 个 op 的 transform 指纹 + 判定 + 写回结论逐位相同；"
                "控件这一路真的喂了 %d 个鼠标事件）same=true\n",
                static_cast<int>(count), viewport->gizmo_events().events);
    std::fflush(stdout);
    return 0;
}

}  // namespace gui
}  // namespace mmdm
