#include "session/selection.h"
#include "core/env.h"

#include "io/json_writer.h"

#include <cmath>
#include <cstdlib>
#include <cstring>

namespace mmdm {
namespace gui {
namespace {

constexpr float kEpsilon = 1e-12f;

std::string float_text(float value) { return json::number(value); }

struct Closest {
    float t = 0.0f;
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
        s = 0.0f;
        t = -c1;
    } else if (std::fabs(denom) > kEpsilon * a1 * e1) {
        t = (b1 * f1 - c1 * e1) / denom;
        s = (a1 * f1 - b1 * c1) / denom;
    } else {
        s = 0.0f;
        t = -c1;
    }
    if (s < 0.0f) {
        s = 0.0f;
        t = -c1 / a1;
    } else if (s > 1.0f) {
        s = 1.0f;
        t = (b1 - c1) / a1;
    }
    if (t < 0.0f) {
        t = 0.0f;
        s = (e1 > kEpsilon) ? (f1 / e1) : 0.0f;
        if (s < 0.0f)
            s = 0.0f;
        if (s > 1.0f)
            s = 1.0f;
    }
    const Vec3 p = ray.origin + d1 * t;
    const Vec3 q = a + d2 * s;
    Closest out;
    out.t = t;
    out.distance = length(p - q);
    return out;
}

bool parse_bool_env(const char *name, bool *out) {
    const char *text = mmdm::environment(name);
    if (text == nullptr || *text == '\0')
        return false;
    if (std::strcmp(text, "1") == 0 || std::strcmp(text, "true") == 0) {
        *out = true;
        return true;
    }
    if (std::strcmp(text, "0") == 0 || std::strcmp(text, "false") == 0) {
        *out = false;
        return true;
    }
    return false;
}

std::string jvec3(const Vec3 &v) {
    return "[" + json::number(v.x) + "," + json::number(v.y) + "," + json::number(v.z) + "]";
}

bool same_decision(const PickDecision &a, const PickDecision &b) {
    return a.hit == b.hit && a.bone == b.bone && a.source == b.source && a.t == b.t;
}

}

bool viewport_pixel_ray(const CameraParameters &camera, float aspect, int width, int height, float px, float py,
                        Ray *out, std::string *error) {
    const auto fail = [error](const std::string &message) {
        if (error != nullptr)
            *error = message;
        return false;
    };
    if (out == nullptr)
        return fail("no output ray given");
    if (!(aspect > 0.0f))
        return fail("aspect must be > 0 (viewport width / height), got " + float_text(aspect));
    if (width <= 0 || height <= 0)
        return fail("viewport pixels must be non-zero, got " + std::to_string(width) + "x" + std::to_string(height));

    const CameraViewProjection cvp = camera_view_projection(camera, aspect);
    const Mat4 world = mat4_inverse_rigid(cvp.view);
    const float p00 = cvp.projection.m[0];
    const float p11 = cvp.projection.m[5];
    if (p00 == 0.0f || p11 == 0.0f)
        return fail("the projection matrix is degenerate (m[0] or m[5] is 0): it cannot be inverted");

    const bool orthographic = (cvp.projection.m[15] != 0.0f);
    const float ndc_x = 2.0f * px / static_cast<float>(width) - 1.0f;
    const float ndc_y = 1.0f - 2.0f * py / static_cast<float>(height);

    Vec3 origin_cam;
    Vec3 direction_cam;
    if (orthographic) {
        origin_cam = Vec3{ndc_x / p00, ndc_y / p11, 0.0f};
        direction_cam = Vec3{0.0f, 0.0f, 1.0f};
    } else {
        origin_cam = Vec3{0.0f, 0.0f, 0.0f};
        direction_cam = Vec3{ndc_x / p00, ndc_y / p11, 1.0f};
    }
    out->origin = mat4_transform_point(world, origin_cam);
    out->direction = normalize(mat4_transform_direction(world, direction_cam));
    return true;
}

bool ray_capsule_hit(const Ray &ray, const Vec3 &a, const Vec3 &b, float radius, float *t) {
    const Closest closest = closest_ray_segment(ray, a, b);
    if (closest.distance > radius)
        return false;
    if (t != nullptr)
        *t = closest.t;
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
            if (origin[axis] < lower[axis] || origin[axis] > upper[axis])
                return false;
            continue;
        }
        float ta = (lower[axis] - origin[axis]) / direction[axis];
        float tb = (upper[axis] - origin[axis]) / direction[axis];
        if (ta > tb) {
            const float swap = ta;
            ta = tb;
            tb = swap;
        }
        if (ta > t0)
            t0 = ta;
        if (tb < t1)
            t1 = tb;
        if (t0 > t1)
            return false;
    }
    if (t != nullptr)
        *t = t0;
    return true;
}

