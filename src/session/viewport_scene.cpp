#include "session/viewport_scene.h"
#include "core/env.h"

#include "cpu_render/bone_overlay.h"
#include "eval/skeleton_evaluator.h"
#include "session/phase_ledger.h"
#include "session/selection.h"
#include "session/timeline.h"
#include "io/json_writer.h"
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "report/digest.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>

namespace mmdm {
namespace gui {
namespace {

constexpr const char *kCorruptEnv = "MMDM_VIEWPORT_CORRUPT_VERTEX";
constexpr const char *kPoseIdentityEnv = "MMDM_VIEWPORT_POSE_IDENTITY";

std::string jvec3(const Vec3 &value) {
    return "[" + json::number(value.x) + "," + json::number(value.y) + "," + json::number(value.z) + "]";
}

std::string jquat(const Vec4 &value) {
    return "[" + json::number(value.x) + "," + json::number(value.y) + "," + json::number(value.z) + "," +
           json::number(value.w) + "]";
}

std::string jfloats(const float *values, int count) {
    std::string out = "[";
    for (int i = 0; i < count; i++) {
        if (i != 0)
            out += ",";
        out += json::number(values[i]);
    }
    out += "]";
    return out;
}

std::string jmatrix(const Mat4 &matrix) {
    std::string out = "[";
    for (int i = 0; i < 16; i++) {
        if (i != 0)
            out += ",";
        out += json::number(matrix.m[i]);
    }
    out += "]";
    return out;
}

Mat4 instance_matrix(const InstanceTransform &transform) {
    const InstanceTransformBasis basis = instance_transform_basis(transform);
    Mat4 matrix;
    for (int row = 0; row < 3; row++) {
        for (int col = 0; col < 3; col++) {
            matrix.m[row * 4 + col] = basis.rotation[row * 3 + col];
        }
    }
    matrix.m[3] = basis.translation.x;
    matrix.m[7] = basis.translation.y;
    matrix.m[11] = basis.translation.z;
    return matrix;
}

struct CorruptSpec {
    bool ok = true;
    bool present = false;
    std::size_t instance = 0;
    std::size_t vertex = 0;
    Vec3 delta;
    std::string error;
};

bool parse_size(const std::string &text, std::size_t *out) {
    if (text.empty())
        return false;
    char *end = nullptr;
    const unsigned long long value = std::strtoull(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0')
        return false;
    *out = static_cast<std::size_t>(value);
    return true;
}

bool parse_float(const std::string &text, float *out) {
    if (text.empty())
        return false;
    char *end = nullptr;
    const float value = std::strtof(text.c_str(), &end);
    if (end == nullptr || *end != '\0')
        return false;
    *out = value;
    return true;
}

CorruptSpec parse_corrupt_vertex(const std::string &text) {
    CorruptSpec spec;
    if (text.empty())
        return spec;
    spec.present = true;
    const std::string syntax = "syntax <instance>:<vertex>:<dx>,<dy>,<dz> (for example 0:17:100,0,0)";
    const std::size_t first = text.find(':');
    const std::size_t second = first == std::string::npos ? std::string::npos : text.find(':', first + 1);
    if (first == std::string::npos || second == std::string::npos) {
        spec.ok = false;
        spec.error =
            std::string("[FAIL] viewport: $") + kCorruptEnv + "='" + text + "' does not contain two ':' - " + syntax;
        return spec;
    }
    const std::string head = text.substr(0, first);
    const std::string index = text.substr(first + 1, second - first - 1);
    const std::string tail = text.substr(second + 1);
    if (!parse_size(head, &spec.instance) || !parse_size(index, &spec.vertex)) {
        spec.ok = false;
        spec.error = std::string("[FAIL] viewport: $") + kCorruptEnv + "='" + text +
                     "' has a non-decimal instance/vertex number - " + syntax;
        return spec;
    }
    const std::size_t c1 = tail.find(',');
    const std::size_t c2 = c1 == std::string::npos ? std::string::npos : tail.find(',', c1 + 1);
    if (c1 == std::string::npos || c2 == std::string::npos) {
        spec.ok = false;
        spec.error = std::string("[FAIL] viewport: $") + kCorruptEnv + "='" + text +
                     "' has a delta that is not three comma-separated floating point numbers - " + syntax;
        return spec;
    }
    if (!parse_float(tail.substr(0, c1), &spec.delta.x) ||
        !parse_float(tail.substr(c1 + 1, c2 - c1 - 1), &spec.delta.y) ||
        !parse_float(tail.substr(c2 + 1), &spec.delta.z)) {
        spec.ok = false;
        spec.error = std::string("[FAIL] viewport: $") + kCorruptEnv + "='" + text +
                     "' has a component of the delta that is not a number - " + syntax;
        return spec;
    }
    for (const float component : {spec.delta.x, spec.delta.y, spec.delta.z}) {
        if (!(component == component)) {
            spec.ok = false;
            spec.error =
                std::string("[FAIL] viewport: $") + kCorruptEnv + "='" + text + "' has a NaN in the delta - " + syntax;
            return spec;
        }
    }
    return spec;
}

std::string sha256_of_instance_vertices(const ViewportScene &scene) {
    DigestBuilder digest;
    for (const ViewportInstanceData &data : scene.instances) {
        digest.floats(data.vertices.data(), data.vertices.size());
    }
    return digest.hex();
}

std::string sha256_of_instance_indices(const ViewportScene &scene) {
    DigestBuilder digest;
    for (const ViewportInstanceData &data : scene.instances) {
        digest.u32(data.indices.data(), data.indices.size());
    }
    return digest.hex();
}

std::size_t next_asset_geometry_id() {
    static std::size_t counter = 0;
    return ++counter;
}

AssetIdentity asset_identity_of(const ModelInstance &instance) {
    AssetIdentity identity;
    identity.source_path = instance.source_path;
    identity.source_bytes = instance.source_bytes.size();
    identity.vertices = instance.vertices.size();
    identity.indices = instance.indices.size();
    identity.materials = instance.materials.size();
    return identity;
}

void build_material_segments(const ModelInstance &instance, std::vector<cpu_render::MaterialSegment> *segments) {
    segments->resize(instance.materials.size());
    std::uint32_t offset = 0;
    for (std::size_t m = 0; m < instance.materials.size(); m++) {
        const Material &material = instance.materials[m];
        cpu_render::MaterialSegment &segment = (*segments)[m];
        segment.name = material.name;
        segment.index_offset = offset;
        segment.index_count = material.vertex_index_count;
        segment.diffuse[0] = material.diffuse.x;
        segment.diffuse[1] = material.diffuse.y;
        segment.diffuse[2] = material.diffuse.z;
        segment.diffuse[3] = material.diffuse.w;
        segment.ambient[0] = material.ambient.x;
        segment.ambient[1] = material.ambient.y;
        segment.ambient[2] = material.ambient.z;
        segment.specular[0] = material.specular.x;
        segment.specular[1] = material.specular.y;
        segment.specular[2] = material.specular.z;
        segment.specular_power = material.specular_power;
        segment.edge_colour[0] = material.edge_color.x;
        segment.edge_colour[1] = material.edge_color.y;
        segment.edge_colour[2] = material.edge_color.z;
        segment.edge_size = material.edge_size;
        segment.diffuse_texture = material.diffuse_texture;
        segment.sphere_texture = material.sphere_texture;
        segment.toon_texture = material.toon_texture;
        segment.sphere_mode = material.sphere_mode;
        segment.toon_is_shared = material.toon_is_shared;
        segment.culling_disabled = material.culling_disabled;
        segment.edge_enabled = material.edge_enabled;
        offset += material.vertex_index_count;
    }
}

void write_vertex_stream(VertexStreamPool &pool, std::shared_ptr<std::vector<float>> &buffer,
                         const ModelInstance &instance, const std::vector<Vec3> &positions,
                         const std::vector<Vec3> &normals) {
    ++pool.writes;
    //   不变量：会话不许写一块别人还拿着的那一块（视口手里那份就是"已经交出去的"）。这一格量它。
    if (buffer.use_count() > 1)
        ++pool.writes_on_a_held_buffer;
    //   尺寸不变就原地覆写：这一块缓冲是常驻的那一份，不每拍重新分配。
    buffer->resize(positions.size() * cpu_render::kViewportVertexFloats);
    float *out = buffer->data();
    for (std::size_t v = 0; v < positions.size(); v++) {
        float *vertex = out + v * cpu_render::kViewportVertexFloats;
        vertex[0] = positions[v].x;
        vertex[1] = positions[v].y;
        vertex[2] = positions[v].z;
        vertex[3] = normals[v].x;
        vertex[4] = normals[v].y;
        vertex[5] = normals[v].z;
        // 求值器只产出位置与法线：uv 是资产自带的，这里不做任何变形。
        vertex[6] = instance.vertices[v].texcoord.x;
        vertex[7] = instance.vertices[v].texcoord.y;
    }
}

bool fill_instance_data(std::size_t index, const ModelInstance &instance, const AssetGeometryRef &geometry,
                        const VertexStream &vertices, const std::vector<Vec3> &positions,
                        const std::vector<Vec3> &normals, ViewportInstanceData *data, std::string *error) {
    if (positions.size() != instance.vertices.size() || normals.size() != positions.size()) {
        *error = "[FAIL] viewport: instance " + std::to_string(index) +
                 " has a skinned result whose vertex count differs from the asset (the asset has " +
                 std::to_string(instance.vertices.size()) + " vertices, skinned positions " +
                 std::to_string(positions.size()) + ", normals " + std::to_string(normals.size()) +
                 "): refuse to upload half a geometry";
        return false;
    }
    if (geometry->indices.size() % 3 != 0) {
        *error = "[FAIL] viewport: instance " + std::to_string(index) + " has an index count " +
                 std::to_string(geometry->indices.size()) +
                 " that is not a multiple of 3 (PMX triangle indices must be): refuse to upload it as a TriangleList";
        return false;
    }
    data->index = index;
    data->name = instance.name + " #" + std::to_string(index);
    data->transform = instance.transform;
    data->model_matrix = instance_matrix(instance.transform);
    data->vertices = vertices;
    data->geometry = geometry;
    data->indices = IndexStream(geometry->indices.data(), geometry->indices.size());
    data->materials = MaterialSegments(geometry->materials.data(), geometry->materials.size());
    data->model_path = instance.source_path;
    data->textures.reserve(instance.textures.size());
    for (const Texture &texture : instance.textures)
        data->textures.push_back(texture.path);
    data->vertex_count = positions.size();
    data->triangle_count = geometry->indices.size() / 3;
    return true;
}

//   这一层点名"被滤掉的那几根"时最多写几个名字（与别处那份点名清单同一个上限）；再多就说还剩几根。
constexpr std::size_t kLeftOutNameCap = 16;

std::string left_out_names_text(const std::vector<std::string> &names) {
    std::string text;
    for (std::size_t at = 0; at < names.size(); at++) {
        if (at == kLeftOutNameCap) {
            text += ",...(+";
            text += std::to_string(names.size() - kLeftOutNameCap);
            text += " more)";
            break;
        }
        if (!text.empty())
            text += ", ";
        text += names[at];
    }
    return text;
}

//   骨骼叠加层：从这一份姿态里取出每根骨的世界位置（骨的世界矩阵原点就是它的关节）、它朝子骨的方向、它能不能
//   平移、带不带 IK，再按这个关节那个深度把"屏幕上的逻辑像素"换成世界长度交给 cpu_render 那一处唯一的生成处；
//   它自己说这一层有多少顶点、超没超上限、标成选中的有几根、中心点与骨线各画了几个。
//   只画选中的那一个模型。进这一层的只有操作得动的骨（可见 / 可操作 / 不是物理骨骼，读的是拾取那同一处规则），
//   其余按名留在读数里。
std::string colour_text(const float *colour) {
    const auto channel = [](float value) { return static_cast<long long>(std::lround(value * 255.0f)); };
    return "(" + std::to_string(channel(colour[0])) + ", " + std::to_string(channel(colour[1])) + ", " +
           std::to_string(channel(colour[2])) + ")";
}

void fill_the_bone_overlay(ViewportScene *scene, std::size_t model_index, const ModelInstance &model,
                           const ModelEvaluation &evaluation, const std::vector<int> &selected_bones, int main_bone,
                           int width, int height, float device_pixel_ratio) {
    const std::vector<Bone> &bones = model.skeleton.bones;
    const auto joint_of = [&evaluation](std::size_t bone) {
        const Mat4 &world = bone < evaluation.bones.size() ? evaluation.bones[bone].world : Mat4();
        return mat4_transform_point(world, Vec3{});
    };
    std::vector<int> entry_of_bone(bones.size(), -1);
    std::vector<cpu_render::BoneOverlayBone> entries;
    std::vector<std::string> left_out;
    for (std::size_t at = 0; at < bones.size(); at++) {
        if (!the_bone_can_be_handled(model, at)) {
            left_out.push_back(bones[at].name);
            continue;
        }
        entry_of_bone[at] = static_cast<int>(entries.size());
        cpu_render::BoneOverlayBone entry;
        entry.joint = joint_of(at);
        entry.movable = bones[at].movable;
        entry.ik = bones[at].ik.enabled;
        entries.push_back(entry);
    }
    const Mat4 &view = scene->matrices.view;
    const Mat4 &projection = scene->matrices.projection;
    for (std::size_t at = 0; at < bones.size(); at++) {
        if (entry_of_bone[at] < 0)
            continue;
        const Bone &bone = bones[at];
        cpu_render::BoneOverlayBone &entry = entries[static_cast<std::size_t>(entry_of_bone[at])];
        //   尺寸只按像素给：这个关节那个深度上一个像素有多长，标记与骨线就有多长，于是相机远近不改它们的大小。
        float world_per_pixel = 0.0f;
        if (world_per_pixel_at(view, projection, height, entry.joint, &world_per_pixel, nullptr)) {
            entry.marker_radius = cpu_render::kBoneMarkerRadiusLogicalPixels * world_per_pixel;
            entry.stroke = cpu_render::kBoneMarkerStrokeLogicalPixels * world_per_pixel;
            entry.inner_radius = cpu_render::kBoneMarkerInnerRadiusLogicalPixels * world_per_pixel;
            entry.line_length = cpu_render::kBoneMarkerDirectionLogicalPixels * world_per_pixel;
        }
        //   骨线朝子骨：PMX 的"连接骨"就是子骨；没有它时用骨架空间里的那个连接偏移；两个都没有就用它自己的朝向。
        Vec3 direction{};
        if (bone.has_connection_bone && bone.connection_bone >= 0 &&
            static_cast<std::size_t>(bone.connection_bone) < bones.size()) {
            direction = joint_of(static_cast<std::size_t>(bone.connection_bone)) - entry.joint;
        } else {
            const Mat4 &world = at < evaluation.bones.size() ? evaluation.bones[at].world : Mat4();
            direction = mat4_transform_direction(world, bone.connection_offset);
            if (!(dot(direction, direction) > 1e-12f))
                direction = mat4_transform_direction(world, Vec3{0.0f, 1.0f, 0.0f});
        }
        const float reach = dot(direction, direction);
        if (reach > 1e-12f)
            entry.direction = direction * (1.0f / std::sqrt(reach));
    }
    std::vector<int> drawn_selected;
    for (const int bone : selected_bones) {
        if (bone >= 0 && static_cast<std::size_t>(bone) < bones.size() && entry_of_bone[bone] >= 0)
            drawn_selected.push_back(entry_of_bone[bone]);
    }
    cpu_render::BoneOverlayRequest request;
    request.bones = entries.data();
    request.count = entries.size();
    request.selected = drawn_selected.data();
    request.selected_count = drawn_selected.size();
    const bool the_main_is_drawn =
        main_bone >= 0 && static_cast<std::size_t>(main_bone) < bones.size() && entry_of_bone[main_bone] >= 0;
    //   相机的右轴与上轴：视图矩阵头两行就是这两根轴在世界里的方向，标记就画在它们张成的平面里。
    request.camera_right = normalize(Vec3{mat4_at(view, 0, 0), mat4_at(view, 0, 1), mat4_at(view, 0, 2)});
    request.camera_up = normalize(Vec3{mat4_at(view, 1, 0), mat4_at(view, 1, 1), mat4_at(view, 1, 2)});
    const cpu_render::BoneOverlay overlay = cpu_render::bone_overlay_of(request);
    scene->bone_overlay_drawn_bones = entries.size();
    scene->bone_overlay_filtered_bones = left_out.size();
    scene->bone_overlay_vertices = overlay.vertices;
    scene->bone_overlay_budget = overlay.budget;
    scene->bone_overlay_selected_bones = overlay.selected;
    scene->bone_overlay_selected_bone = the_main_is_drawn ? main_bone : -1;
    const float device_pixels = overlay.marker_pixels * device_pixel_ratio;
    scene->log.push_back(
        "[INFO] viewport: bone overlay of model #" + std::to_string(model_index) + ": bones " +
        std::to_string(entries.size() + left_out.size()) + ", drawn " + std::to_string(entries.size()) + ", filtered " +
        std::to_string(left_out.size()) + ", circles " + std::to_string(overlay.circles) + ", squares " +
        std::to_string(overlay.squares) + ", line vertices " + std::to_string(overlay.vertices) + ", budget " +
        std::to_string(overlay.budget) + ", selected " + std::to_string(overlay.selected) + ", main bone " +
        std::to_string(scene->bone_overlay_selected_bone) + ", marker radius " + json::number(overlay.marker_pixels) +
        " logical px (" + json::number(device_pixels) + " device px at device pixel ratio " +
        json::number(device_pixel_ratio) + "), stroke " + json::number(overlay.stroke_pixels) +
        " logical px, inner radius " + json::number(overlay.inner_pixels) + " logical px, marker colour " +
        colour_text(cpu_render::kBoneJointColour) + ", selected colour " +
        colour_text(cpu_render::kBoneSelectedColour) + ", ik colour " + colour_text(cpu_render::kBoneIkFillColour) +
        ", centre solids " + std::to_string(overlay.solids) + ", direction lines " +
        std::to_string(overlay.directions) + ", ik fills " + std::to_string(overlay.ik_fills) + ", circle chord " +
        json::number(overlay.chord_ratio) + " of the radius");
    if (!left_out.empty()) {
        scene->log.push_back("[INFO] viewport: the bone overlay left out " + std::to_string(left_out.size()) + " of " +
                             std::to_string(bones.size()) +
                             " bone(s) (invisible, not handleable, or driven by a physics rigid body): " +
                             left_out_names_text(left_out));
    }
    if (!overlay.refusal.empty()) {
        scene->log.push_back("[WARN] viewport: " + overlay.refusal);
        return;
    }
    scene->bones = overlay.segments;
}

void fill_camera(ViewportScene *scene, const SessionCamera &session_camera, float aspect) {
    scene->camera = session_camera.camera;
    scene->camera_source = session_camera.source;
    scene->camera_from_track = session_camera.from_track;
    scene->matrices = camera_view_projection(scene->camera, aspect);
}

ViewportBatchIdentity identity_of(const ViewportScene &scene, const std::string &preview, long long sequence,
                                  long long edit_version) {
    ViewportBatchIdentity identity;
    identity.frame = scene.frame;
    identity.start_frame = scene.start_frame;
    identity.preview = preview;
    identity.sequence = sequence;
    identity.edit_version = edit_version;
    for (const ViewportInstanceData &data : scene.instances) {
        identity.instances++;
        identity.vertices += data.vertex_count;
        identity.indices += data.indices.size();
    }
    return identity;
}

}

std::string viewport_pose_identity(const TimelineSession &session) {
    //   这一条注入只为反证：把姿态身份恒等成"没变"，装配就一直跳过蒙皮，画面会停住
    //   （默认空 = 不注入，报的是这一份姿态自己的身份）。
    const char *injected = mmdm::environment(kPoseIdentityEnv);
    if (injected != nullptr && std::strcmp(injected, "stuck") == 0)
        return "stuck";
    return "frame:" + std::to_string(session.display_frame()) + "/edit:" + std::to_string(session.edit_version()) +
           "/content:" + std::to_string(session.content_sequence());
}

std::shared_ptr<std::vector<float>> &VertexStreamPool::take() {
    for (std::shared_ptr<std::vector<float>> &buffer : buffers_) {
        if (buffer.use_count() == 1)
            return buffer;
    }
    buffers_.push_back(std::make_shared<std::vector<float>>());
    ++allocations;
    return buffers_.back();
}

bool AssetIdentity::same_as(const AssetIdentity &other) const {
    return source_path == other.source_path && source_bytes == other.source_bytes && vertices == other.vertices &&
           indices == other.indices && materials == other.materials;
}

std::string AssetIdentity::text() const {
    return "path:" + source_path + "/bytes:" + std::to_string(source_bytes) + "/vertices:" + std::to_string(vertices) +
           "/indices:" + std::to_string(indices) + "/materials:" + std::to_string(materials);
}

AssetGeometryRef AssetGeometryCache::geometry_for(const ModelInstance &model) {
    const AssetIdentity wanted = asset_identity_of(model);
    if (geometry_ && identity_.same_as(wanted)) {
        reused_ = true;
        return geometry_;
    }
    auto geometry = std::make_shared<AssetGeometry>();
    geometry->id = next_asset_geometry_id();
    geometry->indices = model.indices;
    build_material_segments(model, &geometry->materials);
    geometry_ = geometry;
    identity_ = wanted;
    reused_ = false;
    return geometry_;
}

std::size_t ViewportAssembly::vertex_buffer_writes() const {
    std::size_t total = 0;
    for (const VertexStreamPool &pool : vertex_pools)
        total += pool.writes;
    return total;
}

std::size_t ViewportAssembly::vertex_buffer_allocations() const {
    std::size_t total = 0;
    for (const VertexStreamPool &pool : vertex_pools)
        total += pool.allocations;
    return total;
}

std::size_t ViewportAssembly::vertex_buffer_writes_on_a_held_buffer() const {
    std::size_t total = 0;
    for (const VertexStreamPool &pool : vertex_pools)
        total += pool.writes_on_a_held_buffer;
    return total;
}

std::string ViewportBatchIdentity::text() const {
    return "frame:" + std::to_string(frame) + "/start:" + std::to_string(start_frame) + "/preview:" + preview +
           "/sequence:" + std::to_string(sequence) + "/edit:" + std::to_string(edit_version) +
           "/instances:" + std::to_string(instances) + "/vertices:" + std::to_string(vertices) +
           "/indices:" + std::to_string(indices);
}

std::string viewport_instance_vertex_sha256(const ViewportInstanceData &data) {
    return sha256_of_floats(data.vertices.data(), data.vertices.size());
}

std::string viewport_instance_index_sha256(const ViewportInstanceData &data) {
    return sha256_of_u32(data.indices.data(), data.indices.size());
}

std::string viewport_scene_digest(const ViewportScene &scene) {
    DigestBuilder digest;
    for (const ViewportInstanceData &data : scene.instances) {
        digest.floats(data.vertices.data(), data.vertices.size());
    }
    for (const ViewportInstanceData &data : scene.instances) {
        digest.u32(data.indices.data(), data.indices.size());
    }
    return digest.hex();
}

ViewportScene build_viewport_scene(const ViewportSceneRequest &request) {
    ViewportScene scene;
    scene.start_frame = request.start_frame;
    scene.frame = request.frame;
    scene.aspect = (request.width > 0 && request.height > 0)
                       ? static_cast<float>(request.width) / static_cast<float>(request.height)
                       : 1.6f;

    if (request.model_path.empty()) {
        scene.error =
            "[FAIL] viewport: --model <pmx> is required (the geometry of the viewport comes from the evaluator's own skinning result,"
            " without a model there is no geometry)";
        return scene;
    }

    std::string error;
    ModelInstance model;
    LoadStats load_stats;
    if (!load_model_file(request.model_path, model, error, &load_stats)) {
        scene.error = "[FAIL] viewport: cannot read model '" + request.model_path + "':" + error;
        return scene;
    }

    Motion camera_motion;
    std::string camera_source = "vmd-key-defaults";
    if (!request.motion_path.empty()) {
        MotionLoadStats motion_stats;
        std::string motion_error;
        if (!load_motion_file(request.motion_path, model, camera_motion, motion_error, &motion_stats)) {
            scene.error = "[FAIL] viewport: cannot read motion '" + request.motion_path + "':" + motion_error;
            return scene;
        }
        if (!camera_motion.camera_keyframes.empty())
            camera_source = "motion(" + request.motion_path + ")";
        scene.log.push_back("[INFO] viewport: motion '" + request.motion_path + "' parsed in " +
                            std::to_string(motion_stats.total_ms()) + " ms | camera keyframes " +
                            std::to_string(camera_motion.camera_keyframes.size()));
    }
    if (!request.camera_path.empty()) {
        ModelInstance camera_host;
        Motion loaded_camera;
        MotionLoadStats camera_stats;
        std::string camera_error;
        if (!load_motion_file(request.camera_path, camera_host, loaded_camera, camera_error, &camera_stats)) {
            scene.error =
                "[FAIL] viewport: cannot read the camera motion '" + request.camera_path + "':" + camera_error;
            return scene;
        }
        if (loaded_camera.camera_keyframes.empty()) {
            scene.error =
                "[FAIL] viewport: --camera '" + request.camera_path +
                "' contains no camera key at all (this is not no-camera, the file simply carries no camera track)"
                ": refuse to silently switch to another camera source.";
            return scene;
        }
        camera_motion = loaded_camera;
        camera_source = "camera(" + request.camera_path + ")";
        scene.log.push_back("[INFO] viewport: camera motion '" + request.camera_path + "' camera keyframes " +
                            std::to_string(loaded_camera.camera_keyframes.size()));
    }

    constexpr std::size_t kInstanceCount = 2;
    std::vector<InstanceTransform> transforms(kInstanceCount);
    if (!request.instances_spec.empty()) {
        const std::string parse_error = instance_transform_parse(request.instances_spec, kInstanceCount, transforms);
        if (!parse_error.empty()) {
            scene.error =
                "[FAIL] viewport: --instances '" + request.instances_spec + "' failed to parse:" + parse_error;
            return scene;
        }
    }

    Scene world;
    for (std::size_t i = 0; i < kInstanceCount; i++) {
        world.models.push_back(model);
        world.models[i].transform = transforms[i];
    }
    world.timeline.start = static_cast<FrameIndex>(request.start_frame);
    world.timeline.end = static_cast<FrameIndex>(request.frame);
    world.timeline.fps = kTimelineFPS;

    for (std::size_t i = 0; i < kInstanceCount; i++) {
        scene.log.push_back("[INFO] viewport: instance " + std::to_string(i) + " transform " +
                            instance_transform_text(transforms[i]));
    }

    const CorruptSpec corrupt = parse_corrupt_vertex(request.corrupt_vertex);
    if (!corrupt.ok) {
        scene.error = corrupt.error;
        return scene;
    }
    if (corrupt.present) {
        scene.log.push_back(
            std::string("[WARN] viewport: $") + kCorruptEnv + "='" + request.corrupt_vertex +
            "' is injected: instance " + std::to_string(corrupt.instance) + ", the " + std::to_string(corrupt.vertex) +
            "-th skinned vertex += (" + std::to_string(corrupt.delta.x) + ", " + std::to_string(corrupt.delta.y) +
            ", " + std::to_string(corrupt.delta.z) +
            "). This is a TEST INJECTION (counter-proof: perturbing one skinned vertex must go red), not a normal path.");
    }

    SkeletonEvaluator evaluator(nullptr, 1, std::string());
    for (long long frame = request.start_frame; frame <= request.frame; frame++) {
        evaluator.evaluate(world, static_cast<FrameIndex>(frame));
    }
    for (const EvalWarning &warning : evaluator.warnings()) {
        scene.log.push_back("[WARN] " + warning.code + ": " + warning.message);
    }

    const std::vector<ModelEvaluation> &results = evaluator.results();
    if (results.size() != kInstanceCount) {
        scene.error = "[FAIL] viewport: the evaluator gave results for " + std::to_string(results.size()) +
                      " instances, expected " + std::to_string(kInstanceCount);
        return scene;
    }

    AssetGeometryCache assets;
    std::vector<VertexStreamPool> vertex_pools;
    for (std::size_t i = 0; i < kInstanceCount; i++) {
        evaluator.skin(world, i);
        const std::vector<ModelEvaluation> &after = evaluator.results();
        const std::vector<Vec3> &positions = after[i].skinned_positions;
        const std::vector<Vec3> &normals = after[i].skinned_normals;
        const ModelInstance &instance = world.models[i];

        ViewportInstanceData data;

        std::vector<Vec3> vertex_positions = positions;
        if (corrupt.present && corrupt.instance == i) {
            if (corrupt.vertex >= vertex_positions.size()) {
                scene.error = "[FAIL] viewport: $" + std::string(kCorruptEnv) + " names the vertex number " +
                              std::to_string(corrupt.vertex) + " which is out of range (instance " + std::to_string(i) +
                              " has only " + std::to_string(vertex_positions.size()) + " vertices)";
                return scene;
            }
            Vec3 &target = vertex_positions[corrupt.vertex];
            target.x += corrupt.delta.x;
            target.y += corrupt.delta.y;
            target.z += corrupt.delta.z;
        }

        const AssetGeometryRef geometry = assets.geometry_for(instance);
        if (vertex_pools.size() <= i)
            vertex_pools.resize(i + 1);
        std::shared_ptr<std::vector<float>> &buffer = vertex_pools[i].take();
        write_vertex_stream(vertex_pools[i], buffer, instance, vertex_positions, normals);

        std::string fill_error;
        if (!fill_instance_data(i, instance, geometry, VertexStream(buffer), vertex_positions, normals, &data,
                                &fill_error)) {
            scene.error = fill_error;
            return scene;
        }
        scene.vertex_bytes += data.vertices.size() * sizeof(float);
        scene.index_bytes += data.indices.size() * sizeof(std::uint32_t);
        scene.instances.push_back(std::move(data));
    }
    scene.asset_geometry_id = assets.id();
    scene.asset_geometry_reused = assets.reused();
    scene.asset = assets.identity();

    const SessionCamera session_camera =
        session_camera_at(camera_motion.camera_keyframes, camera_source, static_cast<FrameIndex>(request.frame));
    if (!session_camera.from_track) {
        scene.log.push_back(
            "[WARN] viewport: this motion has NOT ONE camera key, so the viewport uses the VMD camera KEY DEFAULTS"
            " (nanoem document.c:549-556: look_at=(0,10,0) angle=0 distance=-45 fov=30 "
            " perspective=true). This is not a default camera that was read, it is no camera that was read -"
            " the camera_source field and this line both say so.");
    }
    fill_camera(&scene, session_camera, scene.aspect);
    scene.camera_matrix_sha256 = session_camera_matrix_sha256(scene.camera, scene.aspect);

    //   骨骼叠加层只画选中的那一个模型：这一条数据路径没有选中项，所以它是第 0 份实例、没有一个高亮的骨。
    //   它排在相机之后：那些标记画在相机的右轴与上轴张成的平面里。
    if (request.bones)
        fill_the_bone_overlay(&scene, 0, world.models[0], results[0], std::vector<int>(), -1, request.width,
                              request.height, 1.0f);

    scene.identity = identity_of(scene, "data-path", 0, 0).text();

    scene.log.push_back("[INFO] viewport: model '" + model.name + "' (" + std::to_string(model.vertices.size()) +
                        " vertices, " + std::to_string(model.skeleton.bones.size()) + " bones) x " +
                        std::to_string(kInstanceCount) + " instances, frames " + std::to_string(request.start_frame) +
                        ".." + std::to_string(request.frame) + ", skin=SkeletonEvaluator::skin (read " +
                        std::to_string(load_stats.total_ms()) + " ms)");
    scene.log.push_back(
        "[INFO] viewport: camera source=" + scene.camera_source +
        " from_track=" + (scene.camera_from_track ? "true" : "false") + " frame=" + std::to_string(scene.camera.frame) +
        " look_at=" + jvec3(scene.camera.look_at) + " angle=" + jvec3(scene.camera.angle) +
        " distance=" + json::number(scene.camera.distance) + " fov=" + json::number(scene.camera.fov_degrees) +
        " perspective=" + (scene.camera.perspective ? "true" : "false") + " eye=" + jvec3(scene.camera.eye) +
        " aspect=" + json::number(scene.aspect) + " camera_matrix_sha256=" + scene.camera_matrix_sha256 +
        " (the viewport and the pick use the same session camera; this identity is the one reconciled against the pick)");
    scene.log.push_back(std::string("[INFO] viewport: vertex format=") + cpu_render::kViewportVertexFormat +
                        " stride=" + std::to_string(cpu_render::kViewportVertexStride) + " bytes, vertices " +
                        std::to_string(scene.vertex_bytes / sizeof(float) / cpu_render::kViewportVertexFloats) +
                        " + indices " + std::to_string(scene.index_bytes / sizeof(std::uint32_t)) + " (" +
                        std::to_string(scene.vertex_bytes) + " + " + std::to_string(scene.index_bytes) +
                        " bytes), identity=" + scene.identity);

    scene.ok = true;
    return scene;
}

std::string viewport_scene_json(const ViewportScene &scene, const ViewportSceneRequest &request) {
    std::string out;
    out += "{\n";
    out += "  \"schema\": \"mmdm_gui.viewport.dump/2\",\n";
    out += "  \"model\": " + json::quote(request.model_path) + ",\n";
    out += "  \"motion\": " + json::quote(request.motion_path) + ",\n";
    out += "  \"camera_motion\": " + json::quote(request.camera_path) + ",\n";
    out += "  \"frame\": " + json::integer(scene.frame) + ",\n";
    out += "  \"start_frame\": " + json::integer(scene.start_frame) + ",\n";
    out += "  \"aspect\": " + json::number(scene.aspect) + ",\n";
    out += "  \"vertex_format\": " + json::quote(cpu_render::kViewportVertexFormat) + ",\n";
    out += "  \"vertex_stride_bytes\": " + json::integer(cpu_render::kViewportVertexStride) + ",\n";
    out += "  \"instance_count\": " + json::integer(static_cast<long long>(scene.instances.size())) + ",\n";
    out += "  \"camera_source\": " + json::quote(scene.camera_source) + ",\n";
    out += "  \"camera_from_track\": " + std::string(scene.camera_from_track ? "true" : "false") + ",\n";
    out += "  \"camera_matrix_sha256\": " + json::quote(scene.camera_matrix_sha256) + ",\n";
    out += "  \"camera\": {";
    out += "\"frame\": " + json::integer(scene.camera.frame);
    out += ", \"look_at\": " + jvec3(scene.camera.look_at);
    out += ", \"angle\": " + jvec3(scene.camera.angle);
    out += ", \"distance\": " + json::number(scene.camera.distance);
    out += ", \"fov\": " + json::number(scene.camera.fov_degrees);
    out += ", \"perspective\": ";
    out += scene.camera.perspective ? "true" : "false";
    out += ", \"eye\": " + jvec3(scene.camera.eye);
    out += "},\n";
    out += "  \"view\": " + jmatrix(scene.matrices.view) + ",\n";
    out += "  \"projection\": " + jmatrix(scene.matrices.projection) + ",\n";
    out += "  \"instances\": [";
    for (std::size_t i = 0; i < scene.instances.size(); i++) {
        const ViewportInstanceData &data = scene.instances[i];
        if (i != 0)
            out += ",";
        out += "\n    {\"index\": " + json::integer(static_cast<long long>(data.index));
        out += ", \"name\": " + json::quote(data.name);
        out += ", \"transform\": " + json::quote(instance_transform_text(data.transform));
        out += ", \"rotation_quat\": " + jquat(data.transform.rotation);
        out += ", \"translation\": " + jvec3(data.transform.translation);
        out += ", \"model_matrix\": " + jmatrix(data.model_matrix);
        out += ", \"vertex_count\": " + json::integer(static_cast<long long>(data.vertex_count));
        out += ", \"triangle_count\": " + json::integer(static_cast<long long>(data.triangle_count));
        out += ", \"index_count\": " + json::integer(static_cast<long long>(data.indices.size()));
        out += ", \"vertex_bytes_sha256\": " + json::quote(viewport_instance_vertex_sha256(data));
        out += ", \"index_bytes_sha256\": " + json::quote(viewport_instance_index_sha256(data));
        out += ", \"model\": " + json::quote(data.model_path);
        out += ", \"textures\": [";
        for (std::size_t t = 0; t < data.textures.size(); t++) {
            if (t != 0)
                out += ",";
            out += json::quote(data.textures[t]);
        }
        out += "], \"materials\": [";
        for (std::size_t m = 0; m < data.materials.size(); m++) {
            const cpu_render::MaterialSegment &segment = data.materials[m];
            if (m != 0)
                out += ",";
            out += "\n      {\"name\": " + json::quote(segment.name);
            out += ", \"index_offset\": " + json::integer(segment.index_offset);
            out += ", \"index_count\": " + json::integer(segment.index_count);
            out += ", \"diffuse\": " + jfloats(segment.diffuse, 4);
            out += ", \"ambient\": " + jfloats(segment.ambient, 3);
            out += ", \"specular\": " + jfloats(segment.specular, 3);
            out += ", \"specular_power\": " + json::number(segment.specular_power);
            out += ", \"diffuse_texture\": " + json::integer(segment.diffuse_texture);
            out += ", \"sphere_texture\": " + json::integer(segment.sphere_texture);
            out += ", \"toon_texture\": " + json::integer(segment.toon_texture);
            out += ", \"sphere_mode\": " + json::integer(segment.sphere_mode);
            out += ", \"toon_is_shared\": " + std::string(segment.toon_is_shared ? "true" : "false");
            out += ", \"culling_disabled\": " + std::string(segment.culling_disabled ? "true" : "false");
            out += ", \"edge\": {\"enabled\": " + std::string(segment.edge_enabled ? "true" : "false");
            out += ", \"size\": " + json::number(segment.edge_size);
            out += ", \"colour\": " + jfloats(segment.edge_colour, 3) + "}}";
        }
        out += "]";
        const std::size_t limit =
            request.print_vertices > 0 ? static_cast<std::size_t>(request.print_vertices) : data.vertex_count;
        out += ", \"printed_vertices\": " +
               json::integer(static_cast<long long>(limit < data.vertex_count ? limit : data.vertex_count));
        out += ", \"vertices\": [";
        for (std::size_t v = 0; v < data.vertex_count && v < limit; v++) {
            if (v != 0)
                out += ",";
            const float *value = data.vertices.data() + v * cpu_render::kViewportVertexFloats;
            out += "[";
            for (int k = 0; k < cpu_render::kViewportVertexFloats; k++) {
                if (k != 0)
                    out += ",";
                out += json::number(value[k]);
            }
            out += "]";
        }
        out += "]}";
    }
    out += "\n  ],\n";
    out += "  \"vertex_bytes\": " + json::integer(static_cast<long long>(scene.vertex_bytes)) + ",\n";
    out += "  \"index_bytes\": " + json::integer(static_cast<long long>(scene.index_bytes)) + ",\n";
    out += "  \"vertex_bytes_sha256\": " + json::quote(sha256_of_instance_vertices(scene)) + ",\n";
    out += "  \"index_bytes_sha256\": " + json::quote(sha256_of_instance_indices(scene)) + ",\n";
    out += "  \"batch_sha256\": " + json::quote(viewport_scene_digest(scene)) + ",\n";
    out += "  \"identity\": " + json::quote(scene.identity) + "\n";
    out += "}\n";
    return out;
}

ViewportScene build_viewport_scene_from_session(const SessionSceneRequest &request, TimelineSession &session) {
    ViewportAssembly assembly;
    return assemble_viewport_scene(request, session, &assembly);
}

ViewportScene assemble_viewport_scene(const SessionSceneRequest &request, TimelineSession &session,
                                      ViewportAssembly *assembly) {
    PhaseTimer timer(Phase::ViewportAssembly);
    ViewportScene scene;
    //   蒙皮次数从这一拍重新数：姿态没变时它停在 0，装配失败时它也是 0。
    assembly->skin_count = 0;
    scene.frame = request.frame;
    scene.start_frame = session.meta().start_frame;
    scene.aspect = (request.width > 0 && request.height > 0)
                       ? static_cast<float>(request.width) / static_cast<float>(request.height)
                       : 1.6f;

    std::string evaluation_problem;
    if (!session.ensure_evaluation_at(static_cast<FrameIndex>(request.frame), &evaluation_problem)) {
        scene.error = evaluation_problem;
        return scene;
    }
    if (session.display_frame() != request.frame) {
        scene.error =
            "[FAIL] viewport: the session currently stands at " +
            (session.display_frame() < 0 ? std::string("(no frame has been evaluated yet)")
                                         : ("line " + std::to_string(session.display_frame()) + " frame")) +
            ", but what has to be assembled is frame " + std::to_string(request.frame) +
            ": evaluate the session to the target frame (go_to) before assembling - uploading the bytes of another frame is the hardest kind of false green.";
        return scene;
    }
    const Scene &world = session.scene();
    if (world.models.empty()) {
        scene.error = "[FAIL] viewport: the session has no model instance (no geometry to assemble)";
        return scene;
    }
    const std::size_t instance_count = world.models.size();
    if (session.evaluator().results().size() != instance_count) {
        scene.error = "[FAIL] viewport: the evaluated result does not line up with the scene instance (" +
                      std::to_string(session.evaluator().results().size()) + " vs " + std::to_string(instance_count) +
                      "): refuse to upload misaligned geometry";
        return scene;
    }

    //   这一份资产几何：索引流与材质段住在它里面（换了资产就是另一份，那两族要重建）。
    std::vector<AssetGeometryRef> geometries;
    geometries.reserve(instance_count);
    for (std::size_t i = 0; i < instance_count; i++)
        geometries.push_back(assembly->assets.geometry_for(world.models[i]));

    //   姿态身份：这一批的顶点是按哪一份姿态蒙出来的。姿态没变 = 顶点字节没变 = 不必再蒙一次，
    //   交出去的仍是上一批那一份顶点流（那些字节已经在设备上）。
    const std::string pose = viewport_pose_identity(session);
    bool the_pose_holds = pose == assembly->pose_identity && assembly->resident_instances.size() == instance_count;
    for (std::size_t i = 0; the_pose_holds && i < instance_count; i++)
        the_pose_holds = assembly->resident_instances[i].geometry == geometries[i];

    for (std::size_t i = 0; i < instance_count; i++) {
        const ModelInstance &instance = world.models[i];
        ViewportInstanceData data;
        if (the_pose_holds) {
            data = assembly->resident_instances[i];
        } else {
            session.skin_for_render(i);
            const ModelEvaluation &evaluation = session.evaluator().results()[i];
            if (assembly->vertex_pools.size() <= i)
                assembly->vertex_pools.resize(i + 1);
            std::shared_ptr<std::vector<float>> &buffer = assembly->vertex_pools[i].take();
            write_vertex_stream(assembly->vertex_pools[i], buffer, instance, evaluation.skinned_positions,
                                evaluation.skinned_normals);
            std::string fill_error;
            if (!fill_instance_data(i, instance, geometries[i], VertexStream(buffer), evaluation.skinned_positions,
                                    evaluation.skinned_normals, &data, &fill_error)) {
                scene.error = fill_error;
                return scene;
            }
            assembly->skin_count += 1;
        }
        scene.vertex_bytes += data.vertices.size() * sizeof(float);
        scene.index_bytes += data.indices.size() * sizeof(std::uint32_t);
        scene.instances.push_back(std::move(data));
    }
    scene.skin_count = assembly->skin_count;
    assembly->pose_identity = pose;
    assembly->resident_instances = scene.instances;
    scene.asset_geometry_id = assembly->assets.id();
    scene.asset_geometry_reused = assembly->assets.reused();
    scene.asset = assembly->assets.identity();

    const SessionCamera camera = session.camera_at(static_cast<FrameIndex>(request.frame));
    fill_camera(&scene, camera, scene.aspect);
    scene.camera_matrix_sha256 = session.camera_matrix_sha256(static_cast<FrameIndex>(request.frame), scene.aspect);
    if (!camera.from_track) {
        scene.log.push_back(
            "[WARN] viewport: this motion has NOT ONE camera key, so the viewport uses the VMD camera KEY DEFAULTS"
            " (viewport_default_camera). This is not a default camera that was read, it is no camera that was read"
            "- the camera_source field and this line both say so.");
    }
    //   这一层排在相机之后：那些标记画在相机的右轴与上轴张成的平面里。
    if (request.bones) {
        const std::size_t model = request.selected_model < instance_count ? request.selected_model : 0;
        fill_the_bone_overlay(&scene, model, world.models[model], session.evaluator().results()[model],
                              request.selected_bones, request.selected_bone, request.width, request.height,
                              request.device_pixel_ratio);
    }
    scene.identity =
        identity_of(scene, session.preview_text(), session.content_sequence(), session.edit_version()).text();
    scene.log.push_back("[INFO] viewport(session): the CURRENT evaluation of session frame " +
                        std::to_string(request.frame) +
                        " of the session"
                        " (model '" +
                        world.models[0].name + "', instances " + std::to_string(instance_count) +
                        "); the strips and the identity come from the same assembly implementation"
                        " (fill_instance_data)");
    scene.log.push_back("[INFO] viewport(session): camera source=" + scene.camera_source + " from_track=" +
                        (scene.camera_from_track ? "true" : "false") + " aspect=" + json::number(scene.aspect) +
                        " camera_matrix_sha256=" + scene.camera_matrix_sha256);
    scene.log.push_back("[INFO] viewport(session): vertices " +
                        std::to_string(scene.vertex_bytes / sizeof(float) / cpu_render::kViewportVertexFloats) +
                        " + indices " + std::to_string(scene.index_bytes / sizeof(std::uint32_t)) + " (" +
                        std::to_string(scene.vertex_bytes) + " + " + std::to_string(scene.index_bytes) +
                        " bytes), identity=" + scene.identity);
    scene.ok = true;
    return scene;
}

}
}
