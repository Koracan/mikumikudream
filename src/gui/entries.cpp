#include "gui/entries.h"

#include "gui/param_groups.h"   // 参数组：会话来源 / 请求序列 / 输出（声明只有那一份）
#include "gui/screenshot.h"   // 截图宽高的默认值只有一个来源（--size 的那句帮助从这里取值）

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
        if (args.has(key)) {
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
