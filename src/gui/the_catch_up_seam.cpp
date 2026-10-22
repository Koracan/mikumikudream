#include "gui/shell.h"

#include "gui/session_executor.h"
#include "gui/timeline_panel.h"
#include "gui/viewport.h"

#include "session/phase_ledger.h"

#include <QtCore/QString>

#include <cstdio>
#include <cstdlib>
#include <QtWidgets/QStatusBar>

namespace mmdm::gui {

void MainWindow::attach_the_timeline(bool seek) {
    if (timeline_ == nullptr)
        return;
    if (TimelineSession *live = session_.timeline_session()) {
        const AppState state = session_.state();
        const int initial = state.frame >= 0 ? state.frame : state.start_frame;
        timeline_->attach_session(live, state.start_frame, state.end_frame, initial, seek);
    } else {
        timeline_->detach_session();
    }
}

namespace {
//   逐步二分用的一次性注入：值是某一步的名字时，那一步被跳过（"off" 是整条缝都跳过）。
bool the_seam_skips(const char *step) {
    const char *env = std::getenv("MMDM_WINDOW_SYNC_HALF");
    if (env == nullptr)
        return false;
    static bool warned = false;
    if (!warned) {
        warned = true;
        std::fprintf(
            stderr,
            "[WARN] $MMDM_WINDOW_SYNC_HALF=%s is injected: steps of the catch-up seam are skipped by name (this is a TEST INJECTION used to bisect which step runs the world, not a normal path)\n",
            env);
        std::fflush(stderr);
    }
    const std::string value(env);
    if (value == "off")
        return true;
    if (value.rfind("only-", 0) == 0) {
        //   传进来的是 "no-timeline" 这一族名字，注入值那一族是 "only-timeline"：比的是去掉 "no-" 之后
        //   的那一段。先前这里拿整串比，于是 only-X 把每一步都跳掉了（看着像 off），这是注入自己的 bug。
        const std::string wanted = value.substr(5);
        const std::string name = step;
        const std::string bare = name.rfind("no-", 0) == 0 ? name.substr(3) : name;
        return bare != wanted;
    }
    return value == step;
}

bool the_seam_counts_are_asked_for() {
    const char *env = std::getenv("MMDM_WINDOW_SEAM_CALLS");
    if (env == nullptr || std::string(env) != "1")
        return false;
    static bool warned = false;
    if (!warned) {
        warned = true;
        std::fprintf(stderr, "[WARN] $MMDM_WINDOW_SEAM_CALLS=1 is injected: the catch-up seam reports how many times it"
                             " was entered and which of its six steps ran (this is a TEST INJECTION, not a normal"
                             " path)\n");
        std::fflush(stderr);
    }
    return true;
}

}

void MainWindow::the_seam_count_line() const {
    const auto ran = [](const char *step) { return the_seam_skips(step) ? 0 : 1; };
    std::fprintf(stderr, "[SYNC] seam calls=%lld size=%d timeline=%d panels=%d status=%d menus=%d beat=%d\n",
                 seam_calls_, ran("no-size"), ran("no-timeline"), ran("no-panels"), ran("no-status"), ran("no-menus"),
                 ran("no-beat"));
    std::fflush(stderr);
}

void MainWindow::sync_the_widgets_now() {
    //   量这一次用户级调用把缝跑了几遍：一个窗口里不止一个 WindowSessionAccess 实例（窗口自己那条、
    //   控制台那条、控制端口那条、探针/脚本那条），"最外层"若按实例算，一次调用就会有不止一遍。
    ++seam_calls_;
    if (the_seam_counts_are_asked_for())
        the_seam_count_line();
    //   同步那一半只有控件格子：选中行、属性字段、时间轴游标、状态栏那一格、菜单勾选。装配与交画面不
    //   在这里 —— 画面那一半是 GPU 真收下那一批，由 flush 与被驱动的那一侧决定。
    if (!the_seam_skips("no-size"))
        sync_viewport_size();
    if (!the_seam_skips("no-timeline"))
        attach_the_timeline(false);
    if (!the_seam_skips("no-panels"))
        refresh_panels();
    if (!the_seam_skips("no-status") && status_ != nullptr && session_.has_session())
        status_->showMessage(QString::fromUtf8(("session:" + session_.state_text()).c_str()));
    if (!the_seam_skips("no-menus"))
        sync_menu_states();
    if (!the_seam_skips("no-beat"))
        sync_resident_beat();
}

void MainWindow::sync_viewport_to_session() {
    sync_viewport_size();
    if (viewport_ == nullptr)
        return;
    AppSession::AppViewport assembly = session_.assemble_viewport();
    if (status_ != nullptr && session_.has_session()) {
        status_->showMessage(QString::fromUtf8(("session:" + session_.state_text()).c_str()));
    }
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
    if (timeline_ != nullptr) {
        if (TimelineSession *live = session_.timeline_session()) {
            const AppState state = session_.state();
            const int initial = state.frame >= 0 ? state.frame : state.start_frame;
            timeline_->attach_session(live, state.start_frame, state.end_frame, initial);
        } else {
            timeline_->detach_session();
        }
    }
    hand_over_session_scene(std::move(next));
    refresh_panels();
    sync_resident_beat();
}

void MainWindow::resident_world_beat() {
    if (!session_.resident_world_beat())
        return;
    sync_viewport_size();
    if (viewport_ == nullptr)
        return;
    AppSession::AppViewport assembly = session_.assemble_viewport();
    if (!assembly.ok)
        return;
    viewport_->arm_beat_present();
    PhaseTimer timer(Phase::ViewportBeatHandOver);
    hand_over_session_scene(std::move(assembly.scene));
}

bool MainWindow::resident_beat_wanted() const {
    if (!isVisible() || isMinimized())
        return false;
    return session_.resident_loop_wanted();
}

void MainWindow::sync_resident_beat() {
    if (timeline_ == nullptr)
        return;
    const bool wanted = resident_beat_wanted();
    if (wanted == resident_beat_installed_)
        return;
    resident_beat_installed_ = wanted;
    if (wanted) {
        timeline_->set_resident_beat([this]() { this->resident_world_beat(); });
    } else {
        timeline_->set_resident_beat(std::function<void()>());
    }
}

}
