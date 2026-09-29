// 票 15：时间轴数据路径的实现（语义与设计理由见 timeline.h）。
//
// 一句话：本文件把「帧号」这件事做对 —— 擦到第 N 帧 = **从起始帧连续跑到第 N 帧**（ADR-0009），
// 帧缓存只是一层**可以被关掉而不改变任何字节**的加速，往回想擦就靠求值器/物理步进器的
// world-rewound 重建（用它，不绕开它），而且整条路径**一个字节的编辑数据都不写**。
#include "gui/timeline.h"

#include "eval/motion_edit.h"   // 票 33：stale_max_frame_warning（"真实末帧"这条规则的**独立**实现，自检用）
#include "eval/vmd_draft.h"      // ★ 票 36（i）：reproduce_motion（载体自检，与 CLI 的 execute 同一份实现）
#include "io/json_writer.h"
#include "io/nanoem_support.h"   // io::read_binary_file（读源动作的**原始字节**：自检的判据那一半）
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "physics/physics_profile.h"
#include "physics/physics_stepper_impl.h"
#include "report/sha256.h"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

// 时刻的十进制文本（%.17g = 逐位往返 double）。
std::string double_text(double value) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.17g", value);
    return buffer;
}

// 编辑数据摘要用的**规范化**喂入器：字段逐个喂（绝不喂结构体的原始字节 —— 那会带进填充字节），
// 整数按大端 8 字节，float 按它的位模式（逐位可比），字符串/数组带长度前缀。
class Digest {
public:
    void u64(std::uint64_t value) {
        unsigned char bytes[8];
        for (int i = 7; i >= 0; i--) {
            bytes[i] = static_cast<unsigned char>(value & 0xffu);
            value >>= 8;
        }
        hash_.update(bytes, sizeof(bytes));
    }
    void i64(long long value) { u64(static_cast<std::uint64_t>(value)); }
    void size(std::size_t value) { u64(static_cast<std::uint64_t>(value)); }
    void flag(bool value) {
        const unsigned char byte = value ? 1u : 0u;
        hash_.update(&byte, 1);
    }
    void f32(float value) {
        std::uint32_t bits = 0;
        std::memcpy(&bits, &value, sizeof(bits));
        u64(bits);
    }
    void vec3(const Vec3 &value) {
        f32(value.x);
        f32(value.y);
        f32(value.z);
    }
    void vec4(const Vec4 &value) {
        f32(value.x);
        f32(value.y);
        f32(value.z);
        f32(value.w);
    }
    void text(const std::string &value) {
        size(value.size());
        if (!value.empty()) hash_.update(value.data(), value.size());
    }
    void bytes(const std::vector<std::uint8_t> &value) {
        size(value.size());
        if (!value.empty()) hash_.update(value.data(), value.size());
    }
    void u32_stream(const std::vector<std::uint32_t> &value) {
        size(value.size());
        if (!value.empty()) hash_.update(value.data(), value.size() * sizeof(std::uint32_t));
    }
    void f32_stream(const std::vector<float> &value) {
        size(value.size());
        if (!value.empty()) hash_.update(value.data(), value.size() * sizeof(float));
    }
    std::string hex() { return hash_.hex_digest(); }

private:
    Sha256 hash_;
};

void digest_curve(Digest &digest, const InterpolationCurve &curve) {
    digest.i64(curve.x1);
    digest.i64(curve.y1);
    digest.i64(curve.x2);
    digest.i64(curve.y2);
}

void digest_skeleton(Digest &digest, const DeformSkeleton &skeleton) {
    digest.size(skeleton.bones.size());
    for (const Bone &bone : skeleton.bones) {
        digest.text(bone.name);
        digest.text(bone.name_en);
        digest.i64(bone.index);
        digest.i64(bone.parent);
        digest.i64(bone.deform_layer);
        digest.vec3(bone.origin);
        digest.flag(bone.movable);
        digest.flag(bone.rotateable);
        digest.flag(bone.visible);
        digest.flag(bone.user_handleable);
        digest.flag(bone.deform_after_physics);
        digest.i64(bone.append.parent);
        digest.f32(bone.append.ratio);
        digest.flag(bone.append.translation);
        digest.flag(bone.append.orientation);
        digest.flag(bone.append.local);
        digest.flag(bone.append.external);
        digest.flag(bone.ik.enabled);
        digest.i64(bone.ik.target);
        digest.i64(bone.ik.iteration_count);
        digest.f32(bone.ik.angle_limit);
        digest.size(bone.ik.joint_limits.size());
        for (const IkJointLimit &limit : bone.ik.joint_limits) {
            digest.i64(limit.bone);
            digest.flag(limit.has_angle_limit);
            digest.vec3(limit.lower_limit);
            digest.vec3(limit.upper_limit);
        }
        digest.flag(bone.has_connection_bone);
        digest.i64(bone.connection_bone);
        digest.vec3(bone.connection_offset);
        digest.flag(bone.has_fixed_axis);
        digest.vec3(bone.fixed_axis);
        digest.flag(bone.has_local_axes);
        digest.vec3(bone.local_x_axis);
        digest.vec3(bone.local_z_axis);
    }
}

void digest_vertices(Digest &digest, const std::vector<Vertex> &vertices) {
    digest.size(vertices.size());
    for (const Vertex &vertex : vertices) {
        digest.vec3(vertex.origin);
        digest.vec3(vertex.normal);
        digest.f32(vertex.texcoord.x);
        digest.f32(vertex.texcoord.y);
        digest.f32(vertex.edge_scale);
        digest.i64(static_cast<long long>(vertex.bone_type));
        digest.i64(vertex.num_bone_weights);
        for (const VertexBoneWeight &weight : vertex.bone_weights) {
            digest.i64(weight.bone);
            digest.f32(weight.weight);
        }
        digest.vec3(vertex.sdef_c);
        digest.vec3(vertex.sdef_r0);
        digest.vec3(vertex.sdef_r1);
    }
}

// 相机轨：`ModelInstance::motion.camera_keyframes`（模型动作那一份）与 `Scene::camera_keyframes`
// （**场景**那一份）用的是**同一份**字段清单 —— 一份实现，两处调用（否则"两轨的摘要口径"会漂）。
void digest_camera_keys(Digest &digest, const std::vector<CameraKeyframe> &keys) {
    digest.size(keys.size());
    for (const CameraKeyframe &key : keys) {
        digest.i64(key.frame);
        digest.vec3(key.look_at);
        digest.vec3(key.angle);
        digest.f32(key.distance);
        digest.i64(key.fov);
        digest.flag(key.perspective);
        digest_curve(digest, key.ix);
        digest_curve(digest, key.iy);
        digest_curve(digest, key.iz);
        digest_curve(digest, key.irotation);
        digest_curve(digest, key.idistance);
        digest_curve(digest, key.ifov);
    }
}

void digest_motion(Digest &digest, const Motion &motion) {
    digest.text(motion.target_model_name);
    digest.f32(motion.preferred_fps);
    digest.i64(motion.max_frame);
    digest.bytes(motion.raw_model_name_field);
    digest.size(motion.bone_tracks.size());
    for (const BoneTrack &track : motion.bone_tracks) {
        digest.text(track.bone_name);
        digest.size(track.keyframes.size());
        for (const BoneKeyframe &key : track.keyframes) {
            digest.i64(key.frame);
            digest.vec3(key.translation);
            digest.vec4(key.rotation);
            digest_curve(digest, key.ix);
            digest_curve(digest, key.iy);
            digest_curve(digest, key.iz);
            digest_curve(digest, key.irotation);
            digest.flag(key.physics_simulation_enabled);
            digest.i64(key.file_record);
            digest.bytes(key.raw_name_field);
            digest.bytes(key.raw_interpolation);
        }
    }
    digest.size(motion.morph_tracks.size());
    for (const MorphTrack &track : motion.morph_tracks) {
        digest.text(track.morph_name);
        digest.size(track.keyframes.size());
        for (const MorphKeyframe &key : track.keyframes) {
            digest.i64(key.frame);
            digest.f32(key.weight);
            digest.i64(key.file_record);
            digest.bytes(key.raw_name_field);
        }
    }
    digest.size(motion.ik_tracks.size());
    for (const IkTrack &track : motion.ik_tracks) {
        digest.text(track.bone_name);
        digest.size(track.keyframes.size());
        for (const IkKeyframe &key : track.keyframes) {
            digest.i64(key.frame);
            digest.flag(key.enabled);
        }
    }
    digest_camera_keys(digest, motion.camera_keyframes);
}

