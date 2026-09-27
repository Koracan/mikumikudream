// inspect 算子（票 03，plan §5）：把场景结构 dump 成可读格式。
//
//   mmdm inspect --model <pmx> [--motion <vmd>] [--format text|json]
//
// 产物：模型实例、骨骼、刚体、关节、形态、显示枠、动作轨道的**数量与名称**，加一个 warnings 列表。
// --format json 的输出会被票 08 的报告消费，所以它必须永远是合法 JSON（转义见 io/json_writer.*）。
//
// 日志约定：log 走 stdout（CLI 统一打印）。**失败行同时写 stderr**：仓库约定「出错的运行要在 stderr 留话」，
// 而 CLI 只会把 log 打到 stdout（src/cli/main.cpp:86）。
#include "io/json_writer.h"
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "operators/registry.h"

#include <cstdio>
#include <iostream>
#include <string>
#include <vector>

namespace mmdm {
namespace {

// ---- JSON 片段 ----

std::string jbool(bool value) { return value ? "true" : "false"; }
std::string jint(long long value) { return json::integer(value); }

std::string jvec3(const Vec3& v) {
    return "[" + json::number(v.x) + "," + json::number(v.y) + "," + json::number(v.z) + "]";
}
std::string jvec4(const Vec4& v) {
    return "[" + json::number(v.x) + "," + json::number(v.y) + "," + json::number(v.z) + "," + json::number(v.w) + "]";
}

class JsonList {
public:
    void add(const std::string& item) {
        if (!first_) body_ += ",";
        first_ = false;
        body_ += item;
    }
    std::string str() const { return "[" + body_ + "]"; }

private:
    std::string body_;
    bool first_ = true;
};

std::string jwarning(const SceneWarning& warning) {
    return "{\"code\":" + json::quote(warning.code) + ",\"message\":" + json::quote(warning.message) + "}";
}

std::string jwarnings(const std::vector<SceneWarning>& warnings) {
    JsonList list;
    for (const auto& warning : warnings) list.add(jwarning(warning));
    return list.str();
}

std::string jinterp(const InterpolationCurve& c, const char* name) {
    return std::string("\"") + name + "\":[" + std::to_string(c.x1) + "," + std::to_string(c.y1) + "," +
           std::to_string(c.x2) + "," + std::to_string(c.y2) + "]";
}

std::string jbone_keyframe(const BoneKeyframe& kf) {
    return "{\"frame\":" + jint(kf.frame) + ",\"translation\":" + jvec3(kf.translation) +
           ",\"rotation\":" + jvec4(kf.rotation) + ",\"physics_simulation_enabled\":" +
           jbool(kf.physics_simulation_enabled) + ",\"interpolation\":{" + jinterp(kf.ix, "x") + "," +
           jinterp(kf.iy, "y") + "," + jinterp(kf.iz, "z") + "," + jinterp(kf.irotation, "rotation") + "}}";
}

std::string jcamera_keyframe(const CameraKeyframe& kf) {
    return "{\"frame\":" + jint(kf.frame) + ",\"look_at\":" + jvec3(kf.look_at) + ",\"angle\":" + jvec3(kf.angle) +
           ",\"distance\":" + json::number(kf.distance) + ",\"fov\":" + jint(kf.fov) +
           ",\"perspective\":" + jbool(kf.perspective) + "}";
}

std::string jcamera_list(const Motion& camera_motion) {
    JsonList list;
    for (const auto& keyframe : camera_motion.camera_keyframes) list.add(jcamera_keyframe(keyframe));
    return list.str();
}

std::string jmotion(const Motion& motion) {
    JsonList bone_tracks, morph_tracks, ik_tracks, camera;
    for (const auto& track : motion.bone_tracks) {
        JsonList keyframes;
        for (const auto& kf : track.keyframes) keyframes.add(jbone_keyframe(kf));
        const FrameIndex first = track.keyframes.empty() ? 0 : track.keyframes.front().frame;
        const FrameIndex last = track.keyframes.empty() ? 0 : track.keyframes.back().frame;
        bone_tracks.add("{\"bone_name\":" + json::quote(track.bone_name) +
                        ",\"keyframe_count\":" + jint(static_cast<long long>(track.keyframes.size())) +
                        ",\"first_frame\":" + jint(first) + ",\"last_frame\":" + jint(last) +
                        ",\"keyframes\":" + keyframes.str() + "}");
    }
    for (const auto& track : motion.morph_tracks) {
        JsonList keyframes;
        for (const auto& kf : track.keyframes) {
            keyframes.add("{\"frame\":" + jint(kf.frame) + ",\"weight\":" + json::number(kf.weight) + "}");
        }
        morph_tracks.add("{\"morph_name\":" + json::quote(track.morph_name) +
                         ",\"keyframe_count\":" + jint(static_cast<long long>(track.keyframes.size())) +
                         ",\"keyframes\":" + keyframes.str() + "}");
    }
    for (const auto& track : motion.ik_tracks) {
        JsonList keyframes;
        for (const auto& kf : track.keyframes) {
            keyframes.add("{\"frame\":" + jint(kf.frame) + ",\"enabled\":" + jbool(kf.enabled) + "}");
        }
        ik_tracks.add("{\"bone_name\":" + json::quote(track.bone_name) +
                      ",\"keyframe_count\":" + jint(static_cast<long long>(track.keyframes.size())) +
                      ",\"keyframes\":" + keyframes.str() + "}");
    }
    for (const auto& kf : motion.camera_keyframes) camera.add(jcamera_keyframe(kf));
    return "{\"target_model_name\":" + json::quote(motion.target_model_name) +
           ",\"preferred_fps\":" + json::number(motion.preferred_fps) + ",\"max_frame\":" + jint(motion.max_frame) +
           ",\"bone_track_count\":" + jint(static_cast<long long>(motion.bone_tracks.size())) +
           ",\"bone_keyframe_count\":" + jint(static_cast<long long>(motion.bone_keyframe_count())) +
           ",\"morph_track_count\":" + jint(static_cast<long long>(motion.morph_tracks.size())) +
           ",\"morph_keyframe_count\":" + jint(static_cast<long long>(motion.morph_keyframe_count())) +
           ",\"ik_track_count\":" + jint(static_cast<long long>(motion.ik_tracks.size())) +
           ",\"camera_keyframe_count\":" + jint(static_cast<long long>(motion.camera_keyframes.size())) +
           ",\"bone_tracks\":" + bone_tracks.str() + ",\"morph_tracks\":" + morph_tracks.str() +
           ",\"ik_tracks\":" + ik_tracks.str() + ",\"camera_keyframes\":" + camera.str() + "}";
}

std::string jmodel(const ModelInstance& model, const LoadStats& stats) {
    JsonList bones, materials, textures, morphs, frames, rigid_bodies, joints, soft_bodies;
    for (const auto& bone : model.skeleton.bones) {
        JsonList ik_joints;
        for (const auto& limit : bone.ik.joint_limits) {
            ik_joints.add("{\"bone\":" + jint(limit.bone) + ",\"has_angle_limit\":" + jbool(limit.has_angle_limit) +
                          ",\"lower_limit\":" + jvec3(limit.lower_limit) + ",\"upper_limit\":" +
                          jvec3(limit.upper_limit) + "}");
        }
        bones.add("{\"index\":" + jint(bone.index) + ",\"name\":" + json::quote(bone.name) +
                  ",\"name_en\":" + json::quote(bone.name_en) + ",\"parent\":" + jint(bone.parent) +
                  ",\"deform_layer\":" + jint(bone.deform_layer) +
                  ",\"deform_after_physics\":" + jbool(bone.deform_after_physics) +
                  ",\"origin\":" + jvec3(bone.origin) +
                  ",\"flags\":{\"movable\":" + jbool(bone.movable) + ",\"rotateable\":" + jbool(bone.rotateable) +
                  ",\"visible\":" + jbool(bone.visible) + ",\"user_handleable\":" + jbool(bone.user_handleable) +
                  "},\"append\":{\"parent\":" + jint(bone.append.parent) + ",\"ratio\":" +
                  json::number(bone.append.ratio) + ",\"translation\":" + jbool(bone.append.translation) +
                  ",\"orientation\":" + jbool(bone.append.orientation) + ",\"local\":" + jbool(bone.append.local) +
                  ",\"external\":" + jbool(bone.append.external) +
                  "},\"ik\":{\"enabled\":" + jbool(bone.ik.enabled) + ",\"target\":" + jint(bone.ik.target) +
                  ",\"iteration_count\":" + jint(bone.ik.iteration_count) + ",\"angle_limit\":" +
                  json::number(bone.ik.angle_limit) + ",\"joints\":" + ik_joints.str() +
                  "},\"connection\":{\"has_bone\":" + jbool(bone.has_connection_bone) + ",\"bone\":" +
                  jint(bone.connection_bone) + ",\"offset\":" + jvec3(bone.connection_offset) +
                  "},\"fixed_axis\":{\"enabled\":" + jbool(bone.has_fixed_axis) + ",\"axis\":" +
                  jvec3(bone.fixed_axis) + "},\"local_axes\":{\"enabled\":" + jbool(bone.has_local_axes) +
                  ",\"x\":" + jvec3(bone.local_x_axis) + ",\"z\":" + jvec3(bone.local_z_axis) + "}}");
    }
    for (const auto& material : model.materials) {
        materials.add("{\"name\":" + json::quote(material.name) + ",\"name_en\":" + json::quote(material.name_en) +
                      ",\"vertex_index_count\":" + jint(material.vertex_index_count) +
                      ",\"diffuse\":" + jvec4(material.diffuse) + ",\"ambient\":" + jvec3(material.ambient) +
                      ",\"specular\":" + jvec3(material.specular) + ",\"specular_power\":" +
                      json::number(material.specular_power) + ",\"edge_color\":" + jvec3(material.edge_color) +
                      ",\"edge_size\":" + json::number(material.edge_size) + ",\"diffuse_texture\":" +
                      jint(material.diffuse_texture) + ",\"sphere_texture\":" + jint(material.sphere_texture) +
                      ",\"sphere_mode\":" + jint(material.sphere_mode) + ",\"toon_texture\":" +
                      jint(material.toon_texture) + ",\"toon_shared\":" + jbool(material.toon_is_shared) +
                      ",\"edge_enabled\":" + jbool(material.edge_enabled) + ",\"culling_disabled\":" +
                      jbool(material.culling_disabled) + ",\"casting_shadow\":" + jbool(material.casting_shadow) +
                      ",\"casting_shadow_map\":" + jbool(material.casting_shadow_map) + ",\"shadow_map\":" +
                      jbool(material.shadow_map_enabled) + ",\"vertex_color\":" + jbool(material.vertex_color_enabled) +
                      ",\"point_draw\":" + jbool(material.point_draw) + ",\"line_draw\":" +
                      jbool(material.line_draw) + "}");
    }
    for (const auto& texture : model.textures) {
        textures.add("{\"path\":" + json::quote(texture.path) + "}");
    }
    for (const auto& morph : model.morphs) {
        morphs.add("{\"name\":" + json::quote(morph.name) + ",\"name_en\":" + json::quote(morph.name_en) +
                   ",\"category\":" + json::quote(morph_category_name(morph.category)) +
                   ",\"type\":" + json::quote(morph_type_name(morph.type)) +
                   ",\"elements\":{\"vertices\":" + jint(static_cast<long long>(morph.vertices.size())) +
                   ",\"uvs\":" + jint(static_cast<long long>(morph.uvs.size())) +
                   ",\"bones\":" + jint(static_cast<long long>(morph.bones.size())) +
                   ",\"groups\":" + jint(static_cast<long long>(morph.groups.size())) +
                   ",\"flips\":" + jint(static_cast<long long>(morph.flips.size())) +
                   ",\"impulses\":" + jint(static_cast<long long>(morph.impulses.size())) +
                   ",\"materials\":" + jint(static_cast<long long>(morph.materials.size())) + "}}");
    }
    for (const auto& frame : model.display_frames) {
        frames.add("{\"name\":" + json::quote(frame.name) + ",\"name_en\":" + json::quote(frame.name_en) +
                   ",\"special\":" + jbool(frame.special) +
                   ",\"item_count\":" + jint(static_cast<long long>(frame.items.size())) + "}");
    }
    for (std::size_t i = 0; i < model.rigid_bodies.size(); i++) {
        const RigidBody& body = model.rigid_bodies[i];
        rigid_bodies.add("{\"index\":" + jint(static_cast<long long>(i)) + ",\"name\":" + json::quote(body.name) +
                         ",\"name_en\":" + json::quote(body.name_en) + ",\"bone\":" + jint(body.bone) +
                         ",\"mode\":" + json::quote(rigid_body_mode_name(body.mode)) +
                         ",\"mode_byte\":" + jint(static_cast<int>(body.mode)) +
                         ",\"shape\":" + json::quote(rigid_body_shape_name(body.shape)) +
                         ",\"size\":" + jvec3(body.size) + ",\"origin\":" + jvec3(body.origin) +
                         ",\"orientation\":" + jvec3(body.orientation) + ",\"mass\":" + json::number(body.mass) +
                         ",\"linear_damping\":" + json::number(body.linear_damping) + ",\"angular_damping\":" +
                         json::number(body.angular_damping) + ",\"friction\":" + json::number(body.friction) +
                         ",\"restitution\":" + json::number(body.restitution) + ",\"collision_group\":" +
                         jint(body.collision_group) + ",\"collision_mask\":" + jint(body.collision_mask) +
                         ",\"bone_relative_position\":" + jbool(body.bone_relative_position) + "}");
    }
    for (std::size_t i = 0; i < model.joints.size(); i++) {
        const Joint& joint = model.joints[i];
        joints.add("{\"index\":" + jint(static_cast<long long>(i)) + ",\"name\":" + json::quote(joint.name) +
                   ",\"name_en\":" + json::quote(joint.name_en) + ",\"rigid_body_a\":" + jint(joint.rigid_body_a) +
                   ",\"rigid_body_b\":" + jint(joint.rigid_body_b) + ",\"type\":" +
                   json::quote(joint_type_name(joint.type)) + ",\"type_byte\":" + jint(joint.type_byte) +
                   ",\"origin\":" + jvec3(joint.origin) + ",\"orientation\":" + jvec3(joint.orientation) +
                   ",\"linear_lower_limit\":" + jvec3(joint.linear_lower_limit) + ",\"linear_upper_limit\":" +
                   jvec3(joint.linear_upper_limit) + ",\"angular_lower_limit\":" + jvec3(joint.angular_lower_limit) +
                   ",\"angular_upper_limit\":" + jvec3(joint.angular_upper_limit) + ",\"linear_stiffness\":" +
                   jvec3(joint.linear_stiffness) + ",\"angular_stiffness\":" + jvec3(joint.angular_stiffness) + "}");
    }
    for (std::size_t i = 0; i < model.soft_bodies.size(); i++) {
        const SoftBody& body = model.soft_bodies[i];
        soft_bodies.add("{\"index\":" + jint(static_cast<long long>(i)) + ",\"name\":" + json::quote(body.name) +
                        ",\"name_en\":" + json::quote(body.name_en) + ",\"shape\":" + jint(body.shape) +
                        ",\"material\":" + jint(body.material) + ",\"collision_group\":" +
                        jint(body.collision_group) + ",\"collision_mask\":" + jint(body.collision_mask) +
                        ",\"aero_model\":" + jint(body.aero_model) + ",\"cluster_count\":" +
                        jint(body.cluster_count) + ",\"total_mass\":" + json::number(body.total_mass) +
                        ",\"collision_margin\":" + json::number(body.collision_margin) + ",\"anchor_count\":" +
                        jint(static_cast<long long>(body.anchors.size())) + ",\"pinned_vertex_count\":" +
                        jint(static_cast<long long>(body.pinned_vertices.size())) + "}");
    }
    return "{\"path\":" + json::quote(model.source_path) + ",\"name\":" + json::quote(model.name) +
           ",\"name_en\":" + json::quote(model.name_en) + ",\"format\":" + json::quote(model.format) +
           ",\"text_encoding\":" + json::quote(model.text_encoding == 1 ? "utf8" : "utf16le") +
           ",\"source_byte_count\":" + jint(static_cast<long long>(model.source_bytes.size())) +
           ",\"counts\":{\"vertices\":" + jint(static_cast<long long>(model.vertices.size())) +
           ",\"indices\":" + jint(static_cast<long long>(model.indices.size())) +
           ",\"additional_uvs\":" + jint(static_cast<long long>(model.additional_uv_count)) +
           ",\"materials\":" + jint(static_cast<long long>(model.materials.size())) +
           ",\"textures\":" + jint(static_cast<long long>(model.textures.size())) +
           ",\"bones\":" + jint(static_cast<long long>(model.skeleton.bones.size())) +
           ",\"morphs\":" + jint(static_cast<long long>(model.morphs.size())) +
           ",\"display_frames\":" + jint(static_cast<long long>(model.display_frames.size())) +
           ",\"rigid_bodies\":" + jint(static_cast<long long>(model.rigid_bodies.size())) +
           ",\"joints\":" + jint(static_cast<long long>(model.joints.size())) +
           ",\"soft_bodies\":" + jint(static_cast<long long>(model.soft_bodies.size())) + "}" +
           ",\"bones\":" + bones.str() + ",\"materials\":" + materials.str() + ",\"textures\":" + textures.str() +
           ",\"morphs\":" + morphs.str() + ",\"display_frames\":" + frames.str() + ",\"rigid_bodies\":" +
           rigid_bodies.str() + ",\"joints\":" + joints.str() + ",\"soft_bodies\":" + soft_bodies.str() +
           ",\"motion\":" + jmotion(model.motion) + ",\"warnings\":" + jwarnings(model.warnings) +
           ",\"read_ms\":" + json::number(stats.read_ms) + ",\"parse_ms\":" + json::number(stats.parse_ms) +
           ",\"convert_ms\":" + json::number(stats.convert_ms) + "}";
}

// ---- 文本模式 ----

void text_counts(std::vector<std::string>& log, const ModelInstance& model) {
    char buffer[512];
    std::snprintf(buffer, sizeof(buffer),
                  "model '%s' | %s | vertices %zu | indices %zu | materials %zu | textures %zu | bones %zu | morphs "
                  "%zu | display frames %zu | rigid bodies %zu | joints %zu | soft bodies %zu",
                  model.name.c_str(), model.format.c_str(), model.vertices.size(), model.indices.size(),
                  model.materials.size(), model.textures.size(), model.skeleton.bones.size(), model.morphs.size(),
                  model.display_frames.size(), model.rigid_bodies.size(), model.joints.size(), model.soft_bodies.size());
    log.push_back(log_line(LogLevel::Info, buffer));
}

void text_dump(std::vector<std::string>& log, const ModelInstance& model) {
    char buffer[640];
    for (const auto& bone : model.skeleton.bones) {
        std::snprintf(buffer, sizeof(buffer),
                      "bone[%d] '%s' parent=%d deform_layer=%d deform_after_physics=%s append_parent=%d "
                      "append_ratio=%.4g ik=%s",
                      bone.index, bone.name.c_str(), bone.parent, bone.deform_layer,
                      bone.deform_after_physics ? "yes" : "no", bone.append.parent, bone.append.ratio,
                      bone.ik.enabled ? "yes" : "no");
        log.push_back(log_line(LogLevel::Info, buffer));
        if (bone.ik.enabled) {
            std::snprintf(buffer, sizeof(buffer), "bone[%d] '%s' ik target=%d iterations=%d angle_limit=%.4g links=%zu",
                          bone.index, bone.name.c_str(), bone.ik.target, bone.ik.iteration_count, bone.ik.angle_limit,
                          bone.ik.joint_limits.size());
            log.push_back(log_line(LogLevel::Info, buffer));
        }
    }
    for (std::size_t i = 0; i < model.rigid_bodies.size(); i++) {
        const RigidBody& body = model.rigid_bodies[i];
        std::snprintf(buffer, sizeof(buffer),
                      "rigid_body[%zu] '%s' mode=%s(%d) shape=%s bone=%d mass=%.4g damping=(%.4g,%.4g) friction=%.4g "
                      "restitution=%.4g group=%d mask=0x%04X",
                      i, body.name.c_str(), rigid_body_mode_name(body.mode), static_cast<int>(body.mode),
                      rigid_body_shape_name(body.shape), body.bone, body.mass, body.linear_damping, body.angular_damping,
                      body.friction, body.restitution, body.collision_group, body.collision_mask);
        log.push_back(log_line(LogLevel::Info, buffer));
    }
    for (std::size_t i = 0; i < model.joints.size(); i++) {
        const Joint& joint = model.joints[i];
        std::snprintf(buffer, sizeof(buffer), "joint[%zu] '%s' rigid_body_a=%d rigid_body_b=%d type=%s(%d)", i,
                      joint.name.c_str(), joint.rigid_body_a, joint.rigid_body_b, joint_type_name(joint.type),
                      joint.type_byte);
        log.push_back(log_line(LogLevel::Info, buffer));
    }
    for (const auto& morph : model.morphs) {
        std::snprintf(buffer, sizeof(buffer),
                      "morph '%s' category=%s type=%s vertices=%zu uvs=%zu bones=%zu groups=%zu flips=%zu impulses=%zu "
                      "materials=%zu",
                      morph.name.c_str(), morph_category_name(morph.category), morph_type_name(morph.type),
                      morph.vertices.size(), morph.uvs.size(), morph.bones.size(), morph.groups.size(),
                      morph.flips.size(), morph.impulses.size(), morph.materials.size());
        log.push_back(log_line(LogLevel::Info, buffer));
    }
    for (const auto& frame : model.display_frames) {
        std::snprintf(buffer, sizeof(buffer), "display_frame '%s' special=%s items=%zu", frame.name.c_str(),
                      frame.special ? "yes" : "no", frame.items.size());
        log.push_back(log_line(LogLevel::Info, buffer));
    }
    for (std::size_t i = 0; i < model.soft_bodies.size(); i++) {
        const SoftBody& body = model.soft_bodies[i];
        std::snprintf(buffer, sizeof(buffer), "soft_body[%zu] '%s' anchors=%zu pinned_vertices=%zu shape=%d", i,
                      body.name.c_str(), body.anchors.size(), body.pinned_vertices.size(), body.shape);
        log.push_back(log_line(LogLevel::Info, buffer));
    }
}

void text_motion(std::vector<std::string>& log, const Motion& motion, std::size_t camera_keyframes = 0) {
    if (motion.empty()) {
        log.push_back(log_line(LogLevel::Info, "motion: none (no --motion given)"));
        return;
    }
    char buffer[640];
    std::snprintf(buffer, sizeof(buffer),
                  "motion: bone tracks %zu (keyframes %zu) | morph tracks %zu (keyframes %zu) | camera keyframes %zu | "
                  "IK tracks %zu | max frame %d | target model '%s'",
                  motion.bone_tracks.size(), motion.bone_keyframe_count(), motion.morph_tracks.size(),
                  motion.morph_keyframe_count(),
                  camera_keyframes != 0 ? camera_keyframes : motion.camera_keyframes.size(), motion.ik_tracks.size(),
                  motion.max_frame, motion.target_model_name.c_str());
    log.push_back(log_line(LogLevel::Info, buffer));
    for (const auto& track : motion.bone_tracks) {
        const FrameIndex first = track.keyframes.empty() ? 0 : track.keyframes.front().frame;
        const FrameIndex last = track.keyframes.empty() ? 0 : track.keyframes.back().frame;
        std::snprintf(buffer, sizeof(buffer), "bone_track '%s' keyframes=%zu frames=%d..%d", track.bone_name.c_str(),
                      track.keyframes.size(), static_cast<int>(first), static_cast<int>(last));
        log.push_back(log_line(LogLevel::Info, buffer));
    }
    for (const auto& track : motion.morph_tracks) {
        const FrameIndex first = track.keyframes.empty() ? 0 : track.keyframes.front().frame;
        const FrameIndex last = track.keyframes.empty() ? 0 : track.keyframes.back().frame;
        std::snprintf(buffer, sizeof(buffer), "morph_track '%s' keyframes=%zu frames=%d..%d", track.morph_name.c_str(),
                      track.keyframes.size(), static_cast<int>(first), static_cast<int>(last));
        log.push_back(log_line(LogLevel::Info, buffer));
    }
    for (const auto& track : motion.ik_tracks) {
        std::snprintf(buffer, sizeof(buffer), "ik_track '%s' keyframes=%zu", track.bone_name.c_str(),
                      track.keyframes.size());
        log.push_back(log_line(LogLevel::Info, buffer));
    }
}

OperatorResult fail(const std::string& message) {
    OperatorResult result;
    result.ok = false;
    const std::string line = log_line(LogLevel::Fail, message);
    result.log.push_back(line);
    std::cerr << line << std::endl;   // CLI 只把 log 打到 stdout（src/cli/main.cpp:86）；出错必须在 stderr 留话
    return result;
}

}  // namespace

Operator make_inspect_operator() {
    Operator op;
    op.name = "inspect";
    op.summary = "dump the scene structure of a model (and optionally a motion)";
    op.params = {
        {"model", true, true, "PMX/PMD file to read"},
        {"motion", false, true, "VMD motion file to read (optional)"},
        {"format", false, true, "text (default) or json"},
    };
    op.execute = [](const Params& params) -> OperatorResult {
        const auto model_param = params.find("model");
        if (model_param == params.end() || model_param->second.empty()) {
            return fail("inspect requires --model <pmx>");
        }
        std::string format = "text";
        if (const auto it = params.find("format"); it != params.end()) {
            format = it->second;
        }
        if (format != "text" && format != "json") {
            return fail("unknown --format '" + format + "': expected text or json");
        }

        ModelInstance model;
        std::string error;
        LoadStats stats;
        if (!load_model_file(model_param->second, model, error, &stats)) {
            return fail("cannot read model '" + model_param->second + "': " + error);
        }

        // 相机轨道属场景（CONTEXT.md），所以 VMD 读进来之后它落在场景一侧，不进模型实例的动作。
        mmdm::Motion camera_motion;
        bool has_motion = false;
        MotionLoadStats motion_stats;
        std::string motion_path;
        if (const auto it = params.find("motion"); it != params.end() && !it->second.empty()) {
            motion_path = it->second;
            if (!load_motion_file(motion_path, model, camera_motion, error, &motion_stats)) {
                return fail("cannot read motion '" + motion_path + "': " + error);
            }
            has_motion = true;
        }
        const FrameIndex last_frame = has_motion ? (model.motion.max_frame > camera_motion.max_frame
                                                        ? model.motion.max_frame
                                                        : camera_motion.max_frame)
                                                 : 0;

        OperatorResult result;
        if (format == "json") {
            result.log.push_back("{\"schema\":\"mmdm.inspect/1\",\"models\":[" + jmodel(model, stats) +
                                 "],\"timeline\":{\"fps\":" + jint(kTimelineFPS) + ",\"start\":" +
                                 jint(0) + ",\"end\":" + jint(has_motion ? last_frame : 0) + ",\"frames\":" +
                                 jint(has_motion ? last_frame + 1 : 0) + "},\"motion_source\":" +
                                 json::quote(motion_path) + ",\"camera\":{\"keyframe_count\":" +
                                 jint(static_cast<long long>(camera_motion.camera_keyframes.size())) +
                                 ",\"keyframes\":" + jcamera_list(camera_motion) + "},\"warnings\":" +
                                 jwarnings(model.warnings) + "}");
        } else {
            result.log.push_back(log_line(LogLevel::Info, "inspecting model " + model_param->second));
            result.log.push_back(log_line(LogLevel::Info,
                                          "model bytes " + std::to_string(model.source_bytes.size()) + " | read " +
                                              std::to_string(static_cast<int>(stats.read_ms)) + " ms | nanoem parse " +
                                              std::to_string(static_cast<int>(stats.parse_ms)) + " ms | convert " +
                                              std::to_string(static_cast<int>(stats.convert_ms)) + " ms"));
            text_counts(result.log, model);
            text_dump(result.log, model);
            text_motion(result.log, model.motion, camera_motion.camera_keyframes.size());
            if (has_motion) {
                char buffer[512];
                std::snprintf(buffer, sizeof(buffer),
                              "motion file '%s' parsed in %.1f ms (read %.1f ms) | camera keyframes %zu",
                              motion_path.c_str(), motion_stats.total_ms(), motion_stats.read_ms,
                              camera_motion.camera_keyframes.size());
                result.log.push_back(log_line(LogLevel::Info, buffer));
                for (const auto& keyframe : camera_motion.camera_keyframes) {
                    std::snprintf(buffer, sizeof(buffer),
                                  "camera_keyframe frame=%d distance=%.4g look_at=(%.4g,%.4g,%.4g) fov=%d",
                                  static_cast<int>(keyframe.frame), keyframe.distance, keyframe.look_at.x,
                                  keyframe.look_at.y, keyframe.look_at.z, keyframe.fov);
                    result.log.push_back(log_line(LogLevel::Info, buffer));
                }
            }
            for (const auto& warning : model.warnings) {
                result.log.push_back(log_line(LogLevel::Warn, warning.code + ": " + warning.message));
            }
            result.log.push_back(log_line(LogLevel::Ok, "inspect"));
        }
        result.ok = true;
        return result;
    };
    return op;
}

}  // namespace mmdm

namespace {
const bool k_inspect_registered = mmdm::add_operator(mmdm::make_inspect_operator());
}  // namespace
