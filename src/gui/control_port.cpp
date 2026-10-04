#include "gui/control_port.h"

#include "cli/embedded_python.h"
#include "gui/app_session.h"
#include "gui/i18n.h"
#include "gui/session_executor.h"
#include "gui/shell.h"
#include "gui/timeline.h"
#include "core/app_paths.h"   // file_exists()：偏好开关那份文件在不在
#include "io/json_writer.h"
#include "operators/registry.h"
#include "report/sha256.h"
#include "runtime/data_dirs.h"

#include <QtCore/QElapsedTimer>
#include <QtCore/QTimer>
#include <QtGui/QGuiApplication>
#include <QtWidgets/QApplication>
#include <QtWidgets/QDialog>
#include <QtWidgets/QStatusBar>
#include <QtWidgets/QWidget>

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <map>
#include <string>
#include <utility>
#include <vector>

#ifdef _WIN32
#include <winsock2.h>
#include <ws2tcpip.h>
#else
#error "the control port is implemented for Windows only (the GUI target is built with vcvars64)"
#endif

namespace mmdm {
namespace gui {
namespace {

// ============================ 三条限额 ============================
//
//   取值照抄官方那条本机桥接（Blender MCP 的 addon.py：中心定时器每 0.05 s 抽一次命令队列、
//   每个客户端 socket 一个有限读超时 —— 那两个数在今天的官方源码里就是 0.05 与 1.0）。
//   请求大小上限与发送超时官方没有给值（它把整条 JSON 攒进 buffer，不设上限），这两条是**这里**
//   定的契约：报在 stdout 那一行、端口文件与每个响应里，判据因此能判「在用的是这一组数」。
constexpr std::size_t kMaxRequestBytes = 1024 * 1024;   // 1 MiB
constexpr int kClientTimeoutMs = 1000;                 // 客户端连上之后多久必须把请求发完
constexpr int kSendTimeoutMs = 10000;                    // 响应从排队到写完的上限
constexpr int kPollIntervalMs = 50;                     // 中心轮询的间隔（官方那个 0.05 s）
constexpr std::size_t kMaxClients = 32;                 // 同时挂着的连接数上限

std::string join_path(const std::string& dir, const std::string& name)
{
    if (dir.empty()) return std::string();
    if (name.empty()) return dir;
    const char last = dir.back();
    if (last == '/' || last == static_cast<char>(0x5C)) return dir + name;
    return dir + "/" + name;
}

std::string trim(const std::string& text)
{
    std::size_t begin = 0;
    std::size_t end = text.size();
    while (begin < end && (text[begin] == ' ' || text[begin] == '\t' || text[begin] == '\r' ||
                           text[begin] == '\n')) {
        ++begin;
    }
    while (end > begin && (text[end - 1] == ' ' || text[end - 1] == '\t' || text[end - 1] == '\r' ||
                           text[end - 1] == '\n')) {
        --end;
    }
    return text.substr(begin, end - begin);
}

std::string declared_field_names(const std::vector<ControlPortField>& fields)
{
    std::string out;
    for (const ControlPortField& field : fields) {
        if (!out.empty()) out += ", ";
        out += field.name;
    }
    return out;
}

std::string data_root()
{
    return mmdm::resolve_data_dirs().root;
}

std::string port_file_path()
{
    const std::string root = data_root();
    if (root.empty()) return std::string();
    return join_path(join_path(root, "config"), control_port_published_file_name());
}

std::string preference_file_path()
{
    const std::string root = data_root();
    if (root.empty()) return std::string();
    return join_path(join_path(root, "config"), control_port_preference_file_name());
}

long long now_ms()
{
    using namespace std::chrono;
    return duration_cast<milliseconds>(steady_clock::now().time_since_epoch()).count();
}

// ============================ 声明表 ============================

const std::vector<ControlPortField>& request_fields()
{
    //   请求字段就是**协议的全部词汇**：出现表外的字段一律点名拒绝（不静默忽略）。
    static const std::vector<ControlPortField> kFields = {
        {"op", true, "which request this is: status / run_operator / run_script"},
        {"operator", false, "run_operator: the operator name, the registry's (not an entry's)"},
        {"params", false, "run_operator: its parameters, named without the -- prefix; "
                         "an undeclared one is refused by the operator's own parameter table"},
        {"context", false, "execute (default, needs no interactive context) or invoke "
                           "(the session, selection and timeline cursor in this window)"},
        {"script", false, "run_script: the code to run, inline (exactly one of script / script_path)"},
        {"script_path", false, "run_script: a Python file to run instead of an inline code string"},
        {"namespace", false, "run_script: fresh (default; a new namespace per request) or "
                             "reuse (keep this port's namespace between requests)"},
    };
    return kFields;
}

const std::vector<ControlPortField>& response_fields()
{
    static const std::vector<ControlPortField> kFields = {
        {"protocol", false, "the wire protocol this response comes from"},
        {"op", false, "the request op this response answers"},
        {"context", false, "the execution context this run used"},
        {"ok", false, "it ran and judged yes"},
        {"refused", false, "it was refused: nothing was done"},
        {"exit_code", false, "the one exit-code mapping (0 judged yes / 1 judged no / 2 refused)"},
        {"status", false, "the status bits, reserved for deferred completion (see status fields)"},
        {"duration_ms", false, "how long this run took on the window's thread"},
        {"text", false, "what this run printed: the operator's log lines, or the script's output"},
        {"traceback", false, "the Python traceback, when the script itself raised"},
        {"log", false, "the operator's log lines, one array element each"},
        {"outputs", false, "the products this run wrote: role / path / bytes / sha256"},
        {"state", false, "the session state read after the run (the same readings the window shows)"},
        {"window", false, "live window readings: geometry, poll counter, whether a modal is up"},
        {"refusal", false, "the one refusal line, verbatim; empty when the run was not refused"},
        {"limits", false, "the three limits in force right now"},
        {"port", false, "the port number (also on the status bar, on stdout and in the port file)"},
        {"address", false, "the address this port is bound to"},
        {"authentication", false, "always none: this port has no authentication at all"},
    };
    return kFields;
}

const std::vector<ControlPortField>& status_fields()
{
    static const std::vector<ControlPortField> kFields = {
        {"state", true, "finished or running: v1 runs every request to completion, so finished"},
        {"complete", true, "the result in this response is the whole result"},
        {"deferred", true, "reserved: true when the work continues after this response "
                           "(deferred completion is not implemented in this version)"},
    };
    return kFields;
}

const std::vector<ControlPortField>& limit_fields()
{
    static const std::vector<ControlPortField> kFields = {
        {"max_request_bytes", true, "a request larger than this is refused by name"},
        {"client_timeout_ms", true, "how long a connected client has to deliver its whole request"},
        {"send_timeout_ms", true, "how long a response has to go out before the connection is dropped"},
    };
    return kFields;
}

const std::vector<ControlPortNotice>& notices()
{
    //   这三句是**这个端口的契约**，帮助与包内 README 各渲染它一次（判据比的是**哪几个 id 在**，
    //   不是措辞 —— 措辞归用户反馈迭代，这里不许变成一句劝告代替事实）。
    static const std::vector<ControlPortNotice> kNotices = {
        {"no-authentication",
         "there is no authentication: this port has no credential, no token and no login of any "
         "kind, so any process on this machine can connect and drive this session"},
        {"loopback-only",
         "it binds 127.0.0.1 only, so nothing off this machine can reach it"},
        {"not-a-security-boundary",
         "it is not a security boundary: it protects nothing, it only makes the same session "
         "scriptable from this machine"},
    };
    return kNotices;
}

}  // namespace

// ============================ 声明的出口 ============================

const std::vector<ControlPortField>& control_port_request_fields() { return request_fields(); }
const std::vector<ControlPortField>& control_port_response_fields() { return response_fields(); }
const std::vector<ControlPortField>& control_port_status_fields() { return status_fields(); }
const std::vector<ControlPortField>& control_port_limit_fields() { return limit_fields(); }
const std::vector<ControlPortNotice>& control_port_notices() { return notices(); }

const char* control_port_protocol() { return "mmdm.control/1"; }
const char* control_port_preference_file_name() { return "control-port"; }
const char* control_port_published_file_name() { return "control-port.json"; }
const char* control_port_loopback_address() { return "127.0.0.1"; }

std::size_t control_port_max_request_bytes() { return kMaxRequestBytes; }
int control_port_client_timeout_ms() { return kClientTimeoutMs; }
int control_port_send_timeout_ms() { return kSendTimeoutMs; }
int control_port_poll_interval_ms() { return kPollIntervalMs; }

namespace {

std::string limits_json()
{
    std::string out = "{";
    out += "\"max_request_bytes\":" + json::integer(static_cast<long long>(kMaxRequestBytes));
    out += ",\"client_timeout_ms\":" + json::integer(kClientTimeoutMs);
    out += ",\"send_timeout_ms\":" + json::integer(kSendTimeoutMs);
    out += "}";
    return out;
}

}  // namespace

std::string control_port_limits_json() { return limits_json(); }

std::string control_port_limits_text()
{
    return "max_request_bytes=" + std::to_string(kMaxRequestBytes) +
           " client_timeout_ms=" + std::to_string(kClientTimeoutMs) +
           " send_timeout_ms=" + std::to_string(kSendTimeoutMs);
}

std::string control_port_help_section()
{
    //   整段由上面那几张声明表渲染（协议里收什么、答什么，这里就写什么）—— 帮助与协议不可能漂。
    const auto render = [](const std::vector<ControlPortField>& fields) {
        std::size_t width = 0;
        std::vector<std::string> tokens;
        for (const ControlPortField& field : fields) {
            std::string token = std::string(field.name) + (field.required ? " (required)" : "");
            if (token.size() > width) width = token.size();
            tokens.push_back(token);
        }
        std::string out;
        for (std::size_t i = 0; i < fields.size(); ++i) {
            out += "    " + tokens[i] + std::string(width - tokens[i].size() + 2, ' ') +
                   fields[i].meaning + "\n";
        }
        return out;
    };
    std::string out = "\ncontrol port:\n";
    out += "  the window opens one on " + std::string(control_port_loopback_address()) +
           " at startup; " + std::string(control_port_protocol()) + "\n";
    out += "  one connection carries one request and one response, each a JSON text ended by a NUL byte\n";
    out += "  request fields:\n";
    out += render(request_fields());
    out += "  response fields:\n";
    out += render(response_fields());
    out += "  status bits (reserved for deferred completion, so that version does not have to change):\n";
    out += render(status_fields());
    out += "  limits: " + control_port_limits_text() + "\n";
    out += "  the flags --port <n> and --no-port pick the port for this run and turn it off for it,\n";
    out += "  and " + std::string(control_port_preference_file_name()) +
           " in the config directory is the preference switch (on / off; absent = on)\n";
    out += "  while a modal dialog is up a request is refused by name and nothing is queued\n";
    out += "  the port number is on the status bar, on one stdout line and in " +
           std::string(control_port_published_file_name()) + " in the config directory\n";
    out += "  notices:\n";
    for (const ControlPortNotice& notice : notices()) {
        out += std::string("    ") + notice.id + ": " + notice.text + "\n";
    }
    return out;
}

// ============================ 偏好开关 ============================

ControlPortPreference read_control_port_preference()
{
    ControlPortPreference preference;
    const std::string path = preference_file_path();
    preference.source = "default";
    if (path.empty()) {
        preference.reason = "no portable data root, so the preference switch has nowhere to live "
                            "(the port stays on)";
        return preference;
    }
    if (!mmdm::file_exists(path)) {
        preference.reason = "no " + path + " (a new install: the port is on unless you turn it off)";
        return preference;
    }
    std::ifstream input(path.c_str(), std::ios::binary);
    if (!input.good()) {
        preference.refused = true;
        preference.message = "[FAIL] the control port preference " + path +
                             " cannot be read (it exists but opening it failed); nothing was done";
        return preference;
    }
    std::string text;
    std::getline(input, text);
    const std::string value = trim(text);
    preference.source = "preference";
    if (value == "on") {
        preference.enabled = true;
        preference.reason = path + " says on";
        return preference;
    }
    if (value == "off") {
        preference.enabled = false;
        preference.reason = path + " says off";
        return preference;
    }
    preference.refused = true;
    preference.message = "[FAIL] the control port preference " + path + " holds '" + value +
                         "', which is neither on nor off (those two are the only values); "
                         "nothing was done - put on or off in that file, or delete it for the default";
    return preference;
}

// ============================ 命令行上那一个开关 ============================

ControlPortRequestParse parse_control_port_request(const std::vector<std::string>& args)
{
    ControlPortRequestParse parsed;
    for (std::size_t i = 0; i < args.size(); ++i) {
        const std::string& token = args[i];
        std::string key = token;
        std::string value;
        bool value_in_token = false;
        if (token.compare(0, 2, "--") == 0) {
            const std::size_t eq = token.find('=');
            if (eq != std::string::npos) {
                key = token.substr(0, eq);
                value = token.substr(eq + 1);
                value_in_token = true;
            }
        }
        if (key == "--no-port") {
            //   给两次与给拼错的名字是一类问题：第二次那个会被静默忽略，而「我以为我开了/关了」
            //   与「程序做了什么」不一致 ⇒ 点名拒绝。
            if (parsed.request.no_port || parsed.request.port_given) {
                parsed.refused = true;
                parsed.exit_code = mmdm::exit_code_refused();
                parsed.message = "[FAIL] entry 'window' got --no-port twice (it takes this global flag "
                                 "once); nothing was done";
                return parsed;
            }
            parsed.request.no_port = true;
            continue;
        }
        if (key != "--port") {
            //   这两个 flag 只属于「不带参数 = 开窗口」那条路，所以那条路上的**任何**别的名字
            //   都是拼错的（静默忽略它，开出来的窗口与问的人想的那件事不是一回事）。
            parsed.refused = true;
            parsed.exit_code = mmdm::exit_code_refused();
            parsed.message = "[FAIL] entry 'window' has no global flag named '" + token +
                             "' (this front end takes --port <n> and --no-port here; the rest of "
                             "its arguments would be silently ignored, so they are refused); nothing "
                             "was done";
            return parsed;
        }
        if (!value_in_token) {
            if (i + 1 >= args.size()) {
                parsed.refused = true;
                parsed.exit_code = mmdm::exit_code_refused();
                parsed.message = "[FAIL] entry 'window' --port needs a port number after it "
                                 "(--port 0 lets the system pick a free one; nothing was done)";
                return parsed;
            }
            value = args[++i];
        }
        char* end = nullptr;
        const long number = std::strtol(value.c_str(), &end, 10);
        if (value.empty() || end == nullptr || *end != '\0' || number < 0 || number > 65535) {
            parsed.refused = true;
            parsed.exit_code = mmdm::exit_code_refused();
            parsed.message = "[FAIL] entry 'window' --port " + value +
                             " is not a port number (0 to 65535, 0 lets the system pick a free "
                             "one); nothing was done";
            return parsed;
        }
        if (parsed.request.port_given || parsed.request.no_port) {
            parsed.refused = true;
            parsed.exit_code = mmdm::exit_code_refused();
            parsed.message = "[FAIL] entry 'window' got --port twice (it takes this global flag once); "
                             "nothing was done";
            return parsed;
        }
        parsed.request.port_given = true;
        parsed.request.port = static_cast<int>(number);
    }
    return parsed;
}

namespace {

// ============================ 请求的 JSON ============================
//
//   这一族协议要**读** JSON，而仓里只有写的那一半（io/json_writer.h）：所以读的那一半住在这里，
//   只实现「一个 JSON 值」这一种形状。读不出来 / 不是对象 ⇒ **点名拒绝**（不猜、不静默）。

struct JsonValue {
    enum class Kind { Null, Bool, Number, String, Array, Object };
    Kind kind = Kind::Null;
    bool boolean = false;
    double number = 0.0;
    std::string text;
    std::vector<JsonValue> items;
    std::vector<std::pair<std::string, JsonValue>> members;
};

class JsonReader {
public:
    explicit JsonReader(const std::string& source) : text_(source) {}