void digest_model(Digest &digest, const ModelInstance &model) {
    digest.text(model.name);
    digest.text(model.name_en);
    digest.text(model.format);
    digest.i64(model.text_encoding);
    digest.size(model.additional_uv_count);
    digest.bytes(model.source_bytes);
    digest.vec3(model.transform.translation);
    digest.vec4(model.transform.rotation);
    digest_skeleton(digest, model.skeleton);
    digest_vertices(digest, model.vertices);
    digest.u32_stream(model.indices);
    digest.size(model.materials.size());
    for (const Material &material : model.materials) {
        digest.text(material.name);
        digest.text(material.name_en);
        digest.vec4(material.diffuse);
        digest.vec3(material.ambient);
        digest.vec3(material.specular);
        digest.f32(material.specular_power);
        digest.vec3(material.edge_color);
        digest.f32(material.edge_size);
        digest.i64(material.diffuse_texture);
        digest.i64(material.sphere_texture);
        digest.i64(material.sphere_mode);
        digest.i64(material.toon_texture);
        digest.flag(material.toon_is_shared);
        digest.flag(material.edge_enabled);
        digest.flag(material.culling_disabled);
        digest.flag(material.casting_shadow);
        digest.flag(material.casting_shadow_map);
        digest.flag(material.shadow_map_enabled);
        digest.flag(material.vertex_color_enabled);
        digest.flag(material.point_draw);
        digest.flag(material.line_draw);
        digest.i64(static_cast<long long>(material.vertex_index_count));
    }
    digest.size(model.morphs.size());
    for (const Morph &morph : model.morphs) {
        digest.text(morph.name);
        digest.text(morph.name_en);
        digest.i64(static_cast<long long>(morph.category));
        digest.i64(static_cast<long long>(morph.type));
        digest.size(morph.vertices.size());
        for (const MorphVertexOffset &offset : morph.vertices) {
            digest.i64(offset.vertex);
            digest.vec3(offset.offset);
        }
        digest.size(morph.uvs.size());
        for (const MorphUvOffset &offset : morph.uvs) {
            digest.i64(offset.vertex);
            digest.vec4(offset.offset);
        }
        digest.size(morph.bones.size());
        for (const MorphBoneOffset &offset : morph.bones) {
            digest.i64(offset.bone);
            digest.vec3(offset.translation);
            digest.vec4(offset.orientation);
        }
        digest.size(morph.groups.size());
        for (const MorphGroupOffset &offset : morph.groups) {
            digest.i64(offset.morph);
            digest.f32(offset.weight);
        }
        digest.size(morph.materials.size());
        for (const MorphMaterialOffset &offset : morph.materials) {
            digest.i64(offset.material);
            digest.i64(offset.operation);
            digest.vec3(offset.ambient);
            digest.vec3(offset.diffuse);
            digest.vec3(offset.specular);
            digest.vec3(offset.edge_color);
            digest.f32(offset.diffuse_opacity);
            digest.f32(offset.specular_power);
            digest.f32(offset.edge_opacity);
            digest.f32(offset.edge_size);
            digest.vec4(offset.texture_blend);
            digest.vec4(offset.sphere_blend);
            digest.vec4(offset.toon_blend);
        }
        digest.size(morph.flips.size());
        for (const MorphFlipOffset &offset : morph.flips) {
            digest.i64(offset.morph);
            digest.f32(offset.weight);
        }
        digest.size(morph.impulses.size());
        for (const MorphImpulseOffset &offset : morph.impulses) {
            digest.i64(offset.rigid_body);
            digest.flag(offset.local);
            digest.vec3(offset.velocity);
            digest.vec3(offset.torque);
        }
    }
    digest.size(model.rigid_bodies.size());
    for (const RigidBody &body : model.rigid_bodies) {
        digest.text(body.name);
        digest.i64(body.bone);
        digest.i64(body.collision_group);
        digest.i64(body.collision_mask);
        digest.i64(static_cast<long long>(body.shape));
        digest.vec3(body.size);
        digest.vec3(body.origin);
        digest.vec3(body.orientation);
        digest.f32(body.mass);
        digest.f32(body.linear_damping);
        digest.f32(body.angular_damping);
        digest.f32(body.restitution);
        digest.f32(body.friction);
        digest.i64(static_cast<long long>(body.mode));
        digest.flag(body.bone_relative_position);
    }
    digest.size(model.joints.size());
    for (const Joint &joint : model.joints) {
        digest.text(joint.name);
        digest.i64(joint.rigid_body_a);
        digest.i64(joint.rigid_body_b);
        digest.vec3(joint.origin);
        digest.vec3(joint.orientation);
        digest.vec3(joint.linear_lower_limit);
        digest.vec3(joint.linear_upper_limit);
        digest.vec3(joint.angular_lower_limit);
        digest.vec3(joint.angular_upper_limit);
        digest.vec3(joint.linear_stiffness);
        digest.vec3(joint.angular_stiffness);
        digest.i64(joint.type_byte);
    }
    digest.size(model.soft_bodies.size());
    for (const SoftBody &soft : model.soft_bodies) {
        digest.text(soft.name);
        digest.i64(soft.shape);
        digest.i64(soft.material);
        digest.i64(soft.collision_group);
        digest.i64(soft.collision_mask);
        digest.i64(soft.aero_model);
        digest.i64(soft.cluster_count);
        digest.f32(soft.total_mass);
        digest.f32(soft.collision_margin);
        digest.f32(soft.bending_constraints_distance);
        digest.i64(soft.velocity_solver_iterations);
        digest.i64(soft.positions_solver_iterations);
        digest.i64(soft.drift_solver_iterations);
        digest.i64(soft.cluster_solver_iterations);
        digest.flag(soft.bending_constraints_enabled);
        digest.flag(soft.clusters_enabled);
        digest.flag(soft.randomize_constraints);
        digest.size(soft.anchors.size());
        for (const SoftBodyAnchor &anchor : soft.anchors) {
            digest.i64(anchor.rigid_body);
            digest.i64(anchor.vertex);
            digest.flag(anchor.near_enabled);
        }
        digest.u32_stream(soft.pinned_vertices);
    }
    digest_motion(digest, model.motion);
}

}  // namespace


// ---- ★ 票 17：撤销 / 重做（一次事务 = 一步；走缝的第二个入口）★ --------------------------------
//
// 目标状态怎么从一条 delta 造出来（**一处定义**，undo 与 redo 只差一个方向）：
//   * undo（目标 = 编辑**前**）：had_key ? 写回 before : 删掉（+ 若这条轨是那次编辑建出来的 ⇒ 顺带去掉）
//   * redo（目标 = 编辑**后**）：has_key ? 写回 after  : 删掉（轨保持原样 —— 当初那次删键也没去掉它）
// 为什么"撤销一次插入"必须带 drop_track_if_empty：E2 实测 —— 只删键会把建出来的空轨留在 bone_tracks
// 里，会话编辑状态摘要回不来（47b0dbfd… != 826ccd21…）；控制组（轨已存在）同判据相等 ⇒ 这一位是判据的牙。
UndoSubject undo_subject(const UndoEntry &entry) {
    UndoSubject subject;
    // 键 delta 优先（它是那条手势的"主角"：可见性证据看的就是那根骨）……
    for (const EditDelta &delta : entry.deltas) {
        if (delta.kind != EditDeltaKind::BoneKey) continue;
        subject.present = true;
        subject.model = delta.bone.model;
        subject.bone = delta.bone.bone;
        subject.frame = delta.bone.frame;
        return subject;
    }
    // ……只有图 delta 时（这一抓落在 IK 骨上、而键的值正好没变）：链就是那根 IK 骨的名字，
    // 所以可见性证据仍然能取到"那一帧的那一根骨"（一处定义，别处只读）。
    for (const EditDelta &delta : entry.deltas) {
        if (delta.kind != EditDeltaKind::IkTakeover) continue;
        subject.present = true;
        subject.model = delta.graph.model;
        subject.bone = delta.graph.chain;
        subject.frame = delta.graph.frame;
        return subject;
    }
    return subject;
}

namespace {
BoneKeyRestore restore_target(const BoneKeyDelta &bone, bool undo) {
    BoneKeyRestore restore;
    restore.model = bone.model;
    restore.bone = bone.bone;
    restore.frame = bone.frame;
    if (undo) {
        restore.record_present = bone.had_key;
        restore.record = bone.before;
        // 目标状态里"这条轨不存在"⇔ 编辑前没有这条键、而这条轨正是那次编辑建出来的。
        restore.drop_track_if_empty = (!bone.had_key && bone.track_created);
    } else {
        restore.record_present = bone.has_key;
        restore.record = bone.after;
        // redo 回到的是**当初编辑后**那份状态：当初那次删键把空轨留着，redo 也留着（逐位复现那一份）。
        restore.drop_track_if_empty = false;
    }
    return restore;
}

// ★ 票 40：一条**图** delta 的恢复载荷（一处定义；undo/redo 只差取哪一半文本）★
// undo（目标 = 编辑**前**）：载回 graph_before；redo（目标 = 编辑**后**）：载回 graph_after。
// 图那一半的恢复不看"哪一帧"：它的依据是**记录里那份整文本**（ADR-0012 的形状），
// 逐字节回到那份图像由算子负责（结果对不上记录 ⇒ 算子拒绝、一个字节都不写）。
IkTakeoverRestore graph_restore_target(const IkTakeoverDelta &graph, bool undo) {
    IkTakeoverRestore restore;
    restore.model = graph.model;
    restore.frame = graph.frame;
    restore.chain = graph.chain;
    restore.graph_text = undo ? graph.graph_before : graph.graph_after;
    return restore;
}
}  // namespace

UndoOutcome TimelineSession::undo() { return redo_or_undo(true); }
UndoOutcome TimelineSession::redo() { return redo_or_undo(false); }

UndoOutcome TimelineSession::redo_or_undo(bool undo_direction) {
    UndoOutcome out;
    out.attempted = true;
    out.digest_before = edit_digest();
    out.depth_before = undo_stack_.depth();
    out.cursor_before = undo_stack_.cursor();
    out.top_before = undo_stack_.top_serialized();

    const UndoEntry *entry = undo_direction ? undo_stack_.entry_above() : undo_stack_.entry_below();
    const std::string action = undo_direction ? "撤销" : "重做";
    if (entry == nullptr) {
        out.problem = std::string("撤销栈：没有可") + action + "的一步（depth=" + std::to_string(out.depth_before) +
                      "，cursor=" + std::to_string(out.cursor_before) +
                      "）。注意：撤销的是**编辑**（一次手势 = 一步），擦洗不进栈 —— 擦洗之后栈当然还是原样";
        out.depth_after = out.depth_before;
        out.cursor_after = out.cursor_before;
        out.top_after = out.top_before;
        out.digest_after = out.digest_before;
        return out;
    }
    out.label = entry->label;
    out.deltas = entry->deltas.size();
    const UndoSubject subject = undo_subject(*entry);   // ★ 票 40：一处定义（键优先，只有图时看链）★
    if (subject.present) {
        out.model = subject.model;
        out.bone = subject.bone;
        out.frame = static_cast<int>(subject.frame);
    }
    out.graph_sha256_before = ik_graph_sha256();

    // 逆序（undo：后发生的先撤）/ 正序（redo：按当初发生的顺序重放）。
    const std::size_t count = entry->deltas.size();
    for (std::size_t step = 0; step < count; step++) {
        const std::size_t index = undo_direction ? (count - 1 - step) : step;
        const EditDelta &delta = entry->deltas[index];
        // ★ 票 40：这里**两条路**，而且两条都走算子 ★（tech lead 的裁决：图的恢复也必须走算子）——
        //   键那一半 = motion_restore_record；图那一半 = ik_takeover 的"按记录恢复"分支。
        //   两条都先读 before/after 的账再判：与编辑那条路**同一条**不变量（变了 ⇒ 算子跑过）。
        if (delta.kind == EditDeltaKind::IkTakeover) {
            const IkTakeoverRestore restore = graph_restore_target(delta.graph, undo_direction);
            const EditOutcome seam = apply_takeover_restore_request(*this, restore, nullptr);
            out.log = seam.log;
            out.graph_problem = seam.ok ? std::string() : seam.problem;
            out.graph_restored = seam.ok;
            if (!seam.ok) {
                out.problem = std::string("撤销栈：") + action + "在恢复第 " + std::to_string(step + 1) + "/" +
                              std::to_string(count) + " 条 delta（**图那一半**）时被拒绝（算子 '" +
                              seam.operator_name + "' status=" + seam.status + "）：" + seam.problem +
                              "。游标**不动**（这一步没做成）；已经生效的那几条如实留在数据里";
                break;
            }
            if (step + 1 == count) out.ok = true;
            continue;
        }
        if (delta.kind != EditDeltaKind::BoneKey) {
            out.problem = std::string("撤销栈：这条事务里有一条 delta 的种类没有恢复路径（kind=") +
                          std::to_string(static_cast<int>(delta.kind)) + "）。" + action +
                          "停在这里：**已经生效的那几条留在数据里**，本函数不假装原子";
            break;
        }
        const BoneKeyRestore restore = restore_target(delta.bone, undo_direction);
        const EditOutcome seam = apply_restore_request(*this, restore, nullptr, &carrier_);
        out.product_bytes = seam.product_bytes;
        out.product_sha256 = seam.product_sha256;
        out.log = seam.log;
        if (!seam.ok) {
            out.restore_problem = seam.problem;
            out.problem = std::string("撤销栈：") + action + "在恢复第 " + std::to_string(step + 1) + "/" +
                          std::to_string(count) + " 条 delta 时被拒绝（算子 '" + seam.operator_name + "' status=" +
                          seam.status + "）：" + seam.problem +
                          "。游标**不动**（这一步没做成）；已经生效的那几条如实留在数据里";
            break;
        }
        if (step + 1 == count) out.ok = true;
    }

    if (out.ok) {
        // ★ 撤销 = 一次编辑 ⇒ **同一条** refresh_after_edit() ★（含 world_frame_ = -1：世界必须从起始帧
        // 重新连续跑到目标帧，否则 seek_world 会因"世界已停在这一帧"早退、交回**撤销前**的姿态 ——
        // 票 33 实测过的假绿形态，判据 5 就是它）。
        out.range = refresh_after_edit();
        undo_stack_.set_cursor(undo_direction ? (out.cursor_before - 1) : (out.cursor_before + 1));
    }
    out.depth_after = undo_stack_.depth();
    out.cursor_after = undo_stack_.cursor();
    out.top_after = undo_stack_.top_serialized();
    out.graph_sha256_after = ik_graph_sha256();
    out.digest_after = edit_digest();
    // ★ 票 40：图那一半的账也打一行（"两处都回退"这句话的字据；没有图 delta 的那几步它照样打，
    //   两个值相等 = 图没动过）★
    log_.push_back(std::string("[INFO] timeline: ") + action + " '" + out.label + "' 的图那一半：sha256 " +
                   (out.graph_sha256_before.empty() ? std::string("absent") : out.graph_sha256_before) + " -> " +
                   (out.graph_sha256_after.empty() ? std::string("absent") : out.graph_sha256_after) +
                   "（经算子恢复=" + (out.graph_restored ? "true" : "false") +
                   (out.graph_problem.empty() ? std::string() : ("，点名：" + out.graph_problem)) + "）");
    return out;
}

