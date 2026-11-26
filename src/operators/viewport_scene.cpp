#include "operators/viewport_scene.h"
#include "core/evaluation_model_sources.h"

#include "core/log_line.h"
#include "io/text_builder.h"
#include "operators/derived_store.h"
#include "operators/values.h"
#include "operators/world.h"
#include "report/digest.h"
#include "session/model_assets.h"
#include "session/phase_ledger.h"
#include "session/selection.h"
#include "session/view_write.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>

namespace mmdm {
namespace session {
namespace {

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
        return io::refuse(error,
                          io::TextBuilder()
                              .literal("[FAIL] viewport: instance ")
                              .integer(static_cast<long long>(index))
                              .literal(" has a still mesh whose vertex count differs from the asset (the asset has ")
                              .integer(static_cast<long long>(asset.vertices.size()))
                              .literal(" vertices, the asset geometry ")
                              .integer(static_cast<long long>(geometry->still.vertex_count))
                              .literal(", the stream ")
                              .integer(static_cast<long long>(vertices.size()))
                              .literal(" float(s)): refuse to upload half a geometry"));
    }
    if (geometry->indices.size() % 3 != 0) {
        return io::refuse(
            error, io::TextBuilder()
                       .literal("[FAIL] viewport: instance ")
                       .integer(static_cast<long long>(index))
                       .literal(" has an index count ")
                       .integer(static_cast<long long>(geometry->indices.size()))
                       .literal(" that is not a multiple of 3 (PMX triangle indices must be): refuse to upload it"
                                " as a TriangleList"));
    }
    data->index = index;
    data->name = io::TextBuilder().literal(asset.name).literal(" #").integer(static_cast<long long>(index)).take();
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

void fill_beat_half(const ModelAsset &asset, const ModelEvaluation &evaluation, const std::string &version,
                    ViewportInstanceData *data) {
    bone_matrix_stream(asset, evaluation.bones, &data->beat.bone_matrices);
    data->beat.morph_weights = evaluation.morph_weights;
    data->beat.version = version;
}

void fill_camera(ViewportScene *scene, const values::SceneCamera &scene_camera, float aspect) {
    scene->camera = scene_camera.camera;
    scene->camera_source = values::scene_camera_source_label(scene_camera.origin);
    scene->camera_from_track = scene_camera.from_track;
    scene->matrices = camera_view_projection(scene->camera, aspect);
}

//   相机图形的两半都进这一层的事实：注视点那个圆点（屏幕常数大小）与视锥那八条世界线段，
//   于是画它的地方只有一处（gpu_render/bone_overlay_layer.cpp），两类深度行为也住在那一层里。
void fill_camera_gizmo(ViewportScene *scene, const CameraParameters &scene_camera, bool selected, bool drawn) {
    values::CameraGizmoFacts gizmo = values::camera_gizmo_of(scene_camera, scene->aspect, selected);
    if (!drawn)
        gizmo.drawn = false;
    values::BoneOverlayCameraGaze gaze;
    gaze.drawn = gizmo.drawn;
    gaze.selected = selected;
    gaze.look_at = scene_camera.look_at;
    scene->bone_overlay.gaze = gaze;
    scene->bone_overlay.frustum = camera_frustum_lines(gizmo);
}

//   骨骼叠加层的事实与它自己那一句读数：两条装配路（文件那一路与会话那一路）都从这一处填，
//   于是画出来的形状、颜色与"画了几根"永远出自装配的那一份骨架。
void fill_bone_overlay(ViewportScene *scene, int model_identity, const ModelAsset &asset, const MotionValue &motion,
                       const IkChainPlan *plan, const ModelEvaluation &evaluation, FrameIndex frame,
                       const GestureOverride &candidate, const std::vector<int> &selected,
                       const std::string &selected_controller, int main) {
    scene->bone_overlay = bone_overlay_facts_of(model_identity, asset, motion, plan, evaluation, frame, candidate,
                                                selected, selected_controller, main);
    const values::BoneOverlayFacts &facts = scene->bone_overlay;
    if (!facts.refusal.empty()) {
        scene->log.push_back(log_line(LogLevel::Warn, facts.refusal));
        return;
    }
    io::TextBuilder line;
    log_line(line, LogLevel::Info)
        .literal("viewport: bone overlay: bones ")
        .integer(facts.drawn + facts.filtered)
        .literal(", drawn ")
        .integer(facts.drawn)
        .literal(", filtered ")
        .integer(facts.filtered)
        .literal(", ik bones ")
        .integer(facts.ik_bones)
        .literal(", ik links ")
        .integer(facts.ik_links)
        .literal(", selected ")
        .integer(static_cast<long long>(facts.selected.size()))
        .literal(", main bone ")
        .integer(facts.main)
        .literal(", circles ")
        .integer(facts.circles)
        .literal(", squares ")
        .integer(facts.squares)
        .literal(", crosses ")
        .integer(facts.crosses)
        .literal(", centre solids ")
        .integer(facts.solids)
        .literal(", cone lines ")
        .integer(facts.cone_lines)
        .literal(", ik fills ")
        .integer(facts.ik_fills)
        .literal(", controller markers ")
        .integer(static_cast<long long>(facts.controllers.size()))
        .literal(", selected controller ")
        .literal(facts.selected_controller.empty() ? std::string_view("none")
                                                   : std::string_view(facts.selected_controller))
        .literal(", overlay model ")
        .integer(model_identity);
    scene->log.push_back(line.take());
}

ViewportBatchIdentity identity_of(const ViewportScene &scene, const std::string &preview,
                                  const std::string &edit_version) {
    ViewportBatchIdentity identity;
    identity.frame = scene.frame;
    identity.start_frame = scene.start_frame;
    identity.preview = preview;
    identity.edit_version = edit_version;
    for (const ViewportInstanceData &data : scene.instances) {
        identity.instances++;
        identity.vertices += data.vertex_count;
        identity.indices += data.still.indices.size();
    }
    return identity;
}

//   一份实例这一拍的姿态身份：模型的号来自场景，姿态号来自求值器给那一份模型的那一格 —— 不自己凑。
InstancePoseIdentity pose_identity_of(const ModelValue &model, const ModelEvaluation &evaluation) {
    InstancePoseIdentity identity;
    identity.model = model.model_identity();
    identity.pose = evaluation.pose_serial;
    return identity;
}

//   这一条实例的顶点流凭什么这么判：上一批什么都没拿着，就说没拿着；拿着的时候，说清还成立的与已经动过的
//   那些条件（姿态身份、这一份自己的版本、资产身份各一个）。
std::string stream_standing_why(bool held, bool pose, bool version, bool asset, bool written) {
    if (!held)
        return "nothing_held";
    io::TextBuilder why;
    const auto add = [&why](const char *name) {
        if (!why.value().empty())
            why.literal("_and_");
        why.literal(name);
    };
    if (written) {
        if (!pose)
            add("pose_moved");
        if (!version)
            add("version_moved");
        if (!asset)
            add("asset_moved");
        return why.value().empty() ? std::string("another_batch") : why.take();
    }
    if (pose)
        add("pose_held");
    if (version)
        add("version_held");
    return why.value().empty() ? std::string("asset_moved") : why.take();
}

//   上一批那一份字节里，这一份模型交出去的是哪一份：按模型的号找，不按位置（move_model 会换位置）。
const ViewportInstanceData *bytes_batch_holds(const std::vector<ViewportInstanceData> &resident, int model) {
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
std::string bone_stream_version(const std::vector<const ModelAsset *> &models,
                                const std::vector<ModelEvaluation> &results, std::size_t *rows_read) {
    DigestBuilder digest;
    digest.text("mmdm.bone-matrix-stream");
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
    return io::TextBuilder().literal("bones:").literal(digest.hex()).take();
}

//   一份实例自己那一串：同一个前缀、同一个摘要算法，只读这一份模型的骨矩阵与形态权重。场景里只有一份
//   模型时它与上面那一串逐字相同，于是逐实例切分不会让那一份工程的字节变成另一份。
std::string bone_stream_version_of_one(const ModelAsset &asset, const ModelEvaluation &result, std::size_t *rows_read) {
    DigestBuilder digest;
    digest.text("mmdm.bone-matrix-stream");
    std::vector<Mat4> rows;
    bone_matrix_stream(asset, result.bones, &rows);
    if (rows_read != nullptr)
        *rows_read += rows.size();
    digest.floats(reinterpret_cast<const float *>(rows.data()), rows.size() * sizeof(Mat4) / sizeof(float));
    digest.floats(result.morph_weights.data(), result.morph_weights.size());
    return io::TextBuilder().literal("bones:").literal(digest.hex()).take();
}

}

std::size_t viewport_instance_bytes(const ViewportInstanceData &instance) {
    std::size_t total = instance.name.size() + instance.beat.version.size() + instance.model_path.size();
    total += instance.beat.bone_matrices.size() * sizeof(Mat4);
    total += instance.beat.morph_weights.size() * sizeof(float);
    total += instance.textures.size() * sizeof(std::string);
    for (const std::string &texture : instance.textures)
        total += texture.size();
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
    forget_batch();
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

void ViewportAssembly::forget_batch() {
    resident_instances.clear();
    vertex_pools.clear();
    stream_writes.clear();
    skin_count = 0;
    skin_by_model.clear();
}

void ViewportAssembly::forget_model(int model) {
    vertex_pools.erase(model);
    for (std::size_t at = 0; at < resident_instances.size(); at++) {
        if (resident_instances[at].pose.model != model)
            continue;
        resident_instances.erase(resident_instances.begin() + static_cast<std::ptrdiff_t>(at));
        return;
    }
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

//   The name answers "is the window holding this very batch", so it carries the frame, the view, the edit data and the
//   counts it hands over - and no digest: which bytes these are is the batch's own cells (its pose digest, each
//   instance's version, the camera digest), read by whoever compares those.
std::string ViewportBatchIdentity::text() const {
    return io::TextBuilder()
        .literal("frame:")
        .integer(frame)
        .literal("/start:")
        .integer(start_frame)
        .literal("/preview:")
        .literal(preview)
        .literal("/edit:")
        .literal(edit_version)
        .literal("/instances:")
        .integer(static_cast<long long>(instances))
        .literal("/vertices:")
        .integer(static_cast<long long>(vertices))
        .literal("/indices:")
        .integer(static_cast<long long>(indices))
        .take();
}

std::string viewport_instance_vertex_sha256(const ViewportInstanceData &data) {
    return sha256_of_floats(data.still.vertices.data(), data.still.vertices.size());
}

std::string viewport_instance_index_sha256(const ViewportInstanceData &data) {
    return sha256_of_u32(data.still.indices.data(), data.still.indices.size());
}

const char *const kViewportSceneDigestVersion = "mmdm.viewport-digest";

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

bool same_bone_overlay(const values::BoneOverlayFacts &a, const values::BoneOverlayFacts &b) {
    if (a.refusal != b.refusal || a.selected != b.selected || a.selected_controller != b.selected_controller ||
        a.main != b.main || a.drawn != b.drawn || a.controllers.size() != b.controllers.size() ||
        a.filtered != b.filtered || a.circles != b.circles || a.squares != b.squares || a.crosses != b.crosses ||
        a.solids != b.solids || a.cone_lines != b.cone_lines || a.ik_fills != b.ik_fills || a.ik_bones != b.ik_bones ||
        a.ik_links != b.ik_links || a.bones.size() != b.bones.size())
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
        const values::BoneOverlayBoneFacts &one = a.bones[at];
        const values::BoneOverlayBoneFacts &other = b.bones[at];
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

ViewportScene assemble_viewport_scene(const SessionSceneRequest &request, const EditData &edit, const View &view) {
    values::PhaseTimer timer(values::Phase::ViewportAssembly);
    operators::DerivedStore &derived = operators::derived_store();
    ViewportAssembly &assembly = derived.assembly;
    ViewportScene scene;
    //   这一拍的写入记录从零开始：姿态没变时它停在空，装配失败时它也是空。
    assembly.stream_writes.clear();
    assembly.skin_count = 0;
    assembly.skin_by_model.clear();
    assembly.version_bone_matrix_rows = 0;
    //   The frame this batch is of: the one this session stands on - the value's cursor inside the timeline's own
    //   range - which is the cell every other reader of the frame asks.
    const FrameIndex frame = operators::frame_this_session_stands_on(edit, view);
    scene.frame = static_cast<int>(frame);
    scene.start_frame = static_cast<int>(edit.start_frame());
    scene.aspect = (request.width > 0 && request.height > 0)
                       ? static_cast<float>(request.width) / static_cast<float>(request.height)
                       : 1.6f;
    //   Which world this frame's pose is computed at is a cell of the view: a request that wants the export rule hands
    //   in a view that says so. The pose's key carries it, so two rules over one frame are two poses.
    const View world_view =
        request.world_start == values::WorldStartPoint::StartFrame ? write_preview(view, kPreviewExport) : view;
    operators::world_stands_on_frame(edit, world_view, frame);
    operators::bind_assets(edit);
    const std::vector<ModelEvaluation> &poses = derived.pose_at(edit, world_view, frame);
    //   0 份模型的会话照出一帧：这一批字节里一个实例都没有（顶点与索引都是 0），但帧号、相机与身份都在。
    const std::size_t instance_count = edit.models();
    //   The table the assembly reads: one row per model position, its asset and the transform it stands at.
    const std::vector<EvaluationModelSource> world = evaluation_model_sources_of(edit, derived.assets);
    if (poses.size() != instance_count) {
        io::refuse(&scene.error, io::TextBuilder()
                                     .literal("[FAIL] viewport: the evaluated result does not line up with the scene"
                                              " instance (")
                                     .integer(static_cast<long long>(poses.size()))
                                     .literal(" vs ")
                                     .integer(static_cast<long long>(instance_count))
                                     .literal("): refuse to upload misaligned geometry"));
        return scene;
    }

    //   这一份资产几何：索引流与材质段住在它里面（换了资产就是另一份，那两族要重建）。
    std::vector<AssetGeometryRef> geometries;
    std::vector<char> geometry_reused(instance_count, 0);
    geometries.reserve(instance_count);
    for (std::size_t i = 0; i < instance_count; i++) {
        bool reused = false;
        if (world[i].asset == nullptr) {
            io::refuse(&scene.error, io::TextBuilder()
                                         .literal("[FAIL] viewport: model ")
                                         .integer(static_cast<long long>(i))
                                         .literal(" has no asset this session parsed"));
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
        const InstancePoseIdentity pose = pose_identity_of(*model_value, poses[i]);
        const ViewportInstanceData *held = bytes_batch_holds(assembly.resident_instances, pose.model);
        const bool pose_is_ones_batch_holds = held != nullptr && held->pose.same_as(pose);
        //   这一份实例这一拍的版本：姿态没动就是上一批那一个号；姿态动过才现算这一份自己的内容摘要
        //   （这一笔是这一格唯一读骨矩阵的地方）。
        std::string version;
        if (pose_is_ones_batch_holds)
            version = held->beat.version;
        else
            version = bone_stream_version_of_one(instance, poses[i], &version_rows);
        //   第二条路答的是同一件事的另一半：重发一份一模一样的姿态不该被当成另一批字节。
        const bool version_is_ones_batch_holds = held != nullptr && held->beat.version == version;
        const bool asset_is_one_batch_holds = held != nullptr && held->still.geometry != nullptr &&
                                              held->still.geometry->id == geometries[i]->id &&
                                              held->vertex_count == geometries[i]->still.vertex_count;
        const bool beat_holds = (pose_is_ones_batch_holds || version_is_ones_batch_holds) && asset_is_one_batch_holds;
        ViewportInstanceData data;
        if (beat_holds) {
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
            fill_beat_half(instance, poses[i], version, &data);
            data.pose = pose;
            //   这一处是那条记录唯一的一次写入：下面那三格都是它的读者。
            assembly.stream_writes.push_back(pose.model);
        }
        {
            InstanceStreamStanding standing;
            standing.model = pose.model;
            standing.written = !beat_holds;
            standing.why = stream_standing_why(held != nullptr, pose_is_ones_batch_holds, version_is_ones_batch_holds,
                                               asset_is_one_batch_holds, standing.written);
            scene.stream_standings.push_back(standing);
        }
        //   位置会换（move_model 换的是位置），号不会：这一份此刻在第几条是这一拍的事。
        data.index = i;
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
    //   那条记录的三个读者：合计、按场景次序的那几行，以及"这拍写了几个实例的顶点流"那一格。
    assembly.skin_count = assembly.stream_writes.size();
    assembly.skin_by_model.clear();
    if (!assembly.stream_writes.empty())
        assembly.skin_by_model.assign(instance_count, 0);
    for (const int model : assembly.stream_writes) {
        const std::size_t at = operators::index_of_model(edit, model);
        if (at < instance_count)
            assembly.skin_by_model[at] += 1;
    }
    scene.skin_count = assembly.skin_count;
    scene.skin_by_model = assembly.skin_by_model;
    scene.written_instances = assembly.stream_writes;
    assembly.resident_instances = scene.instances;

    const values::SceneCamera camera = operators::camera_viewport_looks_through(edit, view, frame);
    fill_camera(&scene, camera, scene.aspect);
    scene.camera_matrix_sha256 = values::scene_camera_matrix_sha256(camera.camera, scene.aspect);
    if (request.overlay && instance_count != 0) {
        if (request.selected_model >= instance_count) {
            io::refuse(&scene.error, io::TextBuilder()
                                         .literal("[FAIL] viewport: the selected model index ")
                                         .integer(static_cast<long long>(request.selected_model))
                                         .literal(" is out of range: the scene has ")
                                         .integer(static_cast<long long>(instance_count))
                                         .literal(" model instance(s) - the bone overlay belongs to the model the"
                                                  " selection is on, so an out of range index is refused instead of"
                                                  " being read as model 0"));
            return scene;
        }
        const std::size_t model = request.selected_model;
        const MotionValue *motion = edit.motion_of(model);
        const operators::ChainPlanLookup planned = operators::chains_planned_for(*world[model].asset);
        fill_bone_overlay(&scene, world[model].model_identity, *world[model].asset, *motion, planned.plan, poses[model],
                          frame, view.candidate(), request.selected_bones, request.selected_controller,
                          request.main_bone);
    }
    fill_camera_gizmo(&scene, operators::scene_camera_at(edit, view, frame).camera, request.camera_selected,
                      values::camera_gizmo_is_drawn(view.editor_camera(), view.attached(), request.overlay));
    if (!camera.from_track) {
        scene.log.push_back(
            log_line(LogLevel::Warn,
                     "viewport: this motion has NOT ONE camera key, so the viewport uses the VMD camera KEY DEFAULTS"
                     " (viewport_default_camera). This is not a default camera that was read, it is no camera that was"
                     " read- the camera_source field and this line both say so."));
    }
    scene.identity = identity_of(scene, view.preview(), edit.identity().hex()).text();
    {
        io::TextBuilder line;
        log_line(line, LogLevel::Info)
            .literal("viewport(session): the CURRENT evaluation of session frame ")
            .integer(frame)
            .literal(" of the session (")
            .integer(static_cast<long long>(instance_count))
            .literal(" model instance(s)); the strips and the identity come from the same assembly implementation"
                     " (fill_instance_data)");
        scene.log.push_back(line.take());
    }
    {
        io::TextBuilder line;
        log_line(line, LogLevel::Info)
            .literal("viewport(session): camera source=")
            .literal(scene.camera_source)
            .literal(" from_track=")
            .truth(scene.camera_from_track)
            .literal(" aspect=")
            .number(static_cast<double>(scene.aspect))
            .literal(" camera_matrix_sha256=")
            .literal(scene.camera_matrix_sha256);
        scene.log.push_back(line.take());
    }
    {
        io::TextBuilder line;
        log_line(line, LogLevel::Info)
            .literal("viewport(session): vertices ")
            .integer(static_cast<long long>(scene.vertex_bytes / sizeof(float) / cpu_render::kViewportVertexFloats))
            .literal(" + indices ")
            .integer(static_cast<long long>(scene.index_bytes / sizeof(std::uint32_t)))
            .literal(" (")
            .integer(static_cast<long long>(scene.vertex_bytes))
            .literal(" + ")
            .integer(static_cast<long long>(scene.index_bytes))
            .literal(" bytes once), bone matrices ")
            .integer(static_cast<long long>(scene.bone_matrix_rows))
            .literal(" x ")
            .integer(static_cast<long long>(sizeof(Mat4)))
            .literal(" = ")
            .integer(static_cast<long long>(scene.bone_matrix_bytes))
            .literal(" bytes and morph weights ")
            .integer(static_cast<long long>(scene.morph_weight_bytes))
            .literal(" bytes every beat, identity=")
            .literal(scene.identity);
        scene.log.push_back(line.take());
    }
    scene.ok = true;
    return scene;
}

}
}