PickDecision decide_pick_core(const std::vector<PickCandidate> &candidates, int dropped) {
    PickDecision best;
    for (const PickCandidate &candidate : candidates) {
        if (!candidate.pickable)
            continue;
        const float t_bone = (dropped == 2) ? -1.0f : candidate.t_bone;
        const float t_bounds = (dropped == 1 || !candidate.has_bounds) ? -1.0f : candidate.t_bounds;
        if (t_bone < 0.0f && t_bounds < 0.0f)
            continue;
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
    if (warn_line != nullptr)
        warn_line->clear();
    if (injection.ignore_bounds && warn_line != nullptr) {
        *warn_line =
            "[WARN] pick: $MMDM_PICK_IGNORE_BOUNDS is injected: the bounds criterion is DROPPED from the verdict"
            " (the ray only intersects the bone capsules). This is a TEST INJECTION (counter-proof: ignoring the bounds must go red),"
            " not a normal path.";
    } else if (injection.nearest_bone && warn_line != nullptr) {
        *warn_line =
            "[WARN] pick: $MMDM_PICK_NEAREST_BONE is injected: it ALWAYS returns the nearest bone"
            " (even a miss is ignored). This is a TEST INJECTION (counter-proof: always returning the nearest bone must go red),"
            " not a normal path.";
    }
    return injection;
}

bool the_bone_can_be_handled(const ModelInstance &model, std::size_t bone) {
    if (bone >= model.skeleton.bones.size())
        return false;
    const Bone &candidate = model.skeleton.bones[bone];
    if (!candidate.visible || !candidate.user_handleable)
        return false;
    const BoneIndex index = static_cast<BoneIndex>(bone);
    for (const RigidBody &body : model.rigid_bodies) {
        if (body.bone != index)
            continue;
        if (body.mode == RigidBodyMode::Physics || body.mode == RigidBodyMode::PhysicsAndBone)
            return false;
    }
    return true;
}

PickResult pick_bone(const Scene &scene, const ModelEvaluation &eval, const CameraParameters &camera, int width,
                     int height, float px, float py, float radius) {
    PickResult result;
    result.px = px;
    result.py = py;
    result.width = width;
    result.height = height;
    result.radius = radius;
    result.camera = camera;
    result.aspect = (width > 0 && height > 0) ? static_cast<float>(width) / static_cast<float>(height) : 1.6f;

    std::string injection_warning;
    result.injection = pick_injection_from_environment(&injection_warning);

    std::string error;
    if (!viewport_pixel_ray(camera, result.aspect, width, height, px, py, &result.ray, &error)) {
        result.error = "[FAIL] pick: no ray for pixel (" + float_text(px) + ", " + float_text(py) + "): " + error;
        return result;
    }
    if (scene.models.empty()) {
        result.error = "[FAIL] pick: the scene has no model instance (no skeleton to pick)";
        return result;
    }
    const DeformSkeleton &skeleton = scene.models[0].skeleton;
    if (eval.bones.size() != skeleton.bones.size()) {
        result.error = "[FAIL] pick: the evaluated result does not line up with the skeleton (" +
                       std::to_string(eval.bones.size()) + " vs " + std::to_string(skeleton.bones.size()) +
                       "): a misaligned pose is worse than no pose at all";
        return result;
    }
    if (eval.skinned_positions.size() != scene.models[0].vertices.size()) {
        result.error = "[FAIL] pick: the skinned vertices do not line up with the asset vertices (" +
                       std::to_string(eval.skinned_positions.size()) + " vs " +
                       std::to_string(scene.models[0].vertices.size()) +
                       "): the bounding box comes from the SKINNED vertices; without them there is no bounding box";
        return result;
    }

    const std::size_t bone_count = skeleton.bones.size();
    result.candidates.resize(bone_count);
    for (std::size_t i = 0; i < bone_count; i++) {
        PickCandidate &candidate = result.candidates[i];
        const Bone &bone = skeleton.bones[i];
        candidate.bone = static_cast<int>(i);
        candidate.name = bone.name;
        candidate.pickable = the_bone_can_be_handled(scene.models[0], i);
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

    const ModelInstance &model = scene.models[0];
    for (std::size_t v = 0; v < model.vertices.size(); v++) {
        const Vertex &vertex = model.vertices[v];
        const Vec3 &position = eval.skinned_positions[v];
        for (int k = 0; k < vertex.num_bone_weights && k < kMaxVertexBoneWeights; k++) {
            const VertexBoneWeight &weight = vertex.bone_weights[static_cast<std::size_t>(k)];
            if (!(weight.weight > 0.0f))
                continue;
            if (weight.bone < 0 || static_cast<std::size_t>(weight.bone) >= bone_count)
                continue;
            PickCandidate &candidate = result.candidates[static_cast<std::size_t>(weight.bone)];
            if (!candidate.has_bounds) {
                candidate.has_bounds = true;
                candidate.bounds_min = position;
                candidate.bounds_max = position;
            } else {
                if (position.x < candidate.bounds_min.x)
                    candidate.bounds_min.x = position.x;
                if (position.y < candidate.bounds_min.y)
                    candidate.bounds_min.y = position.y;
                if (position.z < candidate.bounds_min.z)
                    candidate.bounds_min.z = position.z;
                if (position.x > candidate.bounds_max.x)
                    candidate.bounds_max.x = position.x;
                if (position.y > candidate.bounds_max.y)
                    candidate.bounds_max.y = position.y;
                if (position.z > candidate.bounds_max.z)
                    candidate.bounds_max.z = position.z;
            }
            candidate.influence++;
        }
    }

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
        if (candidate.t_bone >= 0.0f || candidate.t_bounds >= 0.0f)
            result.hit_count++;
    }

    const PickDecision correct = decide_pick_core(result.candidates, 0);
    result.decision = decide_pick_core(result.candidates, result.injection.ignore_bounds ? 1 : 0);
    if (result.injection.nearest_bone) {
        float best_distance = 0.0f;
        for (const PickCandidate &candidate : result.candidates) {
            if (!candidate.pickable)
                continue;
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

    if (result.injection.active() && !same_decision(result.decision, correct)) {
        result.violation =
            "[FAIL] pick: the injection made the verdict deviate from the correct verdict ($MMDM_PICK_IGNORE_BOUNDS / "
            "$MMDM_PICK_NEAREST_BONE): correct verdict = " +
            (correct.hit ? ("bone#" + std::to_string(correct.bone) + " '" + correct.name + "' via " + correct.source +
                            " t=" + float_text(correct.t))
                         : std::string("miss")) +
            ", verdict after the injection = " +
            (result.decision.hit ? ("bone#" + std::to_string(result.decision.bone) + " '" + result.decision.name +
                                    "' via " + result.decision.source + " t=" + float_text(result.decision.t))
                                 : std::string("miss")) +
            ". The ticket requires that both injections MUST be caught.";
        result.error = result.violation;
    }
    result.ok = true;
    return result;
}

std::string pick_candidates_json(const std::vector<PickCandidate> &candidates) {
    std::string out = "[";
    bool first = true;
    for (const PickCandidate &candidate : candidates) {
        if (!candidate.pickable)
            continue;
        if (!first)
            out += ",";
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
    out += ",\"ray\":{\"origin\":" + jvec3(result.ray.origin) + ",\"direction\":" + jvec3(result.ray.direction) + "}";
    out += ",\"camera\":{\"frame\":" + json::integer(result.camera.frame) +
           ",\"look_at\":" + jvec3(result.camera.look_at) + ",\"angle\":" + jvec3(result.camera.angle) +
           ",\"distance\":" + json::number(result.camera.distance) +
           ",\"fov_degrees\":" + json::number(result.camera.fov_degrees) +
           ",\"perspective\":" + std::string(result.camera.perspective ? "true" : "false") +
           ",\"eye\":" + jvec3(result.camera.eye) + "}";
    out += ",\"counts\":{\"bones\":" + json::integer(static_cast<long long>(result.candidates.size())) +
           ",\"pickable\":" + json::integer(static_cast<long long>(result.pickable_count)) +
           ",\"hits\":" + json::integer(static_cast<long long>(result.hit_count)) + "}";
    out += ",\"candidates\":" + pick_candidates_json(result.candidates);
    out += ",\"decision\":{\"hit\":" + std::string(result.decision.hit ? "true" : "false") +
           ",\"bone\":" + json::integer(result.decision.bone) + ",\"name\":" + json::quote(result.decision.name) +
           ",\"source\":" + json::quote(result.decision.source);
    out += ",\"t\":";
    out += (result.decision.t >= 0.0f) ? json::number(result.decision.t) : std::string("null");
    out += "}";
    out += ",\"injection\":{\"ignore_bounds\":" + std::string(result.injection.ignore_bounds ? "true" : "false") +
           ",\"nearest_bone\":" + std::string(result.injection.nearest_bone ? "true" : "false") + "}";
    out += ",\"error\":" + json::quote(result.error);
    out += ",\"violation\":" + json::quote(result.violation);
    out += "}";
    return out;
}

}
}