    bool parse(JsonValue* out, std::string* error)
    {
        skip_space();
        if (!value(out, 0)) {
            *error = problem_;
            return false;
        }
        skip_space();
        if (at_ != text_.size()) {
            *error = "there is text after the JSON value at byte " + std::to_string(at_);
            return false;
        }
        return true;
    }

private:
    static constexpr int kMaxDepth = 32;

    void skip_space()
    {
        while (at_ < text_.size()) {
            const char c = text_[at_];
            if (c != ' ' && c != '\t' && c != '\n' && c != '\r') break;
            ++at_;
        }
    }

    bool literal(const char* word)
    {
        const std::size_t size = std::char_traits<char>::length(word);
        if (text_.compare(at_, size, word) != 0) return false;
        at_ += size;
        return true;
    }

    static void append_utf8(std::string& out, std::uint32_t code)
    {
        if (code <= 0x7F) {
            out.push_back(static_cast<char>(code));
        } else if (code <= 0x7FF) {
            out.push_back(static_cast<char>(0xC0 | (code >> 6)));
            out.push_back(static_cast<char>(0x80 | (code & 0x3F)));
        } else {
            out.push_back(static_cast<char>(0xE0 | (code >> 12)));
            out.push_back(static_cast<char>(0x80 | ((code >> 6) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | (code & 0x3F)));
        }
    }

    bool hex4(std::uint32_t* out)
    {
        if (at_ + 4 > text_.size()) return false;
        std::uint32_t code = 0;
        for (int i = 0; i < 4; ++i) {
            const char c = text_[at_++];
            code <<= 4;
            if (c >= '0' && c <= '9') {
                code |= static_cast<std::uint32_t>(c - '0');
            } else if (c >= 'a' && c <= 'f') {
                code |= static_cast<std::uint32_t>(c - 'a' + 10);
            } else if (c >= 'A' && c <= 'F') {
                code |= static_cast<std::uint32_t>(c - 'A' + 10);
            } else {
                return false;
            }
        }
        *out = code;
        return true;
    }

    bool string_value(std::string* out)
    {
        if (at_ >= text_.size() || text_[at_] != '"') return false;
        ++at_;
        out->clear();
        while (at_ < text_.size()) {
            const char c = text_[at_++];
            if (c == '"') return true;
            if (c != '\\') {
                out->push_back(c);
                continue;
            }
            if (at_ >= text_.size()) return false;
            const char escape = text_[at_++];
            switch (escape) {
                case '"': out->push_back('"'); break;
                case '\\': out->push_back('\\'); break;
                case '/': out->push_back('/'); break;
                case 'b': out->push_back('\b'); break;
                case 'f': out->push_back('\f'); break;
                case 'n': out->push_back('\n'); break;
                case 'r': out->push_back('\r'); break;
                case 't': out->push_back('\t'); break;
                case 'u': {
                    std::uint32_t code = 0;
                    if (!hex4(&code)) return false;
                    if (code >= 0xD800 && code <= 0xDBFF && at_ + 1 < text_.size() &&
                        text_[at_] == '\\' && text_[at_ + 1] == 'u') {
                        at_ += 2;
                        std::uint32_t low = 0;
                        if (!hex4(&low)) return false;
                        if (low >= 0xDC00 && low <= 0xDFFF) {
                            code = 0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00);
                        } else {
                            append_utf8(*out, 0xFFFD);
                            code = low;
                        }
                    }
                    append_utf8(*out, code);
                    break;
                }
                default:
                    return false;
            }
        }
        return false;
    }

