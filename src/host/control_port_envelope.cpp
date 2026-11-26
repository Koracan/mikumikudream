#include "host/control_port.h"

#include "host/python_script.h"
#include "host/control_port_declaration.h"
#include "io/text_builder.h"

#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <fstream>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <string_view>
#include <thread>
#include <utility>
#include <vector>

#include "host/control_port_internal.h"

namespace mmdm {

using namespace mmdm::control_port_detail;

namespace control_port_detail {

std::string trim(const std::string &text) {
    std::size_t begin = 0;
    std::size_t end = text.size();
    while (begin < end && (text[begin] == ' ' || text[begin] == '\t' || text[begin] == '\r' || text[begin] == '\n')) {
        ++begin;
    }
    while (end > begin &&
           (text[end - 1] == ' ' || text[end - 1] == '\t' || text[end - 1] == '\r' || text[end - 1] == '\n')) {
        --end;
    }
    return text.substr(begin, end - begin);
}

long long now_ms() {
    using namespace std::chrono;
    return duration_cast<milliseconds>(steady_clock::now().time_since_epoch()).count();
}

std::string peer_name(const sockaddr_in &peer) {
    char host[64] = {0};
    if (::inet_ntop(AF_INET, &peer.sin_addr, host, sizeof(host)) == nullptr) {
        std::snprintf(host, sizeof(host), "(unreadable address)");
    }
    return io::TextBuilder().literal(host).push(':').integer(ntohs(peer.sin_port)).take();
}

const JsonValue *member_of(const JsonValue &object, const std::string &name) {
    for (const auto &pair : object.members) {
        if (pair.first == name)
            return &pair.second;
    }
    return nullptr;
}

std::string first_line_of(const std::string &text, std::size_t limit) {
    std::size_t begin = 0;
    for (;;) {
        const std::size_t end = text.find('\n', begin);
        const std::string line = trim(text.substr(begin, end == std::string::npos ? std::string::npos : end - begin));
        if (!line.empty()) {
            if (line.size() <= limit)
                return line;
            return io::TextBuilder().literal(std::string_view(line).substr(0, limit)).literal("...").take();
        }
        if (end == std::string::npos)
            return std::string();
        begin = end + 1;
    }
}

namespace {

void skip_json_space(const std::string &text, std::size_t *at) {
    while (*at < text.size() && (text[*at] == ' ' || text[*at] == '\t' || text[*at] == '\n' || text[*at] == '\r'))
        ++*at;
}

bool read_a_json_string(const std::string &text, std::size_t *at, std::string *out) {
    if (*at >= text.size() || text[*at] != '"')
        return false;
    ++*at;
    out->clear();
    while (*at < text.size()) {
        const char c = text[(*at)++];
        if (c == '"')
            return true;
        if (c != '\\') {
            out->push_back(c);
            continue;
        }
        if (*at >= text.size())
            return false;
        const char escape = text[(*at)++];
        if (escape == 'n')
            out->push_back('\n');
        else if (escape == 't')
            out->push_back('\t');
        else if (escape == 'r')
            out->push_back('\r');
        else if (escape == 'u')
            *at += 4;
        else
            out->push_back(escape);
    }
    return false;
}

//  一个值从哪里结束：截断的那一段可能停在任意一层里，跳不过去就说明后面的键名已经读不到了。

void skip_a_json_value(const std::string &text, std::size_t *at) {
    int depth = 0;
    bool in_string = false;
    bool escaped = false;
    for (; *at < text.size(); ++*at) {
        const char c = text[*at];
        if (in_string) {
            if (escaped) {
                escaped = false;
            } else if (c == '\\') {
                escaped = true;
            } else if (c == '"') {
                in_string = false;
                if (depth == 0) {
                    ++*at;
                    return;
                }
            }
            continue;
        }
        if (c == '"') {
            in_string = true;
        } else if (c == '{' || c == '[') {
            ++depth;
        } else if (c == '}' || c == ']') {
            if (depth == 0)
                return;
            --depth;
            if (depth == 0) {
                ++*at;
                return;
            }
        } else if (depth == 0 && (c == ',' || c == '}')) {
            return;
        }
    }
}

std::vector<std::string> top_level_keys_of(const std::string &text) {
    std::vector<std::string> keys;
    std::size_t at = 0;
    skip_json_space(text, &at);
    if (at >= text.size() || text[at] != '{')
        return keys;
    ++at;
    for (;;) {
        skip_json_space(text, &at);
        std::string key;
        if (!read_a_json_string(text, &at, &key))
            return keys;
        keys.push_back(key);
        skip_json_space(text, &at);
        if (at >= text.size() || text[at] != ':')
            return keys;
        ++at;
        skip_json_space(text, &at);
        skip_a_json_value(text, &at);
        skip_json_space(text, &at);
        if (at >= text.size() || text[at] != ',')
            return keys;
        ++at;
    }
}

}

//  超过限额的请求只留下开头那一小段，形状只能按这一段读得到的顶层键名认：type 与 code 只属于这门请求。

bool a_new_shape_request_in_a_head(const std::string &head) {
    bool named_type = false;
    bool named_code = false;
    for (const std::string &key : top_level_keys_of(head)) {
        named_type = named_type || key == "type";
        named_code = named_code || key == "code";
    }
    return named_type || named_code;
}

namespace {

//  一行里点名两件事实：最后抛出来的那个异常，与抛出它的那一帧。异常那一行在最后一帧之后，
//  消息自己带换行时它只是那一段的第一行。

std::string raised_line(const std::string &traceback) {
    std::string position;
    std::string after_position;
    std::string last_line;
    bool behind_a_frame = false;
    std::size_t begin = 0;
    while (begin < traceback.size()) {
        const std::size_t end = traceback.find('\n', begin);
        const std::string line =
            trim(traceback.substr(begin, end == std::string::npos ? std::string::npos : end - begin));
        begin = end == std::string::npos ? traceback.size() : end + 1;
        if (line.empty())
            continue;
        last_line = line;
        if (line.compare(0, 5, "File ") == 0) {
            position = line;
            after_position.clear();
            behind_a_frame = true;
            continue;
        }
        if (behind_a_frame && after_position.empty())
            after_position = line;
    }
    std::string raised = last_line;
    if (!after_position.empty() && after_position.find(": ") != std::string::npos)
        raised = after_position;
    if (position.empty())
        return raised;
    return io::TextBuilder().literal(raised).literal(" at ").literal(position).take();
}

}

ScriptAnswer script_answer_of(const mmdm::ScriptReport &report) {
    ScriptAnswer answer;
    if (!report.result_problem.empty()) {
        answer.ok = false;
        answer.result_json = "{}";
        answer.message = report.result_problem;
        answer.standard_output = report.text;
        answer.standard_error = report.stderr_text;
        return answer;
    }
    if (!report.traceback.empty()) {
        answer.ok = false;
        answer.result_json = report.result_json.empty() ? std::string("{}") : report.result_json;
        answer.message = raised_line(report.traceback);
        answer.standard_output = report.text;
        answer.standard_error = report.stderr_text;
        return answer;
    }
    if (!report.ran) {
        answer.ok = false;
        answer.result_json = "{}";
        answer.message = !report.refusal.empty() ? report.refusal : report.problem;
        if (answer.message.empty())
            answer.message = "the script did not run";
        return answer;
    }
    answer.result_json = report.result_json.empty() ? std::string("{}") : report.result_json;
    answer.standard_output = report.text;
    answer.standard_error = report.stderr_text;
    return answer;
}

//  一行点名是谁打断的：与脚本自己抛异常时那一行（异常类型 + 抛出位置）分开，两种答案读起来不一样。

std::string interrupted_line(ScriptKiller killer) {
    const std::string_view by = killer == ScriptKiller::Kill ? "a kill" : "an interrupt";
    return io::TextBuilder()
        .literal("this run was interrupted by ")
        .literal(by)
        .literal(": an interpreter interrupt was raised while it was running and the run stopped on that, so this "
                 "is not a failure of the script's own (the traceback in stderr ends where the interrupt stopped it)")
        .take();
}

std::string dropped_from_queue_line(ScriptKiller killer) {
    const std::string_view by = killer == ScriptKiller::Kill ? "a kill" : "an interrupt";
    return io::TextBuilder()
        .literal("this request was dropped from the queue by ")
        .literal(by)
        .literal(" before it could run; its code never ran, so this error is not the script's own fault")
        .take();
}

std::string script_answer_json(const ScriptAnswer &answer) {
    return io::TextBuilder()
        .literal("{\"status\":")
        .text(answer.ok ? "ok" : "error")
        .literal(",\"result\":")
        .literal(answer.result_json.empty() ? "{}" : answer.result_json)
        .literal(",\"stdout\":")
        .text(answer.standard_output)
        .literal(",\"stderr\":")
        .text(answer.standard_error)
        .literal(",\"message\":")
        .text(answer.message)
        .literal("}")
        .take();
}

}

}
