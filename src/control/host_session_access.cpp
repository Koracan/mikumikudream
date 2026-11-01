#include "control/host_session_access.h"

namespace mmdm {
namespace {

mmdm::UiAskAnswer no_view_layer(const char *entry) {
    mmdm::UiAskAnswer out;
    out.refused = true;
    out.refusal = mmdm::missing_interface_layer_reason(entry);
    return out;
}

}

void HostSessionAccess::borrow_interaction_context(const std::string &operator_name,
                                                   mmdm::InteractionContext *context) {
    session_.borrow_interaction_context(operator_name, context);
}

void HostSessionAccess::begin_an_edit_gesture(const std::string &operator_name) {
    gesture_open_ = false;
    mmdm::gui::TimelineSession *timeline = session_.timeline_session();
    if (timeline == nullptr)
        return;
    timeline->undo_stack().begin_gesture("python: " + operator_name);
    gesture_open_ = true;
}

void HostSessionAccess::end_an_edit_gesture() {
    if (!gesture_open_)
        return;
    gesture_open_ = false;
    mmdm::gui::TimelineSession *timeline = session_.timeline_session();
    if (timeline != nullptr)
        timeline->undo_stack().end_gesture();
}

mmdm::CallStatus HostSessionAccess::run_the_operator(const std::string &operator_name, const mmdm::Params &params,
                                                     mmdm::OperatorResult &out, std::string *problem) {
    if (view_ != nullptr)
        return view_->run_the_operator(operator_name, params, out, problem);
    return mmdm::SessionAccess::run_the_operator(operator_name, params, out, problem);
}

unsigned HostSessionAccess::begin_a_scope(bool it_is_a_call) {
    return view_ != nullptr ? view_->begin_a_scope(it_is_a_call) : 0;
}

void HostSessionAccess::end_a_scope(unsigned the_depth_it_took, bool it_did_something) {
    if (view_ != nullptr)
        view_->end_a_scope(the_depth_it_took, it_did_something);
}

mmdm::UiAskAnswer HostSessionAccess::ask_choice(const std::string &question, const std::vector<std::string> &options) {
    if (view_ == nullptr)
        return no_view_layer("mmdm_gui.ask_choice");
    mmdm::UiAskAnswer out;
    view_->ask_choice(question, options, &out);
    return out;
}

mmdm::UiAskAnswer HostSessionAccess::ask_path(const std::string &kind) {
    if (view_ == nullptr)
        return no_view_layer("mmdm_gui.ask_path");
    mmdm::UiAskAnswer out;
    view_->ask_path(kind, &out);
    return out;
}

}
