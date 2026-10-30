#include "session/timeline.h"

#include "core/env.h"
#include "core/physics_stepper.h"
#include "eval/motion_edit.h"
#include "eval/vmd_draft.h"
#include "session/digest_sources.h"
#include "session/phase_ledger.h"
#include "io/json_writer.h"
#include "io/nanoem_support.h"
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "physics/physics_inputs.h"
#include "physics/physics_profile.h"
#include "physics/physics_stepper_factory.h"
#include "report/manifest.h"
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

// 摘要按字段逐个喂，绝不喂结构体原始字节（会带进填充）：整数大端 8 字节、float 按位模式、字符串/数组带长度前缀。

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
        if (!value.empty())
            hash_.update(value.data(), value.size());
    }
    void bytes(const std::vector<std::uint8_t> &value) {
        size(value.size());
        if (!value.empty())
            hash_.update(value.data(), value.size());
    }
    void u32_stream(const std::vector<std::uint32_t> &value) {
        size(value.size());
        if (!value.empty())
            hash_.update(value.data(), value.size() * sizeof(std::uint32_t));
    }
    void f32_stream(const std::vector<float> &value) {
        size(value.size());
        if (!value.empty())
            hash_.update(value.data(), value.size() * sizeof(float));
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
    digest.bytes(model.source_bytes());
    digest.vec3(model.transform.translation);
    digest.vec4(model.transform.rotation);
    digest_skeleton(digest, model.skeleton());
    digest_vertices(digest, model.vertices());
    digest.u32_stream(model.indices());
    digest.size(model.materials().size());
    for (const Material &material : model.materials()) {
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
    digest.size(model.morphs().size());
    for (const Morph &morph : model.morphs()) {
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
    digest.size(model.rigid_bodies().size());
    for (const RigidBody &body : model.rigid_bodies()) {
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
    digest.size(model.joints().size());
    for (const Joint &joint : model.joints()) {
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
    digest.size(model.soft_bodies().size());
    for (const SoftBody &soft : model.soft_bodies()) {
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

}

constexpr const char *kSceneEditDigestVersion = "mmdm.edit-digest/2";

std::string scene_edit_digest(const Scene &scene) {
    Digest digest;
    digest.text(kSceneEditDigestVersion);
    digest.size(scene.models.size());
    for (const ModelInstance &model : scene.models)
        digest_model(digest, model);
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
constexpr const char *kEditGraphAbsent = "graph=absent";

namespace {

constexpr const char *kEditDigestForgottenEnv = "MMDM_EDIT_DIGEST_FORGOTTEN";

bool the_edit_digest_is_forgotten() {
    const char *text = mmdm::environment(kEditDigestForgottenEnv);
    return text != nullptr && std::strcmp(text, "1") == 0;
}

}

std::string TimelineSession::edit_digest_key() const {
    std::string key = std::to_string(edit_version_) + "/" + std::to_string(scene_.models.size()) + "/" +
                      std::to_string(model_edit_versions_.size());
    for (const long long version : model_edit_versions_)
        key += "/" + std::to_string(version);
    return key;
}

TimelineSession::IkGraphSlot &TimelineSession::slot_at(std::size_t model) {
    if (ik_graphs_.size() <= model)
        ik_graphs_.resize(model + 1);
    return ik_graphs_[model];
}

const TimelineSession::IkGraphSlot &TimelineSession::slot_at(std::size_t model) const {
    static const IkGraphSlot kNoSlot;
    return model < ik_graphs_.size() ? ik_graphs_[model] : kNoSlot;
}

bool TimelineSession::has_ik_graph(std::size_t model) const { return slot_at(model).has; }

const IkConstraintGraph *TimelineSession::ik_graph_of(std::size_t model) const {
    const IkGraphSlot &slot = slot_at(model);
    return slot.has ? &slot.graph : nullptr;
}

const std::string &TimelineSession::ik_graph_source(std::size_t model) const { return slot_at(model).source; }

const std::string &TimelineSession::ik_graph_origin(std::size_t model) const { return slot_at(model).origin; }

std::string TimelineSession::ik_graph_text(std::size_t model) const {
    const IkConstraintGraph *graph = ik_graph_of(model);
    return graph != nullptr ? ik_constraint_graph_to_text(*graph) : std::string();
}

std::string TimelineSession::ik_graph_sha256(std::size_t model) const {
    const std::string text = ik_graph_text(model);
    if (text.empty())
        return std::string();
    Sha256 hash;
    hash.update(reinterpret_cast<const std::uint8_t *>(text.data()), text.size());
    return hash.hex_digest();
}

bool TimelineSession::set_ik_graph_text(std::size_t model, const std::string &text, const std::string &source,
                                        const std::string &origin, std::string *error) {
    const auto fail = [error](const std::string &message) {
        if (error != nullptr)
            *error = message;
        return false;
    };
    IkConstraintGraph graph;
    std::string parse_error;
    if (!ik_constraint_graph_from_text(text, graph, parse_error)) {
        return fail("the constraint graph does not parse (the SINGLE parser says:" + parse_error + ")");
    }
    if (scene_.models.empty())
        return fail(
            "this scene holds no model: the constraint graph must be reconciled against the model that carries the"
            " bone names and the bone count, and there is none here");
    if (model >= scene_.models.size())
        return fail("there is no model " + std::to_string(model) + " in this session: it holds " +
                    std::to_string(scene_.models.size()) +
                    " model instance(s), and a graph is put on the model it names - an out of range index is"
                    " refused instead of being read as model 0");
    std::string match_error;
    if (!ik_constraint_graph_matches_model(graph, scene_.models[model], match_error)) {
        return fail("the constraint graph does not match the model '" + scene_.models[model].name + "' (" +
                    match_error +
                    ") - putting A's graph onto B would silently corrupt B's motion, so loading is refused here");
    }
    IkGraphSlot &slot = slot_at(model);
    slot.graph = std::move(graph);
    slot.has = true;
    slot.source = source;
    slot.origin = origin;
    note_edit_data_may_have_changed(model);
    return true;
}

void TimelineSession::clear_ik_graph(std::size_t model) {
    IkGraphSlot &slot = slot_at(model);
    if (!slot.has && slot.source.empty() && slot.origin == kIkGraphOriginNone)
        return;
    slot.graph = IkConstraintGraph{};
    slot.has = false;
    slot.source.clear();
    slot.origin = kIkGraphOriginNone;
    note_edit_data_may_have_changed(model);
}

std::string TimelineSession::edit_graph_slot() const {
    //   只有一格图时这一格就是它自己的 sha（与只有一份模型时的读数同一句）；不止一格时点出是哪一份模型的那一张。
    std::string text;
    std::string one;
    std::size_t held = 0;
    for (std::size_t model = 0; model < ik_graphs_.size(); model++) {
        if (!has_ik_graph(model))
            continue;
        held++;
        one = ik_graph_sha256(model);
        text += (text.empty() ? "" : "/") + std::to_string(model) + ":" + one;
    }
    if (held == 0)
        return std::string(kEditGraphAbsent);
    return "graph=" + (held == 1 ? one : text);
}

std::string TimelineSession::edit_digest_now() const {
    const bool forgotten = the_edit_digest_is_forgotten();
    if (forgotten && !edit_digest_said_it_forgets_) {
        edit_digest_said_it_forgets_ = true;
        std::fprintf(stderr,
                     "[WARN] timeline: $%s=1 is injected: every naming of the edit-data digest computes it again,"
                     " so the second naming of one version costs what the first one did. This is a TEST"
                     " INJECTION (the counter-proof of 'one version is digested once'), not a normal path.\n",
                     kEditDigestForgottenEnv);
        std::fflush(stderr);
    }
    const std::string key = edit_digest_key();
    if (!forgotten && edit_digest_holds_ && edit_digest_key_ == key)
        return edit_digest_held_;
    PhaseTimer timer(Phase::EditDigest);
    Digest digest;
    digest.text(kSessionEditDigestVersion);
    digest.text(scene_edit_digest(scene_));
    digest.text(edit_graph_slot());
    edit_digest_held_ = digest.hex();
    edit_digest_key_ = key;
    edit_digest_holds_ = true;
    return edit_digest_held_;
}

std::string TimelineSession::frame_identity(FrameIndex frame) const {
    return "frame=" + std::to_string(frame) + " start=" + std::to_string(request_.start_frame) +
           " preview=" + meta_.preview + " session=" + std::to_string(session_sequence_) +
           " edit_version=" + std::to_string(edit_version());
}

std::string TimelineFrameIdentity::text() const {
    return "frame:" + std::to_string(frame) + "/start:" + std::to_string(start_frame) + "/preview:" + preview +
           "/open:" + std::to_string(sequence) + "/edit:" + std::to_string(edit_version) +
           "/bones:" + std::to_string(bones) + "/vertices:" + std::to_string(vertices);
}

TimelineFrameIdentity TimelineSession::frame_identity_cells(FrameIndex frame) const {
    TimelineFrameIdentity identity;
    identity.frame = frame;
    identity.start_frame = request_.start_frame;
    identity.preview = world_start_point_text(world_policy_.start());
    //   身份答的是"是不是同一份编辑数据上的同一帧"：会话序号 + 编辑版本 + 帧号就够了。驻留字节动过
    //   没有回答在求值发布的那一份姿态的号上，不在这一格。
    identity.sequence = session_sequence_;
    identity.edit_version = edit_version();
    for (const ModelInstance &model : scene_.models) {
        identity.bones += model.skeleton().bones.size();
        identity.vertices += model.vertices().size();
    }
    return identity;
}

//   姿态水印：每根骨 7 个 float 加两个标志，不蒙皮、不喂骨矩阵与顶点。它回答的是"这一帧的姿态变了没有"，
//   是身份那一侧的廉价水印，不是内容摘要 —— 所以它留在默认路径上，而全模型内容摘要不在。
std::string TimelineSession::pose_watermark() const {
    Sha256 pose_hash;
    for (const ModelInstance &model : scene_.models) {
        for (const BonePoseSample &pose : model.pose.bones) {
            const float block[7] = {pose.position.x, pose.position.y, pose.position.z, pose.rotation.x,
                                    pose.rotation.y, pose.rotation.z, pose.rotation.w};
            pose_hash.update(block, sizeof(block));
            const unsigned char driven = pose.physics_driven ? 1u : 0u;
            pose_hash.update(&driven, 1);
            const unsigned char position = pose.physics_position ? 1u : 0u;
            pose_hash.update(&position, 1);
        }
    }
    return pose_hash.hex_digest();
}

//   点名求摘要的那一处实现：这一帧的结果在缓存里就从缓存读，不然蒙一次皮读驻留的那一份。默认路径不走到这里。
TimelineFrameDigests TimelineSession::named_frame_digest() {
    if (evaluator_ == nullptr)
        return TimelineFrameDigests{};
    return digest_frame();
}

namespace {

constexpr const char *kSummarySkinsUncountedEnv = "MMDM_SUMMARY_SKINS_STAY_UNCOUNTED";

bool the_summary_skins_stay_uncounted() {
    const char *text = mmdm::environment(kSummarySkinsUncountedEnv);
    return text != nullptr && std::strcmp(text, "1") == 0;
}

//   一帧的六份流与它们合并的那一枚：喂法与次序只写着一处，于是"缓存交出来的"与"驻留算出来的"是同一份字节。
//   顶点与法线这两份不进条目：它们由那一份骨（骨矩阵流）与资产的静置网格算出来，两个读者走同一条算式。
TimelineFrameDigests digest_of_the_results(const std::vector<ModelEvaluation> &results,
                                           const std::vector<ModelInstance> &models, const std::string &pose,
                                           std::vector<std::size_t> *skinned_vertices) {
    TimelineFrameDigests digests;
    Sha256 bone_hash;
    Sha256 world_hash;
    Sha256 local_hash;
    Sha256 position_hash;
    Sha256 normal_hash;
    std::vector<Vec3> skinned_positions;
    std::vector<Vec3> skinned_normals;
    std::vector<Mat4> bone_matrices;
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
        if (i < models.size()) {
            bone_matrix_stream(models[i], results[i].bones, &bone_matrices);
            skin_vertices(models[i], bone_matrices, results[i].morph_weights, skinned_positions, &skinned_normals);
            if (skinned_vertices != nullptr)
                skinned_vertices->push_back(models[i].vertices().size());
        } else {
            skinned_positions.clear();
            skinned_normals.clear();
        }
        if (!skinned_positions.empty()) {
            position_hash.update(skinned_positions.data(), skinned_positions.size() * sizeof(Vec3));
            digests.vertex_count += skinned_positions.size();
        }
        if (!skinned_normals.empty()) {
            normal_hash.update(skinned_normals.data(), skinned_normals.size() * sizeof(Vec3));
        }
    }
    digests.pose_sha256 = pose;
    digests.bone_sha256 = bone_hash.hex_digest();
    digests.world_sha256 = world_hash.hex_digest();
    digests.local_sha256 = local_hash.hex_digest();
    digests.vertex_sha256 = position_hash.hex_digest();
    digests.normal_sha256 = normal_hash.hex_digest();
    Sha256 combined;
    const std::string joined = std::string("mmdm.timeline.frame/1\nbone:") + digests.bone_sha256 +
                               "\nworld:" + digests.world_sha256 + "\nlocal:" + digests.local_sha256 +
                               "\nvertex:" + digests.vertex_sha256 + "\nnormal:" + digests.normal_sha256 +
                               "\npose:" + digests.pose_sha256 + "\n";
    combined.update(joined.data(), joined.size());
    digests.digest = combined.hex_digest();
    return digests;
}

}

//   摘要自己蒙的那一遍进蒙皮计数：它蒙的正是那几份模型的顶点，与求值那一路同一个计数器（一处事实一处来源）。
void TimelineSession::count_the_summary_skins(const std::vector<std::size_t> &skinned_vertices) {
    if (evaluator_ == nullptr)
        return;
    if (the_summary_skins_stay_uncounted()) {
        log_.push_back(std::string("[WARN] timeline: $") + kSummarySkinsUncountedEnv +
                       "=1 is injected: the skinning the content digest does is NOT counted in the per-model skin"
                       " rows, so a summary that skins every model leaves that account where it was. This is a"
                       " TEST INJECTION (counter-proof: a summary's skin has to show up in the skin count), not a"
                       " normal path.");
        return;
    }
    for (std::size_t at = 0; at < skinned_vertices.size(); at++)
        evaluator_->note_the_summary_skinned_the_model(at, skinned_vertices[at]);
}

//   缓存答得了这一帧时，摘要读的就是缓存里那一份结果（骨与形态权重），与驻留求值停在哪一帧无关。
TimelineFrameDigests TimelineSession::digest_frame() {
    std::vector<std::size_t> skinned_vertices;
    if (request_.frame_cache && display_frame_ >= 0 && !the_cache_is_injected("stale-pose")) {
        const FrameIndex frame = static_cast<FrameIndex>(display_frame_);
        const FrameCacheEntry *entry = cache_.find(static_cast<FrameIndex>(cache_lookup_key(frame)));
        if (entry != nullptr &&
            the_entry_still_answers(*entry, the_frame_cache_beat_key(frame), world_results_stale_)) {
            content_digests_computed_++;
            TimelineFrameDigests digests =
                digest_of_the_results(entry->evaluation, scene_.models, entry->state.pose_sha256, &skinned_vertices);
            count_the_summary_skins(skinned_vertices);
            return digests;
        }
    }
    content_digests_computed_++;
    TimelineFrameDigests digests =
        digest_of_the_results(evaluator_->results(), scene_.models, pose_watermark(), &skinned_vertices);
    count_the_summary_skins(skinned_vertices);
    return digests;
}

}
}
