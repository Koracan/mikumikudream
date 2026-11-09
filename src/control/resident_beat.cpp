#include "control/resident_beat.h"

#include "control/host.h"
#include "control/host_session_access.h"
#include "session/phase_ledger.h"
#include "session/timeline.h"
#include "session/viewport_scene.h"

#include <utility>

namespace mmdm {

const char *const kBeatOperatorName = "beat";
const char *const kTheBeatSurface = "the_beat";

ResidentBeat::ResidentBeat(session::AppSession &session, HostSessionAccess &access)
    : session_(session), access_(access) {}

void ResidentBeat::use_the_clock(std::unique_ptr<HostBeatClock> clock) {
    if (clock_ != nullptr)
        clock_->stop();
    clock_ = std::move(clock);
    if (clock_ == nullptr)
        return;
    clock_->the_beat_is([this] { the_beat_arrived(); });
    the_schedule_starts_again();
}

void ResidentBeat::the_schedule_starts_again() {
    the_generation_ = session_.session_generation();
    anchor_ns_ = session::beat_now_ns();
    beat_count_ = 0;
    schedule_lag_ms_ = 0;
    if (clock_ != nullptr)
        clock_->arm_after(session::beat_interval_ms(session::beat_due_ns(anchor_ns_, 1), anchor_ns_));
}

void ResidentBeat::the_beat_arrived() {
    //  换了一份工程（装载 / 打开 / 新建）就是换了一份会话：这一拍先把日程重新锚定，再照常走。
    if (session_.session_generation() != the_generation_)
        the_schedule_starts_again();
    //  一个日程，两个可能的动作：播放那一拍把游标带走（一条调用），推世界那一拍不跟着一起走。
    const bool playing = session_.playing();
    HostView *view = access_.the_view();
    //  停着的那一拍没有走的那一步；没有窗口的那一跑也没有这一段（走一格要一块视口与一份时间视图）。
    if (playing && view != nullptr)
        open_the_playback_call();
    if (!playing)
        session_.resident_world_beat();
    const mmdm::ViewportSite site = access_.the_site_of_this_run();
    if (!site.known() || session_.the_picture_is_the_one_in_hand(site)) {
        //  这一拍整拍跳过：装配与交接都不发生。显示开关不在那一批字节里，它们照旧交下去。
        session::PhaseTimer skipped(session::Phase::ViewportBeatSkipped);
        if (view != nullptr)
            view->the_beat_was_skipped(session_.display_options());
    } else {
        hand_the_picture_over(site);
    }
    //   这一拍装出来的画与它读的那几格也是派生量：结算一次，预算在这里同样说话。
    session_.settle_the_derived_budget();
    advance_the_schedule();
}

void ResidentBeat::open_the_playback_call() {
    //  一条调用：这一次走的那一格由口记下，判词由算子自己写；宿主只在这一拍把它开起来。
    OperatorResult answer;
    std::string problem;
    const Params params;
    mmdm::InteractionContext &context =
        session_.borrow_interaction_context(kBeatOperatorName, access_.the_site_of_this_run(), kTheBeatSurface);
    OperatorDoor::instance().call(kBeatOperatorName, params, answer, context, &problem);
}

void ResidentBeat::hand_the_picture_over(mmdm::ViewportSite site) {
    const session::AppViewport &assembled = session_.assemble_the_view(site);
    if (!assembled.ok)
        return;
    HostView *view = access_.the_view();
    if (view == nullptr)
        return;
    ++hand_overs_;
    session::PhaseTimer timer(session::Phase::ViewportBeatHandOver);
    view->take_the_batch(session::ViewportScene(assembled.scene), session_.display_options());
}

void ResidentBeat::advance_the_schedule() {
    const std::int64_t now_ns = session::beat_now_ns();
    const int walked = beat_count_ + 1;
    const std::int64_t due_ns = session::beat_due_ns(anchor_ns_, walked);
    if (now_ns - due_ns >= session::kBeatPeriodNs) {
        anchor_ns_ = now_ns - walked * session::kBeatPeriodNs;
        schedule_lag_ms_ = 0;
    } else {
        schedule_lag_ms_ = session::beat_schedule_lag_ms(now_ns, due_ns);
    }
    beat_count_ = walked;
    if (clock_ != nullptr)
        clock_->arm_after(session::beat_interval_ms(session::beat_due_ns(anchor_ns_, beat_count_ + 1), now_ns));
}

}
