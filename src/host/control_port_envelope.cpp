#include "host/control_port.h"

#include "host/python_script.h"
#include "host/control_port_declaration.h"
#include "core/text_builder.h"

#include <atomic>
#include <chrono>
#include <condition_variable>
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
    const char *address = ::inet_ntop(AF_INET, &peer.sin_addr, host, sizeof(host));
    return TextBuilder()
        .literal(address != nullptr ? address : "(unreadable address)")
        .push(':')
        .integer(ntohs(peer.sin_port))
        .take();
}

std::string first_line_of(const std::string &text, std::size_t limit) {
    std::size_t begin = 0;
    for (;;) {
        const std::size_t end = text.find('\n', begin);
        const std::string line = trim(text.substr(begin, end == std::string::npos ? std::string::npos : end - begin));
        if (!line.empty()) {
            if (line.size() <= limit)
                return line;
            return TextBuilder().literal(std::string_view(line).substr(0, limit)).literal("...").take();
        }
        if (end == std::string::npos)
            return std::string();
        begin = end + 1;
    }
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
    return TextBuilder().literal(raised).literal(" at ").literal(position).take();
}

}

ScriptAnswer script_answer_of(const ScriptReport &report, PortResult result) {
    ScriptAnswer answer;
    answer.ok = the_run_completed(report) && result.problem.empty();
    if (!report.ran) {
        answer.message = why_the_run_did_not_complete(report);
        return answer;
    }
    answer.result_json = std::move(result.json);
    answer.standard_output = report.text;
    answer.standard_error = report.stderr_text;
    if (!result.problem.empty())
        answer.message = std::move(result.problem);
    else if (!report.traceback.empty())
        answer.message = raised_line(report.traceback);
    else if (!answer.ok)
        answer.message = why_the_run_did_not_complete(report);
    return answer;
}

//  一行点名是谁打断的：与脚本自己抛异常时那一行（异常类型 + 抛出位置）分开，两种答案读起来不一样。

std::string interrupted_line(ScriptKiller killer) {
    const std::string_view by = killer == ScriptKiller::Kill ? "a kill" : "an interrupt";
    return TextBuilder()
        .literal("this run was interrupted by ")
        .literal(by)
        .literal(": an interpreter interrupt was raised while it was running and the run stopped on that, so this "
                 "is not a failure of the script's own (the traceback in stderr ends where the interrupt stopped it)")
        .take();
}

std::string dropped_from_queue_line(ScriptKiller killer) {
    const std::string_view by = killer == ScriptKiller::Kill ? "a kill" : "an interrupt";
    return TextBuilder()
        .literal("this request was dropped from the queue by ")
        .literal(by)
        .literal(" before it could run; its code never ran, so this error is not the script's own fault")
        .take();
}

std::string script_answer_json(const ScriptAnswer &answer) {
    return TextBuilder()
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
