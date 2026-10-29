#include "eval/ik_cli_text.h"
#include "eval/ik_constraint_graph.h"
#include "eval/ik_pose.h"
#include "eval/internal_ik.h"
#include "eval/skeleton_evaluator.h"
#include "io/pmx_reader.h"
#include "io/text_encoding.h"
#include "io/vmd_reader.h"
#include "operators/registry.h"

#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string>
#include <vector>

namespace mmdm {
namespace {

OperatorResult fail(const std::string &message) {
    OperatorResult result;
    result.ok = false;
    const std::string line = log_line(LogLevel::Fail, message);
    result.log.push_back(line);
    std::cerr << line << std::endl;
    return result;
}

//   模型自带的那根 IK 骨就是这条链的控制器（它同时是一根形变骨，值住在它的骨键里）。
//   找不到就是这条链模型没有 IK：那时目标落在末端骨上（旧语义），由调用点兜底。
BoneIndex ik_bone_targeting(const DeformSkeleton &skeleton, BoneIndex end_bone) {
    for (const Bone &bone : skeleton.bones) {
        if (!bone.ik.enabled)
            continue;
        if (bone.ik.target == end_bone)
            return bone.index;
    }
    return -1;
}

bool write_text_file(const std::string &path, const std::string &text, std::string &error) {
    std::ofstream file(std::filesystem::path(io::utf8_to_wide(path)), std::ios::binary | std::ios::trunc);
    if (!file) {
        error = "cannot open for writing: " + path;
        return false;
    }
    if (!text.empty())
        file.write(text.data(), static_cast<std::streamsize>(text.size()));
    file.close();
    if (!file) {
        error = "write failed: " + path;
        return false;
    }
    return true;
}

}

Operator make_fk_to_ik_operator() {
    Operator op{"fk_to_ik", {kWayExecute, false, false, OperatorVisibility::Visible, true}};
    op.summary = "build an IK constraint graph for a motion's bone chain without changing a single key";
    op.params = {
        {"model", true, "PMX/PMD file to read (the chain needs the bone hierarchy and the rest origins)", "",
         ParamType::Text},
        {"motion", false,
         "VMD motion file to read (optional; it is only read, for the probe at frame 0 and for the last-frame report). Without it the probe starts from the rest pose",
         "", ParamType::Text},
        {"chain", true, "the constraint's bones from root to tip, comma separated names or indices (e.g. hip,knee)", "",
         ParamType::Text},
        {"end", true, "the chain's end bone (the effector, e.g. ankle); it must be a descendant of the last chain link",
         "", ParamType::Text},
        {"goal", false,
         "default goal point in world coordinates (MMD units) as x,y,z; give at most one of --goal and --goal_bone", "",
         ParamType::Numbers},
        {"goal_bone", false,
         "default goal bone: its world position becomes the goal point. Giving neither means the goal is the model's own IK bone that drives this chain (that bone IS the controller: this motion's key on it is what makes a frame driven), or, for a chain the model has no IK for, the end bone itself",
         "", ParamType::Text},
        {"limits", false,
         "per link limit boxes in degrees: semicolon separated bone=lx,ly,lz,ux,uy,uz (three lower bounds then three upper bounds) or bone=off. Naming a bone outside the chain is refused",
         "", ParamType::Text},
        {"iterations", false, "solver iterations (default 40); our own number, it does not have to match PMX", "",
         ParamType::Integer},
        {"bindings", true,
         "write the constraint graph here. It is this tool's own project file (never a PMX or VMD), and deleting it changes nothing: collapsing without it hands the source motion back verbatim",
         "", ParamType::Text},
    };
    op.execute = [](const Params &params) -> OperatorResult {
        OperatorResult result;
        const auto param = [&params](const char *name) -> std::string {
            const auto it = params.find(name);
            return it == params.end() ? std::string() : it->second;
        };
        const auto info = [&result](const std::string &text) { result.log.push_back(log_line(LogLevel::Info, text)); };

        const std::string model_path = param("model");
        if (model_path.empty())
            return fail("fk_to_ik requires --model <pmx>");
        const std::string chain_text = param("chain");
        if (chain_text.empty())
            return fail("fk_to_ik requires --chain <root bone, ..., tip bone>");
        const std::string end_text = param("end");
        if (end_text.empty())
            return fail("fk_to_ik requires --end <bone>");
        const std::string bindings_path = param("bindings");
        if (bindings_path.empty()) {
            return fail(
                "fk_to_ik requires --bindings <path>: the conversion's only product is the constraint graph "
                "(this operator deliberately has no --output, so 'it only builds constraints and never rewrites "
                "a FK value' cannot be violated through a flag)");
        }
        long long iterations = 40;
        if (!param("iterations").empty() && !ik_parse_int(param("iterations"), iterations)) {
            return fail("--iterations must be an integer, got '" + param("iterations") + "'");
        }
        if (iterations < 1 || iterations > 100000) {
            return fail("--iterations must be in [1, 100000], got " + std::to_string(iterations));
        }
        const bool have_goal = !ik_trim(param("goal")).empty();
        const bool have_goal_bone = !ik_trim(param("goal_bone")).empty();
        if (have_goal && have_goal_bone) {
            return fail("give at most one of --goal <x,y,z> and --goal_bone <bone> (both were given; there is no "
                        "defensible winner between an explicit point and a bone)");
        }
        Vec3 goal_position;
        if (have_goal) {
            std::string parse_error;
            if (!ik_parse_triple(param("goal"), goal_position, parse_error))
                return fail("--goal: " + parse_error);
        }

        ModelInstance model;
        std::string error;
        LoadStats load_stats;
        if (!load_model_file(model_path, model, error, &load_stats)) {
            return fail("cannot read model '" + model_path + "': " + error);
        }
        const DeformSkeleton &skeleton = model.skeleton();
        if (skeleton.bones.empty()) {
            return fail("model '" + model_path + "' has no bones: there is no chain to constrain");
        }

        IkConstraint constraint;
        constraint.name = "cli";
        constraint.iteration_count = static_cast<int>(iterations);
        for (const std::string &token : ik_split(chain_text, ',')) {
            if (ik_trim(token).empty())
                return fail("--chain has an empty entry: '" + chain_text + "'");
            IkConstraintLink link;
            link.bone = ik_resolve_bone(skeleton, token, error);
            if (link.bone < 0)
                return fail("--chain: " + error);
            link.bone_name = skeleton.bones[static_cast<std::size_t>(link.bone)].name;
            constraint.links.push_back(link);
        }
        constraint.end_bone = ik_resolve_bone(skeleton, end_text, error);
        if (constraint.end_bone < 0)
            return fail("--end: " + error);
        constraint.end_name = skeleton.bones[static_cast<std::size_t>(constraint.end_bone)].name;
        std::string goal_source;
        if (have_goal_bone) {
            constraint.goal_kind = IkGoalKind::kBone;
            constraint.goal_bone = ik_resolve_bone(skeleton, param("goal_bone"), error);
            if (constraint.goal_bone < 0)
                return fail("--goal_bone: " + error);
            goal_source = "goal_bone";
        } else if (have_goal) {
            constraint.goal_kind = IkGoalKind::kPoint;
            constraint.goal_bone = -1;
            constraint.goal_position = goal_position;
            goal_source = "explicit";
        } else {
            constraint.goal_kind = IkGoalKind::kBone;
            constraint.goal_bone = ik_bone_targeting(skeleton, constraint.end_bone);
            constraint.goal_position = Vec3{};
            goal_source = constraint.goal_bone >= 0 ? "model_ik_bone" : "snapshot_end_bone";
            if (constraint.goal_bone < 0)
                constraint.goal_bone = constraint.end_bone;
        }
        if (constraint.goal_kind == IkGoalKind::kBone)
            constraint.goal_bone_name = skeleton.bones[static_cast<std::size_t>(constraint.goal_bone)].name;
        constraint.source = IkConstraintSource::kModel;
        if (!param("limits").empty() && !ik_parse_limits(skeleton, param("limits"), constraint, error)) {
            return fail("--limits: " + error);
        }

        std::string chain_readable;
        for (std::size_t k = 0; k < constraint.links.size(); k++) {
            chain_readable += (k == 0 ? "" : ",") + constraint.links[k].bone_name + "(" +
                              std::to_string(constraint.links[k].bone) + ")";
        }
        char buffer[1024];
        std::snprintf(buffer, sizeof(buffer), "fk_to_ik: model='%s' (%zu bones) motion='%s' iterations=%lld",
                      model.name.c_str(), skeleton.bones.size(),
                      param("motion").empty() ? "(none)" : param("motion").c_str(), iterations);
        info(buffer);
        std::snprintf(buffer, sizeof(buffer),
                      "fk_to_ik.constraint: name=%s chain=%s end=%s(%d) goal_source=%s goal_bone=%d limits=%s",
                      constraint.name.c_str(), chain_readable.c_str(), constraint.end_name.c_str(), constraint.end_bone,
                      goal_source.c_str(), constraint.goal_bone,
                      param("limits").empty() ? "(none)" : param("limits").c_str());
        info(buffer);

        Motion camera_motion;
        bool has_motion = false;
        const std::string motion_path = param("motion");
        if (!motion_path.empty()) {
            MotionLoadStats motion_stats;
            if (!load_motion_file(motion_path, model, camera_motion, error, &motion_stats)) {
                return fail("cannot read motion '" + motion_path + "': " + error);
            }
            has_motion = true;
            for (const SceneWarning &warning : model.warnings) {
                result.log.push_back(log_line(LogLevel::Warn, warning.code + ": " + warning.message));
            }
            std::snprintf(buffer, sizeof(buffer),
                          "fk_to_ik.motion: path=%s max_frame=%d bone_keys=%zu morph_keys=%zu ik_tracks=%zu "
                          "(opened READ ONLY: the conversion writes exactly one file, the constraint graph)",
                          motion_path.c_str(), model.motion.max_frame, model.motion.bone_keyframe_count(),
                          model.motion.morph_keyframe_count(), model.motion.ik_tracks.size());
            info(buffer);
        }

        std::vector<IkBoneTransform> probe_initial;
        if (has_motion) {
            Scene scene;
            scene.timeline.start = 0;
            scene.timeline.end = 0;
            scene.timeline.fps = kTimelineFPS;
            scene.models.push_back(model);
            SkeletonEvaluator evaluator(nullptr, 1, std::string());
            evaluator.evaluate(scene, 0);
            if (evaluator.results().empty() || evaluator.results().front().bones.size() != skeleton.bones.size()) {
                return fail("the evaluator did not produce one world transform per bone for frame 0 of '" +
                            motion_path + "': the probe (and every later solve) needs the frame's source FK pose");
            }
            probe_initial = ik_world_pose_from_evaluation(evaluator.results().front().bones);
        } else {
            probe_initial = ik_rest_world_pose(skeleton);
        }
        IkSolveResult probe;
        const bool probe_ran = solve_internal_ik(skeleton, constraint, probe_initial, IkPole{}, probe);
        if (!probe_ran) {
            std::string detail;
            for (const IkSolveWarning &warning : probe.warnings) {
                detail += (detail.empty() ? "" : "; ") + warning.code + ": " + warning.message;
            }
            return fail("the constraint is not usable on this model/motion (" + detail +
                        "): the conversion refuses to write a constraint graph the solver cannot even run "
                        "(nothing was written)");
        }
        std::snprintf(
            buffer, sizeof(buffer),
            "fk_to_ik.probe: frame=0 initial=%s outcome=%s residual=%.9g zero_displacement=%s chain_length=%.9g "
            "(a DRY solve: the result is written nowhere -- the conversion's product is the constraint graph, "
            "not a pose)",
            has_motion ? "source_fk_pose" : "rest_pose", ik_solve_outcome_name(probe.outcome),
            static_cast<double>(probe.residual), probe.zero_displacement ? "true" : "false",
            static_cast<double>(probe.chain_length));
        info(buffer);
        for (const IkSolveWarning &warning : probe.warnings) {
            result.log.push_back(log_line(LogLevel::Warn, warning.code + ": " + warning.message));
        }

        IkConstraintGraph graph;
        ik_constraint_graph_capture_model(graph, model);
        graph.constraints.push_back(constraint);
        const std::string text = ik_constraint_graph_to_text(graph);
        if (!write_text_file(bindings_path, text, error)) {
            return fail("cannot write the constraint graph '" + bindings_path + "': " + error);
        }
        info("fk_to_ik.keys: frames=0 | a frame is driven by a controller when this motion carries that "
             "controller's key, and the conversion writes no motion byte at all, so convert-then-collapse hands the "
             "source motion back byte for byte");
        std::snprintf(buffer, sizeof(buffer),
                      "fk_to_ik.graph: wrote %s (%zu bytes, %zu constraint(s), %zu chain link(s), source=model)",
                      bindings_path.c_str(), text.size(), graph.constraints.size(), constraint.links.size());
        info(buffer);
        std::snprintf(buffer, sizeof(buffer),
                      "fk_to_ik: %zu internal IK constraint(s) over %zu bone(s); no motion byte "
                      "was written",
                      graph.constraints.size(), constraint.links.size());
        result.log.push_back(log_line(LogLevel::Ok, buffer));
        return result;
    };
    return op;
}

}
