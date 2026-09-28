// fk_to_ik 算子（票 08 的「转换」；算子先行：CLI 就是本票唯一的测试缝）：
//
//   mmdm fk_to_ik --model <pmx> [--motion <vmd>] --chain <根,…,末端> --end <骨>
//                 [--goal x,y,z | --goal_bone <骨>] [--limits <spec>] [--iterations N]
//                 --bindings <file.ikgraph>
//
// 语义（ADR-0011 + 票 08 的验收）：
//   * **转换 = 只建立约束**：本算子写出**唯一一个**文件 —— 约束图（工程内文本，格式见
//     ik_constraint_graph.h）。它**不写任何 VMD**（参数表里根本没有 --output），所以「转换只建立约束，
//     不改写链的 FK 值」不是一句承诺，而是**这个算子不存在那条路径**。
//   * 转换之后**逐帧脏标记全空**：没有任何一帧被接管（「未触碰」的定义写在 ik_constraint_graph.h）。
//     于是「转换 → 立刻塌陷」把源动作逐字节抄回去（ADR-0011 的验收，票 08 的验收第 2 条）。
//   * 默认目标是**快照语义**（ADR-0011 的「把 IK 目标放在末端当前位置」）：既不给 --goal 也不给
//     --goal_bone 时 goal_bone = --end，即目标点取**每一帧末端骨自己的世界位置**。因此接管一帧之后、
//     目标原样留在末端上时，解算从源姿态出发一步不动（逐位守得住 ADR-0011）。
//   * **干解一次**（dry probe）：拿该模型 + 该动作在帧 0 的**源 FK 姿态**（没给 --motion 时用静置姿态）
//     解一次，只为把「这条约束在这份资产上跑得起来吗」当场问清楚（链顺序、末端关系由票 07 的求解器裁决）。
//     那次解算的结果**一个字节都不写出**（纯函数，见 internal_ik.h 的行为契约）—— 它不是塌陷，只是一次
//     自检；代价（residual / outcome）顺手打进日志。
//
// rc 语义（与票 07 同一套）：约束非法（链不是「根→末端」、骨头查不到、模型没有骨）⇒ rc=1，且**不写**
// 约束图（宁可不写也不留一份跑不了的约束）；探针给出的「不可达 / 共线停滞」是**有信息的结果**
// （残差就是判定量），不改变 rc。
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

OperatorResult fail(const std::string& message) {
    OperatorResult result;
    result.ok = false;
    const std::string line = log_line(LogLevel::Fail, message);
    result.log.push_back(line);
    std::cerr << line << std::endl;
    return result;
}

// 文本落盘：与 src/io/vmd_file.cpp 的写侧同一条纪律（UTF-8 路径按宽字符解释；二进制写出、不转换换行；
// 同一份内容两次写出逐位相同）。
bool write_text_file(const std::string& path, const std::string& text, std::string& error) {
    std::ofstream file(std::filesystem::path(io::utf8_to_wide(path)), std::ios::binary | std::ios::trunc);
    if (!file) {
        error = "cannot open for writing: " + path;
        return false;
    }
    if (!text.empty()) file.write(text.data(), static_cast<std::streamsize>(text.size()));
    file.close();
    if (!file) {
        error = "write failed: " + path;
        return false;
    }
    return true;
}

}  // namespace

