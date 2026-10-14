//
#include "session/timeline.h"

#include "core/physics_stepper.h"
#include "eval/motion_edit.h"
#include "eval/vmd_draft.h"
#include "session/digest_sources.h"   // 点名要一份编辑数据摘要（经摘要算子：本仓唯一按请求算内容摘要的地方）
#include "session/phase_ledger.h"   // 分相累计（谁会出现在读数里由那八个相位名说完）
#include "io/json_writer.h"
#include "io/nanoem_support.h"   // io::read_binary_file（读源动作的**原始字节**：自检的判据那一半）
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "physics/physics_inputs.h"
#include "physics/physics_profile.h"
#include "physics/physics_stepper_factory.h"
#include "report/manifest.h"   // profile_source_sha256：会话交给导出的那个摘要只有这一处实现
#include "report/digest.h"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

//: profile == "none"（空步进器）那一路没有 profile 可以拿默认：N 只是记账（一个子步都不会走），
//: 所以沿用仓库既有的 2。它**不是**物理离散化的默认值，别把它抄到有 profile 的路上。
constexpr int kSubstepsWithoutPhysics = 2;

// 路径按 UTF-8 走 u8path：非 ASCII 路径在 Windows 上也要能开。
bool write_binary_file(const std::string &path, const void *data, std::size_t size, std::string *error) {
    std::error_code ec;
    const std::filesystem::path fs_path = std::filesystem::u8path(path);
    std::ofstream stream(fs_path, std::ios::binary | std::ios::trunc);
    if (!stream) {
        if (error != nullptr) *error = "cannot open the output file '" + path + "' (cannot write into it)";
        return false;
    }
    if (size != 0) stream.write(static_cast<const char *>(data), static_cast<std::streamsize>(size));
    stream.flush();
    if (!stream) {
        if (error != nullptr) *error = "writing '" + path + "' failed (disk full / read-only?)";
        return false;
    }
    return true;
}

// 摘要按字段逐个喂，绝不喂结构体的原始字节（那会带进填充字节）：整数按大端 8 字节、float 按它的位模式（逐位可比）、字符串/数组带长度前缀。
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

// 模型动作那一份相机轨与场景那一份共用这一份字段清单（一份实现两处调用），否则两轨的摘要口径会漂。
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


//
// 目标状态怎么从一条 delta 造出来（一处定义，undo 与 redo 只差一个方向）：undo 写回 before / 删掉，redo 写回 after / 删掉。
// 撤销一次插入必须带 drop_track_if_empty：只删键会把建出来的空轨留在 bone_tracks 里，会话编辑状态摘要就回不来；
// redo 保留空轨 —— 当初那次删键也没去掉它（逐位复现那一份状态）。
UndoSubject undo_subject(const UndoEntry &entry) {
    UndoSubject subject;
    for (const EditDelta &delta : entry.deltas) {
        if (delta.kind != EditDeltaKind::BoneKey) continue;
        subject.present = true;
        subject.model = delta.bone.model;
        subject.bone = delta.bone.bone;
        subject.frame = delta.bone.frame;
        return subject;
    }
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
        restore.drop_track_if_empty = (!bone.had_key && bone.track_created);
    } else {
        restore.record_present = bone.has_key;
        restore.record = bone.after;
        restore.drop_track_if_empty = false;
    }
    return restore;
}

// 图那一半的恢复不看帧：依据是记录里那份整文本，逐字节回去由算子负责（对不上记录 ⇒ 算子拒绝、一个字节都不写）。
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
    out.depth_before = undo_stack_.depth();
    out.cursor_before = undo_stack_.cursor();
    out.top_before = undo_stack_.top_serialized();

    const UndoEntry *entry = undo_direction ? undo_stack_.entry_above() : undo_stack_.entry_below();
    const std::string action = undo_direction ? "undo" : "redo";
    if (entry == nullptr) {
        out.problem = std::string("undo stack: there is nothing to ") + action + " (depth=" + std::to_string(out.depth_before) +
                      ", cursor=" + std::to_string(out.cursor_before) +
                      "). Note: what is undone is an EDIT (one gesture = one step), and scrubbing does not go on the stack - so after a scrub the stack is of course unchanged";
        out.depth_after = out.depth_before;
        out.cursor_after = out.cursor_before;
        out.top_after = out.top_before;
        return out;
    }
    out.label = entry->label;
    out.deltas = entry->deltas.size();
    const UndoSubject subject = undo_subject(*entry);
    if (subject.present) {
        out.model = subject.model;
        out.bone = subject.bone;
        out.frame = static_cast<int>(subject.frame);
    }
    out.graph_sha256_before = ik_graph_sha256();

    const std::size_t count = entry->deltas.size();
    for (std::size_t step = 0; step < count; step++) {
        const std::size_t index = undo_direction ? (count - 1 - step) : step;
        const EditDelta &delta = entry->deltas[index];
        // 两条恢复路都走算子（键 = motion_restore_record，图 = ik_takeover 的按记录恢复分支），都先读 before/after 的账：与编辑那条路同一条不变量。
        if (delta.kind == EditDeltaKind::IkTakeover) {
            const IkTakeoverRestore restore = graph_restore_target(delta.graph, undo_direction);
            const EditOutcome seam = apply_takeover_restore_request(*this, restore, nullptr);
            out.log = seam.log;
            out.graph_problem = seam.ok ? std::string() : seam.problem;
            out.graph_restored = seam.ok;
            if (!seam.ok) {
                out.problem = std::string("undo stack: ") + action + " was refused while restoring the " + std::to_string(step + 1) + "/" +
                              std::to_string(count) + "-th delta (the graph half) (operator '" +
                              seam.operator_name + "' status=" + seam.status + "): " + seam.problem +
                              ". The cursor does NOT move (this step did not happen); the ones already applied stay in the data truthfully";
                break;
            }
            if (step + 1 == count) out.ok = true;
            continue;
        }
        if (delta.kind != EditDeltaKind::BoneKey) {
            out.problem = std::string("undo stack: one delta in this transaction has a kind with no restore path (kind=") +
                          std::to_string(static_cast<int>(delta.kind)) + ")." + action +
                          " stopping here: THE ONES ALREADY APPLIED STAY IN THE DATA, and this function does not pretend to be atomic";
            break;
        }
        const BoneKeyRestore restore = restore_target(delta.bone, undo_direction);
        const EditOutcome seam = apply_restore_request(*this, restore, nullptr, &carrier_);
        out.log = seam.log;
        if (!seam.ok) {
            out.restore_problem = seam.problem;
            out.problem = std::string("undo stack: ") + action + " was refused while restoring the " + std::to_string(step + 1) + "/" +
                          std::to_string(count) + " deltas (operator '" + seam.operator_name + "' status=" +
                          seam.status + "): " + seam.problem +
                          ". The cursor does NOT move (this step did not happen); the ones already applied stay in the data truthfully";
            break;
        }
        if (step + 1 == count) out.ok = true;
    }

    if (out.ok) {
        // 撤销 = 一次编辑 ⇒ 同一条 refresh_after_edit（含 world_frame_ = -1）：世界必须从起始帧重新连续跑到目标帧，
        // 否则 seek_world 会因世界已经停在这一帧早退、交回**撤销前**的姿态。
        out.range = refresh_after_edit();
        undo_stack_.set_cursor(undo_direction ? (out.cursor_before - 1) : (out.cursor_before + 1));
    }
    out.depth_after = undo_stack_.depth();
    out.cursor_after = undo_stack_.cursor();
    out.top_after = undo_stack_.top_serialized();
    out.graph_sha256_after = ik_graph_sha256();
    log_.push_back(std::string("[INFO] timeline: ") + action + " '" + out.label + "' graph half: sha256 " +
                   (out.graph_sha256_before.empty() ? std::string("absent") : out.graph_sha256_before) + " -> " +
                   (out.graph_sha256_after.empty() ? std::string("absent") : out.graph_sha256_after) +
                   " (restored through the operator=" + (out.graph_restored ? "true" : "false") +
                   (out.graph_problem.empty() ? std::string() : (", named:" + out.graph_problem)) + ")");
    return out;
}


FrameTime frame_time(FrameIndex frame) {
    FrameTime time;
    time.numerator = static_cast<long long>(frame);
    time.denominator = kTimelineFPS;
    return time;
}

// 机读的十进制文本：%.17g 是 double 逐位往返的最大十进制位数。探针、dump 与日志里的**读数**都走这一条
// 路 —— 读数丢精度就是把读数改成了"给人看的文本"（判据按精确值读，会当场红）。
std::string reading_text(double value) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.17g", value);
    return buffer;
}

// 显示用的十进制文本：给人看的一位小数。**只有界面那条路用它**；上面那条读数路上一处都不许有它。
std::string display_text(double value) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.1f", value);
    return buffer;
}

// 帧号 -> 秒：这里是**唯一**一处把帧号变成那个数的地方（两种时间基准都在这一处）。
double frame_time_seconds_value(FrameIndex frame, const std::string &time_base) {
    if (time_base == kTimeBaseFloat) {
        // 测试注入：按「每帧 += 1/fps」累加 —— 它会漂移，正是「帧号 -> 时刻不许依赖浮点 fps」要抓的东西。
        const double step = 1.0 / static_cast<double>(kTimelineFPS);
        double seconds = 0.0;
        for (FrameIndex f = 0; f < frame; f++) seconds += step;
        return seconds;
    }
    const FrameTime time = frame_time(frame);
    return static_cast<double>(time.numerator) / static_cast<double>(time.denominator);
}

// 机读文本：帧号 -> 秒 -> 逐位往返的十进制。界面要显示这一个数时自己走 display_text 去格式化，
// 值仍然出自上面那**一个**函数（一处算值、两处格式化）。
std::string frame_time_seconds_text(FrameIndex frame, const std::string &time_base) {
    return reading_text(frame_time_seconds_value(frame, time_base));
}

//   到点时刻由拍号直接算出来：一个乘法，锚是唯一的加数 —— 第 k 拍在任何时候都从锚重新算，
//   绝不"上一拍 + 一格"（那样每一拍的取整误差会攒成系统项）。
std::int64_t beat_due_ns(std::int64_t anchor_ns, std::int64_t ordinal) {
    return anchor_ns + ordinal * kBeatPeriodNs;
}

//   把日程化成毫秒只有这一个动作：四舍五入。下限 1ms —— 定时器收 0ms 是"能跑就跑"，
//   那会让欠账以连发的形式还回去。
int beat_interval_ms(std::int64_t due_ns, std::int64_t now_ns) {
    const std::int64_t rounded = (due_ns - now_ns + kBeatNsPerMs / 2) / kBeatNsPerMs;
    return static_cast<int>(rounded < 1 ? 1 : rounded);
}

int beat_schedule_lag_ms(std::int64_t now_ns, std::int64_t due_ns) {
    const std::int64_t late_ns = now_ns - due_ns;
    return late_ns <= 0 ? 0 : static_cast<int>(late_ns / kBeatNsPerMs);
}

//   四位小数：这一格是给人读的读数（判据按它取值），不是算术的一部分 —— 算术全在纳秒上。
std::string nominal_beat_period_ms_text() {
    char buffer[32];
    std::snprintf(buffer, sizeof(buffer), "%.4f", static_cast<double>(kBeatPeriodNs) / 1000000.0);
    return std::string(buffer);
}


// 这一对函数就是那条缝的全部：**从名字到答案**只有这里做一次，答案之后只被读。
// 不认识的名字**不**退回缺省（拼错一个字母就静默按导出预览跑，是最坏的一种帮忙）：返 false，
// 由调用方点名拒绝、什么都不做。
bool world_start_point_for(const std::string &preview, WorldStartPoint *out) {
    if (preview == kPreviewExport) {
        if (out != nullptr) *out = WorldStartPoint::StartFrame;
        return true;
    }
    if (preview == kPreviewRealTime) {
        if (out != nullptr) *out = WorldStartPoint::CurrentState;
        return true;
    }
    return false;
}

std::string world_start_point_text(WorldStartPoint point) {
    return point == WorldStartPoint::CurrentState ? std::string("current-state") : std::string("start-frame");
}

// 重建理由的人话：读数与日志都读它，不读枚举、也不读散文。
std::string world_rebuild_reason_text(WorldRebuildReason reason) {
    switch (reason) {
    case WorldRebuildReason::FrameRewound: return std::string("frame-rewound");
    case WorldRebuildReason::InputsChanged: return std::string("world-inputs-changed");
    case WorldRebuildReason::SameFrameRerun: return std::string("same-frame-rerun");
    case WorldRebuildReason::None: break;
    }
    return std::string("none");
}

namespace {

// 反证开关（**只有反证会设它**）：$MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT 点名三条重建判定中的一条，
// 这一条就当场失效。
//
// 为什么必须是开关而不是"改坏了再编译"：判定住在产品代码里，改坏再编译只能证明"改坏了会红"，不能证明
// 判据分辨得出来；开关让同一个二进制上**只有一条**判定失效，于是正控与反证读的是同一份代码、同一条
// 读数。没设 / 不认识的取值 = 三条全有效（一个拼错的开关不许悄悄改变世界的组成）。
WorldRebuildReason weakened_rebuild_judgment() {
    const char *text = std::getenv("MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT");
    if (text == nullptr) return WorldRebuildReason::None;
    const std::string name(text);
    if (name == "frame-rewound") return WorldRebuildReason::FrameRewound;
    if (name == "world-inputs-changed") return WorldRebuildReason::InputsChanged;
    if (name == "same-frame-rerun") return WorldRebuildReason::SameFrameRerun;
    return WorldRebuildReason::None;
}

}  // namespace

ExportWorldPolicy::ExportWorldPolicy(WorldStartPoint start)
    : start_(start), weakened_(weakened_rebuild_judgment()) {}

// 三条重建判定（导出预览那一侧的唯一一份实现）。步进器只交读数（core/physics_stepper.h 的
// PhysicsWorldReadings），判定与"请求重建"都在这里 —— 谁把它们搬回物理层，同一条缝就有两处答案。
WorldRebuildReason ExportWorldPolicy::rebuild_reason(const PhysicsStepper &stepper, FrameIndex target,
                                                    std::uint64_t wanted_inputs_digest) const {
    const PhysicsWorldReadings readings = stepper.readings();
    // 世界还没站到任何一帧上（还没建起来）：建世界是步进器自己的事，不是"重建"的判定。
    if (readings.world_frame < 0) return WorldRebuildReason::None;
    WorldRebuildReason reason = WorldRebuildReason::None;
    // ① 帧号倒回去了。**世界的起点是当前状态时不算**：往回擦是世界自己接着走，把它当回溯就是每次
    //    往回擦都白扔一次世界状态 —— 而那正是那条路要留住的东西。
    if (starts_over() && target < readings.world_frame) {
        reason = WorldRebuildReason::FrameRewound;
    } else if (wanted_inputs_digest != readings.built_inputs_digest) {
        // ② 世界输入水印换了（同一帧号换 profile / N / 重力 / 实例摆位）。没有起点条件：两种都算 ——
        //    拿着上一份输入的动量继续跑，读的人看不出自己拿到的不是他要的那个世界。
        reason = WorldRebuildReason::InputsChanged;
    } else if (target == readings.world_frame && readings.steps != readings.steps_at_frame_begin) {
        // ③ 同一帧号再来一次，而世界已经走过 substep：世界带着历史，重跑不可能逐位相同。
        //    反过来：世界一步都没走 ⇒ 不重建（"再要一次同一帧"本身不是回溯）。
        reason = WorldRebuildReason::SameFrameRerun;
    }
    // 反证开关：只让点名的那一条失效（判据的正控与反证因此读的是同一份代码）。
    if (reason != WorldRebuildReason::None && reason == weakened_) return WorldRebuildReason::None;
    return reason;
}

