#include "gui/entries.h"

#include "session/gizmo.h"            // gizmo_op_syntax_text()：手柄操作器语法的唯一一份
#include "gui/param_groups.h"    // 参数组：会话来源 / 请求序列 / 输出 / 视口（声明只有那一份）
#include "gui/rhi_names.h"        // 后端名的接受集合（--backend 那句帮助从这里渲染，不抄第二份）
#include "gui/screenshot.h"       // 宽高的默认值只有一个来源（--size / --viewport-size 从这里取值）
#include "session/viewport_scene.h"   // kDefaultInstancesSpec：--instances 的默认值从这里取

#include "io/json_writer.h"       // 浮点的写法只有一个（--radius 那句帮助里的默认值从这里取）

#include "operators/registry.h"   // exit_code_refused()：拒绝 = 2 只有那一份定义

#include <cstdio>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

// --size 的帮助句里那个默认值不是第二份字面量：它从截图那两个常量取。
std::string screenshot_size_help()
{
    char buffer[160];
    std::snprintf(buffer, sizeof(buffer),
                  "width and height as WxH, both above zero (default %dx%d)",
                  kDefaultScreenshotWidth, kDefaultScreenshotHeight);
    return std::string(buffer);
}

std::string instances_help()
{
    return std::string("where the two instances are placed (default ") + kDefaultInstancesSpec +
           " = instance 1 along x +30)";
}

//   会话来源那几个名字（model / motion / start / profile / substeps / end / ik-graph / project-load /
//   no-frame-cache / camera-aspect）**不在这里**：它们是 gui/param_groups.cpp 那份共享声明，三族都
//   指那几句，所以「一个名字一个含义」不可能漂。视口与手柄两族**额外**的几项（相机轨、看的是哪一
//   帧、两个实例放哪、上传多少顶点、后端、截图、顺手写出的数据）是这一族自己的事实，就住在这里。
const char *const CAMERA_HELP = "a camera VMD, optional; it wins over the camera track inside motion";
const char *const FRAME_HELP = "the frame to show (default 0)";
const char *const PRINT_VERTICES_HELP =
    "how many vertices of each instance the JSON carries (default 8; 0 writes all of them)";
const char *const SHOT_HELP = "where to save the framebuffer as a PNG, for looking at; it is not a check";
const char *const OUTPUT_HELP = "also write this run's data to that JSON file, the way viewport_dump does";

//   「接受哪几个后端」与判定用的是同一份名单（gui/rhi_names.h 的那一份实现），所以拼错的名字
//   在 --help 里看得到它**不在**这一列里。
std::string backend_help()
{
    std::string accepted;
    for (const std::string& name : rhi_names()) {
        if (!accepted.empty()) accepted += " / ";
        accepted += name;
    }
    return "the render backend to create; one of: " + accepted +
           " (default d3d11). $MMDM_RHI_BACKEND asks for one too, and a name this build does not "
           "know is refused rather than turned into the default one";
}

//   手柄这一族**自己**的那几项（op 脚本、拾取半径、截图、看的是哪一帧、约束图回写）：会话来源与
//   画面宽高都不在这里，它们指 param_groups 那两份共享声明。
std::string gizmo_radius_help()
{
    return "bone capsule radius in MMD units (default " + json::number(kBonePickRadius) + ")";
}

