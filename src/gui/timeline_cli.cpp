// 票 15：时间轴命令行外壳的实现（设计理由见 timeline_cli.h）。
#include "gui/timeline_cli.h"

#include "gui/screenshot.h"   // capture_screenshot / parse_screenshot_size（票 28 的实现，不另写一份）
#include "gui/shell.h"
#include "gui/timeline_panel.h"
#include "io/json_writer.h"      // json::number（票 34 的 [INFO] 行打印会话相机参数/指纹）

#include <QtCore/QByteArray>
#include <QtCore/QDir>
#include <QtCore/QEventLoop>
#include <QtCore/QFileInfo>
#include <QtGui/QGuiApplication>
#include <QtWidgets/QApplication>
#include <QtWidgets/QLabel>
#include <QtWidgets/QSlider>
#include <QtWidgets/QToolButton>

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <memory>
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

// 票 34：--camera-aspect <w/h> —— 会话相机**矩阵**的 aspect（宽/高），判据只有一条：> 0。
// 语义参数（CameraParameters）与 aspect 无关，只有矩阵需要它（票 04 的硬边界）。
bool parse_float_arg(const std::string &text, float *out) {
    if (text.empty()) return false;
    char *end = nullptr;
    const float value = std::strtof(text.c_str(), &end);
    if (end == nullptr || *end != '\0') return false;
    *out = value;
    return true;
}

bool write_text_file(const QString &path, const std::string &text, std::string *error) {
    const QString absolute = QFileInfo(path).absoluteFilePath();
    std::ofstream out(absolute.toStdString(), std::ios::binary | std::ios::trunc);
    if (!out) {
        *error = "[FAIL] timeline: 打不开输出文件 '" + absolute.toStdString() + "'（写不进去）";
        return false;
    }
    out.write(text.data(), static_cast<std::streamsize>(text.size()));
    out.flush();
    if (!out) {
        *error = "[FAIL] timeline: 写 '" + absolute.toStdString() + "' 失败（可能盘满 / 只读）";
        return false;
    }
    return true;
}

std::string native(const QString &path) { return QDir::toNativeSeparators(path).toStdString(); }

// 抽干事件队列（真窗口的布局落定；与票 28 的 settle_layout 同一条纪律，这里只要几轮）。
void settle(QApplication &app) {
    for (int round = 0; round < 8; round++) app.processEvents(QEventLoop::AllEvents, 50);
}

}  // namespace