WorldRebuildReason ExportWorldPolicy::apply(PhysicsStepper &stepper, Scene &scene, FrameIndex target,
                                            std::uint64_t wanted_inputs_digest) {
    const WorldRebuildReason reason = rebuild_reason(stepper, target, wanted_inputs_digest);
    if (reason == WorldRebuildReason::None) return reason;
    const PhysicsWorldReadings before = stepper.readings();
    PhysicsWorldRebuildNote note;
    note.previous_frame = before.world_frame;                 // 重建之前世界停在哪一帧
    note.previous_inputs_digest = before.built_inputs_digest; // 旧世界是哪一份输入建起来的
    note.wanted_inputs_digest = wanted_inputs_digest;         // 这一次要的是哪一份
    // 显式请求：步进器不自己判"要不要"，它只执行被告知的那个决定。
    stepper.request_rebuild(target, note);
    return reason;
}


// 覆盖面变了就要升版本号：两份口径不同的摘要共用一个名字，同一个字符串会被读成同一件事。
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
    digest_camera_keys(digest, scene.camera_keyframes);
    digest.i64(scene.timeline.fps);
    digest.i64(scene.timeline.start);
    digest.i64(scene.timeline.end);
    return digest.hex();
}


constexpr const char *kSessionEditDigestVersion = "mmdm.edit-digest.session/1";
// 没有图时也必须是一个点名的取值：空字节会把「没纳入」读成「纳入了、空的」。
constexpr const char *kEditGraphAbsent = "graph=absent";

std::string TimelineSession::ik_graph_text() const {
    // 图文本现写一份，本类不缓存它的副本：缓存 = 第二份真值，哪条路改了图就可能漂。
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
        return fail("the constraint graph does not parse (the SINGLE parser says:" + parse_error + ")");
    }
    if (scene_.models.empty()) return fail("the session has no model instance yet: the constraint graph must be reconciled against the model (bone names / bone count)");
    std::string match_error;
    if (!ik_constraint_graph_matches_model(graph, scene_.models[0], match_error)) {
        return fail("the constraint graph does not match the model (" + match_error +
                    ") - putting A's graph onto B would silently corrupt B's motion, so loading is refused here");
    }
    ik_graph_ = std::move(graph);
    has_ik_graph_ = true;
    // 图那一半换了 ⇒ 摘要里那一格也换了（这一段是这一半唯一的写点，所以这一笔就在这里记）。
    note_edit_data_may_have_changed();
    return true;
}

std::string TimelineSession::edit_graph_slot() const {
    if (!has_ik_graph_) return kEditGraphAbsent;
    return "graph=" + ik_graph_sha256();
}

//   整份编辑数据摘要的**唯一**一处拼装：喂什么字节、什么顺序就是这一段 —— 一个字节都不许改。
//   它是摘要算子点名时走的那一条，也是这一份数据被算出来的**唯一**入口（没有"记住的那一份"，
//   也没有第二个算它的地方）。把它写第二遍（哪怕逐字照抄）就是第二份"值的定义"，两处迟早会漂。
std::string TimelineSession::edit_digest_now() const {
    // 每一次真的算都记一笔：走的是整份 Scene（源字节 / 顶点 / 动作键），是这里最贵的一件事。
    PhaseTimer timer(Phase::EditDigest);
    Digest digest;
    digest.text(kSessionEditDigestVersion);
    digest.text(scene_edit_digest(scene_));   // ① Scene 那一半（含 Scene::camera_keyframes）
    digest.text(edit_graph_slot());           // ② 图那一格（今天 = graph=absent，点名的）
    return digest.hex();
}

//   帧缓存条目与每条请求那一格的**身份**（不是内容摘要）：帧号 + 起始帧 + 预览态 + 会话序号 +
//   编辑版本号。它回答"这一份是不是那一份" —— 缓存与失效靠的就是这个答案；"这几个字节是什么"
//   是另一个问题，那个要有人点名求一份摘要。
std::string TimelineSession::frame_identity(FrameIndex frame) const {
    return "frame=" + std::to_string(frame) + " start=" + std::to_string(request_.start_frame) +
           " preview=" + meta_.preview + " session=" + std::to_string(session_sequence_) +
           " edit_version=" + std::to_string(edit_version_);
}


TimelineSession::TimelineSession() = default;
TimelineSession::~TimelineSession() = default;

// 警告的**名字**是一份集合：拿它判「某条警告在不在」就不会去匹配那句话的措辞。
std::vector<std::string> TimelineSession::warn_codes() const {
    std::vector<std::string> codes;
    codes.reserve(warned_.size());
    for (const auto &entry : warned_) {
        if (entry.second) codes.push_back(entry.first);
    }
    return codes;
}

void TimelineSession::note_warning(const std::string &code, const std::string &message) {
    if (warned_.insert(std::make_pair(code, true)).second) {
        log_.push_back("[WARN] timeline: " + message);
    }
}

