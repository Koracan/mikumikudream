#include "operators/edit_writes_internal.h"

#include "session/edit_data_write.h"
#include "core/project_value.h"
#include "core/switch.h"
#include "eval/ik_cli_text.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "operators/derived_store.h"
#include "operators/values.h"
#include "physics/physics_profile_load.h"
#include "io/text_spelling.h"

#include <cmath>
#include <cstddef>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

//   One controller's value: which name it was written under, the frame, the number(s) the call named, whether a same-named
//   controller track had to go (one bone has one source), and whether the frame moved at all.
void write_the_controller_value_data(OperatorData &data, const std::string &name, FrameIndex frame,
                                     const Vec3 *position, const Vec4 *rotation, bool dropped_track, bool changed) {
    data.key("name").text(name);
    data.key("frame").integer(static_cast<long long>(frame));
    if (position != nullptr) {
        data.key("position").begin_array();
        data.number(position->x);
        data.number(position->y);
        data.number(position->z);
        data.end_array();
    }
    if (rotation != nullptr) {
        data.key("rotation").begin_array();
        data.number(rotation->x);
        data.number(rotation->y);
        data.number(rotation->z);
        data.number(rotation->w);
        data.end_array();
    }
    if (dropped_track)
        data.key("dropped_track").truth(true);
    if (changed)
        data.key("written").truth(true);
    else
        data.key("no_op").truth(true);
}

//   The document's own two physics cells: which profile it stands on from here on, whether the stepper runs, and the
//   substep count that resolves to.
void write_the_profile_data(OperatorData &data, const std::string &profile, bool stepper, int substeps, bool changed) {
    data.key("profile").text(profile);
    data.key("stepper").truth(stepper);
    data.key("substeps").integer(static_cast<long long>(substeps));
    if (changed)
        data.key("written").truth(true);
    else
        data.key("no_op").truth(true);
}

void write_the_physics_data(OperatorData &data, bool on, const std::string &profile, int substeps, bool changed) {
    data.key("on").truth(on);
    data.key("profile").text(profile);
    data.key("substeps").integer(static_cast<long long>(substeps));
    if (changed)
        data.key("written").truth(true);
    else
        data.key("no_op").truth(true);
}