// ---- 帧号 -> 时刻 ----

FrameTime frame_time(FrameIndex frame) {
    FrameTime time;
    time.numerator = static_cast<long long>(frame);
    time.denominator = kTimelineFPS;
    return time;
}

std::string frame_time_seconds_text(FrameIndex frame, const std::string &time_base) {
    if (time_base == kTimeBaseFloat) {
        // **注入**（票面的反证）：按「每帧 += 1/fps」累加。它会漂移（实测帧 6 起就和精确值不等），
        // 正是"帧号 -> 时刻不许依赖浮点 fps"这条要抓的东西。
        const double step = 1.0 / static_cast<double>(kTimelineFPS);
        double seconds = 0.0;
        for (FrameIndex f = 0; f < frame; f++) seconds += step;
        return double_text(seconds);
    }
    const FrameTime time = frame_time(frame);
    return double_text(static_cast<double>(time.numerator) / static_cast<double>(time.denominator));
}

int playback_timer_interval_ms() { return 1000 / kTimelineFPS; }

// ---- 编辑数据的只读摘要 ----

// Scene 那一半的版本号：★ 票 17 提交 1 把它从 **1 升到 2** ★ —— 覆盖面变了（场景相机轨进来了），
// 不升版本号等于让两份口径不同的摘要共用一个名字（"同一个字符串"会被读成"同一件事"）。
// 这一格的变化就是票 15 那一行字面值要重记的原因之一（另一个是会话摘要的图那一格）。
constexpr const char *kSceneEditDigestVersion = "mmdm.edit-digest/2";

std::string scene_edit_digest(const Scene &scene) {
    Digest digest;
    digest.text(kSceneEditDigestVersion);
    digest.size(scene.models.size());
    for (const ModelInstance &model : scene.models) digest_model(digest, model);
    digest.size(scene.objects.size());
    for (const SceneObject &object : scene.objects) {
        digest.i64(static_cast<long long>(object.kind));
        digest.size(object.index);
        digest.text(object.name);
    }
    // ★ 票 17 提交 1（票 16 §16.6 点名的缺口）★：**场景级**相机轨 —— 与 ModelInstance::motion 那一份
    // 是两处状态（装载时来自 --motion 的相机段，塞进会话的场景里；见 open()），两处都要在摘要里。
    digest_camera_keys(digest, scene.camera_keyframes);
    digest.i64(scene.timeline.fps);
    digest.i64(scene.timeline.start);
    digest.i64(scene.timeline.end);
    return digest.hex();
}

// ---- ★ 票 17 提交 1：会话级的编辑状态摘要（唯一一句话）★ ----

// 会话摘要自己的版本号（与 Scene 那一半的版本号分开：两层覆盖面各自演化，别让一个数字说两件事）。
constexpr const char *kSessionEditDigestVersion = "mmdm.edit-digest.session/1";
// 图那一格的**命名**：没有图时也必须是一个**点名**的取值（"空字节"会把"没纳入"读成"纳入了、空的"）。
constexpr const char *kEditGraphAbsent = "graph=absent";

std::string TimelineSession::ik_graph_text() const {
    // 唯一序列化器（eval/ik_constraint_graph.cpp）现写一份：本类**不**缓存它的副本
    //（缓存 = 第二份真值，而且一旦哪条路改了图就可能漂）。
    return has_ik_graph_ ? ik_constraint_graph_to_text(ik_graph_) : std::string();
}

std::string TimelineSession::ik_graph_sha256() const {
    if (!has_ik_graph_) return std::string();   // 空串 = **没有这一格**（不是"摘要为空"）
    const std::string text = ik_graph_text();
    Sha256 hash;
    hash.update(reinterpret_cast<const std::uint8_t *>(text.data()), text.size());
    return hash.hex_digest();
}

bool TimelineSession::set_ik_graph_text(const std::string &text, std::string *error) {
    const auto fail = [error](const std::string &message) {
        if (error != nullptr) *error = message;
        return false;
    };
    IkConstraintGraph graph;
    std::string parse_error;
    if (!ik_constraint_graph_from_text(text, graph, parse_error)) {
        return fail("约束图解析不了（**唯一**解析器说：" + parse_error + "）");
    }
    if (scene_.models.empty()) return fail("会话里还没有模型实例：约束图必须与模型对账（骨名/骨数）");
    std::string match_error;
    if (!ik_constraint_graph_matches_model(graph, scene_.models[0], match_error)) {
        return fail("约束图与模型对不上（" + match_error +
                    "）—— 把 A 的图套到 B 上会静默改坏 B 的动作，所以这里拒绝装载");
    }
    ik_graph_ = std::move(graph);
    has_ik_graph_ = true;
    return true;
}

std::string TimelineSession::edit_graph_slot() const {
    if (!has_ik_graph_) return kEditGraphAbsent;
    return "graph=" + ik_graph_sha256();
}

std::string TimelineSession::edit_digest() const {
    Digest digest;
    digest.text(kSessionEditDigestVersion);
    digest.text(scene_edit_digest(scene_));   // ① Scene 那一半（含 Scene::camera_keyframes）
    digest.text(edit_graph_slot());           // ② 图那一格（今天 = graph=absent，点名的）
    return digest.hex();
}

// ---- 会话 ----

TimelineSession::TimelineSession() = default;
TimelineSession::~TimelineSession() = default;

void TimelineSession::note_warning(const std::string &code, const std::string &message) {
    if (warned_.insert(std::make_pair(code, true)).second) {
        log_.push_back("[WARN] timeline: " + message);
    }
}

