#include "gui/viewport_scene.h"

#include "eval/skeleton_evaluator.h"
#include "gui/phase_ledger.h"   // 分相累计：装配（含它顺手触发的那一次重放）记在装配那一相里
#include "gui/timeline.h"
#include "io/json_writer.h"
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "report/sha256.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>

namespace mmdm {
namespace gui {
namespace {

constexpr const char *kCorruptEnv = "MMDM_VIEWPORT_CORRUPT_VERTEX";

std::string jvec3(const Vec3 &value) {
    return "[" + json::number(value.x) + "," + json::number(value.y) + "," + json::number(value.z) +
           "]";
}

std::string jquat(const Vec4 &value) {
    return "[" + json::number(value.x) + "," + json::number(value.y) + "," + json::number(value.z) +
           "," + json::number(value.w) + "]";
}

std::string jmatrix(const Mat4 &matrix) {
    std::string out = "[";
    for (int i = 0; i < 16; i++) {
        if (i != 0) out += ",";
        out += json::number(matrix.m[i]);
    }
    out += "]";
    return out;
}

Mat4 instance_matrix(const InstanceTransform &transform) {
    const InstanceTransformBasis basis = instance_transform_basis(transform);
    Mat4 matrix;   // 默认单位阵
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
    if (text.empty()) return false;
    char *end = nullptr;
    const unsigned long long value = std::strtoull(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0') return false;
    *out = static_cast<std::size_t>(value);
    return true;
}

bool parse_float(const std::string &text, float *out) {
    if (text.empty()) return false;
    char *end = nullptr;
    const float value = std::strtof(text.c_str(), &end);
    if (end == nullptr || *end != '\0') return false;
    *out = value;
    return true;
}

CorruptSpec parse_corrupt_vertex(const std::string &text) {
    CorruptSpec spec;
    if (text.empty()) return spec;
    spec.present = true;
    const std::string syntax = "syntax <instance>:<vertex>:<dx>,<dy>,<dz> (for example 0:17:100,0,0)";
    const std::size_t first = text.find(':');
    const std::size_t second = first == std::string::npos ? std::string::npos : text.find(':', first + 1);
    if (first == std::string::npos || second == std::string::npos) {
        spec.ok = false;
        spec.error = std::string("[FAIL] viewport: $") + kCorruptEnv + "='" + text +
                     "' does not contain two ':' - " + syntax;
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
        if (!(component == component)) {   // NaN
            spec.ok = false;
            spec.error = std::string("[FAIL] viewport: $") + kCorruptEnv + "='" + text +
                         "' has a NaN in the delta - " + syntax;
            return spec;
        }
    }
    return spec;
}

std::string sha256_of_instance_vertices(const ViewportScene &scene) {
    Sha256 hash;
    for (const ViewportInstanceData &data : scene.instances) {
        if (!data.vertices.empty()) hash.update(data.vertices.data(), data.vertices.size() * sizeof(float));
    }
    return hash.hex_digest();
}

std::string sha256_of_instance_indices(const ViewportScene &scene) {
    Sha256 hash;
    for (const ViewportInstanceData &data : scene.instances) {
        if (!data.indices.empty()) hash.update(data.indices.data(), data.indices.size() * sizeof(std::uint32_t));
    }
    return hash.hex_digest();
}

bool fill_instance_data(std::size_t index, const ModelInstance &instance,
                        const std::vector<Vec3> &positions, const std::vector<Vec3> &normals,
                        ViewportInstanceData *data, std::string *error) {
    if (positions.size() != instance.vertices.size() || normals.size() != positions.size()) {
        *error = "[FAIL] viewport: instance " + std::to_string(index) +
                 " has a skinned result whose vertex count differs from the asset (the asset has " + std::to_string(instance.vertices.size()) +
                 " vertices, skinned positions " + std::to_string(positions.size()) + ", normals " +
                 std::to_string(normals.size()) + "): refuse to upload half a geometry";
        return false;
    }
    if (instance.indices.size() % 3 != 0) {
        *error = "[FAIL] viewport: instance " + std::to_string(index) + " has an index count " +
                 std::to_string(instance.indices.size()) +
                 " that is not a multiple of 3 (PMX triangle indices must be): refuse to upload it as a TriangleList";
        return false;
    }
    data->index = index;
    data->name = instance.name + " #" + std::to_string(index);
    data->transform = instance.transform;
    data->model_matrix = instance_matrix(instance.transform);
    data->vertices.resize(positions.size() * kViewportVertexFloats);
    for (std::size_t v = 0; v < positions.size(); v++) {
        float *out = data->vertices.data() + v * kViewportVertexFloats;
        out[0] = positions[v].x;
        out[1] = positions[v].y;
        out[2] = positions[v].z;
        out[3] = normals[v].x;
        out[4] = normals[v].y;
        out[5] = normals[v].z;
    }
    data->indices = instance.indices;
    data->vertex_count = positions.size();
    data->triangle_count = instance.indices.size() / 3;
    //   这两份内容摘要**不在这里算**：这是每一拍都要走的装配，而它们的读者只有"点名要这两枚值"
    //   的那两条路（--viewport-dump 与 gizmo 的证据）—— 谁要谁现算，值与这里那批字节逐位对应。
    return true;
}

void fill_camera(ViewportScene *scene, const SessionCamera &session_camera, float aspect) {
    scene->camera = session_camera.camera;
    scene->camera_source = session_camera.source;
    scene->camera_from_track = session_camera.from_track;
    scene->matrices = camera_view_projection(scene->camera, aspect);
}

//   这一批的**身份**：几格数出来的东西，一个字节都不喂给 sha256（"字节一模一样"是另一件事，
//   由点名的那条入口现算）。
ViewportBatchIdentity identity_of(const ViewportScene &scene, const std::string &preview,
                                  long long sequence, long long edit_version) {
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

}  // namespace

std::string ViewportBatchIdentity::text() const {
    return "frame:" + std::to_string(frame) + "/start:" + std::to_string(start_frame) + "/preview:" +
           preview + "/sequence:" + std::to_string(sequence) + "/edit:" + std::to_string(edit_version) +
           "/instances:" + std::to_string(instances) + "/vertices:" + std::to_string(vertices) +
           "/indices:" + std::to_string(indices);
}

std::string viewport_instance_vertex_sha256(const ViewportInstanceData &data) {
    Sha256 hash;
    if (!data.vertices.empty()) hash.update(data.vertices.data(), data.vertices.size() * sizeof(float));
    return hash.hex_digest();
}

std::string viewport_instance_index_sha256(const ViewportInstanceData &data) {
    Sha256 hash;
    if (!data.indices.empty()) {
        hash.update(data.indices.data(), data.indices.size() * sizeof(std::uint32_t));
    }
    return hash.hex_digest();
}

std::string viewport_scene_fingerprint(const ViewportScene &scene) {
    Sha256 hash;
    for (const ViewportInstanceData &data : scene.instances) {
        if (!data.vertices.empty()) hash.update(data.vertices.data(), data.vertices.size() * sizeof(float));
    }
    for (const ViewportInstanceData &data : scene.instances) {
        if (!data.indices.empty()) hash.update(data.indices.data(), data.indices.size() * sizeof(std::uint32_t));
    }
    return hash.hex_digest();
}

ViewportScene build_viewport_scene(const ViewportSceneRequest &request) {
    ViewportScene scene;
    scene.start_frame = request.start_frame;
    scene.frame = request.frame;
    scene.aspect = (request.width > 0 && request.height > 0)
                       ? static_cast<float>(request.width) / static_cast<float>(request.height)
                       : 1.6f;

    if (request.model_path.empty()) {
        scene.error = "[FAIL] viewport: --model <pmx> is required (the geometry of the viewport comes from the evaluator's own skinning result,"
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
        if (!camera_motion.camera_keyframes.empty()) camera_source = "motion(" + request.motion_path + ")";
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
            scene.error = "[FAIL] viewport: cannot read the camera motion '" + request.camera_path + "':" + camera_error;
            return scene;
        }
        if (loaded_camera.camera_keyframes.empty()) {
            scene.error = "[FAIL] viewport: --camera '" + request.camera_path +
                          "' contains no camera key at all (this is not no-camera, the file simply carries no camera track)"
                          ": refuse to silently switch to another camera source.";
            return scene;
        }
        camera_motion = loaded_camera;
        camera_source = "camera(" + request.camera_path + ")";
        scene.log.push_back("[INFO] viewport: camera motion '" + request.camera_path +
                            "' camera keyframes " +
                            std::to_string(loaded_camera.camera_keyframes.size()));
    }

    constexpr std::size_t kInstanceCount = 2;
    std::vector<InstanceTransform> transforms(kInstanceCount);
    if (!request.instances_spec.empty()) {
        const std::string parse_error =
            instance_transform_parse(request.instances_spec, kInstanceCount, transforms);
        if (!parse_error.empty()) {
            scene.error = "[FAIL] viewport: --instances '" + request.instances_spec + "' failed to parse:" +
                          parse_error;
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
        scene.log.push_back(std::string("[WARN] viewport: $") + kCorruptEnv + "='" +
                            request.corrupt_vertex +
                            "' is injected: instance " + std::to_string(corrupt.instance) + ", the " +
                            std::to_string(corrupt.vertex) + "-th skinned vertex += (" +
                            std::to_string(corrupt.delta.x) + ", " + std::to_string(corrupt.delta.y) +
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

        std::string fill_error;
        if (!fill_instance_data(i, instance, vertex_positions, normals, &data, &fill_error)) {
            scene.error = fill_error;      // 装配只有一份实现 ⇒ 两条路报的是同一句话
            return scene;
        }
        scene.vertex_bytes += data.vertices.size() * sizeof(float);
        scene.index_bytes += data.indices.size() * sizeof(std::uint32_t);
        scene.instances.push_back(std::move(data));
    }

    const SessionCamera session_camera =
        session_camera_at(camera_motion.camera_keyframes, camera_source,
                          static_cast<FrameIndex>(request.frame));
    if (!session_camera.from_track) {
        scene.log.push_back("[WARN] viewport: this motion has NOT ONE camera key, so the viewport uses the VMD camera KEY DEFAULTS"
                            " (nanoem document.c:549-556: look_at=(0,10,0) angle=0 distance=-45 fov=30 "
                            " perspective=true). This is not a default camera that was read, it is no camera that was read -"
                            " the camera_source field and this line both say so.");
    }
    fill_camera(&scene, session_camera, scene.aspect);
    scene.camera_matrix_sha256 = session_camera_matrix_sha256(scene.camera, scene.aspect);

    //   这条路没有会话（"预览态"与"编辑版本号"对它不是一回事）⇒ 身份里那两格
    //   写它自己的名字，其余几格照数（帧 / 起始帧 / 条数）。
    scene.fingerprint = identity_of(scene, "data-path", 0, 0).text();

    scene.log.push_back("[INFO] viewport: model '" + model.name + "' (" +
                        std::to_string(model.vertices.size()) + " vertices, " +
                        std::to_string(model.skeleton.bones.size()) + " bones) x " +
                        std::to_string(kInstanceCount) + " instances, frames " +
                        std::to_string(request.start_frame) + ".." + std::to_string(request.frame) +
                        ", skin=SkeletonEvaluator::skin (read " + std::to_string(load_stats.total_ms()) +
                        " ms)");
    scene.log.push_back("[INFO] viewport: camera source=" + scene.camera_source + " from_track=" +
                        (scene.camera_from_track ? "true" : "false") + " frame=" +
                        std::to_string(scene.camera.frame) + " look_at=" + jvec3(scene.camera.look_at) +
                        " angle=" + jvec3(scene.camera.angle) + " distance=" +
                        json::number(scene.camera.distance) + " fov=" +
                        json::number(scene.camera.fov_degrees) + " perspective=" +
                        (scene.camera.perspective ? "true" : "false") + " eye=" + jvec3(scene.camera.eye) +
                        " aspect=" + json::number(scene.aspect) +
                        " camera_matrix_sha256=" + scene.camera_matrix_sha256 +
                        " (the viewport and the pick use the same session camera; this fingerprint is the one reconciled against the pick)");
    scene.log.push_back(std::string("[INFO] viewport: vertex format=") + kViewportVertexFormat +
                        " stride=" + std::to_string(kViewportVertexStride) + " bytes, vertices " +
                        std::to_string(scene.vertex_bytes / sizeof(float) / kViewportVertexFloats) +
                        " + indices " + std::to_string(scene.index_bytes / sizeof(std::uint32_t)) +
                        " (" + std::to_string(scene.vertex_bytes) + " + " +
                        std::to_string(scene.index_bytes) + " bytes), fingerprint=" + scene.fingerprint);

    scene.ok = true;
    return scene;
}

std::string viewport_scene_json(const ViewportScene &scene, const ViewportSceneRequest &request) {
    std::string out;
    out += "{\n";
    out += "  \"schema\": \"mmdm_gui.viewport.dump/1\",\n";
    out += "  \"model\": " + json::quote(request.model_path) + ",\n";
    out += "  \"motion\": " + json::quote(request.motion_path) + ",\n";
    out += "  \"camera_motion\": " + json::quote(request.camera_path) + ",\n";
    out += "  \"frame\": " + json::integer(scene.frame) + ",\n";
    out += "  \"start_frame\": " + json::integer(scene.start_frame) + ",\n";
    out += "  \"aspect\": " + json::number(scene.aspect) + ",\n";
    out += "  \"vertex_format\": " + json::quote(kViewportVertexFormat) + ",\n";
    out += "  \"vertex_stride_bytes\": " + json::integer(kViewportVertexStride) + ",\n";
    out += "  \"instance_count\": " + json::integer(static_cast<long long>(scene.instances.size())) +
           ",\n";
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
        if (i != 0) out += ",";
        out += "\n    {\"index\": " + json::integer(static_cast<long long>(data.index));
        out += ", \"name\": " + json::quote(data.name);
        out += ", \"transform\": " + json::quote(instance_transform_text(data.transform));
        out += ", \"rotation_quat\": " + jquat(data.transform.rotation);
        out += ", \"translation\": " + jvec3(data.transform.translation);
        out += ", \"model_matrix\": " + jmatrix(data.model_matrix);
        out += ", \"vertex_count\": " + json::integer(static_cast<long long>(data.vertex_count));
        out += ", \"triangle_count\": " + json::integer(static_cast<long long>(data.triangle_count));
        out += ", \"index_count\": " + json::integer(static_cast<long long>(data.indices.size()));
        //   这两枚是**点名才算**的：这一条 dump 就是点名要它们的那条路，值现算（与下面打出来的
        //   顶点文本逐位对应）。
        out += ", \"vertex_bytes_sha256\": " + json::quote(viewport_instance_vertex_sha256(data));
        out += ", \"index_bytes_sha256\": " + json::quote(viewport_instance_index_sha256(data));
        const std::size_t limit = request.print_vertices > 0
                                      ? static_cast<std::size_t>(request.print_vertices)
                                      : data.vertex_count;
        out += ", \"printed_vertices\": " +
               json::integer(static_cast<long long>(limit < data.vertex_count ? limit : data.vertex_count));
        out += ", \"vertices\": [";
        for (std::size_t v = 0; v < data.vertex_count && v < limit; v++) {
            if (v != 0) out += ",";
            const float *value = data.vertices.data() + v * kViewportVertexFloats;
            out += "[";
            for (int k = 0; k < kViewportVertexFloats; k++) {
                if (k != 0) out += ",";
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
    //   fingerprint = 这一批的**身份**；batch_sha256 = 它的**内容摘要**（这一条 dump 点名要的那一份，
    //   值就是喂进去的顶点流 + 索引流）。两者刻意分开：身份回答"是不是同一批"，摘要回答"是哪几个字节"。
    out += "  \"batch_sha256\": " + json::quote(viewport_scene_fingerprint(scene)) + ",\n";
    out += "  \"fingerprint\": " + json::quote(scene.fingerprint) + "\n";
    out += "}\n";
    return out;
}

ViewportScene build_viewport_scene_from_session(const SessionSceneRequest &request, TimelineSession &session) {
    // 这一相盖的是整段装配：蒙皮、填缓冲、顶点与索引各两遍哈希、指纹，以及"会话还没站在这一帧上"
    // 时它会顺手触发的那一次重放（那一次另记在重放那一相里 —— 两笔账各自成立，读的人两边都看得到）。
    PhaseTimer timer(Phase::ViewportAssembly);
    ViewportScene scene;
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
        scene.error = "[FAIL] viewport: the session currently stands at " +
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
                      std::to_string(session.evaluator().results().size()) + " vs " +
                      std::to_string(instance_count) + "): refuse to upload misaligned geometry";
        return scene;
    }

    for (std::size_t i = 0; i < instance_count; i++) {
        session.skin_for_render(i);
        const ModelEvaluation &evaluation = session.evaluator().results()[i];
        ViewportInstanceData data;
        std::string fill_error;
        if (!fill_instance_data(i, world.models[i], evaluation.skinned_positions,
                                evaluation.skinned_normals, &data, &fill_error)) {
            scene.error = fill_error;   // 装配只有一份实现 ⇒ 两条路报的是同一句话
            return scene;
        }
        scene.vertex_bytes += data.vertices.size() * sizeof(float);
        scene.index_bytes += data.indices.size() * sizeof(std::uint32_t);
        scene.instances.push_back(std::move(data));
    }

    const SessionCamera camera = session.camera_at(static_cast<FrameIndex>(request.frame));
    fill_camera(&scene, camera, scene.aspect);
    scene.camera_matrix_sha256 = session.camera_matrix_sha256(static_cast<FrameIndex>(request.frame), scene.aspect);
    if (!camera.from_track) {
        scene.log.push_back("[WARN] viewport: this motion has NOT ONE camera key, so the viewport uses the VMD camera KEY DEFAULTS"
                            " (viewport_default_camera). This is not a default camera that was read, it is no camera that was read"
                            "- the camera_source field and this line both say so.");
    }
    //   装配到这里就完了：这一批字节的**身份**是几格数（帧号 + 起始帧 + 预览态 + 会话侧序号 +
    //   编辑版本号 + 条数）。装配**不算**任何内容摘要 —— 谁要那 64 位谁点名（摘要算子的 viewport_batch
    //   作用域、appearance 那条命令里的 batch_sha256、gizmo 的证据、--viewport-dump 的 batch_sha256）。
    scene.fingerprint =
        identity_of(scene, session.preview_text(), session.content_sequence(), session.edit_version()).text();
    scene.log.push_back("[INFO] viewport(session): the CURRENT evaluation of session frame " + std::to_string(request.frame) + " of the session"
                        " (model '" + world.models[0].name + "', instances " +
                        std::to_string(instance_count) + "); the strips and the fingerprint come from the same assembly implementation"
                        " (fill_instance_data)");
    scene.log.push_back("[INFO] viewport(session): camera source=" + scene.camera_source + " from_track=" +
                        (scene.camera_from_track ? "true" : "false") + " aspect=" +
                        json::number(scene.aspect) + " camera_matrix_sha256=" + scene.camera_matrix_sha256);
    scene.log.push_back("[INFO] viewport(session): vertices " +
                        std::to_string(scene.vertex_bytes / sizeof(float) / kViewportVertexFloats) +
                        " + indices " + std::to_string(scene.index_bytes / sizeof(std::uint32_t)) + " (" +
                        std::to_string(scene.vertex_bytes) + " + " + std::to_string(scene.index_bytes) +
                        " bytes), fingerprint=" + scene.fingerprint);
    scene.ok = true;
    return scene;
}

}  // namespace gui
}  // namespace mmdm
