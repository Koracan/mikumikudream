#include "gui/entries.h"

#include "gui/gizmo.h"           // gizmo_op_syntax_text() / kBonePickRadius：操作器语法的唯一一份
#include "gui/screenshot.h"   // 截图宽高的默认值只有一个来源（--size 的那句帮助从这里取值）

#include "io/json_writer.h"    // 浮点的写法只有一个（帮助句里那个默认值从这里取）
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

//   参数组（"一个名字一个含义一个默认值"的结构性手段）：若干入口共享的一组参数，那个名字
//   只在这张组表里写一次。入口的 params 是若干组按顺序接起来的那一份，于是"同名不同义"
//   在结构上不可能发生 —— 而它今天正是这个程序最刺眼的那个病。
const std::vector<EntryParam>& session_source_params()
{
    static const std::vector<EntryParam> kParams = {
        {"model", false, true, "the PMX model this session poses"},
        {"motion", false, true, "the VMD motion this session loads"},
        {"profile", false, true,
         "the physics profile this session loads: none, a named profile or a .json path "
         "(default none = pure FK, no stepping)"},
        {"substeps", false, true, "physics substeps per frame (default: the profile's own)"},
        {"start", false, true, "first frame of the live range (default 0)"},
        {"end", false, true, "last frame of the live range (default: the motion's own last frame)"},
        {"frame", false, true, "the frame this run evaluates (default: the start frame)"},
        {"ik-graph", false, true,
         "an IK constraint graph this session takes ownership of; without it an IK bone's "
         "translate handle is not a takeover gesture"},
    };
    return kParams;
}

const std::vector<EntryParam>& viewport_params()
{
    static const std::vector<EntryParam> kParams = {
        {"viewport-size", false, true,
         "the viewport pixels as WxH, both sides above zero (default 1280x800); assembly and "
         "picking read this one pair"},
    };
    return kParams;
}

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
        {"version", EntryVisibility::Visible,
         "print this program's version and the Qt version it was built and runs against",
         {}},
        {"self_test", EntryVisibility::Internal,
         "build one minimal window with no display and print one line of check results",
         {}},
        {"smoke_test", EntryVisibility::Internal,
         "build the whole widget tree with no display and check every key widget by name",
         {}},
        {"screenshot", EntryVisibility::Visible,
         "build the window and save it as a PNG file, so you can look at it",
         {
             {"output", true, true, "where the PNG is written"},
             {"size", false, true, screenshot_size_help()},
         }},
        {"gizmo_dump", EntryVisibility::Internal,
         "run the gizmo operators over one session with no window and write every result as JSON",
         concat_params({session_source_params(), viewport_params(), {
             {"output", true, true, "where the JSON report is written"},
             {"ik-graph-out", false, true,
              "write this session's constraint graph here after the run"},
             {"op", true, true,
              "repeat this parameter, run in the order written; " + gizmo_op_syntax_text(), true},
             {"radius", false, true, gizmo_radius_help()},
         }})},
        {"gizmo_probe", EntryVisibility::Internal,
         "feed the same operators to the real viewport widget and to a headless twin, then "
         "compare the two bit for bit",
         concat_params({session_source_params(), viewport_params(), {
             {"op", true, true,
              "only pick / select / hit / drag / grab run here; repeat this parameter; "
              + gizmo_op_syntax_text(), true},
             {"radius", false, true, gizmo_radius_help()},
         }})},
        {"gizmo_window", EntryVisibility::Visible,
         "drive the gizmo in a real window, re-uploading the scene after every edit so the "
         "picture follows",
         concat_params({session_source_params(), viewport_params(), {
             {"op", true, true,
              "only pick / select / hit / drag / grab run here; repeat this parameter; "
              + gizmo_op_syntax_text(), true},
             {"radius", false, true, gizmo_radius_help()},
             {"shot", false, true,
              "save the frame buffer after the last operator (to look at, not to judge)"},
             {"shot-before", false, true,
              "save the frame buffer before the first operator (to look at)"},
         }})},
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

// 拒绝的那一句只有这一处：参数表、argv 解析与派发读的是同一个函数。
EntryArgs refuse(const Entry& entry, const std::string& detail, const std::string& because)
{
    EntryArgs args;
    args.refused = true;
    args.exit_code = mmdm::exit_code_refused();
    args.message = "[FAIL] entry '" + entry.name + "' " + detail + " (" + because + "); nothing was done";
    return args;
}

EntryArgs refuse_unknown_parameter(const Entry& entry, const std::string& parameter)
{
    return refuse(entry, "has no parameter " + parameter,
                  declared_text(entry) +
                      "; an argument this entry does not declare would be silently ignored, "
                      "so it is refused");
}

}  // namespace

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

std::vector<std::string> EntryArgs::parameter_names() const
{
    std::vector<std::string> out;
    out.reserve(params.size());
    for (const auto& pair : params) out.push_back(pair.first);
    return out;
}

std::vector<EntryParam> concat_params(const std::vector<std::vector<EntryParam>>& groups)
{
    std::vector<EntryParam> out;
    for (const std::vector<EntryParam>& group : groups) {
        out.insert(out.end(), group.begin(), group.end());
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

EntryArgs parse_entry_args(const Entry& entry, const std::vector<std::string>& argv, std::size_t from)
{
    EntryArgs args;
    for (std::size_t i = from; i < argv.size(); ++i) {
        const std::string& token = argv[i];
        //   "mmdm_gui <entry> --help" 与 "mmdm_gui --help <entry>" 渲染同一份表（命令行那份
        //   入口帮助也是这两个形状等价）。要帮助就什么都别跑：多给一个名字一律点名拒绝。
        if (token == "--help" || token == "-h") {
            if (i + 1 != argv.size()) {
                return refuse(entry, "was asked for its help together with " + argv[i + 1],
                              "asking for the help and running the entry are two different requests");
            }
            args.help = true;
            return args;
        }
        if (token.size() < 3 || token.compare(0, 2, "--") != 0) {
            return refuse(entry, "takes --key value arguments, got this one: " + token,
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
            return refuse(entry, "got an empty parameter name in " + token, "a parameter is named");
        }
        const EntryParam* declared = find_param(entry, key);
        if (declared == nullptr) return refuse_unknown_parameter(entry, "--" + key);
        if (declared->takes_value && !value_in_token) {
            if (i + 1 >= argv.size() || looks_like_a_flag(argv[i + 1])) {
                return refuse(entry, "needs a value after --" + key,
                              declared->required ? "it is required" : "it takes a value");
            }
            value = argv[++i];
        }
        if (!declared->takes_value) value.clear();
        if (args.has(key) && !declared->repeatable) {
            return refuse(entry, "got --" + key + " twice", "an entry takes each parameter once");
        }
        args.params.emplace_back(key, value);
    }
    for (const EntryParam& param : entry.params) {
        if (param.required && !args.has(param.name)) {
            return refuse(entry, "requires --" + param.name, "it is the one parameter this entry needs");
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
            if (param.repeatable) out += " ...";
            continue;
        }
        out += " [--" + param.name;
        if (param.takes_value) out += " <value>";
        out += "]";
        if (param.repeatable) out += " ...";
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
        if (param.repeatable) token += " (repeatable)";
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
