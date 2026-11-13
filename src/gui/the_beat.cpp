#include "gui/the_beat.h"
#include "core/log_line.h"

#include "gui/shell.h"
#include "gui/viewport.h"

#include "io/json_writer.h"
#include "session/phase_ledger.h"
#include "session/timeline.h"
#include "operators_next/viewport_scene.h"

#include <QtCore/QCoreApplication>

#include <string>
#include <utility>

namespace mmdm {
namespace gui {

const char *const kBeatViewportOperatorName = "beat_viewport";
const char *const kTheBeatSurface = "the_beat";

TheBeatClock::TheBeatClock(std::function<void()> one_beat) : one_beat_(std::move(one_beat)) {
    //   Windows 会合并定时器：整毫秒的请求被抬到系统时钟栅格上。
    timer_.setTimerType(Qt::PreciseTimer);
    //   一拍跑完才排下一拍：这一拍自己泵一次事件循环，钟不能在它里面再叫第二次。
    timer_.setSingleShot(true);
    QObject::connect(&timer_, &QTimer::timeout, &timer_, [this]() { this->the_beat_arrived(); });
}

void TheBeatClock::start() {
    timer_.stop();
    anchor_ns_ = session::beat_now_ns();
    beat_count_ = 0;
    schedule_lag_ms_ = 0;
    arm_the_next(anchor_ns_);
}

void TheBeatClock::stop() { timer_.stop(); }

void TheBeatClock::the_beat_arrived() {
    //   一次调用正开着（一段脚本、或者别的一条算子自己泵的那一下）：这一拍不钻进别人的调用里开第二条。
    //   钟照旧排下一拍，叫的是那一刻还没有人开着的那一拍。
    if (mmdm::OperatorDoor::instance().depth() != 0) {
        arm_the_next(session::beat_now_ns());
        return;
    }
    one_beat_();
    //   日程是绝对的：到点时刻按拍号算，落后一整格就重锚，欠下的账不追补。
    const std::int64_t now_ns = session::beat_now_ns();
    const long long walked = beat_count_ + 1;
    const std::int64_t due_ns = session::beat_due_ns(anchor_ns_, walked);
    if (now_ns - due_ns >= session::kBeatPeriodNs) {
        anchor_ns_ = now_ns - walked * session::kBeatPeriodNs;
        schedule_lag_ms_ = 0;
    } else {
        schedule_lag_ms_ = session::beat_schedule_lag_ms(now_ns, due_ns);
    }
    beat_count_ = walked;
    arm_the_next(now_ns);
}

void TheBeatClock::arm_the_next(std::int64_t now_ns) {
    timer_.start(session::beat_interval_ms(session::beat_due_ns(anchor_ns_, beat_count_ + 1), now_ns));
}

std::string the_beat_cells_json(const MainWindow &window) {
    return ",\"beat_handovers\":" + json::integer(static_cast<long long>(window.beat_handovers())) +
           ",\"geometry_handovers\":" + json::integer(static_cast<long long>(window.geometry_handovers())) +
           ",\"beat_clock\":{" + json::quote("beat_count") + ":" + json::integer(window.beat_count()) + "," +
           json::quote("schedule_lag_ms") + ":" + json::integer(window.schedule_lag_ms()) + "}";
}

void MainWindow::take_the_picture_of_this_beat(session::AppSession &session) {
    const ViewportSite site = the_viewport_site();
    if (!site.known() || session.the_picture_is_the_one_in_hand(site)) {
        //   这一拍整拍跳过：装配与交接都不发生。显示开关不在那一批字节里，它们照旧交下去。
        session::PhaseTimer skipped(session::Phase::ViewportBeatSkipped);
        the_beat_was_skipped(session.display_options());
        return;
    }
    {
        session::PhaseTimer timer(session::Phase::ViewportBeatHandOver);
        const session::AppViewport &assembled = session.assemble_the_view(
            site, session.timeline_session().the_start_point_of_the_preview(), session::TheWidgetGetsIt::Yes);
        if (assembled.ok)
            ++beat_handovers_;
        take_the_batch(session::ViewportScene(assembled.scene), session.display_options());
    }
}

OperatorResult run_the_beat_viewport(MainWindow &window, session::AppSession &session, const std::string &name,
                                     const std::string &surface) {
    OperatorResult out;
    Viewport *viewport = window.viewport();
    if (viewport == nullptr) {
        out.refuse(name + ": refusing: this window has no viewport widget (mmdm_viewport is gone from the skeleton), so"
                          " there is no picture to take and nothing was walked");
        return out;
    }
    //   这一拍走的那一格：播放时是游标，停着的时候是实时预览的世界。两条都用同一份实现：这次调用。
    const bool walked = session.playing() ? session.the_playback_walks_a_beat() : session.the_world_goes_on_one_beat();
    //   先把窗口上一刻已经排上的事走完（版式、尺寸、上一拍画完的那一下），再按它此刻那一对像素装：
    //   否则这一次装配是照尺寸变之前那一对装的，而读的人手里那一对已经是新的。只走已经排上的那些：定时器与
    //   套接字不在这里面转，于是别人的调用钻不进这一拍，这一拍也钻不进别人的。
    QCoreApplication::sendPostedEvents();
    window.take_the_picture_of_this_beat(session);
    viewport->update();
    QCoreApplication::sendPostedEvents();
    const session::ViewportScene &scene = viewport->scene();
    const int widget_width = viewport->width();
    const int widget_height = viewport->height();
    const session::AppViewport &held = session.the_picture_in_hand();
    const bool the_pair_is_the_assemblys =
        widget_width > 0 && widget_height > 0 && held.width == widget_width && held.height == widget_height;
    out.ok = true;
    out.data_json =
        std::string("{\"surface\":") + json::quote(surface) +
        ",\"has_window\":true,\"walked\":" + (walked ? "true" : "false") +
        ",\"cursor\":" + json::integer(session.timeline_session().display_frame()) +
        ",\"dirty\":" + (viewport->scene_dirty() ? "true" : "false") +
        ",\"frames\":" + json::integer(viewport->report().frames) + ",\"identity\":" + json::quote(scene.identity) +
        ",\"batch_sha256\":" + json::quote(session::viewport_scene_digest(scene)) +
        ",\"frame\":" + json::integer(scene.frame) +
        ",\"instances\":" + json::integer(static_cast<long long>(scene.instances.size())) +
        ",\"camera_matrix_sha256\":" + json::quote(scene.camera_matrix_sha256) +
        ",\"pixel_width\":" + json::integer(widget_width) + ",\"pixel_height\":" + json::integer(widget_height) +
        ",\"assembly_width\":" + json::integer(held.width) + ",\"assembly_height\":" + json::integer(held.height) +
        ",\"pixels_matched\":" + (the_pair_is_the_assemblys ? "true" : "false") +
        ",\"uploads\":" + json::integer(static_cast<long long>(viewport->uploads().size())) +
        the_beat_cells_json(window) + "}";
    out.log.assign(1, log_line(LogLevel::Ok, name + ": " +
                                                 (walked ? std::string("the live preview walked one beat")
                                                         : std::string("the live preview walked nothing (it is"
                                                                       " stopped, or it stands on the last frame)")) +
                                                 "; the viewport holds the batch for scene frame " +
                                                 std::to_string(scene.frame) +
                                                 ", dirty=" + (viewport->scene_dirty() ? "1" : "0") +
                                                 ", frames=" + std::to_string(viewport->report().frames) +
                                                 ", uploads=" + std::to_string(viewport->uploads().size()) +
                                                 " - 'it has not caught up' is that value and not a timeout"));
    return out;
}

}
}
