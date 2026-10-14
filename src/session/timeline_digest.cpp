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


#include "session/timeline_internal.h"

namespace mmdm {
namespace gui {

namespace {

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

}  // namespace gui
}  // namespace mmdm
