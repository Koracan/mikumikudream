#include "operators/edit_writes_internal.h"

#include "session/edit_data_write.h"
#include "core/project_value.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "operators/derived_store.h"
#include "operators/text_lists.h"
#include "operators/values.h"
#include "physics/physics_profile_load.h"
#include "io/text_spelling.h"

#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

//   The edit data's own two physics cells: which profile it stands on from here on, whether the stepper runs, and the
//   substep count that resolves to.
void write_profile_data(OperatorData &data, const std::string &profile, bool stepper, int substeps, bool changed) {
    data.key("profile").text(profile);
    data.key("stepper").truth(stepper);
    data.key("substeps").integer(static_cast<long long>(substeps));
    if (changed)
        data.key("written").truth(true);
    else
        data.key("no_op").truth(true);
}

void write_physics_data(OperatorData &data, bool on, const std::string &profile, int substeps, bool changed) {
    data.key("on").truth(on);
    data.key("profile").text(profile);
    data.key("substeps").integer(static_cast<long long>(substeps));
    if (changed)
        data.key("written").truth(true);
    else
        data.key("no_op").truth(true);
}

//   The four cells in effect and where they come from: what the reading of the edit data's own pre-roll answers, whether
//   the call moved the edit data or found it already saying this.
void write_preroll_data(OperatorData &data, const ResolvedPreroll &preroll, bool changed) {
    data.key("seed").text(preroll_seed_name(preroll.settings.seed));
    data.key("blend_steps").integer(static_cast<long long>(preroll.settings.blend_steps_in_effect()));
    data.key("hold_steps").integer(static_cast<long long>(preroll.settings.hold_steps));
    data.key("curve").begin_array();
    data.integer(static_cast<long long>(preroll.settings.curve.x1));
    data.integer(static_cast<long long>(preroll.settings.curve.y1));
    data.integer(static_cast<long long>(preroll.settings.curve.x2));
    data.integer(static_cast<long long>(preroll.settings.curve.y2));
    data.end_array();
    data.key("source").text(preroll_source_name(preroll.source));
    if (changed)
        data.key("written").truth(true);
    else
        data.key("no_op").truth(true);
}

//   ---- the edit data's own two physics cells: the profile name and whether the stepper runs ---------------------
AnswerWith<EditData> profile_put(const Params &params, OperatorData data, const EditData &edit, const session::View &,
                                 const session::EditStack &) {
    const std::string op = "set_profile";
    const std::string named{param_text(params, "profile")};
    const bool physics = named != kTheNoPhysicsSpelling;
    const std::string profile = (named.empty() || !physics) ? std::string(kTheDefaultProfileName) : named;
    ProjectValue project = edit.project();
    int substeps = kTheSubstepsWithoutPhysics;
    if (physics) {
        const PhysicsProfileLoad loaded = resolve_physics_profile(profile);
        if (!loaded.ok()) {
            TextBuilder why;
            why.literal(op)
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
    write_profile_data(data, profile, physics, substeps, changed);
    if (!changed)
        return an_answer_that_moved_nothing(edit);
    return an_answer(std::move(written));
}

AnswerWith<EditData> physics_switched(const Params &params, OperatorData data, const EditData &edit,
                                      const session::View &, const session::EditStack &) {
    const std::string op = "_switch_physics";
    const bool on = param_switch(params, "on");
    const ProjectSessionOptions &options = edit.project().session();
    if (options.physics == on) {
        write_physics_data(data, on, options.profile, options.substeps, false);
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
            why.literal(op)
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
    write_physics_data(data, on, options.profile, substeps, true);
    return an_answer(a_project_written(edit, project));
}

//   ---- the edit data's own pre-roll: four cells landing whole, and the one call that drops them again ------------
namespace {

//   The four cells one call names, read in full before anything lands: the start is one of the three names, a length is
//   a whole number of physics steps and cannot be negative, and the curve is the four whole numbers of a key's curve.
//   The refusal names the parameter it refused, and a call refused here wrote nothing at all.
bool preroll_a_call_names(const std::string &op, const Params &params, PhysicsPrerollSettings *out, std::string *why) {
    const std::string named{param_text(params, "seed")};
    PrerollSeed seed = PrerollSeed::RestPose;
    if (!preroll_seed_named(named, &seed)) {
        *why = TextBuilder()
                   .literal(op)
                   .literal(": refusing: seed=")
                   .literal(io::quote(named))
                   .literal(" is not one of ")
                   .literal(preroll_seed_names_text())
                   .literal("; nothing was written, and the four cells this edit data declares are kept as they were")
                   .take();
        return false;
    }
    const long long most = static_cast<long long>(std::numeric_limits<int>::max());
    const char *lengths[2] = {"blend_steps", "hold_steps"};
    int steps[2] = {0, 0};
    for (int at = 0; at < 2; at++) {
        const long long asked = param_integer(params, lengths[at]);
        if (asked < 0 || asked > most) {
            *why = TextBuilder()
                       .literal(op)
                       .literal(": refusing: ")
                       .literal(lengths[at])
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
    const NumbersView given = param_numbers(params, "curve");
    for (std::size_t at = 0; at < numbers.size(); at++)
        numbers[at] = given[at];
    const std::string curve = curve_problem("the pre-roll curve", numbers);
    if (!curve.empty()) {
        *why = TextBuilder()
                   .literal(op)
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
AnswerWith<EditData> preroll_written(const Params &params, OperatorData data, const EditData &edit,
                                     const session::View &, const session::EditStack &) {
    const std::string op = "set_preroll";
    PhysicsPrerollSettings asked;
    std::string why;
    if (!preroll_a_call_names(op, params, &asked, &why))
        return a_refusal(edit, why);
    PrerollOverride declared;
    declared.overridden = true;
    declared.settings = asked;
    WrittenEdit written = a_project_written(edit, project_with_preroll(edit.project(), declared));
    const bool changed = written.value.identity() != edit.identity();
    write_preroll_data(data, resolved_preroll(written.value), changed);
    if (!changed)
        return an_answer_that_moved_nothing(edit);
    return an_answer(std::move(written));
}

//   The edit data's pre-roll dropped again: the override goes, so the effective value is the profile's own segment from
//   here on. Edit data that declared none is already there and moves nothing.
AnswerWith<EditData> preroll_reset(const Params &, OperatorData data, const EditData &edit, const session::View &,
                                   const session::EditStack &) {
    const bool declared = edit.project().preroll().overridden;
    WrittenEdit written = a_project_written(edit, project_with_preroll(edit.project(), PrerollOverride{}));
    write_preroll_data(data, resolved_preroll(written.value), declared);
    if (!declared)
        return an_answer_that_moved_nothing(edit);
    return an_answer(std::move(written));
}

using ProfileWriter = decltype(&profile_put);
using PhysicsWriter = decltype(&physics_switched);
using PrerollWriter = decltype(&preroll_written);
using PrerollReset = decltype(&preroll_reset);
static_assert(writes_of_implementation<ProfileWriter> == Writes{true, false, false});
static_assert(writes_of_implementation<PhysicsWriter> == Writes{true, false, false});
static_assert(writes_of_implementation<PrerollWriter> == Writes{true, false, false});
static_assert(writes_of_implementation<PrerollReset> == Writes{true, false, false});
static_assert(!touches_state_of_implementation<ProfileWriter>);
static_assert(!touches_state_of_implementation<PhysicsWriter>);
static_assert(!touches_state_of_implementation<PrerollWriter>);
static_assert(!touches_state_of_implementation<PrerollReset>);
}
}