//   入口的声明表：名字 / 可见性 / 一句人话 / 参数表。**一份**，帮助渲染、argv 解析、
//   内部入口的可调用性判据都读它；哪个前端再写一份名单，就会立刻漂成两份。
//   （这里不含 Qt：声明与渲染不该依赖窗口那一层。）
const std::vector<Entry>& table()
{
    static const std::vector<Entry> kEntries = {
        //   旧拼写写在**自己那条入口**的声明里（不进 --help：它们不是面向用户的那一面）。
        //   加一条入口就只加这一行：帮助、拒绝、互斥都是派生的，而不是另外维护的名单。
        //   脚本入口：把一个会话交给**一段 Python**。会话来自「会话来源」那三层参数组（声明只有
        //   一份，与时间轴、视口、手柄三族逐字相同），代码来自 --script 指向的文件。
        //   执行器（cli/embedded_python.cpp 的 ScriptInterpreter）—— 与窗口里的控制台、控制端口
        //   是同一份实现，不是三条路径。会话可以是**无头的**（默认：offscreen，没有真窗口），也可以
        //   是**真窗口**（把平台给成 windows）：代码只有一条。
        {"python", EntryVisibility::Visible,
         "open one session out of the session-source parameters, hand it to one Python script, "
         "and report what that script concluded",
         entry_params({
             {"script", true, true, "the Python file to run; inside it the session is driven through the operators"},
             {"frame", false, true, "the frame the session opens on (default: the session's first frame)"},
         }, session_source_params(), session_range_params(), session_load_params())},
        {"version", EntryVisibility::Visible,
         "print this program's version and the Qt version it was built and runs against",
         {},
         {{"--version", "", "-v"}}},
        {"self_test", EntryVisibility::Internal,
         "build one minimal window with no display and print one line of check results",
         {},
         {{"--self-test", "", ""}}},
        {"smoke_test", EntryVisibility::Internal,
         "build the whole widget tree with no display and check every key widget by name",
         {},
         {{"--smoke-test", "", ""}}},
        {"screenshot", EntryVisibility::Visible,
         "build the window and save it as a PNG file, so you can look at it",
         {
             {"output", true, true, "where the PNG is written"},
             {"size", false, true, screenshot_size_help()},
         },
         {{"--screenshot", "output", ""}, {"--screenshot-size", "size", ""}}},
        //   时间轴的三个形态 = 三个入口。它们把**会话来源那三层**（声明只有一份，在
        //   gui/param_groups.cpp）整个拼进自己的参数表，于是「模型 / 动作 / 起始帧 / profile /
        //   子步 / 末帧 / 约束图 / 工程装载 / 帧缓存 / 画面宽高比」这一个名字在**每一个**声明它的
        //   入口里都是同一个意思 —— 视口与手柄两族也指那三层，所以这句话覆盖的是三族，不是一个族。
        //   请求序列与输出是入口自己那部分：真窗口里是**人**在拖滑块，所以它不收请求序列，也不收输出
        //   （那些参数在它那里无处可用 —— 收下却不用就是静默忽略，这里一律点名拒绝）。
        {"timeline_dump", EntryVisibility::Internal,
         "run the timeline with no display and write the data it would display as one JSON report: "
         "every request's frame, the bone / vertex / normal / pose digests, cache hit or miss, "
         "where the physics world stopped and whether it was rebuilt",
         entry_params({
             {"output", true, true, "where that JSON report is written"},
         }, session_source_params(), session_range_params(), session_load_params(), scrub_params(),
            play_params(), output_params())},
        {"timeline_window", EntryVisibility::Visible,
         "open a real window with a session on it, so the timeline can be scrubbed and played by hand",
         entry_params({
             {"frame", false, true, "the frame the cursor opens on (default: the session's first frame)"},
             {"shot", false, true,
              "save the window as a PNG so you can look at it; it is not an acceptance instrument"},
         }, session_source_params(), session_range_params(), session_load_params())},
        {"timeline_probe", EntryVisibility::Internal,
         "build the widget tree with no display, find the timeline controls by objectName and really "
         "drive them: set the frame, play, tick, pause, one line of live values per step",
         entry_params({
         }, session_source_params(), session_range_params(), session_load_params(),
            scrub_params())},
        // ---- 视口的三个形态：数据路径 / 真窗口渲染 / 后端探针 ----
        //   数据路径与真窗口渲染共享**会话来源第 1 层**（几何 / 动作 / 起始帧，三族都实现的那部分）与**视口**那一组画面宽高；后端探针只问后端。
        //   第 2 层（末帧 / profile / 子步 / 约束图）与第 3 层（工程装载 / 帧缓存 / 相机宽高比）这一族没有实现，理由在 tests/test_89 的 NOT_A_TIER 里。
        {"viewport_dump", EntryVisibility::Internal,
         "build the viewport's scene with no display and write it as JSON: the camera parameters "
         "and its matrices, each instance's transform and matrix, its vertex and triangle counts, "
         "the vertex values, and the sha256 of the bytes that get uploaded",
         entry_params({
             {"output", true, true, "where that JSON is written"},
              {"camera", false, true, CAMERA_HELP},
              {"frame", false, true, FRAME_HELP},
              {"instances", false, true, instances_help()},
              {"print-vertices", false, true, PRINT_VERTICES_HELP},
              {"backend", false, true, backend_help()},
         }, session_source_params(), viewport_params())},
        {"viewport_render", EntryVisibility::Visible,
         "open a real window, draw the viewport in it, and report the backend, the frames and the "
         "uploaded identity",
         //   --model 在这一族是**必填**的（没有模型就装不出场景），而那是**这个入口自己的事实**：
         //   它在取值期点名拒绝（gui/viewport_cli.cpp），不是共享声明里那个所有族共用的 bool。
         entry_params({
              {"output", false, true, OUTPUT_HELP},
              {"shot", false, true, SHOT_HELP},
              {"camera", false, true, CAMERA_HELP},
              {"frame", false, true, FRAME_HELP},
              {"instances", false, true, instances_help()},
              {"print-vertices", false, true, PRINT_VERTICES_HELP},
              {"backend", false, true, backend_help()},
         }, session_source_params(), viewport_params())},
        //   手柄的三个形态 = 三个入口。op 脚本是**可重复**的一条参数（一条命令行按顺序跑一串）。
        //   会话来源的前两层（几何 / 动作 / 起始帧 + 末帧 / profile / 子步 / 约束图）与画面宽高都指
        //   param_groups 那份共享声明，于是这三个入口渲染出来的那几行与时间轴那一族**逐字相同**。
        //   第三层里这一族实现了**世界从哪开始**（--preview：三个入口各自开一个会话，那一档真的
        //   流到世界里），所以那**一项**整行读那份共享声明 —— 半层不算一层，理由写在 tests/test_89
        //   的 NOT_JOINED_YET 里。同一层的工程装载 / 帧缓存 / 相机宽高比这一族没有实现（相机宽高比
        //   那一条的理由：这一族的宽高比就是 --viewport-size 那一对像素），于是它仍然在 NOT_A_TIER 里。
        {"gizmo_dump", EntryVisibility::Internal,
         "run the gizmo operators over one session with no window and write every result as JSON",
         entry_params({
             {"output", true, true, "where the JSON report is written"},
             {"ik-graph-out", false, true, "write this session's constraint graph here after the run"},
             {"op", true, true,
              "repeat this parameter, run in the order written; " + gizmo_op_syntax_text(), true},
             {"frame", false, true, "the frame this run evaluates (default: the start frame)"},
             {"radius", false, true, gizmo_radius_help()},
             member_param("session_load_params", "preview"),
         }, session_source_params(), session_range_params(), viewport_params())},
        {"gizmo_probe", EntryVisibility::Internal,
         "feed the same operators to the real viewport widget and to a headless twin, then compare "
         "the two bit for bit",
         entry_params({
             {"op", true, true,
              "only pick / select / hit / drag / grab run here; repeat this parameter; "
              + gizmo_op_syntax_text(), true},
             {"frame", false, true, "the frame this run evaluates (default: the start frame)"},
             {"radius", false, true, gizmo_radius_help()},
             //   世界从哪开始（--preview）：这一族**真的**实现了它 —— 三个入口各自开一个会话
             //   （open_own_gizmo_session），那一档由 session/timeline.h 的 world_start_point_for() 判一次、
             //   填进 TimelineRequest::preview，于是 --preview real-time 下世界的起点是 current-state。
             //   整行读那份共享声明（名字 / 必填 / 帮助句一个字都不在这里重写），所以这一行与时间轴那一族
             //   **逐字相同**。同一层另外三项（工程装载 / 帧缓存 / 相机宽高比）这一族没有实现 ⇒ 接不了整层，
             //   理由写在 tests/test_89 的 NOT_JOINED_YET（半份那一张）与 NOT_A_TIER（整层不接那一张）里。
             member_param("session_load_params", "preview"),
         }, session_source_params(), session_range_params(), viewport_params())},
        {"gizmo_window", EntryVisibility::Visible,
         "drive the gizmo in a real window, re-uploading the scene after every edit so the picture "
         "follows",
         entry_params({
             {"op", true, true,
              "only pick / select / hit / drag / grab run here; repeat this parameter; "
              + gizmo_op_syntax_text(), true},
             {"frame", false, true, "the frame this run evaluates (default: the start frame)"},
             {"radius", false, true, gizmo_radius_help()},
             {"shot", false, true,
              "save the frame buffer after the last operator (to look at, not to judge)"},
             {"shot-before", false, true,
              "save the frame buffer before the first operator (to look at)"},
             //   世界从哪开始（--preview）：与上面那条同一个理由（这一族真的实现了它，整行读那份
             //   共享声明 ⇒ 这一行与时间轴那一族逐字相同）；真窗口那一条同样是"自己开一个会话"。
             member_param("session_load_params", "preview"),
         }, session_source_params(), session_range_params(), viewport_params())},
        {"rhi_probe", EntryVisibility::Internal,
         "create the render backend with no window attached and run the same backend verdict the "
         "real window runs",
         {
             {"backend", false, true, backend_help()},
         }},
        //   验收器械（不是用户自己会敲的那一条）：它的 op 脚本**可重复**，一条命令行按顺序跑一串。
        //   「合成鼠标 / 按像素拾取 / 逐行大纲」这些协议注入动词只走这条**内部**入口，所以它们不出现在
        //   面向用户的那一面（--help 的清单与任何可见入口的参数表里都没有它们）。
        {"window_probe", EntryVisibility::Internal,
         "drive the window headlessly: run one script of window operations, then print one line of "
         "conclusions, the session state and the bytes to upload per operation",
         {
             {"op", true, true,
              "one window operation, run in the order given; give it once per operation, and it may be "
              "given again for the next one",
              true},
             //   它实现了这一层里的 --profile（整行读那份共享声明，所以这一句与别处逐字相同），
             //   没实现同一层的 substeps / end / ik-graph ⇒ 接不了整层，理由写在 tests/test_89 里。
             member_param("session_range_params", "profile"),
             {"shot", false, true,
              "write one PNG of the real window after the last operation, to look at (not a judgement)"},
         }},
    };
    return kEntries;
}

