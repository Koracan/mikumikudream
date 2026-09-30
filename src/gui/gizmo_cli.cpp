// 票 16：命令行外壳的实现（设计与两个模式的判据写在 gizmo_cli.h）。
#include "gui/gizmo_cli.h"

#include "gui/screenshot.h"   // parse_screenshot_size：WxH 的唯一判据（票 28 的实现，不另写一份）
#include "gui/shell.h"
#include "gui/viewport.h"
#include "gui/viewport_cli.h"   // 票 18：--gizmo-window 复用票 14 的 framebuffer 截图（save_framebuffer_png）
#include "gui/viewport_rhi.h"   // 票 18：真窗口那条路的后端断言与票 14 是同一份实现
#include "io/json_writer.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QElapsedTimer>
#include <QtCore/QEventLoop>
#include <QtCore/QThread>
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
               "                             （只跑鼠标 op：pick / select / hit / drag / grab —— 数据路径的 op\n"
               "                             没有控件那一路，给了会点名拒绝）\n"
               "  --gizmo-window             票 18 的**真窗口闭环**：真窗口 + QRhiWidget（与 --viewport-render\n"
               "                             同一条后端断言），鼠标事件交给 Qt 自己投递，逐条跑\n"
               "                             pick / select / hit / drag / grab；每一条**编辑**之后重新装配\n"
               "                             （会话当前那一帧的求值结果）并**重传**给渲染 ⇒ 「画面跟着动」。\n"
               "                             需要真窗口（QT_QPA_PLATFORM=windows；offscreen 下拿不到 RHI ⇒\n"
               "                             点名失败、不写任何 PNG）\n"
               "  --gizmo-shot <file.png>     只在 --gizmo-window 下：跑完之后那张 grabFramebuffer() 的 PNG\n"
               "                             （★给眼睛用的，不是判据；判据是上传字节的 sha256）\n"
               "  --gizmo-shot-before <file.png>  只在 --gizmo-window 下：**第一个 op 之前**那张（给眼睛对比）\n"
               "  --gizmo-op <op>            脚本 op（可重复、按顺序执行）：\n"
               "                               pick:<x>,<y>\n"
               "                               select:<骨下标>\n"
               "                               drag:<handle>:<space>:<constraint>:<snap>:<x0>,<y0>:<x1>,<y1>\n"
               "                               scrub:<帧>\n"
               "                               setkey:<骨名>:<帧>:<tx,ty,tz>:<rx,ry,rz,rw>\n"
               "                               delkey:<骨名>:<帧>\n"
               "                               hit:<mode>:<x>,<y>\n"
               "                               keypose:<骨名>:<帧>\n"
               "                               undo / redo              （票 17：一步撤销/重做；\n"
               "                                                         一次手势 = 一步，无参数）\n"
               "                               grab:<mode>:<space>:<constraint>:<snap>:<x0>,<y0>:<x1>,<y1>\n"
               "                             mode=" + gizmo_handle_mode_list() +
               "（平移手柄 / 旋转手柄；hit 与 grab 用它）\n"
               "                             handle=" + gizmo_handle_list() + " space=world|local constraint=axis|plane|view\n"
               "                             snap=0 表示不吸附（否则是平移步长 / 旋转度数的步长）\n"
               "                             setkey/delkey 的参数与 CLI 的 motion_set_key / motion_delete_key\n"
               "                             **逐字同源**（这是「同一条编辑请求」那条判据的字面意思）\n"
               "  --ik-graph <file.ikgraph>   票 40：把**约束图**交给这个**会话**持有（ADR-0011 的补记：\n"
               "                             与 Scene 同级、不进 Scene、不进编辑请求）。有了它，\"抓 IK 骨的\n"
               "                             平移手柄\"才是一条**接管手势**：写键 + 图里落一条标记，一个事务\n"
               "                             （撤销两处一起回退）。没有它 ⇒ 摘要写点名的 graph=absent，而\"接管\"\n"
               "                             这件事不成立（会点名说清楚）\n"
               "  --ik-graph-out <file>       跑完之后把**会话那份图的文本**写到这里（宿主保存产物；判据拿它\n"
               "                             与 CLI 在同一张图上做出的结果逐字节对账）\n"
               "  --gizmo-radius <f>         骨骼胶囊半径（MMD 单位；默认 " + json::number(kBonePickRadius) + "）\n"
               "                             （--frame 默认 = --start；--profile 默认 none = 纯 FK 求值）\n");
}

