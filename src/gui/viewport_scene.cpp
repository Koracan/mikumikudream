// 票 14：视口数据路径的实现（设计理由见 viewport_scene.h）。
//
// 一句纪律：本文件**没有**蒙皮数学、**没有**四元数→矩阵、**没有**相机投影约定 ——
// 这三样分别来自 eval/skeleton_evaluator（skin）、core/instance_transform（basis）、
// eval/camera（camera_view_projection）。这里只做：装载 → 逐帧求值 → 交错顶点 → 打指纹 → 写 JSON。
#include "gui/viewport_scene.h"

// 票 34：相机采样（sample_camera）不再由本文件直接调 —— 它藏在 gui/session_camera.h 的唯一
// 实现里（连同默认相机）。本文件只消费「会话相机」这一份结论。
#include "eval/skeleton_evaluator.h"
#include "gui/timeline.h"   // 票 18：从**会话**（可能被编辑过的那份 Scene + 求值器）装配要上传的数据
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

std::string sha256_floats(const std::vector<float> &values) {
    Sha256 hash;
    if (!values.empty()) hash.update(values.data(), values.size() * sizeof(float));
    return hash.hex_digest();
}

std::string sha256_u32(const std::vector<std::uint32_t> &values) {
    Sha256 hash;
    if (!values.empty()) hash.update(values.data(), values.size() * sizeof(std::uint32_t));
    return hash.hex_digest();
}

// 实例变换 -> 行主序 4x4。**只**把 core/instance_transform 的 basis（归一化后的 3x3 + 平移）
// 摆进 4x4：一个赋值循环，没有任何数学。四元数→旋转矩阵的唯一实现在那里（位图变换也只有那一份）。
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

// 测试注入：$MMDM_VIEWPORT_CORRUPT_VERTEX=<实例号>:<顶点号>:<dx>,<dy>,<dz>
//
// 它是**唯一**一条"把某个蒙皮顶点改掉、看视口数据源跟不跟着变"的显式入口（票面的反证②）。
// 语法写死、写错就点名报错（不许静默忽略一个拼错的开关 —— 那会让反证变成空转）。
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
    const std::string syntax = "语法 <实例号>:<顶点号>:<dx>,<dy>,<dz>（例如 0:17:100,0,0）";
    const std::size_t first = text.find(':');
    const std::size_t second = first == std::string::npos ? std::string::npos : text.find(':', first + 1);
    if (first == std::string::npos || second == std::string::npos) {
        spec.ok = false;
        spec.error = std::string("[FAIL] viewport: $") + kCorruptEnv + "='" + text +
                     "' 里找不到两个 ':' —— " + syntax;
        return spec;
    }
    const std::string head = text.substr(0, first);
    const std::string index = text.substr(first + 1, second - first - 1);
    const std::string tail = text.substr(second + 1);
    if (!parse_size(head, &spec.instance) || !parse_size(index, &spec.vertex)) {
        spec.ok = false;
        spec.error = std::string("[FAIL] viewport: $") + kCorruptEnv + "='" + text +
                     "' 的实例号/顶点号不是十进制整数 —— " + syntax;
        return spec;
    }
    const std::size_t c1 = tail.find(',');
    const std::size_t c2 = c1 == std::string::npos ? std::string::npos : tail.find(',', c1 + 1);
    if (c1 == std::string::npos || c2 == std::string::npos) {
        spec.ok = false;
        spec.error = std::string("[FAIL] viewport: $") + kCorruptEnv + "='" + text +
                     "' 的位移不是三个逗号分开的浮点数 —— " + syntax;
        return spec;
    }
    if (!parse_float(tail.substr(0, c1), &spec.delta.x) ||
        !parse_float(tail.substr(c1 + 1, c2 - c1 - 1), &spec.delta.y) ||
        !parse_float(tail.substr(c2 + 1), &spec.delta.z)) {
        spec.ok = false;
        spec.error = std::string("[FAIL] viewport: $") + kCorruptEnv + "='" + text +
                     "' 的位移里有不是数字的分量 —— " + syntax;
        return spec;
    }
    for (const float component : {spec.delta.x, spec.delta.y, spec.delta.z}) {
        if (!(component == component)) {   // NaN
            spec.ok = false;
            spec.error = std::string("[FAIL] viewport: $") + kCorruptEnv + "='" + text +
                         "' 的位移有 NaN —— " + syntax;
            return spec;
        }
    }
    return spec;
}