const EntryParam* find_param(const Entry& entry, const std::string& name)
{
    for (const EntryParam& param : entry.params) {
        if (param.name == name) return &param;
    }
    return nullptr;
}

std::string declared_text(const Entry& entry)
{
    if (entry.params.empty()) return "it declares no parameters";
    std::string out;
    for (const EntryParam& param : entry.params) {
        if (!out.empty()) out += ", ";
        out += "--" + param.name;
    }
    return "it declares: " + out;
}

bool looks_like_a_flag(const std::string& token)
{
    return token.size() >= 2 && token.compare(0, 2, "--") == 0;
}

EntryArgs refuse_unknown_parameter(const Entry& entry, const std::string& parameter)
{
    return refuse_entry(entry, "has no parameter " + parameter,
                        declared_text(entry) +
                            "; an argument this entry does not declare would be silently ignored, "
                            "so it is refused");
}

}  // namespace

// 拒绝的那一句只有这一处：参数表、argv 解析、取值判定与派发读的是同一个函数。
EntryArgs refuse_entry(const Entry& entry, const std::string& detail, const std::string& because)
{
    EntryArgs args;
    args.refused = true;
    args.exit_code = mmdm::exit_code_refused();
    args.message = "[FAIL] entry '" + entry.name + "' " + detail + " (" + because + "); nothing was done";
    return args;
}

