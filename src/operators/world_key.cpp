#include "operators/world_key.h"

#include "core/edit_values.h"
#include "core/external_parent.h"

namespace mmdm {
namespace values {

namespace {

void note_track(CanonicalBytes &bytes, const char *kind, const std::string &name, const Identity &keys) {
    bytes.text(std::string(kind));
    bytes.text(name);
    bytes.identity(keys);
}

}

Identity evaluation_world_reads(const EditData &edit, const PhysicsBoneSet &set) {
    CanonicalBytes bytes;
    for (std::size_t model = 0; model < edit.models(); model++) {
        const MotionValue *motion = edit.motion_of(model);
        if (motion == nullptr)
            continue;
        bytes.size(model);
        if (model < set.bones.size()) {
            for (const std::string &name : set.bones[model]) {
                if (const BoneTrackValue *track = bone_track_named(*motion, name))
                    note_track(bytes, "bone", name, track->keyframes.identity());
                if (const IkTrackValue *track = ik_track_named(*motion, name))
                    note_track(bytes, "ik", name, track->keyframes.identity());
            }
        }
        if (model < set.morphs.size()) {
            for (const std::string &name : set.morphs[model]) {
                if (const MorphTrackValue *track = morph_track_named(*motion, name))
                    note_track(bytes, "morph", name, track->keyframes.identity());
            }
        }
        if (model < set.controllers.size()) {
            for (const std::string &name : set.controllers[model]) {
                if (const ControllerTrackValue *track = controller_track_named(*motion, name))
                    note_track(bytes, "controller", name, track->keyframes.identity());
            }
        }
        //   A node of this model that hangs on a bone of another one is moved by no key of its own: where its record says
        //   it stands is where it stands, so another record is another world. The other side of the edge enters through the
        //   bone set, whose reach follows the edges into the model that carries the bone it hangs on.
        motion->external_parent_tracks().for_each([&](const ExternalParentTrackValue &track) {
            if (set.reaches(model, track.node_name))
                note_track(bytes, "external-parent", track.node_name, track.keyframes.identity());
        });
    }
    return merkle_identity("session.world-evaluation", nullptr, 0, bytes.value());
}

}
}
