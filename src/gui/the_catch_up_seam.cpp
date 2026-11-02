#include "gui/shell.h"

#include "gui/session_executor.h"
#include "gui/time_view.h"
#include "gui/viewport.h"

#include "session/phase_ledger.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QEventLoop>
#include <QtCore/QString>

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
    viewport_->arm_beat_present();
    session::PhaseTimer timer(session::Phase::ViewportBeatHandOver);
    hand_over_session_scene(session::ViewportScene(view.scene), HandOverBy::Beat);
    return true;
}

void MainWindow::resident_world_beat() {
    //   世界那一拍照推：实时预览就是"看着它动"的那一种，第一笔画也由这一拍自己交出去 —— 实时与导出的
    //   分别住在本会话里（resident_world_beat 只推实时那一种），窗口这一层不再写第二份预览门。
    if (!session_.resident_world_beat())
        return;
    hand_over_the_beat();
}

bool MainWindow::resident_beat_wanted() const {
    if (!isVisible() || isMinimized())
        return false;
    return session_.resident_loop_wanted();
}

void MainWindow::sync_resident_beat() {
    if (time_view_ == nullptr)
        return;
    const bool wanted = resident_beat_wanted();
    if (wanted == resident_beat_installed_)
        return;
    resident_beat_installed_ = wanted;
    if (wanted) {
        time_view_->set_resident_beat([this]() { this->resident_world_beat(); });
    } else {
        time_view_->set_resident_beat(std::function<void()>());
    }
}

}