bool TimelineSession::open(const TimelineRequest &request, std::string *error) {
    request_ = request;
    //   装载过几次是身份那一格的成分：同一个会话对象被重新装载之后，编辑数据是**另一份**。
    session_sequence_++;
    meta_ = TimelineRun{};
    // 这一次装载会把 scene_ 与图整个换掉（下面那些 push_back / 赋值）⇒ 之前算过的摘要说的不是现在这份数据。
    note_edit_data_may_have_changed();
    undo_stack_.clear();
    ik_graph_ = IkConstraintGraph{};
    has_ik_graph_ = false;
    project_ = ProjectDocument{};
    project_record_end_ = 0;
    // 换会话（重建 / 打开另一个工程）时编辑器相机也重新来：它是「看的方式」、不跨会话，否则会带着上一个会话的视角漂过去。
    editor_camera_ = EditorCamera{};
    editor_camera_.active = false;
    ik_graph_source_.clear();
    meta_.model_path = request.model_path;
    meta_.motion_path = request.motion_path;
    meta_.start_frame = request.start_frame;
    meta_.frame_cache = request.frame_cache;
    meta_.fps = kTimelineFPS;
    meta_.cache_corrupt = request.cache_corrupt.empty() ? std::string("none") : request.cache_corrupt;
    meta_.time_base = request.time_base.empty() ? std::string(kTimeBaseInteger) : request.time_base;
    meta_.write_edit = request.write_edit_frame >= 0 ? std::to_string(request.write_edit_frame)
                                                     : std::string("none");
    meta_.camera_aspect = request.camera_aspect;

    const auto fail = [&](const std::string &message) {
        last_error_ = message;
        meta_.log.push_back("[FAIL] " + message);
        if (error != nullptr) *error = message;
        return false;
    };

    //   世界的起点在**这里**判一次（整个程序里唯一一处比较预览名字的地方），之后这个会话只读那个答案：
    //   回溯那一支、编辑之后那一支、以及帧缓存的取舍问的都是同一个 world_starts_over()。
    //   不认识的名字**不**退回缺省 —— 拼错一个字母就静默按导出预览跑，会让调用方以为自己读的是实时预览。
    //   世界的起点：由名字判一次，答案交给策略持用（它也是三条重建判定的第一处输入）。
    //   不认识的名字**不**退回缺省 —— 拼错一个字母就静默按导出预览跑，会让调用方以为自己读的是实时预览。
    WorldStartPoint requested_start = WorldStartPoint::StartFrame;
    if (!world_start_point_for(request.preview, &requested_start)) {
        return fail(std::string("--preview '") + request.preview + "' is not one of '" + kPreviewExport +
                    "' / '" + kPreviewRealTime + "': the world would silently start from the wrong place, so it is"
                    " refused by name and no session is created");
    }
    meta_.preview = request.preview;
    world_policy_ = ExportWorldPolicy(requested_start);
    meta_.world_start = world_start_point_text(world_policy_.start());
    meta_.log.push_back(
        "[INFO] timeline: preview '" + request.preview + "' -> the world starts from " + meta_.world_start +
        (world_starts_over()
             ? " (a scrub that goes backwards rebuilds the world from the start frame and re-runs continuously to the target;"
               " the bytes of a frame are a function of the frame number alone, so the frame cache may answer for it)"
             : " (a scrub never resets the world: it keeps the state it has, and only the target frame is evaluated;"
               " the frame cache is not consulted, because the bytes of a frame are no longer a function of its number alone)"));

    if (request.model_path.empty() && request.project_load_path.empty()) {
        return fail("the timeline needs --model <pmx>: the bone/vertex digests come from the evaluator's own skinning result, and without a model there is no data"
        " (or open a session from a project file with --project-load <file.json>)");
    }
    if (request.start_frame < 0) {
        return fail("--start must not be negative (the timeline is integer frames, the start frame " +
                    std::to_string(request.start_frame) + ")");
    }

    ModelInstance model;
    LoadStats load_stats;
    std::string load_error;
    long long motion_frames = 0;
    if (!request.project_load_path.empty()) {
        // 工程文件那条路不读源 VMD（动作内嵌在文件里，只存一个路径就会丢工作）：模型引用按相对工程文件的路径解析。
        std::vector<std::uint8_t> document_bytes;
        std::string read_error;
        if (!nanoem_support::read_binary_file(request.project_load_path, document_bytes, read_error)) {
            return fail("cannot read the project file '" + request.project_load_path + "':" + read_error);
        }
        const std::string document_text(document_bytes.begin(), document_bytes.end());
        std::string document_error;
        if (!project_read(document_text, &project_, &document_error)) {
            return fail("the project file '" + request.project_load_path + "' cannot be used:" + document_error);
        }
        project_.project_path = request.project_load_path;
        if (project_.models.size() > 1) {
            return fail("the project file has " + std::to_string(project_.models.size()) +
                        " model instances: multiple instances are out of scope here (the session is single-instance, ctx.active_model is always 0)"
                        "- loading is refused rather than silently using only the first one");
        }
        if (project_.fps != kTimelineFPS) {
            return fail("the timeline.fps= of the project file " + std::to_string(project_.fps) +
                        " does not match the time base of this program " + std::to_string(kTimelineFPS) +
                        ": there is one single implementation of frame number -> time, so interpreting these frame numbers by another fps is refused");
        }
        // 会话选项来自文件；唯一例外是调用方点名的 profile 覆盖（窗口的「物理预览」开关）：非空时 profile 用它、substeps 用本次运行带来的那一个。
        const bool profile_overridden = !request.profile_override.empty();
        request_.profile = profile_overridden ? request.profile_override : project_.session.profile;
        request_.substeps = profile_overridden ? request.substeps : project_.session.substeps;
        request_.frame_cache = project_.session.frame_cache;
        request_.camera_aspect = project_.viewport.camera_aspect;
        request_.start_frame = project_.start_frame;
        meta_.frame_cache = request_.frame_cache;
        meta_.camera_aspect = request_.camera_aspect;
        meta_.start_frame = request_.start_frame;
        const std::string model_path =
            project_resolve_reference(request.project_load_path, project_.models[0].reference);
        std::string model_error;
        if (!load_model_file(model_path, model, model_error, &load_stats)) {
            return fail("the project file '" + request.project_load_path + " of the model reference '" +
                        project_.models[0].reference + "' (resolved to '" + model_path + "') cannot be read:" +
                        model_error);
        }
        model.transform = project_.models[0].transform;
        model.motion = project_.models[0].motion;   // 编辑后的动作**本身**（内嵌，不是路径）
        scene_.models.push_back(model);
        scene_.camera_keyframes = project_.scene_camera_keys;
        scene_.objects = project_.objects;
        scene_.physics.gravity = project_.gravity;
        camera_source_ = project_.models[0].motion_source.empty()
                             ? std::string()
                             : ("project(" + project_.models[0].motion_source + ")");
        meta_.camera_track_source = camera_source_;
        meta_.camera_keyframes = scene_.camera_keyframes.size();
        motion_frames = project_.end_record;
        project_record_end_ = project_.end_record;
        meta_.log.push_back("[INFO] timeline: project file '" + request.project_load_path + "' loaded: format=" +
                            project_.format + "; model reference='" + project_.models[0].reference +
                            "' (resolved to '" + model_path + "'); the motion is EMBEDDED: bone keys " +
                            std::to_string(scene_.models[0].motion.bone_keyframe_count()) + " / morph keys " +
                            std::to_string(scene_.models[0].motion.morph_keyframe_count()) + " / camera keys " +
                            std::to_string(scene_.camera_keyframes.size()) +
                            "; the load record in the file end=" + std::to_string(project_.end_record) + " end_live=" +
                            std::to_string(project_.end_live) + " (the end frame is a DERIVED quantity: recomputed from the keys after loading)");
        // 引用的源动作解析得到才自检：拿不到就是「没有结论」，**不是**「通过了」。
        if (!project_.models[0].motion_source.empty()) {
            const std::string source_path =
                project_resolve_reference(request.project_load_path, project_.models[0].motion_source);
            std::vector<std::uint8_t> source_bytes;
            std::string source_error;
            Motion camera_motion;
            camera_motion.camera_keyframes = scene_.camera_keyframes;
            if (nanoem_support::read_binary_file(source_path, source_bytes, source_error)) {
                const MotionReproduction reproduction =
                    reproduce_motion(scene_.models[0], camera_motion, source_bytes, UnkeyedPlacement::Anchored);
                carrier_.checked = true;
                carrier_.ok = reproduction.ok;
                carrier_.error = reproduction.error;
                carrier_.matches_source = reproduction.matches_source;
                carrier_.reencoded_bytes = reproduction.bytes.size();
                carrier_.source_bytes = source_bytes.size();
                carrier_.first_difference = reproduction.first_difference;
                for (const std::string &text : reproduction.warnings) meta_.log.push_back("[WARN] vmd: " + text);
                if (!reproduction.ok) {
                    meta_.log.push_back("[WARN] motion_edit.carrier: the carrier self-check cannot run to the end (re-encoding failed:" +
                                        reproduction.error +
                                        ") => whether this motion reproduces byte for byte has NO VERDICT (the write-back says so too)");
                } else if (reproduction.matches_source) {
                    meta_.log.push_back("[INFO] " + carrier_identical_text(carrier_));
                } else {
                    meta_.log.push_back("[WARN] " + carrier_not_reproducible_text(carrier_));
                    meta_.log.push_back("[WARN] timeline: this verdict from loading stays in the session (carrier); the write-back path"
                    " says it again verbatim - the GUI does NOT refuse to save: destroying what the user just did is worse than a few"
                    " bytes changing while saying so clearly (the CLI motion_set_key does refuse on the same file, that is a deliberate"
                    " difference; the naming on the GUI side is produced by"
                    " carrier_not_reproducible_text() in src/session/edit_seam.h). What is compared here is the SOURCE MOTION FILE,"
                                        " and the motion embedded in the project file is that source AFTER the edits");
                }
            } else {
                carrier_.unchecked_reason =
                    "the source motion reference motion_source='" + project_.models[0].motion_source + "' cannot be read (" +
                    source_error + "): it is only a DIAGNOSTIC reference (the motion itself is embedded in the project file and loading is unaffected)," +
                    " the reproducibility of the carrier has NO VERDICT (it is not passed)";
                meta_.log.push_back("[WARN] motion_edit.carrier: " + carrier_.unchecked_reason);
            }
        } else {
            carrier_.unchecked_reason =
                "the project file records no source motion reference (motion_source is empty) => the carrier self-check has NO VERDICT (it is not passed)";
            meta_.log.push_back("[INFO] timeline: " + carrier_.unchecked_reason);
        }
    } else {
        if (!load_model_file(request.model_path, model, load_error, &load_stats)) {
            return fail("cannot read model '" + request.model_path + "':" + load_error);
        }
        scene_.models.push_back(model);
    }

    if (request.project_load_path.empty() && !request.motion_path.empty()) {
        Motion camera_motion;
        MotionLoadStats motion_stats;
        std::string motion_error;
        if (!load_motion_file(request.motion_path, scene_.models[0], camera_motion, motion_error,
                              &motion_stats)) {
            return fail("cannot read motion '" + request.motion_path + "':" + motion_error);
        }
        motion_frames = static_cast<long long>(scene_.models[0].motion.max_frame);
        // 相机轨属场景、不属模型实例：模型动作里不该有相机帧是 MMD 的用法约定，相机是场景的。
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
                            " (the camera track goes into the SCENE (Scene::camera_keyframes); the viewport and the pick both sample it)");
        //
        // 与 CLI 的 execute 同一份实现（把读进来的内部动作重新编码，与源文件原始字节逐字节比）。
        // 为什么在装载时做：那是**源文件**的性质（内部表示装不装得下这份动作），与用户后来编辑了什么无关；之后写回时照着念。
        //
        // GUI 与 CLI 的有意差别：CLI 的 motion_set_key 不可复现时拒绝，GUI **不**拒绝保存 ——
        // 在 GUI 里把用户刚做的活弄没，比「几个字节变了、但说清楚了」更糟。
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
                    meta_.log.push_back("[WARN] motion_edit.carrier: the carrier self-check cannot run to the end (re-encoding failed:" +
                                        reproduction.error +
                                        ") => whether this motion reproduces byte for byte has NO VERDICT (the write-back says so too)");
                } else if (reproduction.matches_source) {
                    meta_.log.push_back("[INFO] " + carrier_identical_text(carrier_));
                } else {
                    meta_.log.push_back("[WARN] " + carrier_not_reproducible_text(carrier_));
                    meta_.log.push_back("[WARN] timeline: this verdict from loading stays in the session (carrier);"
                                        " the write-back path says it again verbatim - the GUI does NOT refuse to save: destroying what the user"
                                        " just did is worse than a few bytes changing while saying so clearly (the CLI motion_set_key does"
                                        " refuse on the same file, that is a deliberate difference; the naming on the GUI side is produced by "
                                        "carrier_not_reproducible_text() in src/session/edit_seam.h)");
                }
            } else {
                carrier_.unchecked_reason =
                    "the original bytes of the source motion cannot be read (" + read_error +
                    ") => the reproducibility of the carrier has NO VERDICT (it is not passed)";
                meta_.log.push_back("[WARN] motion_edit.carrier: " + carrier_.unchecked_reason);
            }
        }
        if (scene_.camera_keyframes.empty()) {
            meta_.log.push_back("[INFO] timeline: this motion has NOT ONE camera key => the session camera = "
                                "viewport_default_camera(frame) (source=vmd-key-defaults). This is not "
                                " a default camera that was read, it is no camera that was read (the same accounting as in the viewport work).");
        }
    } else if (request.project_load_path.empty()) {
        carrier_.unchecked_reason = "this session has no motion file (no --motion, and it was not loaded from a project file)"
                                    "=> the carrier self-check has NO VERDICT (it is not passed)";
        meta_.log.push_back("[INFO] timeline: " + carrier_.unchecked_reason);
    }
    for (const SceneWarning &warning : scene_.models[0].warnings) {
        meta_.log.push_back("[WARN] " + warning.code + ": " + warning.message);
    }

    const bool have_motion_record = !request.motion_path.empty() || !request.project_load_path.empty();
    const long long end_frame =
        request_.end_frame >= 0
            ? request_.end_frame
            : (have_motion_record
                   ? std::max<long long>(motion_frames, static_cast<long long>(request_.start_frame))
                   : static_cast<long long>(request_.start_frame));
    if (end_frame < request_.start_frame) {
        return fail("--end (" + std::to_string(end_frame) + ") is earlier than --start (" +
                    std::to_string(request_.start_frame) + ")");
    }
    meta_.end_frame = static_cast<int>(end_frame);
    meta_.start_frame = static_cast<int>(request_.start_frame);
    meta_.model_name = scene_.models[0].name;
    scene_.timeline.start = static_cast<FrameIndex>(request_.start_frame);
    scene_.timeline.end = static_cast<FrameIndex>(end_frame);
    scene_.timeline.fps = kTimelineFPS;
    // 装载工程文件之后末帧按「从键重算」处理：文件里的 end / end_live 只是装载记录，拿记录覆盖活值就等于让文件决定时间轴的长度。
    if (!request.project_load_path.empty()) {
        const FrameIndex live = true_max_key_frame();
        const FrameIndex record = static_cast<FrameIndex>(end_frame);
        scene_.models[0].motion.max_frame = live;
        scene_.timeline.end = live;
        meta_.log.push_back("[INFO] timeline: project file loaded: the end frame is a DERIVED quantity - the live value recomputed from the keys = " +
                            std::to_string(live) + "; the load record in the file end=" + std::to_string(record) +
                            " / end_live=" + std::to_string(project_.end_live) +
                            " (the two records are diagnostics only and must NOT overwrite the live value - two values side by side)");
    }

    meta_.log.push_back("[INFO] timeline: model '" + scene_.models[0].name + "' (" +
                        std::to_string(scene_.models[0].skeleton.bones.size()) + " bones, " +
                        std::to_string(scene_.models[0].vertices.size()) + " vertices) x 1 instance, "
                        "frames " + std::to_string(request_.start_frame) + ".." + std::to_string(end_frame) +
                        " (" + std::to_string(end_frame - request_.start_frame + 1) +
                        " frames), skin=SkeletonEvaluator::skin (read " +
                        std::to_string(load_stats.total_ms()) + " ms)");

    std::string profile_label = request_.profile;
    // 这一次模拟的世界输入（dt 的唯一来源）：profile 说的 frame_rate 与子步数 N 算出一个 step_seconds，
    // 求值器与记账（meta_.step_seconds）都从它拿 —— 谁都不许再自己算一遍 1/(30*N)。
    // N 没点名（request_.substeps <= 0）时取 **profile 自己的默认**：同一个具名 profile 在所有入口给出
    // 同一个离散化（profiles/stable.json 的 notes 自己写着换了 N 就不要指望逐帧一致），所以这里没有
    // 「GUI 的 2」这种常量。
    const int requested_substeps = request_.substeps;
    ResolvedPhysicsInputs inputs = resolve_physics_inputs_without_physics(
        requested_substeps > 0 ? requested_substeps : kSubstepsWithoutPhysics);
    if (request_.profile != "none") {
        PhysicsProfileLoad loaded = resolve_physics_profile(request_.profile);
        for (const std::string &line : loaded.log) meta_.log.push_back(line);
        if (!loaded.ok()) {
            std::string joined;
            for (const std::string &line : loaded.errors) {
                meta_.log.push_back("[FAIL] " + line);
                if (!joined.empty()) joined += " | ";
                joined += line;
            }
            return fail("the physics profile '" + request_.profile + "' cannot be used:" + joined);
        }
        const int substeps = requested_substeps > 0 ? requested_substeps : loaded.profile.substeps;
        if (!loaded.profile.allows_substeps(substeps)) {
            return fail("--substeps " + std::to_string(substeps) +
                        " is not allowed by the profile '" + loaded.profile.name + "' (allowed " +
                        loaded.profile.allowed_substeps_text() +
                        "): the substep count is part of the physical discretisation, and a value outside the allowed set of the"
                        " profile makes the result incomparable with anything recorded");
        }
        profile_label = loaded.profile.name;
        meta_.profile = loaded.profile.name;
        meta_.profile_origin = loaded.profile.origin_name();

        // **身份**（T05）：解析到的路径（内置默认没有路径 ⇒ 交本次请求的那个拼写）+ 那一份的来源摘要。
        // 只交名字就等于让导出**按名字重新解析一次** —— 同名的另一份文件会让"窗口里看见的"与"导出的"
        // 变成两个世界（实测：窗口用路径给的那一份，导出却按名字解析到另一份同名文件）。
        meta_.profile_handover = loaded.profile.is_named_file() ? loaded.profile.source_path : request_.profile;
        std::string profile_sha_error;
        meta_.profile_sha256 = profile_source_sha256(loaded.profile, &profile_sha_error);
        if (meta_.profile_sha256.empty()) {
            return fail("the physics profile '" + request_.profile + "': the source digest of it cannot be computed (" + profile_sha_error +
                        "): without a digest there is no identity and the export would degrade into resolving by name once again - refused, no session is created.");
        }
        // **有效重力**（T07）：重力是一件**世界输入**，由 ResolvedPhysicsInputs 持有。工程文件里那一格
        // 就是用户输入（装载过工程就听它的）；没有工程时才由 profile 提供默认值。
        // 为什么"工程优先"：那一格今天被求值覆写成"最后一次 profile 的重力"，于是它既不可信也不可编辑；
        // 只有让有效值真的从它来，它才是一个用户输入而不是一条没人读的记录。
        const Vec3 *gravity_override = from_project() ? &scene_.physics.gravity : nullptr;
        inputs = resolve_physics_inputs(loaded.profile, substeps, gravity_override);
        meta_.gravity = inputs.gravity;
        // 世界只认交给步进器的那一份 profile（步进器不碰 Scene），所以有效重力放进这份副本里。
        PhysicsProfile world_profile = loaded.profile;
        world_profile.gravity = inputs.gravity;
        if (!from_project()) {
            // 没有工程：把 profile 提供的默认值记进**工程状态**，因为存盘写的必须是"真的用过"的那一个
            // （有工程时这里什么都不做 —— 装载进来的那一格不许被求值改掉）。
            scene_.physics.gravity = inputs.gravity;
        }
        //   世界只认交给它的这一份 profile（重力与身份都在里面）。**世界从哪开始不交给它** ——
        //   那一条判定住在策略里（world_policy_），由策略读步进器交出来的读数判完再显式请求重建。
        world_profile_ = world_profile;
        owned_stepper_ = make_bullet_physics_stepper(world_profile);
        // 装载时就把"这一次建世界带的种子暂态"说一次：世界是在**第一次要点名读**的时候才建起来的
        //（那一次也走策略那条路、会再说一次），但这两处说的是同一个答案（seed_preroll_for），
        // 所以步进器手里的那两段从会话存在的那一刻起就是对的。
        apply_seed_preroll();

        meta_.substeps = inputs.substeps;
        meta_.step_seconds = inputs.step_seconds;
        meta_.log.push_back("[INFO] timeline: physics: profile '" + loaded.profile.name + "' (" +
                            loaded.profile.origin_name() + "), " + std::to_string(substeps) +
                            " substep(s), step_seconds=" +
                            reading_text(inputs.step_seconds) +
                            ", gravity=" + reading_text(inputs.gravity.x) + "/" + reading_text(inputs.gravity.y) +
                            "/" + reading_text(inputs.gravity.z) + " (" + inputs.gravity_source + ")" +
                            " -> physics really advances and the write-back lands on the pose channels (every visible frame, the start frame included, advances N substeps)");
    } else {
        meta_.profile = "none";
        meta_.profile_origin = "null-stepper";
        meta_.substeps = inputs.substeps;
        meta_.step_seconds = inputs.step_seconds;
        meta_.log.push_back("[INFO] timeline: physics: profile 'none' -> an empty stepper (pure FK/IK),"
                            " physics-driven bones stay at the animated pose (the evaluator emits eval.physics_not_advanced)");
    }
    // 会话记的是**这一次运行的有效 N**：调用方那个 0（「没点名」）不许流进工程文件 —— 写出去的是真的那个数。
    request_.substeps = inputs.substeps;
    meta_.physics_advanced = owned_stepper_ != nullptr;

    evaluator_ =
        std::make_unique<SkeletonEvaluator>(owned_stepper_.get(), inputs.substeps, profile_label, inputs.step_seconds);
    // 起始帧显式钉住：擦洗可以从任何帧开始，不能靠「第一帧就是起始帧」的隐式推断。
    evaluator_->set_start_frame(static_cast<FrameIndex>(request_.start_frame));

    meta_.log.push_back("[INFO] timeline: time base: fps=" + std::to_string(kTimelineFPS) +
                        " integer frames; frame number -> time = frame number / " + std::to_string(kTimelineFPS) +
                        " (an exact rational, never a floating point accumulation); the real-time preview's"
                        " beat clock keeps a schedule on whole nanoseconds and hands the timer the remaining"
                        " milliseconds of it (the nominal beat period itself is never rounded)");
    if (request.time_base == kTimeBaseFloat) {
        meta_.log.push_back("[WARN] timeline: $MMDM_TIMELINE_TIME_BASE=float-fps is injected: frame number -> time became"
        " a FLOATING POINT ACCUMULATION of += 1/fps per frame (it drifts). This is a TEST INJECTION"
        " (counter-proof of the timeline: the time base must go red), not a normal path.");
    }
    //   世界输入注入缝（判据的开关）：只在 $MMDM_TIMELINE_INJECT_WORLD_INPUT 点名了时才装上，
    //   而且帧号必须在活范围里（一个到不了的帧不许看起来像一次干净地跑完）。
    if (const char *inject_input = std::getenv("MMDM_TIMELINE_INJECT_WORLD_INPUT");
        inject_input != nullptr && std::strcmp(inject_input, "") != 0) {
        inject_world_input_mode_ = inject_input;
        if (inject_world_input_mode_ != "none" && inject_world_input_mode_ != "gravity" &&
            inject_world_input_mode_ != "profile-identity") {
            return fail("$MMDM_TIMELINE_INJECT_WORLD_INPUT='" + inject_world_input_mode_ +
                        "' is not recognised: only 'none' / 'gravity' / 'profile-identity' are (a mistyped value "
                        "must not be silently ignored)");
        }
        const char *inject_frame = std::getenv("MMDM_TIMELINE_INJECT_WORLD_INPUT_FRAME");
        char *parsed_end = nullptr;
        const long parsed = std::strtol(inject_frame == nullptr ? "" : inject_frame, &parsed_end, 10);
        if (inject_frame == nullptr || *inject_frame == '\0' || parsed_end == nullptr || *parsed_end != '\0' ||
            parsed < 0) {
            return fail("$MMDM_TIMELINE_INJECT_WORLD_INPUT needs $MMDM_TIMELINE_INJECT_WORLD_INPUT_FRAME to be a "
                        "non-negative frame number (an injection that names no frame must not look like a clean run)");
        }
        inject_world_input_frame_ = static_cast<FrameIndex>(parsed);
        if (inject_world_input_frame_ < request_.start_frame || inject_world_input_frame_ > end_frame) {
            return fail("$MMDM_TIMELINE_INJECT_WORLD_INPUT_FRAME=" + std::to_string(parsed) +
                        " falls outside [start, end] = [" + std::to_string(request_.start_frame) + ", " +
                        std::to_string(end_frame) + "]: the injection would never reach that frame anyway (a typo "
                        "must not be silent)");
        }
        meta_.log.push_back("[WARN] timeline: $MMDM_TIMELINE_INJECT_WORLD_INPUT=" + inject_world_input_mode_ +
                            " will fire at frame " + std::to_string(inject_world_input_frame_) +
                            ". This is a TEST INJECTION (counter-proof of the world-input rebuild judgment), not a "
                            "normal path.");
    }
    if (request.cache_corrupt == "off-by-one") {
        meta_.log.push_back("[WARN] timeline: $MMDM_TIMELINE_CACHE_CORRUPT=off-by-one is injected: the LOOKUP"
        " key of the frame cache is shifted by one (querying frame N uses the key of frame N-1) => a hit returns the data of"
        " the PREVIOUS frame. This is a TEST INJECTION (counter-proof: the cache must go red), not a normal path.");
    } else if (!request.cache_corrupt.empty()) {
        return fail("$MMDM_TIMELINE_CACHE_CORRUPT='" + request.cache_corrupt +
                    "' is not recognised: only 'off-by-one' is (a mistyped value must not be silently ignored)");
    }
    if (request.write_edit_frame >= 0) {
        meta_.log.push_back("[WARN] timeline: $MMDM_TIMELINE_WRITE_EDIT=" +
                            std::to_string(request.write_edit_frame) +
                            " is injected: scrubbing to this frame writes A KEY into the motion (= scrubbing wrote edit data,"
                            " which the ticket forbids in item 5). This is a TEST INJECTION (counter-proof: scrubbing must go red), not a normal path.");
        if (request.write_edit_frame < request_.start_frame || request.write_edit_frame > end_frame) {
            return fail("$MMDM_TIMELINE_WRITE_EDIT=" + std::to_string(request.write_edit_frame) +
                        " falls outside [start, end] = [" + std::to_string(request_.start_frame) + ", " +
                        std::to_string(end_frame) + "]: the injection would never reach that frame anyway (a typo must not be silent)");
        }
    }

    // 测试注入：在「装载完成」这一刻就把活范围真的弄小。为什么放在这里而不是驱动那一步 ——
    // 装载记录 vs 活范围的账（编辑数据摘要、时间轴末帧、帧缓存）必须自洽；在别处偷偷改数据，后面的不变量会把它当成「擦洗写进了编辑数据」。
    if (const char *shrink = std::getenv("MMDM_TIMELINE_SHRINK_LAST_FRAME");
        shrink != nullptr && std::strcmp(shrink, "1") == 0) {
        std::vector<std::string> deleted;
        std::string shrink_problem;
        shrink_last_frame_keys(&deleted, &shrink_problem);
        meta_.log.push_back("[INFO] timeline: after the $MMDM_TIMELINE_SHRINK_LAST_FRAME=1 injection:"
                            " the live range [start, end] = [" + std::to_string(request_.start_frame) + ", " +
                            std::to_string(scene_.timeline.end) + "], " +
                            std::to_string(deleted.size()) + " bone keys deleted" +
                            (shrink_problem.empty() ? "" : ("(named:" + shrink_problem + ")")));
    }
    // 读盘 -> 唯一解析器 -> 与模型对账（骨名 / 骨数 / 末端骨）：任何一步失败都开不了会话 —— 一张对不上模型的图会静默改坏这份动作。
    // 图不进 Scene：依赖方向不允许（core 不能依赖 eval），它也不是编辑数据的一半。
    std::string graph_text;
    std::string graph_label;
    bool have_graph = false;
    if (!request.ik_graph_path.empty()) {
        std::vector<std::uint8_t> graph_bytes;
        std::string read_error;
        if (!nanoem_support::read_binary_file(request.ik_graph_path, graph_bytes, read_error)) {
            return fail("cannot read the constraint graph '" + request.ik_graph_path + "':" + read_error);
        }
        graph_text.assign(graph_bytes.begin(), graph_bytes.end());
        graph_label = "'" + request.ik_graph_path + "'";
        ik_graph_source_ = request.ik_graph_path;
        have_graph = true;
    } else if (!request.project_load_path.empty() && project_.graph.present) {
        // 图进工程文件当不透明 blob：这里只把那份字节交给唯一的解析器，本函数不解析内容；对不上模型 ⇒ 点名拒绝。
        graph_text = project_.graph.bytes;
        ik_graph_source_ = project_.graph.source;
        graph_label = "the opaque blob in the project file (carrier " + std::string(project_blob_carrier(graph_text)) +
                      ", source=" + (project_.graph.source.empty() ? std::string("<none>")
                                                                   : project_.graph.source) + ")";
        have_graph = true;
    }
    if (have_graph) {
        std::string graph_error;
        if (!set_ik_graph_text(graph_text, &graph_error)) {
            return fail("the constraint graph " + graph_label + " cannot be used:" + graph_error);
        }
        meta_.ik_graph_text_bytes = ik_graph_text().size();
        meta_.ik_graph_text_sha256 = ik_graph_sha256();
        meta_.log.push_back("[INFO] timeline: constraint graph " + graph_label + " loaded:" +
                            std::to_string(ik_graph_.constraints.size()) + " constraints / " +
                            std::to_string(ik_graph_.takeover.size()) + " takeover frames, text " +
                            std::to_string(meta_.ik_graph_text_bytes) + " bytes sha256=" +
                            meta_.ik_graph_text_sha256 +
                            " (held by the session; the only serialiser is ik_constraint_graph_to_text/from_text - at load time"
                            " it is rewritten byte for byte with it, read and write are stable)");
    }
    meta_.edit_graph = edit_graph_slot();
    //   装载**不算**内容摘要：那 11 MB 的账只有在有人点名要那 64 位时才付（dump / 探针那一族自己求）。
    meta_.ok = true;
    log_ = meta_.log;
    return true;
}

