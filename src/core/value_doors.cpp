module;

#include <utility>
#include <vector>

module mmdm.model;

import mmdm.edit;
import mmdm.persistent;
import mmdm.types;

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
        controller_tracks.push_back(ControllerTrackValue{
            track.name,
            PersistentKeyMap<BoneKeyframe>::from_a_sequence(track.keyframes, frame_key_order<BoneKeyframe>)});
    std::vector<ExternalParentTrackValue> external_parent_tracks;
    external_parent_tracks.reserve(loaded.external_parent_tracks.size());
    for (const ExternalParentTrack &track : loaded.external_parent_tracks)
        external_parent_tracks.push_back(
            ExternalParentTrackValue{track.node_name, PersistentKeyMap<ExternalParentKeyframe>::from_a_sequence(
                                                          track.keyframes, frame_key_order<ExternalParentKeyframe>)});
    return MotionValue(PersistentVector<BoneTrackValue>::from_a_sequence(bone_tracks),
                       PersistentVector<MorphTrackValue>::from_a_sequence(morph_tracks),
                       PersistentVector<IkTrackValue>::from_a_sequence(ik_tracks),
                       PersistentVector<ControllerTrackValue>::from_a_sequence(controller_tracks),
                       PersistentVector<ExternalParentTrackValue>::from_a_sequence(external_parent_tracks));
}

Motion motion_a_draft_writes(const MotionValue &value) {
    Motion out;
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
        out.controller_tracks.push_back(ControllerTrack{track.name, track.keyframes.to_a_sequence()});
    });
    value.external_parent_tracks().for_each([&out](const ExternalParentTrackValue &track) {
        out.external_parent_tracks.push_back(ExternalParentTrack{track.node_name, track.keyframes.to_a_sequence()});
    });
    return out;
}
}
