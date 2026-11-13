#include "host_next/app_session_host.h"

#include "host_next/control_port.h"
#include "host_next/control_port_declaration.h"
#include "host_next/host_session_lender.h"
#include "host_next/python_script.h"
#include "session/offscreen_session.h"
#include "operators/session_decls.h"

#include <utility>

namespace mmdm {
namespace host {

AppSessionHost &the_host_of_this_run(mmdm::session::HostFacts session_facts) {
    static AppSessionHost the_host(std::move(session_facts));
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

AppSessionHost::AppSessionHost(mmdm::session::HostFacts session_facts)
    : session_(derived_, the_picture_, verdict_, std::move(session_facts)),
      session_lender_(new HostSessionLender(session_, std::string(kControlPortSurface))), checkpoint_(*session_lender_),
      port_(new ControlPort()) {
    port_->use_the_errands(*this);
}

AppSessionHost::~AppSessionHost() = default;

mmdm::session::AppSession &AppSessionHost::session() { return session_; }

ControlPort &AppSessionHost::port() { return *port_; }

mmdm::SessionLender &AppSessionHost::session_lender() { return *session_lender_; }

mmdm::WritingContext &AppSessionHost::borrow_a_ticket(const std::string &operator_name, const std::string &surface) {
    return session_.borrow_writing_context(operator_name, session_lender_->the_site_of_this_run(), surface);
}

mmdm::CallStatus AppSessionHost::call(const std::string &name, const mmdm::Params &params, mmdm::OperatorResult &out,
                                      const std::string &surface, std::string *problem) {
    return mmdm::OperatorDoor::instance().call(name, params, out, borrow_a_ticket(name, surface), the_landing_pad(),
                                               problem);
}

mmdm::session::FileDialogAnswers &AppSessionHost::file_dialog_answers() { return answers_; }

mmdm::session::OffscreenSession *AppSessionHost::offscreen() {
    if (!offscreen_)
        offscreen_ = session::make_the_offscreen_session();
    return offscreen_.get();
}

std::string AppSessionHost::let_go_of_the_offscreen_session() {
    if (!offscreen_)
        return std::string();
    const std::string line = offscreen_->release();
    offscreen_.reset();
    return line;
}

void AppSessionHost::attach_the_view(HostView *view) {
    session_lender_->attach_the_view(view);
    port_->attach_the_view(view);
}

void AppSessionHost::forget_the_view(HostView *view) {
    if (session_lender_->the_view() != view)
        return;
    attach_the_view(nullptr);
}

void AppSessionHost::the_canvas_is(int width, int height) { session_lender_->the_canvas_is(width, height); }

ScriptReport AppSessionHost::run_the_code(ScriptInterpreter &the_interpreter, const std::string &code) {
    //  One request is one outermost scope on this host's own turn: the calls it makes are deeper, so it settles once.
    const mmdm::OperatorDoor::ScriptScope the_scope(*session_lender_);
    return the_interpreter.run_fresh(code);
}

void AppSessionHost::cancel_the_export() {
    mmdm::OperatorResult ignored;
    const mmdm::Params no_params;
    (void)mmdm::OperatorDoor::instance().call("cancel_export", no_params, ignored,
                                              session_lender_->borrow_writing_context("cancel_export"),
                                              the_landing_pad(), nullptr);
}

}
}

namespace mmdm {
namespace session {

mmdm::session::OffscreenSession *the_offscreen_session() {
    return host::the_host_of_this_run(mmdm::session::HostFacts()).offscreen();
}

std::string let_go_of_the_offscreen_session() {
    return host::the_host_of_this_run(mmdm::session::HostFacts()).let_go_of_the_offscreen_session();
}

}
}