//
// 谁在赢只有 view_camera_at() 一处：没导航过 ⇒ 会话相机（轨道 -> 取样），导航过 ⇒ 编辑器相机（editor_camera_ 是状态，不是第二台相机）。
// 装配与拾取都调它 ⇒ 画出来的画面与点下去的射线用同一台相机在结构上成立。
//
SessionCamera TimelineSession::camera_at(FrameIndex frame) const {
    return view_camera_at(scene_.camera_keyframes, camera_source_, frame, editor_camera_);
}

std::string TimelineSession::camera_matrix_sha256(FrameIndex frame, float aspect) const {
    const SessionCamera camera = camera_at(frame);
    const CameraViewProjection matrices = camera_view_projection(camera.camera, aspect);
    if (camera_digest_valid_ && camera_digest_aspect_ == aspect &&
        std::memcmp(&camera_digest_matrices_, &matrices, sizeof(matrices)) == 0) {
        return camera_digest_value_;
    }
    camera_digest_valid_ = true;
    camera_digest_aspect_ = aspect;
    camera_digest_matrices_ = matrices;
    camera_digest_value_ = session_camera_matrix_sha256(camera.camera, aspect);
    return camera_digest_value_;
}

long long TimelineSession::world_steps() const {
    return owned_stepper_ != nullptr ? owned_stepper_->readings().steps : 0;
}

int TimelineSession::cache_key(FrameIndex frame) const { return static_cast<int>(frame); }

// 注入 off-by-one 时用帧号 - 1 的键 ⇒ 往前的每一次擦洗都会命中前一帧，缓存不再是加速器。
int TimelineSession::cache_lookup_key(FrameIndex frame) const {
    if (request_.cache_corrupt == "off-by-one") return static_cast<int>(frame) - 1;
    return static_cast<int>(frame);
}

// 测试注入（判据的开关，不是产品行为）：在点名的帧上换一处世界输入，让「世界输入水印换了必须
// 重建」这条判定在导出预览这条路上真的可达。生产路径上换一处世界输入 = 换一次会话，所以它不可达 ——
// 没有这条缝，那条判定只有文字判据、没有会红的反证。
//
// 只认点名的那几个名字：不认识的取值一律按没设处理（不许悄悄改变世界的组成）。
void TimelineSession::apply_world_input_injection(FrameIndex frame) {
    if (inject_world_input_frame_ < 0 || frame != inject_world_input_frame_) return;
    if (injected_world_input_) return;
    injected_world_input_ = true;
    if (inject_world_input_mode_ == "none") return;
    PhysicsWorldInputSwap swap;
    if (inject_world_input_mode_ == "gravity") {
        swap.has_gravity = true;
        swap.gravity = world_profile_.gravity;
        swap.gravity.y += 20.0f;
        world_profile_.gravity = swap.gravity;
    } else if (inject_world_input_mode_ == "profile-identity") {
        swap.has_profile_identity = true;
        swap.profile_identity = world_profile_.name + "+injected";
        world_profile_.name = swap.profile_identity;
    } else {
        return;
    }
    owned_stepper_->inject_world_inputs(swap);
    log_.push_back("[WARN] timeline: $MMDM_TIMELINE_INJECT_WORLD_INPUT=" + inject_world_input_mode_ +
                   " is injected at frame " + std::to_string(frame) +
                   ": ONE world input of this session is deliberately changed, so the export policy must see a"
                   " different world-input watermark and rebuild the world. This is a TEST INJECTION"
                   " (counter-proof of the world-input rebuild judgment), not a normal path.");
}

// 世界种子的暂态（预滚两段）：世界的起点那**一个**答案在这里变成两段长度。为什么只有这一处：
// 「导出那份从起始帧的姿态起、跑完预滚」与「实时那份不带暂态」是这两份预览的定义，而定义只有一处；
// 交给物理层的只有两段长度，所以 physics/ 与 core/ 里一个模式名都不需要出现。
//
// 它**不进**世界输入水印（physics/physics_inputs.h 里写了为什么）：那两段是"这一份 profile 说世界该
// 怎么种"的属性，而"这一次建法带不带暂态"是每条策略的建法常数。混进水印会让"切到导出再切回实时"
// 之后的第一次点名读看见"输入换了"而重建世界 —— 那正好打红"切回实时接着那份世界继续走"。
SeedPreroll seed_preroll_for(WorldStartPoint start, const PhysicsProfile &profile) {
    SeedPreroll seed;
    if (start == WorldStartPoint::StartFrame) {
        seed.blend_steps = profile.preroll.blend_steps;
        seed.hold_steps = profile.preroll.hold_steps;
    }
    return seed;
}

// 把这一次的种子暂态交给步进器（0/0 = 不带）。没有步进器（profile none）时没有世界可建，什么都不用说。
void TimelineSession::apply_seed_preroll() {
    if (owned_stepper_ == nullptr) return;
    const SeedPreroll seed = seed_preroll_for(world_policy_.start(), world_profile_);
    owned_stepper_->set_seed_preroll(seed.blend_steps, seed.hold_steps);
}

std::uint64_t TimelineSession::wanted_world_inputs_digest() const {
    // 没有物理世界（profile none）时没有水印可比：空步进器的读数里那一格恒为 0，这里也答 0 ——
    // 两把尺子都不存在时不许造一个"看起来比过了"的数出来。
    if (owned_stepper_ == nullptr) return 0;
    return physics_world_digest(resolve_physics_inputs(world_profile_, request_.substeps), scene_);
}

WorldRebuildReason TimelineSession::advance_world_policy(FrameIndex seed_frame) {
    if (owned_stepper_ == nullptr) return WorldRebuildReason::None;
    apply_world_input_injection(seed_frame);
    // 先说明"这一次建世界带不带种子的暂态"，再让策略判要不要建：步进器在下一次 begin_frame 里
    // 用到的就是刚刚交下来的那两段（第一条帧上世界还不存在时建起来的那一次也一样）。
    apply_seed_preroll();
    const WorldRebuildReason reason =
        world_policy_.apply(*owned_stepper_, scene_, seed_frame, wanted_world_inputs_digest());
    // 那条缝上流过的请求数（读数用）：apply() 真的请求了才 +1（None = 没有请求，什么都没流过去）。
    if (reason != WorldRebuildReason::None) rebuild_requests_++;
    return reason;
}

//   切换这一格落到**世界**那一侧。两件事分开写，因为它们对世界做的是两件不同的事：
//
//   * 切到导出（世界的起点 = 起始帧）：世界作废（world_frame_ = -1），然后走 seek_world 那条**既有**
//     的重放路 —— 那是"从起始帧连续跑到目标帧"的唯一实现。重建本身不是在这里判的：重放的第一帧上，
//     导出策略照它那三条判定看见"帧号倒回去了"（旧世界还在那一帧上，而这一趟从起始帧开始），于是
//     自己显式请求重建。谁要是把那个判定抄到这里，同一条缝就有两处答案。
//   * 切回实时（世界的起点 = 当前状态）：**什么都不做** —— 世界带着它此刻的状态继续走。切回来不是
//     重建、也不是回退；那正是这条路要留住的东西。
//
//   两样**记账**跟着换：帧缓存的那些答案与"每一帧最后一次看到的摘要"，它们的前提都是"这一帧的字节
//   只由帧号决定"（只有导出那份成立）。换过世界那一份之后，同一个帧号给出另一份字节是**正当的**，
//   留着旧账会把正当的读数判成故障（frame_mismatch）或交回上一份世界的字节。
PreviewSwitchReadings TimelineSession::switch_preview(WorldStartPoint point) {
    PreviewSwitchReadings readings;
    readings.to = world_start_point_text(point);
    readings.from = world_start_point_text(world_policy_.start());
    if (evaluator_ == nullptr) {
        readings.problem = "[FAIL] timeline: there is no session to switch the preview of (open it first)";
        return readings;
    }
    const FrameIndex frame =
        static_cast<FrameIndex>(display_frame_ >= 0 ? display_frame_ : request_.start_frame);
    if (!frame_in_live_range(frame)) {
        readings.problem = out_of_range_text(frame);
        return readings;
    }
    readings.frame = frame;
    readings.has_world = owned_stepper_ != nullptr;
    readings.world_existed_before = world_frame_ >= 0;
    readings.world_frame_before = world_frame_;
    readings.evaluations_before = evaluations_;
    readings.rewinds_before = rewinds_;
    const long long requests_before = rebuild_requests_;
    if (owned_stepper_ != nullptr) readings.steps_before = owned_stepper_->readings().steps;

    // 答案换成新的那一个：这一行之后 world_starts_over() 说的就是新答案（回溯那一支、编辑之后那一支
    // 与帧缓存的取舍问的都是它）。
    world_policy_ = ExportWorldPolicy(point);
    meta_.world_start = world_start_point_text(point);
    // 换了世界那一份 ⇒ "每一帧最后一次看到的字节"那份记账不再属于这一份（它的前提是帧号决定字节）。
    frames_.clear();

    if (point == WorldStartPoint::StartFrame) {
        // 按帧号作答的那些答案属于**上一份**世界：清掉它们，然后走重放那条路（重建由策略请求）。
        cache_.clear();
        world_frame_ = -1;
        world_results_stale_ = false;
        const TimelineFrameSample &sample = go_to(frame);
        if (!last_error_.empty()) {
            readings.problem = last_error_;
            return readings;
        }
        readings.replayed = true;
        readings.replay_from = static_cast<FrameIndex>(request_.start_frame);
        readings.replay_to = frame;
        readings.rebuild_reason = sample.world_rebuild_reason;
    }

    readings.world_frame_after = world_frame_;
    readings.evaluations_after = evaluations_;
    readings.rewinds_after = rewinds_;
    readings.rebuild_requests = rebuild_requests_ - requests_before;
    readings.rebuilt = readings.rebuild_requests > 0;
    if (owned_stepper_ != nullptr) readings.steps_after = owned_stepper_->readings().steps;
    readings.ok = true;
    readings.text =
        std::string(point == WorldStartPoint::StartFrame
                        ? "the world was REBUILT synchronously and ran continuously from the start frame " +
                              std::to_string(request_.start_frame) + " to frame " + std::to_string(frame) +
                              " (the pre-roll is part of that world's seed)"
                        : "the world was KEPT (it carries the state it has: nothing was reseeded, nothing was"
                          " replayed, the world frame did not move)") +
        " | world_rebuilt=" + (readings.rebuilt ? "1" : "0") +
        " rebuild_requests=" + std::to_string(readings.rebuild_requests) +
        " rebuild_reason=" + readings.rebuild_reason +
        " replayed=" + (readings.replayed
                            ? (std::to_string(readings.replay_from) + "->" + std::to_string(readings.replay_to))
                            : std::string("none")) +
        " world_frame=" + std::to_string(readings.world_frame_before) + "->" +
        std::to_string(readings.world_frame_after) +
        " stepper_steps=" + std::to_string(readings.steps_before) + "->" +
        std::to_string(readings.steps_after) +
        " evaluations=" + std::to_string(readings.evaluations_before) + "->" +
        std::to_string(readings.evaluations_after) +
        " rewinds=" + std::to_string(readings.rewinds_before) + "->" +
        std::to_string(readings.rewinds_after) +
        " has_world=" + (readings.has_world ? "1" : "0") +
        " world_start=" + readings.to;
    log_.push_back("[INFO] timeline: preview switch (world start " + readings.from + " -> " + readings.to + "): " +
                   readings.text);
    return readings;
}