bool EntryArgs::has(const std::string& name) const
{
    for (const auto& pair : params) {
        if (pair.first == name) return true;
    }
    return false;
}

std::string EntryArgs::value(const std::string& name) const
{
    for (const auto& pair : params) {
        if (pair.first == name) return pair.second;
    }
    return std::string();
}

std::vector<std::string> EntryArgs::values(const std::string& name) const
{
    std::vector<std::string> out;
    for (const auto& pair : params) {
        if (pair.first == name) out.push_back(pair.second);
    }
    return out;
}

const std::vector<Entry>& entries() { return table(); }

const Entry* find_entry(const std::string& name)
{
    for (const Entry& entry : table()) {
        if (entry.name == name) return &entry;
    }
    return nullptr;
}

bool is_entry_name(const std::string& name) { return find_entry(name) != nullptr; }

const Entry* find_legacy_flag(const std::string& flag, const EntryLegacyFlag** legacy)
{
    if (flag.empty() || flag[0] != '-') return nullptr;
    for (const Entry& entry : table()) {
        for (const EntryLegacyFlag& spelled : entry.legacy) {
            if (spelled.flag == flag || (!spelled.short_flag.empty() && spelled.short_flag == flag)) {
                if (legacy != nullptr) *legacy = &spelled;
                return &entry;
            }
        }
    }
    return nullptr;
}