// 全部实例拼起来的顶点字节 / 索引字节的 sha256（与 fingerprint 同一个字节顺序：
// 先所有实例的顶点、再所有实例的索引）。dump 用它把"这份 JSON 描述的字节"钉住。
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

// 一个实例的**蒙皮结果** -> 要上传的那块数据（交错顶点 + 索引 + 两个 sha + 计数）。
// ★ 唯一一份 ★：票 14 的（按路径装载的）那条路与票 18 的（会话那条）路都调它 ——
// 两条路的字节因此**不可能**是两套交错 / 两套校验 / 两套指纹。
// positions/normals 必须已经与该实例的资产顶点数对齐（调用方先查过）。
bool fill_instance_data(std::size_t index, const ModelInstance &instance,
                        const std::vector<Vec3> &positions, const std::vector<Vec3> &normals,
                        ViewportInstanceData *data, std::string *error) {
    if (positions.size() != instance.vertices.size() || normals.size() != positions.size()) {
        *error = "[FAIL] viewport: 实例 " + std::to_string(index) +
                 " 的蒙皮结果与资产顶点数不一致（资产 " + std::to_string(instance.vertices.size()) +
                 " 个顶点，蒙皮位置 " + std::to_string(positions.size()) + "、法线 " +
                 std::to_string(normals.size()) + "）：拒绝上传半份几何";
        return false;
    }
    if (instance.indices.size() % 3 != 0) {
        *error = "[FAIL] viewport: 实例 " + std::to_string(index) + " 的索引数 " +
                 std::to_string(instance.indices.size()) +
                 " 不是 3 的倍数（PMX 的三角面索引应当是）：拒绝当成 TriangleList 上传";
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
    data->vertex_bytes_sha256 = sha256_floats(data->vertices);
    data->index_bytes_sha256 = sha256_u32(data->indices);
    return true;
}

// 相机那一格（票 34 的会话相机 + 票 04 的矩阵）：两条装配路共用它，免得在"视口看到的"与
// "拾取算的"之外再多出第三个相机来源。
void fill_camera(ViewportScene *scene, const SessionCamera &session_camera, float aspect) {
    scene->camera = session_camera.camera;
    scene->camera_source = session_camera.source;
    scene->camera_from_track = session_camera.from_track;
    scene->matrices = camera_view_projection(scene->camera, aspect);
    scene->camera_matrix_sha256 = session_camera_matrix_sha256(scene->camera, aspect);
}

}  // namespace

