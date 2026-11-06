#include "gui/shell.h"

#include "control/resident_beat.h"
#include "gui/interface_layer_operators.h"
#include "gui/interface_reading_operators.h"
#include "gui/session_executor.h"
#include "gui/time_view.h"
#include "gui/viewport.h"
#include "session/operator_list.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QEventLoop>
#include <QtCore/QString>

#include <cstdint>

#include <QtWidgets/QProgressBar>
#include <QtWidgets/QStatusBar>
#include <QtWidgets/QToolButton>

namespace mmdm {
namespace gui {

namespace {

//  跟上那一半自己读的那几条：它们一格都不改会话，所以它们自己不再引发第二次跟上 —— 在读数里再读会绕回自己。
bool a_catch_up_reading(const std::string &name) {
    return name == kStateReadingName || name == kRowModelReadingName || name == kTimelineReadingName ||
           name == kExportJobReadingName || name == kHandlesReadingName || name == kPropertiesReadingName ||
           name == kStatusReadingName || name == kDisplaySwitchesOperatorName || name == kPanelSwitchesOperatorName ||
           name == kPlaybackOperatorName;
}

}

bool MainWindow::attach_the_time_view(const session::AppState &state, const session::RowModel &rows,
                                      const session::AppTimeline &timeline) {
    if (time_view_ == nullptr)
        return false;
    const int initial = state.frame >= 0 ? state.frame : state.start_frame;
    //   已经挂在这一份时间线上时，"游标跟上"只是移游标：重挂会再走一次 set_range / sync_timer。
    if (time_view_->attached_to(timeline.generation)) {
        time_view_->show_frame(initial);
        return true;
    }
    time_view_->attach_session(rows, state.changes, state.start_frame, state.end_frame, timeline.end_frame, initial,
                               timeline.generation, static_cast<int>(state.current_model.index));
    return true;
}

bool MainWindow::the_playback_running() const {
    const OperatorAnswer answer = the_reading_answer(host_, kPlaybackOperatorName, kTheWindowSurface);
    bool playing = false;
    return answer.switches() != nullptr && answer.switches()->the_cell("playing", &playing) && playing;
}

bool MainWindow::the_export_job_is_running() const {
    const OperatorAnswer answer = the_reading_answer(host_, kExportJobReadingName, kTheWindowSurface);
    bool running = false;
    return answer.switches() != nullptr && answer.switches()->the_cell("running", &running) && running;
}

void MainWindow::note_the_call(const mmdm::OperatorCallEvent &the_call) {
    //  具名 flush 泵的是画面那一侧：它不写控件，也不满"控件比会话旧了几条写调用"。
    if (the_call.name == kFlushOperatorName)
        return;
    //  这一次调用改过会话：控件还没读过它。数着，读控件的那几条才有话可说。
    if (the_call.status == mmdm::CallStatus::Ran && !the_call.readonly)
        ++writing_calls_since_the_refresh_;
    //  最外层的那一条调用跑完了（内层那几条由它一起收）：改过会话的、或者进度格子还亮着的，控件刷新一次。
    if (the_call.depth != 1)
        return;
    //  跟上那一半自己读的那几条不引发第二次跟上：那几条什么都不改。
    if (a_catch_up_reading(the_call.name))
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
    //   这一半读的每一格都是一次调用：状态、行模型、显示开关、面板开关、播放、时间线、手柄、属性面板那几格、
    //   状态行那一句、导出作业在不在跑。只读类型的那几处一个字节的文本都不付。
    const OperatorAnswer state_answer = the_reading_answer(host_, kStateReadingName, kTheWindowSurface);
    const OperatorAnswer display_answer = the_reading_answer(host_, kDisplaySwitchesOperatorName, kTheWindowSurface);
    const OperatorAnswer panel_answer = the_reading_answer(host_, kPanelSwitchesOperatorName, kTheWindowSurface);
    const OperatorAnswer playback_answer = the_reading_answer(host_, kPlaybackOperatorName, kTheWindowSurface);
    const session::AppState *state = state_answer.state();
    const SwitchCells *display = display_answer.switches();
    const SwitchCells *panels = panel_answer.switches();
    bool playing = false;
    const bool the_playback_is_read =
        playback_answer.switches() != nullptr && playback_answer.switches()->the_cell("playing", &playing);
    if (state == nullptr || display == nullptr || panels == nullptr || !the_playback_is_read) {
        the_catch_up_is_running_ = false;
        return;
    }
    const OperatorAnswer rows_answer = the_reading_answer(host_, kRowModelReadingName, kTheWindowSurface);
    const OperatorAnswer timeline_answer = the_reading_answer(host_, kTimelineReadingName, kTheWindowSurface);
    const session::RowModel *rows = rows_answer.row_model();
    const session::AppTimeline *timeline = timeline_answer.timeline();
    if (rows == nullptr || timeline == nullptr) {
        the_catch_up_is_running_ = false;
        return;
    }
    the_handles_answer_ = the_reading_answer(host_, kHandlesReadingName, kTheWindowSurface);
    the_properties_answer_ = the_reading_answer(host_, kPropertiesReadingName, kTheWindowSurface);
    const OperatorAnswer status_answer = the_reading_answer(host_, kStatusReadingName, kTheWindowSurface);
    const bool the_time_view_is_this_windows = attach_the_time_view(*state, *rows, *timeline);
    const bool the_export_job_runs = the_export_job_is_running();
    the_title_follows_the_save_point(*state);
    write_the_session_status_line(*state, status_answer);
    sync_menu_states(*state, *display, *panels);
    apply_view_flags(*panels);
    if (progress_ != nullptr && !the_export_job_runs)
        progress_->setVisible(false);
    if (progress_cancel_ != nullptr && !the_export_job_runs)
        progress_cancel_->setVisible(false);
    refresh_panels(state_answer, rows_answer, the_properties_answer_, playing, the_time_view_is_this_windows);
    ++the_widget_refreshes_;
    writing_calls_since_the_refresh_ = 0;
    the_catch_up_is_running_ = false;
}

bool MainWindow::the_progress_cell_is_lit() const {
    if (the_export_job_is_running())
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
    the_handles_answer_ = OperatorAnswer();
    the_properties_answer_ = OperatorAnswer();
    if (viewport_ != nullptr)
        viewport_->set_gizmo_session(&host_.session().gizmo());
    host_.the_project_changed();
}

}
}