EntryArgs parse_entry_args(const Entry& entry, const std::vector<std::string>& argv, std::size_t from)
{
    EntryArgs args;
    for (std::size_t i = from; i < argv.size(); ++i) {
        const std::string& token = argv[i];
        //   "mmdm_gui <entry> --help" 与 "mmdm_gui --help <entry>" 渲染同一份表（命令行那份
        //   入口帮助也是这两个形状等价）。要帮助就什么都别跑：多给一个名字一律点名拒绝。
        if (token == "--help" || token == "-h") {
            if (i + 1 != argv.size()) {
                return refuse_entry(entry, "was asked for its help together with " + argv[i + 1],
                              "asking for the help and running the entry are two different requests");
            }
            args.help = true;
            return args;
        }
        if (token.size() < 3 || token.compare(0, 2, "--") != 0) {
            return refuse_entry(entry, "takes --key value arguments, got this one: " + token,
                          "the parameters of an entry are named");
        }
        std::string key = token.substr(2);
        std::string value;
        bool value_in_token = false;
        const std::size_t eq = key.find('=');
        if (eq != std::string::npos) {
            value = key.substr(eq + 1);
            key = key.substr(0, eq);
            value_in_token = true;
        }
        if (key.empty()) {
            return refuse_entry(entry, "got an empty parameter name in " + token, "a parameter is named");
        }
        const EntryParam* declared = find_param(entry, key);
        if (declared == nullptr) return refuse_unknown_parameter(entry, "--" + key);
        if (declared->takes_value && !value_in_token) {
            if (i + 1 >= argv.size() || looks_like_a_flag(argv[i + 1])) {
                return refuse_entry(entry, "needs a value after --" + key,
                              declared->required ? "it is required" : "it takes a value");
            }
            value = argv[++i];
        }
        if (!declared->takes_value) value.clear();
        //   「可重复」是**声明自己的事实**（EntryParam::repeatable），不是解析器里另列的一份名字：
        //   探针的 op 脚本按顺序跑一串，于是它给几次都收；别的参数给两次仍然点名拒绝。
        if (args.has(key) && !declared->repeatable) {
            return refuse_entry(entry, "got --" + key + " twice", "an entry takes each parameter once");
        }
        args.params.emplace_back(key, value);
    }
    for (const EntryParam& param : entry.params) {
        if (param.required && !args.has(param.name)) {
            return refuse_entry(entry, "requires --" + param.name, "it is the one parameter this entry needs");
        }
    }
    return args;
}

