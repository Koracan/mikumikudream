#include "operators/world_key.h"

#include "core/edit_values.h"

namespace mmdm {
namespace values {

namespace {

void note_the_track(CanonicalBytes &bytes, const char *kind, const std::string &name, const Identity &keys) {
    bytes.text(std::string(kind));
    bytes.text(name);
    bytes.identity(keys);
}

}

Identity evaluation_the_world_reads(const EditData &edit, const PhysicsBoneSet &set) {
    CanonicalBytes bytes;
    for (std::size_t model = 0; model < edit.models(); model++) {
        const MotionValue *motion = edit.motion_of(model);
        if (motion == nullptr)
            continue;
        bytes.size(model);
        if (model < set.bones.size()) {
            for (const std::string &name : set.bones[model]) {
                if (const BoneTrackValue *track = bone_track_named(*motion, name))
                    note_the_track(bytes, "bone", name, track->keyframes.identity());
                if (const IkTrackValue *track = ik_track_named(*motion, name))
                    note_the_track(bytes, "ik", name, track->keyframes.identity());
            }
        }
        if (model < set.morphs.size()) {
            for (const std::string &name : set.morphs[model]) {
                if (const MorphTrackValue *track = morph_track_named(*motion, name))
                    note_the_track(bytes, "morph", name, track->keyframes.identity());
            }
        }
        if (model < set.controllers.size()) {
            for (const std::string &name : set.controllers[model]) {
                if (const ControllerTrackValue *track = controller_track_named(*motion, name))
                    note_the_track(bytes, "controller", name, track->keyframes.identity());
            }
        }
        if (model < set.bones.size() && !set.bones[model].empty()) {
            const GraphValue *graph = edit.graph_of(model);
            if (graph != nullptr && graph->present()) {
                bytes.text(std::string("graph"));
                bytes.identity(graph->identity());
            }
        }
    }
    return merkle_identity("session.world-evaluation", nullptr, 0, bytes.value());
}

}
}
