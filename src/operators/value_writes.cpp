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

#include <cmath>
#include <cstddef>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

//   The document's own two physics cells: which profile it stands on from here on, whether the stepper runs, and the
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

//   ---- the document's own two physics cells: the profile name and whether the stepper runs ---------------------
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
            io::TextBuilder why;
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
    const std::string op = "switch_physics";
    const bool on = param_switch(params, "on");
    const ProjectSessionOptions &options = edit.project().session();
    if (options.physics == on) {
        write_physics_data(data, on, options.profile, options.substeps, false);
        return an_answer_that_moved_nothing(edit);
    }
    ProjectValue project = edit.project();
    //   A document with the stepper off stands on the substep count that means "no physics"; a document with it on
    //   stands on the count the profile resolves to.
    int substeps = kTheSubstepsWithoutPhysics;
    if (on) {
        const PhysicsProfileLoad loaded = resolve_physics_profile(options.profile);
        if (!loaded.ok()) {
            io::TextBuilder why;
            why.literal(op)
                .literal(": refusing: on=on asks for the profile ")
                .literal(io::quote(options.profile))
                .literal(" and that profile cannot be used:");
            write_joined(why, loaded.errors, " | ");
            return a_refusal(edit, why.literal(" (the physics cell and the profile the document carries are both kept"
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

using ProfileWriter = decltype(&profile_put);
using PhysicsWriter = decltype(&physics_switched);
static_assert(writes_of_implementation<ProfileWriter> == Writes{true, false, false});
static_assert(writes_of_implementation<PhysicsWriter> == Writes{true, false, false});
static_assert(!touches_state_of_implementation<ProfileWriter>);
static_assert(!touches_state_of_implementation<PhysicsWriter>);
}
}
