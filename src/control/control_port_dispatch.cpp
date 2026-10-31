#include "control/control_port.h"
#include "core/env.h"

#include "cli/embedded_python.h"
#include "control/control_port_declaration.h"
#include "session/app_session.h"
#include "session/session_borrow.h"
#include "session/session_state_json.h"
#include "session/timeline.h"
#include "session/undo.h"
#include "io/json_writer.h"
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

PortOutcome ControlPort::Impl::do_status(const PendingRequest &item) {
    PortOutcome outcome;
    outcome.op = item.op;
    outcome.context = "execute";
    outcome.exit_code = mmdm::exit_code_judged(true);
    outcome.serves = served_ops_json();
    outcome.text = "the control port on " + std::string(control_port_loopback_address()) +
                   " answered a status request on the wire thread without running anything";
    return outcome;
}

// 解释器中断必须由端口线程发：宿主那条线程此刻可能正卡在一条不合作的长活里。

PortOutcome ControlPort::Impl::do_quit(const PendingRequest &item, ControlFacts *facts) {
    if (const char *refusal = control_port_life_refusal(); refusal != nullptr) {
        PortOutcome refused;
        refused.op = item.op;
        refused.context = "execute";
        refused.refused = true;
        refused.exit_code = mmdm::exit_code_refused();
        refused.refusal = refusal;
        refused.text = refusal;
        return refused;
    }
    const char *const injection = mmdm::environment("MMDM_CONTROL_PORT_QUIT_FAULT");
    const bool answer_only = injection != nullptr && std::string(injection) == "answer-only";
    PortOutcome outcome;
    outcome.op = item.op;
    outcome.context = "execute";
    outcome.exit_code = mmdm::exit_code_judged(true);
    if (answer_only) {
        outcome.text = "control_port: quit ran: this host was asked by name to go down, so this answer "
                       "goes out and then the host exits";
        return outcome;
    }
    {
        std::lock_guard<std::mutex> lock(mutex);
        if (quit_sequence == 0)
            quit_sequence = item.sequence;
    }
    quit_requested.store(true);
    const ClearedWork work = clear_the_running_one_and_the_queue(
        "the host was asked by name to exit and cleared the queue before this request ran", ScriptKiller::Quit, facts);
    outcome.text =
        "control_port: quit ran: this host was asked by name to go down, so this answer goes out and "
        "then the host exits" +
        (work.cleared == 0 ? std::string(" (nothing was waiting in the queue)")
                           : (" (" + std::to_string(work.cleared) +
                              " request(s) that were waiting were refused by name: nothing was done for them)"));
    return outcome;
}

ClearedWork ControlPort::Impl::clear_the_running_one_and_the_queue(const std::string &why, ScriptKiller killer,
                                                                   ControlFacts *facts) {
    ClearedWork work;
    std::deque<PendingRequest> cleared;
    {
        std::lock_guard<std::mutex> lock(mutex);
        work.victim = running;
        running = RunningRequest();
        cleared.swap(queue);
        counters.cleared += static_cast<long long>(cleared.size());
    }
    work.cleared = static_cast<long long>(cleared.size());
    facts->killed = work.victim.active;
    facts->killed_op = work.victim.op;
    facts->killed_connection = work.victim.sequence;
    facts->killed_peer = work.victim.peer;
    facts->killed_running_ms = work.victim.active ? now_ms() - work.victim.started_ms : 0;
    facts->cleared = work.cleared;
    work.victim_text = "the " + (work.victim.op.empty() ? std::string("unnamed") : work.victim.op) + " request" +
                       (work.victim.summary.empty() ? std::string() : " (" + work.victim.summary + ")") +
                       " from connection " + std::to_string(work.victim.sequence) + " (" + work.victim.peer +
                       "), which had been running for " + std::to_string(facts->killed_running_ms) + " ms";

    work.interrupted = work.victim.active && script_running.load();
    if (work.victim.active) {
        mmdm::gui::AppSession *session = session_for_cancel.load();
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
        if (queued.code_request) {
            ScriptAnswer dropped;
            dropped.ok = false;
            dropped.message = the_dropped_from_the_queue_line(killer);
            deliver_on_wire(queued.sequence, script_answer_json(dropped) + std::string(1, '\0'));
            continue;
        }
        PortOutcome refused;
        refused.op = queued.op;
        refused.context = "execute";
        refused.refused = true;
        refused.exit_code = mmdm::exit_code_refused();
        refused.refusal = "control_port: refusing: " + why +
                          "; nothing was done (it was waiting "
                          "behind " +
                          work.victim_text + ")";
        refused.text = refused.refusal;
        const PortQueue readings = killed_wait_readings(queued);
        const std::string body =
            control_response_json(refused, now_ms() - queued.read_ms, readings, *facts, port) + std::string(1, '\0');
        deliver_on_wire(queued.sequence, body);
    }
    return work;
}