std::string timeline_usage_text() {
    return std::string(
               "  --timeline-dump <file.json>   票 15 的**数据路径**出口（无头、不建窗口）：把「它实际会拿去显示的\n"
               "                                那份数据」写成 JSON —— 每个请求的帧号 + 骨/顶点/法线/姿态指纹 +\n"
               "                                缓存命中与否 + 物理世界停在哪一帧 + 有没有回溯重建 + 有没有写编辑\n"
               "                                数据（编辑数据的只读摘要 before/after）+ 帧号 -> 时刻的精确有理数\n"
               "  --timeline-scrub <帧[,帧...]> 擦洗序列（按给它的顺序逐个到达那一帧；逗号分隔的十进制帧号）\n"
               "  --timeline-play <首>-<末>     顺序播放：从首帧起**逐帧**推进到末帧（每一帧走的是控件定时器\n"
               "                                同一行代码：go_to(上一帧 + 1)）\n"
               "  --timeline-probe              无头探针：offscreen 建起控件树，按 objectName 找 mmdm_timeline，\n"
               "                                真的调 set_frame/play/tick/pause，把每一步的 report 打出来\n"
               "                                （期望值由测试判；--timeline-scrub 在这里是探针的帧号脚本）\n"
               "  --timeline-window             真窗口 + 会话：人拖滑块擦洗、点播放；可加 --timeline-shot <png>\n"
               "                                ★截图给眼睛用的，不是验收★\n"
               "  --timeline-shot <file.png>    只在 --timeline-window 下：把窗口 grab() 成 PNG\n"
               "  --no-frame-cache              关掉帧缓存（它**只是加速器**：关掉之后每个字节都必须一样）\n"
               "  --camera-aspect <w/h>         票 34 的**会话相机**矩阵用的 aspect（默认 1.6 = 1280/800，与票 14 的\n"
               "                                视口默认尺寸同一个数）。相机本身（有相机轨 ⇒ 取该帧；没有 ⇒ 默认\n"
               "                                相机）与 aspect 无关：这个数只进 camera_view_projection\n"
               "  --model <pmx>                 模型（骨/顶点指纹来自求值器自己的蒙皮结果）\n"
               "  --motion <vmd>                动作（可选；决定时间轴的末帧 = 动作的最后一帧）\n"
               "  --start <n>                   起始帧（默认 0；ADR-0009：起始帧内不推进物理）\n"
               "  --end <n>                     末帧（默认 = 动作的最后一帧）\n"
               "  --frame <n>                   只擦这一帧 / 真窗口打开时停在那一帧（默认 = --start）\n"
               "  --profile <name|path>         物理 profile（默认 stable；none = 纯 FK/IK）。ADR-0009 的语义只有\n"
               "                                物理真的跑起来时才可观测，所以默认**真的推进物理**\n"
               "  --ik-graph <file.ikgraph>     票 40：把**约束图**交给这个会话持有（ADR-0011 的补记：与 Scene\n"
               "                               同级、不进 Scene、不进编辑请求）。摘要里图那一格随之从\n"
               "                               点名的 graph=absent 变成 graph=<sha256>（图从无到有的那一格）\n"
               "  --substeps <n>                每帧物理子步数（默认 2；必须被 profile 接受；profile none 时\n"
               "                                给它是 rc=2 的拒绝 —— 没有步进器时它一个子步都不会走）\n"
               "  --project-load <file.json>    ★ 票 20：从**工程文件**打开这个会话 ★（自研 JSON，ADR-0006）。\n"
               "                                模型引用按**相对工程文件**解析，而**动作本身内嵌**在文件里\n"
               "                                （GUI 从不写源 VMD：只存一个路径就会丢工作）。与 --model/\n"
               "                                --motion/--start/--end/--profile/--substeps/--camera-aspect/\n"
               "                                --ik-graph/--no-frame-cache 互斥（那些值都在文件里；两个来源\n"
               "                                必然漂 —— 要改就改文件）。末帧是**派生量**：文件里的 end/end_live\n"
               "                                只是**装载记录**，装载之后从键重算\n"
               "  --project-save <file.json>    ★ 票 20：跑完请求序列之后，把会话当前状态写成工程文件 ★\n"
               "                                **保存不是可撤销动作**（写盘前后 depth/cursor/栈顶字节逐位不变）\n"
               "  --project-write-motion <vmd>  把会话那份**动作**编码成 VMD 字节写出去（唯一编码器 reproduce_motion，\n"
               "                                与装载自检/写回缝同一份实现）\n"
               "  --project-write-graph <ikgraph> 把会话那份**图**的文本写出去（唯一序列化器；没有图 ⇒ 点名拒绝）\n"
               "  $MMDM_TIMELINE_CACHE_CORRUPT=off-by-one   测试注入：缓存**查询**时用帧号 - 1 的键（= 命中时\n"
               "                                交回**前一帧**的数据，缓存不再是加速器）⇒ 擦洗不变性必须因此变红\n"
               "  $MMDM_TIMELINE_TIME_BASE=float-fps        测试注入：帧号 -> 时刻改成按浮点 fps 累加（会漂移）\n"
               "  $MMDM_TIMELINE_WRITE_EDIT=<帧>            测试注入：擦洗到那一帧时往动作里写一个键（票面第 5\n"
               "                                条禁止的事；必须被抓住并以非零码退出）\n");
}