//   ---- one controller's value: the name decides whether it lives in a bone key or in its own track ---------------
AnswerWith<EditData> controller_value_written(const Params &params, OperatorData data, const EditData &edit,
                                              const session::View &view, const session::EditStack &) {
    const std::string op = "set_controller_value";
    const std::string name = param_text(params, "name");
    if (name.empty() || name == "None")
        return a_refusal(edit, "set_controller_value: refusing: it has to name the controller (or the bone) whose value"
                               " is written -- an unnamed write would have no target; nothing was done");
    int frame = 0;
    (void)param_integer(params, op, "frame", &frame);
    bool has_position = false;
    Vec3 position;
    const std::string position_text = param_text(params, "position");
    if (!position_text.empty() && position_text != "None") {
        std::string why;
        if (!ik_parse_triple(position_text, position, why))
            return a_refusal(edit, op + ": refusing: the position needs x,y,z in MMD units (" + why +
                                       "); nothing was written");
        has_position = true;
    }
    bool has_rotation = false;
    Vec4 rotation;
    const std::string rotation_text = param_text(params, "rotation");
    if (!rotation_text.empty() && rotation_text != "None") {
        const std::vector<std::string> parts = ik_split(rotation_text, ',');
        if (parts.size() != 4)
            return a_refusal(edit, op + ": refusing: the rotation needs four comma separated numbers (x,y,z,w), got '" +
                                       rotation_text + "'; nothing was written");
        double values[4] = {0.0, 0.0, 0.0, 0.0};
        for (std::size_t i = 0; i < 4; i++) {
            if (!ik_parse_float(parts[i], values[i]))
                return a_refusal(edit, op + ": refusing: the rotation expects a number, got '" + ik_trim(parts[i]) +
                                           "' (in '" + rotation_text + "'); nothing was written");
        }
        rotation = Vec4{static_cast<float>(values[0]), static_cast<float>(values[1]), static_cast<float>(values[2]),
                        static_cast<float>(values[3])};
        has_rotation = true;
    }
    if (!has_position && !has_rotation)
        return a_refusal(edit, op +
                                   ": refusing: name the position and/or the rotation to write -- a call that names"
                                   " neither would write no value at all and a green exit code would then be read as an"
                                   " edit that never happened; nothing was written");
    ModelCells cells;
    std::string why;
    if (!model_of_this_call(params, edit, view, &cells, &why))
        return a_refusal(edit, model_refused(op, why));
    const ControllerPlace place = locate_controller(cells.asset->skeleton, *cells.motion, name);
    if (place.kind == ControllerKind::Missing)
        return a_refusal(edit, op + ": refusing: '" + name + "' is not a bone of model '" + cells.asset->name + "' (" +
                                   std::to_string(cells.asset->skeleton.bones.size()) +
                                   " bones: " + bone_name_list(cells.asset->skeleton) +
                                   ") and the motion holds no controller track under that name (" +
                                   std::to_string(cells.motion->controller_tracks().size()) +
                                   " controller track(s): " + controller_name_list(*cells.motion) +
                                   "). A write never creates a controller track -- an empty shell nobody named is"
                                   " exactly what this refuses; nothing was written");
    const FrameIndex at = static_cast<FrameIndex>(frame);
    const Vec3 *written_position = has_position ? &position : nullptr;
    const Vec4 *written_rotation = has_rotation ? &rotation : nullptr;
    if (place.kind == ControllerKind::Bone) {
        BoneKeyOutcome outcome = bone_key_written(edit, cells, op, BoneKeyEditKind::Set, name, at, has_position,
                                                  position, has_rotation, rotation);
        if (!outcome.ok)
            return a_refusal(edit, op + " (the name '" + name +
                                       "' is a bone, so its value is that bone's key): " + outcome.refusal);
        EditData landing = outcome.changed ? std::move(*outcome.value) : edit;
        bool dropped = false;
        const MotionValue *after = landing.motion_of(cells.index);
        if (after != nullptr && find_controller_track(*after, name) != nullptr) {
            WrittenEdit dropped_track = a_controller_track_dropped(landing, ControllerTrackDrop{cells.index, name});
            if (dropped_track.landed()) {
                landing = std::move(dropped_track.value);
                dropped = true;
            }
        }
        write_the_controller_value_data(data, name, at, written_position, written_rotation, dropped,
                                        outcome.changed || dropped);
        if (!outcome.changed && !dropped)
            return an_answer_that_moved_nothing(edit);
        return an_answer(std::move(landing));
    }
    if (has_rotation && rotation_is_degenerate(rotation))
        return a_refusal(edit, op + ": refusing: the rotation is degenerate (norm below 1e-6): a zero quaternion is not"
                                    " an orientation, and this operator never silently normalizes or substitutes one --"
                                    " nothing was written");
    const ControllerTrackValue &track = cells.motion->controller_tracks().at(static_cast<std::size_t>(place.track));
    const std::size_t count = track.keyframes.count_at(at);
    if (count >= 2)
        return a_refusal(edit, op + ": refusing: the controller '" + name + "' has " + std::to_string(count) +
                                   " keys at frame " + std::to_string(frame) +
                                   ". The value at this frame is AMBIGUOUS (the reader would silently pick one of"
                                   " them), so this operator refuses instead of picking for you -- nothing was"
                                   " written");
    SampledController sampled;
    sample_controller_track(*cells.motion, name, at, &sampled);
    ControllerKeyframe key;
    bool changed = true;
    if (count != 0) {
        key = *track.keyframes.find(at);
        ControllerKeyframe before = key;
        if (has_position)
            key.position = position;
        if (has_rotation)
            key.rotation = rotation;
        changed = (has_position && (before.position.x != key.position.x || before.position.y != key.position.y ||
                                    before.position.z != key.position.z)) ||
                  (has_rotation && (before.rotation.x != key.rotation.x || before.rotation.y != key.rotation.y ||
                                    before.rotation.z != key.rotation.z || before.rotation.w != key.rotation.w));
    } else {
        key.frame = at;
        key.position = has_position ? position : sampled.offset;
        key.rotation = has_rotation ? rotation : sampled.rotation;
    }
    if (!changed) {
        write_the_controller_value_data(data, name, at, written_position, written_rotation, false, false);
        return an_answer_that_moved_nothing(edit);
    }
    ControllerKeyWrite write;
    write.model = cells.index;
    write.name = name;
    write.has_track = true;
    write.parent_bone = track.parent_bone;
    write.rest = track.rest;
    write.frame = at;
    write.has_key = true;
    write.key = key;
    WrittenEdit written = a_controller_key_written(edit, write);
    if (!written.landed())
        return a_refusal(edit, op + ": refusing: " + written.problem + "; nothing was written");
    write_the_controller_value_data(data, name, at, written_position, written_rotation, false, true);
    return an_answer(std::move(written));
}

