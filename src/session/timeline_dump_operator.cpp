//   时间轴那一条**读数**：把这一跑会显示的那份数据整份写成一个 JSON 报告，并报出它写出的那份文件的
//   **身份**（路径 / 字节数 / sha256）。
//
//   它从前是窗口程序的一条内部入口（gui/entries.cpp 的 timeline_dump + gui/timeline_cli.cpp 的
//   TimelineMode::Dump 那一支）。为什么搬到这里：算这条读数的代码早就不在界面层了（run_timeline /
//   timeline_run_json 都住这个不链 Qt 的库），界面层那一支只做了三件事 —— 把参数翻成 TimelineRequest、
//   把报告的字节写进文件、把那句人话印出来。于是任何读它的判据都得为一个像素都不画的读数起一个 Qt 进程。
//
//   为什么工厂住会话这一侧（src/session）而不是 src/eval：src/session/CMakeLists.txt 让 mmdm_session 链
//   mmdm_eval —— 一个去调 session/timeline.h 符号的工厂如果住 src/eval，那条边就回过头来成了库循环
//   （与 src/session/beat_schedule_operator.cpp 同一个理由）。
//
//   为什么是**内部**算子（OperatorVisibility::Internal）：它是自检 / 验收器械（判据按名调它），照样注册、
//   照样可被点名调用，只是不进用户的清单。先例：src/eval/ik_takeover_probe_operator.cpp。
//
//   参数的名字 / 必填 / 收不收值 / 取值闭集**逐字沿用**入口那一份声明（gui/entries.cpp 的 timeline_dump
//   那一行 + gui/param_groups.cpp 那六层）：于是把启动器从窗口那个程序换成命令行那个程序，命令行只需要
//   换程序名。说明文本是这里重写的（入口那份随入口一起走）。
//
//   出口形状：**整份 dump 走文件**（--output 照旧），不进答案的数据那一半（这一份可能很大）——
//   answer_carries_data 是 false，答案里报出的是那份文件的身份（OperatorResult::outputs）：
//   前端拿它对账盘上那份，"输出目录里现成的那个文件就算结果"在并发或残留时会安装到别人的中间态。
//   同一份对象只有**一条被读的渲染路径**：判据读那份文件，不拿答案与文件互相对账。
//
//   参数 -> TimelineRequest 的映射与那几处具名拒绝逐条照 gui/timeline_cli.cpp 的 timeline_args_from_entry
//   （第 97 行起）：收下却不用的参数、静默退回缺省的参数，在这里一处都不许有。
#include "core/switch.h"   // 开关型参数（--no-frame-cache）：判定与写回读的是同一张拼法表
#include "io/json_writer.h"
#include "operators/registry.h"
#include "report/digest.h"
#include "session/timeline.h"
#include "session/timeline_internal.h"   // write_binary_file：这个库把字节放到盘上的**那一条**路

#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <string>
#include <system_error>
#include <vector>

