#include "session/selection.h"
#include "core/env.h"

#include "cpu_render/bone_marker.h"
#include "io/json_writer.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstring>

namespace mmdm {
namespace gui {
namespace {

constexpr float kEpsilon = 1e-12f;
constexpr float kMarkerCentrePixels = 0.5f;

std::string float_text(float value) { return json::number(value); }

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

std::string jvec2(const Vec2 &v) { return "[" + json::number(v.x) + "," + json::number(v.y) + "]"; }

bool same_decision(const PickDecision &a, const PickDecision &b) {
    return a.hit == b.hit && a.bone == b.bone && a.source == b.source && a.t == b.t;
}

bool inside_outline(float px, float py, const Vec2 *points, std::size_t count) {
    bool inside = false;
    for (std::size_t at = 0, previous = count - 1; at < count; previous = at++) {
        const Vec2 &a = points[at];
        const Vec2 &b = points[previous];
        if (((a.y > py) != (b.y > py)) && (px < (b.x - a.x) * (py - a.y) / (b.y - a.y) + a.x))
            inside = !inside;
    }
    return inside;
}

//   一句话说清标记被谁占住：拾取的判据只有一条，屏幕上的那几个数就是它。
const char *rule_source(PickRule rule) {
    switch (rule) {
    case PickRule::Marker:
        return "marker";
    case PickRule::MarkerCentre:
        return "marker-centre";
    case PickRule::NearestBone:
        return "nearest";
    }
    return "marker";
}

bool rule_hits(const PickCandidate &candidate, PickRule rule, bool normal_only) {
    const bool covered = normal_only ? candidate.inside_normal : candidate.inside;
    switch (rule) {
    case PickRule::Marker:
        return covered;
    case PickRule::MarkerCentre:
        return covered && candidate.pixel_distance <= kMarkerCentrePixels;
    case PickRule::NearestBone:
        return candidate.marker_reach > 0.0f;
    }
    return false;
}

float rule_order(const PickCandidate &candidate, PickRule rule) {
    return rule == PickRule::NearestBone ? candidate.pixel_distance : candidate.depth;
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

PickDecision best_of(const std::vector<PickCandidate> &candidates, PickRule rule, bool normal_only) {
    PickDecision best;
    float best_order = 0.0f;
    for (const PickCandidate &candidate : candidates) {
        if (!candidate.pickable || !rule_hits(candidate, rule, normal_only))
            continue;
        const float order = rule_order(candidate, rule);
        //   离相机近的赢；两颗在同一个深度上（骨骼叠在同一条视线上）时，光标离哪个标记的圆心更近就选哪个，
        //   于是"选中那一根画得更大"不会把它旁边那一根从光标底下抢走。
        const bool closer_to_camera = best.hit && order < best_order;
        const bool same_depth_nearer_centre =
            best.hit && order == best_order && candidate.pixel_distance < best.pixel_distance;
        const bool same_pixel_lower_t =
            best.hit && order == best_order && candidate.pixel_distance == best.pixel_distance && candidate.t < best.t;
        const bool same_all_lower_bone = best.hit && order == best_order &&
                                         candidate.pixel_distance == best.pixel_distance && candidate.t == best.t &&
                                         candidate.bone < best.bone;
        if (best.hit && !(closer_to_camera || same_depth_nearer_centre || same_pixel_lower_t || same_all_lower_bone))
            continue;
        best.hit = true;
        best.bone = candidate.bone;
        best.name = candidate.name;
        best.source = rule_source(rule);
        best.t = candidate.t;
        best.pixel_distance = candidate.pixel_distance;
        best.marker_reach = candidate.marker_reach;
        best_order = order;
    }
    return best;
}

PickDecision decide_pick_core(const std::vector<PickCandidate> &candidates, PickRule rule) {
    if (rule == PickRule::Marker || rule == PickRule::MarkerCentre) {
        const PickDecision own_marker = best_of(candidates, rule, true);
        if (own_marker.hit)
            return own_marker;
    }
    return best_of(candidates, rule, false);
}

PickInjection pick_injection_from_environment(std::string *warn_line) {
    PickInjection injection;
    parse_bool_env("MMDM_PICK_IGNORE_MARKER", &injection.ignore_marker);
    parse_bool_env("MMDM_PICK_NEAREST_BONE", &injection.nearest_bone);
    if (warn_line != nullptr)
        warn_line->clear();
    if (injection.ignore_marker && warn_line != nullptr) {
        *warn_line =
            "[WARN] pick: $MMDM_PICK_IGNORE_MARKER is injected: the marker's SHAPE is dropped from the verdict"
            " (only its centre pixel is left). This is a TEST INJECTION (counter-proof: dropping the shape must go red),"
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
                     int height, float px, float py, const std::vector<int> &selected_bones, int main_bone) {
    PickResult result;
    result.px = px;
    result.py = py;
    result.width = width;
    result.height = height;
    result.selected_bone = main_bone;
    const auto the_tier_of = [&selected_bones, main_bone](std::size_t index) {
        const int bone = static_cast<int>(index);
        if (bone == main_bone)
            return cpu_render::BoneMarkerTier::Main;
        for (const int one : selected_bones) {
            if (one == bone)
                return cpu_render::BoneMarkerTier::Selected;
        }
        return cpu_render::BoneMarkerTier::Normal;
    };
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
    const ModelInstance &model = scene.models[0];
    const DeformSkeleton &skeleton = model.skeleton;
    if (eval.bones.size() != skeleton.bones.size()) {
        result.error = "[FAIL] pick: the evaluated result does not line up with the skeleton (" +
                       std::to_string(eval.bones.size()) + " vs " + std::to_string(skeleton.bones.size()) +
                       "): a misaligned pose is worse than no pose at all";
        return result;
    }

    const CameraViewProjection matrices = camera_view_projection(camera, result.aspect);
    //   标记画在相机的右轴与上轴张成的平面里：这两个轴与画那一份读的是同一个视图矩阵。
    const Vec3 camera_right =
        normalize(Vec3{mat4_at(matrices.view, 0, 0), mat4_at(matrices.view, 0, 1), mat4_at(matrices.view, 0, 2)});
    const Vec3 camera_up =
        normalize(Vec3{mat4_at(matrices.view, 1, 0), mat4_at(matrices.view, 1, 1), mat4_at(matrices.view, 1, 2)});

    const std::size_t bone_count = skeleton.bones.size();
    result.candidates.resize(bone_count);
    for (std::size_t i = 0; i < bone_count; i++) {
        PickCandidate &candidate = result.candidates[i];
        const Bone &bone = skeleton.bones[i];
        candidate.bone = static_cast<int>(i);
        candidate.name = bone.name;
        candidate.pickable = the_bone_can_be_handled(model, i);
        const cpu_render::BoneMarkerTier tier = the_tier_of(i);
        candidate.marker_radius = cpu_render::bone_marker_radius(tier);
        const Mat4 &world = eval.bones[i].world;
        candidate.joint = Vec3{world.m[3], world.m[7], world.m[11]};
        if (!candidate.pickable) {
            result.candidates[i].t = -1.0f;
            continue;
        }
        result.pickable_count += 1;

        Vec3 outline[cpu_render::kBoneMarkerCircleVertices];
        const std::size_t count = cpu_render::bone_marker_vertex_count(bone.movable);
        cpu_render::bone_marker_outline(candidate.joint, candidate.marker_radius, bone.movable, camera_right, camera_up,
                                        outline);

        bool projected = project_world_to_pixel(matrices.view, matrices.projection, width, height, candidate.joint,
                                                &candidate.marker_center, nullptr);
        Vec2 corners[cpu_render::kBoneMarkerCircleVertices];
        for (std::size_t at = 0; projected && at < count; at++) {
            std::string project_error;
            if (!project_world_to_pixel(matrices.view, matrices.projection, width, height, outline[at], &corners[at],
                                        &project_error)) {
                projected = false;
            }
        }
        if (!projected)
            continue;

        candidate.pixel_distance = std::sqrt((px - candidate.marker_center.x) * (px - candidate.marker_center.x) +
                                             (py - candidate.marker_center.y) * (py - candidate.marker_center.y));
        for (std::size_t at = 0; at < count; at++) {
            const float dx = corners[at].x - candidate.marker_center.x;
            const float dy = corners[at].y - candidate.marker_center.y;
            candidate.marker_reach = std::max(candidate.marker_reach, std::sqrt(dx * dx + dy * dy));
        }
        candidate.inside = inside_outline(px, py, corners, count);
        candidate.inside_normal = candidate.inside;
        if (tier != cpu_render::BoneMarkerTier::Normal) {
            //  选中那一根画得更大；它自己那个普通圈还是画着的，于是另算一次，好在别人点自己那个圈时让路。
            Vec3 normal_outline[cpu_render::kBoneMarkerCircleVertices];
            Vec2 normal_corners[cpu_render::kBoneMarkerCircleVertices];
            cpu_render::bone_marker_outline(candidate.joint,
                                            cpu_render::bone_marker_radius(cpu_render::BoneMarkerTier::Normal),
                                            bone.movable, camera_right, camera_up, normal_outline);
            bool normal_projected = true;
            for (std::size_t at = 0; normal_projected && at < count; at++)
                normal_projected = project_world_to_pixel(matrices.view, matrices.projection, width, height,
                                                          normal_outline[at], &normal_corners[at], nullptr);
            if (normal_projected)
                candidate.inside_normal = inside_outline(px, py, normal_corners, count);
        }
        if (!candidate.inside)
            continue;
        result.hit_count += 1;
        candidate.depth = mat4_transform_point(matrices.view, candidate.joint).z;
        candidate.t = dot(candidate.joint - result.ray.origin, result.ray.direction);
    }

    const PickRule correct_rule = PickRule::Marker;
    const PickRule injected_rule = result.injection.ignore_marker
                                       ? PickRule::MarkerCentre
                                       : (result.injection.nearest_bone ? PickRule::NearestBone : PickRule::Marker);
    const PickDecision correct = decide_pick_core(result.candidates, correct_rule);
    result.decision = decide_pick_core(result.candidates, injected_rule);

    if (result.injection.active() && !same_decision(result.decision, correct)) {
        result.violation =
            "[FAIL] pick: the injection made the verdict deviate from the correct verdict ($MMDM_PICK_IGNORE_MARKER / "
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
        out += ",\"head\":" + jvec3(candidate.joint);
        out += ",\"marker_radius\":" + json::number(candidate.marker_radius);
        out += ",\"marker\":" + jvec2(candidate.marker_center);
        out += ",\"marker_reach\":" + json::number(candidate.marker_reach);
        out += ",\"marker_hit\":" + std::string(candidate.inside ? "true" : "false");
        out += ",\"own_marker_hit\":" + std::string(candidate.inside_normal ? "true" : "false");
        out += ",\"pixel_distance\":" + json::number(candidate.pixel_distance);
        out += ",\"t\":";
        out += (candidate.t >= 0.0f) ? json::number(candidate.t) : std::string("null");
        out += ",\"depth\":" + json::number(candidate.depth);
        out += "}";
    }
    out += "]";
    return out;
}

std::string pick_result_json(const PickResult &result) {
    std::string out = "{";
    out += "\"schema\":\"mmdm_gui.pick.dump/2\"";
    out += ",\"px\":" + json::number(result.px);
    out += ",\"py\":" + json::number(result.py);
    out += ",\"width\":" + json::integer(result.width);
    out += ",\"height\":" + json::integer(result.height);
    out += ",\"aspect\":" + json::number(result.aspect);
    out += ",\"selected_bone\":" + json::integer(result.selected_bone);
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
    out += ",\"pixel_distance\":" + json::number(result.decision.pixel_distance);
    out += ",\"marker_reach\":" + json::number(result.decision.marker_reach);
    out += "}";
    out += ",\"injection\":{\"ignore_marker\":" + std::string(result.injection.ignore_marker ? "true" : "false") +
           ",\"nearest_bone\":" + std::string(result.injection.nearest_bone ? "true" : "false") + "}";
    out += ",\"error\":" + json::quote(result.error);
    out += ",\"violation\":" + json::quote(result.violation);
    out += "}";
    return out;
}

}
}
