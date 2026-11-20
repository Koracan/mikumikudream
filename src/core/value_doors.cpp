#include "core/value_doors.h"

#include <utility>
#include <vector>

namespace mmdm {

MotionValue value_of_a_loaded_motion(const Motion &loaded) {
    std::vector<BoneTrackValue> bone_tracks;
    bone_tracks.reserve(loaded.bone_tracks.size());
    for (const BoneTrack &track : loaded.bone_tracks)
        bone_tracks.push_back(BoneTrackValue{track.bone_name, PersistentKeyMap<BoneKeyframe>::from_a_sequence(
                                                                  track.keyframes, canonical_key_order<BoneKeyframe>)});
    std::vector<MorphTrackValue> morph_tracks;
    morph_tracks.reserve(loaded.morph_tracks.size());
    for (const MorphTrack &track : loaded.morph_tracks)
        morph_tracks.push_back(MorphTrackValue{
            track.morph_name,
            PersistentKeyMap<MorphKeyframe>::from_a_sequence(track.keyframes, canonical_key_order<MorphKeyframe>)});
    std::vector<IkTrackValue> ik_tracks;
    ik_tracks.reserve(loaded.ik_tracks.size());
    for (const IkTrack &track : loaded.ik_tracks)
        ik_tracks.push_back(IkTrackValue{track.bone_name, PersistentKeyMap<IkKeyframe>::from_a_sequence(
                                                              track.keyframes, frame_key_order<IkKeyframe>)});
    std::vector<ControllerTrackValue> controller_tracks;
    controller_tracks.reserve(loaded.controller_tracks.size());
    for (const ControllerTrack &track : loaded.controller_tracks)
        controller_tracks.push_back(ControllerTrackValue{track.name, track.parent_bone, track.rest,
                                                         PersistentKeyMap<ControllerKeyframe>::from_a_sequence(
                                                             track.keyframes, frame_key_order<ControllerKeyframe>)});
    return MotionValue(loaded.target_model_name, loaded.preferred_fps, loaded.raw_model_name_field,
                       PersistentVector<BoneTrackValue>::from_a_sequence(bone_tracks),
                       PersistentVector<MorphTrackValue>::from_a_sequence(morph_tracks),
                       PersistentVector<IkTrackValue>::from_a_sequence(ik_tracks),
                       PersistentVector<ControllerTrackValue>::from_a_sequence(controller_tracks));
}

Motion motion_a_draft_writes(const MotionValue &value) {
    Motion out;
    out.target_model_name = value.target_model_name();
    out.preferred_fps = value.preferred_fps();
    out.raw_model_name_field = value.raw_model_name_field();
    out.max_frame = value.max_frame();
    value.bone_tracks().for_each([&out](const BoneTrackValue &track) {
        out.bone_tracks.push_back(BoneTrack{track.bone_name, track.keyframes.to_a_sequence()});
    });
    value.morph_tracks().for_each([&out](const MorphTrackValue &track) {
        out.morph_tracks.push_back(MorphTrack{track.morph_name, track.keyframes.to_a_sequence()});
    });
    value.ik_tracks().for_each([&out](const IkTrackValue &track) {
        out.ik_tracks.push_back(IkTrack{track.bone_name, track.keyframes.to_a_sequence()});
    });
    value.controller_tracks().for_each([&out](const ControllerTrackValue &track) {
        out.controller_tracks.push_back(
            ControllerTrack{track.name, track.parent_bone, track.rest, track.keyframes.to_a_sequence()});
    });
    return out;
}
}