//   重置物理：在**游标那一帧**重新播种（丢弃历史）、接着往下走。**不改动作、不改帧号、不进撤销栈**。
//
//   为什么是**游标**那一帧，而不是"世界碰巧停在哪一帧"：会话此刻站在哪一帧才是"当前帧"，而世界可能
//   落在后头（只挪了游标、还没点名要过读 —— 那种时候游标 5、世界 0）。用户按这一下要的是"从我现在看的
//   这一帧重新开始"，所以种子取的是**游标那一帧发布的姿态**：请求记在游标那一帧上，紧接着的那一次求值
//   把那一帧的姿态发布出来，请求就在那一次 begin_frame 里执行 —— 中间那些帧一帧都不跑（不重放 0..F）。
//
//   世界还没站到任何一帧上（world_frame_ < 0，还没建过）时照同一个规矩种：那一下就是"在这一帧把世界
//   建起来"，没有历史可丢，读数里 world_frame=-1->F 如实说出来。没有世界可建（profile none）照旧具名拒绝。
//
//   它是**一条显式重建请求**流过那条缝：这里不判"要不要重建"（那是导出策略的回答），只是有人点名要了
//   这一次。请求在**下一次 begin_frame** 执行（世界的种子是求值器为那一帧发布的姿态，早一步读到的是
//   上一帧留在通道里的那一份）；紧接着那一次求值就把这一帧走完 —— 于是"接着往下走"是这一条命令里
//   真的发生的事，不是一句承诺。
//
//   种子带不带暂态也在这条命令里说一次（apply_seed_preroll）：实时那份**不跑预滚**，所以重置那一趟重建
//   从这一帧的姿态起、一个预滚子步都不跑（步数账落到 N，不是 220+N）。
//
//   这一笔工时算在**实时世界自己那一拍**（Phase::RealTimeWorldAdvance）上，不算在"重放"那一相里：
//   这里没有从起始帧重放任何东西（游标没动、起始帧没参与），记成重放会让读那一相的人以为又重放了一遍。
PhysicsResetReadings TimelineSession::reset_physics() {
    PhysicsResetReadings readings;
    if (evaluator_ == nullptr) {
        readings.problem = "[FAIL] timeline: there is no session to reset the physics of (open it first)";
        return readings;
    }
    if (owned_stepper_ == nullptr) {
        readings.problem = "this session has no physics world at all (profile 'none' -> an empty stepper):"
                           " there is nothing to reseed. Nothing was done.";
        return readings;
    }
    // 在哪一帧重新播种 = **游标那一帧**（会话此刻站着的那一帧）。世界落后时它就是"把世界带到你看着的
    // 这一帧、在这一帧新种下"，而不是在世界碰巧停着的那一帧上种。
    const FrameIndex frame = static_cast<FrameIndex>(display_frame_ >= 0 ? display_frame_ : request_.start_frame);
    if (!frame_in_live_range(frame)) {
        readings.problem = out_of_range_text(frame);
        return readings;
    }
    readings.frame = frame;
    readings.world_frame_before = world_frame_;
    readings.evaluations_before = evaluations_;
    readings.steps_before = owned_stepper_->readings().steps;

    // 这一次建世界**不带种子的暂态**（实时那一份的规矩）：同一个答案 seed_preroll_for，物理层不知道有模式。
    apply_seed_preroll();

    // 那一条请求（显式、带它自己核得过来的事实）：
    const PhysicsWorldReadings before = owned_stepper_->readings();
    PhysicsWorldRebuildNote note;
    note.previous_frame = before.world_frame;                  // 重建之前世界停在哪一帧
    note.previous_inputs_digest = before.built_inputs_digest;   // 旧世界是哪一份输入建起来的
    note.wanted_inputs_digest = wanted_world_inputs_digest();   // 这一次要的是哪一份
    owned_stepper_->request_rebuild(frame, note);
    readings.requests = true;
    rebuild_requests_++;
    readings.rebuild_requests = 1;

    // 这一笔工时与常驻那一拍记在同一相里（都是"实时世界自己的推进"，都不是重放）。
    {
        PhaseTimer timer(Phase::RealTimeWorldAdvance);
        evaluator_->evaluate(scene_, frame);   // 请求在这里执行（种子 = 这一帧发布的姿态），并照常走完这一帧
        evaluations_++;
        // 新世界的那一份结果是另一次求出来的 ⇒ 身份走一格。这一笔里**不算**这一帧的内容摘要：
        // 重新播种本身不是一次"有人要看那 64 位"，谁要谁点名。
        content_sequence_++;
    }
    world_frame_ = static_cast<int>(frame);
    world_results_stale_ = false;
    // 其余帧那份"最后一次看到的字节"属于**被丢掉的那个世界**；
    // 这一帧的这一份由紧接着的点名现算 —— 这里没有人在要它。
    frames_.clear();
    readings.world_frame_after = world_frame_;
    readings.evaluations_after = evaluations_;
    readings.requests_total = rebuild_requests_;
    readings.steps_after = owned_stepper_->readings().steps;
    readings.ok = true;
    readings.text = "the world was DISCARDED and reseeded at frame " + std::to_string(frame) +
                    " (from that frame's own pose - the frame the session stands on, frame number unchanged)" +
                    " and it carried on: this frame's physics was taken on that frame again" +
                    " | reseeded_at=" + std::to_string(frame) +
                    " rebuild_requests=" + std::to_string(readings.rebuild_requests) +
                    " requests_total=" + std::to_string(readings.requests_total) +
                    " world_frame=" + std::to_string(readings.world_frame_before) + "->" +
                    std::to_string(readings.world_frame_after) +
                    " stepper_steps=" + std::to_string(readings.steps_before) + "->" +
                    std::to_string(readings.steps_after) +
                    " evaluations=" + std::to_string(readings.evaluations_before) + "->" +
                    std::to_string(readings.evaluations_after) +
                    " world_start=" + world_start_point_text(world_policy_.start());
    log_.push_back("[INFO] timeline: reset physics: " + readings.text);
    return readings;
}

bool TimelineSession::world_stands_on_the_cursor() const {
    // 四个条件缺一不可：没有物理世界（profile none）就没有东西可以推；没有模型就没有世界；
    // 世界不站在游标那一帧上时接着走的是**另一帧**（那是把世界拖到你没在看的地方，不是常驻）；
    // 而"求值器手里那份还算数"被作废过（一次编辑之后 —— refresh_after_edit 写下的那一格）时也不许推：
    // 常驻那条口子绝不能与那一格打架。它的修法是**点名要一次读**（那一次读按导出策略把世界在同一帧上
    // 重新种下来），而不是让常驻把那一帧悄悄继续走一遍。
    return owned_stepper_ != nullptr && !scene_.models.empty() && world_frame_ >= 0 &&
           world_frame_ == display_frame_ && !world_results_stale_;
}

// 实时预览那一侧的常驻推进：一帧的物理量，走完把这一帧的结果重新算出来。它是"**一次续走**"那一半；
// 「一次点名」那一半由窗口做（这一拍的世界要交给窗口，移交本来就按需、而且有计数可读）。
//
// 为什么步长与 N 直接用 meta_ 里那两个数：它们就是装载时交给求值器与步进器的那一份（resolve_physics_inputs
// 的答案），所以"步长只能是 1/(30*N)"在这一处不是重新算一遍，而是**同一份**；越界的步长仍然由步进器
// 那条既有的守卫（bad-step-seconds）挡下，这里不许另立一条尺子。
//
// 为什么**不**顺手更新 frames_（"这一帧最后一次看到的摘要"）：那要走 digest_frame()，而它记在
// 求值重放那一相里 —— 常驻那一笔的耗时必须有自己的名字，不许被记成重放（那条结论会被这一笔污染）。
// 要画的那批字节由**点名**那一步（窗口的装配）现算并自己记账，两条路各自成立。
bool TimelineSession::continue_the_world_one_beat() {
    if (!world_stands_on_the_cursor()) return false;
    const FrameIndex frame = static_cast<FrameIndex>(world_frame_);
    bool advanced = false;
    {
        PhaseTimer timer(Phase::RealTimeWorldAdvance);
        owned_stepper_->continue_substeps(scene_, meta_.substeps, meta_.step_seconds);
        advanced = owned_stepper_->last_frame_advanced();
        if (advanced) {
            // 世界刚把结果写进姿态通道，而画的人读的是 results()：这一笔把它重新算出来。
            evaluator_->republish_after_physics(scene_, frame);
            //   这一拍走出来的字节就是这一批，身份跟着走一格 —— 不写这一格，窗口那边会读到
            //   "还是刚交过来的那一批"，于是画的是上一拍的几何（那是静默的旧画面，不是省下来的时间）。
            //   这一拍**一个摘要都不算**：帧摘要（0.66 MB / 那几个哈希）已经不在常驻这一拍的产品路径上，
            //   谁要它就自己点名（点名的那条入口付它自己那一份）。
            content_sequence_++;
            // 走到这里"求值器手里那份"本来就是算数的（上面那一格为真才轮到这一拍）：这一句只是把
            // 这一拍走完之后的结论写清楚 —— 手里这份就是这一刻算出来的那一份。
            world_results_stale_ = false;
        }
    }
    return advanced;
}

bool TimelineSession::seek_world(FrameIndex target, TimelineFrameSample *sample) {
    const FrameIndex start = static_cast<FrameIndex>(request_.start_frame);
    const FrameIndex phys_before = static_cast<FrameIndex>(world_frame_);
    const bool backwards = world_frame_ != -1 && target < world_frame_;
    // 世界要不要从头再来：答案只有一处给（open() 判过一次），这里只是问它。
    const bool starts_over = world_starts_over();
    FrameIndex from = start;
    if (world_frame_ == -1) {
        from = start;   // 第一次：世界还没建起来，从**起始帧**开始连续跑
    } else if (target > world_frame_) {
        from = static_cast<FrameIndex>(world_frame_ + 1);
    } else if (target == world_frame_) {
        // 世界已经停在这一帧，而求值器手里那份是**编辑前**算出来的 ⇒ 重算这一帧（世界不动、不重建）。
        from = target;
    } else if (starts_over) {
        // 往回擦是「重建 + 连续跑到该帧」：求值器把帧号倒回去之后，物理步进器的 begin_frame 会自己 reset_world() + build()（world-rewound）—— 用它，不绕开它。
        // 不许只算这一帧、也不许把世界留在后头。
        from = start;
        log_.push_back("[INFO] timeline: scrubbing backwards (the world is at " + std::to_string(world_frame_) +
                            " frames, the target " + std::to_string(target) + "): the physics world is REBUILT from the start frame (" +
                            std::to_string(start) + ") and runs continuously to the target frame");
    } else {
        // 实时预览：世界带着此刻的状态继续走，往回擦也不重置它 —— 只算目标这一帧（一次求值）。
        // 不记回溯、也不重建：这一段的历史正是这条路要留住的东西。
        from = target;
    }
    if (world_frame_ == target && !world_results_stale_) {
        if (sample != nullptr) {
            sample->phys_world_frame = phys_before;
            sample->world_frame_after = static_cast<FrameIndex>(world_frame_);
        }
        return true;
    }
    {
        // 计时只盖住**真的跑起来**的那一段：世界已经停在目标帧时上面就返回了，那种一次求值都没有的
        // 调用不该记成一次重放。
        PhaseTimer timer(Phase::EvaluationReplay);
        for (FrameIndex frame = from; frame <= target; frame++) {
            // 策略先判再请求：步进器不自己判"要不要重建"，三条判定都在 world_policy_ 里。
            // 判据用的是步进器交出来的读数，请求走 request_rebuild（显式、带理由）。
            const WorldRebuildReason rebuilt = advance_world_policy(frame);
            if (rebuilt != WorldRebuildReason::None) {
                rewinds_++;
                log_.push_back("[INFO] timeline: the physics world was rebuilt at frame " +
                               std::to_string(frame) + " (" + world_rebuild_reason_text(rebuilt) + ")");
                if (sample != nullptr) sample->world_rebuild_reason = world_rebuild_reason_text(rebuilt);
            }
            evaluator_->evaluate(scene_, frame);
            evaluations_++;
        }
    }
    // 求值器手里那份结果换了 ⇒ 身份也换一格（这一批字节已经不是上一批了）。
    content_sequence_++;
    const bool was_backwards = backwards;
    world_frame_ = target;
    // 手里那份结果现在真的是这一帧算出来的了。
    world_results_stale_ = false;
    // 世界重建了没有，只看报告里的**标志**：拿英文散文做子串匹配会把「改一句话」变成「改结论」。
    // 「往回擦了却没重建」只在世界的起点是起始帧时才是故障：实时预览里往回擦**本来就不重建**，
    // 那时世界继续带着上一段的历史走正是这条路的意义 —— 对那条路发这条警告就是把正常当故障。
    if (was_backwards && starts_over && owned_stepper_ != nullptr) {
        if (!owned_stepper_->report().world_rewound) {
            note_warning("timeline.rewind_not_reported",
                         "scrubbed back to frame " + std::to_string(target) + ", but the physics stepper did NOT report "
                         "world-rewound - the world may keep running with the history of the previous segment (the rebuild-from-the-start-frame"
                         " required by ADR-0009 did not happen). The retroactive byte acceptance for the same frame is in the frame_mismatch below.");
        } else if (sample != nullptr) {
            sample->rewound = true;
        }
    }
    if (sample != nullptr) {
        sample->phys_world_frame = phys_before;
        sample->world_frame_after = static_cast<FrameIndex>(world_frame_);
        sample->physics_advanced = owned_stepper_ != nullptr && owned_stepper_->last_frame_advanced();
    }
    return true;
}

bool TimelineSession::ensure_evaluation_at(FrameIndex frame, std::string *problem) {
    go_to(frame);   // 同一条请求路径：越界 / 缓存命中 / 缓存未命中都在它里面
    if (!last_error_.empty()) {
        if (problem != nullptr) *problem = last_error_;
        return false;
    }
    if (world_frame_ == frame) return true;   // 求值器已经真的停在这一帧上（未命中那条路就是这个结局）
    TimelineFrameSample rerun;
    if (!seek_world(frame, &rerun)) {
        if (problem != nullptr) {
            *problem = last_error_.empty()
                           ? ("[FAIL] timeline: recomputing the evaluator to frame " + std::to_string(frame) + " failed")
                           : last_error_;
        }
        return false;
    }
    //   走到这里 = 世界本来不站在这一帧上，而这一条请求把它带过来了（重放）。这一帧的字节现在算得出来，
    //   但**没有人要那 64 位**：装配读的是几何向量、窗口读的是那一批字节本身 —— 所以这里一个哈希都不算。
    //   "帧缓存只是加速器"（缓存里那一份 == 从起始帧连续跑到这一帧的那一份）由**点名的那条读数**守：
    //   dump 的两条路（缓存开 / 缓存关）逐位比，以及它逐请求报的 cache_mismatch（见 go_to）。
    return true;
}

std::string TimelineFrameIdentity::text() const {
    return "frame:" + std::to_string(frame) + "/start:" + std::to_string(start_frame) + "/preview:" +
           preview + "/sequence:" + std::to_string(sequence) + "/edit:" + std::to_string(edit_version) +
           "/bones:" + std::to_string(bones) + "/vertices:" + std::to_string(vertices);
}

TimelineFrameIdentity TimelineSession::frame_identity_cells(FrameIndex frame) const {
    TimelineFrameIdentity identity;
    identity.frame = frame;
    identity.start_frame = request_.start_frame;
    identity.preview = world_start_point_text(world_policy_.start());
    identity.sequence = content_sequence_;
    identity.edit_version = edit_version_;
    for (const ModelInstance &model : scene_.models) {
        identity.bones += model.skeleton.bones.size();
        identity.vertices += model.vertices.size();
    }
    return identity;
}

TimelineFrameDigests TimelineSession::digest_frame() {
    // **不带计时器**：这一笔算在哪一相上由调用方说（重放那两条路把它记在重放那一相里 ——
    // 它是重放必然带来的下一笔，读的人看到的是"跑到这一帧要付多少"；实时预览那一拍把它记在
    // 常驻推进那一相里，因为那一拍没有重放）。每个调用点只套一层计时器。
    TimelineFrameDigests digests;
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
            digests.bone_count++;
        }
        if (!results[i].skinned_positions.empty()) {
            position_hash.update(results[i].skinned_positions.data(),
                                 results[i].skinned_positions.size() * sizeof(Vec3));
            digests.vertex_count += results[i].skinned_positions.size();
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
            // 「写回的位置算不算权威」也是通道内容的一部分：模式 2 的骨位置来自父链，不写进摘要就漏了它
            const unsigned char position = pose.physics_position ? 1u : 0u;
            pose_hash.update(&position, 1);
        }
    }
    digests.bone_sha256 = bone_hash.hex_digest();
    digests.world_sha256 = world_hash.hex_digest();
    digests.local_sha256 = local_hash.hex_digest();
    digests.vertex_sha256 = position_hash.hex_digest();
    digests.normal_sha256 = normal_hash.hex_digest();
    digests.pose_sha256 = pose_hash.hex_digest();
    Sha256 combined;
    const std::string joined = std::string("mmdm.timeline.frame/1\nbone:") + digests.bone_sha256 +
                               "\nworld:" + digests.world_sha256 +
                               "\nlocal:" + digests.local_sha256 +
                               "\nvertex:" + digests.vertex_sha256 +
                               "\nnormal:" + digests.normal_sha256 +
                               "\npose:" + digests.pose_sha256 + "\n";
    combined.update(joined.data(), joined.size());
    digests.digest = combined.hex_digest();
    return digests;
}