    bool value(JsonValue* out, int depth)
    {
        if (depth > kMaxDepth) {
            problem_ = "it nests deeper than " + std::to_string(kMaxDepth) + " levels";
            return false;
        }
        if (at_ >= text_.size()) {
            problem_ = "it ends before the value";
            return false;
        }
        const char c = text_[at_];
        if (c == '{') {
            ++at_;
            out->kind = JsonValue::Kind::Object;
            skip_space();
            if (at_ < text_.size() && text_[at_] == '}') {
                ++at_;
                return true;
            }
            for (;;) {
                skip_space();
                std::string key;
                if (!string_value(&key)) {
                    problem_ = "an object key at byte " + std::to_string(at_) +
                               " is not a quoted name";
                    return false;
                }
                skip_space();
                if (at_ >= text_.size() || text_[at_] != ':') {
                    problem_ = "the key '" + key + "' is not followed by ':'";
                    return false;
                }
                ++at_;
                skip_space();
                JsonValue member;
                if (!value(&member, depth + 1)) return false;
                out->members.emplace_back(key, std::move(member));
                skip_space();
                if (at_ < text_.size() && text_[at_] == ',') {
                    ++at_;
                    continue;
                }
                if (at_ < text_.size() && text_[at_] == '}') {
                    ++at_;
                    return true;
                }
                problem_ = "the object is not closed at byte " + std::to_string(at_);
                return false;
            }
        }
        if (c == '[') {
            ++at_;
            out->kind = JsonValue::Kind::Array;
            skip_space();
            if (at_ < text_.size() && text_[at_] == ']') {
                ++at_;
                return true;
            }
            for (;;) {
                skip_space();
                JsonValue item;
                if (!value(&item, depth + 1)) return false;
                out->items.push_back(std::move(item));
                skip_space();
                if (at_ < text_.size() && text_[at_] == ',') {
                    ++at_;
                    continue;
                }
                if (at_ < text_.size() && text_[at_] == ']') {
                    ++at_;
                    return true;
                }
                problem_ = "the array is not closed at byte " + std::to_string(at_);
                return false;
            }
        }
        if (c == '"') {
            out->kind = JsonValue::Kind::String;
            if (!string_value(&out->text)) {
                problem_ = "a string is not closed at byte " + std::to_string(at_);
                return false;
            }
            return true;
        }
        if (literal("true")) {
            out->kind = JsonValue::Kind::Bool;
            out->boolean = true;
            return true;
        }
        if (literal("false")) {
            out->kind = JsonValue::Kind::Bool;
            out->boolean = false;
            return true;
        }
        if (literal("null")) {
            out->kind = JsonValue::Kind::Null;
            return true;
        }
        if (c == '-' || (c >= '0' && c <= '9')) {
            std::size_t end = at_;
            if (text_[end] == '-') ++end;
            while (end < text_.size() && text_[end] >= '0' && text_[end] <= '9') ++end;
            if (end < text_.size() && text_[end] == '.') {
                ++end;
                while (end < text_.size() && text_[end] >= '0' && text_[end] <= '9') ++end;
            }
            if (end < text_.size() && (text_[end] == 'e' || text_[end] == 'E')) {
                ++end;
                if (end < text_.size() && (text_[end] == '+' || text_[end] == '-')) ++end;
                while (end < text_.size() && text_[end] >= '0' && text_[end] <= '9') ++end;
            }
            const std::string token = text_.substr(at_, end - at_);
            char* stop = nullptr;
            const double number = std::strtod(token.c_str(), &stop);
            if (stop == nullptr || *stop != '\0') {
                problem_ = "'" + token + "' is not a number";
                return false;
            }
            at_ = end;
            out->kind = JsonValue::Kind::Number;
            out->number = number;
            return true;
        }
        problem_ = "byte " + std::to_string(at_) + " is not the start of a JSON value";
        return false;
    }