// 票 34：viewport_default_camera() 搬到了 gui/session_camera.cpp（它现在与「有轨道就用轨道」那条
// 选择住在一起，名字与数值一个字没变）—— 本文件是它的消费者，不是它的第二个家。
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
        scene.error = "[FAIL] viewport: 需要 --model <pmx>（视口的几何来自求值器自己的蒙皮结果，"
                      "没有模型就没有几何）";
        return scene;
    }

    std::string error;
    ModelInstance model;
    LoadStats load_stats;
    if (!load_model_file(request.model_path, model, error, &load_stats)) {
        scene.error = "[FAIL] viewport: 读不了模型 '" + request.model_path + "'：" + error;
        return scene;
    }

    Motion camera_motion;
    std::string camera_source = "vmd-key-defaults";
    if (!request.motion_path.empty()) {
        MotionLoadStats motion_stats;
        std::string motion_error;
        if (!load_motion_file(request.motion_path, model, camera_motion, motion_error, &motion_stats)) {
            scene.error = "[FAIL] viewport: 读不了动作 '" + request.motion_path + "'：" + motion_error;
            return scene;
        }
        if (!camera_motion.camera_keyframes.empty()) camera_source = "motion(" + request.motion_path + ")";
        scene.log.push_back("[INFO] viewport: motion '" + request.motion_path + "' parsed in " +
                            std::to_string(motion_stats.total_ms()) + " ms | camera keyframes " +
                            std::to_string(camera_motion.camera_keyframes.size()));
    }
    if (!request.camera_path.empty()) {
        // 相机轨属**场景**（core/scene.h），用一次丢弃式的装载把它读出来：bone/morph 轨进那个
        // 临时模型（这里不关心），相机键进 camera_motion。
        ModelInstance camera_host;
        Motion loaded_camera;
        MotionLoadStats camera_stats;
        std::string camera_error;
        if (!load_motion_file(request.camera_path, camera_host, loaded_camera, camera_error, &camera_stats)) {
            scene.error = "[FAIL] viewport: 读不了相机动作 '" + request.camera_path + "'：" + camera_error;
            return scene;
        }
        if (loaded_camera.camera_keyframes.empty()) {
            scene.error = "[FAIL] viewport: --camera '" + request.camera_path +
                          "' 里一个相机键都没有（这不是「没相机」，是这份文件根本不含相机轨）"
                          "：拒绝静默改用别的相机来源。";
            return scene;
        }
        camera_motion = loaded_camera;
        camera_source = "camera(" + request.camera_path + ")";
        scene.log.push_back("[INFO] viewport: camera motion '" + request.camera_path +
                            "' camera keyframes " +
                            std::to_string(loaded_camera.camera_keyframes.size()));
    }

    // ---- 两个实例（同一个 PMX），各自摆位 ----
    // 两个实例是**票面要求**（实例变换要在视口里生效，两个实例各自摆位），所以模型读一次、
    // 场景里放两份；实例变换用 core/instance_transform 的**唯一**解析器。
    constexpr std::size_t kInstanceCount = 2;
    std::vector<InstanceTransform> transforms(kInstanceCount);
    if (!request.instances_spec.empty()) {
        const std::string parse_error =
            instance_transform_parse(request.instances_spec, kInstanceCount, transforms);
        if (!parse_error.empty()) {
            scene.error = "[FAIL] viewport: --instances '" + request.instances_spec + "' 解析失败：" +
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
                            "' 已注入：实例 " + std::to_string(corrupt.instance) + " 的第 " +
                            std::to_string(corrupt.vertex) + " 个蒙皮顶点 += (" +
                            std::to_string(corrupt.delta.x) + ", " + std::to_string(corrupt.delta.y) +
                            ", " + std::to_string(corrupt.delta.z) +
                            ")。这是**测试注入**（票 14 的反证②），不是正常路径。");
    }

    // ---- 求值：与 CLI 的 dump_bones **同一个**循环形状（start..frame 逐帧）----
    SkeletonEvaluator evaluator(nullptr, 1, std::string());
    for (long long frame = request.start_frame; frame <= request.frame; frame++) {
        evaluator.evaluate(world, static_cast<FrameIndex>(frame));
    }
    for (const EvalWarning &warning : evaluator.warnings()) {
        scene.log.push_back("[WARN] " + warning.code + ": " + warning.message);
    }

    const std::vector<ModelEvaluation> &results = evaluator.results();
    if (results.size() != kInstanceCount) {
        scene.error = "[FAIL] viewport: 求值器给了 " + std::to_string(results.size()) +
                      " 个实例的结果，期望 " + std::to_string(kInstanceCount);
        return scene;
    }

    for (std::size_t i = 0; i < kInstanceCount; i++) {
        // ★ 蒙皮：**只**走 SkeletonEvaluator::skin()（票 04 的实现，唯一一份；CLI 的
        //   dump_bones --vertices 走的是同一行）。这里绝不自己算顶点。
        evaluator.skin(world, i);
        const std::vector<ModelEvaluation> &after = evaluator.results();
        const std::vector<Vec3> &positions = after[i].skinned_positions;
        const std::vector<Vec3> &normals = after[i].skinned_normals;
        const ModelInstance &instance = world.models[i];

        ViewportInstanceData data;

        // 顶点值从**求值器的蒙皮结果**来；注入改的就是它（所以 dump/渲染/指纹三者一起变）。
        std::vector<Vec3> vertex_positions = positions;
        if (corrupt.present && corrupt.instance == i) {
            if (corrupt.vertex >= vertex_positions.size()) {
                scene.error = "[FAIL] viewport: $" + std::string(kCorruptEnv) + " 指的顶点号 " +
                              std::to_string(corrupt.vertex) + " 越界（实例 " + std::to_string(i) +
                              " 只有 " + std::to_string(vertex_positions.size()) + " 个顶点）";
                return scene;
            }
            Vec3 &target = vertex_positions[corrupt.vertex];
            target.x += corrupt.delta.x;
            target.y += corrupt.delta.y;
            target.z += corrupt.delta.z;
        }

        std::string fill_error;
        if (!fill_instance_data(i, instance, vertex_positions, normals, &data, &fill_error)) {
            scene.error = fill_error;      // 装配只有一份实现 ⇒ 它与票 18 那条路报的是同一句话
            return scene;
        }
        scene.vertex_bytes += data.vertices.size() * sizeof(float);
        scene.index_bytes += data.indices.size() * sizeof(std::uint32_t);
        scene.instances.push_back(std::move(data));
    }

    // ---- 相机：★ 会话相机（票 34）★ 唯一的实现是 gui/session_camera.h 的 session_camera_at() ----
    // 它内部就是票 04 的那一份采样（sample_camera）+ 那一份默认值（viewport_default_camera）：
    // 本文件不另算一份、不另写一个默认值 —— 拾取（gui/gizmo_session.h）走的是**同一个**函数，
    // 所以「视口看到的」与「拾取算的」不可能是两台相机。
    const SessionCamera session_camera =
        session_camera_at(camera_motion.camera_keyframes, camera_source,
                          static_cast<FrameIndex>(request.frame));
    if (!session_camera.from_track) {
        scene.log.push_back("[WARN] viewport: 这份动作里**一个相机键都没有**，视口用 VMD 相机**键的默认值**"
                            "（nanoem document.c:549-556：look_at=(0,10,0) angle=0 distance=-45 fov=30 "
                            "perspective=true）。这不是「读到了默认相机」，是「没读到相机」——"
                            "camera_source 字段与这行都在说这件事。");
    }
    fill_camera(&scene, session_camera, scene.aspect);

    // ---- 指纹：**上传的那份字节**的 sha256（渲染路径上传后会调**同一个**函数再算一次）----
    scene.fingerprint = viewport_scene_fingerprint(scene);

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
                        "（票 34：视口与拾取用的是同一台会话相机；这个指纹是与拾取对账用的）");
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
        out += ", \"vertex_bytes_sha256\": " + json::quote(data.vertex_bytes_sha256);
        out += ", \"index_bytes_sha256\": " + json::quote(data.index_bytes_sha256);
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
    out += "  \"fingerprint\": " + json::quote(scene.fingerprint) + "\n";
    out += "}\n";
    return out;
}

