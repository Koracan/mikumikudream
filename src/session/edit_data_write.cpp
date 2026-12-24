module;

#include <algorithm>
#include <limits>
#include <optional>
#include <utility>
#include "core/project_value.h"
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>
#include "core/pose_set.h"
#include "io/pmx_reader.h"
#include <memory>
#include "core/evaluation_model_sources.h"
#include "core/physics_model_sources.h"
#include <type_traits>
#include "io/data_sink.h"
#include <string_view>
#include <chrono>
#include "core/display_options.h"
#include "core/gesture_override.h"
#include "core/editor_camera.h"
#include <unordered_map>
#include <tuple>

module mmdm.session;

import mmdm.cpu_render;
import mmdm.edit;
import mmdm.gizmo;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.persistent;
import mmdm.text;
import mmdm.types;

namespace mmdm {

namespace {

bool slot_of(const EditData &old, std::size_t position, std::size_t *slot, const Model **model, std::string *problem) {
    if (position >= old.models()) {
        return refuse(problem, TextBuilder()
                                   .literal("there is no model ")
                                   .integer(static_cast<long long>(position))
                                   .literal(": this value holds ")
                                   .integer(static_cast<long long>(old.models()))
                                   .literal(" model(s)"));
    }
    *model = old.model_at(position);
    if (*model == nullptr) {
        return refuse(
            problem,
            TextBuilder().literal("the order names no model at position ").integer(static_cast<long long>(position)));
    }
    *slot = static_cast<std::size_t>(old.order().at(position));
    return true;
}

Model model_with(const Model &model, MotionValue motion) {
    return Model(model.model_identity(), std::move(motion), model.record());
}

}

EditData write_a_bone_key(const EditData &old, const BoneKeyWrite &write, std::size_t *removed, std::string *problem) {
    if (removed != nullptr)
        *removed = 0;
    std::size_t slot = 0;
    const Model *model = nullptr;
    if (!slot_of(old, write.model, &slot, &model, problem))
        return old;
    const MotionValue &motion = model->motion();
    const std::size_t position = write.track != kNoSuchTrack ? write.track : bone_track_position(motion, write.bone);
    if (!write.has_key && (position >= motion.bone_tracks().size() ||
                           motion.bone_tracks().at(position).keyframes.find(write.frame) == nullptr)) {
        refuse(problem, TextBuilder()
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
    const Model *model = nullptr;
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
        refuse(problem, TextBuilder()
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
    const Model *model = nullptr;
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
        refuse(problem, TextBuilder()
                            .literal("bone '")
                            .literal(write.bone)
                            .literal("' has no IK switch at frame ")
                            .integer(write.frame)
                            .literal(", so there is nothing to delete"));
        return old;
    }
    return old.with_model_at(slot, model_with(*model, motion.with_ik_track(std::move(track))));
}

namespace {

EditData a_refused_binding(EditData old, std::string *problem, const TextBuilder &why) {
    refuse(problem, why);
    return old;
}

//   That node's records as the value already carries them, or an empty track a record is about to land in.
ExternalParentTrackValue binding_track_of(const Model &model, const std::string &node) {
    if (const ExternalParentTrackValue *held = external_parent_track_named(model.motion(), node))
        return *held;
    return ExternalParentTrackValue{std::string(), {}};
}

//   That track with this frame's record set: the target the call names, or no target at all for the record that ends a
//   binding here.
EditData a_binding_landed(const EditData &old, std::size_t slot, const Model &model, ExternalParentTrackValue track,
                          const ExternalParentWrite &write) {
    track.node_name = write.node;
    ExternalParentKeyframe record;
    record.frame = write.frame;
    if (write.has_a_target) {
        record.target_model = write.target_model;
        record.target_bone = write.target_bone;
    }
    track.keyframes = track.keyframes.set(record);
    const MotionValue next = model.motion().with_external_parent_track(std::move(track));
    return old.with_model_at(slot, Model(model.model_identity(), next, model.record()));
}

}

EditData write_an_external_parent(const EditData &old, const ExternalParentWrite &write, std::string *problem) {
    std::size_t slot = 0;
    const Model *model = nullptr;
    if (!slot_of(old, write.model, &slot, &model, problem))
        return old;
    const int own = model->model_identity();
    //   The two nodes a cell is not written by are refused by the cell's own writer, and a name that is nothing at all can
    //   carry no record either.
    switch (write.writer) {
    case NodeLocalWriter::Missing:
        return a_refused_binding(old, problem,
                                 TextBuilder()
                                     .literal("'")
                                     .literal(write.node)
                                     .literal("' is neither a bone of model #")
                                     .integer(own)
                                     .literal(" nor a controller its chain plan names, so a record cannot be "
                                              "indexed by it"));
    case NodeLocalWriter::AnIkChain:
        return a_refused_binding(old, problem,
                                 TextBuilder()
                                     .literal("'")
                                     .literal(write.node)
                                     .literal("' is a bone an IK chain of its model solves, and a solve writes that "
                                              "bone's rotation: a binding here would be a second writer of one cell"));
    case NodeLocalWriter::ThePhysicsWriteBack:
        return a_refused_binding(old, problem,
                                 TextBuilder()
                                     .literal("'")
                                     .literal(write.node)
                                     .literal("' is a physics bone, and the world's write-back writes its local: a "
                                              "binding here would be a second writer of one cell"));
    case NodeLocalWriter::TheNodeItself:
    case NodeLocalWriter::ItsControllerTrack:
        break;
    }
    //   The record taken out whole: the frame it names carries one, and the record before it holds again from there. A
    //   call that names both a deletion and a target is refused, because the two writes say opposite things.
    if (write.delete_the_record) {
        if (write.has_a_target)
            return a_refused_binding(
                old, problem,
                TextBuilder().literal("this call takes the frame's record out (delete) and names a target "
                                      "as well: a record is written or taken away, not both"));
        ExternalParentTrackValue track = binding_track_of(*model, write.node);
        const std::size_t carried = track.keyframes.count_at(write.frame);
        if (carried == 0)
            return a_refused_binding(old, problem,
                                     TextBuilder()
                                         .literal("'")
                                         .literal(write.node)
                                         .literal("' carries no record at frame ")
                                         .integer(write.frame)
                                         .literal(" (that track carries ")
                                         .integer(static_cast<long long>(track.keyframes.size()))
                                         .literal(" record(s)), so there is nothing to delete"));
        track.keyframes = track.keyframes.erase(write.frame);
        const MotionValue next = model->motion().with_external_parent_track(std::move(track));
        return old.with_model_at(slot, Model(model->model_identity(), next, model->record()));
    }
    if (!write.has_a_target)
        return a_binding_landed(old, slot, *model, binding_track_of(*model, write.node), write);
    if (write.target_model <= 0 || write.target_bone.empty())
        return a_refused_binding(old, problem,
                                 TextBuilder()
                                     .literal("a record names both a model and a bone or neither: this call named ")
                                     .literal(write.target_model > 0 ? "the model only" : "the bone only")
                                     .literal(", so it names no target to hang on"));
    if (write.target_model == own) {
        if (write.target_bone == write.node)
            return a_refused_binding(old, problem,
                                     TextBuilder()
                                         .literal("the target is the node itself (#")
                                         .integer(own)
                                         .literal(" '")
                                         .literal(write.node)
                                         .literal("'): a node cannot hang on itself"));
    }
    switch (write.target) {
    case ExternalParentTarget::NoSuchModel:
        return a_refused_binding(old, problem,
                                 TextBuilder()
                                     .literal("no model of this scene carries the identity #")
                                     .integer(write.target_model)
                                     .literal(", so the record would name a target nothing answers"));
    case ExternalParentTarget::NoSuchBone:
        return a_refused_binding(old, problem,
                                 TextBuilder()
                                     .literal("model #")
                                     .integer(write.target_model)
                                     .literal(" carries no bone named '")
                                     .literal(write.target_bone)
                                     .literal("', so the record would name a target nothing answers"));
    case ExternalParentTarget::Unreadable:
        return a_refused_binding(old, problem,
                                 TextBuilder()
                                     .literal("model #")
                                     .integer(write.target_model)
                                     .literal(" names no file this session parsed, so no bone of it can be answered"));
    case ExternalParentTarget::Stands:
        break;
    }
    if (write.closes_a_ring)
        return a_refused_binding(old, problem,
                                 TextBuilder()
                                     .literal("binding '")
                                     .literal(write.node)
                                     .literal("' (#")
                                     .integer(own)
                                     .literal(") to '")
                                     .literal(write.target_bone)
                                     .literal("' (#")
                                     .integer(write.target_model)
                                     .literal(") at frame ")
                                     .integer(write.frame)
                                     .literal(" would close a ring: that target already stands on this node this "
                                              "frame through the parents, appends, bindings and IK chains of the "
                                              "scene, so each side would read the other"));
    return a_binding_landed(old, slot, *model, binding_track_of(*model, write.node), write);
}

EditData write_a_controller_key(const EditData &old, const ControllerKeyWrite &write, std::size_t *removed,
                                std::string *problem) {
    if (removed != nullptr)
        *removed = 0;
    std::size_t slot = 0;
    const Model *model = nullptr;
    if (!slot_of(old, write.model, &slot, &model, problem))
        return old;
    const MotionValue &motion = model->motion();
    const ControllerTrackValue *held = controller_track_named(motion, write.name);
    const bool had_track = held != nullptr;
    if (!had_track && !write.has_track) {
        refuse(problem, TextBuilder()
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
            refuse(problem, TextBuilder()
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

EditData delete_keys_of_a_track(const EditData &old, const TrackKeysDelete &write, std::string *problem) {
    std::size_t slot = 0;
    const Model *model = nullptr;
    if (!slot_of(old, write.model, &slot, &model, problem))
        return old;
    const MotionValue &motion = model->motion();
    const auto no_such_track = [&](const char *subject) {
        refuse(problem, TextBuilder()
                            .literal(subject)
                            .literal(" '")
                            .literal(write.name)
                            .literal("' carries no key in this model's action, so there is nothing to delete"));
        return old;
    };
    MotionValue next = motion;
    switch (write.track) {
    case TrackKeys::Bone:
        if (bone_track_named(motion, write.name) == nullptr)
            return no_such_track("bone");
        next = motion.with_bone_keys_erased(write.name, write.frames);
        break;
    case TrackKeys::Morph:
        if (morph_track_named(motion, write.name) == nullptr)
            return no_such_track("morph");
        next = motion.with_morph_keys_erased(write.name, write.frames);
        break;
    case TrackKeys::Controller:
        if (controller_track_named(motion, write.name) == nullptr)
            return no_such_track("controller");
        next = motion.with_controller_keys_erased(write.name, write.frames);
        break;
    }
    return old.with_model_at(slot, model_with(*model, std::move(next)));
}

EditData drop_controller_track_named(const EditData &old, const ControllerTrackDrop &write, std::string *problem) {
    std::size_t slot = 0;
    const Model *model = nullptr;
    if (!slot_of(old, write.model, &slot, &model, problem))
        return old;
    const ControllerTrackValue *held = controller_track_named(model->motion(), write.name);
    if (held == nullptr) {
        refuse(problem, TextBuilder()
                            .literal("controller '")
                            .literal(write.name)
                            .literal("' is not in this model's action, so there is no track to drop"));
        return old;
    }
    const MotionValue next = model->motion().without_controller_track(write.name);
    return old.with_model_at(slot, model_with(*model, next));
}

//   Keys come from a file and a binding is an edge an author drew, which no file carries: an action that replaces the
//   one a model holds, and an action folded into it, both leave the fifth track where it stands.
EditData write_motion(const EditData &old, const MotionWrite &write, std::string *problem) {
    std::size_t slot = 0;
    const Model *model = nullptr;
    if (!slot_of(old, write.model, &slot, &model, problem))
        return old;
    const Model landed(model->model_identity(), write.motion.with_bindings_of(model->motion()), model->record());
    return old.with_model_at(slot, std::move(landed));
}

EditData merge_motion(const EditData &old, const MotionMergeWrite &write, std::string *problem) {
    std::size_t slot = 0;
    const Model *model = nullptr;
    if (!slot_of(old, write.model, &slot, &model, problem))
        return old;
    if (const std::optional<FrameIndex> stuck = shift_pushing_a_key_out_of_range(write.motion, write.shift);
        stuck.has_value()) {
        const long long landed = static_cast<long long>(*stuck) + static_cast<long long>(write.shift);
        refuse(problem, TextBuilder()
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
    const Model next(model->model_identity(), landed, model->record());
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
            refuse(problem, TextBuilder()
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
    return EditData(old.model_slots(), old.order(), std::move(next), old.project());
}

EditData write_camera_track(const EditData &old, const CameraTrackWrite &write) {
    return EditData(old.model_slots(), old.order(), camera_key_map_of(write.keys), old.project());
}

EditData merge_camera_track(const EditData &old, const CameraTrackWrite &write, std::string *problem) {
    if (const std::optional<FrameIndex> stuck = shift_pushing_a_camera_key_out_of_range(write.keys, write.shift);
        stuck.has_value()) {
        const long long landed = static_cast<long long>(*stuck) + static_cast<long long>(write.shift);
        refuse(problem, TextBuilder()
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
    return EditData(old.model_slots(), old.order(),
                    camera_keys_merged_at_shift(old.camera_keys(), write.keys, write.shift), old.project());
}

EditData write_project(const EditData &old, const ProjectValue &project) {
    return EditData(old.model_slots(), old.order(), old.camera_keys(), project);
}

namespace {

PersistentVector<int> order_with_a_slot(const PersistentVector<int> &order, std::size_t at, int slot) {
    std::vector<int> slots = order.to_a_sequence();
    slots.insert(slots.begin() + static_cast<std::ptrdiff_t>(at), slot);
    return PersistentVector<int>::from_a_sequence(slots);
}

EditData with_order(const EditData &old, PersistentVector<int> order, PersistentVector<Model> slots,
                    ProjectValue project) {
    return EditData(std::move(slots), std::move(order), old.camera_keys(), std::move(project));
}

}

EditData add_a_model(const EditData &old, const ModelAddWrite &write, std::string *problem) {
    if (write.at > old.models()) {
        refuse(problem, TextBuilder()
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
            refuse(problem, TextBuilder()
                                .literal("model ")
                                .integer(identity)
                                .literal(" is already in this value: a number names one model for the whole ")
                                .literal("life of a project, so it is not handed out twice"));
            return old;
        }
    }
    const Model landed(identity, write.model.motion(), write.model.record());
    const std::size_t slot = old.model_slots().size();
    const PersistentVector<Model> slots = old.model_slots().push_back(landed);
    const PersistentVector<int> order = order_with_a_slot(old.order(), write.at, static_cast<int>(slot));
    const ProjectValue project(old.project().timeline(), std::max(old.project().identity_cursor(), identity),
                               old.project().gravity(), old.project().preroll(), old.project().objects(),
                               old.project().viewport(), old.project().session());
    return with_order(old, order, slots, project);
}

EditData remove_a_model(const EditData &old, std::size_t at, std::string *problem) {
    if (at >= old.models()) {
        refuse(problem, TextBuilder()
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
    const PersistentVector<Model> slots = old.model_slots().erase(static_cast<std::size_t>(slot));
    return with_order(old, PersistentVector<int>::from_a_sequence(order), slots, old.project());
}

EditData move_a_model(const EditData &old, std::size_t from, std::size_t to, std::string *problem) {
    if (from >= old.models() || to >= old.models()) {
        refuse(problem, TextBuilder()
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

}