    const std::string& text_;
    std::size_t at_ = 0;
    std::string problem_;
};

const JsonValue* member_of(const JsonValue& object, const std::string& name)
{
    for (const auto& pair : object.members) {
        if (pair.first == name) return &pair.second;
    }
    return nullptr;
}

std::string string_array_json(const std::vector<std::string>& lines)
{
    std::string out = "[";
    for (std::size_t i = 0; i < lines.size(); ++i) {
        if (i != 0) out += ",";
        out += json::quote(lines[i]);
    }
    out += "]";
    return out;
}

// ============================ 响应 ============================

struct PortOutcome {
    bool refused = false;
    int exit_code = 0;
    std::string op;
    std::string context = "execute";
    std::string text;
    std::string traceback;
    std::vector<std::string> log;
    std::vector<mmdm::OperatorOutput> outputs;
    std::string refusal;
};

std::string status_bits_json()
{
    //   状态位为「延迟完成」留位：v1 每个请求都在这一次跑完，所以恒为 finished / true / false。
    //   三格都在声明表 control_port_status_fields() 里；去掉任何一格，那条判据就会红。
    std::string out = "{";
    out += json::quote("state") + ":\"finished\",";
    out += json::quote("complete") + ":true,";
    out += json::quote("deferred") + ":false";
    out += "}";
    return out;
}

std::string window_readings_json(const MainWindow& window, long long polls, long long served,
                                long long dropped, bool modal)
{
    std::string out = "{";
    out += json::quote("width") + ":" + json::integer(window.width());
    out += "," + json::quote("height") + ":" + json::integer(window.height());
    out += "," + json::quote("event_polls") + ":" + json::integer(polls);
    out += "," + json::quote("served") + ":" + json::integer(served);
    out += "," + json::quote("dropped") + ":" + json::integer(dropped);
    out += "," + json::quote("modal") + ":" + std::string(modal ? "true" : "false");
    //   状态栏那两格此刻**真的印着**什么（活控件读数，不是缓存的一份）：三处报出之一在第二格。
    out += "," + json::quote("statusbar") + ":" + json::quote(window.statusbar_message().toStdString());
    out += "," + json::quote("statusbar_port") + ":" +
           json::quote(window.control_port_text().toStdString());
    out += "}";
    return out;
}

std::string response_json(const MainWindow& window, const PortOutcome& outcome, long long duration_ms,
                         long long polls, long long served, long long dropped, bool modal, int port)
{
    std::string out = "{";
    out += json::quote("protocol") + ":" + json::quote(control_port_protocol());
    out += "," + json::quote("op") + ":" + json::quote(outcome.op);
    out += "," + json::quote("context") + ":" + json::quote(outcome.context);
    out += "," + json::quote("ok") + ":" + std::string(outcome.refused ? "false" : "true");
    out += "," + json::quote("refused") + ":" + std::string(outcome.refused ? "true" : "false");
    out += "," + json::quote("exit_code") + ":" + json::integer(outcome.exit_code);
    out += "," + json::quote("status") + ":" + status_bits_json();
    out += "," + json::quote("duration_ms") + ":" + json::integer(duration_ms);
    out += "," + json::quote("text") + ":" + json::quote(outcome.text);
    out += "," + json::quote("traceback") + ":" + json::quote(outcome.traceback);
    out += "," + json::quote("log") + ":" + string_array_json(outcome.log);
    out += "," + json::quote("outputs") + ":[";
    for (std::size_t i = 0; i < outcome.outputs.size(); ++i) {
        if (i != 0) out += ",";
        out += "{" + json::quote("role") + ":" + json::quote(outcome.outputs[i].role);
        out += "," + json::quote("path") + ":" + json::quote(outcome.outputs[i].path);
        out += "," + json::quote("bytes") + ":" + json::integer(outcome.outputs[i].bytes);
        out += "," + json::quote("sha256") + ":" + json::quote(outcome.outputs[i].sha256) + "}";
    }
    out += "]";
    out += "," + json::quote("state") + ":" +
           session_state_json(window.session(), has_a_real_window(), "control_port");
    out += "," + json::quote("window") + ":" +
           window_readings_json(window, polls, served, dropped, modal);
    out += "," + json::quote("refusal") + ":" + json::quote(outcome.refusal);
    out += "," + json::quote("limits") + ":" + limits_json();
    out += "," + json::quote("port") + ":" + json::integer(port);
    out += "," + json::quote("address") + ":" + json::quote(control_port_loopback_address());
    out += "," + json::quote("authentication") + ":" + json::quote("none");
    out += "}";
    return out;
}

PortOutcome refusal_outcome(const std::string& op, const std::string& context, const std::string& line)
{
    PortOutcome outcome;
    outcome.op = op;
    outcome.context = context;
    outcome.refused = true;
    outcome.exit_code = mmdm::exit_code_refused();
    outcome.refusal = line;
    outcome.text = line;
    return outcome;
}

// ============================ 一个客户端 ============================

struct Client {
    SOCKET socket = INVALID_SOCKET;
    std::string incoming;
    std::string request;
    bool overflow = false;    // 请求超了上限：还在收（客户端要能把请求发完才读得到答复），但不再攒
    bool saw_eof = false;
    bool have_request = false;
    bool answered = false;    // 这一条已经答复过（回完即关）
    bool dead = false;
    long long last_progress_ms = 0;
    std::string outgoing;
    std::size_t sent = 0;
    long long queued_ms = 0;
};

}  // namespace

// ============================ 开不开、开在几号（先于窗口的决定） ============================

ControlPortPlan plan_control_port(const ControlPortRequest& request)
{
    ControlPortPlan plan;
    if (request.no_port) {
        plan.enabled = false;
        plan.source = "command-line";
        plan.reason = "--no-port turned it off for this run";
        return plan;
    }
    const ControlPortPreference preference = read_control_port_preference();
    if (preference.refused) {
        plan.refused = true;
        plan.exit_code = mmdm::exit_code_refused();
        plan.message = preference.message;
        return plan;
    }
    plan.enabled = preference.enabled;
    plan.source = preference.source;
    plan.reason = preference.reason;
    if (request.port_given) {
        //   命令行给的端口号赢过偏好开关（「这一跑我要监听几号」是最具体的那一份意图）；
        //   --no-port 则赢过一切（它明确说这一跑不要它）。
        plan.port = request.port;
        plan.source = "command-line";
        plan.reason = "--port " + std::to_string(request.port) + " (asked for on the command line)";
    }
    return plan;
}

// ============================ 服务本体 ============================

struct ControlPort::Impl {
    MainWindow* window = nullptr;
    std::unique_ptr<WindowSessionBinding> binding;
    std::unique_ptr<mmdm::ScriptInterpreter> interpreter;   // namespace=reuse 的那一份命名空间
    QTimer timer;
    SOCKET listener = INVALID_SOCKET;
    bool winsock_ready = false;
    std::vector<Client> clients;
    long long polls = 0;
    long long served = 0;
    long long dropped = 0;
    int port = 0;
    std::string address;
    std::string file;
    std::string source;
    mmdm::BoneSelection selected;   // 借给这一次调用的选择（现读，不缓存）

