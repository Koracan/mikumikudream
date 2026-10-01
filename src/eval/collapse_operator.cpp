#include "eval/ik_cli_text.h"
#include "eval/ik_constraint_graph.h"
#include "eval/ik_pose.h"
#include "eval/internal_ik.h"
#include "eval/motion_sampler.h"
#include "eval/skeleton_evaluator.h"
#include "eval/vmd_draft.h"
#include "io/pmx_reader.h"
#include "io/text_encoding.h"
#include "io/vmd_file.h"
#include "io/vmd_reader.h"
#include "operators/registry.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <sstream>
#include <iostream>
#include <map>
#include <set>
#include <string>
#include <system_error>
#include <vector>

namespace mmdm {
namespace {

constexpr float kSelfCheckPositionTolerance = 1.0e-4f;
constexpr float kSelfCheckRotationTolerance = 1.0e-4f;

OperatorResult fail(const std::string& message) {
    OperatorResult result;
    result.ok = false;
    const std::string line = log_line(LogLevel::Fail, message);
    result.log.push_back(line);
    std::cerr << line << std::endl;
    return result;
}

bool read_binary_file(const std::string& path, std::vector<std::uint8_t>& out, std::string& error) {
    std::ifstream file(std::filesystem::path(io::utf8_to_wide(path)), std::ios::binary);
    if (!file) {
        error = "cannot open for reading: " + path;
        return false;
    }
    file.seekg(0, std::ios::end);
    const std::streamoff size = file.tellg();
    file.seekg(0, std::ios::beg);
    if (size < 0) {
        error = "cannot measure the size of " + path;
        return false;
    }
    out.resize(static_cast<std::size_t>(size));
    if (size > 0) file.read(reinterpret_cast<char*>(out.data()), size);
    if (!file) {
        error = "read failed: " + path;
        return false;
    }
    return true;
}

bool same_key(const io::VmdBoneKey& a, const io::VmdBoneKey& b) {
    if (a.bone_name != b.bone_name || a.frame != b.frame) return false;
    for (int i = 0; i < 3; i++) {
        if (a.position[i] != b.position[i]) return false;
    }
    for (int i = 0; i < 4; i++) {
        if (a.rotation[i] != b.rotation[i]) return false;
    }
    for (int channel = 0; channel < 4; channel++) {
        if (a.curve[channel].x1 != b.curve[channel].x1 || a.curve[channel].y1 != b.curve[channel].y1 ||
            a.curve[channel].x2 != b.curve[channel].x2 || a.curve[channel].y2 != b.curve[channel].y2) {
            return false;
        }
    }
    return true;
}

struct BoneKeyChange {
    std::string bone;
    FrameIndex frame = 0;
    const char* kind = "changed";   // "added" / "changed" / "removed"
};

std::vector<BoneKeyChange> diff_bone_keys(const std::vector<BoneKeyGroup>& before,
                                          const std::vector<BoneKeyGroup>& after) {
    std::map<std::pair<std::string, FrameIndex>, const io::VmdBoneKey*> old_keys;
    std::map<std::pair<std::string, FrameIndex>, const io::VmdBoneKey*> new_keys;
    for (const BoneKeyGroup& group : before) {
        for (const DraftBoneKey& entry : group.keys) {
            old_keys[std::make_pair(group.name, static_cast<FrameIndex>(entry.key.frame))] = &entry.key;
        }
    }
    for (const BoneKeyGroup& group : after) {
        for (const DraftBoneKey& entry : group.keys) {
            new_keys[std::make_pair(group.name, static_cast<FrameIndex>(entry.key.frame))] = &entry.key;
        }
    }
    std::vector<BoneKeyChange> changes;
    for (const auto& entry : new_keys) {
        const auto old = old_keys.find(entry.first);
        if (old == old_keys.end()) {
            changes.push_back(BoneKeyChange{entry.first.first, entry.first.second, "added"});
        } else if (!same_key(*old->second, *entry.second)) {
            changes.push_back(BoneKeyChange{entry.first.first, entry.first.second, "changed"});
        }
    }
    for (const auto& entry : old_keys) {
        if (new_keys.count(entry.first) == 0) {
            changes.push_back(BoneKeyChange{entry.first.first, entry.first.second, "removed"});
        }
    }
    std::sort(changes.begin(), changes.end(), [](const BoneKeyChange& a, const BoneKeyChange& b) {
        if (a.frame != b.frame) return a.frame < b.frame;
        return a.bone < b.bone;
    });
    return changes;
}

BoneKeyGroup* find_group(VmdDraft& draft, const std::string& name) {
    for (BoneKeyGroup& group : draft.bone_groups) {
        if (group.name == name) return &group;
    }
    return nullptr;
}

bool has_key_at(const BoneKeyGroup& group, FrameIndex frame) {
    for (const DraftBoneKey& entry : group.keys) {
        if (static_cast<FrameIndex>(entry.key.frame) == frame) return true;
    }
    return false;
}

bool is_unit_quat(const Quat& q) {
    return q.x == 0.0f && q.y == 0.0f && q.z == 0.0f && q.w == 1.0f;
}

bool write_link_key(BoneKeyGroup& group, FrameIndex frame, const Quat& rotation, const Vec3& sampled_translate) {
    for (DraftBoneKey& entry : group.keys) {
        if (static_cast<FrameIndex>(entry.key.frame) != frame) continue;
        entry.key.rotation[0] = rotation.x;
        entry.key.rotation[1] = rotation.y;
        entry.key.rotation[2] = rotation.z;
        entry.key.rotation[3] = rotation.w;
        return false;
    }
    DraftBoneKey entry;
    entry.file_record = -1;                                    // 新插的键在源文件里没有记录下标
    entry.order = draft_order_for_insert(group.keys, frame);    // 票 25：它落在这条轨的邻域里
    io::VmdBoneKey& key = entry.key;
    key.bone_name = group.name;
    key.frame = static_cast<std::uint32_t>(frame);
    key.position[0] = sampled_translate.x;
    key.position[1] = sampled_translate.y;
    key.position[2] = sampled_translate.z;
    key.rotation[0] = rotation.x;
    key.rotation[1] = rotation.y;
    key.rotation[2] = rotation.z;
    key.rotation[3] = rotation.w;
    set_curves(key, inserted_key_curves(
                         group.keys.size(), frame,
                         [&](std::size_t i) { return static_cast<FrameIndex>(group.keys[i].key.frame); },
                         [&](std::size_t i) { return curves_of_key(group.keys[i].key); }));
    std::size_t at = group.keys.size();
    for (std::size_t i = 0; i < group.keys.size(); i++) {
        if (static_cast<FrameIndex>(group.keys[i].key.frame) > frame) {
            at = i;
            break;
        }
    }
    group.keys.insert(group.keys.begin() + static_cast<std::ptrdiff_t>(at), entry);
    return true;
}

//     local = ik_rotate * (anim_rotate * base_rotate) * append_rotate
// 其中 base_rotate 是**骨骼形态**（Morph::Bone）攒出来的基础旋转，没有单独暴露出来。
//     anim_new = local_new * conj(append_old) * conj(base_old)
// 为什么 ik_old 出现在 **C_old** 里而不是 anim_new 里：源姿态在「模型自带 IK 开着」的帧上，链节的
// local 里混着 MMD 解出来的那一份旋转；折叠（把它写进动画键、重放时 IK 关）正是「把求值结果固化为
// ★ 本算子**只动动画旋转**：CCD 绕链节原点刚性旋转整棵子树，链节自己的世界位置是旋转的支点（不动），
//   子树里其他骨的世界变化由父链的旋转带出来 —— 所以平移（= 静止偏移 + 动画平移 + 付与平移）不必改。
Quat write_back_rotation(const BonePose& source_pose, const Quat& local_new) {
    const Quat ik_old = quat_normalize(source_pose.ik_rotate);
    const Quat append_old = quat_normalize(source_pose.append_rotate);
    const Quat anim_old = quat_normalize(source_pose.anim_rotate);
    const Quat local_old = quat_normalize(source_pose.rotate);
    const Quat c_old =
        quat_normalize(quat_mul(quat_conjugate(ik_old), quat_mul(local_old, quat_conjugate(append_old))));
    const Quat base_old = quat_normalize(quat_mul(quat_conjugate(anim_old), c_old));
    return quat_normalize(
        quat_mul(local_new, quat_mul(quat_conjugate(append_old), quat_conjugate(base_old))));
}

//     （`skeleton_evaluator.cpp` 的 `chain.links` 就是这一份；**不是**它自己的 target）；
//     不是这条前提要拒的形状 —— 拒了会把本来能逐帧复现的产物弄红。
// 贡献折进**动画键**；而键**只写给链节**。`b` 旋转的骨若不在链节集里，那份旋转就没有任何键承载 ⇒
// 这里做的只是把「一个数字」换成「谁、转到谁、为什么、怎么办」。
struct FoldBoundaryViolation {
    BoneIndex ik_bone = -1;
    std::vector<BoneIndex> rotates_outside;   // joints(b) \ 链节集：这些骨各自的旋转没有键承载
    std::vector<BoneIndex> cannot_reproduce;  // 上面这些骨的子树（含自己）+ 付与闭包：重放时对不上的骨
};

constexpr std::size_t kFoldBoundaryNameCap = 16;

// 把它当成一条「只有一个链节」的约束传进去，不在本文件里再写一份父子遍历。
std::vector<BoneIndex> subtree_including(const DeformSkeleton& skeleton, BoneIndex root) {
    IkConstraint probe;
    IkConstraintLink link;
    link.bone = root;
    probe.links.push_back(link);
    const std::vector<IkConstraint> constraints{probe};
    return ik_constraint_affected_bones(skeleton, constraints);
}

std::string bone_name_list(const DeformSkeleton& skeleton, const std::vector<BoneIndex>& bones, std::size_t cap) {
    std::string text;
    for (std::size_t i = 0; i < bones.size(); i++) {
        if (i == cap) {
            text += ",...(+";
            text += std::to_string(bones.size() - cap);
            text += " more)";
            break;
        }
        if (!text.empty()) text += ",";
        text += ik_bone_label(skeleton, bones[i]);
    }
    return text;
}

// 点名的拒绝文本：**谁**（哪个 IK 骨）、**转到谁**（链外的骨名 + 复现不出的骨名）、**为什么**、**能怎么办**。
std::string fold_boundary_message(const DeformSkeleton& skeleton, const std::string& chain_labels,
                                  const std::vector<FoldBoundaryViolation>& violations, FrameIndex max_frame) {
    std::string text =
        "collapse.fold_boundary: the model's own IK drives bones OUTSIDE the chain this graph folds, so a PURE FK "
        "product cannot reproduce the source pose. ";
    text += std::to_string(violations.size());
    text += " IK bone(s) intersect the chain but rotate bones the fold never writes: ";
    for (std::size_t i = 0; i < violations.size(); i++) {
        const FoldBoundaryViolation& violation = violations[i];
        if (i != 0) text += "; ";
        text += ik_bone_label(skeleton, violation.ik_bone);
        text += " rotates outside the chain [";
        text += bone_name_list(skeleton, violation.rotates_outside, kFoldBoundaryNameCap);
        text += "] and drags [";
        text += bone_name_list(skeleton, violation.cannot_reproduce, kFoldBoundaryNameCap);
        text += "] which no key can carry";
    }
    text += ". WHY: collapse folds the model's own IK away by switching it OFF over the whole motion [0..";
    text += std::to_string(max_frame);
    text += "] and writing each chain link's anim rotation, but keys are written ONLY for the chain links [";
    text += chain_labels;
    text += "] -- the rotation those IK bones applied to the bones named above lands in NO key a pure FK consumer "
            "can read, so a consumer replaying this file drifts exactly there (that is the deviation the self check "
            "used to report as bare numbers). WHAT TO DO: (1) fold those bones too -- add every bone in the "
            "rotates-outside-the-chain list to --chain (root to tip), move --end to a descendant of the last link, "
            "re-run fk_to_ik so the graph matches the model, then collapse again; (2) pick a chain the model's own IK does not drive outside of (the arm "
            "chain of a model with no arm IK is the common case); (3) there is deliberately NO 'accept the "
            "difference' switch: a product that cannot reproduce the source pose is not handed out, and the self "
            "check would refuse it anyway (its tolerance is not a knob).";
    return text;
}

}  // namespace

Operator make_collapse_operator() {
    Operator op;
    op.name = "collapse";
    op.summary =
        "ticket 08 + 10 collapse (ADR-0011/ADR-0010's acceptance): turn a model + motion + constraint graph into a "
        "PURE FK VMD. With no takeover the output IS the source motion byte for byte (verified against the source "
        "file's own bytes). With a takeover the link bones are re-keyed DENSELY over the whole motion (untouched "
        "frames keep the source pose -- at the POSE level, not just at the key level -- verified by re-reading the "
        "file on disk), and when the model's own IK drives a taken over chain it is switched OFF over the whole "
        "motion with its contribution folded into the FK keys, so a consumer that only plays FK reproduces every frame. "
        "THE FOLD NEVER SOLVES: a taken over frame whose dirty mark carries NO explicit goal (a snapshot, ik_takeover "
        "without --goal) and an untouched frame go through the SAME code path -- the key written for each chain link "
        "is THAT FRAME'S OWN EVALUATED POSE (the model's own IK and the append machinery included) with the local "
        "rotation folded into the anim key, i.e. exactly what the preview showed. A second solver is what ticket 41 "
        "removed: measured on the miku leg chain, the internal CCD stalled on a snapshot frame at a residual that "
        "has clearly not converged while that frame's session had a sizeable |左足首 - 左足ＩＫ|, and the old "
        "shape therefore refused the UNEDITED motion outright (rc=1, the self check's worst error all of it on "
        "the links' append children; the two readings themselves are policy-removed -- that input came from the "
        "removed witness motion). An "
        "EXPLICIT --goal frame is OUTSIDE that promise (it still goes through the ticket 08 CCD, because a goal has "
        "no counterpart in the preview -- whether such a goal can be folded faithfully is a separate decision): "
        "measured on the same chain, reconciling the product against the intended pose over ALL bones misses by a "
        "margin that lands, every bit of it, on the links' append children (左足D/左ひざD/左足首D; that reading is "
        "policy-removed too), which the CCD's answer "
        "freezes at their source pose while a pure FK replay lets them follow. The self check therefore reconciles "
        "against ik_constraint_affected_bones (the bones the fold actually writes, the single implementation of "
        "that set) and reports everything outside it as collapse.selfcheck.out_of_scope (a WARN, never a refusal): "
        "the product-vs-session criterion is what judges those bones (tests/test_41_*)";
    op.params = {
        {"model", true, true, "PMX/PMD file to read (one model instance per run)"},
        {"motion", true, true,
         "the source VMD motion to collapse; its raw bytes are the reference that the untouched frames are verified "
         "against byte for byte"},
        {"bindings", false, true,
         "the constraint graph (constraint set + per frame dirty mark) written by fk_to_ik / ik_takeover. OPTIONAL: "
         "without it nothing is taken over and the output IS the source motion byte for byte (that is also how "
         "'deleting the graph does not change the deliverable' is checked)"},
        {"output", true, true,
         "write the collapsed pure FK VMD here (through io::write_vmd, the single VMD writer). It is written as "
         "'<output>.partial' first and only renamed onto <output> AFTER the self check passed, so a run that is "
         "refused (rc=1) leaves NO product behind -- not even a partial one"},
        {"initial", false, true,
         "ONLY a frame with an EXPLICIT goal reaches a solver at all (a snapshot / untouched frame is folded from "
         "its own evaluated pose and never solves: ticket 41), so this flag is INERT on such frames. "
         "'source' (default) = the solver starts from THAT frame's source FK pose, which is what ADR-0011 requires "
         "(otherwise a drag would jump to a solution unrelated to the pose the author keyed). 'cleared' is the "
         "COUNTER PROOF knob: it clears the state of THE CHAIN (the links' subtrees go to their rest pose) and "
         "NOTHING ELSE -- the goal still comes from the frame's source pose and every bone outside the chain keeps "
         "its source pose, so the two runs are the SAME edit solved from two different initial values. That is what "
         "makes the 35 degree twist ambiguity test comparable: with the chain's initial cleared the twist is gone "
         "from the solution and the test MUST go red. rc can be 1 in either mode when the self check refuses the "
         "result (see --output)"},
        {"pmx_ik_fold", false, true,
         "'on' (default, ticket 10) = the model's own IK is folded away over the WHOLE motion: if the constraint "
         "graph's chains intersect a chain that the model's own IK drives, that IK bone is switched OFF over the "
         "whole motion (an off record at frame 0 plus every ON of the source's own record frames overridden to off) "
         "and each link's ANIM ROTATION carries the model's own IK contribution over the whole motion, written "
                  "densely so that every frame's sampled value is the intended value. "
         "'off' is the ticket 08 path (an off record at every TAKEN OVER frame plus a restore at f+1, nothing "
         "folded). IT IS ONLY A COUNTER PROOF WHEN THE GRAPH DOES NOT TAKE OVER THE WHOLE MOTION: with a few "
         "taken over frames the product leans on the consumer's own IK re-solving from the very keys this "
         "operator just re-keyed and the untouched frames drift (measured on single-leg-ik.pmx + "
         "single-leg-ik.vmd: 0.564432408 MMD units / 94.6731237 degrees at frame 0 under our own replay, and "
         "on Blender + mmd_tools 60 of 155 samples over tolerance with the worst at 1.336e+00). With --frames "
         "all the SAME flag is INERT -- every frame is a taken over frame, so the whole motion concession "
         "happens through the per frame off/restore path anyway and a consumer sees the same numbers as with "
         "'on' (measured: Blender + mmd_tools worst deformation 4.467e-07, 0 samples over tolerance, rc=0; "
         "that configuration cannot fail, so it is not evidence). REGRESSION RECIPE: take over a FEW frames "
         "(e.g. --frame 12), never an '--frames all' graph. "
         "tests/test_10_whole_motion_fold.py pins both configurations (the sparse one MUST go red, the whole "
         "motion one MUST stay green)"},
    };
    op.execute = [](const Params& params) -> OperatorResult {
        OperatorResult result;
        const auto param = [&params](const char* name) -> std::string {
            const auto it = params.find(name);
            return it == params.end() ? std::string() : it->second;
        };
        const auto info = [&result](const std::string& text) { result.log.push_back(log_line(LogLevel::Info, text)); };
        const auto warn = [&result](const std::string& text) { result.log.push_back(log_line(LogLevel::Warn, text)); };
        // （collapse.solve / collapse.key / collapse.selfcheck）。bake 的 fail() 是独立的一份结果，
        const auto fail_with = [&result](const std::string& message) {
            result.ok = false;
            const std::string line = log_line(LogLevel::Fail, message);
            result.log.push_back(line);
            std::cerr << line << std::endl;
            return result;
        };

        const std::string model_path = param("model");
        if (model_path.empty()) return fail_with("collapse requires --model <pmx>");
        const std::string motion_path = param("motion");
        if (motion_path.empty()) return fail_with("collapse requires --motion <vmd>");
        const std::string output_path = param("output");
        if (output_path.empty()) return fail_with("collapse requires --output <vmd>");
        std::string initial_source = ik_trim(param("initial"));
        if (initial_source.empty()) initial_source = "source";
        if (initial_source != "source" && initial_source != "cleared") {
            return fail_with("--initial must be 'source' or 'cleared', got '" + initial_source + "'");
        }
        std::string pmx_ik_fold = ik_trim(param("pmx_ik_fold"));
        if (pmx_ik_fold.empty()) pmx_ik_fold = "on";
        if (pmx_ik_fold != "on" && pmx_ik_fold != "off") {
            return fail_with("--pmx_ik_fold must be 'on' or 'off', got '" + pmx_ik_fold + "'");
        }
        const bool fold_pmx_ik = pmx_ik_fold == "on";

        ModelInstance model;
        std::string error;
        LoadStats load_stats;
        if (!load_model_file(model_path, model, error, &load_stats)) {
            return fail_with("cannot read model '" + model_path + "': " + error);
        }
        const DeformSkeleton& skeleton = model.skeleton;
        if (skeleton.bones.empty()) return fail_with("model '" + model_path + "' has no bones");
        std::vector<std::uint8_t> source_bytes;
        if (!read_binary_file(motion_path, source_bytes, error)) {
            return fail_with("cannot read the source motion '" + motion_path + "': " + error);
        }
        Motion camera_motion;
        MotionLoadStats motion_stats;
        if (!load_motion_file(motion_path, model, camera_motion, error, &motion_stats)) {
            return fail_with("cannot read motion '" + motion_path + "': " + error);
        }
        for (const SceneWarning& warning : model.warnings) {
            warn(warning.code + ": " + warning.message);
        }
        const FrameIndex max_frame = model.motion.max_frame;

        char buffer[1024];
        std::snprintf(buffer, sizeof(buffer),
                      "collapse: model='%s' (%zu bones) motion='%s' (%zu bytes, max_frame=%d, %zu bone keys) "
                      "bindings='%s' initial_source=%s",
                      model.name.c_str(), skeleton.bones.size(), motion_path.c_str(), source_bytes.size(), max_frame,
                      model.motion.bone_keyframe_count(),
                      param("bindings").empty() ? "(none)" : param("bindings").c_str(), initial_source.c_str());
        info(buffer);

        const VmdDraft baseline = draft_from_motion(model, camera_motion);
        const MotionReproduction reproduction = reproduce_motion(baseline, source_bytes);
        if (!reproduction.ok) return fail_with("cannot re-encode the source motion: " + reproduction.error);
        for (const std::string& text : reproduction.warnings) warn("vmd: " + text);
        const std::vector<std::uint8_t>& baseline_bytes = reproduction.bytes;
        if (!reproduction.matches_source) {
            const std::size_t at = reproduction.first_difference;
            std::snprintf(buffer, sizeof(buffer),
                          "collapse.source_not_reproducible: re-encoding the source motion WITHOUT any takeover gives "
                          "%zu bytes against the source file's %zu, and the first difference is at byte %zu. The "
                          "untouched frames are promised to be handed back BYTE FOR BYTE (ADR-0011), so this operator "
                          "refuses instead of reordering keys or rewriting interpolation blocks behind your back. "
                          "Typical causes: keys of DIFFERENT tracks interleaved in the file (the internal motion "
                          "groups one bone's keys into one track; ticket 23 fixed the track ORDER, not interleaving), "
                          "a non zero self shadow or light section, or an IK section whose 'visible' byte is not 1",
                          baseline_bytes.size(), source_bytes.size(), at);
            return fail_with(buffer);
        }
        std::snprintf(buffer, sizeof(buffer),
                      "collapse.baseline: re_encoded=%zu bytes source=%zu bytes identical=true (the untouched frames "
                      "are the source file's own bytes -- verified, not assumed)",
                      baseline_bytes.size(), source_bytes.size());
        info(buffer);

        IkConstraintGraph graph;
        const std::string bindings_path = param("bindings");
        if (!bindings_path.empty()) {
            std::ifstream file(std::filesystem::path(io::utf8_to_wide(bindings_path)), std::ios::binary);
            if (!file) return fail_with("cannot open the constraint graph '" + bindings_path + "' for reading");
            std::ostringstream stream;
            stream << file.rdbuf();
            if (!ik_constraint_graph_from_text(stream.str(), graph, error)) {
                return fail_with("cannot read the constraint graph '" + bindings_path + "': " + error);
            }
            if (!ik_constraint_graph_matches_model(graph, model, error)) {
                return fail_with("the constraint graph '" + bindings_path + "' does not match '" + model_path +
                            "': " + error);
            }
        }
        if (!graph.takeover.empty() && graph.constraints.empty()) {
            return fail_with("the constraint graph '" + bindings_path + "' marks " + std::to_string(graph.takeover.size()) +
                        " frame(s) as taken over but carries no constraint: there is nothing to solve for them");
        }

        VmdDraft output = baseline;
        std::map<FrameIndex, std::vector<IkBoneTransform>> intended_poses;
        std::size_t solves = 0;
        //   它们跟着父骨走，由「产物 vs 会话」那条判据管（tests/test_41_*），不在这里当自检。
        std::vector<BoneIndex> affected;

        if (!graph.takeover.empty()) {
            MotionSampler sampler(model);
            std::map<FrameIndex, SampledMotion> samples;
            const auto sample_at = [&](FrameIndex frame) -> const SampledMotion& {
                const auto it = samples.find(frame);
                if (it != samples.end()) return it->second;
                SampledMotion sampled;
                sampler.sample(frame, sampled);
                return samples.emplace(frame, sampled).first->second;
            };

            affected = ik_constraint_affected_bones(skeleton, graph.constraints);
            std::vector<BoneIndex> conflicting_ik;
            for (std::size_t b = 0; b < skeleton.bones.size(); b++) {
                const BoneIk& ik = skeleton.bones[b].ik;
                if (!ik.enabled) continue;
                bool intersects = std::find(affected.begin(), affected.end(), ik.target) != affected.end();
                for (const IkJointLimit& limit : ik.joint_limits) {
                    if (std::find(affected.begin(), affected.end(), limit.bone) != affected.end()) intersects = true;
                }
                if (intersects) conflicting_ik.push_back(static_cast<BoneIndex>(b));
            }

            //   漏掉它的时候 16/17/20/22/25 帧的自检误差是 2.0e-4 ~ 4.9e-4 弧度（> 1e-4 门槛 ⇒ rc=1）。
            const auto concede_frame_ik = [&](FrameIndex frame) {
                for (BoneIndex ik_bone : conflicting_ik) {
                    const std::string name = skeleton.bones[static_cast<std::size_t>(ik_bone)].name;
                    const bool enabled_at_frame =
                        sample_at(frame).ik_enabled[static_cast<std::size_t>(ik_bone)] != 0;
                    if (!enabled_at_frame) {
                        std::snprintf(buffer, sizeof(buffer),
                                      "collapse.pmx_ik: frame=%d bone=%s state=off_in_the_source (nothing written: the "
                                      "consumer's replay will not solve this chain on this frame)",
                                      frame, ik_bone_label(skeleton, ik_bone).c_str());
                        info(buffer);
                        continue;
                    }
                    const FrameIndex restore_frame = frame + 1;
                    const bool restore_state =
                        sample_at(restore_frame).ik_enabled[static_cast<std::size_t>(ik_bone)] != 0;
                    std::vector<std::pair<std::string, bool>>& at_frame = output.ik_frames[frame];
                    std::vector<std::pair<std::string, bool>>& at_restore = output.ik_frames[restore_frame];
                    const auto set_state = [&name](std::vector<std::pair<std::string, bool>>& list, bool value) {
                        for (std::pair<std::string, bool>& state : list) {
                            if (state.first == name) {
                                state.second = value;
                                return;
                            }
                        }
                        list.push_back(std::make_pair(name, value));
                    };
                    set_state(at_frame, false);
                    set_state(at_restore, restore_state);
                    std::snprintf(buffer, sizeof(buffer),
                                  "collapse.pmx_ik: frame=%d bone=%s state=on_in_the_source -> wrote off@%d and restored "
                                  "the source state (%s)@%d, so ONLY this frame's semantics change: the model's own IK "
                                  "would otherwise re-solve this chain when a consumer replays the file and overwrite "
                                  "the FK keys we just wrote",
                                  frame, ik_bone_label(skeleton, ik_bone).c_str(), frame,
                                  restore_state ? "on" : "off", restore_frame);
                    info(buffer);
                }
            };

            {
                std::set<BoneIndex> chain_links;
                for (const IkConstraint& constraint : graph.constraints) {
                    for (const IkConstraintLink& link : constraint.links) {
                        if (link.bone < 0 || static_cast<std::size_t>(link.bone) >= skeleton.bones.size()) continue;
                        chain_links.insert(link.bone);
                    }
                }
                std::string chain_labels;
                for (BoneIndex link : chain_links) {
                    chain_labels += (chain_labels.empty() ? "" : ",") + ik_bone_label(skeleton, link);
                }
                std::vector<FoldBoundaryViolation> violations;
                for (BoneIndex ik_bone : conflicting_ik) {
                    const BoneIk& ik = skeleton.bones[static_cast<std::size_t>(ik_bone)].ik;
                    FoldBoundaryViolation violation;
                    violation.ik_bone = ik_bone;
                    for (const IkJointLimit& limit : ik.joint_limits) {
                        const BoneIndex joint = limit.bone;
                        if (joint < 0 || static_cast<std::size_t>(joint) >= skeleton.bones.size()) continue;
                        if (chain_links.count(joint) != 0) continue;   // 这一节会被折叠（键写给链节）⇒ 没问题
                        if (std::find(violation.rotates_outside.begin(), violation.rotates_outside.end(), joint) ==
                            violation.rotates_outside.end()) {
                            violation.rotates_outside.push_back(joint);
                        }
                    }
                    if (violation.rotates_outside.empty()) continue;   // joints(b) ⊆ 链节集 ⇒ 前提满足
                    // 「相交」还必须是**真的**：这份动作整段都没开过这根 IK 时它一个骨都没转过。
                    bool live = false;
                    for (FrameIndex frame = 0; frame <= max_frame && !live; frame++) {
                        live = sample_at(frame).ik_enabled[static_cast<std::size_t>(ik_bone)] != 0;
                    }
                    if (!live) {
                        info("collapse.fold_boundary.skip: bone=" + ik_bone_label(skeleton, ik_bone) +
                             " is never switched on anywhere in this motion, so it rotates no bone at all: the fold "
                             "neither needs its contribution nor loses it, and this chain does not have to contain "
                             "its joints for THIS motion");
                        continue;
                    }
                    const auto remember = [&violation](BoneIndex bone) {
                        if (std::find(violation.cannot_reproduce.begin(), violation.cannot_reproduce.end(), bone) ==
                            violation.cannot_reproduce.end()) {
                            violation.cannot_reproduce.push_back(bone);
                        }
                    };
                    for (BoneIndex joint : violation.rotates_outside) {
                        for (BoneIndex dragged : subtree_including(skeleton, joint)) remember(dragged);
                    }
                    // 付与率 1）：它不在 98 的骨架子树上，但消费者重放时同样对不上；它的子树（左足先EX）
                    bool grew = true;
                    while (grew) {
                        grew = false;
                        for (std::size_t b = 0; b < skeleton.bones.size(); b++) {
                            const BoneAppend& append = skeleton.bones[b].append;
                            if (append.external || append.parent < 0) continue;
                            if (!append.orientation && !append.translation) continue;
                            if (std::find(violation.cannot_reproduce.begin(), violation.cannot_reproduce.end(),
                                          append.parent) == violation.cannot_reproduce.end()) {
                                continue;
                            }
                            const std::size_t before = violation.cannot_reproduce.size();
                            for (BoneIndex dragged : subtree_including(skeleton, static_cast<BoneIndex>(b))) {
                                remember(dragged);
                            }
                            if (violation.cannot_reproduce.size() != before) grew = true;
                        }
                    }
                    std::sort(violation.rotates_outside.begin(), violation.rotates_outside.end());
                    std::sort(violation.cannot_reproduce.begin(), violation.cannot_reproduce.end());
                    warn("collapse.fold_boundary.ik: bone=" + ik_bone_label(skeleton, ik_bone) +
                         " target=" + ik_bone_label(skeleton, ik.target) + " rotates_outside_the_chain=[" +
                         bone_name_list(skeleton, violation.rotates_outside, kFoldBoundaryNameCap) +
                         "] cannot_reproduce=[" +
                         bone_name_list(skeleton, violation.cannot_reproduce, kFoldBoundaryNameCap) +
                         "] -- the fold switches this IK off over the whole motion but writes keys only for the "
                         "chain links");
                    violations.push_back(std::move(violation));
                }
                if (!violations.empty()) {
                    return fail_with(fold_boundary_message(skeleton, chain_labels, violations, max_frame));
                }
            }

            Scene scene;
            scene.timeline.start = 0;
            scene.timeline.end = max_frame;
            scene.timeline.fps = kTimelineFPS;
            scene.models.push_back(model);   // 求值器吃 Scene；这里拷一份，源数据在函数后面还要用
            SkeletonEvaluator evaluator(nullptr, 1, std::string());
            const std::vector<IkBoneTransform> rest_pose = ik_rest_world_pose(skeleton);
            // 的世界里求值，所以「链上有物理驱动的骨」这类资产在本算子这里看到的是动画姿态 —— 让物理结果
            bool evaluator_warnings_logged = false;
            // 静置姿态的膝角 0 度天然落在 PMX 的 [-180,-0.5] 盒外，逐帧重复同一条 WARN 会把每帧的数字埋掉。
            struct SolveWarningSeen {
                FrameIndex first_frame;
                std::size_t count;
                std::string code;
            };
            std::map<std::string, SolveWarningSeen> solve_warning_seen;

            std::set<FrameIndex> scheduled;
            for (const IkTakeoverFrame& takeover_entry : graph.takeover) scheduled.insert(takeover_entry.frame);
            if (fold_pmx_ik) {
                for (FrameIndex frame = 0; frame <= max_frame; frame++) scheduled.insert(frame);
            }
            struct FoldStats {
                std::size_t written = 0;
                std::size_t inserted = 0;
                std::size_t folded = 0;
            };
            std::map<BoneIndex, FoldStats> fold_stats;

            for (FrameIndex frame : scheduled) {
                const IkTakeoverFrame* entry = graph.takeover_of(frame);
                if (frame > max_frame) {
                    warn("collapse.takeover_beyond_the_motion: frame " + std::to_string(frame) +
                         " is beyond the motion's last frame (" + std::to_string(max_frame) +
                         "); the source pose there is the sampler's constant extrapolation of the nearest key");
                }
                evaluator.evaluate(scene, frame);
                if (evaluator.results().empty() || evaluator.results().front().bones.size() != skeleton.bones.size()) {
                    return fail_with("the evaluator did not produce one world transform per bone for frame " +
                                std::to_string(frame) + " of '" + motion_path + "'");
                }
                const std::vector<BonePose>& source_bones = evaluator.results().front().bones;
                if (!evaluator_warnings_logged) {
                    evaluator_warnings_logged = true;
                    for (const EvalWarning& warning : evaluator.warnings()) {
                        warn("evaluate: " + warning.code + ": " + warning.message);
                    }
                }
                const std::vector<IkBoneTransform> source_pose = ik_world_pose_from_evaluation(source_bones);

                //（稠密动作的「其余帧逐字节相同」靠这一条）。没有键就插一个（值 = 该帧的采样值/折叠值）——
                // 这样**每一帧的采样值都是意图值**，不会出现「新键成了那条轨的第一个键 ⇒ 整段被它牵着走」。
                const auto fold_links = [&](FrameIndex fold_frame) {
                    for (const IkConstraint& constraint : graph.constraints) {
                        for (std::size_t k = 0; k < constraint.links.size(); k++) {
                            const BoneIndex bone = constraint.links[k].bone;
                            const std::size_t index = static_cast<std::size_t>(bone);
                            if (index >= source_bones.size()) continue;
                            const BonePose& source_bone = source_bones[index];
                            const bool identity_fold = is_unit_quat(source_bone.ik_rotate);
                            BoneKeyGroup* group = find_group(output, skeleton.bones[index].name);
                            if (identity_fold && group != nullptr && has_key_at(*group, fold_frame)) continue;
                            if (group == nullptr) {
                                BoneKeyGroup created;
                                created.name = skeleton.bones[index].name;
                                output.bone_groups.push_back(created);
                                group = &output.bone_groups.back();
                                info("collapse.track: created a key track for " + ik_bone_label(skeleton, bone) +
                                     " (the source motion carries no key for it at all; the folded FK value needs one)");
                            }
                            const Quat anim_new =
                                identity_fold ? source_bone.anim_rotate
                                              : write_back_rotation(source_bone, quat_normalize(source_bone.rotate));
                            const SampledBoneMotion& sampled_bone = sample_at(fold_frame).bones[index];
                            const Vec3 sampled_translate = sampled_bone.has_keys ? sampled_bone.translate : Vec3{};
                            const bool inserted = write_link_key(*group, fold_frame, anim_new, sampled_translate);
                            FoldStats& stats = fold_stats[bone];
                            stats.written++;
                            if (inserted) stats.inserted++;
                            if (!identity_fold) stats.folded++;
                        }
                    }
                };

                if (entry == nullptr || !entry->has_goal) {
                    fold_links(frame);
                    if (!fold_pmx_ik) concede_frame_ik(frame);   // 逐帧让位与「走折叠还是走 CCD」无关
                    intended_poses.emplace(frame, source_pose);
                    continue;
                }


                //   仍然由源动作驱动（写回的只有链节的键），把它们一起清掉就会让「解算的答案」描述一个任何文件
                //   都产生不出来的姿态，自检于是（正确地）拒绝 —— 而它点名的是链外那根骨（复核撞到的就是这个：
                std::vector<IkBoneTransform> pose = source_pose;
                if (initial_source == "cleared") {
                    for (BoneIndex bone : affected) {
                        const std::size_t index = static_cast<std::size_t>(bone);
                        if (index < pose.size() && index < rest_pose.size()) pose[index] = rest_pose[index];
                    }
                }

                for (const IkConstraint& base_constraint : graph.constraints) {
                    IkConstraint constraint = base_constraint;
                    if (entry->has_goal) {
                        // 用户动过这一帧的目标：显式点优先（goal_bone 必须是 -1，否则求解器会用骨的位置）。
                        constraint.goal_bone = -1;
                        constraint.goal_position = entry->goal;
                    } else {
                        const BoneIndex goal_bone =
                            constraint.has_goal_bone() ? constraint.goal_bone : constraint.end_bone;
                        if (goal_bone < 0 || static_cast<std::size_t>(goal_bone) >= source_pose.size()) {
                            return fail_with("collapse: frame " + std::to_string(frame) +
                                        " has no usable goal bone (" + std::to_string(goal_bone) +
                                        ") for a snapshot goal of the constraint '" + constraint.name + "'");
                        }
                        constraint.goal_bone = -1;
                        constraint.goal_position = source_pose[static_cast<std::size_t>(goal_bone)].position;
                    }
                    IkSolveResult solved;
                    if (!solve_internal_ik(skeleton, constraint, pose, solved)) {
                        std::string detail;
                        for (const IkSolveWarning& warning : solved.warnings) {
                            detail += (detail.empty() ? "" : "; ") + warning.code + ": " + warning.message;
                        }
                        return fail_with("collapse: the constraint '" + constraint.name + "' cannot be solved for frame " +
                                    std::to_string(frame) + " (" + detail + ")");
                    }
                    solves++;
                    std::snprintf(buffer, sizeof(buffer),
                                  "collapse.solve: frame=%d constraint=%s outcome=%s residual=%.9g iterations=%d "
                                  "moved=%s zero_displacement=%s chain_length=%.9g root_to_goal=%.9g goal=%s",
                                  frame, constraint.name.c_str(), ik_solve_outcome_name(solved.outcome),
                                  static_cast<double>(solved.residual), solved.iterations_used,
                                  solved.moved ? "true" : "false", solved.zero_displacement ? "true" : "false",
                                  static_cast<double>(solved.chain_length), static_cast<double>(solved.root_to_goal),
                                  entry->has_goal ? "explicit" : "snapshot(end_effector)");
                    info(buffer);
                    for (const IkSolveWarning& warning : solved.warnings) {
                        const std::string key = warning.code + "|" + warning.message;
                        auto seen = solve_warning_seen.find(key);
                        if (seen == solve_warning_seen.end()) {
                            solve_warning_seen.emplace(key, SolveWarningSeen{frame, 1, warning.code});
                            warn("frame " + std::to_string(frame) + ": " + warning.code + ": " + warning.message);
                        } else {
                            seen->second.count++;
                        }
                    }
                    // 链式：下一条约束以这一条的**解**为初值（约束集是「一套」，不是各自独立的一堆）。
                    pose = solved.bones;

                    for (std::size_t k = 0; k < constraint.links.size(); k++) {
                        const BoneIndex bone = constraint.links[k].bone;
                        const std::size_t index = static_cast<std::size_t>(bone);
                        const BoneIndex parent = skeleton.bones[index].parent;
                        const Quat parent_world =
                            parent >= 0 && static_cast<std::size_t>(parent) < pose.size()
                                ? pose[static_cast<std::size_t>(parent)].rotation
                                : Quat{};
                        const Quat local_new =
                            quat_normalize(quat_mul(quat_conjugate(parent_world), pose[index].rotation));
                        const Quat anim_new = write_back_rotation(source_bones[index], local_new);
                        const SampledBoneMotion& sampled_bone = sample_at(frame).bones[index];
                        const Vec3 sampled_translate = sampled_bone.has_keys ? sampled_bone.translate : Vec3{};
                        BoneKeyGroup* group = find_group(output, skeleton.bones[index].name);
                        if (group == nullptr) {
                            BoneKeyGroup created;
                            created.name = skeleton.bones[index].name;
                            output.bone_groups.push_back(created);
                            group = &output.bone_groups.back();
                            info("collapse.track: created a key track for " + ik_bone_label(skeleton, bone) +
                                 " (the source motion carries no key for it at all; the solved FK value needs one)");
                        }
                        const bool inserted = write_link_key(*group, frame, anim_new, sampled_translate);
                        std::snprintf(buffer, sizeof(buffer),
                                      "collapse.key: frame=%d bone=%s kind=%s anim_rotation=(%.9g,%.9g,%.9g,%.9g) "
                                      "anim_translate=(%.9g,%.9g,%.9g)",
                                      frame, ik_bone_label(skeleton, bone).c_str(), inserted ? "added" : "changed",
                                      static_cast<double>(anim_new.x), static_cast<double>(anim_new.y),
                                      static_cast<double>(anim_new.z), static_cast<double>(anim_new.w),
                                      static_cast<double>(sampled_translate.x),
                                      static_cast<double>(sampled_translate.y),
                                      static_cast<double>(sampled_translate.z));
                        info(buffer);
                    }
                }
                intended_poses.emplace(frame, pose);

                if (!fold_pmx_ik) concede_frame_ik(frame);
            }

            //     整段（含源动作一个记录都没有的那种动作）都不会解算它。
            if (fold_pmx_ik && !conflicting_ik.empty()) {
                for (BoneIndex ik_bone : conflicting_ik) {
                    const std::string name = skeleton.bones[static_cast<std::size_t>(ik_bone)].name;
                    std::vector<FrameIndex> overridden;
                    for (auto& record : output.ik_frames) {
                        for (std::pair<std::string, bool>& state : record.second) {
                            if (state.first != name || !state.second) continue;
                            state.second = false;
                            overridden.push_back(record.first);
                        }
                    }
                    std::vector<std::pair<std::string, bool>>& at_zero = output.ik_frames[0];
                    bool had_at_zero = false;
                    for (std::pair<std::string, bool>& state : at_zero) {
                        if (state.first != name) continue;
                        had_at_zero = true;
                        state.second = false;
                    }
                    if (!had_at_zero) at_zero.push_back(std::make_pair(name, false));
                    std::string frame_list;
                    for (FrameIndex f : overridden) {
                        frame_list += (frame_list.empty() ? "" : ",") + std::to_string(f);
                    }
                    std::snprintf(buffer, sizeof(buffer),
                                  "collapse.pmx_ik.whole_motion: bone=%s is OFF over the whole motion "
                                  "[0..%d] (an off record at frame 0%s); the source motion's own IK state was ON at %zu "
                                  "record frame(s) [%s] and those were overridden to off, so a consumer replaying this "
                                  "file NEVER solves this chain -- the model's own IK contribution lives in the FK keys "
                                  "instead (collapse.fold). --pmx_ik_fold off is the counter proof knob: it leaves the "
                                  "model's IK live and the untouched frames drift",
                                  ik_bone_label(skeleton, ik_bone).c_str(), max_frame,
                                  had_at_zero ? "" : ", added", overridden.size(), frame_list.c_str());
                    info(buffer);
                }
            }
            for (const auto& fold_entry : fold_stats) {
                const BoneIndex bone = fold_entry.first;
                std::snprintf(buffer, sizeof(buffer),
                              "collapse.fold: bone=%s keys_written=%zu inserted=%zu "
                              "ik_contribution_frames=%zu -- the model's own IK contribution is folded into this bone's "
                              "anim rotation over the WHOLE motion [0..%d]; the keys are dense so that every frame's "
                              "sampled value IS the intended value (no extrapolation of a newly inserted key)",
                              ik_bone_label(skeleton, bone).c_str(), fold_entry.second.written,
                              fold_entry.second.inserted, fold_entry.second.folded, max_frame);
                info(buffer);
            }
            for (const auto& repeated : solve_warning_seen) {
                if (repeated.second.count <= 1) continue;
                std::snprintf(buffer, sizeof(buffer),
                              "collapse.solve_warning_repeat: %s fired on %zu frame(s) (first at frame %d); the line above "
                              "with that code carries the detail, this is the same warning on the other frames",
                              repeated.second.code.c_str(), repeated.second.count,
                              static_cast<int>(repeated.second.first_frame));
                warn(buffer);
            }
        }

        const std::vector<BoneKeyChange> changes = diff_bone_keys(baseline.bone_groups, output.bone_groups);
        std::set<FrameIndex> changed_frames;
        std::size_t added = 0, modified = 0, removed = 0;
        for (const BoneKeyChange& change : changes) {
            changed_frames.insert(change.frame);
            if (std::string(change.kind) == "added") {
                added++;
            } else if (std::string(change.kind) == "changed") {
                modified++;
            } else {
                removed++;
            }
        }
        std::set<FrameIndex> expected_frames;
        for (const IkTakeoverFrame& entry : graph.takeover) expected_frames.insert(entry.frame);
        // 折叠只动链节（值 = 该帧的源姿态 / 解算结果）：别的骨、别的段的记录一个字节都不许变。
        std::set<FrameIndex> allowed_frames = expected_frames;
        if (fold_pmx_ik && !expected_frames.empty()) {
            for (FrameIndex frame = 0; frame <= max_frame; frame++) allowed_frames.insert(frame);
        }
        for (FrameIndex frame : changed_frames) {
            if (allowed_frames.count(frame) != 0) continue;
            return fail_with("internal error: the collapse changed " + std::to_string(changed_frames.size()) +
                        " frame(s) but frame " + std::to_string(frame) +
                        " was neither taken over nor a frame of the whole motion fold -- 'the untouched frames keep "
                        "the source's own values' would be false");
        }
        {
            std::string frame_list;
            for (FrameIndex frame : changed_frames) {
                frame_list += (frame_list.empty() ? "" : ",") + std::to_string(frame);
            }
            std::snprintf(buffer, sizeof(buffer),
                          "collapse.diff: added=%zu changed=%zu removed=%zu frames=[%s] (baseline=%zu bone keys, "
                          "output=%zu bone keys)",
                          added, modified, removed, frame_list.c_str(),
                          baseline.to_vmd_file().bone_keys.size(), output.to_vmd_file().bone_keys.size());
            info(buffer);
        }
        if (!expected_frames.empty()) {
            std::string frame_list;
            for (FrameIndex frame : expected_frames) {
                frame_list += (frame_list.empty() ? "" : ",") + std::to_string(frame);
            }
            std::snprintf(buffer, sizeof(buffer), "collapse.takeover: frames=%zu [%s] solves=%zu initial_source=%s",
                          expected_frames.size(), frame_list.c_str(), solves, initial_source.c_str());
            info(buffer);
        } else {
            info("collapse.takeover: frames=0 | nothing was taken over, so the output is the source motion's own "
                 "bytes (that is what 'convert then collapse is byte identical' means, ADR-0011)");
        }

        // 原子改名），自检通过之后才改名到 --output；自检失败就把 .partial 删掉。理由：rc=1 的产物是我们
        // **没验证过**的一份文件，留在盘上会被「忽略 rc」的下游脚本当成交付物。
        const std::string partial_path = output_path + ".partial";
        {
            std::string write_error;
            std::vector<std::string> write_warnings;
            if (!io::write_vmd(partial_path, output.to_vmd_file(), &write_error, &write_warnings)) {
                return fail_with("cannot write '" + partial_path + "': " + write_error);
            }
            for (const std::string& text : write_warnings) warn("vmd: " + text);
        }
        std::vector<std::uint8_t> output_bytes;
        if (!read_binary_file(partial_path, output_bytes, error)) {
            return fail_with("cannot read back the collapsed file '" + partial_path + "': " + error);
        }

        //   逐骨含付与子）；这里只把超出范围的偏差**如实报出来**（WARN，不拦交付）——
        std::vector<char> in_scope(skeleton.bones.size(), 0);
        for (BoneIndex bone : affected) {
            if (static_cast<std::size_t>(bone) < in_scope.size()) in_scope[static_cast<std::size_t>(bone)] = 1;
        }
        float worst_position = 0.0f;
        float worst_rotation = 0.0f;
        float worst_out_of_scope_position = 0.0f;
        float worst_out_of_scope_rotation = 0.0f;
        FrameIndex worst_out_of_scope_frame = 0;
        BoneIndex worst_out_of_scope_bone = -1;
        std::size_t compared = 0;
        {
            ModelInstance replay = model;
            replay.motion = Motion();
            replay.warnings.clear();
            Motion replay_camera;
            if (!load_motion_file(partial_path, replay, replay_camera, error)) {
                return fail_with("cannot re-read the collapsed motion '" + partial_path + "': " + error);
            }
            Scene replay_scene;
            replay_scene.models.push_back(std::move(replay));
            replay_scene.timeline.start = 0;
            replay_scene.timeline.end = max_frame;
            replay_scene.timeline.fps = kTimelineFPS;
            SkeletonEvaluator replay_evaluator(nullptr, 1, std::string());
            for (const auto& entry : intended_poses) {
                replay_evaluator.evaluate(replay_scene, entry.first);
                if (replay_evaluator.results().empty() ||
                    replay_evaluator.results().front().bones.size() != skeleton.bones.size()) {
                    return fail_with("the replay of '" + partial_path +
                                "' did not produce one world transform per bone for frame " +
                                std::to_string(entry.first));
                }
                const std::vector<IkBoneTransform> replayed =
                    ik_world_pose_from_evaluation(replay_evaluator.results().front().bones);
                for (std::size_t i = 0; i < replayed.size() && i < entry.second.size(); i++) {
                    const float position_error = length(replayed[i].position - entry.second[i].position);
                    const float rotation_error = ik_rotation_angle(replayed[i].rotation, entry.second[i].rotation);
                    if (i >= in_scope.size() || in_scope[i] == 0) {
                        if (position_error > worst_out_of_scope_position) {
                            worst_out_of_scope_position = position_error;
                            worst_out_of_scope_rotation = rotation_error;
                            worst_out_of_scope_frame = entry.first;
                            worst_out_of_scope_bone = static_cast<BoneIndex>(i);
                        }
                        continue;
                    }
                    compared++;
                    if (position_error > kSelfCheckPositionTolerance ||
                        rotation_error > kSelfCheckRotationTolerance) {
                        std::snprintf(buffer, sizeof(buffer),
                                      "collapse.selfcheck.bone: frame=%d bone=%s position_error=%.9g "
                                      "rotation_error=%.9g",
                                      entry.first, ik_bone_label(skeleton, static_cast<BoneIndex>(i)).c_str(),
                                      static_cast<double>(position_error), static_cast<double>(rotation_error));
                        warn(buffer);
                    }
                    worst_position = std::fmax(worst_position, position_error);
                    worst_rotation = std::fmax(worst_rotation, rotation_error);
                }
            }
        }
        std::snprintf(buffer, sizeof(buffer),
                      "collapse.selfcheck: frames=%zu samples=%zu max_position_error=%.9g max_rotation_error=%.9g "
                      "(the file ON DISK replayed through our own evaluator vs the INTENDED pose: the frame's own "
                      "evaluated pose on the folded frames and the solver's answer on the explicit --goal frames; "
                      "tolerance %.9g / %.9g). SCOPE=%s: the %zu bone(s) this fold actually writes (the chain links "
                      "and their subtrees); a chain link's APPEND CHILD is outside it on purpose -- the replay lets "
                      "it follow its parent, and the product-vs-session criterion (tests/test_41_*) is what gates it",
                      intended_poses.size(), compared, static_cast<double>(worst_position),
                      static_cast<double>(worst_rotation), static_cast<double>(kSelfCheckPositionTolerance),
                      static_cast<double>(kSelfCheckRotationTolerance), "ik_constraint_affected_bones",
                      affected.size());
        info(buffer);
        if (worst_out_of_scope_position > kSelfCheckPositionTolerance ||
            worst_out_of_scope_rotation > kSelfCheckRotationTolerance) {
            std::snprintf(buffer, sizeof(buffer),
                          "collapse.selfcheck.out_of_scope: frame=%d bone=%s position_error=%.9g rotation_error=%.9g "
                          "-- this bone is NOT written by the fold (it is outside ik_constraint_affected_bones: an "
                          "append child of a chain link follows its parent in the replay), so it is NOT gated here; "
                          "the SESSION is its judge (product vs session, tests/test_41_*). On the explicit --goal "
                          "path the internal CCD's answer freezes such bones at the source pose while a pure FK "
                          "replay lets them follow -- that is the documented applicability limit of --goal "
                          "(measured on the miku leg chain; the reading itself is policy-removed, all of it on "
                          "左足D / 左ひざD / 左足首D)",
                          worst_out_of_scope_frame,
                          worst_out_of_scope_bone >= 0
                              ? ik_bone_label(skeleton, worst_out_of_scope_bone).c_str()
                              : "?",
                          static_cast<double>(worst_out_of_scope_position),
                          static_cast<double>(worst_out_of_scope_rotation));
            warn(buffer);
        }
        if (worst_position > kSelfCheckPositionTolerance || worst_rotation > kSelfCheckRotationTolerance) {
            std::error_code remove_error;
            std::filesystem::remove(partial_path, remove_error);
            return fail_with("collapse.selfcheck_failed: replaying the collapsed file deviates from the intended pose by "
                        "up to " + ik_text_number(worst_position) + " MMD units / " +
                        ik_text_number(worst_rotation) + " rad, above the tolerance " +
                        ik_text_number(kSelfCheckPositionTolerance) + " / " +
                        ik_text_number(kSelfCheckRotationTolerance) +
                        ": the written back FK keys do not reproduce the solve, so this file is NOT handed out and the "
                        "unverified '" + partial_path + "' was removed (nothing was left at '" + output_path + "')");
        }
        {
            std::error_code rename_error;
            std::filesystem::rename(partial_path, output_path, rename_error);
            if (rename_error) {
                std::error_code cleanup_error;
                std::filesystem::remove(partial_path, cleanup_error);
                return fail_with("cannot move '" + partial_path + "' onto '" + output_path + "': " +
                            rename_error.message());
            }
        }

        std::snprintf(buffer, sizeof(buffer),
                      "collapse.output: path=%s bytes=%zu (source=%zu bytes, difference=%+lld) bone_keys=%zu "
                      "morph_keys=%zu camera_keys=%zu ik_frames=%zu pmx_ik_fold=%s",
                      output_path.c_str(), output_bytes.size(), source_bytes.size(),
                      static_cast<long long>(output_bytes.size()) - static_cast<long long>(source_bytes.size()),
                      output.to_vmd_file().bone_keys.size(), output.morph_keys.size(), output.camera_keys.size(),
                      output.ik_frames.size(), pmx_ik_fold.c_str());
        info(buffer);
        std::snprintf(buffer, sizeof(buffer),
                      "collapse: %zu frame(s) taken over, %zu solve(s), %zu bone key change(s), pmx_ik_fold=%s; the "
                      "frames that were never taken over keep the source pose (dense link keys, and the model's own "
                      "IK off over the whole motion when it drives a taken over chain)",
                      graph.takeover.size(), solves, changes.size(), pmx_ik_fold.c_str());
        result.log.push_back(log_line(LogLevel::Ok, buffer));
        return result;
    };
    return op;
}

}  // namespace mmdm

namespace {
const bool k_collapse_registered = mmdm::add_operator(mmdm::make_collapse_operator());
}  // namespace
