#include "gui/shell.h"
#include "core/env.h"

#include "gui/session_executor.h"
#include "gui/time_view.h"
#include "gui/viewport.h"

#include "session/phase_ledger.h"

#include <QtCore/QString>

#include <cstdio>
#include <cstdlib>
#include <QtWidgets/QStatusBar>

namespace mmdm::gui {

void MainWindow::attach_the_time_view(bool seek) {
    if (time_view_ == nullptr)
        return;
    if (TimelineSession *live = session_.timeline_session()) {
        const AppState state = session_.state();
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

namespace {
//   反证注入：MMDM_WINDOW_SYNC_HALF=off 把整条缝关掉（没有缝，控件那一侧与状态那一侧就分家）。
bool the_sync_half_is_wanted() {
    const char *env = mmdm::environment("MMDM_WINDOW_SYNC_HALF");
    if (env == nullptr || std::string(env) != "off")
        return true;
    static bool warned = false;
    if (!warned) {
        warned = true;
        std::fprintf(
            stderr,
            "[WARN] $MMDM_WINDOW_SYNC_HALF=off is injected: the catch-up seam is taken away (this is a TEST INJECTION, not a normal path)\n");
        std::fflush(stderr);
    }
    return false;
}
}

void MainWindow::sync_the_widgets_now() {
    if (!the_sync_half_is_wanted())
        return;
    //   同步那一半只有控件格子：选中行、属性字段、时间轴游标、状态栏那一格、菜单勾选。装配与交画面不
    //   在这里 —— 画面那一半是 GPU 真收下那一批，由 flush 与被驱动的那一侧决定。
    sync_viewport_size();
    attach_the_time_view(false);
    refresh_panels();
    if (session_.has_session())
        write_the_session_status_line();
    sync_menu_states();
    sync_resident_beat();
}

void MainWindow::sync_viewport_to_session() {
    sync_viewport_size();
    if (viewport_ == nullptr)
        return;
    //   把游标拖到某一帧是手给的"要这一帧的画面"：与点名外观同一类，装配并交画面在这一处。
    the_appearance_was_named_ = true;
    AppSession::AppViewport assembly = session_.assemble_viewport();
    if (session_.has_session())
        write_the_session_status_line();
    hand_over_session_scene(assembly.ok ? std::move(assembly.scene) : ViewportScene{});
    refresh_panels();
}

void MainWindow::show_the_session_now() {
    sync_viewport_size();
    if (viewport_ == nullptr)
        return;
    AppSession::AppViewport assembly = session_.assemble_viewport();
    show_the_session_now(assembly.ok ? std::move(assembly.scene) : ViewportScene{});
}

void MainWindow::show_the_session_now(ViewportScene &&next) {
    //   点名外观就是这一处：从这一拍起，这扇窗口才有一份要拿住的画面。
    the_appearance_was_named_ = true;
    if (time_view_ != nullptr) {
        if (TimelineSession *live = session_.timeline_session()) {
            const AppState state = session_.state();
            const int initial = state.frame >= 0 ? state.frame : state.start_frame;
            const long long generation = session_.session_generation();
            //   面板手里已经是这一代会话、但挂的是另一份（探针自己的会话）时不动它。
            if (!time_view_->holds_generation(generation) || time_view_->attached_to(live, generation)) {
                time_view_->attach_session(&session_, live, state.start_frame, state.end_frame, initial, true,
                                           generation, static_cast<int>(state.current_model.index));
            }
        } else {
            time_view_->detach_session();
        }
    }
    hand_over_session_scene(std::move(next));
    refresh_panels();
    sync_resident_beat();
}

bool MainWindow::hand_over_the_beat() {
    //   交出一拍就是这扇窗口有画面了：从这一拍起被驱动那一侧才有"手里那一批"的下一拍可交。
    the_appearance_was_named_ = true;
    sync_viewport_size();
    if (viewport_ == nullptr)
        return false;
    AppSession::AppViewport assembly = session_.assemble_viewport();
    if (!assembly.ok)
        return false;
    viewport_->arm_beat_present();
    PhaseTimer timer(Phase::ViewportBeatHandOver);
    hand_over_session_scene(std::move(assembly.scene));
    return true;
}

void MainWindow::resident_world_beat() {
    //   还没人点名外观时这扇窗口手里一批都没有：这一拍既不推世界也不装配（被驱动的是"手里那一批"的下一拍）。
    if (!the_appearance_was_named_)
        return;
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