bool TimelineSession::open(const TimelineRequest &request, std::string *error) {
    request_ = request;
    meta_ = TimelineRun{};
    // ★ 票 17：**load = 新会话 ⇒ 空栈**（票面第 5 条）★ —— 会话对象被复用时也不会继承上一次的历史。
    undo_stack_.clear();
    // ★ 票 40：load = 新会话 ⇒ 图也重新来（会话对象被复用时不许继承上一次那张图）★
    ik_graph_ = IkConstraintGraph{};
    has_ik_graph_ = false;
    meta_.model_path = request.model_path;
    meta_.motion_path = request.motion_path;
    meta_.start_frame = request.start_frame;
    meta_.frame_cache = request.frame_cache;
    meta_.fps = kTimelineFPS;
    meta_.cache_corrupt = request.cache_corrupt.empty() ? std::string("none") : request.cache_corrupt;
    meta_.time_base = request.time_base.empty() ? std::string(kTimeBaseInteger) : request.time_base;
    meta_.write_edit = request.write_edit_frame >= 0 ? std::to_string(request.write_edit_frame)
                                                     : std::string("none");
    // 票 34：会话相机矩阵的 aspect（与 --motion 无关，任何时候都要如实回显）。
    meta_.camera_aspect = request.camera_aspect;

    const auto fail = [&](const std::string &message) {
        last_error_ = message;
        meta_.log.push_back("[FAIL] " + message);
        if (error != nullptr) *error = message;
        return false;
    };

    if (request.model_path.empty()) {
        return fail("时间轴需要 --model <pmx>：骨/顶点指纹来自求值器自己的蒙皮结果，没有模型就没有数据");
    }
    if (request.start_frame < 0) {
        return fail("--start 不许是负数（时间轴是整数帧，起始帧 " +
                    std::to_string(request.start_frame) + "）");
    }

    ModelInstance model;
    LoadStats load_stats;
    std::string load_error;
    if (!load_model_file(request.model_path, model, load_error, &load_stats)) {
        return fail("读不了模型 '" + request.model_path + "'：" + load_error);
    }
    scene_.models.push_back(model);

    long long motion_frames = 0;
    if (!request.motion_path.empty()) {
        Motion camera_motion;
        MotionLoadStats motion_stats;
        std::string motion_error;
        if (!load_motion_file(request.motion_path, scene_.models[0], camera_motion, motion_error,
                              &motion_stats)) {
            return fail("读不了动作 '" + request.motion_path + "'：" + motion_error);
        }
        motion_frames = static_cast<long long>(scene_.models[0].motion.max_frame);
        // ★ 票 34：相机轨属**场景**（core/scene.h:585），不属模型实例 —— 把它放进**会话的场景**里。
        // 这就是「会话当前的场景相机轨从哪来」的答案：本会话的动作文件（--motion）的相机段。
        // （装载器把相机段交在 camera_out 里，模型动作那一半留在 scene_.models[0].motion —— 两条都看过。
        //  这里**只**搬进场景那一份；Scene::models[i].motion.camera_keyframes 仍然是空的：
        //  「模型动作里不该有相机帧」是 MMD 的用法约定，相机是场景的。）
        scene_.camera_keyframes = camera_motion.camera_keyframes;
        camera_source_ = scene_.camera_keyframes.empty()
                             ? std::string()
                             : ("motion(" + request.motion_path + ")");
        meta_.camera_track_source = camera_source_;
        meta_.camera_keyframes = scene_.camera_keyframes.size();
        meta_.log.push_back("[INFO] timeline: motion '" + request.motion_path + "' parsed in " +
                            std::to_string(motion_stats.total_ms()) + " ms | bone keyframes " +
                            std::to_string(scene_.models[0].motion.bone_keyframe_count()) +
                            " | morph keyframes " +
                            std::to_string(scene_.models[0].motion.morph_keyframe_count()) +
                            " | camera keyframes " + std::to_string(camera_motion.camera_keyframes.size()) +
                            "（票 34：相机轨进**场景**（Scene::camera_keyframes）；视口与拾取都用它取样）");
        // ★ 票 36（i）：**装载时跑一次载体自检**，结论留在会话里 ★
        //
        // 判据与 CLI 的 execute 是**同一份实现**（eval/vmd_draft.h 的 reproduce_motion："把刚读进来的
        // 内部动作重新编码，与源文件的原始字节逐字节比"），连枚举值都一样（UnkeyedPlacement::Anchored
        // —— 写回缝编产物用的也是它）。为什么要在**装载**时做：这是**源文件**的性质（"内部表示装不装得下
        // 这份动作"），与用户后来编辑了什么无关；装载时算一次，之后写回时**照着念**（不许静默）。
        //
        // GUI 与 CLI 的**有意差别**（票面要求写明）：CLI 的 motion_set_key 不可复现时**拒绝**；
        // GUI **不拒绝保存** —— 在 GUI 里把用户刚做的活弄没，比"几个字节变了、但说清楚了"更糟。
        // 口径差异与理由写在 docs/build/qt-gui.md §19.2（本票的 (i) 那一条）。
        {
            std::vector<std::uint8_t> source_bytes;
            std::string read_error;
            if (nanoem_support::read_binary_file(request.motion_path, source_bytes, read_error)) {
                const MotionReproduction reproduction = reproduce_motion(
                    scene_.models[0], camera_motion, source_bytes, UnkeyedPlacement::Anchored);
                carrier_.checked = true;
                carrier_.ok = reproduction.ok;
                carrier_.error = reproduction.error;
                carrier_.matches_source = reproduction.matches_source;
                carrier_.reencoded_bytes = reproduction.bytes.size();
                carrier_.source_bytes = source_bytes.size();
                carrier_.first_difference = reproduction.first_difference;
                for (const std::string &text : reproduction.warnings) {
                    meta_.log.push_back("[WARN] vmd: " + text);
                }
                if (!reproduction.ok) {
                    meta_.log.push_back("[WARN] motion_edit.carrier: 载体自检跑不完（重编码失败：" +
                                        reproduction.error +
                                        "）⇒ 这份动作能不能逐字节复现**没有结论**（写回时也会如实这么说）");
                } else if (reproduction.matches_source) {
                    meta_.log.push_back("[INFO] " + carrier_identical_text(carrier_));
                } else {
                    // 响亮：点名首差偏移 + 两个长度（照 CLI 那句话的形状），并说明 GUI 不拒绝保存。
                    meta_.log.push_back("[WARN] " + carrier_not_reproducible_text(carrier_));
                    meta_.log.push_back("[WARN] timeline: 装载时的这条结论留在会话里（carrier），"
                                        "写回路径会照念一遍 —— GUI **不**拒绝保存：把用户刚做的活弄没比"
                                        "「几个字节变了但说清楚了」更糟（CLI 的 motion_set_key 对同一份"
                                        "文件是拒绝的，那是有意的差别，见 docs/build/qt-gui.md §19.2）");
                }
            } else {
                meta_.log.push_back("[WARN] motion_edit.carrier: 读不到源动作的原始字节（" + read_error +
                                    "）⇒ 载体的可复现性**没有结论**（不是「通过了」）");
            }
        }
        if (scene_.camera_keyframes.empty()) {
            meta_.log.push_back("[INFO] timeline: 这份动作里一个相机键都没有 ⇒ 会话相机 = "
                                "viewport_default_camera(帧)（source=vmd-key-defaults）。这不是"
                                "「读到了默认相机」，是「没读到相机」（票 14 §13.7 的同一条记账）。");
        }
    }
    for (const SceneWarning &warning : scene_.models[0].warnings) {
        meta_.log.push_back("[WARN] " + warning.code + ": " + warning.message);
    }

    const long long end_frame = request.end_frame >= 0
                                    ? request.end_frame
                                    : (request.motion_path.empty()
                                           ? static_cast<long long>(request.start_frame)
                                           : std::max<long long>(motion_frames,
                                                                 static_cast<long long>(request.start_frame)));
    if (end_frame < request.start_frame) {
        return fail("--end (" + std::to_string(end_frame) + ") 早于 --start (" +
                    std::to_string(request.start_frame) + ")");
    }
    meta_.end_frame = static_cast<int>(end_frame);
    meta_.model_name = scene_.models[0].name;
    scene_.timeline.start = static_cast<FrameIndex>(request.start_frame);
    scene_.timeline.end = static_cast<FrameIndex>(end_frame);
    scene_.timeline.fps = kTimelineFPS;

    meta_.log.push_back("[INFO] timeline: model '" + scene_.models[0].name + "' (" +
                        std::to_string(scene_.models[0].skeleton.bones.size()) + " bones, " +
                        std::to_string(scene_.models[0].vertices.size()) + " vertices) x 1 instance, "
                        "frames " + std::to_string(request.start_frame) + ".." + std::to_string(end_frame) +
                        " (" + std::to_string(end_frame - request.start_frame + 1) +
                        " frames), skin=SkeletonEvaluator::skin (read " +
                        std::to_string(load_stats.total_ms()) + " ms)");

    // ---- 物理接缝（票 05）：默认真的推进物理（ADR-0009 的语义只有在物理真的跑起来时才可观测）----
    std::string profile_label = request.profile;
    if (request.profile != "none") {
        PhysicsProfileLoad loaded = resolve_physics_profile(request.profile);
        for (const std::string &line : loaded.log) meta_.log.push_back(line);
        if (!loaded.ok()) {
            std::string joined;
            for (const std::string &line : loaded.errors) {
                meta_.log.push_back("[FAIL] " + line);
                if (!joined.empty()) joined += " | ";
                joined += line;
            }
            return fail("物理 profile '" + request.profile + "' 不能用了：" + joined);
        }
        if (!loaded.profile.allows_substeps(request.substeps)) {
            return fail("--substeps " + std::to_string(request.substeps) +
                        " 不被 profile '" + loaded.profile.name + "' 接受（允许 " +
                        loaded.profile.allowed_substeps_text() +
                        "）：子步数是物理离散化的一部分，profile 允许集合之外的值让结果与任何记录过的"
                        "东西都不可比");
        }
        profile_label = loaded.profile.name;
        owned_stepper_ = make_bullet_physics_stepper(loaded.profile);
        bullet_ = static_cast<BulletPhysicsStepper *>(owned_stepper_.get());
        meta_.profile = loaded.profile.name;
        meta_.profile_origin = loaded.profile.origin_name();
        meta_.substeps = request.substeps;
        meta_.step_seconds = loaded.profile.step_seconds(request.substeps);
        meta_.log.push_back("[INFO] timeline: physics: profile '" + loaded.profile.name + "' (" +
                            loaded.profile.origin_name() + "), " + std::to_string(request.substeps) +
                            " substep(s), step_seconds=" +
                            double_text(loaded.profile.step_seconds(request.substeps)) +
                            " -> 物理真的推进，写回落在姿态通道上（ADR-0009：起始帧内一步都不推进）");
    } else {
        meta_.profile = "none";
        meta_.profile_origin = "null-stepper";
        meta_.substeps = request.substeps;
        meta_.step_seconds = 1.0 / (static_cast<double>(kTimelineFPS) * request.substeps);
        meta_.log.push_back("[INFO] timeline: physics: profile 'none' -> 空步进器（纯 FK/IK），"
                            "物理驱动的骨停在动画姿态（求值器会发 eval.physics_not_advanced）");
    }
    meta_.physics_advanced = owned_stepper_ != nullptr;

    evaluator_ = std::make_unique<SkeletonEvaluator>(owned_stepper_.get(), request.substeps, profile_label);
    // ★ 起始帧**显式钉住**（ADR-0009）：不靠"第一帧是起始帧"的隐式推断 —— 擦洗可以从任何帧开始。
    evaluator_->set_start_frame(static_cast<FrameIndex>(request.start_frame));

    meta_.log.push_back("[INFO] timeline: time base: fps=" + std::to_string(kTimelineFPS) +
                        " 整数帧；帧号 -> 时刻 = 帧号/" + std::to_string(kTimelineFPS) +
                        "（有理数，绝不做浮点累加），定时器节拍 " +
                        std::to_string(playback_timer_interval_ms()) + " ms 只影响 Qt 的节拍");
    if (request.time_base == kTimeBaseFloat) {
        meta_.log.push_back("[WARN] timeline: $MMDM_TIMELINE_TIME_BASE=float-fps 已注入：帧号 -> 时刻改成了"
                            "「每帧 += 1/fps」的**浮点累加**（会漂移）。这是**测试注入**"
                            "（票 15 的反证④），不是正常路径。");
    }
    if (request.cache_corrupt == "off-by-one") {
        meta_.log.push_back("[WARN] timeline: $MMDM_TIMELINE_CACHE_CORRUPT=off-by-one 已注入：帧缓存的"
                            "**查询**键错开了一位（查询第 N 帧时用的是第 N-1 帧的键）⇒ 命中时交回的是"
                            "**前一帧**的数据。这是**测试注入**（票 15 的反证③），不是正常路径。");
    } else if (!request.cache_corrupt.empty()) {
        return fail("$MMDM_TIMELINE_CACHE_CORRUPT='" + request.cache_corrupt +
                    "' 认不出来：只认 'off-by-one'（拼错不许静默忽略）");
    }
    if (request.write_edit_frame >= 0) {
        meta_.log.push_back("[WARN] timeline: $MMDM_TIMELINE_WRITE_EDIT=" +
                            std::to_string(request.write_edit_frame) +
                            " 已注入：擦洗到这一帧时会往动作里**写一个键**（= 擦洗写了编辑数据，"
                            "票面第 5 条禁止的事）。这是**测试注入**（票 15 的反证⑤），不是正常路径。");
        if (request.write_edit_frame < request.start_frame || request.write_edit_frame > end_frame) {
            return fail("$MMDM_TIMELINE_WRITE_EDIT=" + std::to_string(request.write_edit_frame) +
                        " 落在 [start, end] = [" + std::to_string(request.start_frame) + ", " +
                        std::to_string(end_frame) + "] 之外：注入本来就跑不到那一帧（写错不许静默）");
        }
    }

    // ★ 票 36（ii）：测试注入 —— 在「装载完成」这一刻就把**活**范围真的弄小 ★
    // 为什么放在这里而不是驱动那一步：注入之后「装载记录 vs 活范围」的账（编辑数据摘要、
    // 时间轴末帧、帧缓存）必须**自洽** —— 在别处偷偷改数据，后面的不变量会把它当成
    // 「擦洗写进了编辑数据」（实测踩过：先在 run_timeline 里注入 ⇒ 一片红，红的原因还不是播放）。
    if (const char *shrink = std::getenv("MMDM_TIMELINE_SHRINK_LAST_FRAME");
        shrink != nullptr && std::strcmp(shrink, "1") == 0) {
        std::vector<std::string> deleted;
        std::string shrink_problem;
        shrink_last_frame_keys(&deleted, &shrink_problem);
        meta_.log.push_back("[INFO] timeline: $MMDM_TIMELINE_SHRINK_LAST_FRAME=1 注入之后："
                            "活范围 [start, end] = [" + std::to_string(request.start_frame) + ", " +
                            std::to_string(scene_.timeline.end) + "]，删掉 " +
                            std::to_string(deleted.size()) + " 条骨键" +
                            (shrink_problem.empty() ? "" : ("（点名：" + shrink_problem + "）")));
    }
    // ---- ★ 票 40：装载**约束图**（会话持有；ADR-0011 的补记）----
    // 读盘 -> **唯一解析器** -> 与模型对账（骨名/骨数/末端骨）-> 留在会话里。任何一步失败 ⇒ 开不了会话
    //（不是 warning：一张对不上模型的图会静默改坏这份动作 —— ik_constraint_graph_matches_model 的理由）。
    // 图本身**不进 Scene**：依赖方向不允许（mmdm_core 不能依赖 mmdm_eval），而且它不是编辑数据的一半。
    if (!request.ik_graph_path.empty()) {
        std::vector<std::uint8_t> graph_bytes;
        std::string read_error;
        if (!nanoem_support::read_binary_file(request.ik_graph_path, graph_bytes, read_error)) {
            return fail("读不了约束图 '" + request.ik_graph_path + "'：" + read_error);
        }
        const std::string graph_text(graph_bytes.begin(), graph_bytes.end());
        std::string graph_error;
        if (!set_ik_graph_text(graph_text, &graph_error)) {
            return fail("约束图 '" + request.ik_graph_path + "' 用不了：" + graph_error);
        }
        meta_.ik_graph_text_bytes = ik_graph_text().size();
        meta_.ik_graph_text_sha256 = ik_graph_sha256();
        meta_.log.push_back("[INFO] timeline: 约束图 '" + request.ik_graph_path + "' 装载完成：" +
                            std::to_string(ik_graph_.constraints.size()) + " 条约束 / " +
                            std::to_string(ik_graph_.takeover.size()) + " 帧接管、文本 " +
                            std::to_string(meta_.ik_graph_text_bytes) + " 字节 sha256=" +
                            meta_.ik_graph_text_sha256 +
                            "（会话持有；唯一的序列化器是 ik_constraint_graph_to_text/from_text —— 装载时"
                            "按它逐字节复写一遍，读写稳定）");
    }
    // ★ 票 17 提交 1：摘要的**会话成员**入口（同时读 Scene 与图那一格）★
    meta_.edit_graph = edit_graph_slot();
    meta_.edit_before_sha256 = edit_digest();
    meta_.log.push_back("[INFO] timeline: 编辑数据（只读摘要）before=" + meta_.edit_before_sha256 + "（" +
                        meta_.edit_graph + "）");
    meta_.ok = true;
    log_ = meta_.log;
    return true;
}

