#include "control/host.h"

#include "control/control_port.h"
#include "control/host_session_access.h"
#include "session/offscreen_session.h"

#include <utility>

namespace mmdm {

SessionHost &SessionHost::the_one(mmdm::session::HostFacts session_facts) {
    static SessionHost the_host(std::move(session_facts));
    return the_host;
}

SessionHost::SessionHost(mmdm::session::HostFacts session_facts)
    : session_(std::move(session_facts)), session_access_(new HostSessionAccess(session_)), port_(new ControlPort()) {
    port_->use_the_session(session_);
    port_->use_the_session_access(*session_access_);
    beat_.reset(new ResidentBeat(session_, *session_access_));
}

SessionHost::~SessionHost() = default;

mmdm::session::AppSession &SessionHost::session() { return session_; }

ControlPort &SessionHost::port() { return *port_; }

mmdm::SessionAccess &SessionHost::session_access() { return *session_access_; }

mmdm::InteractionContext &SessionHost::borrow_a_ticket(const std::string &operator_name, const std::string &surface) {
    return session_.borrow_interaction_context(operator_name, session_access_->the_site_of_this_run(), surface,
                                               session_access_->the_view());
}

mmdm::CallStatus SessionHost::call(const std::string &name, const mmdm::Params &params, mmdm::OperatorResult &out,
                                   const std::string &surface, std::string *problem) {
    return mmdm::OperatorDoor::instance().call(name, params, out, borrow_a_ticket(name, surface), problem);
}

mmdm::session::FileDialogAnswers &SessionHost::file_dialog_answers() { return answers_; }

void SessionHost::the_beat_arrived() { beat_->the_beat_arrived(); }

void SessionHost::use_the_beat_clock(std::unique_ptr<HostBeatClock> clock) { beat_->use_the_clock(std::move(clock)); }

void SessionHost::the_project_changed() { beat_->the_schedule_starts_again(); }

std::size_t SessionHost::beat_hand_overs() const { return beat_->hand_overs(); }

int SessionHost::beat_count() const { return beat_->beat_count(); }

int SessionHost::schedule_lag_ms() const { return beat_->schedule_lag_ms(); }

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
    session_access_->attach_the_view(view);
    port_->attach_the_view(view);
}

void SessionHost::forget_the_view(HostView *view) {
    if (session_access_->the_view() != view)
        return;
    beat_->use_the_clock(nullptr);
    attach_the_view(nullptr);
}

void SessionHost::the_canvas_is(int width, int height) { session_access_->the_canvas_is(width, height); }

mmdm::session::OffscreenSession *session::the_offscreen_session() {
    return SessionHost::the_one(mmdm::session::HostFacts()).offscreen();
}

std::string session::let_go_of_the_offscreen_session() {
    return SessionHost::the_one(mmdm::session::HostFacts()).let_go_of_the_offscreen_session();
}

}