    ~Impl() { close_listener(); }

    void close_listener()
    {
        if (listener != INVALID_SOCKET) {
            ::closesocket(listener);
            listener = INVALID_SOCKET;
        }
        for (Client& client : clients) {
            if (client.socket != INVALID_SOCKET) ::closesocket(client.socket);
        }
        clients.clear();
        if (winsock_ready) {
            WSACleanup();
            winsock_ready = false;
        }
    }

    static void set_non_blocking(SOCKET socket)
    {
        u_long mode = 1;
        ::ioctlsocket(socket, FIONBIO, &mode);
    }

    bool modal_up()
    {
        //   「忙」读的是**活控件**：树上有没有一个顶层的、亮着的模态窗口。
        //   为什么不是光问 QApplication::activeModalWidget()：offscreen 下没有真的激活，
        //   那个函数会答 nullptr，于是模态期那条拒绝在无头下会被绕过去。
        for (QWidget* widget : QApplication::topLevelWidgets()) {
            if (widget == nullptr || !widget->isVisible()) continue;
            if (widget->isModal() || widget->testAttribute(Qt::WA_ShowModal) ||
                widget->windowModality() != Qt::NonModal) {
                return true;
            }
        }
        return QApplication::activeModalWidget() != nullptr ||
               QApplication::activePopupWidget() != nullptr;
    }

    void refuse(const std::string& op, const std::string& context, const std::string& line,
                Client* target)
    {
        const std::string body =
            response_json(*window, refusal_outcome(op, context, line), 0, polls, served, dropped,
                          modal_up(), port);
        ++dropped;
        if (target != nullptr) {
            target->outgoing = body + std::string(1, '\0');
            target->sent = 0;
            target->queued_ms = now_ms();
            target->answered = true;
        }
    }

    void poll()
    {
        ++polls;
        if (listener == INVALID_SOCKET) return;

        // ---- 1) accept（新连接；名额用完了就把那句话写出去再关 —— 失败要看得见） ----
        std::vector<SOCKET> fresh;
        for (;;) {
            sockaddr_in peer;
            int peer_size = sizeof(peer);
            const SOCKET accepted = ::accept(listener, reinterpret_cast<sockaddr*>(&peer), &peer_size);
            if (accepted == INVALID_SOCKET) break;
            set_non_blocking(accepted);
            fresh.push_back(accepted);
            if (fresh.size() >= kMaxClients) break;
        }
        for (const SOCKET socket : fresh) {
            Client client;
            client.socket = socket;
            client.last_progress_ms = now_ms();
            if (clients.size() >= kMaxClients) {
                ++dropped;
                client.outgoing =
                    response_json(*window,
                                  refusal_outcome("", "execute",
                                                  "control_port: refusing: " +
                                                      std::to_string(kMaxClients) +
                                                      " connections are already open on this port; "
                                                      "this one was not run; nothing was done"),
                                  0, polls, served, dropped, modal_up(), port) +
                    std::string(1, '\0');
                client.answered = true;
            }
            clients.push_back(client);
        }

        // ---- 2) 收（每条连接一条请求，NUL 字节就是那条分隔符） ----
        for (Client& client : clients) {
            if (!client.dead) read_ready(client);
        }

        // ---- 3) 一次最多执行一条（GUI 线程在请求之间必须还能动） ----
        execute_one();

        // ---- 4) 把响应写出去（非阻塞 socket 上部分发送排队续写） ----
        for (Client& client : clients) {
            if (!client.dead) write_ready(client);
        }

        // ---- 5) 两条超时 ----
        apply_timeouts();

        // ---- 6) 收掉写完的（回完即关） ----
        for (std::size_t i = 0; i < clients.size();) {
            if (clients[i].dead) {
                if (clients[i].socket != INVALID_SOCKET) ::closesocket(clients[i].socket);
                clients.erase(clients.begin() + static_cast<std::ptrdiff_t>(i));
                continue;
            }
            ++i;
        }
    }

    void read_ready(Client& client)
    {
        char buffer[16384];
        for (;;) {
            const int got = ::recv(client.socket, buffer, sizeof(buffer), 0);
            if (got > 0) {
                client.last_progress_ms = now_ms();
                if (client.overflow) {
                    //   超限之后仍然把这一批读完，但只找那个 NUL：客户端要能把请求发完，
                    //   否则我们在它还在写的时候关连接，它读不到那句点名拒绝（只会看到 reset）。
                    if (!client.have_request &&
                        memchr(buffer, 0, static_cast<std::size_t>(got)) != nullptr) {
                        client.have_request = true;
                    }
                    continue;
                }
                if (client.incoming.size() + static_cast<std::size_t>(got) > kMaxRequestBytes) {
                    client.overflow = true;
                    client.incoming.clear();
                    continue;
                }
                client.incoming.append(buffer, static_cast<std::size_t>(got));
                continue;
            }
            if (got == 0) {
                client.saw_eof = true;
                break;
            }
            const int failure = WSAGetLastError();
            if (failure == WSAEWOULDBLOCK) break;
            client.dead = true;
            break;
        }
        if (client.have_request) return;
        if (client.overflow) {
            //   超限的那一条：等那个 NUL 或者对端关掉写的那一半，再给点名拒绝。
            if (client.saw_eof) client.have_request = true;
            return;
        }
        const std::size_t nul = client.incoming.find('\0');
        if (nul != std::string::npos) {
            client.request = client.incoming.substr(0, nul);
            client.incoming.erase(0, nul + 1);
            client.have_request = true;
            return;
        }
        //   半关也算一条请求的结尾（客户端发完就 shutdown(WRITE) 是自然的「我说完了」）。
        if (client.saw_eof && !client.incoming.empty()) {
            client.request = client.incoming;
            client.incoming.clear();
            client.have_request = true;
        }
    }

