// ik_graph_from_model 算子（票 40 的「N 条约束的图」那一半）：
//
//   mmdm ik_graph_from_model --model <pmx> --bindings <file.ikgraph>
//
// 做的事只有一件：把**这个模型自带的每一条 IK** 派生成一条内部约束（派生只有一份实现：
// eval/ik_derive.h），写进一份 `.ikgraph`。它是**唯一**能建出 N 条约束的图的入口 ——
// 实测（上一轮）：`fk_to_ik` 连跑两次仍然是 `constraint.count=1`（第二次覆盖第一次）。
//
// 为什么不是 `fk_to_ik` 的一个 flag：fk_to_ik 的输入是**一串骨名**（人挑一条链），而这里的输入是
// **模型自己**（PMX 写了几条 IK 就是几条）。两者的失败面/参数面完全不同，硬塞进一个参数表会让
// 「--chain 与 --model 同时给」变成一句要先裁决的话（票 06 的 flag 适用域教训）。
//
// rc 纪律（与 fk_to_ik 同一套）：
//   * 派生失败（下标越界 / 空链 / 迭代数 0）⇒ rc=1，**不写**图；
//   * ★ 干解一次（dry probe，静置姿态）★：每条派生约束都拿**静置姿态**解一次，只为当场问清
//     「这条链在这份骨架上跑得起来吗」。任何一条跑不起来（IkSolveOutcome::kInvalid，例如链节不是
//     一条根→末端的链）⇒ rc=1 且**一条都不写**（宁可不写，也不留一份跑不了的图）。
//     探针的**结果**（converged / unreachable / stalled / 残差）只是日志：不可达/停滞是**有信息的结果**，
//     不是拒绝（票 07 的裁决 2）。探针一个字节都不落盘。
//   * 本算子**不读动作、不写动作**：参数表里没有 --motion/--output，所以「派生只看模型」不是承诺，
//     而是这条路不存在（ADR-0011 的同一套形状）。
#include "eval/ik_cli_text.h"
#include "eval/ik_constraint_graph.h"
#include "eval/ik_derive.h"
#include "eval/ik_pose.h"
#include "eval/internal_ik.h"
#include "io/pmx_reader.h"
#include "io/text_encoding.h"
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

// 文本落盘：与 fk_to_ik / vmd_file 的写侧同一条纪律（UTF-8 路径按宽字符解释；二进制写出、不转换换行；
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

