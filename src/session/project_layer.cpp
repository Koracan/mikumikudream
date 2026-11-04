#include "session/project_layer.h"

#include "session/timeline.h"

namespace mmdm {
namespace session {

ProjectLayer::ProjectLayer() = default;

ProjectLayer::ProjectLayer(std::unique_ptr<TimelineSession> timeline) : timeline_(std::move(timeline)) {}

ProjectLayer::~ProjectLayer() = default;

}
}