// 缓存**写入**用的键：永远是帧号本身。
// ★ 票 34：会话相机的唯一出口（本类）★
// 只调 gui/session_camera.h 的唯一实现（轨道 → sample_camera；空轨道 → viewport_default_camera）。
// 本类**不存**相机：这里没有 camera_ 成员、帧缓存条目里也没有相机字段（缓存只装帧数据）。
SessionCamera TimelineSession::camera_at(FrameIndex frame) const {
    return session_camera_at(scene_.camera_keyframes, camera_source_, frame);
}

int TimelineSession::cache_key(FrameIndex frame) const { return static_cast<int>(frame); }

// 缓存**查询**用的键：正常路径 = 帧号本身。注入 off-by-one 时 = 帧号 - 1 ⇒ 从第 1 帧起，
// 往前的每一次擦洗都会"命中前一帧"（这正是票面第 3 条要的那条会失败的路）。
int TimelineSession::cache_lookup_key(FrameIndex frame) const {
    if (request_.cache_corrupt == "off-by-one") return static_cast<int>(frame) - 1;
    return static_cast<int>(frame);
}

bool TimelineSession::seek_world(FrameIndex target, TimelineFrameSample *sample) {
    const FrameIndex start = static_cast<FrameIndex>(request_.start_frame);
    const FrameIndex phys_before = static_cast<FrameIndex>(world_frame_);
    const bool backwards = world_frame_ != -1 && target < world_frame_;
    FrameIndex from = start;
    if (world_frame_ == -1) {
        from = start;   // 第一次：世界还没建起来，从**起始帧**开始连续跑
    } else if (target >= world_frame_) {
        from = static_cast<FrameIndex>(world_frame_ + 1);
    } else {
        // ★ 往回擦：ADR-0009 的「重建 + 连续跑到该帧」。**不许**只算这一帧、也不许把世界留在后头。
        //   求值器把帧号倒回去之后，BulletPhysicsStepper::begin_frame 会自己 reset_world() + build()
        //   （bullet_physics_stepper.cpp 的 world-rewound）—— 这就是"求值器有回溯/重建能力"的落点，
        //   本票**用它**（eval_probe 的自检也在钉同一条）。
        from = start;
        rewinds_++;
        log_.push_back("[INFO] timeline: 往回擦（世界在 " + std::to_string(world_frame_) +
                            " 帧，目标 " + std::to_string(target) + "）：物理世界从起始帧（" +
                            std::to_string(start) + "）**重建**后连续跑到目标帧");
    }
    if (world_frame_ == target) {
        // 世界已经停在这一帧（例如连着两次擦同一帧、或播放刚推到这里）：一次 evaluate 都不用做。
        if (sample != nullptr) {
            sample->phys_world_frame = phys_before;
            sample->world_frame_after = static_cast<FrameIndex>(world_frame_);
        }
        return true;
    }
    for (FrameIndex frame = from; frame <= target; frame++) {
        evaluator_->evaluate(scene_, frame);
        evaluations_++;
    }
    const bool was_backwards = backwards;
    world_frame_ = target;
    if (was_backwards && bullet_ != nullptr) {
        // 「回溯真的发生过」的见证：步进器把 world-rewound 打进报告里（warn_once，粘着不放）。
        bool reported = false;
        for (const std::string &line : bullet_->report().warnings) {
            if (line.find("physics world rewound") != std::string::npos) reported = true;
        }
        if (!reported) {
            note_warning("timeline.rewind_not_reported",
                         "往回擦到第 " + std::to_string(target) + " 帧，但物理步进器**没有**报告 "
                         "world-rewound —— 世界可能带着上一段的历史继续跑（ADR-0009 要求的"
                         "「从起始帧重建」没有发生）。同一帧的字节追认在下面的 frame_mismatch 里。");
        } else if (sample != nullptr) {
            sample->rewound = true;
        }
    }
    if (sample != nullptr) {
        sample->phys_world_frame = phys_before;
        sample->world_frame_after = static_cast<FrameIndex>(world_frame_);
        sample->physics_advanced = bullet_ != nullptr && bullet_->last_frame_advanced();
    }
    return true;
}

TimelineFrameFingerprints TimelineSession::fingerprint_frame() {
    TimelineFrameFingerprints fingerprints;
    // ★ 蒙皮**只**走 SkeletonEvaluator::skin()（仓库里唯一一份蒙皮实现；dump_bones --vertices 同源）★
    for (std::size_t i = 0; i < scene_.models.size(); i++) evaluator_->skin(scene_, i);
    const std::vector<ModelEvaluation> &results = evaluator_->results();

    Sha256 bone_hash;
    Sha256 world_hash;
    Sha256 local_hash;
    Sha256 position_hash;
    Sha256 normal_hash;
    Sha256 pose_hash;
    for (std::size_t i = 0; i < results.size(); i++) {
        for (const BonePose &bone : results[i].bones) {
            float block[32];
            for (int k = 0; k < 16; k++) {
                block[k] = bone.world.m[k];
                block[16 + k] = bone.local.m[k];
            }
            bone_hash.update(block, sizeof(block));
            world_hash.update(block, 16 * sizeof(float));
            local_hash.update(block + 16, 16 * sizeof(float));
            fingerprints.bone_count++;
        }
        if (!results[i].skinned_positions.empty()) {
            position_hash.update(results[i].skinned_positions.data(),
                                 results[i].skinned_positions.size() * sizeof(Vec3));
            fingerprints.vertex_count += results[i].skinned_positions.size();
        }
        if (!results[i].skinned_normals.empty()) {
            normal_hash.update(results[i].skinned_normals.data(),
                               results[i].skinned_normals.size() * sizeof(Vec3));
        }
        for (const BonePoseSample &pose : scene_.models[i].pose.bones) {
            const float block[7] = {pose.position.x, pose.position.y, pose.position.z, pose.rotation.x,
                                    pose.rotation.y, pose.rotation.z, pose.rotation.w};
            pose_hash.update(block, sizeof(block));
            const unsigned char driven = pose.physics_driven ? 1u : 0u;
            pose_hash.update(&driven, 1);
        }
    }
    fingerprints.bone_sha256 = bone_hash.hex_digest();
    fingerprints.world_sha256 = world_hash.hex_digest();
    fingerprints.local_sha256 = local_hash.hex_digest();
    fingerprints.vertex_sha256 = position_hash.hex_digest();
    fingerprints.normal_sha256 = normal_hash.hex_digest();
    fingerprints.pose_sha256 = pose_hash.hex_digest();
    Sha256 combined;
    const std::string joined = std::string("mmdm.timeline.frame/1\nbone:") + fingerprints.bone_sha256 +
                               "\nworld:" + fingerprints.world_sha256 +
                               "\nlocal:" + fingerprints.local_sha256 +
                               "\nvertex:" + fingerprints.vertex_sha256 +
                               "\nnormal:" + fingerprints.normal_sha256 +
                               "\npose:" + fingerprints.pose_sha256 + "\n";
    combined.update(joined.data(), joined.size());
    fingerprints.fingerprint = combined.hex_digest();
    return fingerprints;
}

void TimelineSession::write_edit_record(FrameIndex frame) {
    // ★ 只有注入会走到这里 ★ —— 它就是"擦洗写了编辑数据"这件事在代码里的**唯一**一个出口，
    // 存在它的理由：票面第 5 条要求一条**会失败的路**（写进去 ⇒ edit 摘要必须变、编辑记录必须 +1、
    // 整个 run 必须红）。正常路径上一次都不会被调用（request_.write_edit_frame < 0）。
    ModelInstance &model = scene_.models[0];
    BoneTrack *track = nullptr;
    for (BoneTrack &candidate : model.motion.bone_tracks) {
        if (candidate.keyframes.empty()) continue;
        track = &candidate;
        break;
    }
    if (track == nullptr) {
        track = &model.motion.bone_tracks.emplace_back();
        track->bone_name = model.skeleton.bones.empty() ? std::string("center")
                                                        : model.skeleton.bones[0].name;
    }
    BoneKeyframe key;
    key.frame = frame;
    track->keyframes.push_back(key);
    model.motion.max_frame = std::max<FrameIndex>(model.motion.max_frame, frame);
    edit_records_written_++;
    log_.push_back("[FAIL] timeline: 擦洗到第 " + std::to_string(frame) +
                        " 帧时往动作里写了一个键（轨道 '" + track->bone_name + "'，现在 " +
                        std::to_string(track->keyframes.size()) +
                        " 个键）：这是票面第 5 条**禁止**的事（擦洗不写编辑数据、不进撤销栈）。");
}