PortOutcome ControlPort::Impl::do_kill(const PendingRequest &item, ControlFacts *facts) {
    const ClearedWork work = clear_the_running_one_and_the_queue("a kill cleared the queue before this request ran",
                                                                 ScriptKiller::Kill, facts);
    PortOutcome outcome;
    outcome.op = item.op;
    outcome.context = "execute";
    if (!work.victim.active) {
        outcome.exit_code = mmdm::exit_code_judged(false);
        outcome.text =
            "control_port: kill ran and the verdict is no: nothing was running on the window's "
            "thread, so there was nothing to kill" +
            (work.cleared == 0 ? std::string(" and nothing was waiting in the queue")
                               : " (the " + std::to_string(work.cleared) +
                                     " request(s) waiting in the queue were refused by name: nothing was done for "
                                     "them)");
        return outcome;
    }
    outcome.exit_code = mmdm::exit_code_judged(true);
    outcome.text =
        "control_port: kill killed " + work.victim_text + ": " +
        (work.interrupted ? std::string("a single interpreter interrupt was raised for it")
                          : std::string("it was not running Python, so no interpreter interrupt was raised")) +
        ", and a cancellable long task was asked to cancel itself. " +
        (work.cleared == 0 ? std::string("Nothing was waiting in the queue.")
                           : std::to_string(work.cleared) +
                                 " request(s) that were waiting behind it were refused by name (nothing was done "
                                 "for them); the queue is empty now.");
    return outcome;
}

void ControlPort::Impl::answer_control_request(const std::string &text, const PendingRequest &item) {
    const long long began = now_ms();
    PortOutcome outcome;
    outcome.op = item.op;
    outcome.context = "execute";
    ControlFacts facts;
    JsonValue root;
    std::string problem;
    JsonReader reader(text);
    std::string undeclared;
    std::string extra;
    if (!reader.parse(&root, &problem) || root.kind != JsonValue::Kind::Object) {
        outcome = refusal_outcome(item.op, "execute",
                                  "control_port: refusing: the request is not one JSON object (" + problem +
                                      "); nothing was done");
    } else {
        undeclared = undeclared_field_refusal(root);
        if (undeclared.empty()) {
            for (const auto &pair : root.members) {
                if (pair.first == "op")
                    continue;
                if (control_request_takes(item.op, pair.first))
                    continue;
                if (extra.empty())
                    extra = pair.first;
            }
        }
        if (!undeclared.empty()) {
            outcome = refusal_outcome(item.op, "execute", undeclared);
        } else if (!extra.empty()) {
            outcome = refusal_outcome(item.op, "execute",
                                      "control_port: refusing: the request '" + item.op + "' takes " +
                                          control_request_takes_text(item.op) + ", so '" + extra +
                                          "' is not its argument (it would be silently ignored, so it is refused); "
                                          "nothing was done");
        } else if (item.op == "status") {
            outcome = do_status(item);
        } else if (item.op == "quit") {
            outcome = do_quit(item, &facts);
        } else {
            outcome = do_kill(item, &facts);
        }
    }
    {
        std::lock_guard<std::mutex> lock(mutex);
        facts.running = running;
        facts.running_ms = running.active ? now_ms() - running.started_ms : 0;
        long long unowned = running.active && running.abandoned ? 1 : 0;
        for (const PendingRequest &waiting : queue) {
            if (waiting.abandoned)
                ++unowned;
        }
        facts.abandoned = unowned;
    }
    const PortQueue readings = wire_readings();
    const std::string body =
        control_response_json(outcome, now_ms() - began, readings, facts, port) + std::string(1, '\0');
    {
        std::lock_guard<std::mutex> lock(mutex);
        ++counters.control_answers;
    }
    deliver_on_wire(item.sequence, body);
}

