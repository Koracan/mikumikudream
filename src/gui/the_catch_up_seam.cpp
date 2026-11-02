#include "gui/shell.h"

#include "gui/session_executor.h"
#include "gui/time_view.h"
#include "gui/viewport.h"

#include "session/phase_ledger.h"
#include "session/timeline.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QEventLoop>
#include <QtCore/QString>
#include <QtCore/QTimer>

#include <cstdint>

#include <QtWidgets/QProgressBar>
#include <QtWidgets/QStatusBar>
#include <QtWidgets/QToolButton>

namespace mmdm::gui {

void MainWindow::attach_the_time_view(bool seek) {
    if (time_view_ == nullptr)
        return;
    if (session::TimelineSession *live = session_.timeline_session()) {
        const session::AppState state = session_.state();
        const int initial = state.frame >= 0 ? state.frame : state.start_frame;
        const long long generation = session_.session_generation();
        //   面板手里已经是这一代会话、但不是这一份（探针把自己的会话挂上去了）时不抢：它不是这扇窗口的。
        if (time_view_->holds_generation(generation) && !time_view_->attached_to(live, generation))
            return;
        //   已经挂在这一份会话上时，"游标跟上"只是移游标：重挂会再走一次 set_range / sync_timer。
        if (!seek && time_view_->attached_to(live, generation)) {
            time_view_->show_frame(initial);
            return;
        }
        time_view_->attach_session(&session_, live, state.start_frame, state.end_frame, initial, seek, generation,
                                   static_cast<int>(state.current_model.index));
    } else {
        time_view_->detach_session();
    }
}

void MainWindow::note_the_call(const mmdm::OperatorCallEvent &the_call) {
    //  最外层的那一条调用跑完了（内层那几条由它一起收）：改过会话的、或者进度格子还亮着的，窗口跟上一次。
    if (the_call.depth != 1)
        return;
    if ((the_call.status == mmdm::CallStatus::Ran && !the_call.readonly) || the_progress_cell_is_lit())
        catch_up_to_the_session();
}

void MainWindow::note_the_scope_closed(const mmdm::OperatorScopeReport &the_scope) {
    //  "这一次交了没交"是这一次的事：下一个作用域从零量。
    forget_the_inner_answer();
    if (the_scope.it_was_one_call)
        return;
    //  一段脚本自己不说它干了什么：这一段里跑过一条带写那一半的调用（或者点亮过进度格子），窗口才跟上一次。
    if (the_scope.a_writing_half_ran || the_progress_cell_is_lit())
        catch_up_to_the_session();
}

void MainWindow::catch_up_to_the_session() {
    if (the_catch_up_is_running_)
        return;
    //   跟上自己在跑：这一格里跑出来的内层调用不再开第二次跟上 —— 第二次会把这次要交的那一幅顶掉（一次调用恰好一幅）。
    the_catch_up_is_running_ = true;
    attach_the_time_view(false);
    the_title_follows_the_save_point();
    write_the_session_status_line();
    sync_menu_states();
    apply_view_flags(session_.views());
    if (progress_ != nullptr && !session_.export_in_progress())
        progress_->setVisible(false);
    if (progress_cancel_ != nullptr && !session_.export_in_progress())
        progress_cancel_->setVisible(false);
    if (viewport_ != nullptr) {
        const session::AppViewport &view = session_.assemble_the_view(the_viewport_site());
        hand_over_session_scene(view.ok ? session::ViewportScene(view.scene) : session::ViewportScene{},
                                HandOverBy::Driven);
    }
    //   面板读的是会话算过的那一份：装配把这一帧推到位之后才刷，否则这一格拿到的是上一拍的数。
    refresh_panels();
    sync_resident_beat();
    the_catch_up_is_running_ = false;
}

bool MainWindow::the_progress_cell_is_lit() const {
    if (session_.export_in_progress())
        return false;
    return (progress_ != nullptr && progress_->isVisible()) ||
           (progress_cancel_ != nullptr && progress_cancel_->isVisible());
}

void MainWindow::hand_over_the_picture_now() {
    if (viewport_ == nullptr)
        return;
    //   读画面的人要的是“现在这一张”：交的是这一次调用的那一张（一次调用至多装配一次），而不是窗口手里那一张旧的。
    const session::AppViewport &view = session_.the_view_of_this_call(the_viewport_site());
    hand_over_session_scene(view.ok ? session::ViewportScene(view.scene) : session::ViewportScene{},
                            HandOverBy::Driven);
}

bool MainWindow::flush_the_picture_now() {
    if (viewport_ == nullptr)
        return false;
    //   “这一批字节上了 GPU 没有”只能问会话现在那一批：先把它交下去，再让事件循环画，最后才答脏不脏。
    hand_over_the_picture_now();
    viewport_->update();
    QCoreApplication::processEvents(QEventLoop::AllEvents);
    return !viewport_->scene_dirty();
}

bool MainWindow::hand_over_the_beat() {
    if (viewport_ == nullptr)
        return false;
    //   常驻拍那一拍是"时间往前走了一拍"，不是一次会话调用：它要的是现在这一张画面，与上一次调用无关。
    const session::AppViewport &view = session_.assemble_the_view(the_viewport_site());
    if (!view.ok)
        return false;
    //   装配与交接在看不见的窗口上照旧发生（从这里离开的那一份字节是真的），只有"上屏"那一半要窗口看得见。
    if (the_window_is_on_screen())
        viewport_->arm_beat_present();
    session::PhaseTimer timer(session::Phase::ViewportBeatHandOver);
    hand_over_session_scene(session::ViewportScene(view.scene), HandOverBy::Beat);
    return true;
}

bool MainWindow::the_window_is_on_screen() const { return isVisible() && !isMinimized(); }

void MainWindow::the_beat_arrived() {
    //   一个日程，两个可能的动作：播放走游标，拍子走装配。播放那一拍把世界带到下一格，推世界那一拍不跟着一起走。
    const bool playing = session_.playing();
    if (time_view_ != nullptr)
        time_view_->tick();
    if (!playing)
        session_.resident_world_beat();
    if (session_.the_picture_is_the_one_in_hand()) {
        //   这一拍整拍跳过：装配与交接都不发生。显示开关不在那一批字节里，它们照旧交下去。
        session::PhaseTimer skipped(session::Phase::ViewportBeatSkipped);
        if (viewport_ != nullptr) {
            viewport_->set_display_options(session_.display_options());
            viewport_->update();
        }
    } else {
        hand_over_the_beat();
    }
    advance_the_beat_schedule();
}

void MainWindow::kick_the_beat() {
    if (!resident_beat_installed_)
        return;
    the_beat_arrived();
}

void MainWindow::arm_the_beat_clock() {
    if (beat_clock_ == nullptr)
        return;
    beat_anchor_ns_ = session::beat_now_ns();
    beat_count_ = 0;
    schedule_lag_ms_ = 0;
    beat_clock_->setInterval(session::beat_interval_ms(session::beat_due_ns(beat_anchor_ns_, 1), beat_anchor_ns_));
}

void MainWindow::advance_the_beat_schedule() {
    if (beat_clock_ == nullptr)
        return;
    const std::int64_t now_ns = session::beat_now_ns();
    const int walked = beat_count_ + 1;
    const std::int64_t due_ns = session::beat_due_ns(beat_anchor_ns_, walked);
    if (now_ns - due_ns >= session::kBeatPeriodNs) {
        beat_anchor_ns_ = now_ns - walked * session::kBeatPeriodNs;
        schedule_lag_ms_ = 0;
    } else {
        schedule_lag_ms_ = session::beat_schedule_lag_ms(now_ns, due_ns);
    }
    beat_count_ = walked;
    beat_clock_->setInterval(session::beat_interval_ms(session::beat_due_ns(beat_anchor_ns_, beat_count_ + 1), now_ns));
}

bool MainWindow::resident_beat_wanted() const { return session_.has_session(); }

void MainWindow::sync_resident_beat() {
    if (beat_clock_ == nullptr)
        return;
    const bool wanted = resident_beat_wanted();
    if (wanted == resident_beat_installed_)
        return;
    resident_beat_installed_ = wanted;
    if (wanted) {
        arm_the_beat_clock();
        beat_clock_->start();
    } else {
        beat_clock_->stop();
    }
}

}
