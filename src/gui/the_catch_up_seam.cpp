#include "gui/shell.h"

#include "gui/interface_layer_operators.h"
#include "gui/interface_reading_operators.h"
#include "gui/session_executor.h"
#include "gui/time_view.h"
#include "gui/viewport.h"
#include "session/operator_list.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QEventLoop>
#include <QtCore/QTimer>
#include <QtCore/QString>

#include <cstdint>

#include <QtWidgets/QProgressBar>
#include <QtWidgets/QStatusBar>
#include <QtWidgets/QToolButton>

namespace mmdm {
namespace gui {

namespace {

//  跟上那一半自己读的那几条（以及它自己那条刷新）：它们已经让控件是此刻的样子，于是不再引发第二次跟上 ——
//  在读数里再读会绕回自己。
bool a_catch_up_reading(const std::string &name) {
    return name == kStateReadingName || name == kRowModelReadingName || name == kTimelineReadingName ||
           name == kExportProgressReadingName || name == kHandlesReadingName || name == kPropertiesReadingName ||
           name == kStatusReadingName || name == kDisplaySwitchesOperatorName || name == kPanelSwitchesOperatorName ||
           name == kPlaybackOperatorName || name == kRefreshWidgetsOperatorName;
}

}

bool MainWindow::attach_the_time_view(const session::AppState &state, const session::RowModel &rows,
                                      const session::AppTimeline &timeline) {
    if (time_view_ == nullptr)
        return false;
    const int initial = state.frame >= 0 ? state.frame : state.start_frame;
    //   已经挂在这一份时间线上时，"游标跟上"只是移游标：重挂会再走一次 set_range / sync_timer。
    if (time_view_->attached_to(timeline.generation, state.start_frame, state.end_frame)) {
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
    const OperatorAnswer answer = the_reading_answer(host_, kExportProgressReadingName, kTheWindowSurface);
    const session::AppExportProgressReport *progress = answer.export_progress();
    return progress != nullptr && progress->running();
}

void MainWindow::note_the_call(const mmdm::OperatorCallEvent &the_call) {
    //  这一次调用写过某一份输入（声明那一格说的）：控件还没读过它。数着，读控件的那几条才有话可说。
    const bool it_wrote_an_input = the_call.status == mmdm::CallStatus::Ran && !the_call.writes.empty();
    if (it_wrote_an_input)
        ++writing_calls_since_the_refresh_;
    //  最外层的那一条调用跑完了（内层那几条由它一起收）：可能动过会话的、或者进度格子还亮着的，控件刷新一次。
    //  "可能动过"读的是口上那一格（迁移期的那一格，票 10 删）：声明写一份输入，或者实现收的是可写的那一半 ——
    //  面板、帮助、存盘这些一格输入都不写的调用靠的正是后一半，它们改的是窗口自己读的那几格。
    if (the_call.depth != 1)
        return;
    //  跟上那一半自己读的那几条不引发第二次跟上：那几条什么都不写。
    if (a_catch_up_reading(the_call.name))
        return;
    if (it_wrote_an_input || the_call.it_may_write || the_progress_cell_is_lit() || the_export_job_is_running())
        refresh_the_widgets();
}

void MainWindow::note_the_scope_closed(const mmdm::OperatorScopeReport &the_scope) {
    //  "这一次交了没交"是这一次的事：下一个作用域从零量。
    forget_the_inner_answer();
    if (the_scope.it_was_one_call)
        return;
    //  一段脚本自己不说它干了什么：这一段里跑过一条可能动过会话的调用（或者点亮过进度格子），控件才刷新一次。
    if (the_scope.a_call_that_writes_ran || the_progress_cell_is_lit())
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
    the_state_answer_ = the_reading_answer(host_, kStateReadingName, kTheWindowSurface);
    the_display_answer_ = the_reading_answer(host_, kDisplaySwitchesOperatorName, kTheWindowSurface);
    the_panel_answer_ = the_reading_answer(host_, kPanelSwitchesOperatorName, kTheWindowSurface);
    const OperatorAnswer playback_answer = the_reading_answer(host_, kPlaybackOperatorName, kTheWindowSurface);
    const session::AppState *state = the_state_answer_.state();
    const SwitchCells *display = the_display_answer_.switches();
    const SwitchCells *panels = the_panel_answer_.switches();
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
    the_title_follows_the_save_point(*state);
    write_the_session_status_line(*state, status_answer);
    sync_menu_states(*state, *display, *panels);
    apply_view_flags(*panels);
    const bool the_export_job_runs = write_the_progress_cell();
    if (progress_ != nullptr && !the_export_job_runs)
        progress_->setVisible(false);
    if (progress_cancel_ != nullptr && !the_export_job_runs)
        progress_cancel_->setVisible(false);
    refresh_panels(the_state_answer_, rows_answer, the_properties_answer_, playing, the_time_view_is_this_windows);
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

}
}
