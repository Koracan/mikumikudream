#include "operators_next/edit_writes_internal.h"

#include "core/edit_data_write.h"
#include "core/log_line.h"
#include "core/project_value.h"
#include "core/switch.h"
#include "eval/ik_cli_text.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "operators_next/derived_store.h"
#include "operators_next/values.h"
#include "physics/physics_profile_load.h"
#include "session/the_answer.h"

#include <cmath>
#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace operators {

//   ---- one controller's value: the name decides whether it lives in a bone key or in its own track ---------------
AnswerWith<EditData> the_controller_value_written(const Params &params, const EditData &edit, const session::View &view,
                                                  const session::EditStack &) {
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
    if (!the_model_of_this_call(params, edit, view, &cells, &why))
        return a_refusal(edit, the_model_refused(op, why));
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
    if (place.kind == ControllerKind::Bone) {
        const BoneKeyOutcome outcome =
            the_bone_key_written(edit, cells, op, BoneKeyEditKind::Set, name, static_cast<FrameIndex>(frame),
                                 has_position, position, has_rotation, rotation);
        if (!outcome.ok)
            return a_refusal(edit, op + " (the name '" + name +
                                       "' is a bone, so its value is that bone's key): " + outcome.refusal);
        EditData landing = outcome.value;
        bool dropped = false;
        const MotionValue *after = landing.motion_of(cells.index);
        if (after != nullptr && find_controller_track(*after, name) != nullptr) {
            std::string drop_problem;
            const EditData next = drop_the_controller_track_named(landing, ControllerTrackDrop{cells.index, name},
                                                                  nullptr, &drop_problem);
            if (drop_problem.empty()) {
                landing = next;
                dropped = true;
            }
        }
        if (!outcome.changed && !dropped)
            return an_answer_that_moved_nothing(edit, op + ": '" + name +
                                                          "' is a bone of this model, so its value lives"
                                                          " in that bone's key, and frame " +
                                                          std::to_string(frame) +
                                                          " already carries exactly this value; nothing was written and"
                                                          " no edit was recorded");
        return an_answer(landing, op + ": '" + name +
                                      "' is a bone of this model, so its value lives in that bone's key"
                                      " -- " +
                                      outcome.note +
                                      (dropped ? std::string("; the controller track that also carried that name was"
                                                             " DROPPED (one bone has one source: the bone key)")
                                               : std::string()) +
                                      " of " + the_model_cell(edit, cells.asset, cells.index) +
                                      ", and one key is one step" + kTheCellsThisCallLeftAlone);
    }
    if (has_rotation && rotation_is_degenerate(rotation))
        return a_refusal(edit, op + ": refusing: the rotation is degenerate (norm below 1e-6): a zero quaternion is not"
                                    " an orientation, and this operator never silently normalizes or substitutes one --"
                                    " nothing was written");
    const ControllerTrackValue &track = cells.motion->controller_tracks().at(static_cast<std::size_t>(place.track));
    const FrameIndex at = static_cast<FrameIndex>(frame);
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
    if (!changed)
        return an_answer_that_moved_nothing(edit, op + ": '" + name + "' frame " + std::to_string(frame) +
                                                      " already carries exactly this value; nothing was written and"
                                                      " no edit was recorded");
    ControllerKeyWrite write;
    write.model = cells.index;
    write.name = name;
    write.has_track = true;
    write.parent_bone = track.parent_bone;
    write.rest = track.rest;
    write.frame = at;
    write.has_key = true;
    write.key = key;
    std::string problem;
    std::size_t removed = 0;
    const EditData landing = write_a_controller_key(edit, write, nullptr, &removed, &problem);
    if (!problem.empty())
        return a_refusal(edit, op + ": refusing: " + problem + "; nothing was written");
    return an_answer(
        landing, op + ": '" + name + "' is not a bone, so its value lives in its own track (parent bone '" +
                     (track.parent_bone.empty() ? std::string("(the world)") : track.parent_bone) + "') -- frame " +
                     std::to_string(frame) + " now carries one key (position (" + session::vec3_text(key.position) +
                     "), rotation (" + session::number_text(key.rotation.x) + "," +
                     session::number_text(key.rotation.y) + "," + session::number_text(key.rotation.z) + "," +
                     session::number_text(key.rotation.w) + ")) of " + the_model_cell(edit, cells.asset, cells.index) +
                     ", and one key is one step" + kTheCellsThisCallLeftAlone);
}

