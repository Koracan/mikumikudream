#include "host_next/control_port.h"
#include "core/env.h"
#include "core/stop_request.h"

#include "host_next/control_port_declaration.h"
#include "host_next/python_script.h"
#include "io/json_writer.h"
#include "operators_next/answer.h"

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
#include <thread>
#include <utility>
#include <vector>

#ifdef _WIN32
#include <winsock2.h>
#include <ws2tcpip.h>
#else
#error "the control port is implemented for Windows only (winsock2 is the wire there)"
#endif

#include "host_next/control_port_internal.h"

namespace mmdm {

using namespace mmdm::control_port_detail;

// 打断与"请它停"都必须由端口线程发：宿主那条线程此刻可能正卡在一条不合作的长活里。答案那一半不走这一条——口的作用域、
// 深度与监听者都只属于宿主那条线程，于是取消欠宿主一拍。

ClearedWork ControlPort::Impl::clear_the_running_one_and_the_queue(ScriptKiller killer) {
    ClearedWork work;
    std::deque<PendingRequest> cleared;
    {
        std::lock_guard<std::mutex> lock(mutex);
        work.victim = running;
        running = RunningRequest();
        cleared.swap(queue);
    }
    work.cleared = static_cast<long long>(cleared.size());
    work.victim_text = "the request from connection " + std::to_string(work.victim.sequence) + " (" + work.victim.peer +
                       "), which had been running for " +
                       std::to_string(work.victim.active ? now_ms() - work.victim.started_ms : 0) + " ms" +
                       (work.victim.summary.empty() ? std::string() : " on " + work.victim.summary);

    work.interrupted = work.victim.active && script_running.load();
    if (work.victim.active) {
        //  正在跑的那一段读这一格收场（解释器循环读 CPython 那条中断，等一个可判事件的那几处读这一格）。
        mmdm::ask_the_running_call_to_stop();
        {
            std::lock_guard<std::mutex> lock(mutex);
            a_cancel_is_owed = true;
            if (work.interrupted)
                killed_by = killer;
        }
        if (work.interrupted)
            mmdm::interrupt_running_script();
    }

    for (const PendingRequest &queued : cleared) {
        ScriptAnswer dropped;
        dropped.ok = false;
        dropped.message = the_dropped_from_the_queue_line(killer);
        deliver_on_wire(queued.sequence, script_answer_json(dropped) + std::string(1, '\0'));
    }
    return work;
}

void ControlPort::Impl::answer_a_kill(const PendingRequest &item) {
    const ClearedWork work = clear_the_running_one_and_the_queue(ScriptKiller::Kill);
    ScriptAnswer answer;
    answer.ok = work.victim.active;
    if (work.victim.active) {
        answer.message =
            "a kill stopped " + work.victim_text +
            (work.interrupted ? std::string(", raising one interpreter interrupt for it")
                              : std::string("; it was not running Python, so no interpreter interrupt was raised")) +
            "; the cancel of a cancellable long task is owed to the host thread's next turn" +
            (work.cleared == 0
                 ? std::string("; nothing was waiting behind it")
                 : ("; " + std::to_string(work.cleared) +
                    " request(s) waiting behind it were dropped from the queue and answered by name (nothing was "
                    "run for them)"));
    } else {
        answer.message =
            "nothing was running to kill" +
            (work.cleared == 0
                 ? std::string(", and nothing was waiting in the queue")
                 : ("; the " + std::to_string(work.cleared) +
                    " request(s) waiting in the queue were dropped from it and answered by name (nothing was run "
                    "for them)"));
    }
    deliver_on_wire(item.sequence, script_answer_json(answer) + std::string(1, '\0'));
}

void ControlPort::Impl::answer_a_new_request_error(unsigned long long sequence, const std::string &message) {
    ScriptAnswer answer;
    answer.ok = false;
    answer.message = message;
    deliver_on_wire(sequence, script_answer_json(answer) + std::string(1, '\0'));
}

void ControlPort::Impl::hand_a_new_request_over(const std::string &text, bool overflow, const PendingRequest &item) {
    if (overflow) {
        answer_a_new_request_error(item.sequence,
                                   "the request is larger than " + control_port_limits_text() + "; it was not run");
        return;
    }
    JsonValue root;
    std::string problem;
    JsonReader reader(text);
    if (!reader.parse(&root, &problem) || root.kind != JsonValue::Kind::Object) {
        answer_a_new_request_error(item.sequence, "the request is not one JSON object" +
                                                      (problem.empty() ? std::string() : " (" + problem + ")"));
        return;
    }
    const JsonValue *type = member_of(root, "type");
    if (type == nullptr || type->kind != JsonValue::Kind::String) {
        std::string named = "(nothing)";
        if (type != nullptr)
            named = type->kind == JsonValue::Kind::String ? type->text : std::string("(not a string)");
        answer_a_new_request_error(item.sequence,
                                   "no request type named '" + named + "' (this port serves: run_script / kill)");
        return;
    }
    if (type->text == "kill") {
        answer_a_kill(item);
        return;
    }
    if (type->text != "run_script") {
        answer_a_new_request_error(item.sequence,
                                   "no request type named '" + type->text + "' (this port serves: run_script / kill)");
        return;
    }
    const JsonValue *code = member_of(root, "code");
    if (code == nullptr || code->kind != JsonValue::Kind::String) {
        answer_a_new_request_error(item.sequence, "'code' is not a string of Python code; nothing was run");
        return;
    }
    PendingRequest queued = item;
    queued.text = code->text;
    queued.summary = first_line_of(code->text, 60);
    {
        std::lock_guard<std::mutex> lock(mutex);
        queue.push_back(queued);
    }
}

void ControlPort::Impl::finish_a_code_request(const PendingRequest &item, const std::string &body) {
    {
        std::lock_guard<std::mutex> lock(mutex);
        finished.push_back(FinishedAnswer{item.sequence, body});
    }
    wakeup.notify_all();
}

void ControlPort::Impl::run_the_code_request(const PendingRequest &item) {
    if (code_interpreter == nullptr)
        code_interpreter.reset(new mmdm::ScriptInterpreter());
    {
        std::lock_guard<std::mutex> lock(mutex);
        killed_by = ScriptKiller::Nobody;
    }
    //  没人按过的请停旗子不许落在这一条执行上。
    mmdm::forget_the_stop_request();
    mmdm::ScriptReport report;
    {
        //  这一次请求就是一个最外层作用域：里面那几条算子都不自己开火，这一段跑完才收敛一次。
        const BusyFlag busy_here(&busy);
        const ScriptRunningFlag script_running_here(&script_running);
        if (errands == nullptr) {
            report.refused = true;
            report.exit_code = operators::kRefused;
            report.refusal = "this front end has no session to run a request on; nothing was run";
        } else {
            //  One request is one outermost scope: the calls it makes open none of their own, and it settles once.
            report = errands->run_the_code(*code_interpreter, item.text);
        }
    }
    ScriptAnswer answer = script_answer_of(report);
    if (report.interrupted) {
        std::lock_guard<std::mutex> lock(mutex);
        answer.ok = false;
        answer.message = the_interrupted_line(killed_by);
    }
    finish_a_code_request(item, script_answer_json(answer) + std::string(1, '\0'));
}

}
