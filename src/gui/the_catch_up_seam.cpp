#include "gui/shell.h"

#include "control/resident_beat.h"
#include "gui/session_executor.h"
#include "gui/time_view.h"
#include "gui/viewport.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QEventLoop>
#include <QtCore/QString>

#include <cstdint>

#include <QtWidgets/QProgressBar>
#include <QtWidgets/QStatusBar>
#include <QtWidgets/QToolButton>

namespace mmdm {
namespace gui {

void MainWindow::attach_the_time_view(bool seek) {
    if (time_view_ == nullptr)
        return;
    session::TimelineSession &live = session_.timeline_session();
    const session::AppState state = session_.state();
    const int initial = state.frame >= 0 ? state.frame : state.start_frame;
    const long long generation = session_.session_generation();
    //   面板手里已经是这一代会话、但不是这一份（探针把自己的会话挂上去了）时不抢：它不是这扇窗口的。
    if (time_view_->holds_generation(generation) && !time_view_->attached_to(&live, generation))
        return;
    //   已经挂在这一份会话上时，"游标跟上"只是移游标：重挂会再走一次 set_range / sync_timer。
    if (!seek && time_view_->attached_to(&live, generation)) {
        time_view_->show_frame(initial);
        return;
    }
    time_view_->attach_session(&session_, &live, state.start_frame, state.end_frame, initial, seek, generation,
                               static_cast<int>(state.current_model.index));
}

void MainWindow::note_the_call(const mmdm::OperatorCallEvent &the_call) {
    //  这一次调用改过会话：控件还没读过它。数着，读控件的那几条才有话可说。
    if (the_call.status == mmdm::CallStatus::Ran && !the_call.readonly)
        ++writing_calls_since_the_refresh_;
    //  最外层的那一条调用跑完了（内层那几条由它一起收）：改过会话的、或者进度格子还亮着的，控件刷新一次。
    if (the_call.depth != 1)
        return;
    //  拍子那一格自己收：它只把游标与世界往前带一格，时间视图在自己那一处跟着落帧，这一笔不在每一拍上把
    //  菜单、状态行与面板整片再写一遍。
    if (the_call.name == kBeatOperatorName)
        return;
    if ((the_call.status == mmdm::CallStatus::Ran && !the_call.readonly) || the_progress_cell_is_lit())
        refresh_the_widgets();
}

void MainWindow::note_the_scope_closed(const mmdm::OperatorScopeReport &the_scope) {
    //  "这一次交了没交"是这一次的事：下一个作用域从零量。
    forget_the_inner_answer();
    if (the_scope.it_was_one_call)
        return;
    //  一段脚本自己不说它干了什么：这一段里跑过一条带写那一半的调用（或者点亮过进度格子），控件才刷新一次。
    if (the_scope.a_writing_half_ran || the_progress_cell_is_lit())
        refresh_the_widgets();
}

void MainWindow::refresh_the_widgets() {
    if (the_catch_up_is_running_)
        return;
    //   刷新自己在跑：这一格里跑出来的内层调用不再开第二次刷新。
    the_catch_up_is_running_ = true;
    //   控件那一半只有这一处写法，画面那一半由常驻拍与具名的泵各自负责：这里不取画面、不踢拍。
    attach_the_time_view(false);
    the_title_follows_the_save_point();
    write_the_session_status_line();
    sync_menu_states();
    apply_view_flags(session_.views());
    if (progress_ != nullptr && !session_.export_in_progress())
        progress_->setVisible(false);
    if (progress_cancel_ != nullptr && !session_.export_in_progress())
        progress_cancel_->setVisible(false);
    refresh_panels();
    ++the_widget_refreshes_;
    writing_calls_since_the_refresh_ = 0;
    the_catch_up_is_running_ = false;
}

bool MainWindow::the_progress_cell_is_lit() const {
    if (session_.export_in_progress())
        return false;
    return (progress_ != nullptr && progress_->isVisible()) ||
           (progress_cancel_ != nullptr && progress_cancel_->isVisible());
}

bool MainWindow::pump_the_beat() {
    //   读画面的三条读数共用的那一次泵：踢一拍（画面由宿主装、宿主交）、把这一批送上去、让事件循环画完。
    if (viewport_ == nullptr)
        return false;
    kick_the_beat();
    viewport_->update();
    QCoreApplication::processEvents(QEventLoop::AllEvents);
    return !viewport_->scene_dirty();
}

void MainWindow::kick_the_beat() {
    //   让这一拍此刻发生，不等钟自己响：日程照旧，所以踢一下不等于重置节拍。钟没在走也算一拍。
    host_.the_beat_arrived();
}

void MainWindow::take_the_batch(const session::ViewportScene &batch, const cpu_render::DisplayOptions &display) {
    if (viewport_ == nullptr)
        return;
    //   display switches are not part of those bytes: they are handed over every time, even when the batch is the one
    //   the window already holds.
    viewport_->set_display_options(display);
    //   装配与交接都在宿主那一侧做完了：从这里离开的是一批装好的字节，只有"上屏"那一半要窗口看得见。
    if (the_window_is_on_screen())
        viewport_->arm_beat_present();
    //   交画面的这一格数的是"换了一批"：窗口手里已经是这一批，就不再交第二遍。
    if (the_window_already_holds(batch) && !viewport_->scene_dirty())
        return;
    viewport_->set_scene(session::ViewportScene(batch));
}

void MainWindow::the_beat_was_skipped(const cpu_render::DisplayOptions &display) {
    if (viewport_ == nullptr)
        return;
    viewport_->set_display_options(display);
    viewport_->update();
}

bool MainWindow::the_window_is_on_screen() const { return isVisible() && !isMinimized(); }

void MainWindow::the_project_changed() {
    //  旧项目的画面作废：视口手里那一格选择住在旧层里，跟着换成新层的那一格；日程由宿主从现在重新锚定。
    if (viewport_ != nullptr)
        viewport_->set_gizmo_session(&session_.gizmo());
    host_.the_project_changed();
}

}
}
