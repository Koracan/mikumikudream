#include "session/timeline.h"

#include "session/view_write.h"
#include "core/edit_data_write.h"

#include "core/env.h"
#include "core/physics_stepper.h"
#include "eval/ik_derive.h"
#include "eval/motion_edit.h"
#include "eval/vmd_draft.h"
#include "session/digest_sources.h"
#include "session/phase_ledger.h"
#include "io/json_writer.h"
#include "io/nanoem_support.h"
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "physics/physics_inputs.h"
#include "core/physics_profile.h"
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
namespace session {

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

void digest_motion(Digest &digest, const MotionValue &motion) {
    digest.text(motion.target_model_name());
    digest.f32(motion.preferred_fps());
    digest.i64(motion.max_frame());
    digest.bytes(motion.raw_model_name_field());
    digest.size(motion.bone_tracks().size());
    motion.bone_tracks().for_each([&digest](const BoneTrackValue &track) {
        digest.text(track.bone_name);
        digest.size(track.keyframes.size());
        track.keyframes.for_each([&digest](const BoneKeyframe &key) {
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
        });
    });
    digest.size(motion.morph_tracks().size());
    motion.morph_tracks().for_each([&digest](const MorphTrackValue &track) {
        digest.text(track.morph_name);
        digest.size(track.keyframes.size());
        track.keyframes.for_each([&digest](const MorphKeyframe &key) {
            digest.i64(key.frame);
            digest.f32(key.weight);
            digest.i64(key.file_record);
            digest.bytes(key.raw_name_field);
        });
    });
    digest.size(motion.ik_tracks().size());
    motion.ik_tracks().for_each([&digest](const IkTrackValue &track) {
        digest.text(track.bone_name);
        digest.size(track.keyframes.size());
        track.keyframes.for_each([&digest](const IkKeyframe &key) {
            digest.i64(key.frame);
            digest.flag(key.enabled);
        });
    });
}

void digest_model(Digest &digest, const ModelAsset &asset, const InstanceTransform &transform,
                  const MotionValue &motion) {
    digest.text(asset.name);
    digest.text(asset.name_en);
    digest.text(asset.format);
    digest.i64(asset.text_encoding);
    digest.size(asset.additional_uv_count);
    digest.bytes(asset.source_bytes);
    digest.vec3(transform.translation);
    digest.vec4(transform.rotation);
    digest_skeleton(digest, asset.skeleton);
    digest_vertices(digest, asset.vertices);
    digest.u32_stream(asset.indices);
    digest.size(asset.materials.size());
    for (const Material &material : asset.materials) {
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
    digest.size(asset.morphs.size());
    for (const Morph &morph : asset.morphs) {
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
    digest.size(asset.rigid_bodies.size());
    for (const RigidBody &body : asset.rigid_bodies) {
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
    digest.size(asset.joints.size());
    for (const Joint &joint : asset.joints) {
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
    digest.size(asset.soft_bodies.size());
    for (const SoftBody &soft : asset.soft_bodies) {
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
    digest_motion(digest, motion);
}

}

//   The edit data's digest is the identity of the value itself: it is composed when the value is made, so two
//   namings of one version answer the same 64 hex digits and the second one computes nothing.
//   驻留的那份姿态表自己的水印：浮点与两个标志位逐位读，于是"没动"就是"这些字节没动"。
std::string TimelineSession::pose_watermark() const {
    Sha256 pose_hash;
    for (std::size_t at = 0; at < poses_.size(); at++) {
        for (const BonePoseSample &pose : poses_.at(at).bones) {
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

//   The identity is made with the value, so naming a version never computes anything.
std::string TimelineSession::edit_digest_now() const { return edit_identity().hex(); }

const IkConstraintGraph *TimelineSession::the_document_graph(std::size_t model) const {
    const GraphValue *graph = edit_.graph_of(model);
    if (graph == nullptr || !graph->present())
        return nullptr;
    const Identity key = graph->identity();
    if (const IkConstraintGraph *held = derived_.the_graph_parsed_for(key))
        return held;
    IkConstraintGraph parsed;
    std::string parse_error;
    if (!ik_constraint_graph_from_text(graph->text(), parsed, parse_error)) {
        note_the_graph_parse_problem(model, parse_error);
        return nullptr;
    }
    derived_.note_the_graph_parsed_for(key, std::move(parsed));
    return derived_.the_graph_parsed_for(key);
}

//   The half the document does not carry: every PMX IK link and every bone name it names live in the asset, so the
//   asset is the whole of what this graph is derived from. The model value's identity moves on every key write, and
//   keying the cell on it derived the same graph again for every write.
const TimelineSession::DerivedGraph *TimelineSession::the_derived_graph(std::size_t model) const {
    const ModelValue *held = edit_.model_at(model);
    const ModelAsset *asset = asset_of(model);
    if (held == nullptr || asset == nullptr)
        return nullptr;
    if (model < derived_graphs_.size()) {
        const DerivedGraph &slot = derived_graphs_[model];
        if (slot.asset == asset)
            return slot.graph == nullptr ? nullptr : &slot;
    }
    DerivedGraph made;
    made.asset = asset;
    std::vector<IkConstraint> constraints;
    IkDeriveReport derived;
    std::string derive_error;
    if (ik_derive_constraints(asset->skeleton, constraints, derived, derive_error)) {
        IkConstraintGraph graph;
        ik_constraint_graph_capture_model(graph, asset->skeleton, asset->name);
        graph.constraints = constraints;
        made.text = ik_constraint_graph_to_text(graph);
        made.graph = std::make_shared<const IkConstraintGraph>(std::move(graph));
    }
    if (derived_graphs_.size() <= model)
        derived_graphs_.resize(model + 1);
    derived_graphs_[model] = std::move(made);
    return derived_graphs_[model].graph == nullptr ? nullptr : &derived_graphs_[model];
}

bool TimelineSession::has_ik_graph(std::size_t model) const {
    const GraphValue *graph = edit_.graph_of(model);
    if (graph != nullptr && graph->present())
        return true;
    return the_derived_graph(model) != nullptr;
}

const IkConstraintGraph *TimelineSession::ik_graph_of(std::size_t model) const {
    if (const IkConstraintGraph *held = the_document_graph(model))
        return held;
    const DerivedGraph *derived = the_derived_graph(model);
    return derived == nullptr ? nullptr : derived->graph.get();
}

std::string TimelineSession::ik_graph_text(std::size_t model) const {
    const GraphValue *graph = edit_.graph_of(model);
    if (graph != nullptr && graph->present())
        return graph->text();
    const DerivedGraph *derived = the_derived_graph(model);
    return derived == nullptr ? std::string() : derived->text;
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
    const ModelValue *held = edit_.model_at(model);
    const ModelAsset *asset = asset_of(model);
    if (held == nullptr || asset == nullptr) {
        return fail("there is no model " + std::to_string(model) + " in this session: it holds " +
                    std::to_string(edit_.models()) +
                    " model instance(s), and a graph is put on the model it names - an out of range index is"
                    " refused instead of being read as model 0");
    }
    std::string match_error;
    if (!ik_constraint_graph_matches_model(graph, asset->skeleton, asset->name, held->motion(), match_error)) {
        return fail("the constraint graph does not match the model '" + asset->name + "' (" + match_error +
                    ") - putting A's graph onto B would silently corrupt B's motion, so loading is refused here");
    }
    GraphWrite write;
    write.model = model;
    write.present = true;
    write.text = text;
    write.source = source;
    write.origin = origin;
    EditDelta delta;
    std::string problem;
    EditData next = write_the_graph(edit_, write, &delta, &problem);
    if (!problem.empty())
        return fail(problem);
    take_the_edit(std::move(next), delta);
    return true;
}

void TimelineSession::clear_ik_graph(std::size_t model) {
    const GraphValue *held = edit_.graph_of(model);
    if (held == nullptr || (!held->present() && held->source().empty() && held->origin() == kIkGraphOriginNone))
        return;
    GraphWrite write;
    write.model = model;
    write.present = false;
    EditDelta delta;
    std::string problem;
    EditData next = write_the_graph(edit_, write, &delta, &problem);
    if (problem.empty())
        take_the_edit(std::move(next), delta);
}

std::string TimelineSession::ik_graph_source(std::size_t model) const {
    const GraphValue *graph = edit_.graph_of(model);
    if (graph != nullptr && graph->present())
        return graph->source();
    return the_derived_graph(model) == nullptr ? std::string() : std::string(kIkGraphOriginModel);
}

std::string TimelineSession::ik_graph_origin(std::size_t model) const {
    const GraphValue *graph = edit_.graph_of(model);
    if (graph != nullptr && graph->present())
        return graph->origin().empty() ? std::string(kIkGraphOriginNone) : graph->origin();
    return the_derived_graph(model) == nullptr ? std::string(kIkGraphOriginNone) : std::string(kIkGraphOriginModel);
}

std::string TimelineSession::edit_graph_slot() const {
    //   With one graph this cell is that graph's own sha (the same sentence a one model session reads); with more
    //   than one it names which model's graph each of them is. Only the graphs the document carries count: the half
    //   derived from a model on demand is not edit data, so it is not in this digest.
    std::string text;
    std::string one;
    std::size_t held = 0;
    for (std::size_t model = 0; model < edit_.models(); model++) {
        const GraphValue *graph = edit_.graph_of(model);
        if (graph == nullptr || !graph->present())
            continue;
        held++;
        one = sha256_of_text(graph->text());
        text += (text.empty() ? "" : "/") + std::to_string(model) + ":" + one;
    }
    if (held == 0)
        return std::string("graph=absent");
    return "graph=" + (held == 1 ? one : text);
}

void TimelineSession::take_the_edit(EditData edit, const EditDelta &delta) {
    undo_stack_.note_the_delta_of_this_scope(delta);
    land_the_value(std::move(edit), delta);
}

void TimelineSession::land_the_value(EditData edit, const EditDelta &delta) {
    edit_ = std::move(edit);
    //  行模型那一格的主人在存储里：这一份值换了，就把"新身份落在哪些行上"交给它自己算，落地点不多算一件事。
    derived_.row_model.the_value_moved_to(edit_.identity(), delta);
}

CheckpointOutcome TimelineSession::push_the_checkpoint(const std::string &label) {
    CheckpointOutcome out;
    out.label = label;
    out.depth_before = undo_stack_.depth();
    const std::size_t in_flight = undo_stack_.unclaimed_deltas();
    out.pushed = undo_stack_.push_the_checkpoint(label, edit_);
    //  这一格背了几笔：手上的值本来就在游标那一格上时，这一层写下的那几笔没有成格、一并作废，一格都不背。
    out.deltas = out.pushed ? in_flight : 0;
    out.depth_after = undo_stack_.depth();
    out.cursor_after = undo_stack_.cursor();
    return out;
}

std::string TimelineSession::frame_identity(FrameIndex frame) const {
    return "frame=" + std::to_string(frame) + " start=" + std::to_string(edit_.start_frame()) +
           " preview=" + meta_.preview + " session=" + std::to_string(session_sequence_) +
           " edit=" + edit_.identity().hex();
}

std::string TimelineFrameIdentity::text() const {
    return "frame:" + std::to_string(frame) + "/start:" + std::to_string(start_frame) + "/preview:" + preview +
           "/view:" + view.hex() + "/open:" + std::to_string(sequence) + "/edit:" + edit_version.hex() +
           "/bones:" + std::to_string(bones) + "/vertices:" + std::to_string(vertices);
}

TimelineFrameIdentity TimelineSession::frame_identity_cells(FrameIndex frame) const {
    TimelineFrameIdentity identity;
    identity.frame = frame;
    identity.start_frame = edit_.start_frame();
    identity.preview = view_.preview();
    identity.view = view_.frame_key();
    //   The identity answers "is this the same frame of the same edit data": the session's sequence, the edit data's
    //   identity and the frame number are enough. Whether the resident bytes moved is answered by the pose the
    //   evaluator published, not by this cell.
    identity.sequence = session_sequence_;
    identity.edit_version = edit_.identity();
    for (std::size_t model = 0; model < edit_.models(); model++) {
        const ModelAsset *asset = asset_of(model);
        if (asset == nullptr)
            continue;
        identity.bones += asset->skeleton.bones.size();
        identity.vertices += asset->vertices.size();
    }
    return identity;
}

TimelineFrameDigests TimelineSession::named_frame_digest() {
    if (evaluator_ == nullptr)
        return TimelineFrameDigests{};
    return digest_frame();
}

namespace {

//   一帧的六份流与它们合并的那一枚：喂法与次序只写着一处，于是"缓存交出来的"与"驻留算出来的"是同一份字节。
//   顶点与法线这两份不进条目：它们由那一份骨（骨矩阵流）与资产的静置网格算出来，两个读者走同一条算式。
//   蒙皮不在这里算：求值器留着这一份的那一张，摘要读的就是它（装配那一处读的也是它）。
TimelineFrameDigests digest_of_the_results(const std::vector<ModelEvaluation> &results,
                                           const std::vector<EvaluationModelSource> &models, const std::string &pose,
                                           SkeletonEvaluator &evaluator) {
    TimelineFrameDigests digests;
    Sha256 bone_hash;
    Sha256 world_hash;
    Sha256 local_hash;
    Sha256 position_hash;
    Sha256 normal_hash;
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
        if (i < models.size() && models[i].asset != nullptr) {
            const SkeletonEvaluator::SkinnedModel skinned =
                evaluator.the_skin_of(i, results[i], *models[i].asset, models[i].transform);
            if (!skinned.positions->empty()) {
                position_hash.update(skinned.positions->data(), skinned.positions->size() * sizeof(Vec3));
                digests.vertex_count += skinned.positions->size();
            }
            if (!skinned.normals->empty()) {
                normal_hash.update(skinned.normals->data(), skinned.normals->size() * sizeof(Vec3));
            }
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

//   缓存答得了这一帧时，摘要读的就是缓存里那一份结果（骨与形态权重），与驻留求值停在哪一帧无关。
TimelineFrameDigests TimelineSession::digest_frame() {
    if (edit_.project().session().frame_cache && display_frame() >= 0) {
        const FrameIndex frame = static_cast<FrameIndex>(display_frame());
        const FrameCacheEntry *entry = derived_.frames.find(static_cast<FrameIndex>(frame));
        if (entry != nullptr &&
            the_entry_still_answers(*entry, the_frame_cache_beat_key(frame), the_world_results_are_old())) {
            note_a_content_digest_was_computed();
            return digest_of_the_results(entry->evaluation, evaluation_model_sources_of(edit_, assets_),
                                         entry->state.pose_sha256, *evaluator_);
        }
    }
    note_a_content_digest_was_computed();
    return digest_of_the_results(evaluator_->results(), evaluation_model_sources_of(edit_, assets_), pose_watermark(),
                                 *evaluator_);
}

}
}