GizmoArgs parse_gizmo_args(int argc, char **argv) {
    GizmoArgs args;
    bool has_dump = false;
    bool has_probe = false;
    bool has_window = false;
    for (int i = 1; i < argc; ++i) {
        const std::string arg(argv[i]);
        if (arg == "--gizmo-dump") has_dump = true;
        if (arg == "--gizmo-probe") has_probe = true;
        if (arg == "--gizmo-window") has_window = true;
    }
    if (!has_dump && !has_probe && !has_window) return args;   // 完全不管命令行（既有形状一个字都不变）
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
            if (args.mode != GizmoMode::None) {
                args.error = true;
                args.exit_code = 1;
                args.message = "[FAIL] --gizmo-probe 与别的模式不能同时用（一次只做一个）";
                return args;
            }
            args.mode = GizmoMode::Probe;
            continue;
        }
        if (arg == "--gizmo-window") {
            if (args.mode != GizmoMode::None) {
                args.error = true;
                args.exit_code = 1;
                args.message = "[FAIL] --gizmo-window 与别的模式不能同时用（一次只做一个）";
                return args;
            }
            args.mode = GizmoMode::Window;
            continue;
        }
        if (arg == "--gizmo-shot" || arg == "--gizmo-shot-before") {
            if (!value(arg.c_str(), &text)) return args;
            if (arg == "--gizmo-shot") args.shot_path = QString::fromLocal8Bit(text.c_str());
            else args.shot_before_path = QString::fromLocal8Bit(text.c_str());
            continue;
        }
        // ★ 票 40：约束图的**入口**（--ik-graph）与"宿主保存产物"（--ik-graph-out）★
        // 输入：会话持有它（ADR-0011 的补记）—— 装载时与模型对账，装载不了就**开不了会话**。
        // 输出：跑完之后那份图的文本（唯一序列化器现写）—— 判据拿它与 CLI 自己在同一张图上做的结果
        // 按字节 + sha256 对账（这是"会话那份图 == 算子那份图"的独立生产者）。
        if (arg == "--ik-graph") {
            if (!value("--ik-graph", &args.session.ik_graph_path)) return args;
            continue;
        }
        if (arg == "--ik-graph-out") {
            if (!value("--ik-graph-out", &text)) return args;
            args.ik_graph_out = QString::fromLocal8Bit(text.c_str());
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
    // ★ 票 33/18：探针与真窗口只跑**鼠标 op** ★ —— 探针比的是"控件那一路与无头那一路"，而
    // scrub/setkey/delkey 是数据路径的 op（会话级，没有控件那一路）。给了就点名拒绝：不许"顺手帮它跑
    // 一下"然后拿一个缺了半边的东西当"两路相同"的证据。真窗口那条路同理（它要的是鼠标那条链）。
    if (args.mode == GizmoMode::Probe || args.mode == GizmoMode::Window) {
        const char *flag = (args.mode == GizmoMode::Probe) ? "--gizmo-probe" : "--gizmo-window";
        for (const GizmoOp &op : args.session.ops) {
            if (op.kind == GizmoOp::Kind::Scrub || op.kind == GizmoOp::Kind::SetKey ||
                op.kind == GizmoOp::Kind::DeleteKey || op.kind == GizmoOp::Kind::KeyPose ||
                op.kind == GizmoOp::Kind::Undo || op.kind == GizmoOp::Kind::Redo) {
                args.error = true;
                // 与 --gizmo-probe 的那条**同一个码**（rc=2：解析期拒绝；tests/test_33 钉着它）
                args.message = std::string("[FAIL] ") + flag +
                               " 不接数据路径的 op（scrub / setkey / delkey / keypose / undo / redo）：这两条路"
                               "走的是**鼠标**（按下 / 移动 / 松开），而那些 op 是会话级、没有鼠标那一路。"
                               "要跑它们用 --gizmo-dump。";
                return args;
            }
        }
    }
    // 两张图只在真窗口下有地方放（与 --viewport-shot 只在 --viewport-render 下有意义同一条纪律）。
    if (args.mode != GizmoMode::Window &&
        (!args.shot_path.isEmpty() || !args.shot_before_path.isEmpty())) {
        args.error = true;
        args.exit_code = 1;
        args.message = "[FAIL] --gizmo-shot / --gizmo-shot-before 只在 --gizmo-window 下有意义"
                       "（--gizmo-dump 只写 JSON、--gizmo-probe 是无头控件路径，都没有 grabFramebuffer() 那张图）";
        return args;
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

namespace {

constexpr int kWindowWaitMillis = 20000;   // 真窗口下 initialize()/帧/上传都是毫秒级；这是上限
constexpr int kWindowFrames = 1;           // 至少画一帧（资源建起来 + 第一次上传）

// 抽事件直到**又上传了一次**（或超时）。真窗口下 WM_PAINT 不是必然来的 ⇒ 主动要帧（与票 14 同款）。
bool wait_for_upload(Viewport *viewport, std::size_t want, QApplication &app, int timeout_ms) {
    QElapsedTimer timer;
    timer.start();
    while (timer.elapsed() < timeout_ms) {
        app.processEvents(QEventLoop::AllEvents, 50);
        if (viewport->uploads().size() >= want) return true;
        viewport->update();
        QThread::msleep(5);
    }
    return false;
}

// 真窗口那条路的初始化等待（与 --viewport-render 同一个形状、同一批判据）。
bool wait_for_frames(Viewport *viewport, QApplication &app, int timeout_ms) {
    QElapsedTimer timer;
    timer.start();
    while (timer.elapsed() < timeout_ms) {
        app.processEvents(QEventLoop::AllEvents, 50);
        if (viewport->report().attempted && viewport->report().frames >= kWindowFrames) return true;
        viewport->update();
        QThread::msleep(5);
    }
    return false;
}

// 真窗口那条路一条 op 的结果行（与探针/数据路径**同形**，再补上票 18 的两条账）。
std::string window_op_line(const GizmoOpResult &result) {
    std::string line = op_result_line(result.index, result, "gizmo window | ");
    if (result.handle_hit.attempted) {
        line += " handle_hit[mode=" + result.handle_hit.mode_name + " hit=" +
                std::string(result.handle_hit.hit ? "1" : "0") + " handle=" +
                (result.handle_hit.hit ? result.handle_hit.handle_name : std::string("-")) + " distance=" +
                ((result.handle_hit.distance >= 0.0f) ? json::number(result.handle_hit.distance)
                                                      : std::string("null")) +
                " 像素/容差 " + json::number(result.handle_hit.tolerance_pixels) + "]";
    }
    if (result.upload_after.attempted && result.edit.wrote_edit) {
        line += " 上传 " + result.upload_before.fingerprint + " -> " + result.upload_after.fingerprint +
                " 变了=" + std::string(result.upload_changed ? "true" : "false");
    }
    if (result.pose_changed) line += " 可见=true";
    return line;
}

// ---- ★ 票 18：--gizmo-window ★（真窗口里按下 -> 抓住手柄 -> 拖动 -> 写入 -> 同一帧重求值 -> 重传）----
//
// 与 --viewport-render（票 14）走的是**同一条**真窗口路：真窗口 + QRhiWidget + initialize() 里的
// 后端断言（enforce=true ⇒ 断言没过就是非零退出码、一个像素都不画）。
// 与 --gizmo-probe（票 16）的差别有两条，正是本票要补的：
//   ① 鼠标事件**交给 Qt 自己投递**（QApplication::sendEvent -> notify -> QWidget::event -> 控件的
//      virtual override）—— 投递没进 handler 就点名失败，不静默退回直接调用；
//   ② 每一条**编辑**之后：会话重新装配它**当前那一帧**的求值结果（gui/viewport_scene.h 的
//      build_viewport_scene_from_session）并交给控件 ⇒ 控件标脏 ⇒ 下一帧**重传**顶点/索引。
//      "画面跟着动"的**判据**是上传字节的 sha256（票 14 的指纹形状），不是像素 ——
//      像素只出现在给眼睛看的那两张 PNG 里（--gizmo-shot / --gizmo-shot-before）。
int run_gizmo_window_mode(const GizmoArgs &args, int argc, char **argv) {
    // 平台：没设 QT_QPA_PLATFORM 时默认 offscreen（票 12 的决定，一个字都没改）——
    // 真窗口要**显式**设成 windows（票 14 的 D3D11 断言只能在那条路上走；offscreen 下会点名失败）。
    if (qEnvironmentVariableIsEmpty("QT_QPA_PLATFORM")) {
        qputenv("QT_QPA_PLATFORM", "offscreen");
    }
    QApplication app(argc, argv);
    MainWindow window;
    Viewport *viewport = window.viewport();
    if (viewport == nullptr) {
        std::fprintf(stderr, "[FAIL] gizmo window: 骨架里没有视口控件（shell.h 的 MainWindow::viewport()）\n");
        return 1;
    }
    // 后端请求：本模式只认 $MMDM_RHI_BACKEND（测试/反证的显式入口）+ 默认 d3d11 —— 命令行不给 --rhi，
    // 与 --gizmo-probe 的取舍一致（本模式的开关只有它自己那几个）。
    // ★ 后端策略必须在 show() 之前给 ★（QRhiWidget 把声明放进控件树，顶层窗口第一次 show 时按它建）。
    const char *env_rhi = std::getenv("MMDM_RHI_BACKEND");
    const std::string env_name = env_rhi == nullptr ? std::string() : std::string(env_rhi);
    const RhiArgs resolved = resolve_rhi_request(std::string(), false, env_name, env_rhi != nullptr);
    if (!resolved.ok) {
        std::fprintf(stderr, "%s\n", resolved.error.c_str());
        std::fputs(gizmo_usage_text().c_str(), stderr);
        return 2;
    }
    RhiRequest rhi_request = resolved.request;
    if (env_rhi != nullptr) rhi_request.explicit_request = true;
    viewport->set_rhi_policy(rhi_request, /*enforce=*/true);
    // 视口像素：与探针同一条纪律 —— 把控件**钉到请求的尺寸**，show() 之后再复核真实几何
    //（会话、数据路径与眼见的画面必须说的是同一组像素）。
    viewport->setFixedSize(args.session.width, args.session.height);

    GizmoSessionRequest request = args.session;
    request.width = args.session.width;
    request.height = args.session.height;
    // ★ 票 03：真窗口这条路的会话在**这里**（栈上）开，借用给 GizmoSession（同一个借用入口）★
    TimelineSession timeline;
    GizmoSession session;
    std::string error;
    if (!open_own_gizmo_session(timeline, session, request, &error)) {
        std::fprintf(stderr, "[FAIL] gizmo window: %s\n", error.c_str());
        return 1;
    }
    viewport->set_gizmo_session(&session);
    viewport->set_gizmo_mouse_delivery(Viewport::GizmoMouseDelivery::QtEvent);

    // 初始的那批字节 = 会话**当前**那一帧的求值结果（与 --viewport-dump 的装配是同一份实现）。
    // ★ 它在 show() 之前给 ★ ⇒ 窗口的**第一次**上传就是这一批（上传账里每一格都有意义）。
    std::string scene_error;
    ViewportScene scene = session.assemble_upload_scene(request.frame, request.width, request.height, &scene_error);
    if (!scene.ok) {
        std::fprintf(stderr, "%s\n", scene_error.c_str());
        std::fprintf(stderr, "[FAIL] gizmo window: 装配不出要上传的那批字节（rc=1）\n");
        return 1;
    }
    viewport->set_scene(scene);

    window.show();
    settle_layout(app, window);
    if (viewport->width() != args.session.width || viewport->height() != args.session.height) {
        std::fprintf(stderr,
                     "[FAIL] gizmo window: 视口控件的几何钉不住（要求 %dx%d，实际 %dx%d）："
                     "会话、数据路径与眼见的画面必须说的是同一组像素\n",
                     args.session.width, args.session.height, viewport->width(), viewport->height());
        return 1;
    }
    window.resize(args.session.width, args.session.height);

    if (!wait_for_frames(viewport, app, kWindowWaitMillis) || !viewport->report().ok) {
        const Viewport::Report &report = viewport->report();
        const std::string failure =
            (report.attempted || !report.failure.empty())
                ? report.failure
                : std::string("[FAIL] gizmo window: initialize() 到超时都没被调用 —— 平台 ") +
                      QGuiApplication::platformName().toStdString() +
                      " 的顶层窗口根本没有 RHI（offscreen 平台插件没有 RhiBasedRendering 能力就是这种）。"
                      "请求后端 " + rhi_request.name + "（来源 " + rhi_request.source + "）。 " +
                      rhi_environment_report();
        std::fprintf(stderr, "%s", failure.c_str());
        if (!failure.empty() && failure.back() != '\n') std::fprintf(stderr, "\n");
        std::fprintf(stderr,
                     "[FAIL] gizmo window: 后端断言没过 ⇒ 视口**一个像素都没画**、也没有任何上传"
                     "（rc=1；请求 %s，来源 %s）\n",
                     rhi_request.name.c_str(), rhi_request.source.c_str());
        return 1;
    }

    std::printf("%s\n", viewport->report().line.c_str());
    std::printf("[INFO] gizmo window: platform=%s window=%dx%d viewport=%dx%d（控件自己的像素；会话、"
                "数据路径与画面都用这两个数）投递方式=QtEvent（QApplication::sendEvent）\n",
                qPrintable(QGuiApplication::platformName()), window.width(), window.height(), request.width,
                request.height);
    std::printf("[INFO] gizmo window: 上传 #%zu 指纹=%s 帧=%d 实例=%zu 顶点 %zu 字节 + 索引 %zu 字节"
                "（**上传那一刻**按同一批字节算的 sha256）\n",
                viewport->uploads().size(), viewport->uploads().back().fingerprint.c_str(),
                viewport->uploads().back().frame, viewport->uploads().back().instances,
                viewport->uploads().back().vertex_bytes, viewport->uploads().back().index_bytes);

    // 给眼睛的那一张"编辑之前"（可选）。它不是判据 —— 判据是上传字节的 sha256。
    if (!args.shot_before_path.isEmpty()) {
        const FramebufferShot shot = save_framebuffer_png(viewport->grabFramebuffer(), args.shot_before_path,
                                                          QString::fromUtf8("--gizmo-shot-before"));
        if (!shot.ok) {
            std::fprintf(stderr, "%s\n", shot.failure.toStdString().c_str());
            std::fprintf(stderr, "[FAIL] gizmo window: 编辑之前那张图没落下（rc=1）\n");
            return 1;
        }
        std::printf("%s\n", shot.line.toStdString().c_str());
    }

    bool failed = false;
    for (std::size_t i = 0; i < request.ops.size(); i++) {
        const GizmoOp &op = request.ops[i];
        const std::size_t uploads_before = viewport->uploads().size();
        const std::vector<GizmoOpResult> results = viewport->run_gizmo_ops(std::vector<GizmoOp>{op});
        for (const GizmoOpResult &result : results) {
            std::printf("[%s] %s\n", (result.ok ? "OK" : "FAIL"), window_op_line(result).c_str());
        }
        if (results.size() != 1 || !results.front().ok) {
            failed = true;
            continue;
        }
        // ★ 编辑之后：重新装配（会话**当前**那一帧的求值结果）+ 让控件重传 ★
        std::string next_error;
        const ViewportScene next =
            session.assemble_upload_scene(request.frame, request.width, request.height, &next_error);
        if (!next.ok) {
            std::fprintf(stderr, "%s\n", next_error.c_str());
            std::fprintf(stderr, "[FAIL] gizmo window: op %zu 之后装配不出要上传的那批字节\n", i);
            failed = true;
            continue;
        }
        if (next.fingerprint == viewport->scene().fingerprint) continue;   // 这一条没改字节（例如拾取）
        viewport->set_scene(next);
        if (!wait_for_upload(viewport, uploads_before + 1, app, kWindowWaitMillis)) {
            std::fprintf(stderr,
                         "[FAIL] gizmo window: op %zu 之后控件**没有**把新的一批字节传上去"
                         "（上传次数停在 %zu）—— 「画面跟着动」断了（rc=1）\n",
                         i, viewport->uploads().size());
            failed = true;
            continue;
        }
        std::printf("[INFO] gizmo window: op %zu 之后重新装配 + 重传：上传 #%zu 指纹=%s -> 上传 #%zu 指纹=%s"
                    "（变了=%s；同一帧、会话重求值之后的那一批）\n",
                    i, uploads_before, viewport->uploads()[uploads_before - 1].fingerprint.c_str(),
                    viewport->uploads().size(), viewport->uploads().back().fingerprint.c_str(),
                    (viewport->uploads()[uploads_before - 1].fingerprint != viewport->uploads().back().fingerprint)
                        ? "true"
                        : "false");
    }

    if (!viewport->report().violation.empty()) {
        std::fprintf(stderr, "%s\n", viewport->report().violation.c_str());
        failed = true;
    }
    if (viewport->gizmo_events().delivery_failures != 0) {
        std::fprintf(stderr, "%s\n", viewport->delivery_failure().c_str());
        failed = true;
    }

    if (!args.shot_path.isEmpty()) {
        const FramebufferShot shot = save_framebuffer_png(viewport->grabFramebuffer(), args.shot_path,
                                                          QString::fromUtf8("--gizmo-shot"));
        if (!shot.ok) {
            std::fprintf(stderr, "%s\n", shot.failure.toStdString().c_str());
            std::fprintf(stderr, "[FAIL] gizmo window: 跑完之后那张图没落下（rc=1）\n");
            return 1;
        }
        std::printf("%s\n", shot.line.toStdString().c_str());
    }

    std::string fingerprints;
    for (const Viewport::UploadRecord &record : viewport->uploads()) {
        if (!fingerprints.empty()) fingerprints += " -> ";
        fingerprints += record.fingerprint;
    }
    std::printf("[OK] gui gizmo window: platform=%s viewport=%dx%d 上传 %zu 次（指纹 %s；变了=%s）"
                "ops=%zu 投递失败=%d frames=%d submitted=%d\n",
                qPrintable(QGuiApplication::platformName()), request.width, request.height,
                viewport->uploads().size(), fingerprints.c_str(),
                (viewport->uploads().size() >= 2 && viewport->uploads().front().fingerprint !=
                                                        viewport->uploads().back().fingerprint)
                    ? "true"
                    : "false",
                request.ops.size(), viewport->gizmo_events().delivery_failures, viewport->report().frames,
                viewport->report().frames);
    std::printf("[INFO] gui gizmo window: 鼠标事件由 Qt 自己投递（sendEvent -> notify -> override）；"
                "每一次编辑之后上传的那批字节来自**会话当前那一帧的求值结果**"
                "（gui/viewport_scene.h 的 build_viewport_scene_from_session，与 --viewport-dump 同一份装配）。\n");
    std::fflush(stdout);
    std::fflush(stderr);
    if (failed) {
        std::fprintf(stderr, "[FAIL] gizmo window: 上面逐条点名的那一条没过（rc=1）\n");
        return 1;
    }
    return 0;
}

}  // namespace

int run_gizmo_mode(const GizmoArgs &args, int argc, char **argv) {
    if (args.mode == GizmoMode::Window) return run_gizmo_window_mode(args, argc, argv);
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
        // ★ 票 40：会话那份图的**产物**（宿主保存；空 = 这个会话没有图）★ —— **不静默**：
        // 点了名要写却没有图 ⇒ rc=1（写一个空文件会把"没有图"读成"图是空的"）。
        if (!args.ik_graph_out.isEmpty()) {
            if (run.ik_graph_text.empty()) {
                std::fprintf(stderr, "[FAIL] gizmo dump: --ik-graph-out 点了名要保存约束图，可是这个会话没有图"
                                     "（没给 --ik-graph）⇒ 一个字节都没写\n");
                return 1;
            }
            std::string graph_write_error;
            if (!write_text_file(args.ik_graph_out, run.ik_graph_text, &graph_write_error)) {
                std::fprintf(stderr, "%s\n", graph_write_error.c_str());
                return 1;
            }
            std::printf("[INFO] gizmo dump: 会话那份约束图（%zu 字节，sha256=%s）落在 '%s'\n",
                        run.ik_graph_text.size(), run.ik_graph_text_sha256.c_str(),
                        args.ik_graph_out.toStdString().c_str());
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
    // ★ 票 03：探针这条路的会话也在栈上（与真窗口那条路同一个借用入口）★
    TimelineSession timeline;
    GizmoSession session;
    std::string error;
    if (!open_own_gizmo_session(timeline, session, request, &error)) {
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
