#include "host/session_host.h"

#include "operators/door.h"
#include "operators/history_family.h"
#include "operators/operator.h"
#include "operators/scope.h"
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

void CheckpointOnClose::note_scope_closed(const operators::OperatorScopeReport &scope) {
    //   A failed layer is not a step: its value went back, so there is nothing to name and no cell to push.
    if (scope.it_failed)
        return;
    //   The door names the last call in the scope that wrote the edit data; with none named, nothing could have moved.
    if (scope.last_write.empty())
        return;
    push(scope.last_write);
}

namespace {

session::Session a_session_born_here(bool a_real_window) {
    EditData edit;
    //   The run's own shape is written where the session is born: this is the only place that knows whether a real window
    //   stands behind it, so a call that births a view again reads it here instead of guessing.
    operators::state().real_window = a_real_window;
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

std::unique_ptr<operators::Scope> SessionHost::open_a_scope() {
    if (operators::OperatorDoor::instance().a_scope_is_open())
        return nullptr;
    return std::make_unique<operators::Scope>(session_);
}

std::unique_ptr<operators::Scope> SessionHost::open_a_new_scope() { return open_a_scope(); }

NoWindowFront::NoWindowFront(SessionHost &host) : host_(host) {}

std::unique_ptr<operators::Scope> NoWindowFront::open_a_scope() { return host_.open_a_scope(); }

std::unique_ptr<operators::Scope> NoWindowFront::open_a_new_scope() { return host_.open_a_new_scope(); }

void NoWindowFront::command_failed(const std::string &line) {
    std::fprintf(stderr, "%s\n", line.c_str());
    std::fflush(stderr);
}

}
}
