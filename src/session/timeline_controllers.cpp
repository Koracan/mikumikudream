#include "session/timeline.h"
#include "core/edit_data_write.h"

#include "eval/ik_constraint_graph.h"
#include "eval/ik_derive.h"
#include "eval/ik_generate.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"

#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace session {
namespace {

bool same_position(const Vec3 &a, const Vec3 &b) { return a.x == b.x && a.y == b.y && a.z == b.z; }

std::string refused_side_lines(const IkControllerPlan &plan) {
    std::string text;
    for (const GeneratedArmChain &chain : plan.chains) {
        if (chain.usable)
            continue;
        text += (text.empty() ? "" : "; ") + chain.side + ": " + chain.refusal;
    }
    return text;
}

std::string chain_line(const GeneratedArmChain &chain) {
    return chain.side + ": " + chain.arm_name + " -> " + chain.elbow_name + " -> " + chain.wrist_name +
           (chain.twist_names.empty()
                ? std::string()
                : (" (the twist bone(s) " + chain.twist_names.front() + " stay out of the chain)"));
}

}

bool TimelineSession::build_controllers_from_model(std::size_t index, bool force, IkControllerBuildReport *report,
                                                   std::string *problem) {
    const auto fail = [problem](const std::string &message) {
        if (problem != nullptr)
            *problem = message;
        return false;
    };
    if (problem != nullptr)
        problem->clear();
    if (edit_.models() == 0)
        return fail("build_controllers: refusing: this session holds no model instance, so there is no skeleton to"
                    " recognize a chain in - nothing was written");
    const ModelAsset *asset = asset_of(index);
    const ModelValue *held = edit_.model_at(index);
    if (asset == nullptr || held == nullptr)
        return fail("build_controllers: refusing: there is no model " + std::to_string(index) + " in this session (" +
                    std::to_string(edit_.models()) +
                    " model instance(s)) - controllers are generated for the model the request names, and an out of"
                    " range index is not read as model 0; nothing was written");

    std::vector<IkConstraint> derived;
    IkDeriveReport derived_report;
    std::string derive_error;
    if (!ik_derive_constraints(asset->skeleton, derived, derived_report, derive_error) &&
        derived_report.ik_bones != 0) {
        return fail("build_controllers: this model's own PMX IK cannot be turned into a constraint graph:" +
                    derive_error + " - nothing was written");
    }

    IkControllerPlan plan;
    ik_plan_controllers(asset->skeleton, held->motion(), derived, plan);
    if (plan.usable == 0)
        return fail("build_controllers: refusing: no chain of this model could be recognized, so nothing was"
                    " generated (" +
                    refused_side_lines(plan) + ") - nothing was written");

    //   名字冲突在写之前问清：控制器名是 ASCII 的固定拼法，且一根骨都不许叫这个名字；同名轨道带键时更不许
    //   顶掉它（生成绝不改动作）。
    std::vector<const ControllerTrackValue *> reuse(plan.tracks.size(), nullptr);
    std::vector<char> replace(plan.tracks.size(), 0);
    for (std::size_t i = 0; i < plan.tracks.size(); i++) {
        const ControllerTrack &wanted = plan.tracks[i];
        const BoneIndex bone = asset->skeleton.find(wanted.name);
        if (bone >= 0) {
            return fail("build_controllers: refusing: the generated controller name '" + wanted.name +
                        "' is also the name of a bone of this model ('" +
                        asset->skeleton.bones[static_cast<std::size_t>(bone)].name +
                        "'). A controller whose name is a bone's name has its value in that bone's key, so this name"
                        " cannot carry a controller - and this action does not rename it behind your back; nothing"
                        " was written");
        }
        const ControllerTrackValue *existing = find_controller_track(held->motion(), wanted.name);
        if (existing == nullptr)
            continue;
        if (!existing->keyframes.empty()) {
            return fail("build_controllers: refusing: the motion already holds a controller named '" + wanted.name +
                        "' with " + std::to_string(existing->keyframes.size()) +
                        " key(s). Generation never writes keys and never drops them: replacing that track would"
                        " change the action - nothing was written");
        }
        if (existing->parent_bone == wanted.parent_bone && same_position(existing->rest, wanted.rest)) {
            reuse[i] = existing;
            continue;
        }
        if (!force) {
            return fail("build_controllers: refusing: the motion already holds a controller named '" + wanted.name +
                        "' captured in a different place (parent bone '" +
                        (existing->parent_bone.empty() ? std::string("(the world)") : existing->parent_bone) +
                        "', rest " + std::to_string(static_cast<double>(existing->rest.x)) + "," +
                        std::to_string(static_cast<double>(existing->rest.y)) + "," +
                        std::to_string(static_cast<double>(existing->rest.z)) +
                        "). Ask for force to replace it as ONE undoable action - nothing was written");
        }
        replace[i] = 1;
    }

    IkConstraintGraph built;
    ik_constraint_graph_capture_model(built, asset->skeleton, asset->name);
    built.constraints = derived;
    for (const IkConstraint &constraint : plan.constraints)
        built.constraints.push_back(constraint);
    const std::string after = ik_constraint_graph_to_text(built);
    //   比的是文档自己那一格，不是读者按需拿到的那半张图：文档里没有图时这一笔是"写进去"，不是"覆盖"。
    const GraphValue *held_graph = graph_of(index);
    const bool the_document_holds_one = held_graph != nullptr && held_graph->present();
    const std::string before = the_document_holds_one ? held_graph->text() : std::string();
    const std::string source_before = the_document_holds_one ? held_graph->source() : std::string();
    const std::string origin_before = the_document_holds_one && !held_graph->origin().empty()
                                          ? held_graph->origin()
                                          : std::string(kIkGraphOriginNone);
    //   派生是确定性的：手上这份图与「派生 + 这一批合成」比一次文本就够。不一样就点名拒绝，显式的强制才覆盖。
    const bool differs = the_document_holds_one && (after != before);
    if (differs && !force) {
        return fail("build_controllers: refusing: the graph held for '" + asset->name +
                    "' is not the one a derivation from it plus these generated chains produces. Something was"
                    " changed after the last derivation, and"
                    " this action would replace it with nothing left to say it was there (the graph is not in any"
                    " file yet unless the project was saved). Ask for force to replace it as ONE undoable action -"
                    " nothing was written");
    }

    //   装进去之前先对一次账：模型那一侧（骨数、骨名、控制器名解不解得开）在「计划中的那些控制器已经在那里」
    //   的那一份模型上看一遍，这样写下去的那一步不会在中途才发现对不上。
    EditGesture gesture(undo_stack_, edit_, "build-controllers");
    EditData next = edit_;
    std::vector<EditDelta> deltas;
    std::vector<std::string> created;
    for (std::size_t i = 0; i < plan.tracks.size(); i++) {
        if (reuse[i] != nullptr)
            continue;
        std::string track_problem;
        if (replace[i] != 0) {
            EditDelta dropped;
            next = drop_the_controller_track_named(next, ControllerTrackDrop{index, plan.tracks[i].name}, &dropped,
                                                   &track_problem);
            if (!track_problem.empty()) {
                return fail("build_controllers: " + track_problem + " - nothing was written");
            }
            deltas.push_back(dropped);
        }
        ControllerKeyWrite write;
        write.model = index;
        write.name = plan.tracks[i].name;
        write.has_track = true;
        write.parent_bone = plan.tracks[i].parent_bone;
        write.rest = plan.tracks[i].rest;
        write.frame = -1;
        EditDelta made;
        next = write_a_controller_key(next, write, &made, nullptr, &track_problem);
        if (!track_problem.empty()) {
            return fail("build_controllers: " + track_problem + " - nothing was written");
        }
        deltas.push_back(made);
        created.push_back(plan.tracks[i].name);
    }

    //   Reconcile before landing: the model side (bone count, bone names, whether the controller names resolve) is
    //   looked at on the value that already carries these controller tracks, so the write cannot fail halfway.
    const MotionValue *probe = next.motion_of(index);
    std::string match_error;
    if (probe == nullptr ||
        !ik_constraint_graph_matches_model(built, asset->skeleton, asset->name, *probe, match_error)) {
        return fail("build_controllers: the graph this action would install does not match '" + asset->name +
                    "': " + match_error + " - nothing was written");
    }
    GraphWrite graph_write;
    graph_write.model = index;
    graph_write.present = true;
    graph_write.text = after;
    graph_write.source = kIkGraphOriginController;
    graph_write.origin = kIkGraphOriginController;
    {
        std::string graph_problem;
        EditDelta made;
        next = write_the_graph(next, graph_write, &made, &graph_problem);
        if (!graph_problem.empty()) {
            return fail("build_controllers: the graph this action built cannot be installed into this session:" +
                        graph_problem + " - nothing was written");
        }
        deltas.push_back(made);
    }
    //   The value lands once, through the one place; every write door's delta goes to the one history the same call
    //   opened. The last delta rides with the landing and the rest are recorded beside it.
    for (std::size_t index = 0; index + 1 < deltas.size(); index++)
        undo_stack_.record(deltas[index]);
    take_the_edit(std::move(next), deltas.back());

    if (report != nullptr) {
        report->constraints = built.constraints.size();
        report->derived = derived.size();
        report->generated = plan.constraints.size();
        report->chains = plan.usable;
        report->controllers = created;
        report->refused.clear();
        for (const GeneratedArmChain &chain : plan.chains) {
            if (chain.usable)
                report->chain_lines.push_back(chain_line(chain));
            else
                report->refused.push_back(chain.side + ": " + chain.refusal);
        }
        report->replaced_a_different_graph = differs;
        report->forced = force && differs;
        report->source = kIkGraphOriginController;
    }
    log_.push_back("[INFO] timeline: controllers were built from the bone names and the hierarchy of '" + asset->name +
                   "': " + std::to_string(plan.constraints.size()) + " generated constraint(s) over " +
                   std::to_string(plan.usable) + " chain(s), " + std::to_string(created.size()) +
                   " controller(s) created, " + std::to_string(derived.size()) +
                   " constraint(s) derived from the model's own IK left as they were; every generated constraint"
                   " says source=controller" +
                   (differs ? std::string(" (the graph it replaced was not the derived one, and force was asked for)")
                            : std::string()) +
                   "; one undo step puts back the graph and the controller tracks this session held before");
    return true;
}

}
}