Operator make_fk_to_ik_operator() {
    Operator op;
    op.name = "fk_to_ik";
    op.summary =
        "ticket 08 conversion: build an internal IK constraint graph for a FK motion's chain WITHOUT touching any FK "
        "value -- no VMD is written, the per frame dirty mark stays empty, so convert-then-collapse is byte identical "
        "(ADR-0011); the graph is a project only file (ADR-0010)";
    op.params = {
        {"model", true, true, "PMX/PMD file to read (its bone hierarchy and rest origins are all the constraint needs)"},
        {"motion", false, true,
         "VMD motion file to read (optional; opened READ ONLY and used for the dry probe at frame 0 and for the max "
         "frame report). Without it the probe starts from the rest pose"},
        {"chain", true, true,
         "the constraint's ordered chain, ROOT BONE FIRST: comma separated bone names (or indices), e.g. 'hip,knee'. "
         "The structure is an arbitrary chain; a leg chain is what the fixtures cover"},
        {"end", true, true,
         "the chain's end bone (PMX's 'IK target bone' = effector), e.g. 'ankle'. It must be a descendant of the last "
         "chain link: rotating the chain has to move it"},
        {"goal", false, true,
         "default goal point in world coordinates (MMD units) as 'x,y,z'; giving both --goal and --goal_bone is refused"},
        {"goal_bone", false, true,
         "default goal bone: use ITS world position as the goal point (the MMD 'IK bone' arrangement). Giving NEITHER "
         "--goal nor --goal_bone is the snapshot default: goal_bone = --end, i.e. the target sits on the frame's own "
         "end effector position (ADR-0011)"},
        {"limits", false, true,
         "per link limit boxes in DEGREES: semicolon separated 'bone=lx,ly,lz,ux,uy,uz' (three LOWER bounds then three "
         "UPPER bounds) or 'bone=off'. A box constrains the SOLVE only and belongs to a chain link: naming a bone "
         "outside the chain is refused (such a box would never take effect)"},
        {"iterations", false, true, "solver iterations (default 40); our own number, it does not have to match PMX"},
        {"bindings", true, true,
         "write the constraint graph (the constraint set + the per frame dirty mark) to this path. It is this tool's "
         "OWN project only text format (never a PMX/VMD, never part of the export surface), and DELETING IT DOES NOT "
         "CHANGE THE DELIVERABLE: collapse without --bindings collapses the source motion verbatim"},
    };
    op.execute = [](const Params& params) -> OperatorResult {
        OperatorResult result;
        const auto param = [&params](const char* name) -> std::string {
            const auto it = params.find(name);
            return it == params.end() ? std::string() : it->second;
        };
        const auto info = [&result](const std::string& text) {
            result.log.push_back(log_line(LogLevel::Info, text));
        };

        const std::string model_path = param("model");
        if (model_path.empty()) return fail("fk_to_ik requires --model <pmx>");
        const std::string chain_text = param("chain");
        if (chain_text.empty()) return fail("fk_to_ik requires --chain <root bone, ..., tip bone>");
        const std::string end_text = param("end");
        if (end_text.empty()) return fail("fk_to_ik requires --end <bone>");
        const std::string bindings_path = param("bindings");
        if (bindings_path.empty()) {
            return fail("fk_to_ik requires --bindings <path>: the conversion's only product is the constraint graph "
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
            if (!ik_parse_triple(param("goal"), goal_position, parse_error)) return fail("--goal: " + parse_error);
        }

        ModelInstance model;
        std::string error;
        LoadStats load_stats;
        if (!load_model_file(model_path, model, error, &load_stats)) {
            return fail("cannot read model '" + model_path + "': " + error);
        }
        const DeformSkeleton& skeleton = model.skeleton;
        if (skeleton.bones.empty()) {
            return fail("model '" + model_path + "' has no bones: there is no chain to constrain");
        }

        // ---- 约束：链 / 末端 / 目标 / 限位盒 ----
        IkConstraint constraint;
        constraint.name = "cli";
        constraint.iteration_count = static_cast<int>(iterations);
        for (const std::string& token : ik_split(chain_text, ',')) {
            if (ik_trim(token).empty()) return fail("--chain has an empty entry: '" + chain_text + "'");
            IkConstraintLink link;
            link.bone = ik_resolve_bone(skeleton, token, error);
            if (link.bone < 0) return fail("--chain: " + error);
            link.bone_name = skeleton.bones[static_cast<std::size_t>(link.bone)].name;
            constraint.links.push_back(link);
        }
        constraint.end_bone = ik_resolve_bone(skeleton, end_text, error);
        if (constraint.end_bone < 0) return fail("--end: " + error);
        constraint.end_name = skeleton.bones[static_cast<std::size_t>(constraint.end_bone)].name;
        std::string goal_source;
        if (have_goal_bone) {
            constraint.goal_bone = ik_resolve_bone(skeleton, param("goal_bone"), error);
            if (constraint.goal_bone < 0) return fail("--goal_bone: " + error);
            goal_source = "goal_bone";
        } else if (have_goal) {
            // 显式目标点：goal_bone 必须是 -1，否则求解器会优先用骨头的位置（票 07 的 has_goal_bone()）。
            constraint.goal_bone = -1;
            constraint.goal_position = goal_position;
            goal_source = "explicit";
        } else {
            // 快照默认（ADR-0011）：目标点 = 该帧末端骨自己的世界位置。
            constraint.goal_bone = constraint.end_bone;
            constraint.goal_position = Vec3{};
            goal_source = "snapshot_end_bone";
        }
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
                      constraint.name.c_str(), chain_readable.c_str(), constraint.end_name.c_str(),
                      constraint.end_bone, goal_source.c_str(), constraint.goal_bone,
                      param("limits").empty() ? "(none)" : param("limits").c_str());
        info(buffer);

        // ---- 动作（只读）：给探针提供「该帧的源 FK 姿态」，并把 max_frame 打进日志 ----
        Motion camera_motion;
        bool has_motion = false;
        const std::string motion_path = param("motion");
        if (!motion_path.empty()) {
            MotionLoadStats motion_stats;
            if (!load_motion_file(motion_path, model, camera_motion, error, &motion_stats)) {
                return fail("cannot read motion '" + motion_path + "': " + error);
            }
            has_motion = true;
            for (const SceneWarning& warning : model.warnings) {
                result.log.push_back(log_line(LogLevel::Warn, warning.code + ": " + warning.message));
            }
            std::snprintf(buffer, sizeof(buffer),
                          "fk_to_ik.motion: path=%s max_frame=%d bone_keys=%zu morph_keys=%zu ik_tracks=%zu "
                          "(opened READ ONLY: the conversion writes exactly one file, the constraint graph)",
                          motion_path.c_str(), model.motion.max_frame, model.motion.bone_keyframe_count(),
                          model.motion.morph_keyframe_count(), model.motion.ik_tracks.size());
            info(buffer);
        }

        // ---- 干解一次（dry probe）：结果写在内存里，**不落盘** ----
        std::vector<IkBoneTransform> probe_initial;
        if (has_motion) {
            // 探针要一份能交给求值器的模型（求值器吃 Scene）。这里**拷一份**：让 model 的所有权在函数中间
            // 搬家会把下面还要用的 skeleton 引用变成悬垂引用，而探针本来只需要一次求值。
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
        const bool probe_ran = solve_internal_ik(skeleton, constraint, probe_initial, probe);
        if (!probe_ran) {
            std::string detail;
            for (const IkSolveWarning& warning : probe.warnings) {
                detail += (detail.empty() ? "" : "; ") + warning.code + ": " + warning.message;
            }
            return fail("the constraint is not usable on this model/motion (" + detail +
                        "): the conversion refuses to write a constraint graph the solver cannot even run "
                        "(nothing was written)");
        }
        std::snprintf(buffer, sizeof(buffer),
                      "fk_to_ik.probe: frame=0 initial=%s outcome=%s residual=%.9g zero_displacement=%s chain_length=%.9g "
                      "(a DRY solve: the result is written nowhere -- the conversion's product is the constraint graph, "
                      "not a pose)",
                      has_motion ? "source_fk_pose" : "rest_pose", ik_solve_outcome_name(probe.outcome),
                      static_cast<double>(probe.residual), probe.zero_displacement ? "true" : "false",
                      static_cast<double>(probe.chain_length));
        info(buffer);
        for (const IkSolveWarning& warning : probe.warnings) {
            result.log.push_back(log_line(LogLevel::Warn, warning.code + ": " + warning.message));
        }

        // ---- 约束图：逐帧脏标记**全空**（转换之后没有任何一帧被接管）----
        IkConstraintGraph graph;
        ik_constraint_graph_capture_model(graph, model);
        graph.constraints.push_back(constraint);
        const std::string text = ik_constraint_graph_to_text(graph);
        if (!write_text_file(bindings_path, text, error)) {
            return fail("cannot write the constraint graph '" + bindings_path + "': " + error);
        }
        info("fk_to_ik.takeover: frames=0 | the dirty mark is PER FRAME and the conversion leaves every frame clean "
             "('untouched' == not taken over), so convert-then-collapse hands the source motion back byte for byte "
             "(ADR-0011)");
        std::snprintf(buffer, sizeof(buffer),
                      "fk_to_ik.graph: wrote %s (%zu bytes, %zu constraint(s), %zu chain link(s), %zu taken over "
                      "frame(s))",
                      bindings_path.c_str(), text.size(), graph.constraints.size(), constraint.links.size(),
                      graph.takeover.size());
        info(buffer);
        std::snprintf(buffer, sizeof(buffer),
                      "fk_to_ik: %zu internal IK constraint(s) over %zu bone(s); 0 frame(s) taken over; no motion byte "
                      "was written",
                      graph.constraints.size(), constraint.links.size());
        result.log.push_back(log_line(LogLevel::Ok, buffer));
        return result;
    };
    return op;
}

}  // namespace mmdm

namespace {
const bool k_fk_to_ik_registered = mmdm::add_operator(mmdm::make_fk_to_ik_operator());
}  // namespace
