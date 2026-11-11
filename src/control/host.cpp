#include "control/host.h"

#include "control/control_port.h"
#include "control/control_port_declaration.h"
#include "control/host_session_lender.h"
#include "session/offscreen_session.h"
#include "operators/session_decls.h"

#include <utility>

namespace mmdm {

SessionHost &SessionHost::the_one(mmdm::session::HostFacts session_facts) {
    static SessionHost the_host(std::move(session_facts));
    return the_host;
}

CheckpointOnScopeClose::CheckpointOnScopeClose(mmdm::SessionLender &the_lender) : lender_(the_lender) {
    mmdm::OperatorDoor::instance().listen(*this);
}

CheckpointOnScopeClose::~CheckpointOnScopeClose() { mmdm::OperatorDoor::instance().stop_listening(*this); }

void CheckpointOnScopeClose::push(const std::string &label) {
    mmdm::Params params;
    params["label"] = label;
    mmdm::OperatorResult answer;
    std::string problem;
    //  把这一份值与它写下的账压进历史。压不压由值自己说（身份没动就不是一步）。
    (void)mmdm::OperatorDoor::instance().call(
        mmdm::session::kPushCheckpointOperatorName, params, answer,
        lender_.borrow_writing_context(mmdm::session::kPushCheckpointOperatorName), lender_.the_landing_pad(),
        &problem);
}

void CheckpointOnScopeClose::note_the_call(const mmdm::OperatorCallEvent &the_call) {
    //  一条调用自己就是最外层作用域（界面上的一次点击就是这样一个作用域）：它跑完的那一刻这一层也收尾了。
    //  盖在这时推，窗口那条监听者随后跟上，看到的就是压完的那一份。
    if (the_call.depth != 1 || the_call.status != mmdm::CallStatus::Ran)
        return;
    push(the_call.name);
}

void CheckpointOnScopeClose::note_the_scope_closed(const mmdm::OperatorScopeReport &the_scope) {
    //  一次调用的那一层已经在它自己收尾时推过了：这里只管一段脚本。
    if (the_scope.it_was_one_call)
        return;
    push(the_scope.last_write);
}

SessionHost::SessionHost(mmdm::session::HostFacts session_facts)
    : session_(derived_, the_picture_, verdict_, std::move(session_facts)),
      session_lender_(new HostSessionLender(session_, std::string(kControlPortSurface), gesture_)),
      checkpoint_(*session_lender_), port_(new ControlPort()) {
    port_->use_the_session_lender(*session_lender_);
}

SessionHost::~SessionHost() = default;

mmdm::session::AppSession &SessionHost::session() { return session_; }

ControlPort &SessionHost::port() { return *port_; }

mmdm::SessionLender &SessionHost::session_lender() { return *session_lender_; }

mmdm::WritingContext &SessionHost::borrow_a_ticket(const std::string &operator_name, const std::string &surface) {
    return session_.borrow_writing_context(operator_name, session_lender_->the_site_of_this_run(), surface, gesture_);
}

mmdm::CallStatus SessionHost::call(const std::string &name, const mmdm::Params &params, mmdm::OperatorResult &out,
                                   const std::string &surface, std::string *problem) {
    return mmdm::OperatorDoor::instance().call(name, params, out, borrow_a_ticket(name, surface), the_landing_pad(),
                                               problem);
}

mmdm::session::FileDialogAnswers &SessionHost::file_dialog_answers() { return answers_; }

mmdm::session::OffscreenSession *SessionHost::offscreen() {
    if (!offscreen_)
        offscreen_ = session::make_the_offscreen_session();
    return offscreen_.get();
}

std::string SessionHost::let_go_of_the_offscreen_session() {
    if (!offscreen_)
        return std::string();
    const std::string line = offscreen_->release();
    offscreen_.reset();
    return line;
}

void SessionHost::attach_the_view(HostView *view) {
    session_lender_->attach_the_view(view);
    port_->attach_the_view(view);
}

void SessionHost::forget_the_view(HostView *view) {
    if (session_lender_->the_view() != view)
        return;
    attach_the_view(nullptr);
}

void SessionHost::the_canvas_is(int width, int height) { session_lender_->the_canvas_is(width, height); }

mmdm::session::OffscreenSession *session::the_offscreen_session() {
    return SessionHost::the_one(mmdm::session::HostFacts()).offscreen();
}

std::string session::let_go_of_the_offscreen_session() {
    return SessionHost::the_one(mmdm::session::HostFacts()).let_go_of_the_offscreen_session();
}

}