    void write_ready(Client& client)
    {
        //   ★ 部分发送**排队**，下一次轮询续写。非阻塞 socket 上用阻塞式 sendall 会在这里抛
        //   WSAEWOULDBLOCK 或者干脆把 GUI 线程挂住 —— 两种都留下半截响应。
        while (client.sent < client.outgoing.size()) {
            const std::size_t left = client.outgoing.size() - client.sent;
            const int chunk = static_cast<int>(left > 0x4000 ? 0x4000 : left);
            const int sent = ::send(client.socket, client.outgoing.data() + client.sent, chunk, 0);
            if (sent > 0) {
                client.sent += static_cast<std::size_t>(sent);
                continue;
            }
            if (sent < 0) {
                const int failure = WSAGetLastError();
                if (failure == WSAEWOULDBLOCK) return;   // 下一次轮询续写
                client.dead = true;
                return;
            }
            client.dead = true;
            return;
        }
        if (!client.outgoing.empty()) client.dead = true;   // 回完即关
    }

    void execute_one()
    {
        for (Client& client : clients) {
            if (client.dead || !client.have_request || client.answered) continue;
            const long long began = now_ms();
            PortOutcome outcome;
            if (client.overflow) {
                outcome = refusal_outcome("", "execute",
                                         "control_port: refusing: the request is larger than " +
                                             control_port_limits_text() +
                                             "; it was not run and nothing was done");
            } else if (modal_up()) {
                //   ★ 忙（模态对话框期间）= **具名拒绝**，而且**不排队**：堆积起来的请求会在对话框
                //   关掉之后一起跑出来，那比拒绝更坏。
                outcome = refusal_outcome("", "execute",
                                         "control_port: refusing: the window is busy (a modal dialog "
                                         "is up), so this request was not run and nothing was "
                                         "queued; nothing was done");
            } else {
                outcome = run_request(client.request);
            }
            client.request.clear();
            client.have_request = false;
            client.answered = true;
            ++served;
            client.outgoing = response_json(*window, outcome, now_ms() - began, polls, served, dropped,
                                            modal_up(), port) +
                              std::string(1, '\0');
            client.sent = 0;
            client.queued_ms = now_ms();
            return;
        }
    }

    void apply_timeouts()
    {
        const long long clock = now_ms();
        for (Client& client : clients) {
            if (client.dead) continue;
            if (!client.answered && clock - client.last_progress_ms > kClientTimeoutMs) {
                //   客户端连上了却没把一条请求发完：具名拒绝 + 关闭（不静默挂着）。
                refuse("", "execute",
                       "control_port: refusing: the client had not delivered a whole request within " +
                           std::to_string(kClientTimeoutMs) + " ms (" + control_port_limits_text() +
                           "); the connection was dropped and nothing was done",
                       &client);
                continue;
            }
            if (client.answered && !client.dead && clock - client.queued_ms > kSendTimeoutMs) {
                //   响应写不出去（客户端不收）：到这里就**放弃**并关掉，而不是永远挂着。
                ++dropped;
                std::fprintf(stderr,
                             "[WARN] control_port: a response was still unsent %lld ms after it was "
                             "queued (%s); the connection was dropped\n",
                             static_cast<long long>(clock - client.queued_ms),
                             control_port_limits_text().c_str());
                std::fflush(stderr);
                client.dead = true;
            }
        }
    }

    // ---- 一次请求的派发：算子走注册表那一份，脚本走执行器那一份 ----
    PortOutcome run_request(const std::string& text)
    {
        PortOutcome outcome;
        outcome.op = "status";
        JsonValue root;
        std::string problem;
        JsonReader reader(text);
        if (!reader.parse(&root, &problem)) {
            return refusal_outcome("", "execute",
                                   "control_port: refusing: the request is not one JSON value (" +
                                       problem + "); nothing was done");
        }
        if (root.kind != JsonValue::Kind::Object) {
            return refusal_outcome("", "execute",
                                   "control_port: refusing: the request is not a JSON object; "
                                   "nothing was done");
        }
        for (const auto& pair : root.members) {
            bool declared = false;
            for (const ControlPortField& field : request_fields()) {
                declared = declared || field.name == pair.first;
            }
            if (declared) continue;
            //   ★ 拼错的字段**点名拒绝**（本仓既有不变量：静默忽略一个不认识的名字，
            //   会让人以为它生效了）
            return refusal_outcome("", "execute",
                                   "control_port: refusing: the request has no field named '" +
                                       pair.first + "' (it declares: " +
                                       declared_field_names(request_fields()) +
                                       "); an undeclared field would be silently ignored, so it is "
                                       "refused; nothing was done");
        }

        const JsonValue* op = member_of(root, "op");
        if (op == nullptr || op->kind != JsonValue::Kind::String) {
            return refusal_outcome("", "execute",
                                   "control_port: refusing: the request has no 'op' field naming what "
                                   "it wants (one of: status / run_operator / run_script); nothing "
                                   "was done");
        }
        const std::string name = op->text;
        outcome.op = name;
        if (name == "status") {
            outcome.text = "the control port on " + std::string(control_port_loopback_address()) +
                           " answered a status request without running anything";
            return outcome;
        }
        if (name == "run_operator") return run_operator(root);
        if (name == "run_script") return run_script(root);
        return refusal_outcome(name, outcome.context,
                               "control_port: refusing: no request op named '" + name +
                                   "' (it declares: status / run_operator / run_script); nothing was "
                                   "done");
    }

    bool context_of(const JsonValue& root, std::string* context, std::string* problem)
    {
        *context = "execute";
        const JsonValue* value = member_of(root, "context");
        if (value == nullptr) return true;
        if (value->kind != JsonValue::Kind::String) {
            *problem = "control_port: refusing: 'context' is not a string (execute or invoke); "
                       "nothing was done";
            return false;
        }
        if (value->text == "execute" || value->text == "invoke") {
            *context = value->text;
            return true;
        }
        *problem = "control_port: refusing: no execution context named '" + value->text +
                   "' (it declares: execute / invoke); nothing was done";
        return false;
    }

    //   交互上下文：窗口里那个会话的一次**便宜借用视图**（会话、选择、时间轴游标）。
    //   没有会话时它就是一个**答复**（scene 为空 ⇒ 算子自己的 poll 点名缺什么），不是没填的字段。
    mmdm::InteractionContext borrow_context()
    {
        mmdm::InteractionContext context;
        selected = mmdm::BoneSelection();
        AppSession& session = window->session();
        const int bone = session.state().selected_bone;
        if (bone >= 0) {
            selected.model = 0;
            selected.bones.push_back(static_cast<std::size_t>(bone));
        }
        context.selection = &selected;
        TimelineSession* timeline = session.timeline_session();
        if (timeline == nullptr) return context;
        context.scene = &timeline->scene_for_write_back();
        context.active_model = 0;
        context.frame = static_cast<mmdm::FrameIndex>(session.state().frame);
        context.journal = &timeline->undo_stack();
        context.ik_graph = timeline->ik_graph_for_write_back();
        return context;
    }

