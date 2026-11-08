#include "session/edit_data_load.h"

#include <algorithm>

namespace mmdm {
namespace session {

namespace {

//   The keys that carry no record of their own are ordered by frame alone.
template <class Key> bool the_frame_order(const Key &a, const Key &b) { return a.frame < b.frame; }

}

ModelValue model_value_of(const ModelInstance &instance, const GraphValue &graph, const ModelRecord &record) {
    const StaticValue static_half(instance.transform);
    return ModelValue(instance.identity, static_half, instance.motion, graph, record);
}

EditData from_the_scene(const Scene &scene, const ProjectDocument &project, const LoadFacts &facts) {
    std::vector<ModelValue> slots;
    slots.reserve(scene.models.size());
    int identity_cursor = 0;
    for (std::size_t i = 0; i < scene.models.size(); i++) {
        const ModelInstance &instance = scene.models[i];
        const GraphValue graph = i < facts.graphs.size() ? facts.graphs[i] : GraphValue();
        const ModelRecord record = i < project.models.size()
                                       ? ModelRecord(instance.source_path, project.models[i].reference,
                                                     project.models[i].motion_source, project.models[i].unknown)
                                       : ModelRecord(instance.source_path, std::string(), instance.motion_source,
                                                     std::vector<ProjectUnknownMember>());
        slots.push_back(model_value_of(instance, graph, record));
        identity_cursor = std::max(identity_cursor, instance.identity);
    }
    std::vector<int> order;
    order.reserve(slots.size());
    for (std::size_t i = 0; i < slots.size(); i++)
        order.push_back(static_cast<int>(i));
    const TimelineValue timeline(static_cast<FrameIndex>(project.start_frame), project.fps, facts.end_pinned,
                                 facts.pinned_end);
    const ProjectValue document(timeline, identity_cursor, project.gravity, project.objects, project.viewport,
                                project.session, project.unknown, project.transform_unknown, project.timeline_unknown,
                                project.scene_unknown);
    const CameraTrackValue camera_track(
        facts.camera_source,
        PersistentKeyMap<CameraKeyframe>::from_a_sequence(scene.camera_keyframes, the_frame_order<CameraKeyframe>));
    return EditData(PersistentVector<ModelValue>::from_a_sequence(slots), PersistentVector<int>::from_a_sequence(order),
                    camera_track, facts.profile, document);
}

}
}