namespace mmdm {
namespace {

using gui::kTimeBaseFloat;
using gui::kTimeBaseInteger;
using gui::run_timeline;
using gui::TimelineRequest;
using gui::TimelineRequestStep;
using gui::TimelineRun;
using gui::TimelineStepKind;
using gui::timeline_run_json;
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

//   帮助句里的默认值**不是**第二份字面量：它从会话请求自己的默认字段取（与 gui/param_groups.cpp 同一处来源）。
std::string start_help() {
    char buffer[160];
    std::snprintf(buffer, sizeof(buffer), "the first frame of the range this run evaluates (default %d)",
                  TimelineRequest().start_frame);
    return std::string(buffer);
}

std::string aspect_help() {
    char buffer[220];
    std::snprintf(buffer, sizeof(buffer),
                  "the picture aspect the session camera matrix uses (default %g = 1280/800)",
                  static_cast<double>(TimelineRequest().camera_aspect));
    return std::string(buffer);
}

std::string preview_help() {
    return std::string("which preview this session is in: '") + kPreviewExport +
           "' runs the world continuously from the start frame to the frame asked for (bit-for-bit reproducible;"
           " what delivery and criteria read), '" + kPreviewRealTime +
           "' continues from the state it has and no scrub resets it, backwards included (the one you look at)."
           " Not given: the export preview (this run opens its own session: there is no host's live cell to read)";
}

//   参数 -> 这一跑的请求。空 = 收下了；非空 = **点名拒绝**的那一句（什么都没做）。
//   逐条照 gui/timeline_cli.cpp 的 timeline_args_from_entry：顺序也照它（拒绝先说的那一句不同会让同一份
//   坏输入在两个入口上给两句理由）。
std::string request_from_params(const Params& params, TimelineRequest& request) {
    if (names(params, "model")) request.model_path = value_of(params, "model");
    if (names(params, "motion")) request.motion_path = value_of(params, "motion");
    if (names(params, "project-load")) request.project_load_path = value_of(params, "project-load");
    if (names(params, "project-save")) request.project_save_path = value_of(params, "project-save");
    if (names(params, "project-write-motion")) request.project_motion_out = value_of(params, "project-write-motion");
    if (names(params, "project-write-graph")) request.project_graph_out = value_of(params, "project-write-graph");
    if (names(params, "profile")) request.profile = value_of(params, "profile");
    if (names(params, "ik-graph")) request.ik_graph_path = value_of(params, "ik-graph");
    //   开关型参数：给出来就是"开"（"关"写 --no-frame-cache=off）。它关掉的只是加速器 ——
    //   关掉之后每一帧的字节逐位相同，这正是这条读数自己要判的那件事之一。
    if (names(params, "no-frame-cache")) {
        Switch cache_switch = Switch::On;
        if (!parse_switch_or_default(value_of(params, "no-frame-cache"), Switch::On, &cache_switch)) {
            return "timeline_dump needs --no-frame-cache as a switch (" + switch_expectation() +
                   "); nothing was done";
        }
        request.frame_cache = cache_switch != Switch::On;
    }
    //   世界的起点：两个名字由**那一处**判定（world_start_point_for），这里只把不认识的名字点名拒绝。
    //   不退回缺省 —— 拼错一个字母就静默按导出预览跑，调用方会以为自己读的是实时预览那一份。
    if (names(params, "preview")) {
        const std::string text = value_of(params, "preview");
        gui::WorldStartPoint point = gui::WorldStartPoint::StartFrame;
        if (!world_start_point_for(text, &point)) {
            return "timeline_dump needs --preview " + std::string(kPreviewExport) + " or " +
                   kPreviewRealTime + " (the two starting points of the world), got '" + text +
                   "'; nothing was done";
        }
        request.preview = text;
    }

    if (names(params, "start") || names(params, "end") || names(params, "substeps")) {
        for (const char* const name : {"start", "end", "substeps"}) {
            if (!names(params, name)) continue;
            const std::string text = value_of(params, name);
            const std::string flag = std::string("--") + name;
            long long number = 0;
            if (!parse_int(text, number)) {
                return "timeline_dump needs a decimal integer after " + flag + ", got '" + text +
                       "'; nothing was done";
            }
            if (flag == "--substeps") {
                if (number < 1 || number > 1024) {
                    return "timeline_dump needs --substeps in [1, 1024], got '" + text + "'; nothing was done";
                }
                request.substeps = static_cast<int>(number);
                continue;
            }
            if (number < 0) {
                return "timeline_dump does not take a negative " + flag +
                       " (the timeline counts whole frames), got '" + text + "'; nothing was done";
            }
            if (flag == "--start") {
                request.start_frame = static_cast<int>(number);
            } else {
                request.end_frame = static_cast<int>(number);
            }
        }
    }
    if (names(params, "camera-aspect")) {
        const std::string text = value_of(params, "camera-aspect");
        float aspect = 0.0f;
        if (!parse_float(text, aspect) || !(aspect > 0.0f)) {
            return "timeline_dump needs --camera-aspect as a number > 0 (width over height, for example 1.6),"
                   " got '" + text + "': a bad aspect is never clamped silently; nothing was done";
        }
        request.camera_aspect = aspect;
    }
    if (names(params, "scrub")) {
        const std::string text = value_of(params, "scrub");
        std::size_t begin = 0;
        while (begin <= text.size()) {
            const std::size_t comma = text.find(',', begin);
            const std::string piece = text.substr(
                begin, comma == std::string::npos ? std::string::npos : comma - begin);
            long long frame = 0;
            if (!parse_int(piece, frame) || frame < 0) {
                return "timeline_dump needs --scrub as non-negative decimal frames, comma separated (for example"
                       " 0,1,2,30); got '" + piece + "'; nothing was done";
            }
            TimelineRequestStep step;
            step.kind = TimelineStepKind::Scrub;
            step.first = static_cast<FrameIndex>(frame);
            step.last = step.first;
            request.steps.push_back(step);
            if (comma == std::string::npos) break;
            begin = comma + 1;
        }
    }
    if (names(params, "play")) {
        const std::string text = value_of(params, "play");
        const std::size_t dash = text.find('-', 1);
        long long first = 0;
        long long last = 0;
        const std::string head = dash == std::string::npos ? text : text.substr(0, dash);
        const std::string tail = dash == std::string::npos ? std::string() : text.substr(dash + 1);
        if (!parse_int(head, first) || !parse_int(tail, last) || first < 0 || last < first) {
            return "timeline_dump needs --play as <first>-<last> (two non-negative integers, last >= first); got"
                   " '" + text + "'; nothing was done";
        }
        TimelineRequestStep step;
        step.kind = TimelineStepKind::Play;
        step.first = static_cast<FrameIndex>(first);
        step.last = static_cast<FrameIndex>(last);
        request.steps.push_back(step);
    }
    if (request.steps.empty()) {
        //   不给请求序列时的默认形状：起始帧上擦一次（与入口那一条同义，不是"什么都不做"）。
        TimelineRequestStep step;
        step.kind = TimelineStepKind::Scrub;
        step.first = static_cast<FrameIndex>(request.start_frame);
        step.last = step.first;
        request.steps.push_back(step);
    }

    //   验收注入（只改"这一跑"的世界，不改产品）：三项各自只有一份认得出的取值。它们从前由入口那条
    //   参数解析读，现在由这一条读数自己读 —— 判据换启动器时期望值一个字节都不动。
    if (const char* corrupt = std::getenv("MMDM_TIMELINE_CACHE_CORRUPT"); corrupt != nullptr && *corrupt != '\0') {
        request.cache_corrupt = corrupt;
        if (request.cache_corrupt != "off-by-one") {
            return "timeline_dump cannot read $MMDM_TIMELINE_CACHE_CORRUPT='" + request.cache_corrupt +
                   "': only 'off-by-one' is known; nothing was done";
        }
    }
    if (const char* base = std::getenv("MMDM_TIMELINE_TIME_BASE"); base != nullptr && *base != '\0') {
        request.time_base = base;
        if (request.time_base != kTimeBaseInteger && request.time_base != kTimeBaseFloat) {
            return "timeline_dump cannot read $MMDM_TIMELINE_TIME_BASE='" + request.time_base + "': only '" +
                   kTimeBaseInteger + "' and '" + kTimeBaseFloat + "' are known; nothing was done";
        }
    }
    if (const char* write = std::getenv("MMDM_TIMELINE_WRITE_EDIT"); write != nullptr && *write != '\0') {
        long long frame = 0;
        if (!parse_int(write, frame) || frame < 0) {
            return "timeline_dump cannot read $MMDM_TIMELINE_WRITE_EDIT='" + std::string(write) +
                   "': it is the frame at which one key gets written, a non-negative integer; nothing was done";
        }
        request.write_edit_frame = static_cast<int>(frame);
    }

    //   「工程装载与其余会话来源参数互斥」这条判决仍然在（两个来源必然漂）：点名那个撞上的参数，什么都没做。
    if (!request.project_load_path.empty()) {
        const char* conflict = nullptr;
        if (!request.model_path.empty()) conflict = "model";
        else if (!request.motion_path.empty()) conflict = "motion";
        else if (!request.ik_graph_path.empty()) conflict = "ik-graph";
        else if (names(params, "start")) conflict = "start";
        else if (names(params, "end")) conflict = "end";
        else if (names(params, "profile")) conflict = "profile";
        else if (names(params, "substeps")) conflict = "substeps";
        else if (names(params, "camera-aspect")) conflict = "camera-aspect";
        else if (names(params, "no-frame-cache")) conflict = "no-frame-cache";
        if (conflict != nullptr) {
            return "timeline_dump cannot take --" + std::string(conflict) +
                   " together with --project-load: every session-source parameter (model / motion / profile /"
                   " substeps / start / end / ik-graph / frame cache / camera aspect) is inside that project"
                   " file, and two sources would drift; change the project file instead, or open a session from"
                   " --model; nothing was done";
        }
    }
    if (request.substeps > 0 && request.profile == "none") {
        return "timeline_dump cannot take --substeps with --profile none: without a stepper not one substep"
               " runs, so the result is bit for bit the same as leaving --substeps out; give --profile"
               " <name|path> or drop --substeps; nothing was done";
    }
    if (request.model_path.empty() && request.project_load_path.empty()) {
        return "timeline_dump needs --model <file.pmx> or --project-load <file.json>: the bone, vertex and pose"
               " digests come from the evaluator's own skinning, and with no model there is no data; nothing"
               " was done";
    }
    return {};
}

//   写文件那一步（照入口今天那一支）：同一份 JSON 字节，交给这个库把字节放到盘上的**那一条**路
//  （timeline_detail::write_binary_file：路径按 UTF-8 走 u8path，非 ASCII 路径在 Windows 上也开得起来）。
bool write_report(const std::string& path, const std::string& text, std::string* problem) {
    std::string error;
    if (!gui::timeline_detail::write_binary_file(path, text.data(), text.size(), &error)) {
        *problem = "timeline_dump: " + error;
        return false;
    }
    //   刚写下去的那份必须真的落在盘上，而且是**这么多**字节：报出身份以前先自己核一遍，
    //   否则答案里那一格就成了第二份"我以为写成了"的声明（入口那一支没有这一问，它只印人话）。
    std::error_code fs_error;
    const auto on_disk = std::filesystem::file_size(std::filesystem::u8path(path), fs_error);
    if (fs_error || on_disk != text.size()) {
        *problem = "timeline_dump wrote '" + path + "' but the product on disk is " +
                   (fs_error ? std::string("unreadable (" + fs_error.message() + ")")
                             : std::to_string(on_disk) + " bytes") +
                   " while the report it wrote is " + std::to_string(text.size()) + " bytes";
        return false;
    }
    return true;
}

}  // namespace

Operator make_timeline_dump_operator() {
    Operator op;
    op.name = "timeline_dump";
    op.visibility = OperatorVisibility::Internal;   // 验收器械：注册、可点名调用，不进帮助与搜索
    op.summary =
        "run the timeline headlessly on its own session and write the data it would display as one JSON"
        " report: every request's frame, the bone / vertex / normal / pose digests, cache hit or miss, where the"
        " physics world stopped and whether it was rebuilt; the answer names the file it wrote (path, bytes,"
        " sha256) instead of carrying the report";
    op.params = {
        {"output", true, true, "where that JSON report is written", "", ParamType::Text},
        {"model", false, true,
         "the model (.pmx) the geometry comes from; the evaluator's own skinning produces every vertex, normal"
         " and bone position this run reports", "", ParamType::Text},
        {"motion", false, true,
         "the motion (.vmd) to play; a camera track inside it is the session's camera source too", "",
         ParamType::Text},
        {"start", false, true, start_help(), "", ParamType::Integer},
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
        {"project-load", false, true,
         "open the session from this project file instead; every other session-source parameter is inside that"
         " file, so it is refused together with them", "", ParamType::Text},
        {"preview", false, true, preview_help(), "", ParamType::Text},
        {"no-frame-cache", false, false,
         "turn the frame cache off (giving it is 'on'; write --no-frame-cache=off to leave it on); it is only an"
         " accelerator and every byte of the result stays the same", "", ParamType::Switch},
        {"camera-aspect", false, true, aspect_help(), "", ParamType::Number},
        {"scrub", false, true,
         "frames to scrub to, in the order given, comma separated (for example 0,1,2,30)", "", ParamType::Text},
        {"play", false, true,
         "first-last frames to play through, one frame at a time (for example 0-40)", "", ParamType::Text},
        {"project-save", false, true,
         "after the run, write the session's current state to this project file (saving is not undoable)", "",
         ParamType::Text},
        {"project-write-motion", false, true, "write the session's motion as VMD bytes to this path", "",
         ParamType::Text},
        {"project-write-graph", false, true,
         "write the session's constraint graph to this path (refused by name when the session holds no graph)",
         "", ParamType::Text},
    };
    op.answer_carries_data = false;
    op.execute = [](const Params& params) -> OperatorResult {
        OperatorResult result;
        const auto output = params.find("output");
        if (output == params.end() || output->second.empty()) {
            result.refuse("timeline_dump requires --output <file>");
            return result;
        }
        TimelineRequest request;
        if (const std::string problem = request_from_params(params, request); !problem.empty()) {
            result.refuse(problem);
            return result;
        }

        const TimelineRun run = run_timeline(request);
        const std::string json = timeline_run_json(run);
        std::string write_problem;
        std::string sha256;
        long long bytes = 0;
        //   入口那条路在"跑红了但请求里有东西"时照样把 JSON 落下去（那是它红在哪里的证据），
        //   一个请求都没有时什么都不写 —— 照它。
        const bool written = (run.ok || !run.samples.empty()) && write_report(output->second, json, &write_problem);
        if (written) {
            bytes = static_cast<long long>(json.size());
            sha256 = sha256_of_text(json);
        }
        //   这一跑自己的日志（会话层那几行：[WARN] 注入、[FAIL] 那几条具名检查、[OK]/[INFO] 记账）。
        //   逐请求那一段渲染留在**文件**里：同一份对象只有一条被读的渲染路径。
        for (const std::string& line : run.log) result.log.push_back(line);
        if (!write_problem.empty()) result.log.push_back(log_line(LogLevel::Fail, write_problem));
        //   写下去的那份**无论红绿**都报出身份：跑红了照样落盘的那一份是"红在哪里的字据"（入口那一支
        //   就是这么说的），读它的人要能对账盘上那份是哪一份。没写成的那一跑一个产物都不报。
        if (written) {
            OperatorOutput product;
            product.role = "timeline_dump";
            product.path = output->second;
            product.bytes = bytes;
            product.sha256 = sha256;
            result.outputs.push_back(product);
        }
        if (!run.ok) {
            result.ok = false;
            if (!run.error.empty()) result.log.push_back(log_line(LogLevel::Fail, run.error));
            return result;
        }
        if (!written) {
            result.ok = false;
            return result;
        }

        char summary[1024];
        std::snprintf(summary, sizeof(summary),
                      "timeline dump: wrote '%s' (%lld bytes, sha256 %s) | model='%s' motion=%s frames %d..%d"
                      " fps=%d requests=%zu evaluations=%lld cache_hits=%lld cache_misses=%lld rewinds=%lld"
                      " frame_cache=%s edit_unchanged=%s edit_records=%lld",
                      output->second.c_str(), bytes, sha256.c_str(), run.model_name.c_str(),
                      run.motion_path.empty() ? "<none>" : run.motion_path.c_str(), run.start_frame,
                      run.end_frame, run.fps, run.samples.size(), run.evaluations, run.cache_hits,
                      run.cache_misses, run.rewinds, run.frame_cache ? "on" : "off",
                      run.edit_unchanged ? "true" : "false", run.edit_records_after);
        result.log.push_back(log_line(LogLevel::Ok, summary));
        result.ok = true;
        return result;
    };
    return op;
}

}  // namespace mmdm

namespace {
const bool k_timeline_dump_registered = mmdm::add_operator(mmdm::make_timeline_dump_operator());
}  // namespace
