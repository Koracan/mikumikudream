#include "session/edit_data_write.h"

#include "io/text_builder.h"

#include <algorithm>
#include <limits>
#include <optional>
#include <utility>

namespace mmdm {

namespace {

bool slot_of(const EditData &old, std::size_t position, std::size_t *slot, const ModelValue **model,
             std::string *problem) {
    if (position >= old.models()) {
        return io::refuse(problem, io::TextBuilder()
                                       .literal("there is no model ")
                                       .integer(static_cast<long long>(position))
                                       .literal(": this value holds ")
                                       .integer(static_cast<long long>(old.models()))
                                       .literal(" model(s)"));
    }
    *model = old.model_at(position);
    if (*model == nullptr) {
        return io::refuse(problem, io::TextBuilder()
                                       .literal("the order names no model at position ")
                                       .integer(static_cast<long long>(position)));
    }
    *slot = static_cast<std::size_t>(old.order().at(position));
    return true;
}

ModelValue model_with(const ModelValue &model, MotionValue motion) {
    return ModelValue(model.model_identity(), model.static_half(), std::move(motion), model.record());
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
        io::refuse(problem, io::TextBuilder()
                                .literal("bone '")
                                .literal(write.bone)
                                .literal("' has no key at frame ")
                                .integer(write.frame)
                                .literal(", so there is nothing to delete"));
        return old;
    }
    const MotionValue next =
        motion_with_a_bone_key_at(motion, position, write.bone, write.frame, write.key, write.has_key, removed);
    return old.with_model_at(slot, model_with(*model, next));
}

EditData write_a_morph_key(const EditData &old, const MorphKeyWrite &write, std::size_t *removed,
                           std::string *problem) {
    if (removed != nullptr)
        *removed = 0;
    std::size_t slot = 0;
    const ModelValue *model = nullptr;
    if (!slot_of(old, write.model, &slot, &model, problem))
        return old;
    const MotionValue &motion = model->motion();
    const MorphTrackValue *held = morph_track_named(motion, write.morph);
    MorphTrackValue track = held != nullptr ? *held : MorphTrackValue{};
    const bool had_key = track.keyframes.find(write.frame) != nullptr;
    if (write.has_key) {
        track.morph_name = write.morph;
        track.keyframes = track.keyframes.set(write.key);
    } else if (had_key) {
        track.keyframes = track.keyframes.erase(write.frame, removed);
    } else {
        io::refuse(problem, io::TextBuilder()
                                .literal("morph '")
                                .literal(write.morph)
                                .literal("' has no key at frame ")
                                .integer(write.frame)
                                .literal(", so there is nothing to delete"));
        return old;
    }
    return old.with_model_at(slot, model_with(*model, motion.with_morph_track(std::move(track))));
}

EditData write_an_ik_switch(const EditData &old, const IkSwitchWrite &write, std::size_t *removed,
                            std::string *problem) {
    if (removed != nullptr)
        *removed = 0;
    std::size_t slot = 0;
    const ModelValue *model = nullptr;
    if (!slot_of(old, write.model, &slot, &model, problem))
        return old;
    const MotionValue &motion = model->motion();
    const IkTrackValue *held = ik_track_named(motion, write.bone);
    IkTrackValue track = held != nullptr ? *held : IkTrackValue{};
    const bool had_key = track.keyframes.find(write.frame) != nullptr;
    if (write.has_key) {
        track.bone_name = write.bone;
        track.keyframes = track.keyframes.set(write.key);
    } else if (had_key) {
        track.keyframes = track.keyframes.erase(write.frame, removed);
    } else {
        io::refuse(problem, io::TextBuilder()
                                .literal("bone '")
                                .literal(write.bone)
                                .literal("' has no IK switch at frame ")
                                .integer(write.frame)
                                .literal(", so there is nothing to delete"));
        return old;
    }
    return old.with_model_at(slot, model_with(*model, motion.with_ik_track(std::move(track))));
}

EditData write_a_controller_key(const EditData &old, const ControllerKeyWrite &write, std::size_t *removed,
                                std::string *problem) {
    if (removed != nullptr)
        *removed = 0;
    std::size_t slot = 0;
    const ModelValue *model = nullptr;
    if (!slot_of(old, write.model, &slot, &model, problem))
        return old;
    const MotionValue &motion = model->motion();
    const ControllerTrackValue *held = controller_track_named(motion, write.name);
    const bool had_track = held != nullptr;
    if (!had_track && !write.has_track) {
        io::refuse(problem, io::TextBuilder()
                                .literal("controller '")
                                .literal(write.name)
                                .literal("' is not in this model's action and this write does not bring it"));
        return old;
    }
    ControllerTrackValue track = had_track ? *held : ControllerTrackValue{write.name, {}};
    if (write.frame >= 0) {
        const bool had_key = track.keyframes.find(write.frame) != nullptr;
        if (write.has_key) {
            track.keyframes = track.keyframes.set(write.key);
        } else if (had_key) {
            track.keyframes = track.keyframes.erase(write.frame, removed);
        } else {
            io::refuse(problem, io::TextBuilder()
                                    .literal("controller '")
                                    .literal(write.name)
                                    .literal("' has no key at frame ")
                                    .integer(write.frame)
                                    .literal(", so there is nothing to delete"));
            return old;
        }
    }
    return old.with_model_at(slot, model_with(*model, motion.with_controller_track(std::move(track))));
}

EditData drop_controller_track_named(const EditData &old, const ControllerTrackDrop &write, std::string *problem) {
    std::size_t slot = 0;
    const ModelValue *model = nullptr;
    if (!slot_of(old, write.model, &slot, &model, problem))
        return old;
    const ControllerTrackValue *held = controller_track_named(model->motion(), write.name);
    if (held == nullptr) {
        io::refuse(problem, io::TextBuilder()
                                .literal("controller '")
                                .literal(write.name)
                                .literal("' is not in this model's action, so there is no track to drop"));
        return old;
    }
    const MotionValue next = model->motion().without_controller_track(write.name);
    return old.with_model_at(slot, model_with(*model, next));
}

EditData write_motion(const EditData &old, const MotionWrite &write, std::string *problem) {
    std::size_t slot = 0;
    const ModelValue *model = nullptr;
    if (!slot_of(old, write.model, &slot, &model, problem))
        return old;
    const ModelValue landed(model->model_identity(), model->static_half(), write.motion, model->record());
    return old.with_model_at(slot, std::move(landed));
}

EditData merge_motion(const EditData &old, const MotionMergeWrite &write, std::string *problem) {
    std::size_t slot = 0;
    const ModelValue *model = nullptr;
    if (!slot_of(old, write.model, &slot, &model, problem))
        return old;
    if (const std::optional<FrameIndex> stuck = shift_pushing_a_key_out_of_range(write.motion, write.shift);
        stuck.has_value()) {
        const long long landed = static_cast<long long>(*stuck) + static_cast<long long>(write.shift);
        io::refuse(problem, io::TextBuilder()
                                .literal("at frame ")
                                .integer(write.shift)
                                .literal(" every key of this action moves by ")
                                .integer(write.shift)
                                .literal(" frames, and its key at frame ")
                                .integer(*stuck)
                                .literal(" would land at frame ")
                                .integer(landed)
                                .literal(", past the highest frame a frame number holds (")
                                .integer(std::numeric_limits<FrameIndex>::max())
                                .literal(")"));
        return old;
    }
    const MotionValue landed = motion_merged_at_shift(model->motion(), write.motion, write.shift);
    const ModelValue next(model->model_identity(), model->static_half(), landed, model->record());
    return old.with_model_at(slot, next);
}

EditData write_a_camera_key(const EditData &old, const CameraKeyWrite &write, std::size_t *removed,
                            std::string *problem) {
    if (removed != nullptr)
        *removed = 0;
    const PersistentKeyMap<CameraKeyframe> &keys = old.camera_keys();
    PersistentKeyMap<CameraKeyframe> next;
    if (write.has_key) {
        next = keys.set(write.key);
    } else {
        if (keys.find(write.frame) == nullptr) {
            io::refuse(problem, io::TextBuilder()
                                    .literal("the camera track has no key at frame ")
                                    .integer(write.frame)
                                    .literal(", so there is nothing to delete"));
            return old;
        }
        std::size_t gone = 0;
        next = keys.erase(write.frame, &gone);
        if (removed != nullptr)
            *removed = gone;
    }
    return EditData(old.model_slots(), old.order(), CameraTrackValue(old.camera_origin(), std::move(next)),
                    old.project());
}

EditData write_camera_track(const EditData &old, const CameraTrackWrite &write) {
    return EditData(old.model_slots(), old.order(), CameraTrackValue(write.origin, camera_key_map_of(write.keys)),
                    old.project());
}

EditData merge_camera_track(const EditData &old, const CameraTrackWrite &write, std::string *problem) {
    if (const std::optional<FrameIndex> stuck = shift_pushing_a_camera_key_out_of_range(write.keys, write.shift);
        stuck.has_value()) {
        const long long landed = static_cast<long long>(*stuck) + static_cast<long long>(write.shift);
        io::refuse(problem, io::TextBuilder()
                                .literal("at frame ")
                                .integer(write.shift)
                                .literal(" every camera key of this file moves by ")
                                .integer(write.shift)
                                .literal(" frames, and its key at frame ")
                                .integer(*stuck)
                                .literal(" would land at frame ")
                                .integer(landed)
                                .literal(", past the highest frame a frame number holds (")
                                .integer(std::numeric_limits<FrameIndex>::max())
                                .literal(")"));
        return old;
    }
    const PersistentKeyMap<CameraKeyframe> keys =
        camera_keys_merged_at_shift(old.camera_keys(), write.keys, write.shift);
    const SceneCameraOrigin origin = write.keys.empty() ? old.camera_origin() : write.origin;
    return EditData(old.model_slots(), old.order(), CameraTrackValue(origin, keys), old.project());
}

EditData write_project(const EditData &old, const ProjectValue &project) {
    return EditData(old.model_slots(), old.order(), CameraTrackValue(old.camera_origin(), old.camera_keys()), project);
}

namespace {

PersistentVector<int> order_with_a_slot(const PersistentVector<int> &order, std::size_t at, int slot) {
    std::vector<int> slots = order.to_a_sequence();
    slots.insert(slots.begin() + static_cast<std::ptrdiff_t>(at), slot);
    return PersistentVector<int>::from_a_sequence(slots);
}

EditData with_order(const EditData &old, PersistentVector<int> order, PersistentVector<ModelValue> slots,
                    ProjectValue project) {
    return EditData(std::move(slots), std::move(order), CameraTrackValue(old.camera_origin(), old.camera_keys()),
                    std::move(project));
}

}

EditData add_a_model(const EditData &old, const ModelAddWrite &write, std::string *problem) {
    if (write.at > old.models()) {
        io::refuse(problem, io::TextBuilder()
                                .literal("there is no position ")
                                .integer(static_cast<long long>(write.at))
                                .literal(" to put a model at: this value holds ")
                                .integer(static_cast<long long>(old.models()))
                                .literal(" model(s)"));
        return old;
    }
    const int identity = write.has_an_identity ? write.identity : old.project().identity_cursor() + 1;
    for (std::size_t i = 0; i < old.model_slots().size(); i++) {
        if (old.model_slots().at(i).model_identity() == identity) {
            io::refuse(problem, io::TextBuilder()
                                    .literal("model ")
                                    .integer(identity)
                                    .literal(" is already in this value: a number names one model for the whole ")
                                    .literal("life of a project, so it is not handed out twice"));
            return old;
        }
    }
    const ModelValue landed(identity, write.model.static_half(), write.model.motion(), write.model.record());
    const std::size_t slot = old.model_slots().size();
    const PersistentVector<ModelValue> slots = old.model_slots().push_back(landed);
    const PersistentVector<int> order = order_with_a_slot(old.order(), write.at, static_cast<int>(slot));
    const ProjectValue project(old.project().timeline(), std::max(old.project().identity_cursor(), identity),
                               old.project().gravity(), old.project().objects(), old.project().viewport(),
                               old.project().session());
    return with_order(old, order, slots, project);
}

EditData remove_a_model(const EditData &old, std::size_t at, std::string *problem) {
    if (at >= old.models()) {
        io::refuse(problem, io::TextBuilder()
                                .literal("there is no model ")
                                .integer(static_cast<long long>(at))
                                .literal(": this value holds ")
                                .integer(static_cast<long long>(old.models()))
                                .literal(" model(s)"));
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
    return with_order(old, PersistentVector<int>::from_a_sequence(order), slots, old.project());
}

EditData move_a_model(const EditData &old, std::size_t from, std::size_t to, std::string *problem) {
    if (from >= old.models() || to >= old.models()) {
        io::refuse(problem, io::TextBuilder()
                                .literal("this value holds ")
                                .integer(static_cast<long long>(old.models()))
                                .literal(" model(s), so a move from ")
                                .integer(static_cast<long long>(from))
                                .literal(" to ")
                                .integer(static_cast<long long>(to))
                                .literal(" names no two of them"));
        return old;
    }
    if (from == to)
        return old;
    std::vector<int> order = old.order().to_a_sequence();
    const int held = order[from];
    order.erase(order.begin() + static_cast<std::ptrdiff_t>(from));
    order.insert(order.begin() + static_cast<std::ptrdiff_t>(to), held);
    return with_order(old, PersistentVector<int>::from_a_sequence(order), old.model_slots(), old.project());
}

EditData restore_a_model(const EditData &old, const ModelAddWrite &write, std::string *problem) {
    ModelAddWrite landed = write;
    landed.has_an_identity = true;
    landed.identity = write.model.model_identity();
    return add_a_model(old, landed, problem);
}

EditData write_a_model_transform(const EditData &old, const ModelTransformWrite &write, std::string *problem) {
    std::size_t slot = 0;
    const ModelValue *model = nullptr;
    if (!slot_of(old, write.model, &slot, &model, problem))
        return old;
    const ModelValue landed(model->model_identity(), StaticValue(write.transform), model->motion(), model->record());
    return old.with_model_at(slot, landed);
}
}