std::string entry_list_text()
{
    //   形状与 CLI 的算子清单（`mmdm --help`）一致：名字一行，那一句人话缩进 8 格另起一行。
    //   两份清单是同一个形状，读的人不必在两套排版之间切换；列宽也就不必算了。
    std::string out = "entries:\n";
    for (const Entry& entry : table()) {
        //   「内部」的唯一语义：不进这份清单。它照样注册、照样可被调用、照样拒绝它没声明的参数。
        if (entry.visibility != EntryVisibility::Visible) continue;
        out += "  " + entry.name + "\n        " + entry.summary + "\n";
    }
    return out;
}

std::string entry_help_text(const Entry& entry)
{
    std::string out = entry.name + ": " + entry.summary + "\n";
    out += "\nusage:\n  mmdm_gui " + entry.name;
    for (const EntryParam& param : entry.params) {
        if (param.required) {
            out += " --" + param.name;
            if (param.takes_value) out += " <value>";
            continue;
        }
        out += " [--" + param.name;
        if (param.takes_value) out += " <value>";
        out += "]";
    }
    out += "\n\nparams:\n";
    if (entry.params.empty()) {
        out += "  (none)\n";
        return out;
    }
    // 稳定性：参数顺序 = 声明顺序；列宽只由本入口内最长的名字决定。
    std::vector<std::string> tokens;
    std::size_t width = 0;
    for (const EntryParam& param : entry.params) {
        std::string token = "--" + param.name + (param.takes_value ? " <value>" : " (flag)");
        if (token.size() > width) width = token.size();
        tokens.push_back(token);
    }
    for (std::size_t i = 0; i < entry.params.size(); ++i) {
        const EntryParam& param = entry.params[i];
        out += "  " + tokens[i] + std::string(width - tokens[i].size() + 2, ' ') +
               (param.required ? "required" : "optional");
        if (!param.help.empty()) out += "  " + param.help;
        out += "\n";
    }
    return out;
}

std::string help_header_text()
{
    //   第一段只回答"这里有哪些入口"：入口名一行，那一句人话在它下一行。全局 flag 是 flag 不是入口
    //   （不带参数，也不进清单）——用法综述与清单各写各的形状。
    const char *const usage[] = {
        "mmdm_gui",
        "mmdm_gui <entry> [--key value ...]",
        "mmdm_gui --help <entry>",
    };
    const char *const meaning[] = {
        "open the window",
        "run one entry",
        "that entry's parameters in full",
    };
    std::size_t width = 0;
    for (const char *const form : usage) {
        if (std::string(form).size() > width) width = std::string(form).size();
    }
    std::string out = "usage:\n";
    for (std::size_t i = 0; i < sizeof(usage) / sizeof(usage[0]); ++i) {
        out += "  " + std::string(usage[i]) + std::string(width - std::string(usage[i]).size() + 3, ' ') +
               meaning[i] + "\n";
    }
    out += "\nglobal flags:\n";
    out += "  --help, -h      list the entries, one line each; name an entry for its parameters\n";
    out += "  --version, -v   print this program's version and the Qt version it was built against\n";
    out += "  --port <n>      with no entry: listen on that control port (0 = a free one the system picks)\n";
    out += "  --no-port       with no entry: do not listen on a control port for this run\n";
    out += "  --api-json      the registry and both Python exits as machine-readable JSON (reads them,\n";
    out += "                  runs nothing)\n";
    out += "\n";
    out += entry_list_text();
    out += "\n(--help reads the entry table and runs nothing; it writes nothing either)\n";
    return out;
}

}  // namespace gui
}  // namespace mmdm