const TimelineFrameSample &TimelineSession::go_to(FrameIndex frame) {
    scratch_ = TimelineFrameSample{};
    TimelineFrameSample &sample = scratch_;
    sample.frame = frame;
    sample.kind = "scrub";
    sample.time = frame_time(frame);
    sample.seconds_text = frame_time_seconds_text(frame, request_.time_base);
    // ★ 票 34：会话相机**跟着帧走** ★ 每一次请求（擦洗 / 播放 / 缓存命中）都按
    // (场景相机轨, 这一帧) **现算**一份 —— 它不取自帧缓存，所以「缓存只是加速器」对它天然成立
    // （$MMDM_TIMELINE_CACHE_CORRUPT=off-by-one 让帧数据变成前一帧时，相机仍然属于被请求那一帧）。
    sample.camera = camera_at(frame);
    sample.camera_matrix_sha256 = session_camera_matrix_sha256(sample.camera.camera, request_.camera_aspect);
    last_error_.clear();
    if (evaluator_ == nullptr) {
        last_error_ = "[FAIL] timeline: 会话没打开就擦洗了";
        sample.cache = "none";
        return sample;
    }
    // ★ 票 36（ii）：末帧的**定义**换成"活范围"（Scene::timeline.end）★
    // 装载记录（meta_.end_frame）只作诊断：票 33 让活范围在编辑之后变（删掉末帧的键 ⇒ 它缩小），
    // 那时"越界"的判据必须是活范围 —— 否则会话会拒绝显示它自己认为在范围内的帧。
    // 票 15 记录过的那条边界语义（"末帧 = 装载记录"）由本行取代，理由写在这里与 docs §14.9/§19.3。
    if (frame < static_cast<FrameIndex>(request_.start_frame) ||
        frame > scene_.timeline.end) {
        last_error_ = "[FAIL] timeline: 第 " + std::to_string(frame) + " 帧不在 [start, end] = [" +
                      std::to_string(request_.start_frame) + ", " +
                      std::to_string(scene_.timeline.end) +
                      "] 里（时间轴只有这一段；越界的擦洗不许静默夹取。这里的 end 是**活**范围："
                      "装载记录是 " + std::to_string(meta_.end_frame) + "，编辑之后两者会不同）";
        sample.cache = "out-of-range";
        log_.push_back(last_error_);
        return sample;
    }

    // ---- 1) 缓存：命中 ⇒ 直接交回"当初连续跑到那一帧"的结果，一次求值都不做（真的加速）----
    if (request_.frame_cache) {
        const int key = cache_lookup_key(frame);
        sample.cache_key_frame = static_cast<FrameIndex>(key);
        const auto found = cache_.find(key);
        if (found != cache_.end()) {
            sample.cache = "hit";
            sample.frames = found->second.frames;
            sample.edit_sha256 = found->second.edit_sha256;
            // 命中时**世界一动不动**（这就是它快的原因）：写清楚世界停在哪一帧。
            sample.phys_world_frame = static_cast<FrameIndex>(world_frame_);
            sample.world_frame_after = static_cast<FrameIndex>(world_frame_);
            cache_hits_++;
            if (found->second.frame != frame) {
                // ★ 守卫 ★ 缓存条目必须属于**被请求的那一帧**：不是的话，交出去的就不是这一帧的数据。
                // 不中断请求序列（整串请求的证据都要留着），最后统一判红。
                sample.cache_mismatch = true;
                const std::string text = "[FAIL] timeline: 帧缓存交回的是**别的帧**的数据（请求第 " +
                                         std::to_string(frame) + " 帧，命中的键 " + std::to_string(key) +
                                         " 记的是第 " + std::to_string(found->second.frame) +
                                         " 帧）。缓存只是加速器：它必须逐位给出「连续跑到被请求那一帧」的结果。";
                if (violation_.empty()) violation_ = text;
                log_.push_back(text);
            }
            if (request_.cache_corrupt == "off-by-one") {
                note_warning("timeline.cache_corrupt",
                             "帧缓存注入了 off-by-one（查询键 = 帧号 - 1）：请求第 " + std::to_string(frame) +
                                 " 帧，命中的键是 " + std::to_string(key) + "（记的是第 " +
                                 std::to_string(found->second.frame) +
                                 " 帧的数据）—— 这正是「缓存返回前一帧」那条反证要看见的东西。");
            }
            log_.push_back("[INFO] timeline: frame=" + std::to_string(frame) + " cache=hit key=" +
                           std::to_string(key) + "（记的是第 " + std::to_string(found->second.frame) +
                           " 帧）world=" + std::to_string(world_frame_) + " evaluations=" +
                           std::to_string(evaluations_));
            display_frame_ = frame;
            return sample;
        }
    }

    // ---- 2) 未命中：把世界弄到这一帧（往前逐帧推进；往回从起始帧重建再连续跑）----
    sample.cache = request_.frame_cache ? "miss" : "off";
    if (request_.frame_cache) cache_misses_++;
    if (!seek_world(frame, &sample)) return sample;
    sample.frames = fingerprint_frame();

    // ---- 3) 一致性守卫：同一帧**第二次**被算出来（往回擦之后的重建）必须逐位相同 ----
    const auto seen = frames_.find(frame);
    if (seen != frames_.end() && seen->second.fingerprint != sample.frames.fingerprint) {
        sample.frame_mismatch = true;
        violation_ = "[FAIL] timeline: 回到第 " + std::to_string(frame) +
                      " 帧之后算出来的字节与**第一次**到达这一帧时不同（bone " +
                      seen->second.bone_sha256 + " -> " + sample.frames.bone_sha256 + "，vertex " +
                      seen->second.vertex_sha256 + " -> " + sample.frames.vertex_sha256 +
                      "）：回溯/重建没有复现出同一帧（ADR-0009 的「任意帧 == 从起始帧连续跑到该帧」"
                      "当场被违反）";
        log_.push_back(violation_);
    }
    frames_[frame] = sample.frames;

    // ---- 4) 编辑数据（注入才会写；正常路径只读）----
    if (request_.write_edit_frame == frame && !write_edit_done_) {
        write_edit_record(frame);
        write_edit_done_ = true;
        sample.wrote_edit = true;
    }
    sample.edit_sha256 = edit_digest();   // 票 17 提交 1：会话成员（Scene + 图那一格）

    // ---- 5) 进缓存：记下的**就是**"连续跑到这一帧"的结果（不是"孤立求值这一帧"）----
    if (request_.frame_cache) {
        CacheEntry entry;
        entry.frame = frame;
        entry.frames = sample.frames;
        entry.edit_sha256 = sample.edit_sha256;
        cache_[cache_key(frame)] = entry;
    }
    log_.push_back("[INFO] timeline: frame=" + std::to_string(frame) + " cache=" + sample.cache +
                   " key=" + std::to_string(sample.cache_key_frame) + " world=" +
                   std::to_string(sample.phys_world_frame) + "->" + std::to_string(sample.world_frame_after) +
                   " rewound=" + (sample.rewound ? "yes" : "no") + " physics_advanced=" +
                   (sample.physics_advanced ? "yes" : "no") + " bone=" + sample.frames.bone_sha256.substr(0, 16) +
                   " vertex=" + sample.frames.vertex_sha256.substr(0, 16) + " fingerprint=" +
                   sample.frames.fingerprint.substr(0, 16) + " evaluations=" + std::to_string(evaluations_));
    display_frame_ = frame;
    return sample;
}

// ★ 票 33 ★：编辑之后重算派生量（max_frame / 时间轴末帧）+ 让帧缓存失效。
// 规则与理由写在 timeline.h 的函数注释里；这里只写实现上的两个要点：
//   ① 真实末帧 = 模型动作全部关键帧（骨/形态/IK）**与场景相机轨**帧号的最大值。
//      为什么算进相机轨：cli 的 execute 侧 stale_max_frame_warning 也是这么算的（票 32），
//      而 VMD 的相机段与骨段在同一份文件里 —— 少算一半会让"重算之后自检闭嘴"变成假绿。
//      全部为空 ⇒ 0（与 Motion::max_frame 的初值一致）。
//   ② **不动 meta_.end_frame**：那是"装载时读到多少"的记录（TimelineRun 的字段），
//      活的范围是 scene_.timeline.end。两者刻意分开，一眼能看出"这个会话被编辑过"。
MotionRange TimelineSession::refresh_after_edit() {
    MotionRange range;
    range.max_frame_before = motion_end();
    range.timeline_end_before = scene_.timeline.end;

    // 重算**之前**的独立判据（说"陈旧"的那一条；空 = 本来就一致）。
    Motion camera_motion;
    camera_motion.camera_keyframes = scene_.camera_keyframes;
    const Motion &model_motion = scene_.models.empty() ? camera_motion : scene_.models[0].motion;
    range.stale_before = stale_max_frame_warning(model_motion, camera_motion);

    FrameIndex true_max = 0;
    bool any = false;
    const auto note = [&](FrameIndex frame) {
        if (!any || frame > true_max) {
            true_max = frame;
            any = true;
        }
    };
    for (const BoneTrack &track : model_motion.bone_tracks) {
        for (const BoneKeyframe &key : track.keyframes) note(key.frame);
    }
    for (const MorphTrack &track : model_motion.morph_tracks) {
        for (const MorphKeyframe &key : track.keyframes) note(key.frame);
    }
    for (const IkTrack &track : model_motion.ik_tracks) {
        for (const IkKeyframe &key : track.keyframes) note(key.frame);
    }
    for (const CameraKeyframe &key : camera_motion.camera_keyframes) note(key.frame);

    range.max_frame_after = true_max;
    range.timeline_end_after = true_max;
    range.changed = (range.max_frame_after != range.max_frame_before ||
                     range.timeline_end_after != range.timeline_end_before);
    if (!scene_.models.empty()) scene_.models[0].motion.max_frame = true_max;
    scene_.timeline.end = true_max;

    // 帧缓存失效：里面那份是**编辑前**的数据（编辑改了动作 ⇒ 它已经不是"连续跑到这一帧"的结果了）。
    range.cache_entries_dropped = cache_.size();
    cache_.clear();
    frames_.clear();          // 同一帧的"上一次看到的指纹"同理：留着会拿编辑前的字节判 frame_mismatch
    // ★ 世界也要作废（把它打回"还没建起来"）★：动画变了，"第 N 帧的世界"就必须**从起始帧连续跑到 N**
    // 重新得到（ADR-0009 的本义）。为什么不能只重算目标那一帧：seek_world 在"世界已经停在这一帧"时
    // 会**一次 evaluate 都不做**（那是擦洗的正当加速），而编辑之后求值器里那份结果是**编辑前**的 ——
    // 于是"编辑真的可见"会变成假绿（实测踩过：世界矩阵与姿态指纹一个字节都没变）。
    // 代价是这一帧要重跑 start..target（无头测试里就是几百次求值；真 GUI 里一次编辑本来也要重放）。
    world_frame_ = -1;

    // 重算之后的自检（用**独立**实现，见 timeline.h 的说明）。
    range.stale_after = stale_max_frame_warning(model_motion, camera_motion);
    log_.push_back("[INFO] timeline: 编辑之后重算动作范围：max_frame " +
                   std::to_string(range.max_frame_before) + " -> " + std::to_string(range.max_frame_after) +
                   "；时间轴末帧 " + std::to_string(range.timeline_end_before) + " -> " +
                   std::to_string(range.timeline_end_after) + "；帧缓存失效 " +
                   std::to_string(range.cache_entries_dropped) + " 条"
                   "（max_frame 是派生量：本函数重算它，不存第二份真值）" +
                   (range.stale_before.empty() ? "" : "；重算前的点名： " + range.stale_before));
    return range;
}

MotionRange TimelineSession::shrink_last_frame_keys(std::vector<std::string> *deleted_bones,
                                                         std::string *problem) {
    if (problem != nullptr) problem->clear();
    if (deleted_bones != nullptr) deleted_bones->clear();
    if (scene_.models.empty()) {
        if (problem != nullptr) *problem = "会话里没有模型实例（没有末帧可删）";
        return refresh_after_edit();
    }
    const FrameIndex last = scene_.models[0].motion.max_frame;
    std::vector<std::string> names;
    for (const BoneTrack &track : scene_.models[0].motion.bone_tracks) {
        for (const BoneKeyframe &key : track.keyframes) {
            if (key.frame == last) {
                names.push_back(track.bone_name);
                break;
            }
        }
    }
    int removed = 0;
    int refused = 0;
    // ★ 票 17：这一串删键是**一次编辑行动**（票 36 的注入构造器），所以它是一次事务 ⇒ 一次一步撤销。
    // 没有这个括弧的话，每一条 delta 都会落到"事务外"（栈会**点名 + 计数**：那正是"某个入口忘了开事务"
    // 这类缺陷的可见面 —— 这里就有一个真的入口忘了开，实测自证了那条反证不是空的）。
    EditGesture shrink_gesture(undo_stack_, "shrink-last-frame-keys");
    for (const std::string &name : names) {
        EditRequest request;
        request.kind = EditKind::Delete;
        request.frame = static_cast<int>(last);
        request.bone_name = name;
        // 同一份载体自检结论交给缝（票 36 的 (i)：不可复现时它要响亮地点名）。
        const EditOutcome outcome = apply_edit_request(*this, request, nullptr, &carrier_);
        if (outcome.ok) {
            removed++;
            // 记一笔（会话自己的账）：这一次写回**真的**走了算子 —— 注入不是"绕过缝直接改数据"。
            edit_records_written_++;
            if (deleted_bones != nullptr) deleted_bones->push_back(name);
        } else {
            refused++;
            if (problem != nullptr && problem->empty()) *problem = outcome.problem;
        }
    }
    const MotionRange range = refresh_after_edit();
    // 两处日志都要有：log_ 是"跑起来之后给人看的"，meta_.log 是 --timeline-dump 的 JSON 里那份
    //（注入发生在 open() 的末尾，那时两者还没合并）。
    const std::string shrink_log = shrink_line(last, removed, refused, range);
    log_.push_back(shrink_log);
    meta_.log.push_back(shrink_log);
    return range;
}