TimelineArgs parse_timeline_args(int argc, char **argv) {
    TimelineArgs args;
    args.request.profile = "stable";
    args.request.substeps = 2;

    bool started = false;
    for (int i = 1; i < argc; ++i) {
        const std::string arg(argv[i]);
        if (arg == "--timeline-dump" || arg == "--timeline-window" || arg == "--timeline-probe" ||
            arg == "--timeline-scrub" || arg == "--timeline-play" || arg == "--no-frame-cache" ||
            arg == "--project-load" || arg == "--project-save" || arg == "--project-write-motion" ||
            arg == "--project-write-graph") {
            started = true;
            break;
        }
    }
    if (!started) return args;   // 完全不管命令行（既有形状不变）
    args.requested = true;

    bool has_dump = false;
    bool has_window = false;
    bool has_probe = false;
    bool has_scrub = false;
    bool has_play = false;
    bool has_frame = false;
    bool has_end = false;
    bool has_substeps = false;
    bool no_frame_cache_seen = false;
    // ★ 票 20：与 --project-load **互斥**的那一组（值都在工程文件里；两个来源必然漂）★
    bool has_start = false;
    bool has_profile = false;
    bool has_camera_aspect = false;
    bool has_project_load = false;
    bool has_project_save = false;
    bool has_project_motion_out = false;
    bool has_project_graph_out = false;

    for (int i = 1; i < argc; ++i) {
        const std::string arg(argv[i]);
        const auto value = [&](const char *what, std::string *out) -> bool {
            if (i + 1 >= argc) {
                args.error = true;
                args.exit_code = 2;
                args.message = std::string("[FAIL] ") + what + " 需要一个值（" + arg + " 后面什么都没有）";
                return false;
            }
            *out = argv[++i];
            return true;
        };
        std::string text;
        if (arg == "--timeline-dump") {
            if (has_dump) {
                args.error = true;
                args.message = "[FAIL] --timeline-dump 给了两次（只认一个输出路径）";
                return args;
            }
            if (!value("--timeline-dump", &text)) return args;
            has_dump = true;
            args.dump_path = QString::fromLocal8Bit(text.c_str());
            continue;
        }
        if (arg == "--timeline-window") {
            has_window = true;
            continue;
        }
        if (arg == "--timeline-probe") {
            has_probe = true;
            continue;
        }
        if (arg == "--timeline-shot") {
            if (!value("--timeline-shot", &text)) return args;
            args.shot_path = QString::fromLocal8Bit(text.c_str());
            continue;
        }
        if (arg == "--no-frame-cache") {
            no_frame_cache_seen = true;
            args.request.frame_cache = false;
            continue;
        }
        if (arg == "--timeline-scrub") {
            if (has_scrub) {
                args.error = true;
                args.message = "[FAIL] --timeline-scrub 给了两次（只认一个帧号序列）";
                return args;
            }
            if (!value("--timeline-scrub", &text)) return args;
            has_scrub = true;
            std::size_t begin = 0;
            while (begin <= text.size()) {
                const std::size_t comma = text.find(',', begin);
                const std::string piece = text.substr(begin, comma == std::string::npos
                                                                 ? std::string::npos
                                                                 : comma - begin);
                long long frame = 0;
                if (!parse_int_arg(piece, &frame) || frame < 0) {
                    args.error = true;
                    args.exit_code = 2;
                    args.message = "[FAIL] --timeline-scrub 里的 '" + piece +
                                   "' 不是非负十进制整数（语法：<帧[,帧...]>，例如 0,1,2,30）";
                    return args;
                }
                TimelineRequestStep step;
                step.kind = TimelineStepKind::Scrub;
                step.first = static_cast<FrameIndex>(frame);
                step.last = step.first;
                args.request.steps.push_back(step);
                if (comma == std::string::npos) break;
                begin = comma + 1;
            }
            continue;
        }
        if (arg == "--timeline-play") {
            if (has_play) {
                args.error = true;
                args.message = "[FAIL] --timeline-play 给了两次（只认一段 <首>-<末>）";
                return args;
            }
            if (!value("--timeline-play", &text)) return args;
            has_play = true;
            const std::size_t dash = text.find('-', 1);
            long long first = 0;
            long long last = 0;
            const std::string head = dash == std::string::npos ? text : text.substr(0, dash);
            const std::string tail = dash == std::string::npos ? std::string() : text.substr(dash + 1);
            if (!parse_int_arg(head, &first) || !parse_int_arg(tail, &last) || first < 0 || last < first) {
                args.error = true;
                args.exit_code = 2;
                args.message = "[FAIL] --timeline-play 要的是 <首>-<末>（两个非负整数，末 >= 首），拿到 '" +
                               text + "'";
                return args;
            }
            TimelineRequestStep step;
            step.kind = TimelineStepKind::Play;
            step.first = static_cast<FrameIndex>(first);
            step.last = static_cast<FrameIndex>(last);
            args.request.steps.push_back(step);
            continue;
        }
        if (arg == "--model") {
            if (!value("--model", &args.request.model_path)) return args;
            continue;
        }
        if (arg == "--motion") {
            if (!value("--motion", &args.request.motion_path)) return args;
            continue;
        }
        // ★ 票 40：约束图的入口（会话持有；ADR-0011 的补记）★ —— 在这里它只影响一件事：
        // 摘要里**图那一格**的取值（没有图 = 点名的 graph=absent；有图 = graph=<sha256>）。
        // 擦洗仍然一个字节的编辑数据都不写（图也不动 —— 擦洗不是接管）。
        if (arg == "--ik-graph") {
            if (!value("--ik-graph", &args.request.ik_graph_path)) return args;
            continue;
        }
        // ★ 票 20：工程文件的四条通道（内部格式，**不进交付面** —— ADR-0010：删掉它，PMX + VMD 依然完整）★
        if (arg == "--project-load") {
            if (has_project_load) {
                args.error = true;
                args.exit_code = 2;
                args.message = "[FAIL] --project-load 给了两次（只认一个工程文件）";
                return args;
            }
            if (!value("--project-load", &args.request.project_load_path)) return args;
            has_project_load = true;
            continue;
        }
        if (arg == "--project-save") {
            if (has_project_save) {
                args.error = true;
                args.exit_code = 2;
                args.message = "[FAIL] --project-save 给了两次（只认一个输出路径）";
                return args;
            }
            if (!value("--project-save", &args.request.project_save_path)) return args;
            has_project_save = true;
            continue;
        }
        if (arg == "--project-write-motion") {
            if (has_project_motion_out) {
                args.error = true;
                args.exit_code = 2;
                args.message = "[FAIL] --project-write-motion 给了两次（只认一个输出路径）";
                return args;
            }
            if (!value("--project-write-motion", &args.request.project_motion_out)) return args;
            has_project_motion_out = true;
            continue;
        }
        if (arg == "--project-write-graph") {
            if (has_project_graph_out) {
                args.error = true;
                args.exit_code = 2;
                args.message = "[FAIL] --project-write-graph 给了两次（只认一个输出路径）";
                return args;
            }
            if (!value("--project-write-graph", &args.request.project_graph_out)) return args;
            has_project_graph_out = true;
            continue;
        }
        if (arg == "--profile") {
            if (!value("--profile", &args.request.profile)) return args;
            has_profile = true;
            continue;
        }
        if (arg == "--camera-aspect") {
            if (!value("--camera-aspect", &text)) return args;
            float aspect = 0.0f;
            if (!parse_float_arg(text, &aspect) || !(aspect > 0.0f)) {
                args.error = true;
                args.exit_code = 2;
                args.message = "[FAIL] --camera-aspect 需要一个 > 0 的数（宽/高，例如 1.6），拿到 '" + text +
                               "'：会话相机矩阵的 aspect 是渲染细节，坏值不许静默夹取";
                return args;
            }
            args.request.camera_aspect = aspect;
            has_camera_aspect = true;
            continue;
        }
        if (arg == "--start" || arg == "--end" || arg == "--frame" || arg == "--substeps") {
            if (!value(arg.c_str(), &text)) return args;
            long long number = 0;
            if (!parse_int_arg(text, &number)) {
                args.error = true;
                args.exit_code = 2;
                args.message = "[FAIL] " + arg + " 需要一个十进制整数，拿到 '" + text + "'";
                return args;
            }
            if (arg == "--start") {
                if (number < 0) {
                    args.error = true;
                    args.exit_code = 2;
                    args.message = "[FAIL] --start 不许是负数（时间轴是整数帧）";
                    return args;
                }
                has_start = true;
                args.request.start_frame = static_cast<int>(number);
            } else if (arg == "--end") {
                if (number < 0) {
                    args.error = true;
                    args.exit_code = 2;
                    args.message = "[FAIL] --end 不许是负数（时间轴是整数帧）";
                    return args;
                }
                has_end = true;
                args.request.end_frame = static_cast<int>(number);
            } else if (arg == "--frame") {
                if (number < 0) {
                    args.error = true;
                    args.exit_code = 2;
                    args.message = "[FAIL] --frame 不许是负数（时间轴是整数帧）";
                    return args;
                }
                has_frame = true;
                args.frame_hint = static_cast<int>(number);
                args.frame_given = true;
            } else {
                if (number < 1 || number > 1024) {
                    args.error = true;
                    args.exit_code = 2;
                    args.message = "[FAIL] --substeps 要在 [1, 1024] 里，拿到 '" + text + "'";
                    return args;
                }
                has_substeps = true;
                args.request.substeps = static_cast<int>(number);
            }
            continue;
        }
        if (arg == "--help" || arg == "-h") {
            args.help = true;
            continue;
        }
        if (arg == "--version" || arg == "-v" || arg == "--self-test" || arg == "--smoke-test" ||
            arg == "--python" || arg == "--screenshot" || arg == "--screenshot-size" ||
            arg == "--viewport-dump" || arg == "--viewport-render" || arg == "--rhi-probe" ||
            arg == "--viewport-shot" || arg == "--rhi" || arg == "--camera" ||
            arg == "--instances" || arg == "--viewport-size" || arg == "--viewport-print-vertices") {
            args.error = true;
            args.exit_code = 1;
            args.message = "[FAIL] " + arg +
                           " 不能与时间轴模式同时用（时间轴模式只认 --timeline-* 与它们的数据参数；"
                           "各模式见 --help）";
            return args;
        }
        args.error = true;
        args.exit_code = 2;
        args.message = "[FAIL] 未知参数：" + arg;
        return args;
    }

    // ★ 票 20：--project-load 与"会话数据"那一组**互斥**（那些值都住在工程文件里）★
    // 两个来源必然漂：文件说 profile=none 而命令行说 stable —— 谁赢都要在别处记一笔，索性拒绝。
    if (has_project_load) {
        const char *conflict = nullptr;
        if (!args.request.model_path.empty()) conflict = "--model";
        else if (!args.request.motion_path.empty()) conflict = "--motion";
        else if (!args.request.ik_graph_path.empty()) conflict = "--ik-graph";
        else if (has_start) conflict = "--start";
        else if (has_end) conflict = "--end";
        else if (has_profile) conflict = "--profile";
        else if (has_substeps) conflict = "--substeps";
        else if (has_camera_aspect) conflict = "--camera-aspect";
        else if (no_frame_cache_seen) conflict = "--no-frame-cache";
        if (conflict != nullptr) {
            args.error = true;
            args.exit_code = 2;
            args.message = std::string("[FAIL] ") + conflict +
                           " 不能与 --project-load 同时用：会话数据（模型/动作/起止帧/profile/substeps/"
                           "camera-aspect/帧缓存/约束图）**都在工程文件里**，两个来源必然漂。"
                           "要改这些值就改工程文件（例如 session.profile / scene.timeline.start），"
                           "或者用 --model/--motion 那条路重开一个会话。";
            return args;
        }
    }

    // ---- 注入（只有环境变量；值写错一律点名，不许静默忽略一个拼错的开关）----
    if (const char *corrupt = std::getenv("MMDM_TIMELINE_CACHE_CORRUPT");
        corrupt != nullptr && *corrupt != '\0') {
        args.request.cache_corrupt = corrupt;
        if (args.request.cache_corrupt != "off-by-one") {
            args.error = true;
            args.exit_code = 2;
            args.message = "[FAIL] $MMDM_TIMELINE_CACHE_CORRUPT='" + args.request.cache_corrupt +
                           "' 认不出来：只认 'off-by-one'";
            return args;
        }
    }
    if (const char *base = std::getenv("MMDM_TIMELINE_TIME_BASE"); base != nullptr && *base != '\0') {
        args.request.time_base = base;
        if (args.request.time_base != kTimeBaseInteger && args.request.time_base != kTimeBaseFloat) {
            args.error = true;
            args.exit_code = 2;
            args.message = std::string("[FAIL] $MMDM_TIMELINE_TIME_BASE='") + args.request.time_base +
                           "' 认不出来：只认 '" + kTimeBaseInteger + "' 与 '" + kTimeBaseFloat + "'";
            return args;
        }
    }
    if (const char *write = std::getenv("MMDM_TIMELINE_WRITE_EDIT"); write != nullptr && *write != '\0') {
        long long frame = 0;
        if (!parse_int_arg(write, &frame) || frame < 0) {
            args.error = true;
            args.exit_code = 2;
            args.message = std::string("[FAIL] $MMDM_TIMELINE_WRITE_EDIT='") + write +
                           "' 不是一个非负整数（它是「擦洗到哪一帧时写一个键」的帧号）";
            return args;
        }
        args.request.write_edit_frame = static_cast<int>(frame);
    }

    if (args.help) return args;
    const int mode_count = (has_dump ? 1 : 0) + (has_window ? 1 : 0) + (has_probe ? 1 : 0);
    if (mode_count == 0) {
        args.error = true;
        args.exit_code = 1;
        args.message = "[FAIL] 时间轴参数不完整：--timeline-dump <file> / --timeline-window / "
                       "--timeline-probe 三选一" +
                       (no_frame_cache_seen
                            ? std::string("（--no-frame-cache 只是开关，它自己不是模式）")
                            : std::string());
        return args;
    }
    if (mode_count > 1) {
        args.error = true;
        args.exit_code = 1;
        args.message = "[FAIL] 时间轴的三个模式一次只能用一个（--timeline-dump / --timeline-window / "
                       "--timeline-probe）";
        return args;
    }
    args.mode = has_dump ? TimelineMode::Dump : (has_window ? TimelineMode::Window : TimelineMode::Probe);

    if (args.mode == TimelineMode::Dump && args.request.model_path.empty() &&
        args.request.project_load_path.empty()) {
        args.error = true;
        args.exit_code = 1;
        args.message = "[FAIL] --timeline-dump 需要 --model <pmx>（或者 --project-load <file.json>）："
                       "骨/顶点指纹来自求值器自己的蒙皮结果，没有模型就没有数据";
        return args;
    }
    if (args.mode == TimelineMode::Window) {
        if (has_scrub || has_play) {
            args.error = true;
            args.exit_code = 1;
            args.message = "[FAIL] --timeline-scrub / --timeline-play 只在 --timeline-dump（数据路径）与 "
                           "--timeline-probe（脚本）下有意义：真窗口里是**人**在拖滑块";
            return args;
        }
    }
    if (args.mode == TimelineMode::Probe) {
        for (const TimelineRequestStep &step : args.request.steps) {
            if (step.kind == TimelineStepKind::Play) {
                args.error = true;
                args.exit_code = 1;
                args.message = "[FAIL] --timeline-play 只在 --timeline-dump 下有意义"
                               "（探针自己的播放脚本是固定的 play/tick/tick/pause/tick）";
                return args;
            }
        }
    }
    if (args.mode == TimelineMode::Dump && args.request.steps.empty()) {
        // 默认：只擦一帧（--frame，默认 = --start）。DRY：一条请求也要走同一套 go_to。
        TimelineRequestStep step;
        step.kind = TimelineStepKind::Scrub;
        step.first = static_cast<FrameIndex>(has_frame ? args.frame_hint : args.request.start_frame);
        step.last = step.first;
        args.request.steps.push_back(step);
    }
    if (args.mode != TimelineMode::Dump && has_end) {
        // --end 在窗口/探针下也是有用的（时间轴的范围），这里只是把它说清楚：它是范围不是"擦到"。
    }
    if (has_substeps && args.request.profile == "none") {
        args.error = true;
        args.exit_code = 2;
        args.message = "[FAIL] --substeps 需要一份真的物理 profile：--profile none 时没有步进器，"
                       "一个子步都不会走（结果与不给 --substeps 逐位相同）—— 给 --profile <name|path>，"
                       "或者去掉 --substeps。rc=2 是判定，不是「跑完了」。";
        return args;
    }
    return args;
}