void TimelineSession::write_edit_record(FrameIndex frame) {
    // 只有注入会走到这里：正常路径上一次都不会被调用（request_.write_edit_frame < 0）。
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
    // 这一笔是**直接**写进 Scene 的（唯一不走那扇门的地方，只有注入会到这里）⇒ 自己记一笔。
    note_edit_data_may_have_changed();
    edit_records_written_++;
    log_.push_back("[FAIL] timeline: scrubbing to frame " + std::to_string(frame) +
                        " wrote a key into the motion (track '" + track->bone_name + "', now " +
                        std::to_string(track->keyframes.size()) +
                        " keys): this is what the ticket FORBIDS in item 5 (a scrub writes no edit data and does not go on the undo stack).");
}

// 只读：会话**现在**这一帧的状态 —— 一次求值都不做、世界与帧号一个都不动。
// 数据与 go_to 用时同源：帧缓存里那一格（查询键 = cache_lookup_key，注入 off-by-one 时与它一致），
// 没有就问 frames_ 里这一帧的记账（帧缓存关掉时那条路是唯一的来源）。
// 为什么状态查询不能走 go_to：那条路是请求（会重建世界、会推进求值），而且它命中缓存时会把
// 「这一帧推进过没有」这个结论留在默认值上 —— 查询只报事实，不改状态。
TimelineFrameState TimelineSession::frame_state(FrameIndex frame) const {
    TimelineFrameState state;
    state.frame = frame;
    if (request_.frame_cache) {
        const auto cached = cache_.find(cache_lookup_key(frame));
        if (cached != cache_.end()) {
            state.present = true;
            state.frames = cached->second.frames;
            return state;
        }
    }
    const auto seen = frames_.find(frame);
    if (seen != frames_.end()) {
        state.present = true;
        state.frames = seen->second;
    }
    return state;
}

// 越界判据跟的是活范围（Scene::timeline.end），装载记录只作诊断：编辑会让活范围变小，拿记录判会拒绝
// 显示会话自己认为在范围内的帧。挪游标那条路（move_cursor）与求值那条路（go_to）问的是**同一处** ——
// "跳过求值"不许顺手把越界检查也丢掉。
bool TimelineSession::frame_in_live_range(FrameIndex frame) const {
    return frame >= static_cast<FrameIndex>(request_.start_frame) && frame <= scene_.timeline.end;
}

std::string TimelineSession::out_of_range_text(FrameIndex frame) const {
    return "[FAIL] timeline: frame " + std::to_string(frame) + " is not in [start, end] = [" +
           std::to_string(request_.start_frame) + ", " + std::to_string(scene_.timeline.end) +
           "] (the timeline has only this segment; an out-of-range scrub must not be silently clamped. The end here is the LIVE range:"
           " the load record is " + std::to_string(meta_.end_frame) + ", and the two differ after an edit)";
}

//   只挪游标。**不动世界**：不建、不重放、不算这一帧 —— 这一帧的读数谁要谁点名（装配那条路 /
//   要画的窗口 / 属性面板那一步）。所以那条命令的账里"求值重放"那一相一次都不增长，而"世界还停在
//   哪一帧"由 world_frame() 如实报出来（不是把游标那一帧答成就是世界的帧）。
bool TimelineSession::move_cursor(FrameIndex frame) {
    last_error_.clear();
    if (evaluator_ == nullptr) {
        last_error_ = "[FAIL] timeline: a scrub happened before the session was opened";
        return false;
    }
    if (!frame_in_live_range(frame)) {
        last_error_ = out_of_range_text(frame);
        log_.push_back(last_error_);
        return false;
    }
    display_frame_ = frame;
    log_.push_back("[INFO] timeline: frame=" + std::to_string(frame) + " cursor=only world=" +
                   std::to_string(world_frame_) +
                   (world_frame_ == static_cast<int>(frame)
                        ? " (the world is already on this frame)"
                        : " (the world is NOT on this frame: it runs when a read that needs it is named)") +
                   " evaluations=" + std::to_string(evaluations_));
    return true;
}

const TimelineFrameSample &TimelineSession::go_to(FrameIndex frame) {
    scratch_ = TimelineFrameSample{};
    TimelineFrameSample &sample = scratch_;
    sample.frame = frame;
    sample.kind = "scrub";
    //   身份每一次都算得出来（几格数）：读数（面板那一行、探针、提交的帧）靠它。
    sample.identity = frame_identity_cells(frame);
    sample.time = frame_time(frame);
    sample.seconds_text = frame_time_seconds_text(frame, request_.time_base);
    // 会话相机按 (场景相机轨, 这一帧) 现算，不取自帧缓存 ⇒「缓存只是加速器」对它天然成立。
    sample.camera = camera_at(frame);
    //   矩阵摘要那一格**不在这里算**：常驻那一拍每一拍都要走到这里（装配 → go_to），
    //   而它的读者只有**点名要帧字节**的那几处（dump 的逐请求 JSON / 文本报告 / 它自己那行
    //   INFO）—— 它们自己从 sample.camera 与它们自己那个 aspect 现算，值逐位相同。
    sample.camera_matrix_sha256.clear();
    last_error_.clear();
    if (evaluator_ == nullptr) {
        last_error_ = "[FAIL] timeline: a scrub happened before the session was opened";
        sample.cache = "none";
        sample.evaluations = evaluations_;
        return sample;
    }
    if (!frame_in_live_range(frame)) {
        last_error_ = out_of_range_text(frame);
        sample.cache = "out-of-range";
        sample.evaluations = evaluations_;
        log_.push_back(last_error_);
        return sample;
    }

    //   帧缓存的契约是「这一帧的字节只由帧号决定」（= 从起始帧跑过来那一份），世界从当前状态继续时
    //   这条契约不再成立：同一个帧号在两次到达之间可以给出不同的字节。所以那条路上**一次都不问它** ——
    //   命中它就会把世界继续走之后该重算的这一帧换成上一次那份（那是假绿，不是加速）。
    const bool starts_over = world_starts_over();
    const bool cache_in_play = request_.frame_cache && starts_over;
    if (cache_in_play) {
        const int key = cache_lookup_key(frame);
        sample.cache_key_frame = static_cast<FrameIndex>(key);
        const auto found = cache_.find(key);
        if (found != cache_.end()) {
            sample.cache = "hit";
            sample.frames = found->second.frames;
            sample.edit_identity = found->second.edit_identity;
            sample.phys_world_frame = static_cast<FrameIndex>(world_frame_);
            sample.world_frame_after = static_cast<FrameIndex>(world_frame_);
            cache_hits_++;
            //   **具名检查**（点名时跑，不再每帧自证）：缓存交回的是**别的帧**的数据。它比的是两格
            //   记事（请求的帧号 vs 那一格自己记的帧号），一个字节都不算摘要，所以它只在"有人点名要这一帧
            //   的字节"的那条读数上跑（run_timeline 那条 dump），常驻那一拍与普通命令一个都不跑。
            if (named_frame_checks_ && found->second.frame != frame) {
                sample.cache_mismatch = true;
                const std::string text = "[FAIL] timeline: the frame cache handed back the data of ANOTHER frame (requested frame " +
                                         std::to_string(frame) + ", the key it hit " + std::to_string(key) +
                                         " records frame " + std::to_string(found->second.frame) +
                                         "). The cache is only an accelerator: it must return bit for bit the result of running continuously to the requested frame.";
                if (violation_.empty()) violation_ = text;
                log_.push_back(text);
            }
            if (request_.cache_corrupt == "off-by-one") {
                note_warning("timeline.cache_corrupt",
                             "the frame cache has an off-by-one injected (lookup key = frame number - 1): requested frame " + std::to_string(frame) +
                                 ", the key it hit is " + std::to_string(key) + " (it records the data of frame " +
                                 std::to_string(found->second.frame) +
                                 " data) - this is exactly what the cache-returns-the-previous-frame counter-proof must see.");
            }
            log_.push_back("[INFO] timeline: frame=" + std::to_string(frame) + " cache=hit key=" +
                           std::to_string(key) + " (it records the data of frame " + std::to_string(found->second.frame) +
                           " frames) world=" + std::to_string(world_frame_) + " evaluations=" +
                           std::to_string(evaluations_));
            sample.evaluations = evaluations_;
            display_frame_ = frame;
            return sample;
        }
    }

    sample.cache = cache_in_play ? "miss" : "off";
    if (cache_in_play) cache_misses_++;
    const long long evaluations_before_the_seek = evaluations_;
    if (!seek_world(frame, &sample)) {
        sample.evaluations = evaluations_;
        return sample;
    }
    // 这一次请求自己做了几次求值（累计值）：相减就能读「只重算了目标那一帧」这种结论。
    sample.evaluations = evaluations_;
    //   **这一帧的内容摘要在没被点名时不存在**：它只在这一条请求真的把求值器重放到这一帧上时产生
    //   —— 那时手里这份结果就是这一帧的字节，当场哈希它对得上，而且这一笔算在"跑到这一帧要付多少"里
    //   （与重放记在同一相）。没有重放（世界本来就站在这一帧上：常驻那一拍点名要写给窗口的那一批、
    //   一条什么都没改的命令）就**一个字节都不喂给 sha256**，那几格是**缺席**，不是上一次的旧值
    //   —— 旧值是**另一帧**的字节，拿它顶替是最坏的一种假绿。谁要它谁点名。
    const bool recomputed = evaluations_ != evaluations_before_the_seek;
    if (recomputed) {
        PhaseTimer timer(Phase::EvaluationReplay);
        sample.frames = digest_frame();
        // 「这一帧真的推进过 substep 没有」是**这一帧**的事实，跟着摘要一起记账：只读的状态查询照抄它，
        // 而不是自己再请求一遍（请求那条路命中缓存时会把这一格留在默认的 false 上）。
        sample.frames.physics_advanced = owned_stepper_ != nullptr && owned_stepper_->last_frame_advanced();
        //   **具名检查**（点名时跑，不再每帧自证）："回擦到任意帧 == 从起始帧连续跑到该帧"。
        //   它的前提是「帧号决定字节」—— 世界从起始帧跑过来时才成立；世界从当前状态
        //   继续时，同一帧号给出另一份字节正是**它要走的路**，把它当故障就是把正常读数判成红。
        const auto seen = frames_.find(frame);
        if (named_frame_checks_ && starts_over && seen != frames_.end() &&
            seen->second.digest != sample.frames.digest) {
            sample.frame_mismatch = true;
            violation_ = "[FAIL] timeline: after going back to frame " + std::to_string(frame) +
                         " the computed bytes differ from the FIRST time this frame was reached (bone " +
                         seen->second.bone_sha256 + " -> " + sample.frames.bone_sha256 + ", vertex " +
                         seen->second.vertex_sha256 + " -> " + sample.frames.vertex_sha256 +
                         "): the rewind/rebuild did not reproduce the same frame (the"
                         " any-frame-equals-running-from-the-start-frame rule is violated on the spot)";
            log_.push_back(violation_);
        }
        // 这份记账留给**点名**的只读查询（frame_state）：它记的是"这一帧的字节最后一次被算出来时是哪一份"。
        frames_[frame] = sample.frames;
    }

    if (request_.write_edit_frame == frame && !write_edit_done_) {
        write_edit_record(frame);
        write_edit_done_ = true;
        sample.wrote_edit = true;
    }
    sample.edit_identity = frame_identity(frame);

    if (recomputed && cache_in_play) {
        CacheEntry entry;
        entry.frame = frame;
        entry.frames = sample.frames;
        entry.edit_identity = sample.edit_identity;
        cache_[cache_key(frame)] = entry;
    }
    log_.push_back("[INFO] timeline: frame=" + std::to_string(frame) + " cache=" + sample.cache +
                   " key=" + std::to_string(sample.cache_key_frame) + " world=" +
                   std::to_string(sample.phys_world_frame) + "->" + std::to_string(sample.world_frame_after) +
                   " rewound=" + (sample.rewound ? "yes" : "no") + " physics_advanced=" +
                   (sample.physics_advanced ? "yes" : "no") + " bone=" + sample.frames.bone_sha256.substr(0, 16) +
                   " vertex=" + sample.frames.vertex_sha256.substr(0, 16) + " digest=" +
                   sample.frames.digest.substr(0, 16) + " evaluations=" + std::to_string(evaluations_));
    display_frame_ = frame;
    return sample;
}

//
// 真实末帧 = 模型动作全部关键帧（骨/形态/IK）与场景相机轨帧号的最大值；两处共用这一个重算。
// 为什么算进相机轨：相机段与骨段在同一份 VMD 里，少算一半会让「重算之后自检闭嘴」变成假绿；全部为空 ⇒ 0。
FrameIndex TimelineSession::true_max_key_frame() const {
    // 活范围重算要扫全部键；它由编辑收尾那条路触发，与大纲重建记在同一相里。
    PhaseTimer timer(Phase::OutlineAndLiveRange);
    FrameIndex true_max = 0;
    bool any = false;
    const auto note = [&](FrameIndex frame) {
        if (!any || frame > true_max) {
            true_max = frame;
            any = true;
        }
    };
    if (!scene_.models.empty()) {
        for (const BoneTrack &track : scene_.models[0].motion.bone_tracks) {
            for (const BoneKeyframe &key : track.keyframes) note(key.frame);
        }
        for (const MorphTrack &track : scene_.models[0].motion.morph_tracks) {
            for (const MorphKeyframe &key : track.keyframes) note(key.frame);
        }
        for (const IkTrack &track : scene_.models[0].motion.ik_tracks) {
            for (const IkKeyframe &key : track.keyframes) note(key.frame);
        }
    }
    for (const CameraKeyframe &key : scene_.camera_keyframes) note(key.frame);
    return true_max;
}

// 不动 meta_.end_frame：那是「装载时读到多少」的记录，活的范围是 scene_.timeline.end（两者刻意分开，一眼看得出这个会话被编辑过）。
MotionRange TimelineSession::refresh_after_edit() {
    MotionRange range;
    range.max_frame_before = motion_end();
    range.timeline_end_before = scene_.timeline.end;

    Motion camera_motion;
    camera_motion.camera_keyframes = scene_.camera_keyframes;
    const Motion &model_motion = scene_.models.empty() ? camera_motion : scene_.models[0].motion;
    range.stale_before = stale_max_frame_warning(model_motion, camera_motion);

    const FrameIndex true_max = true_max_key_frame();

    range.max_frame_after = true_max;
    range.timeline_end_after = true_max;
    range.changed = (range.max_frame_after != range.max_frame_before ||
                     range.timeline_end_after != range.timeline_end_before);
    if (!scene_.models.empty()) scene_.models[0].motion.max_frame = true_max;
    scene_.timeline.end = true_max;
    // 这两个都是**被摘要的**字段（动作的末帧与时间轴的末帧）：真的换了才作废那份记住的摘要。
    // 换了而不作废 ⇒ 后面每一次读都会答回重算之前的那一份；没换就不作废 ⇒ 同一次编辑里那一次
    // 后面的读不该再算一遍（changed 判的就是这两个值有没有动，所以它不会漏）。
    if (range.changed) note_edit_data_may_have_changed();

    range.cache_entries_dropped = cache_.size();
    cache_.clear();
    frames_.clear();          // 同一帧的"上一次看到的摘要"同理：留着会拿编辑前的字节判 frame_mismatch
    // 动画变了，所以这一帧的字节必须重新得到 —— 但**世界从哪开始**是另一件事：
    //   · 从起始帧跑：世界作废，第 N 帧的世界必须从起始帧连续跑到 N 重新得到；
    //   · 从当前状态继续：世界留在原地（那正是这条路要留住的东西），只把"求值器手里那份还算数"作废。
    // 两条都不许交回编辑前的姿态：只作废世界（第一条）或只作废记忆（第二条）都行，**两样都不做**就会
    // 因为「世界已经停在这一帧」而一次求值都不做，于是拿编辑前的字节当编辑后的（假绿）。
    if (world_starts_over()) {
        world_frame_ = -1;
    } else {
        world_results_stale_ = true;
    }

    range.stale_after = stale_max_frame_warning(model_motion, camera_motion);
    log_.push_back("[INFO] timeline: the motion range recomputed after the edit: max_frame " +
                   std::to_string(range.max_frame_before) + " -> " + std::to_string(range.max_frame_after) +
                   "; timeline end frame " + std::to_string(range.timeline_end_before) + " -> " +
                   std::to_string(range.timeline_end_after) + "; frame cache invalidated " +
                   std::to_string(range.cache_entries_dropped) + " entries"
                   " (max_frame is a derived quantity: this function recomputes it and stores no second true value)" +
                   (range.stale_before.empty() ? "" : "; the naming before the recompute: " + range.stale_before));
    return range;
}