// 那一行注入点名（唯一一份文本；log_ 与 meta_.log 都打它）。
std::string TimelineSession::shrink_line(FrameIndex last, int removed, int refused,
                                         const MotionRange &range) {
    return "[WARN] timeline: $MMDM_TIMELINE_SHRINK_LAST_FRAME=1 已注入：删掉末帧（第 " +
           std::to_string(last) + " 帧）上的 " + std::to_string(removed) + " 条骨键"
           "（走的是**唯一**的写回缝 gui/edit_seam.h 的 apply_edit_request）" +
           (refused != 0 ? "；另有 " + std::to_string(refused) + " 条被算子拒绝（点名见上）" : "") +
           " ⇒ 活范围 timeline_end " + std::to_string(range.timeline_end_before) + " -> " +
           std::to_string(range.timeline_end_after) + "；**装载记录 end_frame=" +
           std::to_string(meta_.end_frame) + " 一个字没动**（它就是诊断那一份）。"
           "这是**测试注入**（票 36 的 (ii) 反证：让播放仍按装载记录停 ⇒ 用例必须红），"
           "不是正常路径。";
}

const TimelineFrameSample &TimelineSession::advance() {
    if (display_frame_ < 0) return go_to(static_cast<FrameIndex>(request_.start_frame));
    const FrameIndex next = static_cast<FrameIndex>(display_frame_ + 1);
    // ★ 票 36（ii）：播放的末帧也是**活**范围 ★（票 15 记录过的那条"末帧 = 装载记录"由这里取代）
    // 为什么：删掉末帧的键之后装载记录还停在旧值 ⇒ 播放会跑到**已经没有键的帧**上（用户可见的错）。
    // 装载记录仍然打出来（诊断：一眼看得出"这个会话被编辑过"）。
    if (next > scene_.timeline.end) {
        scratch_ = TimelineFrameSample{};
        scratch_.frame = next;
        scratch_.kind = "play";
        scratch_.cache = "none";
        last_error_ = "[FAIL] timeline: 播放越过了最后一帧（第 " + std::to_string(next) +
                      " 帧 > end=" + std::to_string(scene_.timeline.end) +
                      "）：播放到末尾必须**暂停**，不许继续（也不许回绕）。这里的 end 是**活**范围"
                      "（Scene::timeline.end）；装载记录是 " + std::to_string(meta_.end_frame) +
                      "，编辑之后两者会不同（票 36 的 (ii)：播放范围跟随活范围）";
        log_.push_back(last_error_);
        return scratch_;
    }
    go_to(next);              // 同一条路（go_to），只是记下「这是播放推过来的」
    scratch_.kind = "play";
    return scratch_;
}

// ---- 驱动 ----

TimelineRun run_timeline(const TimelineRequest &request) {
    TimelineSession session;
    std::string error;
    if (!session.open(request, &error)) {
        TimelineRun run = session.meta();
        run.ok = false;
        run.error = error;
        return run;
    }
    TimelineRun run = session.meta();
    run.log.clear();
    int index = 0;
    const auto push = [&](const TimelineFrameSample &sample, const std::string &kind) {
        TimelineFrameSample copy = sample;
        copy.request_index = index++;
        copy.kind = kind;
        run.samples.push_back(copy);
    };
    for (const TimelineRequestStep &step : request.steps) {
        if (run.error.empty()) {
            if (step.kind == TimelineStepKind::Scrub) {
                for (FrameIndex frame = step.first; frame <= step.last; frame++) {
                    push(session.go_to(frame), "scrub");
                    if (!session.last_error().empty()) run.error = session.last_error();
                    if (!run.error.empty()) break;
                }
            } else {
                push(session.go_to(step.first), "play");
                if (!session.last_error().empty()) run.error = session.last_error();
                while (run.error.empty() && session.display_frame() < static_cast<int>(step.last)) {
                    push(session.advance(), "play");
                    if (!session.last_error().empty()) run.error = session.last_error();
                }
            }
        }
    }
    for (const std::string &line : session.log()) run.log.push_back(line);
    if (run.error.empty() && !session.violation().empty()) run.error = session.violation();
    run.evaluations = session.evaluations();
    run.cache_hits = session.cache_hits();
    run.cache_misses = session.cache_misses();
    run.rewinds = session.rewinds();
    run.cache_size = session.cache_size();
    run.ik_graph_constraints = session.has_ik_graph() ? session.ik_graph().constraints.size() : 0;
    run.ik_graph_taken_over = session.has_ik_graph() ? session.ik_graph().takeover.size() : 0;
    run.ik_graph_text_sha256 = session.ik_graph_sha256();
    run.ik_graph_text_bytes = session.has_ik_graph() ? session.ik_graph_text().size() : 0;
    run.edit_after_sha256 = session.edit_digest();   // 票 17 提交 1：会话成员（Scene + 图那一格）
    run.edit_unchanged = run.edit_before_sha256 == run.edit_after_sha256;
    run.edit_records_before = 0;
    run.edit_records_after = session.edit_records_written();
    // ★ 票 17：撤销栈的四个数（擦洗这条路上必须是 0/0/0/0 —— 那是"擦洗不进栈"的直接判据）★
    run.undo_depth = session.undo_depth();
    run.undo_cursor = session.undo_cursor();
    run.undo_record_calls = session.undo_record_calls();
    run.undo_dangling_deltas = session.undo_dangling_deltas();
    for (const TimelineFrameSample &sample : run.samples) run.frames[sample.frame] = sample.frames;
    run.log.push_back("[INFO] timeline: physics world rewinds=" + std::to_string(run.rewinds) +
                      " evaluations=" + std::to_string(run.evaluations) + " cache hits=" +
                      std::to_string(run.cache_hits) + " misses=" + std::to_string(run.cache_misses) +
                      " size=" + std::to_string(run.cache_size));
    run.log.push_back("[INFO] timeline: 编辑数据（只读摘要）after=" + run.edit_after_sha256 +
                      " unchanged=" + (run.edit_unchanged ? "true" : "false") + " 编辑记录 +" +
                      std::to_string(run.edit_records_after - run.edit_records_before));
    if (run.edit_unchanged) {
        run.log.push_back("[OK] timeline: 擦洗一个字节的编辑数据都没写（模型/动作/静置骨架/顶点/实例"
                          "变换的只读摘要逐位不变，本次运行编辑记录 +" +
                          std::to_string(run.edit_records_after - run.edit_records_before) +
                          " 条 —— 注入的情形下那几条是**装载时**写的（$MMDM_TIMELINE_SHRINK_LAST_"
                          "FRAME），不是擦洗写的）");
    } else {
        run.ok = false;
        run.error = "[FAIL] timeline: 擦洗**写进了编辑数据**（edit 摘要 " + run.edit_before_sha256 + " -> " +
                    run.edit_after_sha256 + "，编辑记录 +" +
                    std::to_string(run.edit_records_after - run.edit_records_before) +
                    "）：票面第 5 条禁止这件事（擦洗不许写编辑数据、不许进撤销栈）";
        run.log.push_back(run.error);
    }
    if (run.ok) run.ok = run.error.empty();
    if (run.ok) {
        for (const TimelineFrameSample &sample : run.samples) {
            if (sample.frame_mismatch) {
                run.ok = false;
                run.error = "[FAIL] timeline: 第 " + std::to_string(sample.frame) +
                            " 帧在回溯之后与第一次到达时不同（见上面的点名）";
                break;
            }
            if (sample.cache_mismatch) {
                run.ok = false;
                run.error = "[FAIL] timeline: 帧缓存交回的是别的帧的数据（请求第 " +
                            std::to_string(sample.frame) + " 帧，键 " +
                            std::to_string(sample.cache_key_frame) + "）：缓存只是加速器，"
                            "它必须逐位给出「连续跑到被请求那一帧」的结果";
                break;
            }
        }
    }
    // ★ 票 36：跑完之后把会话的两件事带上（编辑可能改过它们）★
    //   * carrier：装载时那次载体自检的结论（源文件的性质，编辑改不了它）；
    //   * live_end_frame：**活**末帧（编辑之后与装载记录 end_frame 不同 —— 两者都要能看见）。
    run.carrier = session.carrier();
    run.live_end_frame = static_cast<int>(session.timeline_end());
    return run;
}

// ---- JSON 与日志 ----

namespace {

std::string frames_json(const TimelineFrameFingerprints &frames) {
    return "{\"bone_sha256\": " + json::quote(frames.bone_sha256) +
           ", \"world_sha256\": " + json::quote(frames.world_sha256) +
           ", \"local_sha256\": " + json::quote(frames.local_sha256) +
           ", \"vertex_sha256\": " + json::quote(frames.vertex_sha256) +
           ", \"normal_sha256\": " + json::quote(frames.normal_sha256) +
           ", \"pose_sha256\": " + json::quote(frames.pose_sha256) +
           ", \"fingerprint\": " + json::quote(frames.fingerprint) +
           ", \"bone_count\": " + json::integer(static_cast<long long>(frames.bone_count)) +
           ", \"vertex_count\": " + json::integer(static_cast<long long>(frames.vertex_count)) + "}";
}

// 票 34：16 个 float 的逗号串（调用方自己补方括号）。精度与 --viewport-dump / camera_dump --aspect
// 相同（json::number = %.9g ⇒ float32 逐位往返），所以「会话相机 == camera_dump --aspect」这条
// 可以逐字比较，也可以按 float32 位比。
std::string matrix_json(const Mat4 &matrix) {
    std::string out;
    for (int i = 0; i < 16; i++) {
        if (i != 0) out += ",";
        out += json::number(matrix.m[i]);
    }
    return out;
}

std::string vec3_json(const Vec3 &value) {
    return "[" + json::number(value.x) + "," + json::number(value.y) + "," + json::number(value.z) + "]";
}

// 票 34：这一帧的会话相机（语义参数 + 来源 + 它在这一跑 aspect 下的两个矩阵 + 指纹）。
// 「有相机轨 ⇒ 取该帧；没有 ⇒ 默认相机」这句话的可核对形式就是 camera_source 这一个字段。
std::string camera_json(const TimelineFrameSample &sample, float aspect) {
    const CameraParameters &camera = sample.camera.camera;
    const CameraViewProjection matrices = camera_view_projection(camera, aspect);
    std::string out = "{\"source\": " + json::quote(sample.camera.source);
    out += ", \"from_track\": " + std::string(sample.camera.from_track ? "true" : "false");
    out += ", \"frame\": " + json::integer(camera.frame);
    out += ", \"look_at\": " + vec3_json(camera.look_at);
    out += ", \"angle\": " + vec3_json(camera.angle);
    out += ", \"distance\": " + json::number(camera.distance);
    out += ", \"fov\": " + json::number(camera.fov_degrees);
    out += ", \"perspective\": " + std::string(camera.perspective ? "true" : "false");
    out += ", \"eye\": " + vec3_json(camera.eye);
    out += ", \"aspect\": " + json::number(aspect);
    out += ", \"view\": [" + matrix_json(matrices.view) + "]";
    out += ", \"projection\": [" + matrix_json(matrices.projection) + "]";
    out += ", \"matrix_sha256\": " + json::quote(sample.camera_matrix_sha256);
    out += "}";
    return out;
}

std::string time_json(const TimelineFrameSample &sample) {
    return "{\"frame\": " + json::integer(sample.frame) +
           ", \"fps\": " + json::integer(kTimelineFPS) +
           ", \"numerator\": " + json::integer(sample.time.numerator) +
           ", \"denominator\": " + json::integer(sample.time.denominator) +
           ", \"seconds\": " + json::quote(sample.seconds_text) + "}";
}

}  // namespace