//   ---- the document's own two physics cells: the profile name and whether the stepper runs ---------------------
AnswerWith<EditData> the_profile_put(const Params &params, const EditData &edit, const session::View &,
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
            return a_refusal(edit, op + ": refusing: the physics profile " + session::quote(profile) +
                                       " cannot be used:" + joined(loaded.errors) + "; nothing was written");
        substeps = loaded.profile.substeps;
        if (loaded.declares_gravity)
            project = the_project_with_gravity(project, loaded.gravity);
    }
    project = the_project_with_the_run_options(project, project.viewport().camera_aspect, profile, substeps, physics);
    const EditData landing = write_the_project(edit, project, nullptr);
    if (landing.identity() == edit.identity())
        return an_answer_that_moved_nothing(edit, op + ": this document already stands on the profile " +
                                                      session::quote(profile) + " with its stepper " +
                                                      (physics ? "on" : "off") +
                                                      "; nothing was written and no step was recorded");
    return an_answer(landing, op + ": the profile of this session is " + session::quote(profile) +
                                  " and its stepper is " + (physics ? "on" : "off") + " at " +
                                  std::to_string(substeps) +
                                  " substep(s) per frame (the name and the physics cell are the document's own"
                                  " cells from here on)" +
                                  kTheCellsThisCallLeftAlone);
}

AnswerWith<EditData> the_physics_switched(const Params &params, const EditData &edit, const session::View &,
                                          const session::EditStack &) {
    const std::string op = "switch_physics";
    const std::string named = param_text(params, "on");
    Switch wanted = Switch::Off;
    if (!parse_switch(named, &wanted))
        return a_refusal(edit, op + ": refusing: --on takes " + switch_expectation() + " (got '" + named +
                                   "'); nothing was done");
    const ProjectSessionOptions &options = edit.project().session();
    const bool on = wanted == Switch::On;
    if (options.physics == on)
        return an_answer_that_moved_nothing(
            edit, op + ": the document's physics cell already reads " + (on ? "on" : "off") + " (profile " +
                      session::quote(options.profile) + "), so nothing changed and no step was recorded");
    ProjectValue project = edit.project();
    //   A document with the stepper off stands on the substep count that means "no physics"; a document with it on
    //   stands on the count the profile resolves to.
    int substeps = kTheSubstepsWithoutPhysics;
    if (on) {
        const PhysicsProfileLoad loaded = resolve_physics_profile(options.profile);
        if (!loaded.ok())
            return a_refusal(edit, op + ": refusing: on=on asks for the profile " + session::quote(options.profile) +
                                       " and that profile cannot be used:" + joined(loaded.errors) +
                                       " (the physics cell and the profile the document carries are both kept as they"
                                       " were); nothing was done");
        substeps = loaded.profile.substeps;
        if (loaded.declares_gravity)
            project = the_project_with_gravity(project, loaded.gravity);
    }
    project =
        the_project_with_the_run_options(project, project.viewport().camera_aspect, options.profile, substeps, on);
    const EditData landing = write_the_project(edit, project, nullptr);
    return an_answer(landing, op + ": physics is " + (on ? "on" : "off") + " (the profile " +
                                  session::quote(options.profile) + " at " + std::to_string(substeps) +
                                  " substep(s) per frame); the models, their motions, their identities, the scene"
                                  " order, the selection and the cursor stay exactly as they were, and the cell"
                                  " that moved is one step" +
                                  kTheCellsThisCallLeftAlone);
}

using ControllerWriter = decltype(&the_controller_value_written);
using ProfileWriter = decltype(&the_profile_put);
using PhysicsWriter = decltype(&the_physics_switched);
static_assert(writes_of_the_implementation<ControllerWriter> == Writes{true, false, false});
static_assert(writes_of_the_implementation<ProfileWriter> == Writes{true, false, false});
static_assert(writes_of_the_implementation<PhysicsWriter> == Writes{true, false, false});
static_assert(!touches_the_state_of_the_implementation<ControllerWriter>);
static_assert(!touches_the_state_of_the_implementation<ProfileWriter>);
static_assert(!touches_the_state_of_the_implementation<PhysicsWriter>);
}
}
