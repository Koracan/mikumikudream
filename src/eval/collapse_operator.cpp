#include "core/switch.h"
#include "eval/ik_cli_text.h"
#include "eval/ik_constraint_graph.h"
#include "eval/ik_pose.h"
#include "eval/internal_ik.h"
#include "eval/key_space.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "eval/motion_sampler.h"
#include "eval/skeleton_evaluator.h"
#include "eval/vmd_draft.h"
#include "io/pmx_reader.h"
#include "io/text_encoding.h"
#include "io/vmd_file.h"
#include "io/vmd_reader.h"
#include "operators/registry.h"
#include "mmd/names.h"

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

OperatorResult fail(const std::string &message) {
    OperatorResult result;
    result.ok = false;
    const std::string line = log_line(LogLevel::Fail, message);
    result.log.push_back(line);
    std::cerr << line << std::endl;
    return result;
}

bool read_binary_file(const std::string &path, std::vector<std::uint8_t> &out, std::string &error) {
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
    if (size > 0)
        file.read(reinterpret_cast<char *>(out.data()), size);
    if (!file) {
        error = "read failed: " + path;
        return false;
    }
    return true;
}

bool same_key(const io::VmdBoneKey &a, const io::VmdBoneKey &b) {
    if (a.bone_name != b.bone_name || a.frame != b.frame)
        return false;
    for (int i = 0; i < 3; i++) {
        if (a.position[i] != b.position[i])
            return false;
    }
    for (int i = 0; i < 4; i++) {
        if (a.rotation[i] != b.rotation[i])
            return false;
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
    const char *kind = "changed";
};

std::vector<BoneKeyChange> diff_bone_keys(const std::vector<BoneKeyGroup> &before,
                                          const std::vector<BoneKeyGroup> &after) {
    std::map<std::pair<std::string, FrameIndex>, const io::VmdBoneKey *> old_keys;
    std::map<std::pair<std::string, FrameIndex>, const io::VmdBoneKey *> new_keys;
    for (const BoneKeyGroup &group : before) {
        for (const DraftBoneKey &entry : group.keys) {
            old_keys[std::make_pair(group.name, static_cast<FrameIndex>(entry.key.frame))] = &entry.key;
        }
    }
    for (const BoneKeyGroup &group : after) {
        for (const DraftBoneKey &entry : group.keys) {
            new_keys[std::make_pair(group.name, static_cast<FrameIndex>(entry.key.frame))] = &entry.key;
        }
    }
    std::vector<BoneKeyChange> changes;
    for (const auto &entry : new_keys) {
        const auto old = old_keys.find(entry.first);
        if (old == old_keys.end()) {
            changes.push_back(BoneKeyChange{entry.first.first, entry.first.second, "added"});
        } else if (!same_key(*old->second, *entry.second)) {
            changes.push_back(BoneKeyChange{entry.first.first, entry.first.second, "changed"});
        }
    }
    for (const auto &entry : old_keys) {
        if (new_keys.count(entry.first) == 0) {
            changes.push_back(BoneKeyChange{entry.first.first, entry.first.second, "removed"});
        }
    }
    std::sort(changes.begin(), changes.end(), [](const BoneKeyChange &a, const BoneKeyChange &b) {
        if (a.frame != b.frame)
            return a.frame < b.frame;
        return a.bone < b.bone;
    });
    return changes;
}

BoneKeyGroup *find_group(VmdDraft &draft, const std::string &name) {
    for (BoneKeyGroup &group : draft.bone_groups) {
        if (group.name == name)
            return &group;
    }
    return nullptr;
}

bool has_key_at(const BoneKeyGroup &group, FrameIndex frame) {
    for (const DraftBoneKey &entry : group.keys) {
        if (static_cast<FrameIndex>(entry.key.frame) == frame)
            return true;
    }
    return false;
}

bool is_unit_quat(const Quat &q) { return q.x == 0.0f && q.y == 0.0f && q.z == 0.0f && q.w == 1.0f; }

bool write_link_key(BoneKeyGroup &group, FrameIndex frame, const Quat &rotation, const Vec3 &sampled_translate) {
    for (DraftBoneKey &entry : group.keys) {
        if (static_cast<FrameIndex>(entry.key.frame) != frame)
            continue;
        entry.key.rotation[0] = rotation.x;
        entry.key.rotation[1] = rotation.y;
        entry.key.rotation[2] = rotation.z;
        entry.key.rotation[3] = rotation.w;
        return false;
    }
    DraftBoneKey entry;
    entry.file_record = -1;
    entry.order = draft_order_for_insert(group.keys, frame);
    io::VmdBoneKey &key = entry.key;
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

Quat write_back_rotation(const BonePose &source_pose, const Quat &local_new) {
    const Quat ik_old = quat_normalize(source_pose.ik_rotate);
    const Quat append_old = quat_normalize(source_pose.append_rotate);
    const Quat anim_old = quat_normalize(source_pose.anim_rotate);
    const Quat local_old = quat_normalize(source_pose.rotate);
    const Quat c_old =
        quat_normalize(quat_mul(quat_conjugate(ik_old), quat_mul(local_old, quat_conjugate(append_old))));
    const Quat base_old = quat_normalize(quat_mul(quat_conjugate(anim_old), c_old));
    return key_space_rotation(local_new, append_old, base_old);
}

//   一个控制器在哪（世界坐标）：值的唯一来源是 read_controller_value，落地的唯一解是 controller_in_world。
//   骨型控制器的值就在那根骨里，MMD 的语义是「IK 目标 = 那根骨的世界位置」。
bool controller_place_in_world(const ModelInstance &model, const std::vector<IkBoneTransform> &pose,
                               const std::string &name, FrameIndex frame, Vec3 &out, std::string &error) {
    const ControllerReading reading = read_controller_value(model, name, frame);
    if (reading.place.kind == ControllerKind::Missing) {
        error = "'" + name +
                "' is neither a bone of this model nor a controller track of this motion (a VMD carries"
                " no controller track, so only a controller that is also a bone can be read back from one)";
        return false;
    }
    if (reading.place.kind == ControllerKind::Bone) {
        const std::size_t index = static_cast<std::size_t>(reading.place.bone);
        if (index >= pose.size()) {
            error = "'" + name + "' is bone " + std::to_string(index) + " and this frame's pose has " +
                    std::to_string(pose.size()) + " bone(s)";
            return false;
        }
        out = pose[index].position;
        return true;
    }
    ControllerTrack track;
    track.name = name;
    track.parent_bone = reading.parent_bone;
    track.rest = reading.rest;
    Mat4 parent_world = mat4_identity();
    if (!reading.parent_bone.empty()) {
        const BoneIndex parent = model.skeleton().find(reading.parent_bone);
        if (parent < 0 || static_cast<std::size_t>(parent) >= pose.size()) {
            error = "the controller '" + name + "' is captured in the parent bone '" + reading.parent_bone +
                    "', which this model does not carry";
            return false;
        }
        parent_world = mat4_from_trs(pose[static_cast<std::size_t>(parent)].position,
                                     pose[static_cast<std::size_t>(parent)].rotation);
    }
    SampledController value;
    value.has_keys = reading.has_key;
    value.offset = reading.value;
    value.rotation = reading.rotation;
    out = controller_in_world(track, value, parent_world).position;
    return true;
}

struct FoldBoundaryViolation {
    BoneIndex ik_bone = -1;
    std::vector<BoneIndex> rotates_outside;
    std::vector<BoneIndex> cannot_reproduce;
};

constexpr std::size_t kFoldBoundaryNameCap = 16;

std::vector<BoneIndex> subtree_including(const DeformSkeleton &skeleton, BoneIndex root) {
    IkConstraint probe;
    IkConstraintLink link;
    link.bone = root;
    probe.links.push_back(link);
    const std::vector<IkConstraint> constraints{probe};
    return ik_constraint_affected_bones(skeleton, constraints);
}

std::string bone_name_list(const DeformSkeleton &skeleton, const std::vector<BoneIndex> &bones, std::size_t cap) {
    std::string text;
    for (std::size_t i = 0; i < bones.size(); i++) {
        if (i == cap) {
            text += ",...(+";
            text += std::to_string(bones.size() - cap);
            text += " more)";
            break;
        }
        if (!text.empty())
            text += ",";
        text += ik_bone_label(skeleton, bones[i]);
    }
    return text;
}

std::string fold_boundary_message(const DeformSkeleton &skeleton, const std::string &chain_labels,
                                  const std::vector<FoldBoundaryViolation> &violations, FrameIndex max_frame) {
    std::string text =
        "collapse.fold_boundary: the model's own IK drives bones OUTSIDE the chain this graph folds, so a PURE FK "
        "product cannot reproduce the source pose. ";
    text += std::to_string(violations.size());
    text += " IK bone(s) intersect the chain but rotate bones the fold never writes: ";
    for (std::size_t i = 0; i < violations.size(); i++) {
        const FoldBoundaryViolation &violation = violations[i];
        if (i != 0)
            text += "; ";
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
    text +=
        "] -- the rotation those IK bones applied to the bones named above lands in NO key a pure FK consumer "
        "can read, so a consumer replaying this file drifts exactly there (that is the deviation the self check "
        "used to report as bare numbers). WHAT TO DO: (1) fold those bones too -- add every bone in the "
        "rotates-outside-the-chain list to --chain (root to tip), move --end to a descendant of the last link, "
        "re-run fk_to_ik so the graph matches the model, then collapse again; (2) pick a chain the model's own IK does not drive outside of (the arm "
        "chain of a model with no arm IK is the common case); (3) there is deliberately NO 'accept the "
        "difference' switch: a product that cannot reproduce the source pose is not handed out, and the self "
        "check would refuse it anyway (its tolerance is not a knob).";
    return text;
}

}

Operator make_collapse_operator() {
    Operator op{"collapse", {kWayExecute, false, false, OperatorVisibility::Visible, false}};
    op.summary =
        "turn a model, a motion and a constraint graph into a plain FK motion that plays the same without any IK";
    op.params = {
        {"model", true, "PMX/PMD file to read (one model instance per run)", "", ParamType::Text},
        {"motion", true, "the source VMD motion to collapse", "", ParamType::Text},
        {"bindings", false,
         "the constraint graph (written by fk_to_ik or ik_graph_from_model). Optional: without it nothing is driven and the output is the source motion byte for byte",
         "", ParamType::Text},
        {"output", true,
         "write the collapsed FK motion here. A run that fails its self check leaves no file behind, not even a partial one",
         "", ParamType::Text},
        {"initial", false,
         "starting pose for the frames a controller goal has to be solved on: source (default) starts from that frame's own FK pose, cleared starts the chain from its rest pose, so the same edit is solved from two different starting points. Frames whose goal is a bone are folded from their own evaluated pose and never solved",
         "", ParamType::Text},
        {"pmx_ik_fold", false,
         "on (default) = the model's own IK is folded away over the whole motion, so a player that only reads FK keys reproduces every frame. off = the IK is switched off at the taken-over frames only, which leans on the player's own IK re-solving from the keys just written",
         "", ParamType::Switch},
    };
    op.execute = [](const Params &params) -> OperatorResult {
        OperatorResult result;
        const auto param = [&params](const char *name) -> std::string {
            const auto it = params.find(name);
            return it == params.end() ? std::string() : it->second;
        };
        const auto info = [&result](const std::string &text) { result.log.push_back(log_line(LogLevel::Info, text)); };
        const auto warn = [&result](const std::string &text) { result.log.push_back(log_line(LogLevel::Warn, text)); };
        const auto fail_with = [&result](const std::string &message) {
            result.ok = false;
            const std::string line = log_line(LogLevel::Fail, message);
            result.log.push_back(line);
            std::cerr << line << std::endl;
            return result;
        };

        const std::string model_path = param("model");
        if (model_path.empty())
            return fail_with("collapse requires --model <pmx>");
        const std::string motion_path = param("motion");
        if (motion_path.empty())
            return fail_with("collapse requires --motion <vmd>");
        const std::string output_path = param("output");
        if (output_path.empty())
            return fail_with("collapse requires --output <vmd>");
        std::string initial_source = ik_trim(param("initial"));
        if (initial_source.empty())
            initial_source = "source";
        if (initial_source != "source" && initial_source != "cleared") {
            return fail_with("--initial must be 'source' or 'cleared', got '" + initial_source + "'");
        }
        Switch pmx_ik_fold_value = Switch::On;
        if (!parse_switch_or_default(param("pmx_ik_fold"), Switch::On, &pmx_ik_fold_value)) {
            return fail_with("--pmx_ik_fold must be 'on' or 'off', got '" + param("pmx_ik_fold") + "'");
        }
        const std::string pmx_ik_fold = switch_canonical_text(pmx_ik_fold_value);
        const bool fold_pmx_ik = pmx_ik_fold_value == Switch::On;

        ModelInstance model;
        std::string error;
        LoadStats load_stats;
        if (!load_model_file(model_path, model, error, &load_stats)) {
            return fail_with("cannot read model '" + model_path + "': " + error);
        }
        const DeformSkeleton &skeleton = model.skeleton();
        if (skeleton.bones.empty())
            return fail_with("model '" + model_path + "' has no bones");
        std::vector<std::uint8_t> source_bytes;
        if (!read_binary_file(motion_path, source_bytes, error)) {
            return fail_with("cannot read the source motion '" + motion_path + "': " + error);
        }
        Motion camera_motion;
        MotionLoadStats motion_stats;
        if (!load_motion_file(motion_path, model, camera_motion, error, &motion_stats)) {
            return fail_with("cannot read motion '" + motion_path + "': " + error);
        }
        for (const SceneWarning &warning : model.warnings) {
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
        if (!reproduction.ok)
            return fail_with("cannot re-encode the source motion: " + reproduction.error);
        for (const std::string &text : reproduction.warnings)
            warn("vmd: " + text);
        const std::vector<std::uint8_t> &baseline_bytes = reproduction.bytes;
        if (!reproduction.matches_source) {
            const std::size_t at = reproduction.first_difference;
            std::snprintf(
                buffer, sizeof(buffer),
                "collapse.source_not_reproducible: re-encoding the source motion WITHOUT any controller key gives "
                "%zu bytes against the source file's %zu, and the first difference is at byte %zu. The "
                "untouched frames are promised to be handed back BYTE FOR BYTE, so this operator "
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
            if (!file)
                return fail_with("cannot open the constraint graph '" + bindings_path + "' for reading");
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
        VmdDraft output = baseline;
        std::map<FrameIndex, std::vector<IkBoneTransform>> intended_poses;
        std::size_t solves = 0;
        std::vector<BoneIndex> affected;

        //   「这一帧由 IK 驱动」就是「这一帧有没有那个控制器的键」：驱动帧从动作里读，图里没有账。
        const std::vector<FrameIndex> driven_frames = ik_constraint_graph_driven_frame_list(graph, model.motion);
        bool any_controller_goal = false;
        for (const IkConstraint &constraint : graph.constraints) {
            if (constraint.goal_kind == IkGoalKind::kController)
                any_controller_goal = true;
        }

        //   一帧都没有被驱动（这张图的控制器在这份动作里一个键都没有）时，折叠就是恒等：输出是源动作自己的字节。
        if (!graph.constraints.empty() && !driven_frames.empty()) {
            MotionSampler sampler(model);
            std::map<FrameIndex, SampledMotion> samples;
            const auto sample_at = [&](FrameIndex frame) -> const SampledMotion & {
                const auto it = samples.find(frame);
                if (it != samples.end())
                    return it->second;
                SampledMotion sampled;
                sampler.sample(frame, sampled);
                return samples.emplace(frame, sampled).first->second;
            };

            affected = ik_constraint_affected_bones(skeleton, graph.constraints);
            std::vector<BoneIndex> conflicting_ik;
            for (std::size_t b = 0; b < skeleton.bones.size(); b++) {
                const BoneIk &ik = skeleton.bones[b].ik;
                if (!ik.enabled)
                    continue;
                bool intersects = std::find(affected.begin(), affected.end(), ik.target) != affected.end();
                for (const IkJointLimit &limit : ik.joint_limits) {
                    if (std::find(affected.begin(), affected.end(), limit.bone) != affected.end())
                        intersects = true;
                }
                if (intersects)
                    conflicting_ik.push_back(static_cast<BoneIndex>(b));
            }

            //   折叠一条 IK 要写哪两笔，语义只有一份（motion_edit 的 ik_switch_concession）：折叠那一帧关掉、
            //   区间之后那一帧按源动作恢复。会话折叠写的也是这一份，这里只把它落到这份逐字节保序的 draft 上。
            const auto concede_frame_ik = [&](FrameIndex frame) {
                for (BoneIndex ik_bone : conflicting_ik) {
                    const std::string name = skeleton.bones[static_cast<std::size_t>(ik_bone)].name;
                    const bool enabled_at_frame = sample_at(frame).ik_enabled[static_cast<std::size_t>(ik_bone)] != 0;
                    const bool restore_state =
                        enabled_at_frame && sample_at(frame + 1).ik_enabled[static_cast<std::size_t>(ik_bone)] != 0;
                    const IkSwitchConcession concession = ik_switch_concession(frame, enabled_at_frame, restore_state);
                    if (!concession.writes) {
                        std::snprintf(buffer, sizeof(buffer),
                                      "collapse.pmx_ik: frame=%d bone=%s state=off_in_the_source (nothing written: the "
                                      "consumer's replay will not solve this chain on this frame)",
                                      frame, ik_bone_label(skeleton, ik_bone).c_str());
                        info(buffer);
                        continue;
                    }
                    const auto set_state = [&name](std::vector<std::pair<std::string, bool>> &list, bool value) {
                        for (std::pair<std::string, bool> &state : list) {
                            if (state.first == name) {
                                state.second = value;
                                return;
                            }
                        }
                        list.push_back(std::make_pair(name, value));
                    };
                    set_state(output.ik_frames[concession.off_frame], false);
                    set_state(output.ik_frames[concession.restore_frame], concession.restore_enabled);
                    std::snprintf(
                        buffer, sizeof(buffer),
                        "collapse.pmx_ik: frame=%d bone=%s state=on_in_the_source -> wrote off@%d and restored "
                        "the source state (%s)@%d, so ONLY this frame's semantics change: the model's own IK "
                        "would otherwise re-solve this chain when a consumer replays it and overwrite "
                        "the FK keys we just wrote",
                        frame, ik_bone_label(skeleton, ik_bone).c_str(), concession.off_frame,
                        concession.restore_enabled ? "on" : "off", concession.restore_frame);
                    info(buffer);
                }
            };

            {
                std::set<BoneIndex> chain_links;
                for (const IkConstraint &constraint : graph.constraints) {
                    for (const IkConstraintLink &link : constraint.links) {
                        if (link.bone < 0 || static_cast<std::size_t>(link.bone) >= skeleton.bones.size())
                            continue;
                        chain_links.insert(link.bone);
                    }
                }
                std::string chain_labels;
                for (BoneIndex link : chain_links) {
                    chain_labels += (chain_labels.empty() ? "" : ",") + ik_bone_label(skeleton, link);
                }
                std::vector<FoldBoundaryViolation> violations;
                for (BoneIndex ik_bone : conflicting_ik) {
                    const BoneIk &ik = skeleton.bones[static_cast<std::size_t>(ik_bone)].ik;
                    FoldBoundaryViolation violation;
                    violation.ik_bone = ik_bone;
                    for (const IkJointLimit &limit : ik.joint_limits) {
                        const BoneIndex joint = limit.bone;
                        if (joint < 0 || static_cast<std::size_t>(joint) >= skeleton.bones.size())
                            continue;
                        if (chain_links.count(joint) != 0)
                            continue;
                        if (std::find(violation.rotates_outside.begin(), violation.rotates_outside.end(), joint) ==
                            violation.rotates_outside.end()) {
                            violation.rotates_outside.push_back(joint);
                        }
                    }
                    if (violation.rotates_outside.empty())
                        continue;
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
                        for (BoneIndex dragged : subtree_including(skeleton, joint))
                            remember(dragged);
                    }
                    bool grew = true;
                    while (grew) {
                        grew = false;
                        for (std::size_t b = 0; b < skeleton.bones.size(); b++) {
                            const BoneAppend &append = skeleton.bones[b].append;
                            if (append.external || append.parent < 0)
                                continue;
                            if (!append.orientation && !append.translation)
                                continue;
                            if (std::find(violation.cannot_reproduce.begin(), violation.cannot_reproduce.end(),
                                          append.parent) == violation.cannot_reproduce.end()) {
                                continue;
                            }
                            const std::size_t before = violation.cannot_reproduce.size();
                            for (BoneIndex dragged : subtree_including(skeleton, static_cast<BoneIndex>(b))) {
                                remember(dragged);
                            }
                            if (violation.cannot_reproduce.size() != before)
                                grew = true;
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
            scene.models.push_back(model);
            SkeletonEvaluator evaluator(nullptr, 1, std::string());
            const std::vector<IkBoneTransform> rest_pose = ik_rest_world_pose(skeleton);
            bool evaluator_warnings_logged = false;
            // 静置膝角 0 度天然落在限位盒 [-180,-0.5] 外，逐帧重复同一条 WARN 会把每帧数字埋掉。

            struct SolveWarningSeen {
                FrameIndex first_frame;
                std::size_t count;
                std::string code;
            };
            std::map<std::string, SolveWarningSeen> solve_warning_seen;

            std::set<FrameIndex> scheduled;
            for (FrameIndex driven_frame : driven_frames)
                scheduled.insert(driven_frame);
            if (fold_pmx_ik) {
                for (FrameIndex frame = 0; frame <= max_frame; frame++)
                    scheduled.insert(frame);
            }
            struct FoldStats {
                std::size_t written = 0;
                std::size_t inserted = 0;
                std::size_t folded = 0;
            };
            std::map<BoneIndex, FoldStats> fold_stats;

            for (FrameIndex frame : scheduled) {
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
                const std::vector<BonePose> &source_bones = evaluator.results().front().bones;
                if (!evaluator_warnings_logged) {
                    evaluator_warnings_logged = true;
                    for (const EvalWarning &warning : evaluator.warnings()) {
                        warn("evaluate: " + warning.code + ": " + warning.message);
                    }
                }
                const std::vector<IkBoneTransform> source_pose = ik_world_pose_from_evaluation(source_bones);

                const auto fold_links = [&](FrameIndex fold_frame) {
                    for (const IkConstraint &constraint : graph.constraints) {
                        for (std::size_t k = 0; k < constraint.links.size(); k++) {
                            const BoneIndex bone = constraint.links[k].bone;
                            const std::size_t index = static_cast<std::size_t>(bone);
                            if (index >= source_bones.size())
                                continue;
                            const BonePose &source_bone = source_bones[index];
                            const bool identity_fold = is_unit_quat(source_bone.ik_rotate);
                            BoneKeyGroup *group = find_group(output, skeleton.bones[index].name);
                            if (identity_fold && group != nullptr && has_key_at(*group, fold_frame))
                                continue;
                            if (group == nullptr) {
                                BoneKeyGroup created;
                                created.name = skeleton.bones[index].name;
                                output.bone_groups.push_back(created);
                                group = &output.bone_groups.back();
                                info(
                                    "collapse.track: created a key track for " + ik_bone_label(skeleton, bone) +
                                    " (the source motion carries no key for it at all; the folded FK value needs one)");
                            }
                            const Quat anim_new =
                                identity_fold ? source_bone.anim_rotate
                                              : write_back_rotation(source_bone, quat_normalize(source_bone.rotate));
                            const SampledBoneMotion &sampled_bone = sample_at(fold_frame).bones[index];
                            const Vec3 sampled_translate = sampled_bone.has_keys ? sampled_bone.translate : Vec3{};
                            const bool inserted = write_link_key(*group, fold_frame, anim_new, sampled_translate);
                            FoldStats &stats = fold_stats[bone];
                            stats.written++;
                            if (inserted)
                                stats.inserted++;
                            if (!identity_fold)
                                stats.folded++;
                        }
                    }
                };

                if (!any_controller_goal) {
                    fold_links(frame);
                    if (!fold_pmx_ik)
                        concede_frame_ik(frame);
                    intended_poses.emplace(frame, source_pose);
                    continue;
                }

                std::vector<IkBoneTransform> pose = source_pose;
                if (initial_source == "cleared") {
                    for (BoneIndex bone : affected) {
                        const std::size_t index = static_cast<std::size_t>(bone);
                        if (index < pose.size() && index < rest_pose.size())
                            pose[index] = rest_pose[index];
                    }
                }

                for (const IkConstraint &base_constraint : graph.constraints) {
                    if (base_constraint.goal_kind != IkGoalKind::kController)
                        continue;
                    IkConstraint constraint = base_constraint;
                    Vec3 goal_position;
                    std::string goal_problem;
                    if (!controller_place_in_world(model, source_pose, constraint.goal_controller, frame, goal_position,
                                                   goal_problem)) {
                        return fail_with("collapse: frame " + std::to_string(frame) +
                                         " cannot read the goal of the constraint '" + constraint.name +
                                         "' (its controller is '" + constraint.goal_controller + "'): " + goal_problem +
                                         "; nothing was written");
                    }
                    constraint.goal_bone = -1;
                    constraint.goal_position = goal_position;
                    IkPole pole;
                    if (!constraint.pole_controller.empty()) {
                        Vec3 pole_position;
                        std::string pole_problem;
                        if (!controller_place_in_world(model, source_pose, constraint.pole_controller, frame,
                                                       pole_position, pole_problem)) {
                            return fail_with("collapse: frame " + std::to_string(frame) +
                                             " cannot read the pole of the constraint '" + constraint.name +
                                             "' (its pole controller is '" + constraint.pole_controller +
                                             "'): " + pole_problem + "; nothing was written");
                        }
                        pole.has = true;
                        pole.position = pole_position;
                    }
                    IkSolveResult solved;
                    if (!solve_internal_ik(skeleton, constraint, pose, pole, solved)) {
                        std::string detail;
                        for (const IkSolveWarning &warning : solved.warnings) {
                            detail += (detail.empty() ? "" : "; ") + warning.code + ": " + warning.message;
                        }
                        return fail_with("collapse: the constraint '" + constraint.name +
                                         "' cannot be solved for frame " + std::to_string(frame) + " (" + detail + ")");
                    }
                    solves++;
                    std::snprintf(buffer, sizeof(buffer),
                                  "collapse.solve: frame=%d constraint=%s outcome=%s residual=%.9g iterations=%d "
                                  "moved=%s zero_displacement=%s chain_length=%.9g root_to_goal=%.9g goal=%s",
                                  frame, constraint.name.c_str(), ik_solve_outcome_name(solved.outcome),
                                  static_cast<double>(solved.residual), solved.iterations_used,
                                  solved.moved ? "true" : "false", solved.zero_displacement ? "true" : "false",
                                  static_cast<double>(solved.chain_length), static_cast<double>(solved.root_to_goal),
                                  ("controller('" + constraint.goal_controller + "')").c_str());
                    info(buffer);
                    for (const IkSolveWarning &warning : solved.warnings) {
                        const std::string key = warning.code + "|" + warning.message;
                        auto seen = solve_warning_seen.find(key);
                        if (seen == solve_warning_seen.end()) {
                            solve_warning_seen.emplace(key, SolveWarningSeen{frame, 1, warning.code});
                            warn("frame " + std::to_string(frame) + ": " + warning.code + ": " + warning.message);
                        } else {
                            seen->second.count++;
                        }
                    }
                    pose = solved.bones;

                    for (std::size_t k = 0; k < constraint.links.size(); k++) {
                        const BoneIndex bone = constraint.links[k].bone;
                        const std::size_t index = static_cast<std::size_t>(bone);
                        const BoneIndex parent = skeleton.bones[index].parent;
                        const Quat parent_world = parent >= 0 && static_cast<std::size_t>(parent) < pose.size()
                                                      ? pose[static_cast<std::size_t>(parent)].rotation
                                                      : Quat{};
                        const Quat local_new =
                            quat_normalize(quat_mul(quat_conjugate(parent_world), pose[index].rotation));
                        const Quat anim_new = write_back_rotation(source_bones[index], local_new);
                        const SampledBoneMotion &sampled_bone = sample_at(frame).bones[index];
                        const Vec3 sampled_translate = sampled_bone.has_keys ? sampled_bone.translate : Vec3{};
                        BoneKeyGroup *group = find_group(output, skeleton.bones[index].name);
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

                if (!fold_pmx_ik)
                    concede_frame_ik(frame);
            }

            if (fold_pmx_ik && !conflicting_ik.empty()) {
                for (BoneIndex ik_bone : conflicting_ik) {
                    const std::string name = skeleton.bones[static_cast<std::size_t>(ik_bone)].name;
                    std::vector<FrameIndex> overridden;
                    for (auto &record : output.ik_frames) {
                        for (std::pair<std::string, bool> &state : record.second) {
                            if (state.first != name || !state.second)
                                continue;
                            state.second = false;
                            overridden.push_back(record.first);
                        }
                    }
                    std::vector<std::pair<std::string, bool>> &at_zero = output.ik_frames[0];
                    bool had_at_zero = false;
                    for (std::pair<std::string, bool> &state : at_zero) {
                        if (state.first != name)
                            continue;
                        had_at_zero = true;
                        state.second = false;
                    }
                    if (!had_at_zero)
                        at_zero.push_back(std::make_pair(name, false));
                    std::string frame_list;
                    for (FrameIndex f : overridden) {
                        frame_list += (frame_list.empty() ? "" : ",") + std::to_string(f);
                    }
                    std::snprintf(
                        buffer, sizeof(buffer),
                        "collapse.pmx_ik.whole_motion: bone=%s is OFF over the whole motion "
                        "[0..%d] (an off record at frame 0%s); the source motion's own IK state was ON at %zu "
                        "record frame(s) [%s] and those were overridden to off, so a consumer replaying this "
                        "file NEVER solves this chain -- the model's own IK contribution lives in the FK keys "
                        "instead (collapse.fold). --pmx_ik_fold off is the counter proof knob: it leaves the "
                        "model's IK live and the untouched frames drift",
                        ik_bone_label(skeleton, ik_bone).c_str(), max_frame, had_at_zero ? "" : ", added",
                        overridden.size(), frame_list.c_str());
                    info(buffer);
                }
            }
            for (const auto &fold_entry : fold_stats) {
                const BoneIndex bone = fold_entry.first;
                std::snprintf(
                    buffer, sizeof(buffer),
                    "collapse.fold: bone=%s keys_written=%zu inserted=%zu "
                    "ik_contribution_frames=%zu -- the model's own IK contribution is folded into this bone's "
                    "anim rotation over the WHOLE motion [0..%d]; the keys are dense so that every frame's "
                    "sampled value IS the intended value (no extrapolation of a newly inserted key)",
                    ik_bone_label(skeleton, bone).c_str(), fold_entry.second.written, fold_entry.second.inserted,
                    fold_entry.second.folded, max_frame);
                info(buffer);
            }
            for (const auto &repeated : solve_warning_seen) {
                if (repeated.second.count <= 1)
                    continue;
                std::snprintf(
                    buffer, sizeof(buffer),
                    "collapse.solve_warning_repeat: %s fired on %zu frame(s) (first at frame %d); the line above "
                    "with that code carries the detail, this is the same warning on the other frames",
                    repeated.second.code.c_str(), repeated.second.count, static_cast<int>(repeated.second.first_frame));
                warn(buffer);
            }
        }

        const std::vector<BoneKeyChange> changes = diff_bone_keys(baseline.bone_groups, output.bone_groups);
        std::set<FrameIndex> changed_frames;
        std::size_t added = 0, modified = 0, removed = 0;
        for (const BoneKeyChange &change : changes) {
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
        for (FrameIndex driven_frame : driven_frames)
            expected_frames.insert(driven_frame);
        std::set<FrameIndex> allowed_frames = expected_frames;
        if (fold_pmx_ik) {
            for (FrameIndex frame = 0; frame <= max_frame; frame++)
                allowed_frames.insert(frame);
        }
        for (FrameIndex frame : changed_frames) {
            if (allowed_frames.count(frame) != 0)
                continue;
            return fail_with(
                "internal error: the collapse changed " + std::to_string(changed_frames.size()) +
                " frame(s) but frame " + std::to_string(frame) +
                " carries no controller key and is no frame of the whole motion fold -- 'the untouched frames "
                "keep the source's own values' would be false");
        }
        {
            std::string frame_list;
            for (FrameIndex frame : changed_frames) {
                frame_list += (frame_list.empty() ? "" : ",") + std::to_string(frame);
            }
            std::snprintf(buffer, sizeof(buffer),
                          "collapse.diff: added=%zu changed=%zu removed=%zu frames=[%s] (baseline=%zu bone keys, "
                          "output=%zu bone keys)",
                          added, modified, removed, frame_list.c_str(), baseline.to_vmd_file().bone_keys.size(),
                          output.to_vmd_file().bone_keys.size());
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
            info("collapse.takeover: frames=0 | no controller of this graph carries a key in this motion, so no "
                 "frame is solved and the chain links keep the source pose (that is what 'convert then collapse is "
                 "byte identical' means)");
        }

        const std::string partial_path = output_path + ".partial";
        {
            std::string write_error;
            std::vector<std::string> write_warnings;
            if (!io::write_vmd(partial_path, output.to_vmd_file(), &write_error, &write_warnings)) {
                return fail_with("cannot write '" + partial_path + "': " + write_error);
            }
            for (const std::string &text : write_warnings)
                warn("vmd: " + text);
        }
        std::vector<std::uint8_t> output_bytes;
        if (!read_binary_file(partial_path, output_bytes, error)) {
            return fail_with("cannot read back the collapsed file '" + partial_path + "': " + error);
        }

        std::vector<char> in_scope(skeleton.bones.size(), 0);
        for (BoneIndex bone : affected) {
            if (static_cast<std::size_t>(bone) < in_scope.size())
                in_scope[static_cast<std::size_t>(bone)] = 1;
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
            for (const auto &entry : intended_poses) {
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
                    if (position_error > kSelfCheckPositionTolerance || rotation_error > kSelfCheckRotationTolerance) {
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
                          "%s / %s / %s)",
                          worst_out_of_scope_frame,
                          worst_out_of_scope_bone >= 0 ? ik_bone_label(skeleton, worst_out_of_scope_bone).c_str() : "?",
                          static_cast<double>(worst_out_of_scope_position),
                          static_cast<double>(worst_out_of_scope_rotation),
                          (std::string(mmd::names::kMmdBoneLeftLeg) + "D").c_str(),
                          (std::string(mmd::names::kMmdBoneLeftKnee) + "D").c_str(),
                          (std::string(mmd::names::kMmdBoneLeftAnkle) + "D").c_str());
            warn(buffer);
        }
        if (worst_position > kSelfCheckPositionTolerance || worst_rotation > kSelfCheckRotationTolerance) {
            std::error_code remove_error;
            std::filesystem::remove(partial_path, remove_error);
            return fail_with(
                "collapse.selfcheck_failed: replaying the collapsed file deviates from the intended pose by "
                "up to " +
                ik_text_number(worst_position) + " MMD units / " + ik_text_number(worst_rotation) +
                " rad, above the tolerance " + ik_text_number(kSelfCheckPositionTolerance) + " / " +
                ik_text_number(kSelfCheckRotationTolerance) +
                ": the written back FK keys do not reproduce the solve, so this file is NOT handed out and the "
                "unverified '" +
                partial_path + "' was removed (nothing was left at '" + output_path + "')");
        }
        {
            std::error_code rename_error;
            std::filesystem::rename(partial_path, output_path, rename_error);
            if (rename_error) {
                std::error_code cleanup_error;
                std::filesystem::remove(partial_path, cleanup_error);
                return fail_with("cannot move '" + partial_path + "' onto '" + output_path +
                                 "': " + rename_error.message());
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
                      "collapse: %zu frame(s) driven by the graph's controllers, %zu solve(s), %zu bone key "
                      "change(s), pmx_ik_fold=%s; the frames without a controller key keep the source pose (dense "
                      "link keys, and the model's own IK off over the whole motion when it drives a driven chain)",
                      driven_frames.size(), solves, changes.size(), pmx_ik_fold.c_str());
        result.log.push_back(log_line(LogLevel::Ok, buffer));
        return result;
    };
    return op;
}

}
