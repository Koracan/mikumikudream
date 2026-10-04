#include "gui/entries.h"

#include "gui/gizmo.h"            // gizmo_op_syntax_text()：手柄操作器语法的唯一一份
#include "gui/param_groups.h"    // 参数组：会话来源 / 请求序列 / 输出 / 视口（声明只有那一份）
#include "gui/rhi_names.h"        // 后端名的接受集合（--backend 那句帮助从这里渲染，不抄第二份）
#include "gui/screenshot.h"       // 宽高的默认值只有一个来源（--size / --viewport-size 从这里取值）
#include "gui/viewport_scene.h"   // kDefaultInstancesSpec：--instances 的默认值从这里取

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

//   --viewport-size：它在视口与手柄两族里是**同一个意思**（视口自己的像素，只喂相机矩阵的
//   aspect），默认值也不是第二份字面量：同样从那两个常量取。
std::string viewport_size_help()
{
    char buffer[220];
    std::snprintf(buffer, sizeof(buffer),
                  "the viewport's own pixels as WxH; they only feed the aspect of the camera "
                  "matrices (default %dx%d)",
                  kDefaultScreenshotWidth, kDefaultScreenshotHeight);
    return std::string(buffer);
}

std::string instances_help()
{
    return std::string("where the two instances are placed (default ") + kDefaultInstancesSpec +
           " = instance 1 along x +30)";
}

//   会话来源参数组：**一句人话一个名字一个默认值**，写一次、由用到它的入口都指过来。视口的
//   数据路径与真窗口渲染共享它；手柄与时间轴两族迁过来时也指这几句，而不是再抄一遍
//   （同一族里两个入口都必须逐字相同，否则「一个名字一个含义」当场就漂了）。
const char *const MODEL_HELP =
    "the PMX the geometry comes from: the evaluator's own skinning result, read once and placed as "
    "two instances";
const char *const MOTION_HELP = "a VMD, optional; a camera section inside it is the camera source too";
const char *const CAMERA_HELP = "a camera VMD, optional; it wins over the camera section inside motion";
const char *const FRAME_HELP = "the frame to show (default 0)";
const char *const START_HELP = "the frame to evaluate from (default 0)";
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

//   会话来源那几个名字在**手柄这一族**的措辞：它与 param_groups 那一份是同一个意思、同一个默认值，
//   措辞按这一族自己的说法写（这一族挑的是手柄，不是一台相机的宽高比）。
//   并入那份共享声明的理由登记在 tests/test_89 的 NOT_JOINED_YET 里。
const char *const MODEL_HELP_GIZMO =
    "the PMX model whose handles this session poses; bone, vertex and normal fingerprints come from "
    "the evaluator's own skinning";
const char *const MOTION_HELP_GIZMO = "a VMD, optional; its last frame is the end of the range";
const char *const PROFILE_HELP_GIZMO =
    "the physics profile this session loads: none, a named profile or a .json path "
    "(default none = pure FK, no stepping)";