// ================================ 票 18：从**会话**装配要上传的那份数据 ================================
// （契约与口径写在 viewport_scene.h 的那一节；这里只写实现。）
ViewportScene build_viewport_scene_from_session(const SessionSceneRequest &request, TimelineSession &session) {
    ViewportScene scene;
    scene.frame = request.frame;
    scene.start_frame = session.meta().start_frame;
    scene.aspect = (request.width > 0 && request.height > 0)
                       ? static_cast<float>(request.width) / static_cast<float>(request.height)
                       : 1.6f;

    // ★★ 票 04：先把求值器**真的**带到这一帧 ★★
    // 为什么需要这一步（实测到的那个假绿）：帧缓存命中时 display_frame() 会跟着请求走，而求值器
    // 还停在**上一次真正算过**的那一帧上（5 -> 8 -> 5 之后交出去的是第 8 帧的顶点字节）。
    // ensure_evaluation_at() 是**唯一**一条把这两者对齐的口子（同一条 go_to / seek_world）。
    std::string evaluation_problem;
    if (!session.ensure_evaluation_at(static_cast<FrameIndex>(request.frame), &evaluation_problem)) {
        scene.error = evaluation_problem;
        return scene;
    }
    // ★ 守卫 ★：会话必须**已经停在**这一帧。不满足就点名拒绝 —— 悄悄上传"会话上次求值那一帧"的字节
    // 会画出与编辑无关的画面，而那种错看起来像绿的（票 18 的整条链最不能出的错就是它）。
    if (session.display_frame() != request.frame) {
        scene.error = "[FAIL] viewport: 会话现在停在 " +
                      (session.display_frame() < 0 ? std::string("（还没求值过任何一帧）")
                                                   : ("第 " + std::to_string(session.display_frame()) + " 帧")) +
                      "，要装配的是第 " + std::to_string(request.frame) +
                      " 帧：先把会话求值到目标帧（go_to）再来装配 —— 上传别的帧的字节是最难查的一类假绿。";
        return scene;
    }
    const Scene &world = session.scene();
    if (world.models.empty()) {
        scene.error = "[FAIL] viewport: 会话里没有模型实例（没有几何可装配）";
        return scene;
    }
    const std::size_t instance_count = world.models.size();
    if (session.evaluator().results().size() != instance_count) {
        scene.error = "[FAIL] viewport: 求值结果与场景实例不对齐（" +
                      std::to_string(session.evaluator().results().size()) + " vs " +
                      std::to_string(instance_count) + "）：拒绝上传错位的几何";
        return scene;
    }

    for (std::size_t i = 0; i < instance_count; i++) {
        // ★ 蒙皮：**只**走 SkeletonEvaluator::skin()（票 04 的唯一一套蒙皮；票 14 的装配段用的是同一行）。
        session.skin_for_render(i);
        const ModelEvaluation &evaluation = session.evaluator().results()[i];
        ViewportInstanceData data;
        std::string fill_error;
        if (!fill_instance_data(i, world.models[i], evaluation.skinned_positions,
                                evaluation.skinned_normals, &data, &fill_error)) {
            scene.error = fill_error;   // 与票 14 那条路**同一句话**（装配只有一份实现）
            return scene;
        }
        scene.vertex_bytes += data.vertices.size() * sizeof(float);
        scene.index_bytes += data.indices.size() * sizeof(std::uint32_t);
        scene.instances.push_back(std::move(data));
    }

    // 相机：**会话相机**（有相机轨取那一帧、没有才退回默认值）—— 与视口/拾取用的是同一个函数。
    const SessionCamera camera = session.camera_at(static_cast<FrameIndex>(request.frame));
    fill_camera(&scene, camera, scene.aspect);
    if (!camera.from_track) {
        scene.log.push_back("[WARN] viewport: 这份动作里**一个相机键都没有**，视口用 VMD 相机**键的默认值**"
                            "（viewport_default_camera）。这不是「读到了默认相机」，是「没读到相机」"
                            "—— camera_source 字段与这行都在说这件事。");
    }
    scene.fingerprint = viewport_scene_fingerprint(scene);
    scene.log.push_back("[INFO] viewport(session): 会话第 " + std::to_string(request.frame) + " 帧的**当前**求值结果"
                        "（model '" + world.models[0].name + "', instances " +
                        std::to_string(instance_count) + "），条带与指纹走的是与票 14 同一条装配实现"
                        "（fill_instance_data）");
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