//

namespace {

std::size_t count_unknown_members(const ProjectDocument &doc) {
    std::size_t count = doc.unknown.size() + doc.scene_unknown.size() + doc.viewport.unknown.size() +
                        doc.session.unknown.size() + doc.graph.unknown.size();
    for (const ProjectModel &model : doc.models) count += model.unknown.size();
    return count;
}

}  // namespace

// 只保留装载时那份文档里的三样（引用 / 未知成员 / 图 blob 的 source），其余字段一律现填 —— 编辑之后的动作就在 Scene 里。
void TimelineSession::fill_project_document(const std::string &path, ProjectDocument *doc) const {
    doc->format = kProjectFormat;
    doc->fps = kTimelineFPS;
    doc->start_frame = static_cast<int>(scene_.timeline.start);
    // end_record = 装载记录，end_live = 写盘这一刻的活值；两个都只是记录，谁都不许拿它们覆盖活值。
    doc->end_record = meta_.end_frame;
    doc->end_live = static_cast<int>(scene_.timeline.end);
    doc->scene_camera_keys = scene_.camera_keyframes;
    doc->objects = scene_.objects;
    doc->gravity = scene_.physics.gravity;
    doc->viewport.camera_aspect = request_.camera_aspect;
    doc->viewport.frame = display_frame_ < 0 ? request_.start_frame : display_frame_;
    doc->session.profile = request_.profile;
    doc->session.substeps = request_.substeps;
    doc->session.frame_cache = request_.frame_cache;
    if (has_ik_graph_) {
        doc->graph.present = true;
        doc->graph.format = kProjectIkGraphFormat;
        doc->graph.source = ik_graph_source_;
        doc->graph.bytes = ik_graph_text();   // 唯一序列化器（本类不另写一份）
    } else {
        doc->graph.present = false;
        doc->graph.format.clear();
        doc->graph.source.clear();
        doc->graph.bytes.clear();
    }
    doc->models.resize(1);   // 会话是单实例形状（装载时 >1 条直接拒绝）
    ProjectModel &model = doc->models[0];
    if (model.reference.empty()) {
        model.reference = project_relative_reference(path, request_.model_path);
        model.motion_source = request_.motion_path.empty()
                                  ? std::string()
                                  : project_relative_reference(path, request_.motion_path);
    }
    if (scene_.models.empty()) return;
    model.transform = scene_.models[0].transform;
    // 内嵌的是动作本身（含 file_record / raw_name_field / raw_interpolation 那三份内部表示装不下的字节）⇒ 编辑数据逐位回到过去这件事跨存盘也成立。
    model.motion = scene_.models[0].motion;
}

bool TimelineSession::save_project(const std::string &path, ProjectEvidence *evidence) {
    if (evidence != nullptr) evidence->error.clear();
    ProjectDocument doc = project_;   // 保留：引用 / 未知成员 / blob 的 source
    fill_project_document(path, &doc);
    std::string text;
    std::string error;
    if (!project_write(doc, &text, &error)) {
        if (evidence != nullptr) evidence->error = error;
        log_.push_back(error);
        last_error_ = error;
        return false;
    }
    // 存盘不是可撤销动作：写盘前后 depth / cursor / 栈顶字节逐位不变（这里量下来，判据直接读它们）。
    const std::size_t depth_before = undo_stack_.depth();
    const std::size_t cursor_before = undo_stack_.cursor();
    const std::string top_before = undo_stack_.top_serialized();
    std::string write_error;
    const bool wrote = write_binary_file(path, text.data(), text.size(), &write_error);
    const std::size_t depth_after = undo_stack_.depth();
    const std::size_t cursor_after = undo_stack_.cursor();
    const std::string top_after = undo_stack_.top_serialized();
    if (!wrote) {
        if (evidence != nullptr) evidence->error = write_error;
        log_.push_back(write_error);
        last_error_ = write_error;
        return false;
    }
    if (evidence != nullptr) {
        evidence->saved = true;
        evidence->save_path = path;
        evidence->document_bytes = text.size();
        evidence->document_sha256 = sha256_of_text(text);
        evidence->stack_depth_before = depth_before;
        evidence->stack_depth_after = depth_after;
        evidence->stack_cursor_before = cursor_before;
        evidence->stack_cursor_after = cursor_after;
        evidence->stack_top_bytes_before = top_before.size();
        evidence->stack_top_bytes_after = top_after.size();
        evidence->stack_top_sha256_before = top_before.empty() ? std::string() : sha256_of_text(top_before);
        evidence->stack_top_sha256_after = top_after.empty() ? std::string() : sha256_of_text(top_after);
        evidence->preserved_unknown_members = count_unknown_members(doc);
        evidence->model_reference = doc.models.empty() ? std::string() : doc.models[0].reference;
        evidence->motion_reference = doc.models.empty() ? std::string() : doc.models[0].motion_source;
        evidence->graph_carrier = doc.graph.present ? project_blob_carrier(doc.graph.bytes) : "absent";
        evidence->graph_bytes = doc.graph.bytes.size();
        evidence->graph_source = doc.graph.source;
        evidence->record_end = doc.end_record;
        evidence->live_end = doc.end_live;
    }
    log_.push_back("[INFO] timeline: the project file was written: '" + path + "' " + std::to_string(text.size()) +
                   " bytes sha256=" + sha256_of_text(text) + "; the edit data is EMBEDDED (bone keys " +
                   std::to_string(scene_.models.empty() ? 0 : scene_.models[0].motion.bone_keyframe_count()) +
                   " / morph keys " +
                   std::to_string(scene_.models.empty() ? 0 : scene_.models[0].motion.morph_keyframe_count()) +
                   " / camera keys " + std::to_string(scene_.camera_keyframes.size()) + "); the graph blob " +
                   (doc.graph.present ? (std::to_string(doc.graph.bytes.size()) + " bytes (carrier " +
                                         std::string(project_blob_carrier(doc.graph.bytes)) + ")")
                                      : std::string("absent")) +
                   "; end frame: the load record end=" + std::to_string(doc.end_record) + " the live value end_live=" +
                   std::to_string(doc.end_live) +
                   "; * saving is NOT an undoable action: depth=" + std::to_string(depth_before) + " cursor=" +
                   std::to_string(cursor_before) + " top of stack " + std::to_string(top_before.size()) + " bytes sha256=" +
                   (top_before.empty() ? std::string("<no top of stack>") : sha256_of_text(top_before)) +
                   " - bit-for-bit unchanged before and after the write (the stack does NOT go into the project file) *");
    return true;
}

// 唯一编码器 reproduce_motion（与装载自检、写回缝同一份实现）—— 不是第二份草稿，也不重写编码器。
bool TimelineSession::write_motion_bytes(std::vector<std::uint8_t> *out, std::string *error) {
    if (scene_.models.empty()) {
        if (error != nullptr) *error = "the session has no model instance (no motion to encode)";
        return false;
    }
    Motion camera_motion;
    camera_motion.camera_keyframes = scene_.camera_keyframes;
    const MotionReproduction reproduction =
        reproduce_motion(scene_.models[0], camera_motion, std::vector<std::uint8_t>(),
                         UnkeyedPlacement::Anchored);
    if (!reproduction.ok) {
        if (error != nullptr) *error = "encoding the motion of the session into VMD failed:" + reproduction.error;
        return false;
    }
    for (const std::string &line : reproduction.warnings) log_.push_back("[WARN] vmd: " + line);
    *out = reproduction.bytes;
    return true;
}

ProjectEvidence TimelineSession::project_evidence() const {
    ProjectEvidence out;
    out.loaded = from_project();
    out.load_path = request_.project_load_path;
    out.load_format = project_.format;
    if (!project_.models.empty()) {
        out.model_reference = project_.models[0].reference;
        out.motion_reference = project_.models[0].motion_source;
    }
    out.record_end = project_record_end_;
    out.live_end = static_cast<int>(scene_.timeline.end);
    out.graph_source = ik_graph_source_;
    if (has_ik_graph_) {
        const std::string text = ik_graph_text();
        out.graph_bytes = text.size();
        out.graph_sha256 = ik_graph_sha256();
        out.graph_carrier = project_blob_carrier(text);
    } else {
        out.graph_carrier = "absent";
    }
    out.camera_keys = scene_.camera_keyframes.size();
    if (!scene_.models.empty()) {
        const Motion &motion = scene_.models[0].motion;
        out.bone_keys = motion.bone_keyframe_count();
        out.morph_keys = motion.morph_keyframe_count();
        for (const IkTrack &track : motion.ik_tracks) out.ik_keys += track.keyframes.size();
        for (const BoneTrack &track : motion.bone_tracks) {
            for (const BoneKeyframe &key : track.keyframes) {
                if (!key.raw_name_field.empty()) out.raw_name_fields++;
                if (!key.raw_interpolation.empty()) out.raw_interpolations++;
            }
        }
        for (const MorphTrack &track : motion.morph_tracks) {
            for (const MorphKeyframe &key : track.keyframes) {
                if (!key.raw_name_field.empty()) out.raw_name_fields++;
            }
        }
    }
    out.preserved_unknown_members = count_unknown_members(project_);
    return out;
}

