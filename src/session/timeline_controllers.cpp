#include "session/timeline.h"

#include "eval/ik_constraint_graph.h"
#include "eval/ik_derive.h"
#include "eval/ik_generate.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"

#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {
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
    if (scene_.models.empty())
        return fail("build_controllers: refusing: this session holds no model instance, so there is no skeleton to"
                    " recognize a chain in - nothing was written");
    if (index >= scene_.models.size())
        return fail("build_controllers: refusing: there is no model " + std::to_string(index) + " in this session (" +
                    std::to_string(scene_.models.size()) +
                    " model instance(s)) - controllers are generated for the model the request names, and an out of"
                    " range index is not read as model 0; nothing was written");

    ModelInstance &model = scene_.models[index];

    std::vector<IkConstraint> derived;
    IkDeriveReport derived_report;
    std::string derive_error;
    if (!ik_derive_constraints(model.skeleton, derived, derived_report, derive_error) && derived_report.ik_bones != 0) {
        return fail("build_controllers: this model's own PMX IK cannot be turned into a constraint graph:" +
                    derive_error + " - nothing was written");
    }

    IkControllerPlan plan;
    ik_plan_controllers(model, derived, plan);
    if (plan.usable == 0)
        return fail("build_controllers: refusing: no chain of this model could be recognized, so nothing was"
                    " generated (" +
                    refused_side_lines(plan) + ") - nothing was written");

    //   名字冲突在写之前问清：控制器名是 ASCII 的固定拼法，且一根骨都不许叫这个名字；同名轨道带键时更不许
    //   顶掉它（生成绝不改动作）。
    std::vector<const ControllerTrack *> reuse(plan.tracks.size(), nullptr);
    std::vector<char> replace(plan.tracks.size(), 0);
    for (std::size_t i = 0; i < plan.tracks.size(); i++) {
        const ControllerTrack &wanted = plan.tracks[i];
        const BoneIndex bone = model.skeleton.find(wanted.name);
        if (bone >= 0) {
            return fail("build_controllers: refusing: the generated controller name '" + wanted.name +
                        "' is also the name of a bone of this model ('" +
                        model.skeleton.bones[static_cast<std::size_t>(bone)].name +
                        "'). A controller whose name is a bone's name has its value in that bone's key, so this name"
                        " cannot carry a controller - and this action does not rename it behind your back; nothing"
                        " was written");
        }
        const ControllerTrack *existing = find_controller_track(model.motion, wanted.name);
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
    ik_constraint_graph_capture_model(built, model);
    built.constraints = derived;
    for (const IkConstraint &constraint : plan.constraints)
        built.constraints.push_back(constraint);
    const std::string after = ik_constraint_graph_to_text(built);
    const std::string before = ik_graph_text(index);
    const std::string source_before = ik_graph_source(index);
    const std::string origin_before = ik_graph_origin(index);
    //   派生是确定性的：手上这份图与「派生 + 这一批合成」比一次文本就够。不一样就点名拒绝，显式的强制才覆盖。
    const bool differs = has_ik_graph(index) && (after != before);
    if (differs && !force) {
        return fail("build_controllers: refusing: the graph held for '" + model.name +
                    "' is not the one a derivation from it plus these generated chains produces. Something was"
                    " changed after the last derivation, and"
                    " this action would replace it with nothing left to say it was there (the graph is not in any"
                    " file yet unless the project was saved). Ask for force to replace it as ONE undoable action -"
                    " nothing was written");
    }

    //   装进去之前先对一次账：模型那一侧（骨数、骨名、控制器名解不解得开）在「计划中的那些控制器已经在那里」
    //   的那一份模型上看一遍，这样写下去的那一步不会在中途才发现对不上。
    std::string match_error;
    {
        ModelInstance probe;
        probe.name = model.name;
        probe.skeleton = model.skeleton;
        probe.motion.controller_tracks = model.motion.controller_tracks;
        for (std::size_t i = 0; i < plan.tracks.size(); i++) {
            if (reuse[i] != nullptr)
                continue;
            if (replace[i] != 0) {
                for (std::size_t k = 0; k < probe.motion.controller_tracks.size(); k++) {
                    if (probe.motion.controller_tracks[k].name != plan.tracks[i].name)
                        continue;
                    probe.motion.controller_tracks.erase(probe.motion.controller_tracks.begin() +
                                                         static_cast<std::ptrdiff_t>(k));
                    break;
                }
            }
            probe.motion.controller_tracks.push_back(plan.tracks[i]);
        }
        if (!ik_constraint_graph_matches_model(built, probe, match_error)) {
            return fail("build_controllers: the graph this action would install does not match '" + model.name +
                        "': " + match_error + " - nothing was written");
        }
    }

    EditGesture gesture(undo_stack_, "build-controllers");
    const std::vector<ControllerTrack> tracks_before = model.motion.controller_tracks;
    std::vector<EditDelta> deltas;
    std::vector<std::string> created;
    for (std::size_t i = 0; i < plan.tracks.size(); i++) {
        if (reuse[i] != nullptr)
            continue;
        EditDelta delta;
        delta.kind = EditDeltaKind::ControllerKeys;
        delta.controller.model = index;
        delta.controller.name = plan.tracks[i].name;
        delta.controller.had_track = replace[i] != 0;
        delta.controller.has_track = true;
        delta.controller.parent_bone_after = plan.tracks[i].parent_bone;
        delta.controller.rest_after = plan.tracks[i].rest;
        if (replace[i] != 0) {
            for (std::size_t k = 0; k < model.motion.controller_tracks.size(); k++) {
                if (model.motion.controller_tracks[k].name != plan.tracks[i].name)
                    continue;
                delta.controller.parent_bone_before = model.motion.controller_tracks[k].parent_bone;
                delta.controller.rest_before = model.motion.controller_tracks[k].rest;
                model.motion.controller_tracks.erase(model.motion.controller_tracks.begin() +
                                                     static_cast<std::ptrdiff_t>(k));
                break;
            }
        }
        const ControllerTrackCreate made =
            add_controller_track(model.motion, plan.tracks[i].name, plan.tracks[i].parent_bone, plan.tracks[i].rest);
        if (!made.ok) {
            model.motion.controller_tracks = tracks_before;
            return fail(made.message + " - nothing was written");
        }
        created.push_back(plan.tracks[i].name);
        deltas.push_back(delta);
    }

    std::string install_error;
    if (!set_ik_graph_text(index, after, kIkGraphOriginController, kIkGraphOriginController, &install_error)) {
        model.motion.controller_tracks = tracks_before;
        return fail("build_controllers: the graph this action built cannot be installed into this session:" +
                    install_error + " - nothing was written");
    }

    IkGraphDelta image;
    image.model = index;
    image.source_before = source_before;
    image.source_after = kIkGraphOriginController;
    image.origin_before = origin_before;
    image.origin_after = kIkGraphOriginController;
    image.graph_before = before;
    image.graph_after = after;
    EditDelta graph_delta;
    graph_delta.kind = EditDeltaKind::IkGraph;
    graph_delta.graph_image = std::move(image);
    deltas.push_back(std::move(graph_delta));
    for (const EditDelta &delta : deltas)
        undo_stack_.record(delta);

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
    log_.push_back("[INFO] timeline: controllers were built from the bone names and the hierarchy of '" + model.name +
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
