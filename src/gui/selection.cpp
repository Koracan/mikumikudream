// 票 16：拾取数学的实现（设计与判定的定义写在 selection.h 的文件头）。
//
// 一句纪律：本文件**没有**第二套几何 —— 骨骼位置来自 BonePose::world（求值器），顶点来自
// ModelEvaluation::skinned_positions（SkeletonEvaluator::skin，唯一一套蒙皮）。这里只做
// 「像素 -> 射线」与「射线 ∩ 胶囊 / 包围盒」这两件拾取自己的数学。
#include "gui/selection.h"

#include "io/json_writer.h"

#include <cmath>
#include <cstdlib>
#include <cstring>

namespace mmdm {
namespace gui {
namespace {

constexpr float kEpsilon = 1e-12f;

std::string float_text(float value) { return json::number(value); }

// 射线与线段 [a, b] 的最近点（两个参数都夹在定义域里：射线 t >= 0、线段 s ∈ [0, 1]）。
// 算法与出处：Ericson, Real-Time Collision Detection §5.1.9（segment-segment closest points），
// 这里把射线那一侧的自由度限制成 t >= 0。
// 「射线 ∩ 胶囊」的判据就是它：min_{t>=0} dist(ray(t), segment) <= radius
//（胶囊的定义 = 到线段距离 <= r 的点集，两者等价）。
struct Closest {
    float t = 0.0f;        // 射线参数（>= 0）
    float distance = 0.0f;
};

Closest closest_ray_segment(const Ray &ray, const Vec3 &a, const Vec3 &b) {
    const Vec3 d1 = ray.direction;
    const Vec3 d2 = b - a;
    const Vec3 w0 = ray.origin - a;
    const float a1 = dot(d1, d1);
    const float e1 = dot(d2, d2);
    const float b1 = dot(d1, d2);
    const float c1 = dot(d1, w0);
    const float f1 = dot(d2, w0);
    const float denom = a1 * e1 - b1 * b1;

    float t = 0.0f;
    float s = 0.0f;
    if (e1 <= kEpsilon) {
        s = 0.0f;                                  // 线段退化成一个点
        t = -c1;
    } else if (std::fabs(denom) > kEpsilon * a1 * e1) {
        t = (b1 * f1 - c1 * e1) / denom;
        s = (a1 * f1 - b1 * c1) / denom;
    } else {
        s = 0.0f;                                  // 平行：取线段起点那一侧
        t = -c1;
    }
    if (s < 0.0f) {
        s = 0.0f;
        t = -c1 / a1;                              // 从 a1 t - b1 s + c1 = 0 在 s = 0 处解出
    } else if (s > 1.0f) {
        s = 1.0f;
        t = (b1 - c1) / a1;                        // 同一式在 s = 1 处
    }
    if (t < 0.0f) {
        t = 0.0f;
        s = (e1 > kEpsilon) ? (f1 / e1) : 0.0f;    // 从 -b1 t + e1 s - f1 = 0 在 t = 0 处解出
        if (s < 0.0f) s = 0.0f;
        if (s > 1.0f) s = 1.0f;
    }
    const Vec3 p = ray.origin + d1 * t;
    const Vec3 q = a + d2 * s;
    Closest out;
    out.t = t;
    out.distance = length(p - q);
    return out;
}

bool parse_bool_env(const char *name, bool *out) {
    const char *text = std::getenv(name);
    if (text == nullptr || *text == '\0') return false;
    if (std::strcmp(text, "1") == 0 || std::strcmp(text, "true") == 0) { *out = true; return true; }
    if (std::strcmp(text, "0") == 0 || std::strcmp(text, "false") == 0) { *out = false; return true; }
    return false;   // 拼错的注入值不许静默当成"开"
}

std::string jvec3(const Vec3 &v) {
    return "[" + json::number(v.x) + "," + json::number(v.y) + "," + json::number(v.z) + "]";
}

bool same_decision(const PickDecision &a, const PickDecision &b) {
    return a.hit == b.hit && a.bone == b.bone && a.source == b.source && a.t == b.t;
}

}  // namespace

// ---- 像素 -> 射线 ----
//
// 反解只用**投影矩阵自己的项**（m[0] / m[5] / m[15]）：
//   透视（eval/camera.cpp 的 perspective_matrix）：w' = z ⇒ ndc = (m0*x/z, m5*y/z) ⇒ 方向 ∝ (ndc_x/m0, ndc_y/m5, 1)
//   正交（orthographic_matrix）：w' = 1 ⇒ x = ndc_x/m0、y = ndc_y/m5（与 z 无关）⇒ 起点在眼平面上偏移、方向 +Z
// 于是 fov / aspect / near / far 的约定**一个字都没有在这里重写**（唯一的约定在 eval/camera.cpp），
// 而 m[15] 自己就是"这是透视还是正交"的判据（透视把 w' 设成 0、正交设成 1）。
bool viewport_pixel_ray(const CameraParameters &camera, float aspect, int width, int height, float px,
                        float py, Ray *out, std::string *error) {
    const auto fail = [error](const std::string &message) {
        if (error != nullptr) *error = message;
        return false;
    };
    if (out == nullptr) return fail("没有给输出射线");
    if (!(aspect > 0.0f)) return fail("aspect 必须 > 0（= 视口宽/高），拿到 " + float_text(aspect));
    if (width <= 0 || height <= 0)
        return fail("视口像素必须非零，拿到 " + std::to_string(width) + "x" + std::to_string(height));

    const CameraViewProjection cvp = camera_view_projection(camera, aspect);
    // view 是刚体变换（eval/camera.cpp:66），它的逆就是世界矩阵 —— 用既有的一份函数，不另写。
    const Mat4 world = mat4_inverse_rigid(cvp.view);
    const float p00 = cvp.projection.m[0];
    const float p11 = cvp.projection.m[5];
    if (p00 == 0.0f || p11 == 0.0f) return fail("投影矩阵退化（m[0] 或 m[5] 为 0）：反解不出来");

    const bool orthographic = (cvp.projection.m[15] != 0.0f);
    const float ndc_x = 2.0f * px / static_cast<float>(width) - 1.0f;
    const float ndc_y = 1.0f - 2.0f * py / static_cast<float>(height);   // 像素 y 向下

    Vec3 origin_cam;
    Vec3 direction_cam;
    if (orthographic) {
        origin_cam = Vec3{ndc_x / p00, ndc_y / p11, 0.0f};
        direction_cam = Vec3{0.0f, 0.0f, 1.0f};
    } else {
        origin_cam = Vec3{0.0f, 0.0f, 0.0f};   // 透视：射线从眼出发
        direction_cam = Vec3{ndc_x / p00, ndc_y / p11, 1.0f};
    }
    out->origin = mat4_transform_point(world, origin_cam);
    out->direction = normalize(mat4_transform_direction(world, direction_cam));
    return true;
}

bool ray_capsule_hit(const Ray &ray, const Vec3 &a, const Vec3 &b, float radius, float *t) {
    const Closest closest = closest_ray_segment(ray, a, b);
    if (closest.distance > radius) return false;
    if (t != nullptr) *t = closest.t;
    return true;
}

bool ray_aabb_hit(const Ray &ray, const Vec3 &mn, const Vec3 &mx, float *t) {
    float t0 = 0.0f;
    float t1 = 1e30f;
    const float origin[3] = {ray.origin.x, ray.origin.y, ray.origin.z};
    const float direction[3] = {ray.direction.x, ray.direction.y, ray.direction.z};
    const float lower[3] = {mn.x, mn.y, mn.z};
    const float upper[3] = {mx.x, mx.y, mx.z};
    for (int axis = 0; axis < 3; axis++) {
        if (std::fabs(direction[axis]) <= kEpsilon) {
            if (origin[axis] < lower[axis] || origin[axis] > upper[axis]) return false;
            continue;
        }
        float ta = (lower[axis] - origin[axis]) / direction[axis];
        float tb = (upper[axis] - origin[axis]) / direction[axis];
        if (ta > tb) {
            const float swap = ta;
            ta = tb;
            tb = swap;
        }
        if (ta > t0) t0 = ta;
        if (tb < t1) t1 = tb;
        if (t0 > t1) return false;
    }
    if (t != nullptr) *t = t0;
    return true;
}

// ---- 判定的唯一实现 ----
PickDecision decide_pick_core(const std::vector<PickCandidate> &candidates, int dropped) {
    PickDecision best;
    for (const PickCandidate &candidate : candidates) {
        if (!candidate.pickable) continue;   // 操作不可 / 不表示的骨永不返回（资产标志说了算）
        const float t_bone = (dropped == 2) ? -1.0f : candidate.t_bone;
        const float t_bounds = (dropped == 1 || !candidate.has_bounds) ? -1.0f : candidate.t_bounds;
        if (t_bone < 0.0f && t_bounds < 0.0f) continue;
        const bool use_bone = (t_bone >= 0.0f) && (t_bounds < 0.0f || t_bone <= t_bounds);
        const float t = use_bone ? t_bone : t_bounds;
        const char *source = use_bone ? "bone" : "bounds";
        if (!best.hit) {
            best.hit = true;
            best.bone = candidate.bone;
            best.name = candidate.name;
            best.source = source;
            best.t = t;
            continue;
        }
        // t 相等：bone 判据优先（更精确），再相等取**下标小**的（这里按下标升序遍历，先到先得）。
        if (t < best.t || (t == best.t && best.source != "bone" && use_bone)) {
            best.bone = candidate.bone;
            best.name = candidate.name;
            best.source = source;
            best.t = t;
        }
    }
    return best;
}

PickInjection pick_injection_from_environment(std::string *warn_line) {
    PickInjection injection;
    parse_bool_env("MMDM_PICK_IGNORE_BOUNDS", &injection.ignore_bounds);
    parse_bool_env("MMDM_PICK_NEAREST_BONE", &injection.nearest_bone);
    if (warn_line != nullptr) warn_line->clear();
    if (injection.ignore_bounds && warn_line != nullptr) {
        *warn_line = "[WARN] pick: $MMDM_PICK_IGNORE_BOUNDS 已注入：判定里**丢掉了包围盒**那个判据"
                     "（射线只与骨骼胶囊求交）。这是**测试注入**（票 16 的反证：忽略包围体必须红），"
                     "不是正常路径。";
    } else if (injection.nearest_bone && warn_line != nullptr) {
        *warn_line = "[WARN] pick: $MMDM_PICK_NEAREST_BONE 已注入：**恒返回最近的那根骨**"
                     "（连「没命中」都被忽略）。这是**测试注入**（票 16 的反证：恒返回最近骨必须红），"
                     "不是正常路径。";
    }
    return injection;
}

// ---- 一次性拾取 ----
PickResult pick_bone(const Scene &scene, const ModelEvaluation &eval, const CameraParameters &camera,
                     int width, int height, float px, float py, float radius) {
    PickResult result;
    result.px = px;
    result.py = py;
    result.width = width;
    result.height = height;
    result.radius = radius;
    result.camera = camera;
    result.aspect = (width > 0 && height > 0)
                        ? static_cast<float>(width) / static_cast<float>(height)
                        : 1.6f;

    std::string injection_warning;
    result.injection = pick_injection_from_environment(&injection_warning);

    std::string error;
    if (!viewport_pixel_ray(camera, result.aspect, width, height, px, py, &result.ray, &error)) {
        result.error = "[FAIL] pick: 建不出像素 (" + float_text(px) + ", " + float_text(py) +
                       ") 的射线：" + error;
        return result;
    }
    if (scene.models.empty()) {
        result.error = "[FAIL] pick: 场景里没有模型实例（没有骨架可拾）";
        return result;
    }
    const DeformSkeleton &skeleton = scene.models[0].skeleton;
    if (eval.bones.size() != skeleton.bones.size()) {
        result.error = "[FAIL] pick: 求值结果与骨架不对齐（" + std::to_string(eval.bones.size()) +
                       " vs " + std::to_string(skeleton.bones.size()) + "）：错位的姿态比没有姿态更危险";
        return result;
    }
    if (eval.skinned_positions.size() != scene.models[0].vertices.size()) {
        result.error = "[FAIL] pick: 蒙皮顶点与资产顶点不对齐（" +
                       std::to_string(eval.skinned_positions.size()) + " vs " +
                       std::to_string(scene.models[0].vertices.size()) +
                       "）：包围盒来自**蒙皮后**的顶点，没有它就没有包围盒";
        return result;
    }

    const std::size_t bone_count = skeleton.bones.size();
    result.candidates.resize(bone_count);
    for (std::size_t i = 0; i < bone_count; i++) {
        PickCandidate &candidate = result.candidates[i];
        const Bone &bone = skeleton.bones[i];
        candidate.bone = static_cast<int>(i);
        candidate.name = bone.name;
        candidate.pickable = bone.visible && bone.user_handleable;
        candidate.radius = radius;
        const Mat4 &world = eval.bones[i].world;
        candidate.head = Vec3{world.m[3], world.m[7], world.m[11]};
        if (bone.has_connection_bone && bone.connection_bone >= 0 &&
            static_cast<std::size_t>(bone.connection_bone) < eval.bones.size()) {
            const Mat4 &tail_world = eval.bones[static_cast<std::size_t>(bone.connection_bone)].world;
            candidate.tail = Vec3{tail_world.m[3], tail_world.m[7], tail_world.m[11]};
        } else {
            candidate.tail = mat4_transform_point(world, bone.connection_offset);
        }
    }

    // 包围盒：把权重指向该骨的**蒙皮后**顶点位置包进去（权重 > 0 才算；票 04 的权重原值）。
    const ModelInstance &model = scene.models[0];
    for (std::size_t v = 0; v < model.vertices.size(); v++) {
        const Vertex &vertex = model.vertices[v];
        const Vec3 &position = eval.skinned_positions[v];
        for (int k = 0; k < vertex.num_bone_weights && k < kMaxVertexBoneWeights; k++) {
            const VertexBoneWeight &weight = vertex.bone_weights[static_cast<std::size_t>(k)];
            if (!(weight.weight > 0.0f)) continue;
            if (weight.bone < 0 || static_cast<std::size_t>(weight.bone) >= bone_count) continue;
            PickCandidate &candidate = result.candidates[static_cast<std::size_t>(weight.bone)];
            if (!candidate.has_bounds) {
                candidate.has_bounds = true;
                candidate.bounds_min = position;
                candidate.bounds_max = position;
            } else {
                if (position.x < candidate.bounds_min.x) candidate.bounds_min.x = position.x;
                if (position.y < candidate.bounds_min.y) candidate.bounds_min.y = position.y;
                if (position.z < candidate.bounds_min.z) candidate.bounds_min.z = position.z;
                if (position.x > candidate.bounds_max.x) candidate.bounds_max.x = position.x;
                if (position.y > candidate.bounds_max.y) candidate.bounds_max.y = position.y;
                if (position.z > candidate.bounds_max.z) candidate.bounds_max.z = position.z;
            }
            candidate.influence++;
        }
    }

    // 两条判据各自算一次（**都算**，与注入无关：注入只影响"用哪些判据做判定"）。
    for (PickCandidate &candidate : result.candidates) {
        if (candidate.pickable) {
            result.pickable_count++;
            float t = -1.0f;
            if (ray_capsule_hit(result.ray, candidate.head, candidate.tail, candidate.radius, &t)) {
                candidate.t_bone = t;
            }
            if (candidate.has_bounds) {
                if (ray_aabb_hit(result.ray, candidate.bounds_min, candidate.bounds_max, &t)) {
                    candidate.t_bounds = t;
                }
            }
        }
        if (candidate.t_bone >= 0.0f || candidate.t_bounds >= 0.0f) result.hit_count++;
    }

    const PickDecision correct = decide_pick_core(result.candidates, 0);
    result.decision = decide_pick_core(result.candidates, result.injection.ignore_bounds ? 1 : 0);
    if (result.injection.nearest_bone) {
        // 恒返回最近的那根骨（连"没命中"也返回）：把**所有**可拾取的骨按胶囊最近距离排序，
        // 取第一根 —— 这就是票面点名的那条反证要破坏的规则。
        float best_distance = 0.0f;
        for (const PickCandidate &candidate : result.candidates) {
            if (!candidate.pickable) continue;
            const Closest closest = closest_ray_segment(result.ray, candidate.head, candidate.tail);
            if (result.decision.bone < 0 || closest.t < best_distance) {
                best_distance = closest.t;
                result.decision.hit = true;
                result.decision.bone = candidate.bone;
                result.decision.name = candidate.name;
                result.decision.source = "bone";
                result.decision.t = closest.t;
            }
        }
    }

    // ★ 不变量 ★：注入之后的判定必须与**正确判定**一致 —— 不一致就当场点名（rc 由调用方判红）。
    // 这条检查用的是 decide_pick_core(candidates, 0)（未被注入影响的那条路），所以"忽略包围盒 /
    // 恒返回最近骨"这两种注入**不可能悄悄成功**。
    if (result.injection.active() && !same_decision(result.decision, correct)) {
        result.violation = "[FAIL] pick: 注入让判定偏离了正确判定（$MMDM_PICK_IGNORE_BOUNDS / "
                           "$MMDM_PICK_NEAREST_BONE）：正确判定 = " +
                           (correct.hit ? ("bone#" + std::to_string(correct.bone) + " '" + correct.name +
                                           "' via " + correct.source + " t=" + float_text(correct.t))
                                        : std::string("未命中")) +
                           "，注入后的判定 = " +
                           (result.decision.hit ? ("bone#" + std::to_string(result.decision.bone) + " '" +
                                                   result.decision.name + "' via " + result.decision.source +
                                                   " t=" + float_text(result.decision.t))
                                                : std::string("未命中")) +
                           "。票面（票 16 验收①的反证）要求这两条注入**必须**被抓住。";
        result.error = result.violation;
    }
    result.ok = true;
    return result;
}

std::string pick_candidates_json(const std::vector<PickCandidate> &candidates) {
    std::string out = "[";
    bool first = true;
    for (const PickCandidate &candidate : candidates) {
        if (!candidate.pickable) continue;   // 判定只用可拾取的骨；候选集就是它们
        if (!first) out += ",";
        first = false;
        out += "{\"bone\":" + json::integer(candidate.bone);
        out += ",\"name\":" + json::quote(candidate.name);
        out += ",\"head\":" + jvec3(candidate.head);
        out += ",\"tail\":" + jvec3(candidate.tail);
        out += ",\"radius\":" + json::number(candidate.radius);
        out += ",\"influence\":" + json::integer(static_cast<long long>(candidate.influence));
        out += ",\"bounds\":";
        if (candidate.has_bounds) {
            out += "{\"min\":" + jvec3(candidate.bounds_min) + ",\"max\":" + jvec3(candidate.bounds_max) + "}";
        } else {
            out += "null";
        }
        out += ",\"t_bone\":";
        out += (candidate.t_bone >= 0.0f) ? json::number(candidate.t_bone) : std::string("null");
        out += ",\"t_bounds\":";
        out += (candidate.t_bounds >= 0.0f) ? json::number(candidate.t_bounds) : std::string("null");
        out += "}";
    }
    out += "]";
    return out;
}

std::string pick_result_json(const PickResult &result) {
    std::string out = "{";
    out += "\"schema\":\"mmdm_gui.pick.dump/1\"";
    out += ",\"px\":" + json::number(result.px);
    out += ",\"py\":" + json::number(result.py);
    out += ",\"width\":" + json::integer(result.width);
    out += ",\"height\":" + json::integer(result.height);
    out += ",\"aspect\":" + json::number(result.aspect);
    out += ",\"radius\":" + json::number(result.radius);
    out += ",\"ray\":{\"origin\":" + jvec3(result.ray.origin) +
           ",\"direction\":" + jvec3(result.ray.direction) + "}";
    out += ",\"camera\":{\"frame\":" + json::integer(result.camera.frame) +
           ",\"look_at\":" + jvec3(result.camera.look_at) +
           ",\"angle\":" + jvec3(result.camera.angle) +
           ",\"distance\":" + json::number(result.camera.distance) +
           ",\"fov_degrees\":" + json::number(result.camera.fov_degrees) +
           ",\"perspective\":" + std::string(result.camera.perspective ? "true" : "false") +
           ",\"eye\":" + jvec3(result.camera.eye) + "}";
    out += ",\"counts\":{\"bones\":" + json::integer(static_cast<long long>(result.candidates.size())) +
           ",\"pickable\":" + json::integer(static_cast<long long>(result.pickable_count)) +
           ",\"hits\":" + json::integer(static_cast<long long>(result.hit_count)) + "}";
    out += ",\"candidates\":" + pick_candidates_json(result.candidates);
    out += ",\"decision\":{\"hit\":" + std::string(result.decision.hit ? "true" : "false") +
           ",\"bone\":" + json::integer(result.decision.bone) +
           ",\"name\":" + json::quote(result.decision.name) +
           ",\"source\":" + json::quote(result.decision.source);
    out += ",\"t\":";
    out += (result.decision.t >= 0.0f) ? json::number(result.decision.t) : std::string("null");
    out += "}";
    out += ",\"injection\":{\"ignore_bounds\":" +
           std::string(result.injection.ignore_bounds ? "true" : "false") +
           ",\"nearest_bone\":" + std::string(result.injection.nearest_bone ? "true" : "false") + "}";
    out += ",\"error\":" + json::quote(result.error);
    out += ",\"violation\":" + json::quote(result.violation);
    out += "}";
    return out;
}

}  // namespace gui
}  // namespace mmdm
