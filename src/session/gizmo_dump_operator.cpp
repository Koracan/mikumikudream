//   手柄那一族的**读数**：在一个自己开的无窗口会话上按顺序跑一串手柄操作器（一条 --op 一个），
//   把这一跑的每一步结果整份写成一个 JSON 报告，并报出它写出的那份文件的**身份**
//   （路径 / 字节数 / sha256）。
//
//   它从前是窗口程序的一条内部入口（gui/entries.cpp 的 gizmo_dump + gui/gizmo_cli.cpp 的
//   GizmoMode::Dump 那一支）。为什么搬到这里：算这条读数的代码早就不在界面层了（parse_gizmo_op /
//   run_gizmo_session / gizmo_run_json 全都住这个不链 Qt 的库），界面层那一支只做了三件事 ——
//   把参数翻成 GizmoSessionRequest、把报告的字节写进文件、把那句人话印出来。于是任何读它的判据都得
//   为一个像素都不画的读数起一个 Qt 进程。
//
//   为什么工厂住会话这一侧（src/session）而不是 src/eval：src/session/CMakeLists.txt 让 mmdm_session
//   链 mmdm_eval —— 一个去调 session/gizmo_session.h 符号的工厂如果住 src/eval，那条边就回过头来成了
//   库循环（与 src/session/beat_schedule_operator.cpp、src/session/timeline_dump_operator.cpp 同一个理由）。
//
//   为什么是**内部**算子（OperatorVisibility::Internal）：它是自检 / 验收器械（判据按名调它），照样注册、
//   照样可被点名调用，只是不进用户的清单。先例：src/eval/ik_takeover_probe_operator.cpp。
//
//   参数的名字 / 必填 / 收不收值 / 可不可重复 / 顺序**逐字沿用**入口那一份声明（gui/entries.cpp 的
//   gizmo_dump 那一行 + gui/param_groups.cpp 那三层）：于是把启动器从窗口那个程序换成命令行那个程序，
//   命令行只需要换程序名（argv 逐字不变）。说明文本是这里重写的（入口那份随入口一起走）。
//
//   出口形状：**整份 dump 走文件**（--output 照旧），不进答案的数据那一半（这一份可能很大）——
//   answer_carries_data 是 false，答案里报出的是那几份文件的身份（OperatorResult::outputs）：
//   前端拿它对账盘上那份，"输出目录里现成的那个文件就算结果"在并发或残留时会安装到别人的中间态。
//   同一份对象只有**一条被读的渲染路径**：判据读那份文件，不拿答案与文件互相对账。
//
//   参数 -> GizmoSessionRequest 的映射与那几处具名拒绝逐条照 gui/gizmo_cli.cpp 的 gizmo_request_from
//   （第 152 行起）：收下却不用的参数、静默退回缺省的参数，在这里一处都不许有。
#include "io/json_writer.h"
#include "operators/registry.h"
#include "report/digest.h"
#include "session/gizmo_session.h"
#include "session/timeline_internal.h"   // write_binary_file：这个库把字节放到盘上的**那一条**路

#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <string>
#include <system_error>
#include <vector>