    PortOutcome run_operator(const JsonValue& root)
    {
        PortOutcome outcome;
        outcome.op = "run_operator";
        std::string problem;
        if (!context_of(root, &outcome.context, &problem)) {
            return refusal_outcome("run_operator", "execute", problem);
        }
        const JsonValue* name = member_of(root, "operator");
        if (name == nullptr || name->kind != JsonValue::Kind::String) {
            return refusal_outcome("run_operator", outcome.context,
                                   "control_port: refusing: a run_operator request has no 'operator' "
                                   "field naming the operator to run; nothing was done");
        }
        mmdm::Params params;
        const JsonValue* table = member_of(root, "params");
        if (table != nullptr) {
            if (table->kind != JsonValue::Kind::Object) {
                return refusal_outcome("run_operator", outcome.context,
                                       "control_port: refusing: 'params' is not an object of "
                                       "parameter names and values; nothing was done");
            }
            for (const auto& pair : table->members) {
                if (pair.second.kind != JsonValue::Kind::String &&
                    pair.second.kind != JsonValue::Kind::Number &&
                    pair.second.kind != JsonValue::Kind::Bool) {
                    return refusal_outcome("run_operator", outcome.context,
                                           "control_port: refusing: the parameter '" + pair.first +
                                               "' is not a string, a number or a boolean; nothing "
                                               "was done");
                }
                std::string value;
                if (pair.second.kind == JsonValue::Kind::Number) {
                    char buffer[64];
                    std::snprintf(buffer, sizeof(buffer), "%.17g", pair.second.number);
                    value = buffer;
                } else if (pair.second.kind == JsonValue::Kind::Bool) {
                    value = pair.second.boolean ? "true" : "false";
                } else {
                    value = pair.second.text;
                }
                params[pair.first] = value;
            }
        }

        mmdm::InteractionContext borrowed;
        mmdm::InteractionContext* context = nullptr;
        if (outcome.context == "invoke") {
            borrowed = borrow_context();
            context = &borrowed;
        }
        mmdm::OperatorResult result;
        std::string why;
        //   ★ 算子**只有一份**：命令行走的就是这个 call_operator()，所以「同一个参数组合在两个前端
        //   得到同一句点名、同一个退出码、同样的产物字节」是结构上成立的，不是两处对齐出来的。
        const mmdm::CallStatus status =
            mmdm::call_operator(name->text, params, result,
                                outcome.context == "invoke" ? mmdm::ExecutionPath::Invoke
                                                            : mmdm::ExecutionPath::Execute,
                                context, &why);
        outcome.log = result.log;
        outcome.outputs = result.outputs;
        outcome.exit_code = mmdm::exit_code_for(status, result.ok);
        outcome.refused = outcome.exit_code == mmdm::exit_code_refused();
        std::string text;
        for (const std::string& line : result.log) {
            if (!text.empty()) text += "\n";
            text += line;
        }
        outcome.text = text;
        if (outcome.refused) {
            outcome.refusal =
                why.empty() ? ("control_port: the operator '" + name->text + "' refused the call (" +
                               std::string(mmdm::call_status_name(status)) +
                               "); nothing was done")
                            : why;
            outcome.text = outcome.refusal;
        }
        return outcome;
    }

