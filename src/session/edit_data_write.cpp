#include "session/edit_data_write.h"

#include <algorithm>
#include <limits>
#include <optional>
#include <utility>

namespace mmdm {

namespace {

bool refuse(std::string *problem, const std::string &text) {
    if (problem != nullptr)
        *problem = text;
    return false;
}

bool slot_of(const EditData &old, std::size_t position, std::size_t *slot, const ModelValue **model,
             std::string *problem) {
    if (position >= old.models()) {
        refuse(problem, "there is no model " + std::to_string(position) + ": this value holds " +
                            std::to_string(old.models()) + " model(s)");
        return false;
    }
    *model = old.model_at(position);
    if (*model == nullptr) {
        refuse(problem, "the order names no model at position " + std::to_string(position));
        return false;
    }
    *slot = static_cast<std::size_t>(old.order().at(position));
    return true;
}

template <class Track, class Matches> std::size_t track(const PersistentVector<Track> &tracks, Matches matches) {
    for (std::size_t i = 0; i < tracks.size(); i++) {
        if (matches(tracks.at(i)))
            return i;
    }
    return tracks.size();
}

MotionValue motion_with(const MotionValue &motion, PersistentVector<BoneTrackValue> bone_tracks,
                        PersistentVector<MorphTrackValue> morph_tracks, PersistentVector<IkTrackValue> ik_tracks,
                        PersistentVector<ControllerTrackValue> controller_tracks) {
    return MotionValue(std::move(bone_tracks), std::move(morph_tracks), std::move(ik_tracks),
                       std::move(controller_tracks));
}

MotionValue motion_with_morphs(const MotionValue &motion, PersistentVector<MorphTrackValue> morph_tracks) {
    return motion_with(motion, motion.bone_tracks(), std::move(morph_tracks), motion.ik_tracks(),
                       motion.controller_tracks());
}

MotionValue motion_with_ik(const MotionValue &motion, PersistentVector<IkTrackValue> ik_tracks) {
    return motion_with(motion, motion.bone_tracks(), motion.morph_tracks(), std::move(ik_tracks),
                       motion.controller_tracks());
}

MotionValue motion_with_controllers(const MotionValue &motion,
                                    PersistentVector<ControllerTrackValue> controller_tracks) {
    return motion_with(motion, motion.bone_tracks(), motion.morph_tracks(), motion.ik_tracks(),
                       std::move(controller_tracks));
}

ModelValue model_with(const ModelValue &model, MotionValue motion) {
    return ModelValue(model.model_identity(), model.static_half(), std::move(motion), model.graph(), model.record());
}

}

EditData write_a_bone_key(const EditData &old, const BoneKeyWrite &write, std::size_t *removed, std::string *problem) {
    if (removed != nullptr)
        *removed = 0;
    std::size_t slot = 0;
    const ModelValue *model = nullptr;
    if (!slot_of(old, write.model, &slot, &model, problem))
        return old;
    const MotionValue &motion = model->motion();
    const std::size_t position = write.track != kNoSuchTrack ? write.track : bone_track_position(motion, write.bone);
    if (!write.has_key && (position >= motion.bone_tracks().size() ||
                           motion.bone_tracks().at(position).keyframes.find(write.frame) == nullptr)) {
        refuse(problem, "bone '" + write.bone + "' has no key at frame " + std::to_string(write.frame) +
                            ", so there is nothing to delete");
        return old;
    }
    const MotionValue next =
        motion_with_a_bone_key_at(motion, position, write.bone, write.frame, write.key, write.has_key, removed);
    return old.with_the_model_at(slot, model_with(*model, next));
}

EditData write_a_morph_key(const EditData &old, const MorphKeyWrite &write, std::size_t *removed,
                           std::string *problem) {
    if (removed != nullptr)
        *removed = 0;
    std::size_t slot = 0;
    const ModelValue *model = nullptr;
    if (!slot_of(old, write.model, &slot, &model, problem))
        return old;
    const PersistentVector<MorphTrackValue> &tracks = model->motion().morph_tracks();
    const std::size_t track_index =
        track(tracks, [&](const MorphTrackValue &track) { return track.morph_name == write.morph; });
    MorphTrackValue track = track_index < tracks.size() ? tracks.at(track_index) : MorphTrackValue{};
    const bool track_created = track_index >= tracks.size();
    const bool had_key = track.keyframes.find(write.frame) != nullptr;
    if (write.has_key) {
        track.morph_name = write.morph;
        track.keyframes = track.keyframes.set(write.frame, write.key);
    } else if (had_key) {
        track.keyframes = track.keyframes.erase(write.frame, removed);
    } else {
        refuse(problem, "morph '" + write.morph + "' has no key at frame " + std::to_string(write.frame) +
                            ", so there is nothing to delete");
        return old;
    }
    const PersistentVector<MorphTrackValue> new_tracks =
        track_created ? tracks.push_back(track) : tracks.set(track_index, track);
    return old.with_the_model_at(slot, model_with(*model, motion_with_morphs(model->motion(), new_tracks)));
}

EditData write_an_ik_switch(const EditData &old, const IkSwitchWrite &write, std::size_t *removed,
                            std::string *problem) {
    if (removed != nullptr)
        *removed = 0;
    std::size_t slot = 0;
    const ModelValue *model = nullptr;
    if (!slot_of(old, write.model, &slot, &model, problem))
        return old;
    const PersistentVector<IkTrackValue> &tracks = model->motion().ik_tracks();
    const std::size_t track_index =
        track(tracks, [&](const IkTrackValue &track) { return track.bone_name == write.bone; });
    IkTrackValue track = track_index < tracks.size() ? tracks.at(track_index) : IkTrackValue{};
    const bool track_created = track_index >= tracks.size();
    const bool had_key = track.keyframes.find(write.frame) != nullptr;
    if (write.has_key) {
        track.bone_name = write.bone;
        track.keyframes = track.keyframes.set(write.frame, write.key);
    } else if (had_key) {
        track.keyframes = track.keyframes.erase(write.frame, removed);
    } else {
        refuse(problem, "bone '" + write.bone + "' has no IK switch at frame " + std::to_string(write.frame) +
                            ", so there is nothing to delete");
        return old;
    }
    const PersistentVector<IkTrackValue> new_tracks =
        track_created ? tracks.push_back(track) : tracks.set(track_index, track);
    return old.with_the_model_at(slot, model_with(*model, motion_with_ik(model->motion(), new_tracks)));
}

EditData write_a_controller_key(const EditData &old, const ControllerKeyWrite &write, std::size_t *removed,
                                std::string *problem) {
    if (removed != nullptr)
        *removed = 0;
    std::size_t slot = 0;
    const ModelValue *model = nullptr;
    if (!slot_of(old, write.model, &slot, &model, problem))
        return old;
    const PersistentVector<ControllerTrackValue> &tracks = model->motion().controller_tracks();
    const std::size_t track_index =
        track(tracks, [&](const ControllerTrackValue &track) { return track.name == write.name; });
    const bool had_track = track_index < tracks.size();
    if (!had_track && !write.has_track) {
        refuse(problem,
               "controller '" + write.name + "' is not in this model's action and this write does not bring it");
        return old;
    }
    ControllerTrackValue track =
        had_track ? tracks.at(track_index) : ControllerTrackValue{write.name, write.parent_bone, write.rest, {}};
    if (write.frame >= 0) {
        const bool had_key = track.keyframes.find(write.frame) != nullptr;
        if (write.has_key) {
            track.keyframes = track.keyframes.set(write.frame, write.key);
        } else if (had_key) {
            track.keyframes = track.keyframes.erase(write.frame, removed);
        } else {
            refuse(problem, "controller '" + write.name + "' has no key at frame " + std::to_string(write.frame) +
                                ", so there is nothing to delete");
            return old;
        }
    }
    if (!had_track) {
        track.parent_bone = write.parent_bone;
        track.rest = write.rest;
    }
    const PersistentVector<ControllerTrackValue> new_tracks =
        had_track ? tracks.set(track_index, track) : tracks.push_back(track);
    return old.with_the_model_at(slot, model_with(*model, motion_with_controllers(model->motion(), new_tracks)));
}

EditData drop_the_controller_track_named(const EditData &old, const ControllerTrackDrop &write, std::string *problem) {
    std::size_t slot = 0;
    const ModelValue *model = nullptr;
    if (!slot_of(old, write.model, &slot, &model, problem))
        return old;
    const ControllerTrackValue *held = controller_track_named(model->motion(), write.name);
    if (held == nullptr) {
        refuse(problem, "controller '" + write.name + "' is not in this model's action, so there is no track to drop");
        return old;
    }
    const MotionValue next = motion_without_the_controller_track_named(model->motion(), write.name);
    return old.with_the_model_at(slot, model_with(*model, next));
}

EditData write_the_motion(const EditData &old, const MotionWrite &write, std::string *problem) {
    std::size_t slot = 0;
    const ModelValue *model = nullptr;
    if (!slot_of(old, write.model, &slot, &model, problem))
        return old;
    const ModelValue landed(model->model_identity(), model->static_half(), write.motion, model->graph(),
                            model->record());
    return old.with_the_model_at(slot, std::move(landed));
}

EditData merge_the_motion(const EditData &old, const MotionMergeWrite &write, std::string *problem) {
    std::size_t slot = 0;
    const ModelValue *model = nullptr;
    if (!slot_of(old, write.model, &slot, &model, problem))
        return old;
    if (const std::optional<FrameIndex> stuck = the_shift_pushing_a_key_out_of_range(write.motion, write.shift);
        stuck.has_value()) {
        const long long landed = static_cast<long long>(*stuck) + static_cast<long long>(write.shift);
        refuse(problem, "at frame " + std::to_string(write.shift) + " every key of this action moves by " +
                            std::to_string(write.shift) + " frames, and its key at frame " + std::to_string(*stuck) +
                            " would land at frame " + std::to_string(landed) +
                            ", past the highest frame a frame number holds (" +
                            std::to_string(std::numeric_limits<FrameIndex>::max()) + ")");
        return old;
    }
    const MotionValue landed = motion_merged_at_the_shift(model->motion(), write.motion, write.shift);
    const ModelValue next(model->model_identity(), model->static_half(), landed, model->graph(), model->record());
    return old.with_the_model_at(slot, next);
}

EditData write_the_graph(const EditData &old, const GraphWrite &write, std::string *problem) {
    std::size_t slot = 0;
    const ModelValue *model = nullptr;
    if (!slot_of(old, write.model, &slot, &model, problem))
        return old;
    const GraphValue before = model->graph();
    const GraphValue after = write.present ? GraphValue(write.text, write.source, write.origin) : GraphValue();
    const ModelValue landed(model->model_identity(), model->static_half(), model->motion(), after, model->record());
    return old.with_the_model_at(slot, std::move(landed));
}

EditData write_a_camera_key(const EditData &old, const CameraKeyWrite &write, std::size_t *removed,
                            std::string *problem) {
    if (removed != nullptr)
        *removed = 0;
    const PersistentKeyMap<CameraKeyframe> &keys = old.camera_keys();
    PersistentKeyMap<CameraKeyframe> next;
    if (write.has_key) {
        next = keys.set(write.frame, write.key);
    } else {
        if (keys.find(write.frame) == nullptr) {
            refuse(problem, "the camera track has no key at frame " + std::to_string(write.frame) +
                                ", so there is nothing to delete");
            return old;
        }
        std::size_t gone = 0;
        next = keys.erase(write.frame, &gone);
        if (removed != nullptr)
            *removed = gone;
    }
    return EditData(old.model_slots(), old.order(), CameraTrackValue(old.camera_source(), std::move(next)),
                    old.project());
}

EditData write_the_camera_track(const EditData &old, const CameraTrackWrite &write) {
    return EditData(old.model_slots(), old.order(), CameraTrackValue(write.source, camera_key_map_of(write.keys)),
                    old.project());
}

EditData merge_the_camera_track(const EditData &old, const CameraTrackWrite &write, std::string *problem) {
    if (const std::optional<FrameIndex> stuck = the_shift_pushing_a_camera_key_out_of_range(write.keys, write.shift);
        stuck.has_value()) {
        const long long landed = static_cast<long long>(*stuck) + static_cast<long long>(write.shift);
        refuse(problem, "at frame " + std::to_string(write.shift) + " every camera key of this file moves by " +
                            std::to_string(write.shift) + " frames, and its key at frame " + std::to_string(*stuck) +
                            " would land at frame " + std::to_string(landed) +
                            ", past the highest frame a frame number holds (" +
                            std::to_string(std::numeric_limits<FrameIndex>::max()) + ")");
        return old;
    }
    const PersistentKeyMap<CameraKeyframe> keys =
        camera_keys_merged_at_the_shift(old.camera_keys(), write.keys, write.shift);
    const std::string source = write.keys.empty() ? old.camera_source() : write.source;
    return EditData(old.model_slots(), old.order(), CameraTrackValue(source, keys), old.project());
}

EditData write_the_project(const EditData &old, const ProjectValue &project) {
    return EditData(old.model_slots(), old.order(), CameraTrackValue(old.camera_source(), old.camera_keys()), project);
}

namespace {

PersistentVector<int> order_with_a_slot(const PersistentVector<int> &order, std::size_t at, int slot) {
    std::vector<int> slots = order.to_a_sequence();
    slots.insert(slots.begin() + static_cast<std::ptrdiff_t>(at), slot);
    return PersistentVector<int>::from_a_sequence(slots);
}

EditData with_the_order(const EditData &old, PersistentVector<int> order, PersistentVector<ModelValue> slots,
                        ProjectValue project) {
    return EditData(std::move(slots), std::move(order), CameraTrackValue(old.camera_source(), old.camera_keys()),
                    std::move(project));
}

}

EditData add_a_model(const EditData &old, const ModelAddWrite &write, std::string *problem) {
    if (write.at > old.models()) {
        refuse(problem, "there is no position " + std::to_string(write.at) + " to put a model at: this value holds " +
                            std::to_string(old.models()) + " model(s)");
        return old;
    }
    const int identity = write.has_an_identity ? write.identity : old.project().identity_cursor() + 1;
    for (std::size_t i = 0; i < old.model_slots().size(); i++) {
        if (old.model_slots().at(i).model_identity() == identity) {
            refuse(problem, "model " + std::to_string(identity) +
                                " is already in this value: a number names one "
                                "model for the whole life of a project, so it is not handed out twice");
            return old;
        }
    }
    const ModelValue landed(identity, write.model.static_half(), write.model.motion(), write.model.graph(),
                            write.model.record());
    const std::size_t slot = old.model_slots().size();
    const PersistentVector<ModelValue> slots = old.model_slots().push_back(landed);
    const PersistentVector<int> order = order_with_a_slot(old.order(), write.at, static_cast<int>(slot));
    const ProjectValue project(old.project().timeline(), std::max(old.project().identity_cursor(), identity),
                               old.project().gravity(), old.project().objects(), old.project().viewport(),
                               old.project().session(), old.project().unknown(), old.project().transform_unknown(),
                               old.project().timeline_unknown(), old.project().scene_unknown());
    return with_the_order(old, order, slots, project);
}

EditData remove_a_model(const EditData &old, std::size_t at, std::string *problem) {
    if (at >= old.models()) {
        refuse(problem, "there is no model " + std::to_string(at) + ": this value holds " +
                            std::to_string(old.models()) + " model(s)");
        return old;
    }
    const int slot = old.order().at(at);
    std::vector<int> order = old.order().to_a_sequence();
    order.erase(order.begin() + static_cast<std::ptrdiff_t>(at));
    for (int &entry : order) {
        if (entry > slot)
            entry--;
    }
    const PersistentVector<ModelValue> slots = old.model_slots().erase(static_cast<std::size_t>(slot));
    return with_the_order(old, PersistentVector<int>::from_a_sequence(order), slots, old.project());
}

EditData move_a_model(const EditData &old, std::size_t from, std::size_t to, std::string *problem) {
    if (from >= old.models() || to >= old.models()) {
        refuse(problem, "this value holds " + std::to_string(old.models()) + " model(s), so a move from " +
                            std::to_string(from) + " to " + std::to_string(to) + " names no two of them");
        return old;
    }
    if (from == to)
        return old;
    std::vector<int> order = old.order().to_a_sequence();
    const int held = order[from];
    order.erase(order.begin() + static_cast<std::ptrdiff_t>(from));
    order.insert(order.begin() + static_cast<std::ptrdiff_t>(to), held);
    return with_the_order(old, PersistentVector<int>::from_a_sequence(order), old.model_slots(), old.project());
}

EditData restore_a_model(const EditData &old, const ModelAddWrite &write, std::string *problem) {
    ModelAddWrite landed = write;
    landed.has_an_identity = true;
    landed.identity = write.model.model_identity();
    return add_a_model(old, landed, problem);
}
}