const char *const SUBSTEPS_HELP_GIZMO = "physics substeps per frame (default: the profile's own)";
const char *const START_HELP_GIZMO = "the first frame of the live range (default 0)";
const char *const IK_GRAPH_HELP_GIZMO =
    "the IK constraint graph (.ikgraph) this session holds; without it an IK bone's translate handle "
    "is not a takeover gesture";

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
        //   脚本入口：把一个会话交给**一段 Python**。会话来自「会话来源」那份参数组（声明只有
        //   一份，与时间轴那三个入口逐字相同），代码来自 --script 指向的文件。执行走的是**那个**
        //   执行器（cli/embedded_python.cpp 的 ScriptInterpreter）—— 与窗口里的控制台、控制端口
        //   是同一份实现，不是三条路径。会话可以是**无头的**（默认：offscreen，没有真窗口），也可以
        //   是**真窗口**（把平台给成 windows）：代码只有一条。
        {"python", EntryVisibility::Visible,
         "open one session out of the session-source parameters, hand it to one Python script, "
         "and report what that script concluded",
         entry_params({
             {"script", true, true, "the Python file to run; inside it the session is mmdm.session"},
             {"frame", false, true, "the frame the session opens on (default: the session's first frame)"},
         }, session_source_params())},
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
        //   时间轴的三个形态 = 三个入口。它们共享**会话来源**那份参数组（声明只有一份，在
        //   gui/param_groups.cpp），于是「模型 / 动作 / 工程装载 / profile / 子步 / 起止帧 / 约束图 /
        //   帧缓存 / 画面宽高比」这一个名字在这三个入口里是同一个意思、同一个默认值。
        //   请求序列与输出是入口自己那部分：真窗口里是**人**在拖滑块，所以它不收请求序列，也不收输出
        //   （那些参数在它那里无处可用 —— 收下却不用就是静默忽略，这里一律点名拒绝）。
        {"timeline_dump", EntryVisibility::Internal,
         "run the timeline with no display and write the data it would display as one JSON report: "
         "every request's frame, the bone / vertex / normal / pose fingerprints, cache hit or miss, "
         "where the physics world stopped and whether it was rebuilt",
         entry_params({
             {"output", true, true, "where that JSON report is written"},
         }, session_source_params(), scrub_params(), play_params(), output_params())},
        {"timeline_window", EntryVisibility::Visible,
         "open a real window with a session on it, so the timeline can be scrubbed and played by hand",
         entry_params({
             {"frame", false, true, "the frame the cursor opens on (default: the session's first frame)"},
             {"shot", false, true,
              "save the window as a PNG so you can look at it; it is not an acceptance instrument"},
         }, session_source_params())},
        {"timeline_probe", EntryVisibility::Internal,
         "build the widget tree with no display, find the timeline controls by objectName and really "
         "drive them: set the frame, play, tick, pause, one line of live values per step",
         entry_params({
         }, scrub_params(), session_source_params())},
        // ---- 视口的三个形态：数据路径 / 真窗口渲染 / 后端探针（参数据环抱成两组，见下） ----
        {"viewport_dump", EntryVisibility::Internal,
         "build the viewport's scene with no display and write it as JSON: the camera parameters "
         "and its matrices, each instance's transform and matrix, its vertex and triangle counts, "
         "the vertex values, and the sha256 of the bytes that get uploaded",
         {
             {"output", true, true, "where that JSON is written"},
             {"model", true, true, MODEL_HELP},
             {"motion", false, true, MOTION_HELP},
             {"camera", false, true, CAMERA_HELP},
             {"frame", false, true, FRAME_HELP},
             {"start", false, true, START_HELP},
             {"instances", false, true, instances_help()},
             {"viewport-size", false, true, viewport_size_help()},
             {"print-vertices", false, true, PRINT_VERTICES_HELP},
             {"backend", false, true, backend_help()},
         }},
        {"viewport_render", EntryVisibility::Visible,
         "open a real window, draw the viewport in it, and report the backend, the frames and the "
         "uploaded fingerprint",
         {
             {"model", true, true, MODEL_HELP},
             {"motion", false, true, MOTION_HELP},
             {"camera", false, true, CAMERA_HELP},
             {"frame", false, true, FRAME_HELP},
             {"start", false, true, START_HELP},
             {"instances", false, true, instances_help()},
             {"viewport-size", false, true, viewport_size_help()},
             {"print-vertices", false, true, PRINT_VERTICES_HELP},
             {"backend", false, true, backend_help()},
             {"shot", false, true, SHOT_HELP},
             {"output", false, true, OUTPUT_HELP},
         }},
        //   手柄的三个形态 = 三个入口。op 脚本是**可重复**的一条参数（一条命令行按顺序跑一串）。
        //   画面宽高走视口那份参数组；会话来源那几个名字仍按本族自己的措辞声明（理由见
        //   tests/test_89 的 NOT_JOINED_YET：这一族的画面宽高比就是那一对像素，
        //   另立一个 camera-aspect 会变成"一个名字两个意思"）。
        {"gizmo_dump", EntryVisibility::Internal,
         "run the gizmo operators over one session with no window and write every result as JSON",
         entry_params({
             {"output", true, true, "where the JSON report is written"},
             {"ik-graph-out", false, true, "write this session's constraint graph here after the run"},
             {"op", true, true,
              "repeat this parameter, run in the order written; " + gizmo_op_syntax_text(), true},
             {"model", false, true, MODEL_HELP_GIZMO},
             {"motion", false, true, MOTION_HELP_GIZMO},
             {"profile", false, true, PROFILE_HELP_GIZMO},
             {"substeps", false, true, SUBSTEPS_HELP_GIZMO},
             {"start", false, true, START_HELP_GIZMO},
             {"end", false, true, "the last frame of the range (default: the motion's own last frame)"},
             {"frame", false, true, "the frame this run evaluates (default: the start frame)"},
             {"ik-graph", false, true, IK_GRAPH_HELP_GIZMO},
             {"radius", false, true, gizmo_radius_help()},
         }, viewport_params())},
        {"gizmo_probe", EntryVisibility::Internal,
         "feed the same operators to the real viewport widget and to a headless twin, then compare "
         "the two bit for bit",
         entry_params({
             {"op", true, true,
              "only pick / select / hit / drag / grab run here; repeat this parameter; "
              + gizmo_op_syntax_text(), true},
             {"model", false, true, MODEL_HELP_GIZMO},
             {"motion", false, true, MOTION_HELP_GIZMO},
             {"profile", false, true, PROFILE_HELP_GIZMO},
             {"substeps", false, true, SUBSTEPS_HELP_GIZMO},
             {"start", false, true, START_HELP_GIZMO},
             {"end", false, true, "the last frame of the range (default: the motion's own last frame)"},
             {"frame", false, true, "the frame this run evaluates (default: the start frame)"},
             {"ik-graph", false, true, IK_GRAPH_HELP_GIZMO},
             {"radius", false, true, gizmo_radius_help()},
         }, viewport_params())},
        {"gizmo_window", EntryVisibility::Visible,
         "drive the gizmo in a real window, re-uploading the scene after every edit so the picture "
         "follows",
         entry_params({
             {"op", true, true,
              "only pick / select / hit / drag / grab run here; repeat this parameter; "
              + gizmo_op_syntax_text(), true},
             {"model", false, true, MODEL_HELP_GIZMO},
             {"motion", false, true, MOTION_HELP_GIZMO},
             {"profile", false, true, PROFILE_HELP_GIZMO},
             {"substeps", false, true, SUBSTEPS_HELP_GIZMO},
             {"start", false, true, START_HELP_GIZMO},
             {"end", false, true, "the last frame of the range (default: the motion's own last frame)"},
             {"frame", false, true, "the frame this run evaluates (default: the start frame)"},
             {"ik-graph", false, true, IK_GRAPH_HELP_GIZMO},
             {"radius", false, true, gizmo_radius_help()},
             {"shot", false, true,
              "save the frame buffer after the last operator (to look at, not to judge)"},
             {"shot-before", false, true,
              "save the frame buffer before the first operator (to look at)"},
         }, viewport_params())},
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
             {"profile", false, true,
              "the physics profile this session uses: a named profile, a .json path, or none"},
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
    std::size_t width = 0;
    for (const Entry& entry : table()) {
        if (entry.visibility != EntryVisibility::Visible) continue;
        if (entry.name.size() > width) width = entry.name.size();
    }
    std::string out = "entries:\n";
    for (const Entry& entry : table()) {
        //   「内部」的唯一语义：不进这份清单。它照样注册、照样可被调用、照样拒绝它没声明的参数。
        if (entry.visibility != EntryVisibility::Visible) continue;
        out += "  " + entry.name + std::string(width - entry.name.size() + 2, ' ') + entry.summary + "\n";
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
    //   第一段只回答"这里有哪些入口"：入口名 + 一句人话，一行一个。全局 flag 只有两个，
    //   它们是 flag 不是入口（不带参数，也不进清单）——用法综述与清单各写各的形状。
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
    out += "\n";
    out += entry_list_text();
    out += "\n(--help reads the entry table and runs nothing; it writes nothing either)\n";
    return out;
}

}  // namespace gui
}  // namespace mmdm
