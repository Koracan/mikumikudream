#include "session/viewport_scene.h"
#include "core/env.h"

#include "eval/skeleton_evaluator.h"
#include "session/phase_ledger.h"
#include "session/selection.h"
#include "session/timeline.h"
#include "io/json_writer.h"
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "report/digest.h"

#include <algorithm>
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

AssetIdentity asset_identity_of(const ModelInstance &instance) {
    AssetIdentity identity;
    identity.source_path = instance.asset->key.path;
    identity.source_bytes = instance.asset->key.size;
    identity.source_written = instance.asset->key.modified;
    identity.vertices = instance.vertices().size();
    identity.indices = instance.indices().size();
    identity.materials = instance.materials().size();
    return identity;
}

void build_material_segments(const ModelInstance &instance, std::vector<cpu_render::MaterialSegment> *segments) {
    segments->resize(instance.materials().size());
    std::uint32_t offset = 0;
    for (std::size_t m = 0; m < instance.materials().size(); m++) {
        const Material &material = instance.materials()[m];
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

void write_vertex_stream(VertexStreamPool &pool, std::shared_ptr<std::vector<float>> &buffer, const SkinMesh &still,
                         const CorruptSpec &corrupt, std::size_t index) {
    ++pool.writes;
    //   不变量：会话不许写一块别人还拿着的那一块（视口手里那份就是"已经交出去的"）。这一格量它。
    if (buffer.use_count() > 1)
        ++pool.writes_on_a_held_buffer;
    //   这一半只在资产换的那一刻写一次：尺寸不变就原地覆写，于是同一份资产连拍十拍只有第一拍真的写。
    buffer->resize(still.rest.size());
    if (!still.rest.empty())
        std::copy(still.rest.begin(), still.rest.end(), buffer->begin());
    //   注入：把一条实例的那一个顶点挪一格（判据用；静置网格是这一批里唯一逐顶点的字节）。
    if (corrupt.present && corrupt.instance == index && corrupt.vertex < still.vertex_count) {
        float *vertex = buffer->data() + corrupt.vertex * cpu_render::kViewportVertexFloats;
        vertex[0] += corrupt.delta.x;
        vertex[1] += corrupt.delta.y;
        vertex[2] += corrupt.delta.z;
    }
}

bool fill_instance_data(std::size_t index, const ModelInstance &instance, const AssetGeometryRef &geometry,
                        const VertexStream &vertices, ViewportInstanceData *data, std::string *error) {
    if (geometry->still.vertex_count != instance.vertices().size() || vertices.size() != geometry->still.rest.size()) {
        *error = "[FAIL] viewport: instance " + std::to_string(index) +
                 " has a still mesh whose vertex count differs from the asset (the asset has " +
                 std::to_string(instance.vertices().size()) + " vertices, the asset geometry " +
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
    data->name = instance.name + " #" + std::to_string(index);
    data->transform = instance.transform;
    data->model_matrix = instance_matrix(instance.transform);
    data->still.vertices = vertices;
    data->still.geometry = geometry;
    data->still.indices = IndexStream(geometry->indices.data(), geometry->indices.size());
    data->still.materials = MaterialSegments(geometry->materials.data(), geometry->materials.size());
    data->model_path = instance.source_path;
    data->textures.reserve(instance.textures().size());
    for (const Texture &texture : instance.textures())
        data->textures.push_back(texture.path);
    data->vertex_count = geometry->still.vertex_count;
    data->triangle_count = geometry->indices.size() / 3;
    return true;
}

//   每拍变的那一半：这一拍的骨矩阵流与形态权重，加上它的版本号（三样一起是"这一拍交出去的负载"）。
//   形态权重按每四个一行传（着色器里那一条 uniform 是四个 float 一行）：这一行的字节数就是行数乘四。
std::size_t morph_weight_row_bytes(std::size_t count) { return ((count + 3) / 4) * 4 * sizeof(float); }

void fill_the_beat_half(const ModelInstance &instance, const ModelEvaluation &evaluation, const std::string &version,
                        ViewportInstanceData *data) {
    bone_matrix_stream(instance, evaluation.bones, &data->beat.bone_matrices);
    data->beat.morph_weights = evaluation.morph_weights;
    data->beat.version = version;
}

void fill_camera(ViewportScene *scene, const SessionCamera &session_camera, float aspect) {
    scene->camera = session_camera.camera;
    scene->camera_source = session_camera.source;
    scene->camera_from_track = session_camera.from_track;
    scene->matrices = camera_view_projection(scene->camera, aspect);
}

//   骨骼叠加层的事实与它自己那一句读数：两条装配路（文件那一路与会话那一路）都从这一处填，
//   于是画出来的形状、颜色与"画了几根"永远出自装配的那一份骨架。
void fill_the_bone_overlay(ViewportScene *scene, std::size_t model_index, const ModelInstance &model,
                           const ModelEvaluation &evaluation, FrameIndex frame, const GestureOverride &candidate,
                           const std::vector<int> &selected, const std::string &selected_controller, int main) {
    scene->bone_overlay =
        bone_overlay_facts_of(model_index, model, evaluation, frame, candidate, selected, selected_controller, main);
    const BoneOverlayFacts &facts = scene->bone_overlay;
    std::string injection_warning;
    if (controller_markers_dropped_by_injection(&injection_warning) && !injection_warning.empty())
        scene->log.push_back(injection_warning);
    if (cross_markers_dropped_by_injection(&injection_warning) && !injection_warning.empty())
        scene->log.push_back(injection_warning);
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
        identity.indices += data.still.indices.size();
        identity.instance_poses += (identity.instance_poses.empty() ? "" : ",") + data.pose.text();
    }
    return identity;
}

constexpr const char *kPoseIdentityFromTheBatchEnv = "MMDM_VIEWPORT_POSE_IDENTITY_FROM_THE_BATCH";

bool the_pose_identity_comes_from_the_batch() {
    const char *injected = mmdm::environment(kPoseIdentityFromTheBatchEnv);
    return injected != nullptr && *injected != '\0';
}

//   一份实例这一拍的姿态身份：模型的号来自场景，姿态号来自求值器给那一份模型的那一格 —— 不自己凑。
//   注入那一支把姿态号换成整批那个合并号：改一份模型于是让每一份的身份一起变，而装配看不出来。
InstancePoseIdentity the_pose_identity_of(const ModelInstance &instance, const ModelEvaluation &evaluation,
                                          long long the_batch_number) {
    InstancePoseIdentity identity;
    identity.model = instance.identity;
    identity.pose = the_pose_identity_comes_from_the_batch() ? the_batch_number : evaluation.pose_serial;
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
std::string the_bone_stream_version(const std::vector<ModelInstance> &models,
                                    const std::vector<ModelEvaluation> &results, std::size_t *rows_read) {
    DigestBuilder digest;
    digest.text("mmdm.bone-matrix-stream/1");
    std::vector<Mat4> rows;
    for (std::size_t i = 0; i < models.size(); i++) {
        if (i >= results.size())
            break;
        bone_matrix_stream(models[i], results[i].bones, &rows);
        if (rows_read != nullptr)
            *rows_read += rows.size();
        digest.floats(reinterpret_cast<const float *>(rows.data()), rows.size() * sizeof(Mat4) / sizeof(float));
        digest.floats(results[i].morph_weights.data(), results[i].morph_weights.size());
    }
    return "bones:" + digest.hex();
}

//   一份实例自己那一串：同一个前缀、同一个摘要算法，只读这一份模型的骨矩阵与形态权重。场景里只有一份
//   模型时它与上面那一串逐字相同，于是逐实例切分不会让那一份工程的字节变成另一份。
std::string the_bone_stream_version_of_one(const ModelInstance &model, const ModelEvaluation &result,
                                           std::size_t *rows_read) {
    DigestBuilder digest;
    digest.text("mmdm.bone-matrix-stream/1");
    std::vector<Mat4> rows;
    bone_matrix_stream(model, result.bones, &rows);
    if (rows_read != nullptr)
        *rows_read += rows.size();
    digest.floats(reinterpret_cast<const float *>(rows.data()), rows.size() * sizeof(Mat4) / sizeof(float));
    digest.floats(result.morph_weights.data(), result.morph_weights.size());
    return "bones:" + digest.hex();
}

//   反证那一个开关：把逐实例版本退回成整批一个摘要 —— 每拍把所有模型的骨矩阵读一遍。
constexpr const char *kVersionFromTheBatchEnv = "MMDM_BONE_STREAM_VERSION_FROM_THE_BATCH";

bool the_version_comes_from_the_batch() {
    const char *injected = mmdm::environment(kVersionFromTheBatchEnv);
    return injected != nullptr && *injected != '\0';
}

//   注入的那一声警告：装配的 log 不落到答案上，所以它走 stderr；一份进程只印一次。
void warn_about_the_injection(const char *name, const char *what) {
    static std::string already_warned;
    if (already_warned == name)
        return;
    already_warned = name;
    std::fprintf(stderr, "[WARN] viewport: $%s=%s is injected: %s This is a TEST INJECTION, not a normal path.\n", name,
                 mmdm::environment(name), what);
    std::fflush(stderr);
}

//   另一个反证开关（冻住这一半的版本号）：装配一直认为"还是那一份"，于是摘要停住、上传账归零。
const char *the_frozen_bone_stream_version() {
    const char *injected = mmdm::environment(kPoseIdentityEnv);
    return injected != nullptr && *injected != '\0' ? injected : nullptr;
}

}

std::string InstancePoseIdentity::text() const { return std::to_string(model) + "=" + std::to_string(pose); }

bool viewport_pose_identity_is_frozen() {
    const char *injected = mmdm::environment(kPoseIdentityEnv);
    return injected != nullptr && *injected != '\0';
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

AssetGeometryRef AssetGeometryCache::geometry_for(const ModelInstance &model, bool *reused) {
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
    geometry->indices = model.indices();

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
           "/pose:" + std::to_string(sequence) + "/edit:" + std::to_string(edit_version) +
           "/instances:" + std::to_string(instances) + "/vertices:" + std::to_string(vertices) +
           "/indices:" + std::to_string(indices) +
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
    const std::vector<ModelEvaluation> &after = evaluator.results();
    const std::string version = the_bone_stream_version(world.models, after, nullptr);
    for (std::size_t i = 0; i < kInstanceCount; i++) {
        const ModelInstance &instance = world.models[i];

        ViewportInstanceData data;

        if (corrupt.present && corrupt.instance == i && corrupt.vertex >= instance.vertices().size()) {
            scene.error = "[FAIL] viewport: $" + std::string(kCorruptEnv) + " names the vertex number " +
                          std::to_string(corrupt.vertex) + " which is out of range (instance " + std::to_string(i) +
                          " has only " + std::to_string(instance.vertices().size()) + " vertices)";
            return scene;
        }

        bool geometry_reused = false;
        const AssetGeometryRef geometry = assets.geometry_for(instance, &geometry_reused);
        if (vertex_pools.size() <= i)
            vertex_pools.resize(i + 1);
        std::shared_ptr<std::vector<float>> &buffer = vertex_pools[i].take();
        write_vertex_stream(vertex_pools[i], buffer, geometry->still, corrupt, i);

        std::string fill_error;
        if (!fill_instance_data(i, instance, geometry, VertexStream(buffer), &data, &fill_error)) {
            scene.error = fill_error;
            return scene;
        }
        fill_the_beat_half(instance, after[i], version, &data);
        data.pose = the_pose_identity_of(instance, after[i], evaluator.pose_serial());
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

    if (request.bones) {
        //   这一层的骨出自哪一份实例由请求说：这条数据路径没有选中项，所以缺省是第一份，越界按名拒绝。
        if (request.bones_model >= kInstanceCount) {
            scene.error = "[FAIL] viewport: the bone overlay is asked for the model " +
                          std::to_string(request.bones_model) + ", and this run assembles " +
                          std::to_string(kInstanceCount) +
                          " instance(s) - an out of range index is refused instead of being read as instance 0";
            return scene;
        }
        fill_the_bone_overlay(&scene, request.bones_model, world.models[request.bones_model],
                              results[request.bones_model], static_cast<FrameIndex>(request.frame), GestureOverride{},
                              std::vector<int>(), std::string(), -1);
    }

    scene.identity = identity_of(scene, "data-path", 0, 0).text();

    scene.log.push_back("[INFO] viewport: model '" + model.name + "' (" + std::to_string(model.vertices().size()) +
                        " vertices, " + std::to_string(model.skeleton().bones.size()) + " bones) x " +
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
        " (the viewport and the pick use the same session camera; this identity is the one reconciled against the pick)");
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

ViewportScene build_viewport_scene_from_session(const SessionSceneRequest &request, TimelineSession &session) {
    ViewportAssembly assembly;
    return assemble_viewport_scene(request, session, &assembly);
}

ViewportScene assemble_viewport_scene(const SessionSceneRequest &request, TimelineSession &session,
                                      ViewportAssembly *assembly) {
    PhaseTimer timer(Phase::ViewportAssembly);
    ViewportScene scene;
    //   这一拍的写入记录从零开始：姿态没变时它停在空，装配失败时它也是空。
    assembly->stream_writes.clear();
    assembly->skin_count = 0;
    assembly->skin_by_model.clear();
    assembly->version_bone_matrix_rows = 0;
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
    //   0 份模型的会话照出一帧：这一批字节里一个实例都没有（顶点与索引都是 0），但帧号、相机与身份都在。
    const Scene &world = session.scene();
    const std::size_t instance_count = world.models.size();
    if (session.evaluator().results().size() != instance_count) {
        scene.error = "[FAIL] viewport: the evaluated result does not line up with the scene instance (" +
                      std::to_string(session.evaluator().results().size()) + " vs " + std::to_string(instance_count) +
                      "): refuse to upload misaligned geometry";
        return scene;
    }

    //   这一份资产几何：索引流与材质段住在它里面（换了资产就是另一份，那两族要重建）。
    std::vector<AssetGeometryRef> geometries;
    std::vector<char> geometry_reused(instance_count, 0);
    geometries.reserve(instance_count);
    for (std::size_t i = 0; i < instance_count; i++) {
        bool reused = false;
        geometries.push_back(assembly->assets.geometry_for(world.models[i], &reused));
        geometry_reused[i] = reused ? 1 : 0;
    }

    //   这一拍新写出去的那一半的版本：它由内容算，于是"号没变"就是"这些字节没变"（设备上那一份仍是这一份）。
    //   相机不在里面：转视角不改姿态。这一份实例姿态没动就沿用上一批那一个号（不重算、也不读它那一份骨矩阵）。
    const std::vector<ModelEvaluation> &evaluations = session.evaluator().results();
    const long long the_batch_number = session.evaluator().pose_serial();
    const bool the_identities_are_frozen = viewport_pose_identity_is_frozen();
    const char *the_frozen_version = the_frozen_bone_stream_version();
    const bool the_identities_come_from_the_batch = the_pose_identity_comes_from_the_batch();
    if (the_identities_come_from_the_batch) {
        warn_about_the_injection(kPoseIdentityFromTheBatchEnv,
                                 "every instance's pose identity is the batch's, and that one number alone decides"
                                 " the hit - this instance's own version does not answer for it (counter-proof:"
                                 " back to one identity per batch, one model moving must write every instance).");
    }
    if (the_identities_are_frozen) {
        scene.log.push_back(
            std::string("[WARN] viewport: $") + kPoseIdentityEnv +
            " is injected: every instance keeps the pose identity it already had, so the assembly believes the"
            " bytes it holds are still this beat's. This is a TEST INJECTION (counter-proof: a frozen pose"
            " identity must freeze the picture), not a normal path.");
    }
    //   反证：整批一个摘要，于是每一拍都把两份模型的骨矩阵读一遍。
    std::size_t version_rows = 0;
    std::string the_batch_version;
    const bool the_versions_come_from_the_batch = the_version_comes_from_the_batch();
    if (the_versions_come_from_the_batch) {
        the_batch_version = the_bone_stream_version(world.models, evaluations, &version_rows);
        warn_about_the_injection(kVersionFromTheBatchEnv,
                                 "one summary covers every model, so the version is computed from every model's"
                                 " bone matrices on every beat (counter-proof: the per-instance version must go"
                                 " red and that count must jump back to every model's rows).");
    }

    for (std::size_t i = 0; i < instance_count; i++) {
        const ModelInstance &instance = world.models[i];
        const InstancePoseIdentity pose = the_pose_identity_of(instance, evaluations[i], the_batch_number);
        const ViewportInstanceData *held = the_bytes_the_batch_holds(assembly->resident_instances, pose.model);
        const bool the_pose_is_the_ones_the_batch_holds =
            held != nullptr && (the_identities_are_frozen || held->pose.same_as(pose));
        //   这一份实例这一拍的版本：冻住那一支是那个常量；反证那一支是整批一个摘要；姿态没动就是上一批
        //   那一个号；姿态动过才现算这一份自己的内容摘要（这一笔是这一格唯一读骨矩阵的地方）。
        std::string version;
        if (the_frozen_version != nullptr)
            version = the_frozen_version;
        else if (the_versions_come_from_the_batch)
            version = the_batch_version;
        else if (the_pose_is_the_ones_the_batch_holds)
            version = held->beat.version;
        else
            version = the_bone_stream_version_of_one(instance, evaluations[i], &version_rows);
        //   第二条路答的是同一件事的另一半：重发一份一模一样的姿态不该被当成另一批字节。逐实例版本是另一条
        //   同样成立的判据，所以"退回整批身份"那一臂要它闭嘴，否则那一臂会被它挡回来而红不了。
        const bool the_version_is_the_ones_the_batch_holds =
            !the_identities_come_from_the_batch && held != nullptr && held->beat.version == version;
        const bool the_asset_is_the_one_the_batch_holds = held != nullptr && held->still.geometry != nullptr &&
                                                          held->still.geometry->id == geometries[i]->id &&
                                                          held->vertex_count == geometries[i]->still.vertex_count;
        const bool the_beat_holds = (the_pose_is_the_ones_the_batch_holds || the_version_is_the_ones_the_batch_holds) &&
                                    the_asset_is_the_one_the_batch_holds;
        ViewportInstanceData data;
        if (the_beat_holds) {
            data = *held;
        } else {
            VertexStreamPool &pool = assembly->vertex_pools[pose.model];
            std::shared_ptr<std::vector<float>> &buffer = pool.take();
            write_vertex_stream(pool, buffer, geometries[i]->still, CorruptSpec{}, i);
            std::string fill_error;
            if (!fill_instance_data(i, instance, geometries[i], VertexStream(buffer), &data, &fill_error)) {
                scene.error = fill_error;
                return scene;
            }
            //   这一拍真的变的那一半：每骨一行，外加最后那一行单位矩阵。
            fill_the_beat_half(instance, evaluations[i], version, &data);
            data.pose = pose;
            //   这一处是那条记录唯一的一次写入：下面那三格都是它的读者。
            assembly->stream_writes.push_back(pose.model);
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
    assembly->version_bone_matrix_rows = version_rows;
    scene.bone_matrix_sha256 = sha256_of_the_bone_stream(scene);
    //   那条记录的三个读者：合计、按场景次序的那几行，以及"这拍写了几个实例的顶点流"那一格。
    assembly->skin_count = assembly->stream_writes.size();
    assembly->skin_by_model.clear();
    if (!assembly->stream_writes.empty())
        assembly->skin_by_model.assign(instance_count, 0);
    for (const int model : assembly->stream_writes) {
        for (std::size_t i = 0; i < instance_count; i++) {
            if (world.models[i].identity != model)
                continue;
            assembly->skin_by_model[i] += 1;
            break;
        }
    }
    scene.skin_count = assembly->skin_count;
    scene.skin_by_model = assembly->skin_by_model;
    scene.written_instances = assembly->stream_writes;
    assembly->resident_instances = scene.instances;

    const SessionCamera camera = session.camera_at(static_cast<FrameIndex>(request.frame));
    fill_camera(&scene, camera, scene.aspect);
    scene.camera_matrix_sha256 = session.camera_matrix_sha256(static_cast<FrameIndex>(request.frame), scene.aspect);
    if (request.bones && instance_count != 0) {
        if (request.selected_model >= instance_count) {
            scene.error = "[FAIL] viewport: the selected model index " + std::to_string(request.selected_model) +
                          " is out of range: the scene has " + std::to_string(instance_count) +
                          " model instance(s) - the bone overlay belongs to the model the selection is on, so an"
                          " out of range index is refused instead of being read as model 0";
            return scene;
        }
        const std::size_t model = request.selected_model;
        fill_the_bone_overlay(&scene, model, world.models[model], session.evaluator().results()[model],
                              static_cast<FrameIndex>(request.frame), session.gesture_override(),
                              request.selected_bones, request.selected_controller, request.main_bone);
    }
    if (!camera.from_track) {
        scene.log.push_back(
            "[WARN] viewport: this motion has NOT ONE camera key, so the viewport uses the VMD camera KEY DEFAULTS"
            " (viewport_default_camera). This is not a default camera that was read, it is no camera that was read"
            "- the camera_source field and this line both say so.");
    }
    scene.identity =
        identity_of(scene, session.preview_text(), session.evaluator().pose_serial(), session.edit_version()).text();
    scene.log.push_back("[INFO] viewport(session): the CURRENT evaluation of session frame " +
                        std::to_string(request.frame) + " of the session (" + std::to_string(instance_count) +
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