MotionRange TimelineSession::shrink_last_frame_keys(std::vector<std::string> *deleted_bones,
                                                         std::string *problem) {
    if (problem != nullptr) problem->clear();
    if (deleted_bones != nullptr) deleted_bones->clear();
    if (scene_.models.empty()) {
        if (problem != nullptr) *problem = "the session has no model instance (no end frame to delete)";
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
    // 这一串删键是一次编辑行动 ⇒ 一次事务、一次一步撤销；没有这个括弧，每一条 delta 都会落到事务外（那正是「某个入口忘了开事务」的可见面）。
    EditGesture shrink_gesture(undo_stack_, "shrink-last-frame-keys");
    for (const std::string &name : names) {
        EditRequest request;
        request.kind = EditKind::Delete;
        request.frame = static_cast<int>(last);
        request.bone_name = name;
        const EditOutcome outcome = apply_edit_request(*this, request, nullptr, &carrier_);
        if (outcome.ok) {
            removed++;
            edit_records_written_++;
            if (deleted_bones != nullptr) deleted_bones->push_back(name);
        } else {
            refused++;
            if (problem != nullptr && problem->empty()) *problem = outcome.problem;
        }
    }
    const MotionRange range = refresh_after_edit();
    const std::string shrink_log = shrink_line(last, removed, refused, range);
    log_.push_back(shrink_log);
    meta_.log.push_back(shrink_log);
    return range;
}

std::string TimelineSession::shrink_line(FrameIndex last, int removed, int refused,
                                         const MotionRange &range) {
    return "[WARN] timeline: $MMDM_TIMELINE_SHRINK_LAST_FRAME=1 is injected: the keys on the end frame (frame " +
           std::to_string(last) + ") were deleted" + std::to_string(removed) + " bone keys deleted"
           " (through the ONLY write-back seam, apply_edit_request in session/edit_seam.h)" +
           (refused != 0 ? "; another " + std::to_string(refused) + " entries were refused by the operator (named above)" : "") +
           " => the live range timeline_end " + std::to_string(range.timeline_end_before) + " -> " +
           std::to_string(range.timeline_end_after) + "; the LOAD RECORD end_frame=" +
           std::to_string(meta_.end_frame) + " was not touched by a single character (it is the diagnostic one)."
           " This is a TEST INJECTION (counter-proof (ii): make the play still stop by the load record => the case must go red),"
           " not a normal path.";
}

const TimelineFrameSample &TimelineSession::advance() {
    if (display_frame_ < 0) return go_to(static_cast<FrameIndex>(request_.start_frame));
    const FrameIndex next = static_cast<FrameIndex>(display_frame_ + 1);
    // 播放的末帧也用活范围：删掉末帧的键之后装载记录还停在旧值，播放会跑到已经没有键的帧上。
    if (next > scene_.timeline.end) {
        scratch_ = TimelineFrameSample{};
        scratch_.frame = next;
        scratch_.kind = "play";
        scratch_.cache = "none";
        last_error_ = "[FAIL] timeline: play went past the last frame (frame " + std::to_string(next) +
                      " > end=" + std::to_string(scene_.timeline.end) +
                      "): playing to the end MUST PAUSE, it must not continue (nor wrap). The end here is the LIVE range"
                      " (Scene::timeline.end); the load record is " + std::to_string(meta_.end_frame) +
                      ", and the two differ after an edit (the play range follows the live range)";
        log_.push_back(last_error_);
        return scratch_;
    }
    go_to(next);              // 同一条路（go_to），只是记下「这是播放推过来的」
    scratch_.kind = "play";
    return scratch_;
}


TimelineRun run_timeline(const TimelineRequest &request) {
    TimelineSession session;
    std::string error;
    if (!session.open(request, &error)) {
        TimelineRun run = session.meta();
        run.ok = false;
        run.error = error;
        return run;
    }
    //   这一条就是"点名要这些帧的字节"的那条读数 —— 帧缓存那两条具名检查只在它上跑：
    //   （缓存交回另一帧 / 回擦到任意帧必须与从起始帧连续跑到该帧逐位相同）。
    //   常驻那一拍与普通命令不跑它们（它们不是为了自证那两条性质而存在的）。
    session.set_named_frame_checks(true);
    TimelineRun run = session.meta();
    run.log.clear();
    //   这一族（数据路径 dump）**点名**要那两份编辑数据摘要：在这些请求的前后各求一次，经摘要算子。
    //   装载不再顺手算一遍 —— 没被点名时那个值不存在，所以"要基准值"这件事只发生在点名这一族里。
    std::string named_digest_problem;
    if (!named_edit_data_digest(session, &run.edit_before_sha256, &named_digest_problem)) {
        run.ok = false;
        run.error = "[FAIL] timeline: the edit-data digest this dump names before its requests cannot be"
                    " computed: " + named_digest_problem;
        return run;
    }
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
    run.project = session.project_evidence();
    if (run.error.empty() && !request.project_save_path.empty()) {
        session.save_project(request.project_save_path, &run.project);
    }
    if (run.error.empty() && !request.project_motion_out.empty()) {
        std::vector<std::uint8_t> bytes;
        std::string encode_error;
        if (!session.write_motion_bytes(&bytes, &encode_error)) {
            run.project.write_error = encode_error;
            run.error = encode_error;
        } else {
            std::string write_error;
            if (!write_binary_file(request.project_motion_out, bytes.data(), bytes.size(), &write_error)) {
                run.project.write_error = write_error;
                run.error = write_error;
            } else {
                const std::string motion_sha256 = sha256_of_bytes(bytes);
                run.project.motion_out_path = request.project_motion_out;
                run.project.motion_out_bytes = bytes.size();
                run.project.motion_out_sha256 = motion_sha256;
                run.log.push_back("[INFO] timeline: the MOTION of the session was written as VMD: '" +
                                  request.project_motion_out + "' " + std::to_string(bytes.size()) +
                                  " bytes sha256=" + run.project.motion_out_sha256 +
                                  " (the single encoder reproduce_motion, the same implementation as the load self-check and the write-back seam)");
            }
        }
    }
    if (run.error.empty() && !request.project_graph_out.empty()) {
        if (!session.has_ik_graph()) {
            run.project.write_error =
                "this session has NO constraint graph: --project-write-graph has nothing to write (better write nothing than write an empty file"
                " passing itself off as the graph)";
            run.error = run.project.write_error;
        } else {
            const std::string text = session.ik_graph_text();
            std::string write_error;
            if (!write_binary_file(request.project_graph_out, text.data(), text.size(), &write_error)) {
                run.project.write_error = write_error;
                run.error = write_error;
            } else {
                const std::string graph_sha256 = sha256_of_text(text);
                run.project.graph_out_path = request.project_graph_out;
                run.project.graph_out_sha256 = graph_sha256;
                run.log.push_back("[INFO] timeline: the GRAPH of the session was written as .ikgraph: '" +
                                  request.project_graph_out + "' " + std::to_string(text.size()) +
                                  " bytes sha256=" + run.project.graph_out_sha256 +
                                  " (the single serialiser ik_constraint_graph_to_text)");
            }
        }
    }
    for (const std::string &line : session.log()) run.log.push_back(line);
    if (run.error.empty() && !session.violation().empty()) run.error = session.violation();
    run.evaluations = session.evaluations();
    run.world_steps = session.world_steps();
    {
        const SeedPreroll seed = session.seed_preroll();
        run.seed_preroll_blend_steps = seed.blend_steps;
        run.seed_preroll_hold_steps = seed.hold_steps;
    }
    run.cache_hits = session.cache_hits();
    run.cache_misses = session.cache_misses();
    run.rewinds = session.rewinds();
    run.warn_codes = session.warn_codes();
    run.cache_size = session.cache_size();
    run.ik_graph_constraints = session.has_ik_graph() ? session.ik_graph().constraints.size() : 0;
    run.ik_graph_taken_over = session.has_ik_graph() ? session.ik_graph().takeover.size() : 0;
    run.ik_graph_text_sha256 = session.ik_graph_sha256();
    run.ik_graph_text_bytes = session.has_ik_graph() ? session.ik_graph_text().size() : 0;
    std::string after_digest_problem;
    const bool named_the_after_digest =
        named_edit_data_digest(session, &run.edit_after_sha256, &after_digest_problem);
    //   求不出来就是**红并点名**：拿一份空值去跟 before 比会把"求不出来"读成"数据没变"。
    run.edit_unchanged = named_the_after_digest && run.edit_before_sha256 == run.edit_after_sha256;
    if (!named_the_after_digest && run.error.empty()) {
        run.error = "[FAIL] timeline: the edit-data digest this dump names after its requests cannot be"
                    " computed: " + after_digest_problem;
    }
    run.edit_records_before = 0;
    run.edit_records_after = session.edit_records_written();
    run.undo_depth = session.undo_depth();
    run.undo_cursor = session.undo_cursor();
    run.undo_record_calls = session.undo_record_calls();
    run.undo_dangling_deltas = session.undo_dangling_deltas();
    // 栈顶字节现读；空串 = 没有栈顶（depth/cursor 为 0），不是「栈顶是空串」。
    {
        const std::string top = session.undo_top_serialized();
        run.undo_top_bytes = top.size();
        if (!top.empty()) run.undo_top_sha256 = sha256_of_text(top);
    }
    for (const TimelineFrameSample &sample : run.samples) run.frames[sample.frame] = sample.frames;
    run.log.push_back("[INFO] timeline: physics world rewinds=" + std::to_string(run.rewinds) +
                      " evaluations=" + std::to_string(run.evaluations) + " cache hits=" +
                      std::to_string(run.cache_hits) + " misses=" + std::to_string(run.cache_misses) +
                      " size=" + std::to_string(run.cache_size));
    run.log.push_back("[INFO] timeline: edit data (digest named by this dump) after=" + run.edit_after_sha256 +
                      " unchanged=" + (run.edit_unchanged ? "true" : "false") + " edit records +" +
                      std::to_string(run.edit_records_after - run.edit_records_before));
    if (run.edit_unchanged) {
        run.log.push_back("[OK] timeline: the scrub wrote NOT ONE byte of edit data (the digest this dump named before and after the requests covers the model / motion / rest skeleton / vertices / instance"
                          " transforms and is bit-for-bit unchanged, this run has edit records +" +
                          std::to_string(run.edit_records_after - run.edit_records_before) +
                          " entries - under the injection those were written AT LOAD TIME ($MMDM_TIMELINE_SHRINK_LAST_"
                          "FRAME), not by the scrub)");
    } else {
        run.ok = false;
        run.error = "[FAIL] timeline: the scrub WROTE EDIT DATA (edit digest " + run.edit_before_sha256 + " -> " +
                    run.edit_after_sha256 + ", edit records +" +
                    std::to_string(run.edit_records_after - run.edit_records_before) +
                    "): the ticket forbids this in item 5 (a scrub writes no edit data and does not go on the undo stack)";
        run.log.push_back(run.error);
    }
    if (run.ok) run.ok = run.error.empty();
    if (run.ok) {
        for (const TimelineFrameSample &sample : run.samples) {
            if (sample.frame_mismatch) {
                run.ok = false;
                run.error = "[FAIL] timeline: frame " + std::to_string(sample.frame) +
                            " differ after the rewind from the first time it was reached (see the naming above)";
                break;
            }
            if (sample.cache_mismatch) {
                run.ok = false;
                run.error = "[FAIL] timeline: the frame cache handed back the data of another frame (requested frame " +
                            std::to_string(sample.frame) + ", key " +
                            std::to_string(sample.cache_key_frame) + "): the cache is only an accelerator,"
                            " it must return bit for bit the result of running continuously to the requested frame";
                break;
            }
        }
    }
    run.carrier = session.carrier();
    run.live_end_frame = static_cast<int>(session.timeline_end());
    run.live_max_frame = static_cast<int>(session.motion_end());
    return run;
}


namespace {

std::string frames_json(const TimelineFrameDigests &frames) {
    return "{\"bone_sha256\": " + json::quote(frames.bone_sha256) +
           ", \"world_sha256\": " + json::quote(frames.world_sha256) +
           ", \"local_sha256\": " + json::quote(frames.local_sha256) +
           ", \"vertex_sha256\": " + json::quote(frames.vertex_sha256) +
           ", \"normal_sha256\": " + json::quote(frames.normal_sha256) +
           ", \"pose_sha256\": " + json::quote(frames.pose_sha256) +
           ", \"digest\": " + json::quote(frames.digest) +
           ", \"bone_count\": " + json::integer(static_cast<long long>(frames.bone_count)) +
           ", \"vertex_count\": " + json::integer(static_cast<long long>(frames.vertex_count)) + "}";
}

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
    //   这一行就是"点名要它"的那一处：现算（与 sample.camera 里那台相机、这个 aspect 逐位对应）。
    out += ", \"matrix_sha256\": " + json::quote(session_camera_matrix_sha256(camera, aspect));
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
    out += "  \"live_end_frame\": " + json::integer(run.live_end_frame) + ",\n";
    out += "  \"live_max_frame\": " + json::integer(run.live_max_frame) + ",\n";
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
                                                      : std::string());
    out += ", \"unchecked_reason\": " + json::quote(run.carrier.unchecked_reason) + "},\n";
    out += "  \"fps\": " + json::integer(run.fps) + ",\n";
    out += "  \"instances\": 1,\n";
    out += "  \"frame_cache\": " + std::string(run.frame_cache ? "true" : "false") + ",\n";
    out += "  \"cache_corrupt\": " + json::quote(run.cache_corrupt) + ",\n";
    // 世界的起点这一格如实回显两样：**问了什么**（preview = 那次请求的名字）与**答了什么**
    // （world_start = 唯一的判定处给出的答案）。只有后者是结论，前者是输入。
    out += "  \"preview\": " + json::quote(run.preview) + ",\n";
    out += "  \"world_start\": " + json::quote(run.world_start) + ",\n";
    out += "  \"warn_codes\": [";
    for (std::size_t i = 0; i < run.warn_codes.size(); i++) {
        if (i != 0) out += ", ";
        out += json::quote(run.warn_codes[i]);
    }
    out += "],\n";
    out += "  \"time_base\": " + json::quote(run.time_base) + ",\n";
    out += "  \"write_edit\": " + json::quote(run.write_edit) + ",\n";
    out += "  \"camera_track_source\": " + json::quote(run.camera_track_source) + ",\n";
    out += "  \"camera_keyframes\": " + json::integer(static_cast<long long>(run.camera_keyframes)) + ",\n";
    out += "  \"camera_aspect\": " + json::number(run.camera_aspect) + ",\n";
    out += "  \"profile\": " + json::quote(run.profile) + ",\n";
    out += "  \"profile_origin\": " + json::quote(run.profile_origin) + ",\n";
    out += "  \"substeps\": " + json::integer(run.substeps) + ",\n";
    out += "  \"step_seconds\": " + std::string(reading_text(run.step_seconds)) + ",\n";
    out += "  \"physics_advanced\": " + std::string(run.physics_advanced ? "true" : "false") + ",\n";
    // 这一跑的世界走了多少步 + 这一次建世界带的那两段（种子的暂态）：放在一起读，"预滚只属于导出那份"
    // 是一条算术（步数 = 可见帧的 N × 帧数 + 那两段），而不是一句要靠散文推的话。
    out += "  \"world_steps\": " + json::integer(run.world_steps) + ",\n";
    out += "  \"seed_preroll_blend_steps\": " + json::integer(run.seed_preroll_blend_steps) + ",\n";
    out += "  \"seed_preroll_hold_steps\": " + json::integer(run.seed_preroll_hold_steps) + ",\n";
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
    out += "  \"edit_graph\": " + json::quote(run.edit_graph) + ",\n";
    out += "  \"ik_graph_constraints\": " + json::integer(static_cast<long long>(run.ik_graph_constraints)) + ",\n";
    out += "  \"ik_graph_taken_over\": " + json::integer(static_cast<long long>(run.ik_graph_taken_over)) + ",\n";
    out += "  \"ik_graph_text_bytes\": " + json::integer(static_cast<long long>(run.ik_graph_text_bytes)) + ",\n";
    out += "  \"ik_graph_text_sha256\": " + json::quote(run.ik_graph_text_sha256) + ",\n";
    out += "  \"undo_depth\": " + json::integer(static_cast<long long>(run.undo_depth)) + ",\n";
    out += "  \"undo_cursor\": " + json::integer(static_cast<long long>(run.undo_cursor)) + ",\n";
    out += "  \"undo_record_calls\": " + json::integer(run.undo_record_calls) + ",\n";
    out += "  \"undo_dangling_deltas\": " + json::integer(run.undo_dangling_deltas) + ",\n";
    out += "  \"undo_top_bytes\": " + json::integer(static_cast<long long>(run.undo_top_bytes)) + ",\n";
    out += "  \"undo_top_sha256\": " + json::quote(run.undo_top_sha256) + ",\n";
    out += "  \"project\": {";
    out += "\"loaded\": " + std::string(run.project.loaded ? "true" : "false");
    out += ", \"saved\": " + std::string(run.project.saved ? "true" : "false");
    out += ", \"load_path\": " + json::quote(run.project.load_path);
    out += ", \"save_path\": " + json::quote(run.project.save_path);
    out += ", \"load_format\": " + json::quote(run.project.load_format);
    out += ", \"model_reference\": " + json::quote(run.project.model_reference);
    out += ", \"motion_reference\": " + json::quote(run.project.motion_reference);
    out += ", \"record_end\": " + json::integer(run.project.record_end);
    out += ", \"live_end\": " + json::integer(run.project.live_end);
    out += ", \"document_bytes\": " +
           json::integer(static_cast<long long>(run.project.document_bytes));
    out += ", \"document_sha256\": " + json::quote(run.project.document_sha256);
    out += ", \"stack_depth_before\": " +
           json::integer(static_cast<long long>(run.project.stack_depth_before));
    out += ", \"stack_depth_after\": " +
           json::integer(static_cast<long long>(run.project.stack_depth_after));
    out += ", \"stack_cursor_before\": " +
           json::integer(static_cast<long long>(run.project.stack_cursor_before));
    out += ", \"stack_cursor_after\": " +
           json::integer(static_cast<long long>(run.project.stack_cursor_after));
    out += ", \"stack_top_bytes_before\": " +
           json::integer(static_cast<long long>(run.project.stack_top_bytes_before));
    out += ", \"stack_top_bytes_after\": " +
           json::integer(static_cast<long long>(run.project.stack_top_bytes_after));
    out += ", \"stack_top_sha256_before\": " + json::quote(run.project.stack_top_sha256_before);
    out += ", \"stack_top_sha256_after\": " + json::quote(run.project.stack_top_sha256_after);
    out += ", \"preserved_unknown_members\": " +
           json::integer(static_cast<long long>(run.project.preserved_unknown_members));
    out += ", \"graph_bytes\": " + json::integer(static_cast<long long>(run.project.graph_bytes));
    out += ", \"graph_sha256\": " + json::quote(run.project.graph_sha256);
    out += ", \"graph_carrier\": " + json::quote(run.project.graph_carrier);
    out += ", \"graph_source\": " + json::quote(run.project.graph_source);
    out += ", \"bone_keys\": " + json::integer(static_cast<long long>(run.project.bone_keys));
    out += ", \"morph_keys\": " + json::integer(static_cast<long long>(run.project.morph_keys));
    out += ", \"ik_keys\": " + json::integer(static_cast<long long>(run.project.ik_keys));
    out += ", \"camera_keys\": " + json::integer(static_cast<long long>(run.project.camera_keys));
    out += ", \"raw_name_fields\": " +
           json::integer(static_cast<long long>(run.project.raw_name_fields));
    out += ", \"raw_interpolations\": " +
           json::integer(static_cast<long long>(run.project.raw_interpolations));
    out += ", \"motion_out_path\": " + json::quote(run.project.motion_out_path);
    out += ", \"motion_out_bytes\": " +
           json::integer(static_cast<long long>(run.project.motion_out_bytes));
    out += ", \"motion_out_sha256\": " + json::quote(run.project.motion_out_sha256);
    out += ", \"graph_out_path\": " + json::quote(run.project.graph_out_path);
    out += ", \"graph_out_sha256\": " + json::quote(run.project.graph_out_sha256);
    out += ", \"write_error\": " + json::quote(run.project.write_error);
    out += ", \"error\": " + json::quote(run.project.error);
    out += "},\n";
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
        out += ", \"world_rebuild_reason\": " + json::quote(sample.world_rebuild_reason);
        out += ", \"evaluations\": " + json::integer(sample.evaluations);
        out += ", \"physics_advanced\": " + std::string(sample.physics_advanced ? "true" : "false");
        out += ", \"wrote_edit\": " + std::string(sample.wrote_edit ? "true" : "false");
        out += ", \"frame_mismatch\": " + std::string(sample.frame_mismatch ? "true" : "false");
        out += ", \"cache_mismatch\": " + std::string(sample.cache_mismatch ? "true" : "false");
        out += ", \"edit_identity\": " + json::quote(sample.edit_identity);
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
        const CameraViewProjection camera_matrices =
            camera_view_projection(sample.camera.camera, run.camera_aspect);
        //   文本报告这一行也是一个点名要它的读者 ⇒ 现算（与上面那对矩阵同一个相机、同一个 aspect）。
        const std::string camera_digest =
            session_camera_matrix_sha256(sample.camera.camera, run.camera_aspect);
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
               "\n         digest=" + sample.frames.digest +
               "\n         time=" + std::to_string(sample.time.numerator) + "/" +
               std::to_string(sample.time.denominator) + " seconds=" + sample.seconds_text +
               " edit_identity=" + sample.edit_identity +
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
               "\n         camera_matrix_sha256=" + camera_digest +
               "\n         view=[" + matrix_json(camera_matrices.view) + "]" +
               "\n         projection=[" + matrix_json(camera_matrices.projection) + "]\n";
    }
    return out;
}

}  // namespace gui
}  // namespace mmdm