namespace mmdm {
namespace {

using gui::GizmoOp;
using gui::GizmoRun;
using gui::GizmoSessionRequest;
using gui::gizmo_op_syntax_text;
using gui::gizmo_run_json;
using gui::gizmo_run_summary;
using gui::kEditOperatorName;
using gui::kPreviewExport;
using gui::kPreviewRealTime;
using gui::parse_gizmo_op;
using gui::run_gizmo_session;
using gui::WorldStartPoint;
using gui::world_start_point_for;

bool parse_int(const std::string& text, long long& out) {
    if (text.empty()) return false;
    char* end = nullptr;
    const long long value = std::strtoll(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0') return false;
    out = value;
    return true;
}

bool parse_float(const std::string& text, float& out) {
    if (text.empty()) return false;
    char* end = nullptr;
    const float value = std::strtof(text.c_str(), &end);
    if (end == nullptr || *end != '\0') return false;
    out = value;
    return true;
}

std::string value_of(const Params& params, const char* name) {
    const auto it = params.find(name);
    return it == params.end() ? std::string() : it->second;
}

bool names(const Params& params, const char* name) { return params.find(name) != params.end(); }

//   可重复的那一条参数：命令行前端按**给的顺序**把几次连成一份（换行分隔），这里按换行拆回去。
//   端口与 python 那两个前端手里只有一个字符串 ⇒ 它们给的就是一条 op（能用；本条不为它们造数组）。
std::vector<std::string> split_lines(const std::string& text) {
    std::vector<std::string> out;
    std::size_t begin = 0;
    while (begin <= text.size()) {
        const std::size_t newline = text.find('\n', begin);
        out.push_back(text.substr(begin, newline == std::string::npos ? std::string::npos : newline - begin));
        if (newline == std::string::npos) break;
        begin = newline + 1;
    }
    return out;
}

//   --viewport-size 的**形状与上界**：照 gui/screenshot.cpp 的 parse_screenshot_size（入口那一份住
//   界面层、链 QString，会话这一侧 include 不到它）。那一条默认值不在这里写第二遍：
//   GizmoSessionRequest 自己的缺省字段就是 1280x800（与 screenshot.h 那两个常量同一个数）。
//   上界这一个数今天在界面层那份尺寸校验（gui/screenshot.cpp 的 kMaxScreenshotSide）也有一份；等那条入口
//   删掉之后留下来的就是这一份 —— 那个头链 Qt，这个库 include 不到，这是它与入口唯一的一处重复。
constexpr int kMaxViewportSide = 16384;

bool parse_viewport_size(const std::string& text, int* width, int* height, std::string* why) {
    const auto refuse = [&](const std::string& detail) {
        *why = "gizmo_dump --viewport-size " + text + ": " + detail;
        return false;
    };
    const std::string shape = "decimal integers in WxH form (for example 1280x800)";
    std::size_t separator = std::string::npos;
    int separators = 0;
    for (std::size_t i = 0; i < text.size(); i++) {
        if (text[i] != 'x' && text[i] != 'X') continue;
        separator = i;
        separators++;
    }
    if (separators != 1 || separator == 0 || separator + 1 == text.size()) {
        return refuse(shape);
    }
    long long parsed_width = 0;
    long long parsed_height = 0;
    if (!parse_int(text.substr(0, separator), parsed_width) ||
        !parse_int(text.substr(separator + 1), parsed_height)) {
        return refuse(shape);
    }
    if (parsed_width <= 0 || parsed_height <= 0) {
        return refuse("width and height must both be > 0 (0 and negatives cannot produce a picture)");
    }
    if (parsed_width > kMaxViewportSide || parsed_height > kMaxViewportSide) {
        return refuse("the upper bound is " + std::to_string(kMaxViewportSide) +
                      " (anything larger is usually a typo'd zero)");
    }
    *width = static_cast<int>(parsed_width);
    *height = static_cast<int>(parsed_height);
    return true;
}

//   参数 -> 这一跑的请求。空 = 收下了；非空 = **点名拒绝**的那一句（什么都没做）。
//   逐条照 gui/gizmo_cli.cpp 的 gizmo_request_from：顺序也照它（拒绝先说的那一句不同会让同一份坏输入
//   在两个入口上给两句理由），并且一条都不静默退回缺省。
std::string request_from_params(const Params& params, GizmoSessionRequest& request) {
    if (names(params, "op")) {
        for (const std::string& text : split_lines(value_of(params, "op"))) {
            GizmoOp op;
            std::string why;
            if (!parse_gizmo_op(text, &op, &why)) {
                //   语法文本不是第二份手抄：报错里印的那一段与入口参数表里的是同一个函数的产物。
                return "gizmo_dump --op " + text + ": " + why + " (syntax: " + gizmo_op_syntax_text() +
                       "); nothing was done";
            }
            request.ops.push_back(op);
        }
    }
    if (names(params, "radius")) {
        const std::string text = value_of(params, "radius");
        if (!parse_float(text, request.radius) || !(request.radius > 0.0f)) {
            return "gizmo_dump needs a number above zero after --radius, got '" + text + "'; nothing was done";
        }
    }
    if (names(params, "preview")) {
        //   世界的起点：两个名字由**那一处**判定（world_start_point_for），这里只把不认识的名字点名拒绝。
        //   不退回缺省 —— 拼错一个字母就静默按导出预览跑，调用方会以为自己跑的是实时预览那一份。
        const std::string text = value_of(params, "preview");
        WorldStartPoint point = WorldStartPoint::StartFrame;
        if (!world_start_point_for(text, &point)) {
            return "gizmo_dump needs --preview " + std::string(kPreviewExport) + " or " + kPreviewRealTime +
                   " (the two starting points of the world), got '" + text + "'; nothing was done";
        }
        request.preview = text;
    }
    if (names(params, "model")) request.model_path = value_of(params, "model");
    if (names(params, "motion")) request.motion_path = value_of(params, "motion");
    if (names(params, "profile")) request.profile = value_of(params, "profile");
    if (names(params, "ik-graph")) request.ik_graph_path = value_of(params, "ik-graph");
    if (names(params, "start") || names(params, "end") || names(params, "frame") || names(params, "substeps")) {
        for (const char* const name : {"start", "end", "frame", "substeps"}) {
            if (!names(params, name)) continue;
            const std::string text = value_of(params, name);
            long long number = 0;
            if (!parse_int(text, number)) {
                return "gizmo_dump needs a decimal integer after --" + std::string(name) + ", got '" + text +
                       "'; nothing was done";
            }
            if (std::string(name) == "start") request.start_frame = static_cast<int>(number);
            if (std::string(name) == "end") request.end_frame = static_cast<int>(number);
            if (std::string(name) == "frame") request.frame = static_cast<int>(number);
            if (std::string(name) == "substeps") request.substeps = static_cast<int>(number);
        }
    }
    if (names(params, "viewport-size")) {
        std::string why;
        if (!parse_viewport_size(value_of(params, "viewport-size"), &request.width, &request.height, &why)) {
            return why + "; nothing was done";
        }
    }
    //   --frame 不点名时就是这一跑的起始帧（与入口那一条同义，不是"第 0 帧"）。
    if (!names(params, "frame")) request.frame = request.start_frame;
    if (request.start_frame < 0) {
        return "gizmo_dump does not take a negative --start (frames are whole frames), got " +
               std::to_string(request.start_frame) + "; nothing was done";
    }
    return {};
}

//   写文件那一步（照入口今天那一支）：同一份字节，交给这个库把字节放到盘上的**那一条**路
//  （timeline_detail::write_binary_file：路径按 UTF-8 走 u8path，非 ASCII 路径在 Windows 上也开得起来）。
bool write_product(const std::string& path, const std::string& text, const char* what, std::string* problem) {
    std::string error;
    if (!gui::timeline_detail::write_binary_file(path, text.data(), text.size(), &error)) {
        *problem = std::string("gizmo_dump: ") + error;
        return false;
    }
    //   刚写下去的那份必须真的落在盘上，而且是**这么多**字节：报出身份以前先自己核一遍，
    //   否则答案里那一格就成了第二份"我以为写成了"的声明（入口那一支没有这一问，它只印人话）。
    std::error_code fs_error;
    const auto on_disk = std::filesystem::file_size(std::filesystem::u8path(path), fs_error);
    if (fs_error || on_disk != text.size()) {
        *problem = std::string("gizmo_dump wrote '") + path + "' but the " + what + " on disk is " +
                   (fs_error ? std::string("unreadable (" + fs_error.message() + ")")
                             : std::to_string(on_disk) + " bytes") +
                   " while the report it wrote is " + std::to_string(text.size()) + " bytes";
        return false;
    }
    return true;
}

void push_lines(const std::string& text, std::vector<std::string>& out) {
    for (const std::string& line : split_lines(text)) {
        if (!line.empty()) out.push_back(line);
    }
}

std::string radius_help() {
    //   帮助句里的默认值**不是**第二份字面量：它从拾取自己那一格取（与 gui/entries.cpp 同一处来源）。
    return "bone capsule radius in MMD units (default " + json::number(GizmoSessionRequest().radius) + ")";
}

std::string preview_help() {
    return std::string("which preview this session is in: '") + kPreviewExport +
           "' runs the world continuously from the start frame to the frame asked for (bit-for-bit reproducible;"
           " what delivery and criteria read), '" + kPreviewRealTime +
           "' continues from the state it has and no scrub resets it, backwards included (the one you look at)."
           " Not given: the export preview (this run opens its own session: there is no host's live cell to read)";
}

std::string viewport_size_help() {
    //   那一对默认像素同样不是第二份字面量：它从这一族请求自己的缺省字段取。
    char buffer[240];
    const GizmoSessionRequest request;
    std::snprintf(buffer, sizeof(buffer),
                  "the viewport pixels as WxH, both sides above zero (default %dx%d); assembly and picking read"
                  " this one pair",
                  request.width, request.height);
    return std::string(buffer);
}

}  // namespace

Operator make_gizmo_dump_operator() {
    Operator op;
    op.name = "gizmo_dump";
    op.visibility = OperatorVisibility::Internal;   // 验收器械：注册、可点名调用，不进帮助与搜索
    op.summary =
        "run a string of gizmo operators (pick / select / hit / drag / grab / scrub / keypose / setkey / delkey /"
        " undo / redo) over one session with no window and write every result as one JSON report: each operator's"
        " verdict, the bone it picked, its transform digest, the key-space numbers handed to the write-back, the"
        " undo stack and the digests before and after; the answer names the file it wrote (path, bytes, sha256)"
        " instead of carrying the report";
    op.params = {
        {"output", true, true, "where the JSON report is written", "", ParamType::Text},
        {"ik-graph-out", false, true,
         "write this session's constraint graph here after the run (refused by name when the session holds no"
         " graph)", "", ParamType::Text},
        //   可重复的那一条：它是 argv 上唯一能给多次的参数，而"它能给几次"是**声明**说的（见
        //   OperatorParam::repeatable），命令行前端照它累积、按给的顺序交给这一跑。
        {"op", true, true,
         "one gizmo operator; give this parameter again for the next one and they run in the order written; " +
             gizmo_op_syntax_text(),
         "", ParamType::Text, /*repeatable=*/true},
        {"frame", false, true, "the frame this run evaluates (default: the start frame)", "", ParamType::Integer},
        {"radius", false, true, radius_help(), "", ParamType::Number},
        {"preview", false, true, preview_help(), "", ParamType::Text},
        {"model", false, true,
         "the model (.pmx) the geometry comes from; the evaluator's own skinning produces every vertex, normal and"
         " bone position this run reports", "", ParamType::Text},
        {"motion", false, true,
         "the motion (.vmd) to play; a camera track inside it is the session's camera source too", "",
         ParamType::Text},
        {"start", false, true,
         "the first frame of the range this run evaluates (default: the session request's own start frame)", "",
         ParamType::Integer},
        {"profile", false, true,
         "the physics profile by name or path, or none for pure FK/IK with no stepping at all", "",
         ParamType::Text},
        {"substeps", false, true,
         "physics substeps per frame; not given means the profile's own default, and a profile of none steps"
         " nothing at all", "", ParamType::Integer},
        {"end", false, true, "the last frame of the range (default: the motion's last frame)", "",
         ParamType::Integer},
        {"ik-graph", false, true,
         "the constraint graph (.ikgraph) this session holds; without it there is no IK grab takeover", "",
         ParamType::Text},
        {"viewport-size", false, true, viewport_size_help(), "", ParamType::Text},
    };
    op.answer_carries_data = false;
    op.execute = [](const Params& params) -> OperatorResult {
        OperatorResult result;
        const auto output = params.find("output");
        if (output == params.end() || output->second.empty()) {
            result.refuse("gizmo_dump requires --output <file>");
            return result;
        }
        GizmoSessionRequest request;
        if (const std::string problem = request_from_params(params, request); !problem.empty()) {
            result.refuse(problem);
            return result;
        }

        const GizmoRun run = run_gizmo_session(request);
        const std::string json = gizmo_run_json(run);
        //   这一跑每一步的读数（会话层自己那份渲染：逐 op 一行 + 会话的日志行）。
        push_lines(gizmo_run_summary(run), result.log);

        //   入口那条路在"跑红了但请求里有东西"时照样把 JSON 落下去（那是它红在哪里的证据）。
        std::string write_problem;
        if (!write_product(output->second, json, "report", &write_problem)) {
            result.log.push_back(log_line(LogLevel::Fail, write_problem));
            result.ok = false;
            return result;
        }
        OperatorOutput product;
        product.role = "gizmo_dump";
        product.path = output->second;
        product.bytes = static_cast<long long>(json.size());
        product.sha256 = sha256_of_text(json);
        result.outputs.push_back(product);
        result.log.push_back(log_line(LogLevel::Info, "gizmo dump: the JSON landed in '" + output->second +
                                                          "' (schema " + std::string(gui::kGizmoSchema) + ")"));
        //   约束图那一份产物：它排在 JSON 之后、判定之前（入口那一支就是这个次序），没图时**一个字节都不写**。
        const auto graph_out = params.find("ik-graph-out");
        if (graph_out != params.end() && !graph_out->second.empty()) {
            if (run.ik_graph_text.empty()) {
                result.log.push_back(log_line(
                    LogLevel::Fail,
                    "gizmo dump: --ik-graph-out named that the constraint graph is to be saved, but this session"
                    " has no graph (--ik-graph was not given) => not one byte was written"));
                result.ok = false;
                return result;
            }
            std::string graph_problem;
            if (!write_product(graph_out->second, run.ik_graph_text, "constraint graph", &graph_problem)) {
                result.log.push_back(log_line(LogLevel::Fail, graph_problem));
                result.ok = false;
                return result;
            }
            OperatorOutput graph;
            graph.role = "ik_graph";
            graph.path = graph_out->second;
            graph.bytes = static_cast<long long>(run.ik_graph_text.size());
            graph.sha256 = run.ik_graph_text_sha256;
            result.outputs.push_back(graph);
            result.log.push_back(log_line(LogLevel::Info,
                                          "gizmo dump: the constraint graph of the session (" +
                                              std::to_string(run.ik_graph_text.size()) + " bytes, sha256=" +
                                              run.ik_graph_text_sha256 + ") landed in '" + graph_out->second + "'"));
        }
        if (!run.ok) {
            result.ok = false;
            if (!run.error.empty()) result.log.push_back(log_line(LogLevel::Fail, run.error));
            return result;
        }

        //   这一跑跑的是哪一份预览由它自己报出来（两格取自会话自己的读数）：两种模式各跑一遍同一个脚本时，
        //   "这次跑的是哪一份"就在这一行里读，不必从别处推。
        char summary[1024];
        std::snprintf(summary, sizeof(summary),
                      "gizmo dump: wrote '%s' (%lld bytes, sha256 %s) | model='%s' frame=%d/%d..%d viewport=%dx%d"
                      " ops=%d write_back_operator=%s preview=%s world_start=%s",
                      output->second.c_str(), static_cast<long long>(json.size()),
                      product.sha256.c_str(), run.model_name.c_str(), run.frame, run.start_frame, run.end_frame,
                      run.width, run.height, static_cast<int>(run.results.size()), kEditOperatorName,
                      run.preview.c_str(), run.world_start.c_str());
        result.log.push_back(log_line(LogLevel::Ok, summary));
        result.ok = true;
        return result;
    };
    return op;
}

}  // namespace mmdm

namespace {
const bool k_gizmo_dump_registered = mmdm::add_operator(mmdm::make_gizmo_dump_operator());
}  // namespace
