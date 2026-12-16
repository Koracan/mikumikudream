#include "operators/edit_writes_internal.h"
#include "operators/door_internal.h"

#include "session/edit_data_write.h"
#include "core/project_value.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "operators/derived_store.h"
#include "operators/text_lists.h"
#include "operators/values.h"
#include "physics/physics_profile_load.h"
#include "io/text_spelling.h"
#include "operators/param.h"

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

//   The edit data's own two physics cells: which profile it stands on from here on, whether the stepper runs, and the
//   substep count that resolves to.
void ProfileReport::write(OperatorData data) const {
    data.key("profile").text(profile);
    data.key("stepper").truth(stepper);
    data.key("substeps").integer(static_cast<long long>(substeps));
    data.when(changed).key("written").truth(true);
    data.when(!changed).key("no_op").truth(true);
}

void PhysicsReport::write(OperatorData data) const {
    data.key("on").truth(on);
    data.key("profile").text(profile);
    data.key("substeps").integer(static_cast<long long>(substeps));
    data.when(changed).key("written").truth(true);
    data.when(!changed).key("no_op").truth(true);
}

//   The four cells in effect and where they come from: what the reading of the edit data's own pre-roll answers, whether
//   the call moved the edit data or found it already saying this.
void PrerollReport::write(OperatorData data) const {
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
    data.when(changed).key("written").truth(true);
    data.when(!changed).key("no_op").truth(true);
}

//   ---- the edit data's own two physics cells: the profile name and whether the stepper runs ---------------------
AnswerWith<EditData> profile_put(const op::set_profile &params, ReportTo<ProfileReport> output, const EditData &edit,
                                 const session::View &, const session::EditStack &) {
    const std::string op = "set_profile";
    const std::string named = params.profile ? std::string(*params.profile) : std::string();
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
    output(ProfileReport{profile, physics, substeps, changed});
    if (!changed)
        return an_answer_that_moved_nothing(edit);
    return an_answer(std::move(written));
}

AnswerWith<EditData> physics_switched(const op::_switch_physics &params, ReportTo<PhysicsReport> output,
                                      const EditData &edit, const session::View &, const session::EditStack &) {
    const std::string op = "_switch_physics";
    const bool on = *params.on;
    const ProjectSessionOptions &options = edit.project().session();
    if (options.physics == on) {
        output(PhysicsReport{on, options.profile, options.substeps, false});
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
    output(PhysicsReport{on, options.profile, substeps, true});
    return an_answer(a_project_written(edit, project));
}

//   ---- the edit data's own pre-roll: four cells landing whole, and the one call that drops them again ------------
namespace {

//   The four cells one call names, read in full before anything lands: the start is one of the three names, a length is
//   a whole number of physics steps and cannot be negative, and the curve is the four whole numbers of a key's curve.
//   The refusal names the parameter it refused, and a call refused here wrote nothing at all.
bool preroll_a_call_names(const std::string &op, const op::set_preroll &params, PhysicsPrerollSettings *out,
                          std::string *why) {
    const std::string named{*params.seed};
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
    const char *const names[2] = {"blend_steps", "hold_steps"};
    const long long asked_lengths[2] = {*params.blend_steps, *params.hold_steps};
    int steps[2] = {0, 0};
    for (int at = 0; at < 2; at++) {
        const long long asked = asked_lengths[at];
        if (asked < 0 || asked > most) {
            *why = TextBuilder()
                       .literal(op)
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
AnswerWith<EditData> preroll_written(const op::set_preroll &params, ReportTo<PrerollReport> output,
                                     const EditData &edit, const session::View &, const session::EditStack &) {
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
    output(PrerollReport{resolved_preroll(written.value), changed});
    if (!changed)
        return an_answer_that_moved_nothing(edit);
    return an_answer(std::move(written));
}

//   The edit data's pre-roll dropped again: the override goes, so the effective value is the profile's own segment from
//   here on. Edit data that declared none is already there and moves nothing.
AnswerWith<EditData> preroll_reset(const op::reset_preroll &, ReportTo<PrerollReport> output, const EditData &edit,
                                   const session::View &, const session::EditStack &) {
    const bool declared = edit.project().preroll().overridden;
    WrittenEdit written = a_project_written(edit, project_with_preroll(edit.project(), PrerollOverride{}));
    output(PrerollReport{resolved_preroll(written.value), declared});
    if (!declared)
        return an_answer_that_moved_nothing(edit);
    return an_answer(std::move(written));
}
MMDM_BIND(set_profile, profile_put, nullptr, declare_report<Report>,
          "put this session on the profile this call names: the name lands in the edit data's own cell,"
          " together with the substep count the profile resolves to and whether the stepper runs; a name"
          " that cannot be resolved is refused by name; no_op when the edit data already stood on that"
          " profile with that substep count, written when it moved")

MMDM_BIND(
    _switch_physics, physics_switched, nullptr, declare_report<Report>,
    "switch the edit data's physics cell in place: on runs the named profile, off runs none. Asking for"
    " the state it already has changes nothing and is not an error, and the profile's name is always"
    " the real name; no_op when the edit data's physics cell already stood where the call puts it, written when it"
    " turned")

MMDM_BIND(
    set_preroll, preroll_written, nullptr, declare_report<Report>,
    "declare this edit data's own pre-roll. The four cells land"
    " together in the edit data's physics segment and override the profile's segment whole, so they travel with the"
    " project file, they are one step of the undo record, and the edit data counts as unsaved from here on. seed is"
    " one of the three starts, a length is a whole number of physics steps (0 and 0 is off), and curve is the four"
    " whole numbers of a key's curve (0..127). Every one of them is checked before anything lands: a call that names"
    " a value outside those ranges is refused by name, writes not one byte, and says which parameter it refused. Its"
    " data answers the four cells in effect, where they come from (profile or document) and whether this call moved"
    " the edit data (written, or no_op when the edit data already declared exactly these cells)")

MMDM_BIND(
    reset_preroll, preroll_reset, nullptr, declare_report<Report>,
    "drop this edit data's own pre-roll: the override leaves the edit data's physics segment in one step of the undo"
    " record, and the four cells in effect are the profile's segment again, which is what the reading's source says."
    " Edit data that declares no pre-roll already reads the profile and answers no_op without moving anything. Its"
    " data answers the same four cells and source set_preroll answers")

}
}
