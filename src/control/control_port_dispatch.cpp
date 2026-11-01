#include "control/control_port.h"
#include "core/env.h"

#include "cli/embedded_python.h"
#include "control/control_port_declaration.h"
#include "io/json_writer.h"
#include "session/app_session.h"
#include "session/session_borrow.h"
#include "operators/registry.h"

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

#include "control/control_port_internal.h"

namespace mmdm {

using namespace mmdm::control_port_detail;

// 解释器中断必须由端口线程发：宿主那条线程此刻可能正卡在一条不合作的长活里。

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
        mmdm::session::AppSession *session = session_for_cancel.load();
        if (session != nullptr)
            session->request_export_cancel();
        if (work.interrupted) {
            {
                std::lock_guard<std::mutex> lock(mutex);
                killed_by = killer;
            }
            mmdm::interrupt_running_script();
        }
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
                              : std::string("; it was not running Python, so no interpreter interrupt was raised "
                                            "and a cancellable long task was asked to cancel itself")) +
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
    set_session_access(session_access);
    {
        std::lock_guard<std::mutex> lock(mutex);
        killed_by = ScriptKiller::Nobody;
    }
    mmdm::ScriptReport report;
    //   这一次请求就是一个最外层作用域：里面那几条算子都不自己开火，这一段跑完（连同替它刷的那一次）才收敛一次。
    const unsigned the_scope = session_access != nullptr ? session_access->begin_a_scope(false) : 0;
    {
        const BusyFlag busy_here(&busy);
        const ScriptRunningFlag script_running_here(&script_running);
        report = code_interpreter->run_fresh(item.text);
    }
    clear_session_access();
    //  脚本可能改过编辑数据：跑完要替它刷一次，后面的读数才看得见这次改动。
    if (session != nullptr && report.wrote_edits)
        session->refresh_after_edit();
    if (session_access != nullptr)
        session_access->end_a_scope(the_scope, false);
    if (session != nullptr) {
        const mmdm::ScriptRecordLine line = mmdm::script_record_line(item.text, report);
        session->note_console(line.code, line.verdict, line.judged_yes);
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
