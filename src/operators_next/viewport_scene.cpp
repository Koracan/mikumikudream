#include "operators_next/viewport_scene.h"
#include "core/env.h"
#include "core/evaluation_model_sources.h"
#include "core/value_doors.h"

#include "eval/skeleton_evaluator.h"
#include "io/json_writer.h"
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "operators_next/derived_store.h"
#include "operators_next/values.h"
#include "operators_next/world.h"
#include "report/digest.h"
#include "session/model_assets.h"
#include "session/phase_ledger.h"
#include "session_next/selection.h"
#include "session_next/view_write.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>

namespace mmdm {
namespace session {
namespace {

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

std::string sha256_of_instance_vertices(const ViewportScene &scene) {
    DigestBuilder digest;
    for (const ViewportInstanceData &data : scene.instances) {
        digest.floats(data.still.vertices.data(), data.still.vertices.size());
    }
    return digest.hex();
}

std::string sha256_of_instance_indices(const ViewportScene &scene) {
    DigestBuilder digest;
    for (const ViewportInstanceData &data : scene.instances) {
        digest.u32(data.still.indices.data(), data.still.indices.size());
    }
    return digest.hex();
}

std::string sha256_of_the_bone_stream(const ViewportScene &scene) {
    DigestBuilder digest;
    for (const ViewportInstanceData &data : scene.instances) {
        digest.text(data.beat.version);
        digest.floats(reinterpret_cast<const float *>(data.beat.bone_matrices.data()),
                      data.beat.bone_matrices.size() * sizeof(Mat4) / sizeof(float));
        digest.floats(data.beat.morph_weights.data(), data.beat.morph_weights.size());
    }
    return digest.hex();
}

AssetIdentity asset_identity_of(const ModelAsset &asset) {
    AssetIdentity identity;
    identity.source_path = asset.key.path;
    identity.source_bytes = asset.key.size;
    identity.source_written = asset.key.modified;
    identity.vertices = asset.vertices.size();
    identity.indices = asset.indices.size();
    identity.materials = asset.materials.size();
    return identity;
}

void build_material_segments(const ModelAsset &asset, std::vector<cpu_render::MaterialSegment> *segments) {
    segments->resize(asset.materials.size());
    std::uint32_t offset = 0;
    for (std::size_t m = 0; m < asset.materials.size(); m++) {
        const Material &material = asset.materials[m];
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

void write_vertex_stream(VertexStreamPool &pool, std::shared_ptr<std::vector<float>> &buffer, const SkinMesh &still) {
    ++pool.writes;
    //   不变量：会话不许写一块别人还拿着的那一块（视口手里那份就是"已经交出去的"）。这一格量它。
    if (buffer.use_count() > 1)
        ++pool.writes_on_a_held_buffer;
    //   这一半只在资产换的那一刻写一次：尺寸不变就原地覆写，于是同一份资产连拍十拍只有第一拍真的写。
    buffer->resize(still.rest.size());
    if (!still.rest.empty())
        std::copy(still.rest.begin(), still.rest.end(), buffer->begin());
}

bool fill_instance_data(std::size_t index, const ModelAsset &asset, const InstanceTransform &transform,
                        const AssetGeometryRef &geometry, const VertexStream &vertices, ViewportInstanceData *data,
                        std::string *error) {
    if (geometry->still.vertex_count != asset.vertices.size() || vertices.size() != geometry->still.rest.size()) {
        *error = "[FAIL] viewport: instance " + std::to_string(index) +
                 " has a still mesh whose vertex count differs from the asset (the asset has " +
                 std::to_string(asset.vertices.size()) + " vertices, the asset geometry " +
                 std::to_string(geometry->still.vertex_count) + ", the stream " + std::to_string(vertices.size()) +
                 " float(s)): refuse to upload half a geometry";

        return false;
    }
    if (geometry->indices.size() % 3 != 0) {
        *error = "[FAIL] viewport: instance " + std::to_string(index) + " has an index count " +
                 std::to_string(geometry->indices.size()) +
                 " that is not a multiple of 3 (PMX triangle indices must be): refuse to upload it as a TriangleList";
        return false;
    }
    data->index = index;
    data->name = asset.name + " #" + std::to_string(index);
    data->transform = transform;
    data->model_matrix = instance_matrix(transform);
    data->still.vertices = vertices;
    data->still.geometry = geometry;
    data->still.indices = IndexStream(geometry->indices.data(), geometry->indices.size());
    data->still.materials = MaterialSegments(geometry->materials.data(), geometry->materials.size());
    data->model_path = asset.key.path;
    data->textures.reserve(asset.textures.size());
    for (const Texture &texture : asset.textures)
        data->textures.push_back(texture.path);
    data->vertex_count = geometry->still.vertex_count;
    data->triangle_count = geometry->indices.size() / 3;
    return true;
}

//   每拍变的那一半：这一拍的骨矩阵流与形态权重，加上它的版本号（三样一起是"这一拍交出去的负载"）。
//   形态权重按每四个一行传（着色器里那一条 uniform 是四个 float 一行）：这一行的字节数就是行数乘四。
std::size_t morph_weight_row_bytes(std::size_t count) { return ((count + 3) / 4) * 4 * sizeof(float); }

void fill_the_beat_half(const ModelAsset &asset, const ModelEvaluation &evaluation, const std::string &version,
                        ViewportInstanceData *data) {
    bone_matrix_stream(asset, evaluation.bones, &data->beat.bone_matrices);
    data->beat.morph_weights = evaluation.morph_weights;
    data->beat.version = version;
}

void fill_camera(ViewportScene *scene, const SceneCamera &scene_camera, float aspect) {
    scene->camera = scene_camera.camera;
    scene->camera_source = scene_camera.source;
    scene->camera_from_track = scene_camera.from_track;
    scene->matrices = camera_view_projection(scene->camera, aspect);
}

//   相机图形的两半都进这一层的事实：注视点那个圆点（屏幕常数大小）与视锥那八条世界线段，
//   于是画它的地方只有一处（gpu_render/bone_overlay_layer.cpp），两类深度行为也住在那一层里。
void fill_the_camera_gizmo(ViewportScene *scene, const CameraParameters &scene_camera, bool selected, bool drawn) {
    CameraGizmoFacts gizmo = camera_gizmo_of(scene_camera, scene->aspect, selected);
    if (!drawn)
        gizmo.drawn = false;
    BoneOverlayCameraGaze gaze;
    gaze.drawn = gizmo.drawn;
    gaze.selected = selected;
    gaze.look_at = scene_camera.look_at;
    scene->bone_overlay.gaze = gaze;
    scene->bone_overlay.frustum = camera_frustum_lines(gizmo);
}

//   骨骼叠加层的事实与它自己那一句读数：两条装配路（文件那一路与会话那一路）都从这一处填，
//   于是画出来的形状、颜色与"画了几根"永远出自装配的那一份骨架。
void fill_the_bone_overlay(ViewportScene *scene, std::size_t model_index, const ModelAsset &asset,
                           const MotionValue &motion, const ModelEvaluation &evaluation, FrameIndex frame,
                           const GestureOverride &candidate, const std::vector<int> &selected,
                           const std::string &selected_controller, int main) {
    scene->bone_overlay = bone_overlay_facts_of(model_index, asset, motion, evaluation, frame, candidate, selected,
                                                selected_controller, main);
    const BoneOverlayFacts &facts = scene->bone_overlay;
    if (!facts.refusal.empty()) {
        scene->log.push_back("[WARN] " + facts.refusal);
        return;
    }
    scene->log.push_back("[INFO] viewport: bone overlay: bones " + std::to_string(facts.drawn + facts.filtered) +
                         ", drawn " + std::to_string(facts.drawn) + ", filtered " + std::to_string(facts.filtered) +
                         ", ik bones " + std::to_string(facts.ik_bones) + ", ik links " +
                         std::to_string(facts.ik_links) + ", selected " + std::to_string(facts.selected.size()) +
                         ", main bone " + std::to_string(facts.main) + ", circles " + std::to_string(facts.circles) +
                         ", squares " + std::to_string(facts.squares) + ", crosses " + std::to_string(facts.crosses) +
                         ", centre solids " + std::to_string(facts.solids) + ", cone lines " +
                         std::to_string(facts.cone_lines) + ", ik fills " + std::to_string(facts.ik_fills) +
                         ", diamonds " + std::to_string(facts.diamonds) + ", controller markers " +
                         std::to_string(facts.controllers.size()) + ", selected controller " +
                         (facts.selected_controller.empty() ? std::string("none") : facts.selected_controller) +
                         ", overlay model " + std::to_string(model_index));
}

ViewportBatchIdentity identity_of(const ViewportScene &scene, const std::string &preview, long long sequence,
                                  const std::string &edit_version) {
    ViewportBatchIdentity identity;
    identity.frame = scene.frame;
    identity.start_frame = scene.start_frame;
    identity.preview = preview;
    identity.sequence = sequence;
    identity.edit_version = edit_version;
    for (const ViewportInstanceData &data : scene.instances) {
        identity.instances++;
        identity.vertices += data.vertex_count;
        identity.indices += data.still.indices.size();
        identity.instance_poses += (identity.instance_poses.empty() ? "" : ",") + data.pose.text();
    }
    return identity;
}

//   一份实例这一拍的姿态身份：模型的号来自场景，姿态号来自求值器给那一份模型的那一格 —— 不自己凑。
InstancePoseIdentity the_pose_identity_of(const ModelValue &model, const ModelEvaluation &evaluation) {
    InstancePoseIdentity identity;
    identity.model = model.model_identity();
    identity.pose = evaluation.pose_serial;
    return identity;
}

//   这一条实例的顶点流凭什么这么判：上一批什么都没拿着，就说没拿着；拿着的时候，说清还成立的与已经动过的
//   那些条件（姿态身份、这一份自己的版本、资产身份各一个）。
std::string the_stream_standing_why(bool held, bool pose, bool version, bool asset, bool written) {
    if (!held)
        return "nothing_held";
    std::string why;
    const auto add = [&why](const std::string &name) { why += (why.empty() ? "" : "_and_") + name; };
    if (written) {
        if (!pose)
            add("pose_moved");
        if (!version)
            add("version_moved");
        if (!asset)
            add("asset_moved");
        return why.empty() ? std::string("another_batch") : why;
    }
    if (pose)
        add("pose_held");
    if (version)
        add("version_held");
    return why.empty() ? std::string("asset_moved") : why;
}

//   上一批那一份字节里，这一份模型交出去的是哪一份：按模型的号找，不按位置（move_model 会换位置）。
const ViewportInstanceData *the_bytes_the_batch_holds(const std::vector<ViewportInstanceData> &resident, int model) {
    for (const ViewportInstanceData &held : resident) {
        if (held.pose.model == model)
            return &held;
    }
    return nullptr;
}

}

namespace {

//   这一半的版本由它的**内容**说了算：同样的骨矩阵与形态权重得到同一个号，于是"号没变"就是"这些字节没变"，
//   而重算一遍同样的姿态（拖动的候选、写回一个键）不会被当成另一批字节。这一串盖住整批模型：
//   反证注入要的就是这个形状（每拍把所有模型的骨矩阵读一遍）。
std::string the_bone_stream_version(const std::vector<const ModelAsset *> &models,
                                    const std::vector<ModelEvaluation> &results, std::size_t *rows_read) {
    DigestBuilder digest;
    digest.text("mmdm.bone-matrix-stream/1");
    std::vector<Mat4> rows;
    for (std::size_t i = 0; i < models.size(); i++) {
        if (i >= results.size())
            break;
        if (models[i] == nullptr)
            break;
        bone_matrix_stream(*models[i], results[i].bones, &rows);
        if (rows_read != nullptr)
            *rows_read += rows.size();
        digest.floats(reinterpret_cast<const float *>(rows.data()), rows.size() * sizeof(Mat4) / sizeof(float));
        digest.floats(results[i].morph_weights.data(), results[i].morph_weights.size());
    }
    return "bones:" + digest.hex();
}

//   一份实例自己那一串：同一个前缀、同一个摘要算法，只读这一份模型的骨矩阵与形态权重。场景里只有一份
//   模型时它与上面那一串逐字相同，于是逐实例切分不会让那一份工程的字节变成另一份。
std::string the_bone_stream_version_of_one(const ModelAsset &asset, const ModelEvaluation &result,
                                           std::size_t *rows_read) {
    DigestBuilder digest;
    digest.text("mmdm.bone-matrix-stream/1");
    std::vector<Mat4> rows;
    bone_matrix_stream(asset, result.bones, &rows);
    if (rows_read != nullptr)
        *rows_read += rows.size();
    digest.floats(reinterpret_cast<const float *>(rows.data()), rows.size() * sizeof(Mat4) / sizeof(float));
    digest.floats(result.morph_weights.data(), result.morph_weights.size());
    return "bones:" + digest.hex();
}

}

std::string InstancePoseIdentity::text() const { return std::to_string(model) + "=" + std::to_string(pose); }

std::size_t viewport_instance_bytes(const ViewportInstanceData &instance) {
    std::size_t total = instance.name.size() + instance.beat.version.size() + instance.vertex_bytes_sha256.size() +
                        instance.index_bytes_sha256.size() + instance.model_path.size();
    total += instance.beat.bone_matrices.size() * sizeof(Mat4);
    total += instance.beat.morph_weights.size() * sizeof(float);
    total += instance.textures.size() * sizeof(std::string);
    for (const std::string &texture : instance.textures)
        total += texture.size();
    return total;
}

std::size_t viewport_scene_bytes(const ViewportScene &scene) {
    std::size_t total = scene.error.size() + scene.camera_source.size() + scene.camera_matrix_sha256.size() +
                        scene.identity.size() + scene.bone_matrix_sha256.size();
    total += scene.instances.size() * sizeof(ViewportInstanceData);
    for (const ViewportInstanceData &one : scene.instances)
        total += viewport_instance_bytes(one);
    total += scene.log.size() * sizeof(std::string);
    for (const std::string &line : scene.log)
        total += line.size();
    total += scene.skin_by_model.size() * sizeof(std::size_t);
    total += scene.written_instances.size() * sizeof(int);
    total += scene.stream_standings.size() * sizeof(InstanceStreamStanding);
    for (const InstanceStreamStanding &one : scene.stream_standings)
        total += one.why.size();
    total += scene.bone_overlay.bones.size() * sizeof(BoneOverlayBoneFacts);
    total += scene.bone_overlay.controllers.size() * sizeof(BoneOverlayControllerFacts);
    total += scene.bone_overlay.selected.size() * sizeof(int);
    total += scene.bone_overlay.selected_controller.size() + scene.bone_overlay.refusal.size();
    total += scene.bone_overlay.frustum.size() * sizeof(cpu_render::LineSegment);
    return total;
}

std::size_t VertexStreamPool::resident_bytes() const {
    std::size_t total = buffers_.size() * sizeof(std::shared_ptr<std::vector<float>>);
    for (const std::shared_ptr<std::vector<float>> &buffer : buffers_)
        total += buffer != nullptr ? buffer->size() * sizeof(float) : 0;
    return total;
}

std::size_t AssetGeometryCache::resident_bytes() const {
    std::size_t total = geometry_slots_.size() * sizeof(AssetGeometry);
    for (const GeometrySlot &slot : geometry_slots_) {
        total += slot.identity.source_path.size();
        if (slot.geometry == nullptr)
            continue;
        total += slot.geometry->still.rest.size() * sizeof(float);
        total += slot.geometry->still.attributes.size() * sizeof(float);
        total += slot.geometry->still.morph_hits.size() * sizeof(float);
        total += slot.geometry->indices.size() * sizeof(std::uint32_t);
        total += slot.geometry->materials.size() * sizeof(cpu_render::MaterialSegment);
    }
    return total;
}

std::size_t ViewportAssembly::resident_bytes() const {
    std::size_t total = assets.resident_bytes();
    total += vertex_pools.size() * (sizeof(std::pair<const int, VertexStreamPool>) + 3 * sizeof(void *));
    for (const auto &pool : vertex_pools)
        total += pool.second.resident_bytes();
    total += resident_instances.size() * sizeof(ViewportInstanceData);
    for (const ViewportInstanceData &one : resident_instances)
        total += viewport_instance_bytes(one);
    total += stream_writes.size() * sizeof(int);
    total += skin_by_model.size() * sizeof(std::size_t);
    return total;
}

long long ViewportAssembly::bytes() const { return static_cast<long long>(resident_bytes()); }

bool ViewportAssembly::let_it_go() {
    if (resident_instances.empty() && vertex_pools.empty())
        return false;
    forget_the_batch();
    return true;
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
    return source_path == other.source_path && source_bytes == other.source_bytes &&
           source_written == other.source_written && vertices == other.vertices && indices == other.indices &&
           materials == other.materials;
}

std::string AssetIdentity::text() const {
    return "path:" + source_path + "/bytes:" + std::to_string(source_bytes) +
           "/written:" + std::to_string(source_written) + "/vertices:" + std::to_string(vertices) +
           "/indices:" + std::to_string(indices) + "/materials:" + std::to_string(materials);
}

AssetGeometryRef AssetGeometryCache::geometry_for(const ModelAsset &model, bool *reused) {
    const AssetIdentity wanted = asset_identity_of(model);
    for (GeometrySlot &slot : geometry_slots_) {
        if (!slot.identity.same_as(wanted))
            continue;
        if (reused != nullptr)
            *reused = true;
        return slot.geometry;
    }
    auto geometry = std::make_shared<AssetGeometry>();
    geometry->id = ++id_cursor_;
    build_skin_mesh(model, &geometry->still);
    geometry->indices = model.indices;

    build_material_segments(model, &geometry->materials);
    geometry_slots_.push_back(GeometrySlot{wanted, geometry});
    if (reused != nullptr)
        *reused = false;
    return geometry;
}

void ViewportAssembly::forget_the_batch() {
    resident_instances.clear();
    vertex_pools.clear();
    stream_writes.clear();
    skin_count = 0;
    skin_by_model.clear();
}

void ViewportAssembly::forget_the_model(int model) {
    vertex_pools.erase(model);
    for (std::size_t at = 0; at < resident_instances.size(); at++) {
        if (resident_instances[at].pose.model != model)
            continue;
        resident_instances.erase(resident_instances.begin() + static_cast<std::ptrdiff_t>(at));
        return;
    }
}

std::string viewport_skin_cells(std::size_t skin_count, const std::vector<std::size_t> &skin_by_model,
                                std::size_t vertex_stream_writes) {
    std::string rows;
    for (std::size_t at = 0; at < skin_by_model.size(); at++)
        rows += (at == 0 ? "" : ",") + std::to_string(skin_by_model[at]);
    return "skin_count=" + std::to_string(skin_count) +
           " skin_count_by_model=" + (rows.empty() ? std::string("-") : rows) +
           " vertex_stream_writes=" + std::to_string(vertex_stream_writes);
}

std::string viewport_stream_cells(const std::vector<InstanceStreamStanding> &rows) {
    std::string states;
    std::string whys;
    for (std::size_t at = 0; at < rows.size(); at++) {
        const std::string separator = at == 0 ? std::string() : ",";
        states += separator + (rows[at].written ? "written" : "hit");
        whys += separator + rows[at].why;
    }
    return "instance_streams=" + (states.empty() ? std::string("-") : states) +
           " instance_stream_whys=" + (whys.empty() ? std::string("-") : whys);
}

std::string viewport_version_cells(std::size_t version_bone_matrix_rows) {
    return "version_read_bone_matrix_rows=" + std::to_string(version_bone_matrix_rows);
}

std::size_t ViewportAssembly::vertex_buffer_writes() const {
    std::size_t total = 0;
    for (const auto &pool : vertex_pools)
        total += pool.second.writes;
    return total;
}

std::size_t ViewportAssembly::vertex_buffer_allocations() const {
    std::size_t total = 0;
    for (const auto &pool : vertex_pools)
        total += pool.second.allocations;
    return total;
}

std::size_t ViewportAssembly::vertex_buffer_writes_on_a_held_buffer() const {
    std::size_t total = 0;
    for (const auto &pool : vertex_pools)
        total += pool.second.writes_on_a_held_buffer;
    return total;
}

std::string ViewportBatchIdentity::text() const {
    return "frame:" + std::to_string(frame) + "/start:" + std::to_string(start_frame) + "/preview:" + preview +
           "/pose:" + std::to_string(sequence) + "/edit:" + edit_version + "/instances:" + std::to_string(instances) +
           "/vertices:" + std::to_string(vertices) + "/indices:" + std::to_string(indices) +
           "/poses:" + (instance_poses.empty() ? std::string("-") : instance_poses);
}

std::string viewport_instance_vertex_sha256(const ViewportInstanceData &data) {
    return sha256_of_floats(data.still.vertices.data(), data.still.vertices.size());
}

std::string viewport_instance_index_sha256(const ViewportInstanceData &data) {
    return sha256_of_u32(data.still.indices.data(), data.still.indices.size());
}

const char *const kViewportSceneDigestVersion = "mmdm.viewport-digest/2";

//   视口作用域那一份摘要：静置网格（每实例的静置顶点流与索引流）加当拍的骨矩阵流与形态权重。
//   版本在前：这一版算的是哪一批字节，由它自己说。
std::string viewport_scene_digest(const ViewportScene &scene) {
    DigestBuilder digest;
    digest.text(kViewportSceneDigestVersion);
    for (const ViewportInstanceData &data : scene.instances) {
        digest.floats(data.still.vertices.data(), data.still.vertices.size());
    }
    for (const ViewportInstanceData &data : scene.instances) {
        digest.text(data.beat.version);
        digest.floats(reinterpret_cast<const float *>(data.beat.bone_matrices.data()),
                      data.beat.bone_matrices.size() * sizeof(Mat4) / sizeof(float));
        digest.floats(data.beat.morph_weights.data(), data.beat.morph_weights.size());
    }
    for (const ViewportInstanceData &data : scene.instances) {
        digest.u32(data.still.indices.data(), data.still.indices.size());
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
    ModelAsset model;
    LoadStats load_stats;
    if (!load_model_file(request.model_path, model, error, &load_stats)) {
        scene.error = "[FAIL] viewport: cannot read model '" + request.model_path + "':" + error;
        return scene;
    }
    MotionValue motion;

    Motion camera_motion;
    std::string camera_source = "vmd-key-defaults";
    if (!request.motion_path.empty()) {
        MotionLoadStats motion_stats;
        std::string motion_error;
        Motion loaded_motion;
        std::vector<LoadWarning> motion_warnings;
        if (!load_motion_file(request.motion_path, model, loaded_motion, camera_motion, &motion_warnings, motion_error,
                              &motion_stats)) {
            scene.error = "[FAIL] viewport: cannot read motion '" + request.motion_path + "':" + motion_error;
            return scene;
        }
        motion = the_value_of_a_loaded_motion(loaded_motion);
        if (!camera_motion.camera_keyframes.empty())
            camera_source = "motion(" + request.motion_path + ")";
        scene.log.push_back("[INFO] viewport: motion '" + request.motion_path + "' parsed in " +
                            std::to_string(motion_stats.total_ms()) + " ms | camera keyframes " +
                            std::to_string(camera_motion.camera_keyframes.size()));
    }
    if (!request.camera_path.empty()) {
        ModelAsset camera_host;
        Motion camera_half;
        Motion loaded_camera;
        std::vector<LoadWarning> camera_warnings;
        MotionLoadStats camera_stats;
        std::string camera_error;
        if (!load_motion_file(request.camera_path, camera_host, camera_half, loaded_camera, &camera_warnings,
                              camera_error, &camera_stats)) {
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

    //   The data path stands for two instances of one asset: the table the evaluator reads is built here and kept by
    //   nobody, exactly as the session builds its own out of the edit data and the assets.
    std::vector<EvaluationModelSource> models;
    std::vector<const ModelAsset *> asset_list;
    for (std::size_t i = 0; i < kInstanceCount; i++) {
        EvaluationModelSource row;
        row.asset = &model;
        row.motion = &motion;
        row.transform = transforms[i];
        models.push_back(row);
        asset_list.push_back(&model);
    }

    for (std::size_t i = 0; i < kInstanceCount; i++) {
        scene.log.push_back("[INFO] viewport: instance " + std::to_string(i) + " transform " +
                            instance_transform_text(transforms[i]));
    }

    SkeletonEvaluator evaluator(nullptr, 1, std::string());
    PoseSet poses;
    for (long long frame = request.start_frame; frame <= request.frame; frame++) {
        evaluator.evaluate(models, poses, static_cast<FrameIndex>(frame), GestureOverride{});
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
    const std::vector<ModelEvaluation> &after = evaluator.results();
    const std::string version = the_bone_stream_version(asset_list, after, nullptr);
    for (std::size_t i = 0; i < kInstanceCount; i++) {
        const ModelAsset &instance = model;
        const InstanceTransform &transform = transforms[i];

        ViewportInstanceData data;

        bool geometry_reused = false;
        const AssetGeometryRef geometry = assets.geometry_for(instance, &geometry_reused);
        if (vertex_pools.size() <= i)
            vertex_pools.resize(i + 1);
        std::shared_ptr<std::vector<float>> &buffer = vertex_pools[i].take();
        write_vertex_stream(vertex_pools[i], buffer, geometry->still);

        std::string fill_error;
        if (!fill_instance_data(i, instance, transform, geometry, VertexStream(buffer), &data, &fill_error)) {
            scene.error = fill_error;
            return scene;
        }
        fill_the_beat_half(instance, after[i], version, &data);
        //   这条数据路径没有工程里那些号：两份实例按位置编号（它们不会换位置）。
        data.pose.model = static_cast<int>(i);
        data.pose.pose = after[i].pose_serial;
        scene.written_instances.push_back(data.pose.model);
        data.asset_geometry_reused = geometry_reused;
        if (geometry_reused)
            scene.asset_geometry_hits += 1;
        scene.vertex_bytes += data.still.vertices.size() * sizeof(float);
        scene.index_bytes += data.still.indices.size() * sizeof(std::uint32_t);
        scene.bone_matrix_bytes += data.beat.bone_matrices.size() * sizeof(Mat4);
        scene.bone_matrix_rows += data.beat.bone_matrices.size();
        scene.morph_weight_bytes += morph_weight_row_bytes(data.beat.morph_weights.size());
        scene.instances.push_back(std::move(data));
    }
    scene.bone_matrix_sha256 = sha256_of_the_bone_stream(scene);

    //   这一条路径的镜头轨在一份动作里面：读它的那一处读的是一张按帧号排好的表，于是这里先把它摆成那一张表。
    const SceneCamera scene_camera =
        scene_camera_at(PersistentVector<CameraKeyframe>::from_a_sequence(camera_motion.camera_keyframes),
                        camera_source, static_cast<FrameIndex>(request.frame));
    if (!scene_camera.from_track) {
        scene.log.push_back(
            "[WARN] viewport: this motion has NOT ONE camera key, so the viewport uses the VMD camera KEY DEFAULTS"
            " (nanoem document.c:549-556: look_at=(0,10,0) angle=0 distance=-45 fov=30 "
            " perspective=true). This is not a default camera that was read, it is no camera that was read -"
            " the camera_source field and this line both say so.");
    }
    fill_camera(&scene, scene_camera, scene.aspect);
    scene.camera_matrix_sha256 = scene_camera_matrix_sha256(scene.camera, scene.aspect);

    if (request.overlay) {
        //   这一层的骨出自哪一份实例由请求说：这条数据路径没有选中项，所以缺省是第一份，越界按名拒绝。
        if (request.bones_model >= kInstanceCount) {
            scene.error = "[FAIL] viewport: the bone overlay is asked for the model " +
                          std::to_string(request.bones_model) + ", and this run assembles " +
                          std::to_string(kInstanceCount) +
                          " instance(s) - an out of range index is refused instead of being read as instance 0";
            return scene;
        }
        fill_the_bone_overlay(&scene, request.bones_model, model, motion, results[request.bones_model],
                              static_cast<FrameIndex>(request.frame), GestureOverride{}, std::vector<int>(),
                              std::string(), -1);
    }
    //   这条数据路径没有编辑器相机：它的视口就是这台相机自己，于是相机图形不画（你在它里面）。
    fill_the_camera_gizmo(&scene, scene_camera.camera, false, false);

    scene.identity = identity_of(scene, "data-path", 0, std::string()).text();

    scene.log.push_back("[INFO] viewport: model '" + model.name + "' (" + std::to_string(model.vertices.size()) +
                        " vertices, " + std::to_string(model.skeleton.bones.size()) + " bones) x " +
                        std::to_string(kInstanceCount) + " instances, frames " + std::to_string(request.start_frame) +
                        ".." + std::to_string(request.frame) + ", skin=the renderer's own (read " +
                        std::to_string(load_stats.total_ms()) + " ms)");
    scene.log.push_back(
        "[INFO] viewport: camera source=" + scene.camera_source +
        " from_track=" + (scene.camera_from_track ? "true" : "false") + " frame=" + std::to_string(scene.camera.frame) +
        " look_at=" + jvec3(scene.camera.look_at) + " angle=" + jvec3(scene.camera.angle) +
        " distance=" + json::number(scene.camera.distance) + " fov=" + json::number(scene.camera.fov_degrees) +
        " perspective=" + (scene.camera.perspective ? "true" : "false") + " eye=" + jvec3(scene.camera.eye) +
        " aspect=" + json::number(scene.aspect) + " camera_matrix_sha256=" + scene.camera_matrix_sha256 +
        " (the viewport and the pick use the same scene camera; this identity is the one reconciled against the pick)");
    scene.log.push_back(std::string("[INFO] viewport: vertex format=") + cpu_render::kViewportVertexFormat +
                        " stride=" + std::to_string(cpu_render::kViewportVertexStride) + " bytes, vertices " +
                        std::to_string(scene.vertex_bytes / sizeof(float) / cpu_render::kViewportVertexFloats) +
                        " + indices " + std::to_string(scene.index_bytes / sizeof(std::uint32_t)) + " (" +
                        std::to_string(scene.vertex_bytes) + " + " + std::to_string(scene.index_bytes) +
                        " bytes once), bone matrices " + std::to_string(scene.bone_matrix_rows) + " x " +
                        std::to_string(sizeof(Mat4)) + " = " + std::to_string(scene.bone_matrix_bytes) +
                        " bytes and morph weights " + std::to_string(scene.morph_weight_bytes) +
                        " bytes every beat, identity=" + scene.identity);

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
        out += ", \"index_count\": " + json::integer(static_cast<long long>(data.still.indices.size()));
        out += ", \"vertex_bytes_sha256\": " + json::quote(viewport_instance_vertex_sha256(data));
        out += ", \"index_bytes_sha256\": " + json::quote(viewport_instance_index_sha256(data));
        out += ", \"skin_attribute_count\": " +
               json::integer(static_cast<long long>(data.still.geometry ? data.still.geometry->still.attributes.size() /
                                                                              cpu_render::kSkinAttributeFloats
                                                                        : 0));
        out += ", \"morph_hit_count\": " + json::integer(static_cast<long long>(
                                               data.still.geometry ? data.still.geometry->still.morph_hit_count() : 0));
        out += ", \"bone_count\": " + json::integer(static_cast<long long>(
                                          data.beat.bone_matrices.empty() ? 0 : data.beat.bone_matrices.size() - 1));
        out += ", \"morph_count\": " + json::integer(static_cast<long long>(data.beat.morph_weights.size()));
        out += ", \"bone_matrix_rows\": " + json::integer(static_cast<long long>(data.beat.bone_matrices.size()));
        out += ", \"bone_matrix_bytes\": " +
               json::integer(static_cast<long long>(data.beat.bone_matrices.size() * sizeof(Mat4)));
        out += ", \"morph_weight_bytes\": " +
               json::integer(static_cast<long long>(morph_weight_row_bytes(data.beat.morph_weights.size())));
        out += ", \"bone_stream_version\": " + json::quote(data.beat.version);
        out += ", \"bone_matrices\": [";
        for (std::size_t b = 0; b < data.beat.bone_matrices.size(); b++) {
            if (b != 0)
                out += ",";
            out += jmatrix(data.beat.bone_matrices[b]);
        }
        out += "]";
        out += ", \"morph_weights\": " +
               jfloats(data.beat.morph_weights.data(), static_cast<int>(data.beat.morph_weights.size()));
        out += ", \"asset_geometry_id\": " +
               json::integer(static_cast<long long>(data.still.geometry ? data.still.geometry->id : 0));
        out += ", \"asset_geometry_reused\": " + std::string(data.asset_geometry_reused ? "true" : "false");
        out += ", \"skin_count\": " + json::integer(static_cast<long long>(scene.skin_count));
        out += ", \"model\": " + json::quote(data.model_path);
        out += ", \"textures\": [";
        for (std::size_t t = 0; t < data.textures.size(); t++) {
            if (t != 0)
                out += ",";
            out += json::quote(data.textures[t]);
        }
        out += "], \"materials\": [";
        for (std::size_t m = 0; m < data.still.materials.size(); m++) {
            const cpu_render::MaterialSegment &segment = data.still.materials[m];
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
            const float *value = data.still.vertices.data() + v * cpu_render::kViewportVertexFloats;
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
    out += "  \"bone_matrix_rows\": " + json::integer(static_cast<long long>(scene.bone_matrix_rows)) + ",\n";
    out += "  \"bone_matrix_bytes\": " + json::integer(static_cast<long long>(scene.bone_matrix_bytes)) + ",\n";
    out += "  \"morph_weight_bytes\": " + json::integer(static_cast<long long>(scene.morph_weight_bytes)) + ",\n";
    out += "  \"bone_matrix_sha256\": " + json::quote(scene.bone_matrix_sha256) + ",\n";
    out += "  \"vertex_bytes_sha256\": " + json::quote(sha256_of_instance_vertices(scene)) + ",\n";
    out += "  \"index_bytes_sha256\": " + json::quote(sha256_of_instance_indices(scene)) + ",\n";
    out += "  \"batch_digest_version\": " + json::quote(kViewportSceneDigestVersion) + ",\n";
    out += "  \"batch_sha256\": " + json::quote(viewport_scene_digest(scene)) + ",\n";
    out += "  \"asset_parses\": " + json::integer(model_parses()) + ",\n";
    out += "  \"asset_geometry_hits\": " + json::integer(static_cast<long long>(scene.asset_geometry_hits)) + ",\n";
    out += "  \"identity\": " + json::quote(scene.identity) + "\n";
    out += "}\n";
    return out;
}

bool the_same_bone_overlay(const BoneOverlayFacts &a, const BoneOverlayFacts &b) {
    if (a.refusal != b.refusal || a.selected != b.selected || a.selected_controller != b.selected_controller ||
        a.main != b.main || a.drawn != b.drawn || a.controllers.size() != b.controllers.size() ||
        a.filtered != b.filtered || a.circles != b.circles || a.squares != b.squares || a.crosses != b.crosses ||
        a.diamonds != b.diamonds || a.solids != b.solids || a.cone_lines != b.cone_lines || a.ik_fills != b.ik_fills ||
        a.ik_bones != b.ik_bones || a.ik_links != b.ik_links || a.bones.size() != b.bones.size())
        return false;
    if (a.gaze.drawn != b.gaze.drawn || a.gaze.selected != b.gaze.selected || a.gaze.look_at.x != b.gaze.look_at.x ||
        a.gaze.look_at.y != b.gaze.look_at.y || a.gaze.look_at.z != b.gaze.look_at.z)
        return false;
    if (a.frustum.size() != b.frustum.size())
        return false;
    for (std::size_t at = 0; at < a.frustum.size(); at++) {
        const cpu_render::LineSegment &one = a.frustum[at];
        const cpu_render::LineSegment &other = b.frustum[at];
        if (one.from.x != other.from.x || one.from.y != other.from.y || one.from.z != other.from.z ||
            one.to.x != other.to.x || one.to.y != other.to.y || one.to.z != other.to.z ||
            one.colour[0] != other.colour[0] || one.colour[1] != other.colour[1] || one.colour[2] != other.colour[2])
            return false;
    }
    for (std::size_t at = 0; at < a.controllers.size(); at++) {
        if (a.controllers[at].name != b.controllers[at].name ||
            a.controllers[at].position.x != b.controllers[at].position.x ||
            a.controllers[at].position.y != b.controllers[at].position.y ||
            a.controllers[at].position.z != b.controllers[at].position.z)
            return false;
    }
    for (std::size_t at = 0; at < a.bones.size(); at++) {
        const BoneOverlayBoneFacts &one = a.bones[at];
        const BoneOverlayBoneFacts &other = b.bones[at];
        if (one.bone != other.bone || one.has_child != other.has_child || one.movable != other.movable ||
            one.fixed_axis != other.fixed_axis || one.ik_bone != other.ik_bone || one.ik_link != other.ik_link ||
            one.head.x != other.head.x || one.head.y != other.head.y || one.head.z != other.head.z ||
            one.child_head.x != other.child_head.x || one.child_head.y != other.child_head.y ||
            one.child_head.z != other.child_head.z || one.axis.x != other.axis.x || one.axis.y != other.axis.y ||
            one.axis.z != other.axis.z)
            return false;
    }
    return true;
}

namespace {

//   How many poses the machine that answered this frame has produced, one serial per model: the evaluator counts its
//   poses that way, so the batch's identity names the same number the machine answers for itself.
long long the_pose_sequence_of(const std::vector<ModelEvaluation> &poses) {
    long long sequence = 0;
    for (const ModelEvaluation &row : poses)
        sequence += row.pose_serial;
    return sequence;
}

}

ViewportScene assemble_viewport_scene(const SessionSceneRequest &request, const EditData &edit, const View &view) {
    PhaseTimer timer(Phase::ViewportAssembly);
    operators::DerivedStore &derived = operators::the_derived_store();
    ViewportAssembly &assembly = derived.assembly;
    ViewportScene scene;
    //   这一拍的写入记录从零开始：姿态没变时它停在空，装配失败时它也是空。
    assembly.stream_writes.clear();
    assembly.skin_count = 0;
    assembly.skin_by_model.clear();
    assembly.version_bone_matrix_rows = 0;
    //   The frame this batch is of: the one this session stands on - the value's cursor inside the timeline's own
    //   range - which is the cell every other reader of the frame asks.
    const FrameIndex frame = operators::the_frame_this_session_stands_on(edit, view);
    scene.frame = static_cast<int>(frame);
    scene.start_frame = static_cast<int>(edit.start_frame());
    scene.aspect = (request.width > 0 && request.height > 0)
                       ? static_cast<float>(request.width) / static_cast<float>(request.height)
                       : 1.6f;
    //   Which world this frame's pose is computed at is a cell of the view: a request that wants the export rule hands
    //   in a view that says so. The pose's key carries it, so two rules over one frame are two poses.
    const View the_world_view =
        request.world_start == WorldStartPoint::StartFrame ? write_the_preview(view, kPreviewExport) : view;
    operators::the_world_stands_on_the_frame(edit, the_world_view, frame);
    operators::bind_the_assets(edit);
    const std::vector<ModelEvaluation> &poses = derived.the_pose_at(edit, the_world_view, frame);
    //   0 份模型的会话照出一帧：这一批字节里一个实例都没有（顶点与索引都是 0），但帧号、相机与身份都在。
    const std::size_t instance_count = edit.models();
    //   The table the assembly reads: one row per model position, its asset and the transform it stands at.
    const std::vector<EvaluationModelSource> world = evaluation_model_sources_of(edit, derived.assets);
    if (poses.size() != instance_count) {
        scene.error = "[FAIL] viewport: the evaluated result does not line up with the scene instance (" +
                      std::to_string(poses.size()) + " vs " + std::to_string(instance_count) +
                      "): refuse to upload misaligned geometry";
        return scene;
    }

    //   这一份资产几何：索引流与材质段住在它里面（换了资产就是另一份，那两族要重建）。
    std::vector<AssetGeometryRef> geometries;
    std::vector<char> geometry_reused(instance_count, 0);
    geometries.reserve(instance_count);
    for (std::size_t i = 0; i < instance_count; i++) {
        bool reused = false;
        if (world[i].asset == nullptr) {
            scene.error = "[FAIL] viewport: model " + std::to_string(i) + " has no asset this session parsed";
            return scene;
        }
        geometries.push_back(assembly.assets.geometry_for(*world[i].asset, &reused));
        geometry_reused[i] = reused ? 1 : 0;
    }

    //   这一拍新写出去的那一半的版本：它由内容算，于是"号没变"就是"这些字节没变"（设备上那一份仍是这一份）。
    //   相机不在里面：转视角不改姿态。这一份实例姿态没动就沿用上一批那一个号（不重算、也不读它那一份骨矩阵）。
    std::size_t version_rows = 0;

    for (std::size_t i = 0; i < instance_count; i++) {
        const ModelAsset &instance = *world[i].asset;
        const ModelValue *model_value = edit.model_at(i);
        const InstancePoseIdentity pose = the_pose_identity_of(*model_value, poses[i]);
        const ViewportInstanceData *held = the_bytes_the_batch_holds(assembly.resident_instances, pose.model);
        const bool the_pose_is_the_ones_the_batch_holds = held != nullptr && held->pose.same_as(pose);
        //   这一份实例这一拍的版本：姿态没动就是上一批那一个号；姿态动过才现算这一份自己的内容摘要
        //   （这一笔是这一格唯一读骨矩阵的地方）。
        std::string version;
        if (the_pose_is_the_ones_the_batch_holds)
            version = held->beat.version;
        else
            version = the_bone_stream_version_of_one(instance, poses[i], &version_rows);
        //   第二条路答的是同一件事的另一半：重发一份一模一样的姿态不该被当成另一批字节。
        const bool the_version_is_the_ones_the_batch_holds = held != nullptr && held->beat.version == version;
        const bool the_asset_is_the_one_the_batch_holds = held != nullptr && held->still.geometry != nullptr &&
                                                          held->still.geometry->id == geometries[i]->id &&
                                                          held->vertex_count == geometries[i]->still.vertex_count;
        const bool the_beat_holds = (the_pose_is_the_ones_the_batch_holds || the_version_is_the_ones_the_batch_holds) &&
                                    the_asset_is_the_one_the_batch_holds;
        ViewportInstanceData data;
        if (the_beat_holds) {
            data = *held;
        } else {
            VertexStreamPool &pool = assembly.vertex_pools[pose.model];
            std::shared_ptr<std::vector<float>> &buffer = pool.take();
            write_vertex_stream(pool, buffer, geometries[i]->still);
            std::string fill_error;
            if (!fill_instance_data(i, instance, world[i].transform, geometries[i], VertexStream(buffer), &data,
                                    &fill_error)) {
                scene.error = fill_error;
                return scene;
            }
            //   这一拍真的变的那一半：每骨一行，外加最后那一行单位矩阵。
            fill_the_beat_half(instance, poses[i], version, &data);
            data.pose = pose;
            //   这一处是那条记录唯一的一次写入：下面那三格都是它的读者。
            assembly.stream_writes.push_back(pose.model);
        }
        {
            InstanceStreamStanding standing;
            standing.model = pose.model;
            standing.written = !the_beat_holds;
            standing.why = the_stream_standing_why(held != nullptr, the_pose_is_the_ones_the_batch_holds,
                                                   the_version_is_the_ones_the_batch_holds,
                                                   the_asset_is_the_one_the_batch_holds, standing.written);
            scene.stream_standings.push_back(standing);
        }
        //   位置会换（move_model 换的是位置），号不会：这一份此刻在第几条是这一拍的事。
        data.index = i;
        data.name = instance.name + " #" + std::to_string(i);
        data.asset_geometry_reused = geometry_reused[i] != 0;
        if (data.asset_geometry_reused)
            scene.asset_geometry_hits += 1;
        scene.vertex_bytes += data.still.vertices.size() * sizeof(float);
        scene.index_bytes += data.still.indices.size() * sizeof(std::uint32_t);
        scene.bone_matrix_bytes += data.beat.bone_matrices.size() * sizeof(Mat4);
        scene.bone_matrix_rows += data.beat.bone_matrices.size();
        scene.morph_weight_bytes += morph_weight_row_bytes(data.beat.morph_weights.size());
        scene.instances.push_back(std::move(data));
    }
    //   这一拍算版本读了多少行骨矩阵：这一批的读数与装配留给上传账的那一条记录读同一处。
    scene.version_bone_matrix_rows = version_rows;
    assembly.version_bone_matrix_rows = version_rows;
    scene.bone_matrix_sha256 = sha256_of_the_bone_stream(scene);
    //   那条记录的三个读者：合计、按场景次序的那几行，以及"这拍写了几个实例的顶点流"那一格。
    assembly.skin_count = assembly.stream_writes.size();
    assembly.skin_by_model.clear();
    if (!assembly.stream_writes.empty())
        assembly.skin_by_model.assign(instance_count, 0);
    for (const int model : assembly.stream_writes) {
        const std::size_t at = operators::the_index_of_the_model(edit, model);
        if (at < instance_count)
            assembly.skin_by_model[at] += 1;
    }
    scene.skin_count = assembly.skin_count;
    scene.skin_by_model = assembly.skin_by_model;
    scene.written_instances = assembly.stream_writes;
    assembly.resident_instances = scene.instances;

    const SceneCamera camera = operators::the_camera_the_viewport_looks_through(edit, view, frame);
    fill_camera(&scene, camera, scene.aspect);
    scene.camera_matrix_sha256 = scene_camera_matrix_sha256(camera.camera, scene.aspect);
    if (request.overlay && instance_count != 0) {
        if (request.selected_model >= instance_count) {
            scene.error = "[FAIL] viewport: the selected model index " + std::to_string(request.selected_model) +
                          " is out of range: the scene has " + std::to_string(instance_count) +
                          " model instance(s) - the bone overlay belongs to the model the selection is on, so an"
                          " out of range index is refused instead of being read as model 0";
            return scene;
        }
        const std::size_t model = request.selected_model;
        const MotionValue *motion = edit.motion_of(model);
        fill_the_bone_overlay(&scene, model, *world[model].asset, *motion, poses[model], frame, view.candidate(),
                              request.selected_bones, request.selected_controller, request.main_bone);
    }
    fill_the_camera_gizmo(&scene, operators::the_scene_camera_at(edit, view, frame).camera, request.camera_selected,
                          the_camera_gizmo_is_drawn(view.editor_camera(), view.attached(), request.overlay));
    if (!camera.from_track) {
        scene.log.push_back(
            "[WARN] viewport: this motion has NOT ONE camera key, so the viewport uses the VMD camera KEY DEFAULTS"
            " (viewport_default_camera). This is not a default camera that was read, it is no camera that was read"
            "- the camera_source field and this line both say so.");
    }
    scene.identity = identity_of(scene, view.preview(), the_pose_sequence_of(poses), edit.identity().hex()).text();
    scene.log.push_back("[INFO] viewport(session): the CURRENT evaluation of session frame " + std::to_string(frame) +
                        " of the session (" + std::to_string(instance_count) +
                        " model instance(s)); the strips and the identity come from the same assembly implementation"
                        " (fill_instance_data)");
    scene.log.push_back("[INFO] viewport(session): camera source=" + scene.camera_source + " from_track=" +
                        (scene.camera_from_track ? "true" : "false") + " aspect=" + json::number(scene.aspect) +
                        " camera_matrix_sha256=" + scene.camera_matrix_sha256);
    scene.log.push_back("[INFO] viewport(session): vertices " +
                        std::to_string(scene.vertex_bytes / sizeof(float) / cpu_render::kViewportVertexFloats) +
                        " + indices " + std::to_string(scene.index_bytes / sizeof(std::uint32_t)) + " (" +
                        std::to_string(scene.vertex_bytes) + " + " + std::to_string(scene.index_bytes) +
                        " bytes once), bone matrices " + std::to_string(scene.bone_matrix_rows) + " x " +
                        std::to_string(sizeof(Mat4)) + " = " + std::to_string(scene.bone_matrix_bytes) +
                        " bytes and morph weights " + std::to_string(scene.morph_weight_bytes) +
                        " bytes every beat, identity=" + scene.identity);
    scene.ok = true;
    return scene;
}

}
}
