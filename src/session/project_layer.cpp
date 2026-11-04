#include "session/project_layer.h"

#include "session/timeline.h"

namespace mmdm {
namespace session {

namespace {

//  号只从这一处发：每一层出生取一个，层内每变一次再取一个 —— 换人前后、同一次调用前后比一比都一定不同，
//  而层自己不记别层的号。
long long the_next_generation() {
    static long long the_last = 0;
    return ++the_last;
}

} // namespace

void ProjectLayer::note_the_generation_moved() { session_generation_ = the_next_generation(); }

ProjectLayer::ProjectLayer(const Hosting &hosting) : session_generation_(the_next_generation()) {
    //  播放这一格住在层里，拾取会话只是它的读者：一条手势要在播放中起的时候，问的是这一格（唯一的来源）。
    gizmo_.set_the_playback_runs([this] { return playing_; });
    gizmo_.set_the_overlay_switch(hosting.overlay_switch);
    //  拾取会话那一层写控制器值时借的是那一份会话：那一次写走的是算子自己的口（口只认会话）。
    gizmo_.set_the_operator_session(hosting.the_operator_session);
}

ProjectLayer::ProjectLayer(const Hosting &hosting, std::unique_ptr<TimelineSession> timeline,
                           const GizmoSessionRequest &request)
    : ProjectLayer(hosting) {
    timeline_ = std::move(timeline);
    if (timeline_ != nullptr)
        gizmo_.adopt(*timeline_, request);
}

ProjectLayer::~ProjectLayer() = default;

}
}