namespace {

// ---- --timeline-probe：控件那半的无头探针 ----
struct WidgetLine {
    bool ok = false;
    std::string line;
};

WidgetLine find_named(const QMainWindow &window, const char *name, const char *what) {
    WidgetLine out;
    const QString object_name = QString::fromUtf8(name);
    QObject *found = window.findChild<QObject *>(object_name);
    if (found == nullptr) {
        out.line = std::string("[FAIL]   ") + name + " [" + what +
                   "]: 按 objectName 找不到这个控件（被删了 / 被改名了 / 没挂到窗口这棵树上？）";
        return out;
    }
    QString extra;
    if (QLabel *label = qobject_cast<QLabel *>(found)) extra = QString::fromUtf8("text='%1'").arg(label->text());
    if (QToolButton *button = qobject_cast<QToolButton *>(found)) {
        extra = QString::fromUtf8("text='%1'").arg(button->text());
    }
    if (QSlider *slider = qobject_cast<QSlider *>(found)) {
        extra = QString::fromUtf8("value=%1 range=[%2..%3]")
                    .arg(slider->value())
                    .arg(slider->minimum())
                    .arg(slider->maximum());
    }
    out.ok = true;
    out.line = std::string("[OK]   ") + name + " [" + what + "]: found=1 " + extra.toStdString();
    return out;
}

int run_probe(const TimelineArgs &args, int argc, char **argv) {
    QApplication app(argc, argv);
    MainWindow window;
    window.show();
    app.processEvents(QEventLoop::AllEvents, 50);

    const QString report = smoke_report(window);
    if (!report.isEmpty()) {
        std::fprintf(stderr, "%s\n", qPrintable(report));
        std::fprintf(stderr, "[FAIL] gui timeline probe: 外壳冒烟先红了，探针没有意义（rc=1）\n");
        std::fflush(stderr);
        return 1;
    }
    TimelinePanel *panel = window.timeline();
    if (panel == nullptr) {
        std::fprintf(stderr, "[FAIL] gui timeline probe: 主窗口里找不到 objectName=mmdm_timeline 的控件\n");
        return 1;
    }

    std::unique_ptr<TimelineSession> session;
    std::vector<FrameIndex> script;
    for (const TimelineRequestStep &step : args.request.steps) script.push_back(step.first);
    if (script.empty()) script.push_back(static_cast<FrameIndex>(args.request.start_frame));

    if (!args.request.model_path.empty()) {
        std::string error;
        session = std::make_unique<TimelineSession>();
        if (!session->open(args.request, &error)) {
            std::fprintf(stderr, "%s\n", error.c_str());
            std::fprintf(stderr, "[FAIL] gui timeline probe: 会话起不来（见上面点名，rc=1）\n");
            std::fflush(stderr);
            return 1;
        }
        const TimelineRun &meta = session->meta();
        panel->attach_session(session.get(), meta.start_frame, meta.end_frame,
                              static_cast<int>(script.front()));
        std::printf("[INFO] gui timeline probe: 会话已装载（model='%s' frames %d..%d profile=%s "
                    "frame_cache=%s）\n",
                    meta.model_name.c_str(), meta.start_frame, meta.end_frame, meta.profile.c_str(),
                    meta.frame_cache ? "on" : "off");
    } else {
        panel->set_range(args.request.start_frame,
                         args.request.end_frame >= 0 ? args.request.end_frame : args.request.start_frame);
        std::printf("[INFO] gui timeline probe: 没有 --model ⇒ 只验控件的游标/播放逻辑（帧号与时刻照样是真的）\n");
    }
    const std::vector<std::pair<std::string, std::string>> widgets = {
        {"mmdm_timeline", "时间轴控件（票 13 的占位在这里被换成真的）"},
        {TimelinePanel::kPlayName, "播放/暂停按钮"},
        {TimelinePanel::kSliderName, "逐帧擦洗滑块"},
        {TimelinePanel::kFrameName, "帧号标签"},
        {TimelinePanel::kTimeName, "时刻标签（帧号 -> 秒的有理数映射）"},
        {TimelinePanel::kDataName, "数据行（帧号 / cache / 指纹）"},
    };
    int missing = 0;
    for (const auto &entry : widgets) {
        const WidgetLine line = find_named(window, entry.first.c_str(), entry.second.c_str());
        std::printf("%s\n", line.line.c_str());
        if (!line.ok) missing++;
    }
    if (missing != 0) {
        std::fprintf(stderr, "[FAIL] gui timeline probe: %d/%zu 个时间轴子控件没通过（rc=1）\n", missing,
                     widgets.size());
        std::fflush(stderr);
        return 1;
    }

    std::printf("[INFO] gui timeline probe: 下面逐条给出每一步**实际显示的数据**（每行就是这一步面板上"
                "真的写着的东西；期望值由外面的测试判，探针只报事实）\n");
    std::printf("[STEP] 开场（附上会话时就已经擦到脚本第一帧）\n");
    std::printf("%s\n", qPrintable(panel->report_line()));
    std::printf("[STEP] set_frame(%d)\n", static_cast<int>(script.front()));
    panel->set_frame(static_cast<int>(script.front()));
    std::printf("%s\n", qPrintable(panel->report_line()));
    for (std::size_t i = 1; i < script.size(); i++) {
        std::printf("[STEP] set_frame(%d)\n", static_cast<int>(script[i]));
        panel->set_frame(static_cast<int>(script[i]));
        std::printf("%s\n", qPrintable(panel->report_line()));
    }
    std::printf("[STEP] play()\n");
    panel->play();
    std::printf("%s\n", qPrintable(panel->report_line()));
    for (int tick = 1; tick <= 2; tick++) {
        std::printf("[STEP] tick() #%d\n", tick);
        panel->tick();
        std::printf("%s\n", qPrintable(panel->report_line()));
    }
    std::printf("[STEP] pause()\n");
    panel->pause();
    std::printf("%s\n", qPrintable(panel->report_line()));
    std::printf("[STEP] tick()（暂停之后必须**不**推进）\n");
    panel->tick();
    std::printf("%s\n", qPrintable(panel->report_line()));
    std::printf("[STEP] set_frame(%d)（回到起点）\n", static_cast<int>(script.front()));
    panel->set_frame(static_cast<int>(script.front()));
    std::printf("%s\n", qPrintable(panel->report_line()));

    if (session != nullptr) {
        std::printf("[INFO] gui timeline probe: 会话侧 evaluation=%lld cache hits=%lld misses=%lld "
                    "rewinds=%lld（控件只读会话，一次写路径都没有）\n",
                    session->evaluations(), session->cache_hits(), session->cache_misses(),
                    session->rewinds());
    }
    std::printf("[OK] gui timeline probe: 控件这半按 objectName 全在，游标/播放暂停/擦洗都跑过了（rc=0）\n");
    std::fflush(stdout);
    return 0;
}

// ---- --timeline-window：真窗口（手工）----
int run_window_mode(const TimelineArgs &args, int argc, char **argv) {
    QApplication app(argc, argv);
    MainWindow window;
    TimelinePanel *panel = window.timeline();
    if (panel == nullptr) {
        std::fprintf(stderr, "[FAIL] gui timeline window: 主窗口里找不到 objectName=mmdm_timeline 的控件\n");
        return 1;
    }
    std::unique_ptr<TimelineSession> session;
    if (!args.request.model_path.empty()) {
        std::string error;
        session = std::make_unique<TimelineSession>();
        if (!session->open(args.request, &error)) {
            std::fprintf(stderr, "%s\n", error.c_str());
            std::fprintf(stderr, "[FAIL] gui timeline window: 会话起不来（见上面点名，rc=1）\n");
            std::fflush(stderr);
            return 1;
        }
        for (const std::string &line : session->log()) std::printf("%s\n", line.c_str());
        const TimelineRun &meta = session->meta();
        const int initial = args.frame_given ? args.frame_hint : meta.start_frame;
        panel->attach_session(session.get(), meta.start_frame, meta.end_frame, initial);
        std::printf("[INFO] gui timeline window: model='%s' frames %d..%d profile=%s(%s) substeps=%d\n",
                    meta.model_name.c_str(), meta.start_frame, meta.end_frame, meta.profile.c_str(),
                    meta.profile_origin.c_str(), meta.substeps);
    } else {
        panel->set_range(args.request.start_frame, args.request.start_frame);
        std::printf("[INFO] gui timeline window: 没有 --model ⇒ 只有游标（装载路径是票 20 的活）\n");
    }
    window.show();
    settle(app);
    std::printf("%s\n", qPrintable(panel->report_line()));

    if (!args.shot_path.isEmpty()) {
        // 请求尺寸用票 28 的默认值（1280x800）：窗口的实际宽度会被控件的最小宽度撑开，而 PNG 的宽高
        // 必须等于**请求的尺寸**才可核对（capture_screenshot 会把画面缩到请求尺寸，并在报告里
        // 如实打 scaled=1）。
        ScreenshotRequest request;
        request.path = args.shot_path;
        request.width = kDefaultScreenshotWidth;
        request.height = kDefaultScreenshotHeight;
        const ScreenshotOutcome shot = capture_screenshot(window, request);
        if (!shot.ok) {
            std::fprintf(stderr, "%s\n", qPrintable(shot.failure));
            std::fprintf(stderr, "[FAIL] gui timeline window: 截图失败（窗口本身是好的，见上一行）\n");
            return 1;
        }
        std::printf("%s\n", qPrintable(shot.line));
        std::printf("[INFO] 这不是验收（验收 = --timeline-dump/--timeline-probe）：这张 PNG 只用来"
                    "「看起来对」地核对时间轴控件。\n");
        std::fflush(stdout);
        // 给了 --timeline-shot 就是"拍一张就退出"（与 --viewport-render --viewport-shot 同一条形状：
        // 没有人会来关这个窗口，exec() 会永远等下去）。不给它在窗口里等人操作。
        return 0;
    }
    std::fflush(stdout);
    return app.exec();   // 人拖滑块 / 点播放（真窗口手工那半）
}

}  // namespace