    PortOutcome run_script(const JsonValue& root)
    {
        PortOutcome outcome;
        outcome.op = "run_script";
        std::string problem;
        if (!context_of(root, &outcome.context, &problem)) {
            return refusal_outcome("run_script", "execute", problem);
        }

        const JsonValue* inline_code = member_of(root, "script");
        const JsonValue* file = member_of(root, "script_path");
        if (inline_code != nullptr && file != nullptr) {
            return refusal_outcome("run_script", outcome.context,
                                   "control_port: refusing: a run_script request names both 'script' "
                                   "and 'script_path' (they are two forms of the same thing, and "
                                   "silently picking one of them would be guessing); nothing was "
                                   "done");
        }
        std::string code;
        if (inline_code != nullptr) {
            if (inline_code->kind != JsonValue::Kind::String) {
                return refusal_outcome("run_script", outcome.context,
                                       "control_port: refusing: 'script' is not a string of code; "
                                       "nothing was done");
            }
            code = inline_code->text;
        } else if (file != nullptr) {
            if (file->kind != JsonValue::Kind::String) {
                return refusal_outcome("run_script", outcome.context,
                                       "control_port: refusing: 'script_path' is not a string; "
                                       "nothing was done");
            }
            std::ifstream input(file->text.c_str(), std::ios::binary);
            if (!input.good()) {
                return refusal_outcome("run_script", outcome.context,
                                       "control_port: refusing: cannot open the script '" +
                                           file->text + "'; nothing was done");
            }
            std::getline(input, code, '\0');
        } else {
            return refusal_outcome("run_script", outcome.context,
                                   "control_port: refusing: a run_script request has neither 'script' "
                                   "nor 'script_path' (inline code or a file path); nothing was done");
        }

        bool reuse = false;
        const JsonValue* space = member_of(root, "namespace");
        if (space != nullptr) {
            if (space->kind != JsonValue::Kind::String ||
                (space->text != "fresh" && space->text != "reuse")) {
                const std::string named =
                    space->kind == JsonValue::Kind::String ? space->text : std::string("(not a string)");
                return refusal_outcome("run_script", outcome.context,
                                       "control_port: refusing: no namespace named '" + named +
                                           "' (it declares: fresh / reuse); nothing was done");
            }
            reuse = space->text == "reuse";
        }

        //   ★ 执行器**只有一份**（cli/embedded_python.cpp 的 ScriptInterpreter）：控制台、命令行上的
        //   脚本入口与这个端口都调它。会话由**这一次**的绑定给出，绑与解都在执行之内完成。
        std::unique_ptr<mmdm::ScriptInterpreter> fresh;
        if (reuse) {
            if (interpreter == nullptr) interpreter.reset(new mmdm::ScriptInterpreter());
        } else {
            fresh.reset(new mmdm::ScriptInterpreter());
        }
        mmdm::ScriptInterpreter& runner = reuse ? *interpreter : *fresh;
        set_session_binding(binding.get());
        const mmdm::ScriptReport report = runner.run(code);
        clear_session_binding();
        if (binding != nullptr) binding->note(code, report);
        outcome.text = report.text;
        outcome.traceback = report.traceback;
        outcome.exit_code = report.exit_code;
        if (report.refused || !report.ran) {
            outcome.refused = report.refused;
            outcome.refusal = report.refused ? report.refusal : report.problem;
            if (outcome.refusal.empty()) {
                outcome.refusal =
                    "control_port: the script did not run (" + report.problem + "); nothing was done";
            }
        }
        return outcome;
    }
};

ControlPort::ControlPort() : impl_(new Impl()) {}

ControlPort::~ControlPort() { stop(); }

bool ControlPort::listening() const { return impl_ != nullptr && impl_->listener != INVALID_SOCKET; }
int ControlPort::port() const { return impl_ != nullptr ? impl_->port : 0; }
std::string ControlPort::address() const { return impl_ != nullptr ? impl_->address : std::string(); }
std::string ControlPort::file() const { return impl_ != nullptr ? impl_->file : std::string(); }
std::string ControlPort::source() const { return impl_ != nullptr ? impl_->source : std::string(); }
long long ControlPort::polls() const { return impl_ != nullptr ? impl_->polls : 0; }
long long ControlPort::served() const { return impl_ != nullptr ? impl_->served : 0; }
long long ControlPort::dropped() const { return impl_ != nullptr ? impl_->dropped : 0; }
bool ControlPort::modal_up() const { return impl_ != nullptr && impl_->modal_up(); }

namespace {

//   报出的三处之一：stdout **一行**。它由这一处生成，所以「三处是同一个数字」是结构上成立的。
std::string report_line(bool listening, const std::string& address, int port, const std::string& source,
                        const std::string& reason, const std::string& file, const std::string& warning)
{
    char pid[32];
    std::snprintf(pid, sizeof(pid), "%lld", static_cast<long long>(GetCurrentProcessId()));
    std::string line = "[PORT] listening=" + std::string(listening ? "1" : "0");
    line += " address=" + address;
    line += " port=" + std::to_string(listening ? port : 0);
    line += " protocol=" + std::string(control_port_protocol());
    line += " pid=" + std::string(pid);
    line += " authentication=none";
    line += " limits=" + control_port_limits_text();
    line += " file=" + (file.empty() ? std::string("(none)") : file);
    line += " source=" + source;
    line += " reason=\"" + reason + "\"";
    if (!warning.empty()) line += " [WARN] " + warning;
    return line;
}

}  // namespace

ControlPortStart ControlPort::start(MainWindow& window, const ControlPortPlan& plan)
{
    ControlPortStart started;
    Impl& impl = *impl_;
    impl.window = &window;
    started.source = plan.source;
    started.reason = plan.reason;

    if (!plan.enabled) {
        //   关掉是**看得见**的：状态栏那一格与 stdout 那一行都说明白为什么没开。
        window.set_control_port_text(i18n::tr("status.control_port_off").arg(plan.reason.c_str()));
        started.report_line =
            report_line(false, control_port_loopback_address(), 0, plan.source, plan.reason,
                        std::string(), std::string());
        return started;
    }

    WSADATA startup;
    if (WSAStartup(MAKEWORD(2, 2), &startup) != 0) {
        impl.close_listener();
        return started;
    }
    impl.winsock_ready = true;
    const SOCKET listener = ::socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (listener == INVALID_SOCKET) {
        impl.close_listener();
        return started;
    }
    Impl::set_non_blocking(listener);
    sockaddr_in local;
    std::memset(&local, 0, sizeof(local));
    local.sin_family = AF_INET;
    local.sin_port = htons(static_cast<unsigned short>(plan.port));
    //   ★ 只绑回环：INADDR_ANY（0.0.0.0）会让别的机器连上来，而这一族**没有鉴权**。
    local.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    if (::bind(listener, reinterpret_cast<sockaddr*>(&local), sizeof(local)) != 0 ||
        ::listen(listener, 8) != 0) {
        const int failure = WSAGetLastError();
        ::closesocket(listener);
        impl.winsock_ready = false;
        WSACleanup();
        std::string why = failure == WSAEADDRINUSE
                              ? std::string("that port number is already in use")
                              : ("the socket refused to listen (Win32 error " +
                                 std::to_string(failure) + ")");
        //   开不起来 = **具名拒绝**：窗口不跑、端口不写、进程按 rc=2 退出。
        started.refused = true;
        started.exit_code = mmdm::exit_code_refused();
        started.message = "[FAIL] the control port cannot listen on " +
                          std::string(control_port_loopback_address()) + ":" +
                          std::to_string(plan.port) + ": " + why +
                          "; nothing was done (the window did not start)";
        return started;
    }
    sockaddr_in bound;
    std::memset(&bound, 0, sizeof(bound));
    int bound_size = sizeof(bound);
    ::getsockname(listener, reinterpret_cast<sockaddr*>(&bound), &bound_size);
    impl.listener = listener;
    impl.port = ntohs(bound.sin_port);
    impl.address = control_port_loopback_address();
    impl.source = plan.source;

    impl.binding.reset(new WindowSessionBinding(&window.session(), &window, has_a_real_window(),
                                                 std::string("control_port")));

    //   ★ 一个**中心轮询**，不许每请求一个定时器（官方那条桥接就是这么做的：定时器抽干队列）。
    QObject::connect(&impl.timer, &QTimer::timeout, &impl.timer, [this]() { impl_->poll(); });
    impl.timer.start(control_port_poll_interval_ms());

    // ---- 端口文件（报出之二）：便携数据目录里那份 JSON，干净退出时删掉 ----
    const mmdm::DataDirs dirs = mmdm::resolve_data_dirs();
    std::string ensure_error;
    std::string warning;
    if (!mmdm::ensure_data_dirs(dirs, &ensure_error)) {
        warning = "the port file could not be placed: " + ensure_error;
    } else {
        const std::string path = port_file_path();
        char pid[32];
        std::snprintf(pid, sizeof(pid), "%lld", static_cast<long long>(GetCurrentProcessId()));
        std::string body = "{";
        body += json::quote("address") + ":" + json::quote(impl.address);
        body += "," + json::quote("port") + ":" + json::integer(impl.port);
        body += "," + json::quote("protocol") + ":" + json::quote(control_port_protocol());
        body += "," + json::quote("pid") + ":" + json::quote(pid);
        body += "," + json::quote("authentication") + ":" + json::quote("none");
        body += "," + json::quote("limits") + ":" + limits_json();
        body += "}\n";
        std::ofstream output(path.c_str(), std::ios::binary | std::ios::trunc);
        if (!output.good()) {
            warning = "cannot write " + path;
        } else {
            output << body;
            output.flush();
            if (!output.good()) {
                warning = "cannot write " + path;
            } else {
                impl.file = path;
            }
        }
    }

    started.listening = true;
    started.address = impl.address;
    started.port = impl.port;
    started.file = impl.file;
    started.report_line =
        report_line(true, impl.address, impl.port, plan.source, plan.reason, impl.file, warning);

    // ---- 状态栏那一格（报出之一）：同一个数字，界面文案走语言目录 ----
    const std::string shown = impl.address + ":" + std::to_string(impl.port);
    window.set_control_port_text(i18n::tr("status.control_port").arg(shown.c_str()));

    //   验收注入：让模态期那条拒绝能被**无头**驱动（$MMDM_CONTROL_PORT_MODAL=1 ⇒ 真开一个模态对话框）。
    //   它只负责**造出那个局面**；「忙」的判定读的是活控件树，不是这个变量。
    const char* injection = std::getenv("MMDM_CONTROL_PORT_MODAL");
    if (injection != nullptr && *injection != '\0' && std::string(injection) != "0") {
        QDialog* dialog = new QDialog(&window);
        dialog->setObjectName(QString::fromUtf8("mmdm_control_port_modal"));
        dialog->setWindowTitle(QString::fromUtf8("control port busy (acceptance injection)"));
        dialog->setModal(true);
        dialog->resize(240, 120);
        dialog->show();
    }
    return started;
}

void ControlPort::stop()
{
    if (impl_ == nullptr) return;
    Impl& impl = *impl_;
    impl.timer.stop();
    if (!impl.file.empty()) {
        std::remove(impl.file.c_str());
        impl.file.clear();
    }
    impl.interpreter.reset();
    impl.binding.reset();
    impl.close_listener();
    if (impl.window != nullptr) impl.window->set_control_port_text(QString());
    impl.window = nullptr;
}

}  // namespace gui
}  // namespace mmdm
