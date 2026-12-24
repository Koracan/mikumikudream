module;
#include "core/gesture_override.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"
#include "operators/bind.inc"

#include "core/project_value.h"
#include "physics/physics_profile_load.h"
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <string>
#include <utility>
#include <vector>
#include <algorithm>
#include <optional>
#include "io/data_sink_declaring.h"
#include "core/camera.h"
#include <string_view>
#include "core/physics_profile.h"
#include "io/declared_shape.h"
#include <concepts>
#include <type_traits>
#include "core/viewport_site.h"
#include <atomic>
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>
#include <span>

module mmdm.operators;

import mmdm.crossings;
import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace operators {

std::vector<std::string> editing_preroll_seeds() {
    const PrerollSeedNames seeds = preroll_seed_names();
    return std::vector<std::string>(seeds.names, seeds.names + seeds.count);
}

std::string editing_draft_curve_help() {
    return TextBuilder()
        .literal("the draft curves this call gives, one per channel it names: four whole numbers in ")
        .literal(curve_range_text())
        .literal(", in the VMD order x1,y1,x2,y2")
        .take();
}

std::string editing_preroll_curve_help() {
    return TextBuilder()
        .literal("the four whole numbers of the blend segment's curve, in the VMD order x1,y1,x2,y2, each in ")
        .literal(curve_range_text())
        .literal("; the numbers the world is seeded with are answered back")
        .take();
}

namespace {

//   The edit data's physics cell: whether the stepper runs, which profile it stands on from here on, and the substep
//   count that resolves to.
void write_physics_switch_data(OperatorData data, bool on, const std::string &profile, int substeps, bool changed) {
    data.key("on").truth(on);
    data.key("profile").text(profile);
    data.key("substeps").integer(static_cast<long long>(substeps));
    data.key("written").truth(changed);
    data.key("no_op").truth(!changed);
}

void declare_physics_switch_data(io::DataSink &sink) {
    write_physics_switch_data(OperatorData(sink), false, std::string(), 0, false);
}

}

//   ---- the edit data's own two physics cells: the profile name and whether the stepper runs ---------------------
VerdictWith<EditData> profile_put(const op::set_profile &params, const EditData &edit, const session::View &,
                                  const session::EditStack &) {
    const OperatorId op = params.operator_id;
    const std::string named = params.profile ? std::string(*params.profile) : std::string();
    const bool physics = named != kTheNoPhysicsSpelling;
    const std::string profile = (named.empty() || !physics) ? std::string(kTheDefaultProfileName) : named;
    ProjectValue project = edit.project();
    int substeps = kTheSubstepsWithoutPhysics;
    if (physics) {
        const PhysicsProfileLoad loaded = resolve_physics_profile(profile);
        if (!loaded.ok()) {
            TextBuilder why;
            why.literal(name_of(op))
                .literal(": refusing: the physics profile ")
                .literal(io::quote(profile))
                .literal(" cannot be used:");
            write_joined(why, loaded.errors, " | ");
            return a_refusal(edit, why.literal("; nothing was written").take());
        }
        substeps = loaded.profile.substeps;
        if (loaded.declares_gravity)
            project = project_with_gravity(project, loaded.gravity);
    }
    project = project_with_run_options(project, project.viewport().camera_aspect, profile, substeps, physics);
    WrittenEdit written = a_project_written(edit, project);
    const bool changed = written.value.identity() != edit.identity();
    if (!changed)
        return an_answer_that_moved_nothing(edit);
    return an_answer(std::move(written));
}

VerdictWith<EditData> physics_switched(const op::_switch_physics &params, OperatorData data, const EditData &edit,
                                       const session::View &, const session::EditStack &) {
    const OperatorId op = params.operator_id;
    const bool on = *params.on;
    const ProjectSessionOptions &options = edit.project().session();
    if (options.physics == on) {
        write_physics_switch_data(data, on, options.profile, options.substeps, false);
        return an_answer_that_moved_nothing(edit);
    }
    ProjectValue project = edit.project();
    //   Edit data with the stepper off stands on the substep count that means "no physics"; edit data with it on
    //   stands on the count the profile resolves to.
    int substeps = kTheSubstepsWithoutPhysics;
    if (on) {
        const PhysicsProfileLoad loaded = resolve_physics_profile(options.profile);
        if (!loaded.ok()) {
            TextBuilder why;
            why.literal(name_of(op))
                .literal(": refusing: on=on asks for the profile ")
                .literal(io::quote(options.profile))
                .literal(" and that profile cannot be used:");
            write_joined(why, loaded.errors, " | ");
            return a_refusal(edit, why.literal(" (the physics cell and the profile the edit data carries are both kept"
                                               " as they were); nothing was done")
                                       .take());
        }
        substeps = loaded.profile.substeps;
        if (loaded.declares_gravity)
            project = project_with_gravity(project, loaded.gravity);
    }
    project = project_with_run_options(project, project.viewport().camera_aspect, options.profile, substeps, on);
    write_physics_switch_data(data, on, options.profile, substeps, true);
    return an_answer(a_project_written(edit, project));
}

//   ---- the edit data's own pre-roll: four cells landing whole, and the one call that drops them again ------------
namespace {

//   The four cells one call names, read in full before anything lands: the start is one of the three names, a length is
//   a whole number of physics steps and cannot be negative, and the curve is the four whole numbers of a key's curve.
//   The refusal names the parameter it refused, and a call refused here wrote nothing at all.
bool preroll_a_call_names(OperatorId op, const op::set_preroll &params, PhysicsPrerollSettings *out, std::string *why) {
    const std::string named{*params.seed};
    PrerollSeed seed = PrerollSeed::RestPose;
    if (!preroll_seed_named(named, &seed)) {
        *why = TextBuilder()
                   .literal(name_of(op))
                   .literal(": refusing: seed=")
                   .literal(io::quote(named))
                   .literal(" is not one of ")
                   .literal(preroll_seed_names_text())
                   .literal("; nothing was written, and the four cells this edit data declares are kept as they were")
                   .take();
        return false;
    }
    const long long most = static_cast<long long>(std::numeric_limits<int>::max());
    const char *const names[2] = {"blend_steps", "hold_steps"};
    const long long asked_lengths[2] = {*params.blend_steps, *params.hold_steps};
    int steps[2] = {0, 0};
    for (int at = 0; at < 2; at++) {
        const long long asked = asked_lengths[at];
        if (asked < 0 || asked > most) {
            *why = TextBuilder()
                       .literal(name_of(op))
                       .literal(": refusing: ")
                       .literal(names[at])
                       .literal("=")
                       .integer(asked)
                       .literal(" is not a number of physics steps this pre-roll can run (a length is 0..")
                       .integer(most)
                       .literal("); nothing was written, and the four cells this edit data declares are kept as they"
                                " were")
                       .take();
            return false;
        }
        steps[at] = static_cast<int>(asked);
    }
    std::array<double, kCurveNumbers> numbers{};
    const Quad &given = *params.curve;
    for (std::size_t at = 0; at < numbers.size(); at++)
        numbers[at] = given[at];
    const std::string curve = curve_problem("the pre-roll curve", numbers);
    if (!curve.empty()) {
        *why = TextBuilder()
                   .literal(name_of(op))
                   .literal(": refusing: ")
                   .literal(curve)
                   .literal("; nothing was written, and"
                            " the four cells this edit data declares are kept as they were")
                   .take();
        return false;
    }
    out->seed = seed;
    out->blend_steps = steps[0];
    out->hold_steps = steps[1];
    out->curve = InterpolationCurve{static_cast<std::uint8_t>(numbers[0]), static_cast<std::uint8_t>(numbers[1]),
                                    static_cast<std::uint8_t>(numbers[2]), static_cast<std::uint8_t>(numbers[3])};
    return true;
}

}

//   The edit data's pre-roll, written whole: the four cells land in the edit data's own physics segment, in one step
//   of the undo record, and the reading afterwards is what the file will carry. A call that names the cells the edit
//   data already declares moves nothing.
VerdictWith<EditData> preroll_written(const op::set_preroll &params, const EditData &edit, const session::View &,
                                      const session::EditStack &) {
    const OperatorId op = params.operator_id;
    PhysicsPrerollSettings asked;
    std::string why;
    if (!preroll_a_call_names(op, params, &asked, &why))
        return a_refusal(edit, why);
    PrerollOverride declared;
    declared.overridden = true;
    declared.settings = asked;
    WrittenEdit written = a_project_written(edit, project_with_preroll(edit.project(), declared));
    const bool changed = written.value.identity() != edit.identity();
    if (!changed)
        return an_answer_that_moved_nothing(edit);
    return an_answer(std::move(written));
}

//   The edit data's pre-roll dropped again: the override goes, so the effective value is the profile's own segment from
//   here on. Edit data that declared none is already there and moves nothing.
VerdictWith<EditData> preroll_reset(const op::reset_preroll &, const EditData &edit, const session::View &,
                                    const session::EditStack &) {
    const bool declared = edit.project().preroll().overridden;
    WrittenEdit written = a_project_written(edit, project_with_preroll(edit.project(), PrerollOverride{}));
    if (!declared)
        return an_answer_that_moved_nothing(edit);
    return an_answer(std::move(written));
}
MMDM_BIND(set_profile, profile_put, nullptr, declare_nothing,
          "put this session on the profile this call names: the name lands in the edit data's own cell,"
          " together with the substep count the profile resolves to and whether the stepper runs; a name"
          " that cannot be resolved is refused by name")

MMDM_BIND(_switch_physics, physics_switched, nullptr, declare_physics_switch_data,
          "switch the edit data's physics cell in place. Asking for the state it already has changes nothing and "
          "is not an error, and the profile's name is always the real name; written says the cell turned and "
          "no_op says it already stood where the call puts it")

MMDM_BIND(set_preroll, preroll_written, nullptr, declare_nothing,
          "declare this edit data's own pre-roll. The four cells land together in the edit data's physics segment "
          "and override the profile's segment whole, so they travel with the project file, are one undo step, and "
          "mark the edit data unsaved. A value outside its allowed range is refused by name before anything "
          "lands, writes not one byte, and says which parameter it refused")

MMDM_BIND(reset_preroll, preroll_reset, nullptr, declare_nothing,
          "drop this edit data's own pre-roll: the override leaves the edit data's physics segment in one undo "
          "step, and the four cells in effect are the profile's segment again. Edit data that declares no "
          "pre-roll already reads the profile without moving anything")

}
}