int run_timeline_mode(const TimelineArgs &args, int argc, char **argv) {
    if (args.mode == TimelineMode::Dump) {
        // 数据路径**不需要** QApplication：不建窗口、不建控件，纯求值 + JSON（无头友好）。
        const TimelineRun run = run_timeline(args.request);
        const std::string json = timeline_run_json(run);
        std::string error;
        if (run.ok || !run.samples.empty()) {
            // 注意：即使判成红（例如注入让擦洗写了编辑数据）也把 JSON 落下来 —— 它就是"红在哪"的字据。
            if (!write_text_file(args.dump_path, json, &error)) {
                std::fprintf(stderr, "%s\n", error.c_str());
                return 1;
            }
        }
        std::printf("%s", timeline_run_summary(run).c_str());
        if (!run.ok) {
            std::fprintf(stderr, "%s\n", run.error.c_str());
            std::fprintf(stderr, "[FAIL] gui timeline dump: 上面点名的那条不变量没过（rc=1；JSON 仍然落在 %s，"
                                 "它就是红在哪里的字据）\n",
                         native(args.dump_path).c_str());
            std::fflush(stderr);
            return 1;
        }
        const TimelineFrameSample &last = run.samples.back();
        std::printf("[OK] gui timeline dump: path=%s model='%s' motion=%s frames %d..%d fps=%d "
                    "requests=%zu evaluations=%lld cache_hits=%lld cache_misses=%lld rewinds=%lld "
                    "frame_cache=%s edit_unchanged=%s edit_records=%lld bytes=%zu\n",
                    native(args.dump_path).c_str(), run.model_name.c_str(),
                    run.motion_path.empty() ? "<none>" : run.motion_path.c_str(), run.start_frame,
                    run.end_frame, run.fps, run.samples.size(), run.evaluations, run.cache_hits,
                    run.cache_misses, run.rewinds, run.frame_cache ? "on" : "off",
                    run.edit_unchanged ? "true" : "false", run.edit_records_after, json.size());
        std::printf("[INFO] gui timeline dump: 最后一个请求 frame=%d fingerprint=%s bone=%s vertex=%s "
                    "cache=%s（这三条指纹就是「它实际会拿去显示的那份数据」）\n",
                    static_cast<int>(last.frame), last.frames.fingerprint.c_str(),
                    last.frames.bone_sha256.c_str(), last.frames.vertex_sha256.c_str(), last.cache.c_str());
        std::printf("[INFO] gui timeline dump: 帧号 -> 时刻 = 帧号/%d（有理数，绝不做浮点累加）；"
                    "越界/坏参数一律点名，不静默夹取。\n",
                    run.fps);
        // ★ 票 34：会话相机 ★ 它由「场景相机轨 + 帧号」现算（不许存两份）；视口与拾取用的是同一台。
        std::printf("[INFO] gui timeline dump: 会话相机：camera_track_source=%s camera_keyframes=%zu "
                    "camera_aspect=%s；最后一个请求 frame=%d source=%s from_track=%s eye=(%s, %s, %s) "
                    "camera_matrix_sha256=%s\n",
                    run.camera_track_source.empty() ? "<none>" : run.camera_track_source.c_str(),
                    run.camera_keyframes, json::number(run.camera_aspect).c_str(),
                    static_cast<int>(last.camera.camera.frame), last.camera.source.c_str(),
                    last.camera.from_track ? "true" : "false", json::number(last.camera.camera.eye.x).c_str(),
                    json::number(last.camera.camera.eye.y).c_str(),
                    json::number(last.camera.camera.eye.z).c_str(), last.camera_matrix_sha256.c_str());
        std::fflush(stdout);
        return 0;
    }
    if (args.mode == TimelineMode::Probe) return run_probe(args, argc, argv);
    return run_window_mode(args, argc, argv);
}

}  // namespace gui
}  // namespace mmdm