void ControlPort::Impl::finish_a_code_request(const PendingRequest &item, const std::string &body) {
    {
        std::lock_guard<std::mutex> lock(mutex);
        ++counters.answers;
        ++counters.served;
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
    {
        const BusyFlag busy_here(&busy);
        const ScriptRunningFlag script_running_here(&script_running);
        report = code_interpreter->run_fresh(item.text);
    }
    clear_session_access();
    //  脚本可能改过编辑数据：旧的 run_operator 门跑完会替它刷一次，这一段自己补上同一次刷新。
    if (session != nullptr && report.wrote_edits)
        session->refresh_after_edit();
    if (session != nullptr) {
        const mmdm::ScriptRecordLine line = mmdm::script_record_line(item.text, report);
        session->note_console(line.code, line.verdict, line.judged_yes);
    }
    if (window != nullptr) {
        const bool named = window->take_the_naming();
        if (report.ran && named)
            window->show_the_session_now();
    }
    ScriptAnswer answer = script_answer_of(report);
    if (report.interrupted) {
        std::lock_guard<std::mutex> lock(mutex);
        answer.ok = false;
        answer.message = the_interrupted_line(killed_by);
    }
    finish_a_code_request(item, script_answer_json(answer) + std::string(1, '\0'));
}

void ControlPort::Impl::answer_a_new_request_error(unsigned long long sequence, const std::string &message) {
    ScriptAnswer answer;
    answer.ok = false;
    answer.message = message;
    deliver_on_wire(sequence, script_answer_json(answer) + std::string(1, '\0'));
}

void ControlPort::Impl::answer_a_kill(const PendingRequest &item) {
    ControlFacts facts;
    const ClearedWork work =
        clear_the_running_one_and_the_queue("a kill cleared the queue", ScriptKiller::Kill, &facts);
    ScriptAnswer answer;
    answer.ok = work.victim.active;
    if (work.victim.active) {
        answer.message =
            "a kill stopped the request that was running" +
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
    queued.code_request = true;
    queued.text = code->text;
    queued.op = "run_script";
    {
        std::lock_guard<std::mutex> lock(mutex);
        ++counters.queued;
        queue.push_back(queued);
    }
}

PortOutcome ControlPort::Impl::run_request(const std::string &text) {
    PortOutcome outcome;
    outcome.op = "status";
    JsonValue root;
    std::string problem;
    JsonReader reader(text);
    if (!reader.parse(&root, &problem)) {
        return refusal_outcome("", "execute",
                               "control_port: refusing: the request is not one JSON value (" + problem +
                                   "); nothing was done");
    }
    if (root.kind != JsonValue::Kind::Object) {
        return refusal_outcome("", "execute",
                               "control_port: refusing: the request is not a JSON object; "
                               "nothing was done");
    }
    const std::string undeclared = undeclared_field_refusal(root);
    if (!undeclared.empty())
        return refusal_outcome("", "execute", undeclared);

    const JsonValue *op = member_of(root, "op");
    if (op == nullptr || op->kind != JsonValue::Kind::String) {
        return refusal_outcome("", "execute",
                               "control_port: refusing: the request has no 'op' field naming what "
                               "it wants (one of: " +
                                   declared_op_names_text() + "); nothing was done");
    }
    const std::string name = op->text;
    outcome.op = name;
    if (const ControlPortOpDecl *block_op = declared_on_demand_op(name)) {
        outcome.on_demand_block = block_op->block->declared->block;
        outcome.text = std::string(block_op->summary) + " (this answer carries that block: this request ran nothing)";
        return outcome;
    }
    if (name == "run_operator")
        return run_operator(root);
    if (name == "run_script")
        return run_script(root);
    return refusal_outcome(name, outcome.context,
                           "control_port: refusing: no request op named '" + name +
                               "' (it declares: " + declared_op_names_text() + "); nothing was done");
}

bool ControlPort::Impl::context_of(const JsonValue &root, std::string *context, std::string *problem) {
    *context = "execute";
    const JsonValue *value = member_of(root, "context");
    if (value == nullptr)
        return true;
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

PortOutcome ControlPort::Impl::run_operator(const JsonValue &root) {
    PortOutcome outcome;
    outcome.op = "run_operator";
    std::string problem;
    if (!context_of(root, &outcome.context, &problem)) {
        return refusal_outcome("run_operator", "execute", problem);
    }
    const JsonValue *name = member_of(root, "operator");
    if (name == nullptr || name->kind != JsonValue::Kind::String) {
        return refusal_outcome("run_operator", outcome.context,
                               "control_port: refusing: a run_operator request has no 'operator' "
                               "field naming the operator to run; nothing was done");
    }
    mmdm::Params params;
    const JsonValue *table = member_of(root, "params");
    if (table != nullptr) {
        if (table->kind != JsonValue::Kind::Object) {
            return refusal_outcome("run_operator", outcome.context,
                                   "control_port: refusing: 'params' is not an object of "
                                   "parameter names and values; nothing was done");
        }
        for (const auto &pair : table->members) {
            if (pair.second.kind != JsonValue::Kind::String && pair.second.kind != JsonValue::Kind::Number &&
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

    const bool invoke = outcome.context == "invoke";
    mmdm::OperatorResult result;
    std::string why;
    const bool writes_edits = invoke && declares_edit_writes(name->text);
    mmdm::gui::TimelineSession *edit_timeline = writes_edits ? session->timeline_session() : nullptr;
    std::unique_ptr<mmdm::gui::EditGesture> gesture;
    if (edit_timeline != nullptr) {
        gesture.reset(new mmdm::gui::EditGesture(edit_timeline->undo_stack(), "control-port: " + name->text));
    }
    mmdm::CallStatus status = mmdm::CallStatus::Ran;
    if (!invoke) {
        status = mmdm::call_operator(name->text, params, result, mmdm::Way::Execute, nullptr, &why);
    } else if (session_access != nullptr) {
        status = session_access->run_the_operator(name->text, params, result, &why);
    } else {
        status = mmdm::run_the_operator_here(nullptr, name->text, params, result, &why);
    }
    std::string refresh_note;
    if (writes_edits && status == mmdm::CallStatus::Ran) {
        refresh_note = session->refresh_after_edit();
    }
    outcome.log = result.log;
    outcome.outputs = result.outputs;
    const bool carries_data = status == mmdm::CallStatus::Ran && declares_data_answer(name->text);
    if (carries_data && !is_one_json_object(result.data_json)) {
        outcome.refused = true;
        outcome.exit_code = mmdm::exit_code_refused();
        outcome.refusal = mmdm::not_one_json_object_refusal("control_port: the operator '" + name->text + "'");
        outcome.text = outcome.refusal;
        return outcome;
    }
    outcome.data = carries_data ? result.data_json : std::string();
    outcome.exit_code = mmdm::exit_code_for(status, result);
    outcome.refused = outcome.exit_code == mmdm::exit_code_refused();
    std::string text;
    for (const std::string &line : result.log) {
        if (!text.empty())
            text += "\n";
        text += line;
    }
    if (!refresh_note.empty()) {
        if (!text.empty())
            text += "\n";
        text += "[WARN] control_port: the session could not be re-evaluated after this edit:" + refresh_note;
    }
    outcome.text = text;
    if (outcome.refused) {
        const std::string named = result.refused ? result.refusal : why;
        outcome.refusal = named.empty() ? ("control_port: the operator '" + name->text + "' refused the call (" +
                                           std::string(mmdm::call_status_name(status)) + "); nothing was done")
                                        : named;
        outcome.text = outcome.refusal;
    }
    return outcome;
}

PortOutcome ControlPort::Impl::run_script(const JsonValue &root) {
    PortOutcome outcome;
    outcome.op = "run_script";
    std::string problem;
    if (!context_of(root, &outcome.context, &problem)) {
        return refusal_outcome("run_script", "execute", problem);
    }

    const JsonValue *inline_code = member_of(root, "script");
    const JsonValue *file = member_of(root, "script_path");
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
                                   "control_port: refusing: cannot open the script '" + file->text +
                                       "'; nothing was done");
        }
        std::getline(input, code, '\0');
    } else {
        return refusal_outcome("run_script", outcome.context,
                               "control_port: refusing: a run_script request has neither 'script' "
                               "nor 'script_path' (inline code or a file path); nothing was done");
    }

    bool reuse = false;
    const JsonValue *space = member_of(root, "namespace");
    if (space != nullptr) {
        if (space->kind != JsonValue::Kind::String || (space->text != "fresh" && space->text != "reuse")) {
            const std::string named =
                space->kind == JsonValue::Kind::String ? space->text : std::string("(not a string)");
            return refusal_outcome("run_script", outcome.context,
                                   "control_port: refusing: no namespace named '" + named +
                                       "' (it declares: fresh / reuse); nothing was done");
        }
        reuse = space->text == "reuse";
    }

    std::unique_ptr<mmdm::ScriptInterpreter> fresh;
    if (reuse) {
        if (interpreter == nullptr)
            interpreter.reset(new mmdm::ScriptInterpreter());
    } else {
        fresh.reset(new mmdm::ScriptInterpreter());
    }
    mmdm::ScriptInterpreter &runner = reuse ? *interpreter : *fresh;
    set_session_access(session_access);
    const ScriptRunningFlag script_running_here(&script_running);
    const mmdm::ScriptReport report = runner.run(code);
    clear_session_access();
    if (session != nullptr) {
        const mmdm::ScriptRecordLine line = mmdm::script_record_line(code, report);
        session->note_console(line.code, line.verdict, line.judged_yes);
    }
    if (window != nullptr) {
        const bool named = window->take_the_naming();
        if (report.ran && named)
            window->show_the_session_now();
    }
    outcome.text = report.text;
    outcome.traceback = report.traceback;
    outcome.log = report.account_lines;
    outcome.exit_code = report.exit_code;
    if (report.refused || !report.ran) {
        outcome.refused = report.refused;
        outcome.refusal = report.refused ? report.refusal : report.problem;
        if (outcome.refusal.empty()) {
            outcome.refusal = "control_port: the script did not run (" + report.problem + "); nothing was done";
        }
    }
    return outcome;
}

}