//   ---- the document's own two physics cells: the profile name and whether the stepper runs ---------------------
AnswerWith<EditData> profile_put(const Params &params, OperatorData data, const EditData &edit, const session::View &,
                                 const session::EditStack &) {
    const std::string op = "set_profile";
    const std::string named = param_text(params, "profile");
    const bool physics = named != kTheNoPhysicsSpelling;
    const std::string profile = (named.empty() || !physics) ? std::string(kTheDefaultProfileName) : named;
    ProjectValue project = edit.project();
    int substeps = kTheSubstepsWithoutPhysics;
    if (physics) {
        const PhysicsProfileLoad loaded = resolve_physics_profile(profile);
        if (!loaded.ok())
            return a_refusal(edit, op + ": refusing: the physics profile " + io::quote(profile) +
                                       " cannot be used:" + joined(loaded.errors) + "; nothing was written");
        substeps = loaded.profile.substeps;
        if (loaded.declares_gravity)
            project = project_with_gravity(project, loaded.gravity);
    }
    project = project_with_the_run_options(project, project.viewport().camera_aspect, profile, substeps, physics);
    WrittenEdit written = a_project_written(edit, project);
    const bool changed = written.value.identity() != edit.identity();
    write_the_profile_data(data, profile, physics, substeps, changed);
    if (!changed)
        return an_answer_that_moved_nothing(edit);
    return an_answer(std::move(written));
}

AnswerWith<EditData> physics_switched(const Params &params, OperatorData data, const EditData &edit,
                                      const session::View &, const session::EditStack &) {
    const std::string op = "switch_physics";
    const std::string named = param_text(params, "on");
    Switch wanted = Switch::Off;
    if (!parse_switch(named, &wanted))
        return a_refusal(edit, op + ": refusing: --on takes " + switch_expectation() + " (got '" + named +
                                   "'); nothing was done");
    const ProjectSessionOptions &options = edit.project().session();
    const bool on = wanted == Switch::On;
    if (options.physics == on) {
        write_the_physics_data(data, on, options.profile, options.substeps, false);
        return an_answer_that_moved_nothing(edit);
    }
    ProjectValue project = edit.project();
    //   A document with the stepper off stands on the substep count that means "no physics"; a document with it on
    //   stands on the count the profile resolves to.
    int substeps = kTheSubstepsWithoutPhysics;
    if (on) {
        const PhysicsProfileLoad loaded = resolve_physics_profile(options.profile);
        if (!loaded.ok())
            return a_refusal(edit, op + ": refusing: on=on asks for the profile " + io::quote(options.profile) +
                                       " and that profile cannot be used:" + joined(loaded.errors) +
                                       " (the physics cell and the profile the document carries are both kept as they"
                                       " were); nothing was done");
        substeps = loaded.profile.substeps;
        if (loaded.declares_gravity)
            project = project_with_gravity(project, loaded.gravity);
    }
    project = project_with_the_run_options(project, project.viewport().camera_aspect, options.profile, substeps, on);
    write_the_physics_data(data, on, options.profile, substeps, true);
    return an_answer(a_project_written(edit, project));
}

using ControllerWriter = decltype(&controller_value_written);
using ProfileWriter = decltype(&profile_put);
using PhysicsWriter = decltype(&physics_switched);
static_assert(writes_of_the_implementation<ControllerWriter> == Writes{true, false, false});
static_assert(writes_of_the_implementation<ProfileWriter> == Writes{true, false, false});
static_assert(writes_of_the_implementation<PhysicsWriter> == Writes{true, false, false});
static_assert(!touches_the_state_of_the_implementation<ControllerWriter>);
static_assert(!touches_the_state_of_the_implementation<ProfileWriter>);
static_assert(!touches_the_state_of_the_implementation<PhysicsWriter>);
}
}
