#include "host/session_host.h"

#include "operators/door.h"
#include "operators/history_family.h"
#include "operators/operator.h"
#include "operators/state.h"
#include "session/view_write.h"

#include <cstdio>
#include <utility>

namespace mmdm {
namespace host {

CheckpointOnClose::CheckpointOnClose(SessionHost &host) : host_(host) {
    operators::OperatorDoor::instance().listen(*this);
}

CheckpointOnClose::~CheckpointOnClose() { operators::OperatorDoor::instance().stop_listening(*this); }

void CheckpointOnClose::push(const std::string &label) {
    //   The value answers whether this scope is a step: the history compares the edit data the scope landed with the
    //   cell its cursor names and appends nothing when they are one value. Calling it once per scope and letting that
    //   comparison judge keeps the rule in the one place that also holds the cells.
    operators::Params params;
    operators::put_param(params, operators::kCheckpointOperatorName, "label", label);
    operators::OperatorResult answer;
    (void)host_.call(operators::kCheckpointOperatorName, params, answer);
}

bool CheckpointOnClose::reads_call(const std::string &, const operators::Writes &writes, operators::CallStatus status,
                                   int depth) const {
    //   A call that is its own outermost scope: the door is still at depth one here, so such a call is the scope. Only
    //   a face that can write the edit data can have moved it; a call of any other shape is not a step.
    return depth == 1 && status == operators::CallStatus::Ran && writes.document;
}

void CheckpointOnClose::note_call(const operators::OperatorCallEvent &call) { push(call.name); }

void CheckpointOnClose::note_scope_closed(const operators::OperatorScopeReport &scope) {
    //   A script: the one-call scope pushed on its own broadcast above, so only a scope that was not one call pushes
    //   here. The door names the last call in the scope that wrote the edit data; with none named, nothing could
    //   have moved.
    if (scope.it_was_one_call || scope.last_write.empty())
        return;
    push(scope.last_write);
}

namespace {

session::Session a_session_born_here(bool a_real_window) {
    EditData edit;
    session::View birth = session::birth_view(edit.start_frame(), a_real_window);
    //   A session is born saved: the save point is the identity of the edit data it was born with, so a window nobody
    //   has touched yet is not dirty and its title wears no star.
    operators::state().save_point.identity = edit.identity();
    //   The value the session is born with is a cell of its history: the first scope that writes lands a step above
    //   it, so undoing that step comes back to the document the window opened with instead of to itself.
    session::EditStack history;
    history.start_history_over(edit);
    return session::Session(std::move(edit), std::move(birth), std::move(history));
}

}

SessionHost::SessionHost(bool a_real_window) : session_(a_session_born_here(a_real_window)), checkpoint_(*this) {}

operators::CallStatus SessionHost::call(const std::string &name, const operators::Params &params,
                                        operators::OperatorResult &answer, io::DataSink *sink) {
    return operators::OperatorDoor::instance().call(name, params, session_, answer, sink);
}

operators::OperatorDoor::ScriptScope SessionHost::open_a_script_scope() {
    return operators::OperatorDoor::ScriptScope(session_);
}

std::unique_ptr<operators::OperatorDoor::ScriptScope> SessionHost::open_a_command_scope() {
    return std::make_unique<operators::OperatorDoor::ScriptScope>(session_);
}

NoWindowFront::NoWindowFront(SessionHost &host) : host_(host) {}

std::unique_ptr<operators::OperatorDoor::ScriptScope> NoWindowFront::open_a_command_scope() {
    return host_.open_a_command_scope();
}

void NoWindowFront::command_failed(const std::string &line) {
    std::fprintf(stderr, "%s\n", line.c_str());
    std::fflush(stderr);
}

}
}