std::string timeline_run_json(const TimelineRun &run) {
    std::string out;
    out += "{\n";
    out += "  \"schema\": " + json::quote(kTimelineSchema) + ",\n";
    out += "  \"model\": " + json::quote(run.model_path) + ",\n";
    out += "  \"model_name\": " + json::quote(run.model_name) + ",\n";
    out += "  \"motion\": " + json::quote(run.motion_path) + ",\n";
    out += "  \"start_frame\": " + json::integer(run.start_frame) + ",\n";
    out += "  \"end_frame\": " + json::integer(run.end_frame) + ",\n";
    // ★ 票 36（ii）：活末帧（Scene::timeline.end）—— end_frame 是装载记录，编辑之后会不同 ★
    out += "  \"live_end_frame\": " + json::integer(run.live_end_frame) + ",\n";
    // ★ 票 36（i）：载体自检的结论（装载时算一次，写回路径照念的那一份）★
    out += "  \"carrier\": {";
    out += "\"checked\": " + std::string(run.carrier.checked ? "true" : "false");
    out += ", \"ok\": " + std::string(run.carrier.ok ? "true" : "false");
    out += ", \"matches_source\": " + std::string(run.carrier.matches_source ? "true" : "false");
    out += ", \"not_reproducible\": " +
           std::string(run.carrier.not_reproducible() ? "true" : "false");
    out += ", \"reencoded_bytes\": " +
           json::integer(static_cast<long long>(run.carrier.reencoded_bytes));
    out += ", \"source_bytes\": " + json::integer(static_cast<long long>(run.carrier.source_bytes));
    out += ", \"first_difference\": " +
           json::integer(static_cast<long long>(run.carrier.first_difference));
    out += ", \"error\": " + json::quote(run.carrier.error);
    out += ", \"problem\": " +
           json::quote(run.carrier.not_reproducible() ? carrier_not_reproducible_text(run.carrier)
                                                      : std::string()) +
           "},\n";
    out += "  \"fps\": " + json::integer(run.fps) + ",\n";
    out += "  \"instances\": 1,\n";
    out += "  \"frame_cache\": " + std::string(run.frame_cache ? "true" : "false") + ",\n";
    out += "  \"cache_corrupt\": " + json::quote(run.cache_corrupt) + ",\n";
    out += "  \"time_base\": " + json::quote(run.time_base) + ",\n";
    out += "  \"write_edit\": " + json::quote(run.write_edit) + ",\n";
    out += "  \"camera_track_source\": " + json::quote(run.camera_track_source) + ",\n";
    out += "  \"camera_keyframes\": " + json::integer(static_cast<long long>(run.camera_keyframes)) + ",\n";
    out += "  \"camera_aspect\": " + json::number(run.camera_aspect) + ",\n";
    out += "  \"profile\": " + json::quote(run.profile) + ",\n";
    out += "  \"profile_origin\": " + json::quote(run.profile_origin) + ",\n";
    out += "  \"substeps\": " + json::integer(run.substeps) + ",\n";
    out += "  \"step_seconds\": " + std::string(double_text(run.step_seconds)) + ",\n";
    out += "  \"physics_advanced\": " + std::string(run.physics_advanced ? "true" : "false") + ",\n";
    out += "  \"evaluations\": " + json::integer(run.evaluations) + ",\n";
    out += "  \"cache_hits\": " + json::integer(run.cache_hits) + ",\n";
    out += "  \"cache_misses\": " + json::integer(run.cache_misses) + ",\n";
    out += "  \"cache_size\": " + json::integer(static_cast<long long>(run.cache_size)) + ",\n";
    out += "  \"rewinds\": " + json::integer(run.rewinds) + ",\n";
    out += "  \"edit_before_sha256\": " + json::quote(run.edit_before_sha256) + ",\n";
    out += "  \"edit_after_sha256\": " + json::quote(run.edit_after_sha256) + ",\n";
    out += "  \"edit_unchanged\": " + std::string(run.edit_unchanged ? "true" : "false") + ",\n";
    out += "  \"edit_records_before\": " + json::integer(run.edit_records_before) + ",\n";
    out += "  \"edit_records_after\": " + json::integer(run.edit_records_after) + ",\n";
    // ★ 票 17 提交 1：摘要里**图那一格**的取值（graph=absent / graph=<sha256>）——
    // 点名的取值必须能被外面看见，否则"没纳入图"与"纳入了图、图是空的"在外面读起来一模一样。
    out += "  \"edit_graph\": " + json::quote(run.edit_graph) + ",\n";
    // ★ 票 40：图那一半的账（现读；"图真的变了"的通货 —— 判据比它，而不是读会话的自述）★
    out += "  \"ik_graph_constraints\": " + json::integer(static_cast<long long>(run.ik_graph_constraints)) + ",\n";
    out += "  \"ik_graph_taken_over\": " + json::integer(static_cast<long long>(run.ik_graph_taken_over)) + ",\n";
    out += "  \"ik_graph_text_bytes\": " + json::integer(static_cast<long long>(run.ik_graph_text_bytes)) + ",\n";
    out += "  \"ik_graph_text_sha256\": " + json::quote(run.ik_graph_text_sha256) + ",\n";
    out += "  \"undo_depth\": " + json::integer(static_cast<long long>(run.undo_depth)) + ",\n";
    out += "  \"undo_cursor\": " + json::integer(static_cast<long long>(run.undo_cursor)) + ",\n";
    out += "  \"undo_record_calls\": " + json::integer(run.undo_record_calls) + ",\n";
    out += "  \"undo_dangling_deltas\": " + json::integer(run.undo_dangling_deltas) + ",\n";
    out += "  \"ok\": " + std::string(run.ok ? "true" : "false") + ",\n";
    out += "  \"error\": " + json::quote(run.error) + ",\n";
    out += "  \"requests\": [";
    for (std::size_t i = 0; i < run.samples.size(); i++) {
        const TimelineFrameSample &sample = run.samples[i];
        if (i != 0) out += ",";
        out += "\n    {\"index\": " + json::integer(sample.request_index);
        out += ", \"kind\": " + json::quote(sample.kind);
        out += ", \"frame\": " + json::integer(sample.frame);
        out += ", \"cache\": " + json::quote(sample.cache);
        out += ", \"cache_key_frame\": " + json::integer(sample.cache_key_frame);
        out += ", \"world_frame_before\": " + json::integer(sample.phys_world_frame);
        out += ", \"world_frame_after\": " + json::integer(sample.world_frame_after);
        out += ", \"rewound\": " + std::string(sample.rewound ? "true" : "false");
        out += ", \"physics_advanced\": " + std::string(sample.physics_advanced ? "true" : "false");
        out += ", \"wrote_edit\": " + std::string(sample.wrote_edit ? "true" : "false");
        out += ", \"frame_mismatch\": " + std::string(sample.frame_mismatch ? "true" : "false");
        out += ", \"cache_mismatch\": " + std::string(sample.cache_mismatch ? "true" : "false");
        out += ", \"edit_sha256\": " + json::quote(sample.edit_sha256);
        out += ", \"camera\": " + camera_json(sample, run.camera_aspect);
        out += ", \"time\": " + time_json(sample);
        out += ", \"frames\": " + frames_json(sample.frames);
        out += "}";
    }
    out += "\n  ],\n";
    out += "  \"frames\": {";
    bool first = true;
    for (const auto &entry : run.frames) {
        if (!first) out += ",";
        first = false;
        out += "\n    \"" + std::to_string(entry.first) + "\": " + frames_json(entry.second);
    }
    out += "\n  },\n";
    out += "  \"log\": [";
    for (std::size_t i = 0; i < run.log.size(); i++) {
        if (i != 0) out += ",";
        out += "\n    " + json::quote(run.log[i]);
    }
    out += "\n  ]\n";
    out += "}\n";
    return out;
}

std::string timeline_run_summary(const TimelineRun &run) {
    std::string out;
    for (const std::string &line : run.log) {
        out += line;
        out += "\n";
    }
    for (const TimelineFrameSample &sample : run.samples) {
        // 票 34：这一帧的会话相机矩阵只算一次（日志里要把它打出来 —— 对账对象是 camera_dump --aspect）。
        const CameraViewProjection camera_matrices =
            camera_view_projection(sample.camera.camera, run.camera_aspect);
        out += "[INFO] timeline: request " + std::to_string(sample.request_index) + " " + sample.kind +
               " frame=" + std::to_string(sample.frame) + " cache=" + sample.cache + " key=" +
               std::to_string(sample.cache_key_frame) + " world=" +
               std::to_string(sample.phys_world_frame) + "->" + std::to_string(sample.world_frame_after) +
               " rewound=" + (sample.rewound ? "yes" : "no") + " physics_advanced=" +
               (sample.physics_advanced ? "yes" : "no") + " wrote_edit=" +
               (sample.wrote_edit ? "yes" : "no") + "\n";
        out += "         bone_sha256=" + sample.frames.bone_sha256 +
               "\n         world_sha256=" + sample.frames.world_sha256 +
               "\n         local_sha256=" + sample.frames.local_sha256 +
               "\n         vertex_sha256=" + sample.frames.vertex_sha256 +
               "\n         normal_sha256=" + sample.frames.normal_sha256 +
               "\n         pose_sha256=" + sample.frames.pose_sha256 +
               "\n         fingerprint=" + sample.frames.fingerprint +
               "\n         time=" + std::to_string(sample.time.numerator) + "/" +
               std::to_string(sample.time.denominator) + " seconds=" + sample.seconds_text +
               " edit_sha256=" + sample.edit_sha256 +
               // ★ 票 34：会话相机（视口与拾取用的那一台）★ 矩阵打出来 ——
               // 对账对象是既有 CLI 出口 mmdm camera_dump --aspect（独立生产者，见票面第 1 条）。
               "\n         camera_source=" + sample.camera.source + " from_track=" +
               (sample.camera.from_track ? "true" : "false") + " camera_frame=" +
               std::to_string(sample.camera.camera.frame) + " look_at=" +
               std::to_string(sample.camera.camera.look_at.x) + "," +
               std::to_string(sample.camera.camera.look_at.y) + "," +
               std::to_string(sample.camera.camera.look_at.z) + " distance=" +
               std::to_string(sample.camera.camera.distance) + " fov=" +
               std::to_string(sample.camera.camera.fov_degrees) + " eye=" +
               std::to_string(sample.camera.camera.eye.x) + "," +
               std::to_string(sample.camera.camera.eye.y) + "," +
               std::to_string(sample.camera.camera.eye.z) +
               "\n         camera_matrix_sha256=" + sample.camera_matrix_sha256 +
               "\n         view=[" + matrix_json(camera_matrices.view) + "]" +
               "\n         projection=[" + matrix_json(camera_matrices.projection) + "]\n";
    }
    return out;
}

}  // namespace gui
}  // namespace mmdm