Operator make_ik_graph_from_model_operator() {
    Operator op;
    op.name = "ik_graph_from_model";
    op.summary =
        "ticket 40: derive ONE internal IK constraint per ENABLED IK of the model ITSELF (the PMX 'IK bone' "
        "arrangement: target = the effector bone, goal bone = the IK bone, chain = the PMX joint list REVERSED to "
        "root-first, iterations and per-link limit boxes copied verbatim) and write the whole set as a constraint "
        "graph. This is the only entry that can build a graph of N constraints (two fk_to_ik runs still leave "
        "count=1), and it is what makes 'carry every INTERSECTING constraint' true by construction: miku's "
        "left leg IK and left toe IK share the link 左足首, and a graph that carries only one of them is refused by "
        "name by collapse's ticket 31 fold boundary guard. The model's own IK is never switched off and no motion "
        "is read or written: this operator has no --motion/--output at all";
    op.params = {
        {"model", true, true,
         "PMX/PMD file to read. Its own IK definitions (BoneIk: target bone, joint list, iterations, per joint "
         "angle limit) are the ONLY input: every bone that carries an enabled IK becomes exactly one constraint, "
         "in bone index order"},
        {"bindings", true, true,
         "write the constraint graph here (this tool's OWN project only text format, the same writer fk_to_ik / "
         "ik_takeover use). The graph records the model identity so applying it to another model is refused by "
         "name. The per frame dirty mark stays EMPTY (deriving is not editing: nothing is taken over, and collapse "
         "with this graph and no takeover hands the source motion back byte for byte)"},
    };
    op.execute = [](const Params& params) -> OperatorResult {
        OperatorResult result;
        const auto param = [&params](const char* name) -> std::string {
            const auto it = params.find(name);
            return it == params.end() ? std::string() : it->second;
        };
        const auto info = [&result](const std::string& text) { result.log.push_back(log_line(LogLevel::Info, text)); };

        const std::string model_path = param("model");
        if (model_path.empty()) return fail("ik_graph_from_model requires --model <pmx>");
        const std::string bindings_path = param("bindings");
        if (bindings_path.empty()) {
            return fail("ik_graph_from_model requires --bindings <path>: the derivation's only product is the "
                        "constraint graph (the operator deliberately has no --output and no --motion, so 'it only "
                        "reads the model' cannot be violated through a flag)");
        }

        ModelInstance model;
        std::string error;
        LoadStats load_stats;
        if (!load_model_file(model_path, model, error, &load_stats)) {
            return fail("cannot read model '" + model_path + "': " + error);
        }
        const DeformSkeleton& skeleton = model.skeleton;
        if (skeleton.bones.empty()) {
            return fail("model '" + model_path + "' has no bones: there is no IK to derive from");
        }

        std::vector<IkConstraint> constraints;
        IkDeriveReport report;
        if (!ik_derive_constraints(skeleton, constraints, report, error)) {
            return fail("cannot derive the constraint graph from '" + model_path + "': " + error +
                        " (nothing was written)");
        }

        char buffer[2048];
        std::snprintf(buffer, sizeof(buffer),
                      "ik_graph_from_model: model='%s' (%zu bones) enabled_pmx_ik=%zu constraints=%zu links=%zu "
                      "limit_boxes=%zu",
                      model.name.c_str(), skeleton.bones.size(), report.ik_bones, report.constraints, report.links,
                      report.limit_boxes);
        info(buffer);

        // ---- 干解一次（dry probe，静置姿态）：不写盘，只问「跑得起来吗」----
        const std::vector<IkBoneTransform> rest_pose = ik_rest_world_pose(skeleton);
        for (std::size_t i = 0; i < constraints.size(); i++) {
            const IkConstraint& constraint = constraints[i];
            std::string chain_readable;
            for (std::size_t k = 0; k < constraint.links.size(); k++) {
                chain_readable += (k == 0 ? "" : ",") + ik_bone_label(skeleton, constraint.links[k].bone);
            }
            // 骨标签用 ik_bone_label（形状是 `'左足' (index 1)`）——不要再套一层括号。
            std::snprintf(buffer, sizeof(buffer),
                          "ik_graph_from_model.chain: index=%zu name=%s ik_bone=%d %s target=%d %s links=%zu "
                          "iterations=%d limit_boxes=%zu chain=%s",
                          i, constraint.name.c_str(), constraint.goal_bone,
                          ik_bone_label(skeleton, constraint.goal_bone).c_str(), constraint.end_bone,
                          ik_bone_label(skeleton, constraint.end_bone).c_str(), constraint.links.size(),
                          constraint.iteration_count, report.chains[i].limit_boxes, chain_readable.c_str());
            info(buffer);

            IkSolveResult probe;
            if (!solve_internal_ik(skeleton, constraint, rest_pose, probe)) {
                std::string detail;
                for (const IkSolveWarning& warning : probe.warnings) {
                    detail += (detail.empty() ? "" : "; ") + warning.code + ": " + warning.message;
                }
                return fail("the derived constraint '" + constraint.name + "' is not usable on this model (" + detail +
                            "): refusing to write a constraint graph the solver cannot even run -- NOTHING was "
                            "written");
            }
            std::snprintf(buffer, sizeof(buffer),
                          "ik_graph_from_model.probe: index=%zu constraint=%s initial=rest_pose outcome=%s "
                          "residual=%.9g zero_displacement=%s chain_length=%.9g root_to_goal=%.9g (a DRY solve: the "
                          "result is written nowhere)",
                          i, constraint.name.c_str(), ik_solve_outcome_name(probe.outcome),
                          static_cast<double>(probe.residual), probe.zero_displacement ? "true" : "false",
                          static_cast<double>(probe.chain_length), static_cast<double>(probe.root_to_goal));
            info(buffer);
            for (const IkSolveWarning& warning : probe.warnings) {
                result.log.push_back(log_line(LogLevel::Warn, warning.code + ": " + warning.message));
            }
        }

        // ---- 图：逐帧脏标记**全空**（派生不是编辑）----
        IkConstraintGraph graph;
        ik_constraint_graph_capture_model(graph, model);
        graph.constraints = constraints;
        const std::string text = ik_constraint_graph_to_text(graph);
        if (!write_text_file(bindings_path, text, error)) {
            return fail("cannot write the constraint graph '" + bindings_path + "': " + error);
        }
        std::snprintf(buffer, sizeof(buffer),
                      "ik_graph_from_model.graph: wrote %s (%zu bytes, %zu constraint(s), %zu chain link(s), %zu "
                      "taken over frame(s))",
                      bindings_path.c_str(), text.size(), graph.constraints.size(), report.links, graph.takeover.size());
        info(buffer);
        std::snprintf(buffer, sizeof(buffer),
                      "ik_graph_from_model: %zu model IK constraint(s) over %zu bone(s); 0 frame(s) taken over; the "
                      "model and every motion byte are untouched (nothing but the graph was written)",
                      graph.constraints.size(), report.links);
        result.log.push_back(log_line(LogLevel::Ok, buffer));
        return result;
    };
    return op;
}

}  // namespace mmdm

namespace {
const bool k_ik_graph_from_model_registered = mmdm::add_operator(mmdm::make_ik_graph_from_model_operator());
}  // namespace
