#include "core/edit_data_write.h"

#include <algorithm>
#include <utility>

namespace mmdm {

namespace {

bool refuse(std::string *problem, const std::string &text) {
    if (problem != nullptr)
        *problem = text;
    return false;
}

bool the_slot_of(const EditData &old, std::size_t position, std::size_t *slot, const ModelValue **model,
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

EditData with_a_model(const EditData &old, std::size_t slot, ModelValue model) {
    return EditData(old.model_slots().set(slot, model), old.order(),
                    CameraTrackValue(old.camera_source(), old.camera_keys()), old.profile(), old.project());
}

template <class Track, class Matches> std::size_t the_track(const PersistentVector<Track> &tracks, Matches matches) {
    for (std::size_t i = 0; i < tracks.size(); i++) {
        if (matches(tracks.at(i)))
            return i;
    }
    return tracks.size();
}

MotionValue the_motion_with(const MotionValue &motion, PersistentVector<BoneTrackValue> bone_tracks,
                            PersistentVector<MorphTrackValue> morph_tracks, PersistentVector<IkTrackValue> ik_tracks,
                            PersistentVector<ControllerTrackValue> controller_tracks) {
    return MotionValue(motion.target_model_name(), motion.preferred_fps(), motion.raw_model_name_field(),
                       std::move(bone_tracks), std::move(morph_tracks), std::move(ik_tracks),
                       std::move(controller_tracks));
}

MotionValue the_motion_with_morphs(const MotionValue &motion, PersistentVector<MorphTrackValue> morph_tracks) {
    return the_motion_with(motion, motion.bone_tracks(), std::move(morph_tracks), motion.ik_tracks(),
                           motion.controller_tracks());
}

MotionValue the_motion_with_ik(const MotionValue &motion, PersistentVector<IkTrackValue> ik_tracks) {
    return the_motion_with(motion, motion.bone_tracks(), motion.morph_tracks(), std::move(ik_tracks),
                           motion.controller_tracks());
}

MotionValue the_motion_with_controllers(const MotionValue &motion,
                                        PersistentVector<ControllerTrackValue> controller_tracks) {
    return the_motion_with(motion, motion.bone_tracks(), motion.morph_tracks(), motion.ik_tracks(),
                           std::move(controller_tracks));
}

ModelValue the_model_with(const ModelValue &model, MotionValue motion) {
    return ModelValue(model.model_identity(), model.static_half(), std::move(motion), model.graph(), model.record());
}

}

EditData write_a_bone_key(const EditData &old, const BoneKeyWrite &write, EditDelta *out, std::size_t *removed,
                          std::string *problem) {
    if (removed != nullptr)
        *removed = 0;
    std::size_t slot = 0;
    const ModelValue *model = nullptr;
    if (!the_slot_of(old, write.model, &slot, &model, problem))
        return old;
    const MotionValue &motion = model->motion();
    const BoneTrackValue *held_track = the_bone_track_named(motion, write.bone);
    const bool track_created = held_track == nullptr;
    const BoneKeyframe *held = held_track != nullptr ? held_track->keyframes.find(write.frame) : nullptr;
    const bool had_key = held != nullptr;
    BoneKeyframe before;
    if (had_key)
        before = *held;
    if (!write.has_key && !had_key) {
        refuse(problem, "bone '" + write.bone + "' has no key at frame " + std::to_string(write.frame) +
                            ", so there is nothing to delete");
        return old;
    }
    const MotionValue next =
        the_motion_with_a_bone_key(motion, write.bone, write.frame, write.key, write.has_key, removed);
    if (out != nullptr) {
        *out = EditDelta{};
        out->kind = EditDeltaKind::BoneKey;
        out->bone.model = write.model;
        out->bone.bone = write.bone;
        out->bone.frame = write.frame;
        out->bone.track_created = track_created;
        out->bone.had_key = had_key;
        out->bone.has_key = write.has_key;
        out->bone.before = before;
        out->bone.after = write.has_key ? write.key : BoneKeyframe{};
    }
    return with_a_model(old, slot, the_model_with(*model, next));
}

EditData write_a_morph_key(const EditData &old, const MorphKeyWrite &write, EditDelta *out, std::size_t *removed,
                           std::string *problem) {
    if (removed != nullptr)
        *removed = 0;
    std::size_t slot = 0;
    const ModelValue *model = nullptr;
    if (!the_slot_of(old, write.model, &slot, &model, problem))
        return old;
    const PersistentVector<MorphTrackValue> &tracks = model->motion().morph_tracks();
    const std::size_t track_index =
        the_track(tracks, [&](const MorphTrackValue &track) { return track.morph_name == write.morph; });
    MorphTrackValue track = track_index < tracks.size() ? tracks.at(track_index) : MorphTrackValue{};
    const bool track_created = track_index >= tracks.size();
    const MorphKeyframe *held = track.keyframes.find(write.frame);
    const bool had_key = held != nullptr;
    MorphKeyframe before;
    if (had_key)
        before = *held;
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
    if (out != nullptr) {
        *out = EditDelta{};
        out->kind = EditDeltaKind::MorphKey;
        out->morph.model = write.model;
        out->morph.morph = write.morph;
        out->morph.frame = write.frame;
        out->morph.track_created = track_created;
        out->morph.had_key = had_key;
        out->morph.has_key = write.has_key;
        out->morph.before = before;
        out->morph.after = write.has_key ? write.key : MorphKeyframe{};
    }
    return with_a_model(old, slot, the_model_with(*model, the_motion_with_morphs(model->motion(), new_tracks)));
}

EditData write_an_ik_switch(const EditData &old, const IkSwitchWrite &write, EditDelta *out, std::size_t *removed,
                            std::string *problem) {
    if (removed != nullptr)
        *removed = 0;
    std::size_t slot = 0;
    const ModelValue *model = nullptr;
    if (!the_slot_of(old, write.model, &slot, &model, problem))
        return old;
    const PersistentVector<IkTrackValue> &tracks = model->motion().ik_tracks();
    const std::size_t track_index =
        the_track(tracks, [&](const IkTrackValue &track) { return track.bone_name == write.bone; });
    IkTrackValue track = track_index < tracks.size() ? tracks.at(track_index) : IkTrackValue{};
    const bool track_created = track_index >= tracks.size();
    const IkKeyframe *held = track.keyframes.find(write.frame);
    const bool had_key = held != nullptr;
    IkKeyframe before;
    if (had_key)
        before = *held;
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
    if (out != nullptr) {
        *out = EditDelta{};
        out->kind = EditDeltaKind::IkSwitch;
        out->ik_switch.model = write.model;
        out->ik_switch.bone = write.bone;
        out->ik_switch.frame = write.frame;
        out->ik_switch.track_created = track_created;
        out->ik_switch.had_key = had_key;
        out->ik_switch.has_key = write.has_key;
        out->ik_switch.before = before;
        out->ik_switch.after = write.has_key ? write.key : IkKeyframe{};
    }
    return with_a_model(old, slot, the_model_with(*model, the_motion_with_ik(model->motion(), new_tracks)));
}

EditData write_a_controller_key(const EditData &old, const ControllerKeyWrite &write, EditDelta *out,
                                std::size_t *removed, std::string *problem) {
    if (removed != nullptr)
        *removed = 0;
    std::size_t slot = 0;
    const ModelValue *model = nullptr;
    if (!the_slot_of(old, write.model, &slot, &model, problem))
        return old;
    const PersistentVector<ControllerTrackValue> &tracks = model->motion().controller_tracks();
    const std::size_t track_index =
        the_track(tracks, [&](const ControllerTrackValue &track) { return track.name == write.name; });
    const bool had_track = track_index < tracks.size();
    if (!had_track && !write.has_track) {
        refuse(problem,
               "controller '" + write.name + "' is not in this model's action and this write does not bring it");
        return old;
    }
    ControllerTrackValue track =
        had_track ? tracks.at(track_index) : ControllerTrackValue{write.name, write.parent_bone, write.rest, {}};
    ControllerKeyDelta delta;
    delta.model = write.model;
    delta.name = write.name;
    delta.had_track = had_track;
    delta.has_track = true;
    delta.parent_bone_before = had_track ? track.parent_bone : std::string();
    delta.rest_before = had_track ? track.rest : Vec3{};
    delta.parent_bone_after = write.parent_bone;
    delta.rest_after = write.rest;
    if (write.frame >= 0) {
        const ControllerKeyframe *held = track.keyframes.find(write.frame);
        const bool had_key = held != nullptr;
        delta.frame = write.frame;
        delta.had_key = had_key;
        delta.has_key = write.has_key;
        if (had_key)
            delta.before = *held;
        if (write.has_key) {
            track.keyframes = track.keyframes.set(write.frame, write.key);
            delta.after = write.key;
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
    if (out != nullptr) {
        *out = EditDelta{};
        out->kind = EditDeltaKind::ControllerKeys;
        out->controller = delta;
    }
    return with_a_model(old, slot, the_model_with(*model, the_motion_with_controllers(model->motion(), new_tracks)));
}

EditData drop_the_controller_track_named(const EditData &old, const ControllerTrackDrop &write, EditDelta *out,
                                         std::string *problem) {
    std::size_t slot = 0;
    const ModelValue *model = nullptr;
    if (!the_slot_of(old, write.model, &slot, &model, problem))
        return old;
    const ControllerTrackValue *held = the_controller_track_named(model->motion(), write.name);
    if (held == nullptr) {
        refuse(problem, "controller '" + write.name + "' is not in this model's action, so there is no track to drop");
        return old;
    }
    const ControllerTrackValue gone = *held;
    if (out != nullptr) {
        *out = EditDelta{};
        out->kind = EditDeltaKind::ControllerKeys;
        out->controller.model = write.model;
        out->controller.name = write.name;
        out->controller.had_track = true;
        out->controller.has_track = false;
        out->controller.parent_bone_before = gone.parent_bone;
        out->controller.rest_before = gone.rest;
        out->controller.keys_before = gone.keyframes.to_a_sequence();
    }
    const MotionValue next = the_motion_without_the_controller_track_named(model->motion(), write.name);
    return with_a_model(old, slot, the_model_with(*model, next));
}

EditData write_the_motion(const EditData &old, const MotionWrite &write, EditDelta *out, std::string *problem) {
    std::size_t slot = 0;
    const ModelValue *model = nullptr;
    if (!the_slot_of(old, write.model, &slot, &model, problem))
        return old;
    if (out != nullptr) {
        *out = EditDelta{};
        out->kind = EditDeltaKind::MotionLoad;
        out->motion_load.model = write.model;
        out->motion_load.source = write.motion_source;
        out->motion_load.bone_keys = write.motion.bone_keyframe_count();
        out->motion_load.morph_keys = write.motion.morph_keyframe_count();
    }
    const ModelRecord record(model->record().source_path(), model->record().reference(), write.motion_source,
                             model->record().unknown());
    const ModelValue landed(model->model_identity(), model->static_half(), write.motion, model->graph(), record);
    return with_a_model(old, slot, landed);
}

EditData write_the_model_static(const EditData &old, const StaticWrite &write, EditDelta *out, std::string *problem) {
    std::size_t slot = 0;
    const ModelValue *model = nullptr;
    if (!the_slot_of(old, write.model, &slot, &model, problem))
        return old;
    if (out != nullptr)
        *out = EditDelta{};
    const StaticValue static_half(write.transform);
    const ModelValue landed(model->model_identity(), static_half, model->motion(), model->graph(), model->record());
    return with_a_model(old, slot, landed);
}

EditData write_the_graph(const EditData &old, const GraphWrite &write, EditDelta *out, std::string *problem) {
    std::size_t slot = 0;
    const ModelValue *model = nullptr;
    if (!the_slot_of(old, write.model, &slot, &model, problem))
        return old;
    const GraphValue before = model->graph();
    const GraphValue after = write.present ? GraphValue(write.text, write.source, write.origin) : GraphValue();
    if (out != nullptr) {
        *out = EditDelta{};
        out->kind = EditDeltaKind::IkGraph;
        out->graph_image.model = write.model;
        out->graph_image.source_before = before.source();
        out->graph_image.source_after = after.source();
        out->graph_image.origin_before = before.origin();
        out->graph_image.origin_after = after.origin();
        out->graph_image.graph_before = before.text();
        out->graph_image.graph_after = after.text();
    }
    const ModelValue landed(model->model_identity(), model->static_half(), model->motion(), after, model->record());
    return with_a_model(old, slot, landed);
}

EditData write_the_profile(const EditData &old, const PhysicsProfile &profile, EditDelta *out) {
    if (out != nullptr)
        *out = EditDelta{};
    return EditData(old.model_slots(), old.order(), CameraTrackValue(old.camera_source(), old.camera_keys()), profile,
                    old.project());
}

EditData write_a_camera_key(const EditData &old, const CameraKeyWrite &write, EditDelta *out, std::size_t *removed,
                            std::string *problem) {
    if (removed != nullptr)
        *removed = 0;
    //   The track is a sequence in the order the file carries it: the first record at that frame is the one this
    //   write names, and the place it stands is the place an undo puts it back at.
    const PersistentVector<CameraKeyframe> &keys = old.camera_keys();
    std::vector<CameraKeyframe> rows = keys.to_a_sequence();
    std::size_t at = rows.size();
    for (std::size_t index = 0; index < rows.size(); index++) {
        if (rows[index].frame == write.frame) {
            at = index;
            break;
        }
    }
    const bool had_key = at < rows.size();
    CameraKeyframe before;
    if (had_key)
        before = rows[at];
    if (write.has_key) {
        if (had_key) {
            rows[at] = write.key;
        } else {
            //   A new key lands in frame order: the track the file carries is frame-sorted except for records the
            //   file itself put out of order, and a write never reorders those.
            std::size_t insert = 0;
            while (insert < rows.size() && rows[insert].frame <= write.frame)
                insert++;
            rows.insert(rows.begin() + static_cast<std::ptrdiff_t>(insert), write.key);
            at = insert;
        }
    } else if (had_key) {
        rows.erase(rows.begin() + static_cast<std::ptrdiff_t>(at));
        if (removed != nullptr)
            *removed = 1;
    } else {
        refuse(problem, "the camera track has no key at frame " + std::to_string(write.frame) +
                            ", so there is nothing to delete");
        return old;
    }
    if (out != nullptr) {
        *out = EditDelta{};
        out->kind = EditDeltaKind::CameraKey;
        out->camera.frame = write.frame;
        out->camera.index = at;
        out->camera.had_key = had_key;
        out->camera.has_key = write.has_key;
        out->camera.before = before;
        out->camera.after = write.has_key ? write.key : CameraKeyframe{};
    }
    return EditData(old.model_slots(), old.order(),
                    CameraTrackValue(old.camera_source(), PersistentVector<CameraKeyframe>::from_a_sequence(rows)),
                    old.profile(), old.project());
}

EditData write_the_camera_track(const EditData &old, const CameraTrackWrite &write, EditDelta *out) {
    if (out != nullptr) {
        *out = EditDelta{};
        out->kind = EditDeltaKind::CameraTrackLoad;
        out->camera_track_load.source = write.source;
        out->camera_track_load.keys = write.keys.size();
    }
    return EditData(old.model_slots(), old.order(), CameraTrackValue(write.source, write.keys), old.profile(),
                    old.project());
}

EditData write_the_project(const EditData &old, const ProjectValue &project, EditDelta *out) {
    if (out != nullptr) {
        *out = EditDelta{};
        out->kind = EditDeltaKind::Project;
        out->project.before = old.project().identity();
        out->project.after = project.identity();
    }
    return EditData(old.model_slots(), old.order(), CameraTrackValue(old.camera_source(), old.camera_keys()),
                    old.profile(), project);
}

namespace {

PersistentVector<int> the_order_with_a_slot(const PersistentVector<int> &order, std::size_t at, int slot) {
    std::vector<int> slots = order.to_a_sequence();
    slots.insert(slots.begin() + static_cast<std::ptrdiff_t>(at), slot);
    return PersistentVector<int>::from_a_sequence(slots);
}

EditData with_the_order(const EditData &old, PersistentVector<int> order, PersistentVector<ModelValue> slots,
                        ProjectValue project) {
    return EditData(std::move(slots), std::move(order), CameraTrackValue(old.camera_source(), old.camera_keys()),
                    old.profile(), std::move(project));
}

}

EditData add_a_model(const EditData &old, const ModelAddWrite &write, EditDelta *out, std::string *problem) {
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
    const PersistentVector<int> order = the_order_with_a_slot(old.order(), write.at, static_cast<int>(slot));
    const ProjectValue project(old.project().timeline(), std::max(old.project().identity_cursor(), identity),
                               old.project().gravity(), old.project().objects(), old.project().viewport(),
                               old.project().session(), old.project().unknown(), old.project().transform_unknown(),
                               old.project().timeline_unknown(), old.project().scene_unknown(), old.project().format(),
                               old.project().end_record(), old.project().end_live());
    if (out != nullptr) {
        //   The value that landed is what the delta carries: putting a model back is putting this value back, and the
        //   asset half comes with it through the record's own source path.
        *out = EditDelta{};
        out->kind = EditDeltaKind::ModelAppend;
        out->model_append.index = write.at;
        out->model_append.model = landed;
    }
    return with_the_order(old, order, slots, project);
}

EditData remove_a_model(const EditData &old, std::size_t at, EditDelta *out, std::string *problem) {
    if (at >= old.models()) {
        refuse(problem, "there is no model " + std::to_string(at) + ": this value holds " +
                            std::to_string(old.models()) + " model(s)");
        return old;
    }
    const int slot = old.order().at(at);
    const ModelValue *model = old.model_at(at);
    std::vector<int> order = old.order().to_a_sequence();
    order.erase(order.begin() + static_cast<std::ptrdiff_t>(at));
    for (int &entry : order) {
        if (entry > slot)
            entry--;
    }
    const PersistentVector<ModelValue> slots = old.model_slots().erase(static_cast<std::size_t>(slot));
    if (out != nullptr) {
        *out = EditDelta{};
        out->kind = EditDeltaKind::ModelRemove;
        out->model_remove.index = at;
        out->model_remove.had_project_record = !model->record().reference().empty();
        out->model_remove.had_graph_slot = model->graph().present();
        out->model_remove.model = *model;
    }
    return with_the_order(old, PersistentVector<int>::from_a_sequence(order), slots, old.project());
}

EditData move_a_model(const EditData &old, std::size_t from, std::size_t to, EditDelta *out, std::string *problem) {
    if (from >= old.models() || to >= old.models()) {
        refuse(problem, "this value holds " + std::to_string(old.models()) + " model(s), so a move from " +
                            std::to_string(from) + " to " + std::to_string(to) + " names no two of them");
        return old;
    }
    if (from == to)
        return old;
    const ModelValue *model = old.model_at(from);
    std::vector<int> order = old.order().to_a_sequence();
    const int held = order[from];
    order.erase(order.begin() + static_cast<std::ptrdiff_t>(from));
    order.insert(order.begin() + static_cast<std::ptrdiff_t>(to), held);
    if (out != nullptr) {
        *out = EditDelta{};
        out->kind = EditDeltaKind::ModelMove;
        out->model_move.identity = model->model_identity();
        out->model_move.from = from;
        out->model_move.to = to;
    }
    return with_the_order(old, PersistentVector<int>::from_a_sequence(order), old.model_slots(), old.project());
}

EditData restore_a_model(const EditData &old, const ModelAddWrite &write, EditDelta *out, std::string *problem) {
    ModelAddWrite landed = write;
    landed.has_an_identity = true;
    landed.identity = write.model.model_identity();
    return add_a_model(old, landed, out, problem);
}
}
