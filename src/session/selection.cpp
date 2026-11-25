#include "session/selection.h"
#include "core/env.h"

#include "eval/ik_apply.h"
#include "eval/motion_edit.h"
#include "io/json_writer.h"
#include "session/bone_overlay.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstring>

namespace mmdm {
namespace session {
namespace {

constexpr float kEpsilon = 1e-12f;

std::string float_text(float value) { return json::number(value); }

std::string jvec3(const Vec3 &v) {
    return "[" + json::number(v.x) + "," + json::number(v.y) + "," + json::number(v.z) + "]";
}

std::string jvec2(const Vec2 &v) { return "[" + json::number(v.x) + "," + json::number(v.y) + "]"; }

std::string jvec4(const Quat &q) {
    return "[" + json::number(q.x) + "," + json::number(q.y) + "," + json::number(q.z) + "," + json::number(q.w) + "]";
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

PickDecision decide_pick_core(const std::vector<PickCandidate> &candidates) {
    PickDecision best;
    float best_order = 0.0f;
    for (const PickCandidate &candidate : candidates) {
        if (!candidate.pickable || !candidate.inside)
            continue;
        const float order = candidate.depth;
        //   离相机近的赢；两颗在同一个深度上（骨骼叠在同一条视线上）时，光标离哪个标记的圆心更近就选哪个。
        const bool closer_to_camera = best.hit && order < best_order;
        const bool same_depth_nearer_centre =
            best.hit && order == best_order && candidate.pixel_distance < best.pixel_distance;
        const bool same_pixel_lower_t =
            best.hit && order == best_order && candidate.pixel_distance == best.pixel_distance && candidate.t < best.t;
        const bool same_all_lower_bone = best.hit && order == best_order &&
                                         candidate.pixel_distance == best.pixel_distance && candidate.t == best.t &&
                                         candidate.sequence < best.sequence;
        if (best.hit && !(closer_to_camera || same_depth_nearer_centre || same_pixel_lower_t || same_all_lower_bone))
            continue;
        best.hit = true;
        best.bone = candidate.bone;
        best.name = candidate.name;
        best.controller = candidate.controller;
        best.shape = candidate.shape;
        best.sequence = candidate.sequence;
        best.source = "marker";
        best.t = candidate.t;
        best.pixel_distance = candidate.pixel_distance;
        best.marker_reach = candidate.marker_reach;
        best_order = order;
    }
    return best;
}

bool bone_can_be_handled(const ModelAsset &asset, std::size_t bone) {
    if (bone >= asset.skeleton.bones.size())
        return false;
    const Bone &candidate = asset.skeleton.bones[bone];
    if (!candidate.visible || !candidate.user_handleable)
        return false;
    const BoneIndex index = static_cast<BoneIndex>(bone);
    for (const RigidBody &body : asset.rigid_bodies) {
        if (body.bone != index)
            continue;
        if (body.mode == RigidBodyMode::Physics || body.mode == RigidBodyMode::PhysicsAndBone)
            return false;
    }
    return true;
}

bool bone_can_be_translated(const Bone &bone) { return bone.movable; }

bool bone_can_be_rotated(const Bone &bone) { return bone.rotateable; }

Vec3 fixed_axis_of(const Bone &bone) {
    return bone.has_fixed_axis ? normalize(bone.fixed_axis) : Vec3{0.0f, 0.0f, 0.0f};
}

FixedAxisProjection project_onto_fixed_axis(const Bone &bone, const Quat &rotation) {
    FixedAxisProjection out;
    const Vec3 axis = fixed_axis_of(bone);
    if (length(axis) <= 0.0f) {
        out.rotation = rotation;
        return out;
    }
    out.applied = true;
    out.axis = axis;
    const Quat q = quat_normalize(rotation);
    const float along = q.x * axis.x + q.y * axis.y + q.z * axis.z;
    Quat twist{along * axis.x, along * axis.y, along * axis.z, q.w};
    const float scale = std::sqrt(along * along + q.w * q.w);
    //  轴外的一百八十度：标量与沿轴那一半同时为零，twist 在这里没有定义（整圈都是 swing，什么都不绕）。
    if (scale <= 1.0e-6f) {
        out.dropped_degrees = 180.0;
        return out;
    }
    twist = Quat{twist.x / scale, twist.y / scale, twist.z / scale, twist.w / scale};
    //  同一个旋转有两种写法：取标量非负的那一份，于是留下的角落在 [0, 180]，写下去的轴就是 asset 那一根。
    if (twist.w < 0.0f)
        twist = Quat{-twist.x, -twist.y, -twist.z, -twist.w};
    const double kept = 2.0 * std::acos(static_cast<double>(twist.w));
    const double cosine = std::fabs(static_cast<double>(q.x) * twist.x + static_cast<double>(q.y) * twist.y +
                                    static_cast<double>(q.z) * twist.z + static_cast<double>(q.w) * twist.w);
    out.rotation = twist;
    out.kept_degrees = kept * 180.0 / static_cast<double>(kPi);
    out.dropped_degrees = 2.0 * std::acos(std::min(1.0, cosine)) * 180.0 / static_cast<double>(kPi);
    return out;
}

namespace {

//  两根轴算同一条线时的余弦下界。两条轴要么就是同一根（换轴手势点名的那一根等于骨自己写下的那一根），
//  要么差得很远；差的这一点是 PMX 里那几个 float 归一化之后剩下的。
constexpr float kTheSameAxisCosine = 1.0f - 1.0e-4f;

bool two_axes_are_one_line(const Vec3 &one, const Vec3 &other) {
    return std::fabs(dot(normalize(one), normalize(other))) >= kTheSameAxisCosine;
}

} // namespace

GestureScope gesture_scope_of(const Bone &bone, bool gesture_rotates, const Vec3 &key_axis) {
    if (!(gesture_rotates ? bone_can_be_rotated(bone) : bone_can_be_translated(bone)))
        return GestureScope::BitsSayNo;
    const Vec3 fixed = fixed_axis_of(bone);
    if (gesture_rotates && length(fixed) > 0.0f && length(key_axis) > 0.0f && !two_axes_are_one_line(fixed, key_axis))
        return GestureScope::AnotherAxis;
    return GestureScope::Applies;
}

bool gesture_applies_to(const Bone &bone, bool gesture_rotates, const Vec3 &key_axis) {
    return gesture_scope_of(bone, gesture_rotates, key_axis) == GestureScope::Applies;
}

namespace {

//  骨架的号 -> 它这一帧的世界矩阵与头位置（求值没算到的骨停在单位阵，与拾取读的是同一格）。
const Mat4 &bone_world_of(const ModelEvaluation &evaluation, std::size_t bone) {
    static const Mat4 kIdentity = mat4_identity();
    return bone >= evaluation.bones.size() ? kIdentity : evaluation.bones[bone].world;
}

Vec3 bone_head_of(const ModelEvaluation &evaluation, std::size_t bone) {
    return mat4_transform_point(bone_world_of(evaluation, bone), Vec3{});
}

} // namespace

values::BoneOverlayFacts bone_overlay_facts_of(int model_identity, const ModelAsset &asset, const MotionValue &motion,
                                               const IkChainPlan *plan, const ModelEvaluation &evaluation,
                                               FrameIndex frame, const GestureOverride &candidate,
                                               const std::vector<int> &selected, const std::string &selected_controller,
                                               int main) {
    values::BoneOverlayFacts facts;
    PlannedControllers planned;
    if (plan != nullptr)
        planned_controllers(*plan, planned);
    const std::vector<Bone> &skeleton = asset.skeleton.bones;
    if (skeleton.empty())
        return facts;
    std::vector<char> drawn(skeleton.size(), 0);
    std::size_t drawn_count = 0;
    for (std::size_t at = 0; at < skeleton.size(); at++) {
        drawn[at] = bone_can_be_handled(asset, at) ? 1 : 0;
        drawn_count += drawn[at] != 0 ? 1 : 0;
    }
    facts.refusal = values::bone_overlay_refusal(drawn_count);
    if (!facts.refusal.empty())
        return facts;
    //   非骨控制器：计划里认得的每一个一个标记。它还没写过一个值时站在捕获位置，那一点就是手上抓的那一点。
    for (const PlannedController &one : planned) {
        Vec3 position;
        if (!controller_world_position(model_identity, asset, motion, planned, evaluation, frame, candidate, one.name,
                                       &position))
            continue;
        values::BoneOverlayControllerFacts controller;
        controller.name = one.name;
        controller.position = position;
        if (!selected_controller.empty() && selected_controller == one.name)
            facts.selected_controller = one.name;
        facts.controllers.push_back(std::move(controller));
        //   一根控制器画成能平移的骨那一档：同一个形状、同一份数。
        facts.squares += 1;
        facts.solids += 1;
    }
    //  IK 链上的骨：被某条打开的 IK 约束写进连接表的那几根。宿主自己不在那张表里，于是两档可以同时为真。
    //  本工具计划出来的手臂链，链上骨是它自己的两条连接，与 PMX IK 的连接表同义：画成同一档，因为对写门而言两者
    //  是同一件事。
    std::vector<char> ik_link(skeleton.size(), 0);
    for (const Bone &host : skeleton) {
        if (!host.ik.enabled)
            continue;
        for (const IkJointLimit &limit : host.ik.joint_limits) {
            if (limit.bone >= 0 && static_cast<std::size_t>(limit.bone) < skeleton.size())
                ik_link[static_cast<std::size_t>(limit.bone)] = 1;
        }
    }
    if (plan != nullptr) {
        for (const IkConstraint &constraint : plan->generated.constraints) {
            for (const IkConstraintLink &link : constraint.links) {
                if (link.bone >= 0 && static_cast<std::size_t>(link.bone) < skeleton.size())
                    ik_link[static_cast<std::size_t>(link.bone)] = 1;
            }
        }
    }
    std::vector<char> chosen(skeleton.size(), 0);
    for (const int bone : selected) {
        if (bone >= 0 && static_cast<std::size_t>(bone) < skeleton.size())
            chosen[static_cast<std::size_t>(bone)] = 1;
    }
    facts.bones.reserve(drawn_count);
    for (std::size_t at = 0; at < skeleton.size(); at++) {
        if (!drawn[at])
            continue;
        const Bone &bone = skeleton[at];
        values::BoneOverlayBoneFacts one;
        one.bone = static_cast<int>(at);
        one.head = bone_head_of(evaluation, at);
        one.movable = bone_can_be_translated(bone);
        //   与旋转手势读同一处事实：资产真的写下了一根轴（零向量不算写下），才有那个叉。
        one.fixed_axis = length(fixed_axis_of(bone)) > 0.0f;
        one.ik_bone = bone.ik.enabled;
        one.ik_link = ik_link[at] != 0;
        //  朝子骨的那一点：PMX 的连接骨就是这一根骨的尾。子骨本身不在这一层时那一端没有标记盖住，
        //  于是按"没有子骨"画，轴仍指向它。
        if (bone.has_connection_bone && bone.connection_bone >= 0 &&
            static_cast<std::size_t>(bone.connection_bone) < skeleton.size()) {
            const std::size_t child = static_cast<std::size_t>(bone.connection_bone);
            one.child_head = bone_head_of(evaluation, child);
            one.has_child = drawn[child] != 0;
            one.axis = normalize(one.child_head - one.head);
        } else if (length(bone.connection_offset) > 0.0f) {
            one.axis = normalize(mat4_transform_direction(bone_world_of(evaluation, at), bone.connection_offset));
        } else if (bone.parent >= 0 && static_cast<std::size_t>(bone.parent) < skeleton.size()) {
            one.axis = normalize(one.head - bone_head_of(evaluation, static_cast<std::size_t>(bone.parent)));
        } else if (bone.has_fixed_axis) {
            one.axis = normalize(mat4_transform_direction(bone_world_of(evaluation, at), bone.fixed_axis));
        }
        if (chosen[at])
            facts.selected.push_back(one.bone);
        if (one.has_child || length(one.axis) > 0.0f)
            facts.cone_lines += 1;
        if (one.ik_bone) {
            facts.ik_bones += 1;
            facts.ik_fills += 1;
        }
        if (one.ik_link)
            facts.ik_links += 1;
        if (values::marker_shape_of(one.movable) == values::BoneMarkerShape::Square)
            facts.squares += 1;
        else
            facts.circles += 1;
        if (one.fixed_axis)
            facts.crosses += 1;
        else
            facts.solids += 1;
        facts.bones.push_back(one);
    }
    facts.drawn = static_cast<int>(facts.bones.size());
    facts.filtered = static_cast<int>(skeleton.size() - facts.bones.size());
    facts.main = -1;
    if (main >= 0 && static_cast<std::size_t>(main) < skeleton.size() && chosen[static_cast<std::size_t>(main)] &&
        drawn[static_cast<std::size_t>(main)])
        facts.main = main;
    return facts;
}

bool camera_gaze_pixel(const CameraParameters &view_camera, const Vec3 &look_at, int width, int height, Vec2 *centre,
                       std::string *error) {
    const auto fail = [error](const std::string &message) {
        if (error != nullptr)
            *error = message;
        return false;
    };
    if (centre == nullptr)
        return fail("no output pixel given");
    if (width <= 0 || height <= 0)
        return fail("the pixels used for the camera gizmo are " + std::to_string(width) + "x" + std::to_string(height) +
                    " (both sides must be > 0) - without pixels there is no projection");
    const float aspect = static_cast<float>(width) / static_cast<float>(height);
    const CameraViewProjection matrices = camera_view_projection(view_camera, aspect);
    std::string why;
    if (!project_world_to_pixel(matrices.view, matrices.projection, width, height, look_at, centre, &why))
        return fail("the look-at point of the scene camera does not project onto this viewport:" + why);
    return true;
}

CameraGazePick pick_camera_gaze(const CameraParameters &view_camera, const Vec3 &look_at, int width, int height,
                                float px, float py) {
    CameraGazePick out;
    out.radius = values::kOuterRadiusLogicalPixels;
    std::string error;
    if (!camera_gaze_pixel(view_camera, look_at, width, height, &out.centre, &error)) {
        out.error = "[FAIL] camera gizmo: " + error;
        return out;
    }
    out.pixel_distance =
        std::sqrt((px - out.centre.x) * (px - out.centre.x) + (py - out.centre.y) * (py - out.centre.y));
    out.inside = out.pixel_distance <= out.radius;
    out.ok = true;
    return out;
}

PickResult pick_bone(int model_identity, const ModelAsset &asset, const MotionValue &motion,
                     const PlannedControllers &planned, const ModelEvaluation &eval, const CameraParameters &camera,
                     int width, int height, float px, float py, FrameIndex frame, const GestureOverride &candidate) {
    PickResult result;
    result.px = px;
    result.py = py;
    result.width = width;
    result.height = height;
    result.camera = camera;
    result.aspect = (width > 0 && height > 0) ? static_cast<float>(width) / static_cast<float>(height) : 1.6f;

    std::string error;
    if (!viewport_pixel_ray(camera, result.aspect, width, height, px, py, &result.ray, &error)) {
        result.error = "[FAIL] pick: no ray for pixel (" + float_text(px) + ", " + float_text(py) + "): " + error;
        return result;
    }
    const DeformSkeleton &skeleton = asset.skeleton;
    if (eval.bones.size() != skeleton.bones.size()) {
        result.error = "[FAIL] pick: the evaluated result does not line up with the skeleton (" +
                       std::to_string(eval.bones.size()) + " vs " + std::to_string(skeleton.bones.size()) +
                       "): a misaligned pose is worse than no pose at all";
        return result;
    }

    const CameraViewProjection matrices = camera_view_projection(camera, result.aspect);

    const std::size_t bone_count = skeleton.bones.size();
    result.candidates.resize(bone_count);
    for (std::size_t i = 0; i < bone_count; i++) {
        PickCandidate &candidate = result.candidates[i];
        const Bone &bone = skeleton.bones[i];
        candidate.bone = static_cast<int>(i);
        candidate.sequence = static_cast<int>(i);
        candidate.name = bone.name;
        candidate.shape = values::marker_shape_of(bone_can_be_translated(bone));
        candidate.pickable = bone_can_be_handled(asset, i);
        //   标记在屏幕上恒定的那个半径：画那一份读的也是它，于是"画出来的"与"点得到的"是同一个数。
        candidate.marker_radius = values::kOuterRadiusLogicalPixels;
        candidate.marker_reach = candidate.marker_radius;
        const Mat4 &world = eval.bones[i].world;
        candidate.joint = Vec3{world.m[3], world.m[7], world.m[11]};
        if (!candidate.pickable) {
            result.candidates[i].t = -1.0f;
            continue;
        }
        result.pickable_count += 1;

        if (!project_world_to_pixel(matrices.view, matrices.projection, width, height, candidate.joint,
                                    &candidate.marker_center, nullptr))
            continue;
        candidate.pixel_distance = std::sqrt((px - candidate.marker_center.x) * (px - candidate.marker_center.x) +
                                             (py - candidate.marker_center.y) * (py - candidate.marker_center.y));
        candidate.inside = candidate.pixel_distance <= candidate.marker_reach;
        if (!candidate.inside)
            continue;
        result.hit_count += 1;
        candidate.depth = mat4_transform_point(matrices.view, candidate.joint).z;
        candidate.t = dot(candidate.joint - result.ray.origin, result.ray.direction);
    }

    //   非骨控制器各占一条候选：与叠加层画出来的那些是同一份（同一个计划、同一个世界位置、同一个半径）。
    for (const PlannedController &controller : planned) {
        Vec3 position;
        if (!controller_world_position(model_identity, asset, motion, planned, eval, frame, candidate, controller.name,
                                       &position))
            continue;
        PickCandidate one;
        one.bone = -1;
        one.sequence = static_cast<int>(result.candidates.size());
        one.name = controller.name;
        one.controller = controller.name;
        one.shape = values::marker_shape_of(true);
        one.pickable = true;
        one.marker_radius = values::kOuterRadiusLogicalPixels;
        one.marker_reach = one.marker_radius;
        one.joint = position;
        result.candidates.push_back(one);
        PickCandidate &at_back = result.candidates.back();
        result.pickable_count += 1;
        if (!project_world_to_pixel(matrices.view, matrices.projection, width, height, at_back.joint,
                                    &at_back.marker_center, nullptr))
            continue;
        at_back.pixel_distance = std::sqrt((px - at_back.marker_center.x) * (px - at_back.marker_center.x) +
                                           (py - at_back.marker_center.y) * (py - at_back.marker_center.y));
        at_back.inside = at_back.pixel_distance <= at_back.marker_reach;
        if (!at_back.inside)
            continue;
        result.hit_count += 1;
        at_back.depth = mat4_transform_point(matrices.view, at_back.joint).z;
        at_back.t = dot(at_back.joint - result.ray.origin, result.ray.direction);
    }

    result.decision = decide_pick_core(result.candidates);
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
        out += ",\"controller\":" + json::quote(candidate.controller);
        out += ",\"shape\":" + json::quote(marker_shape_name(candidate.shape));
        out += ",\"head\":" + jvec3(candidate.joint);
        out += ",\"marker_radius\":" + json::number(candidate.marker_radius);
        out += ",\"marker\":" + jvec2(candidate.marker_center);
        out += ",\"marker_reach\":" + json::number(candidate.marker_reach);
        out += ",\"marker_hit\":" + std::string(candidate.inside ? "true" : "false");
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
    out += "\"px\":" + json::number(result.px);
    out += ",\"py\":" + json::number(result.py);
    out += ",\"width\":" + json::integer(result.width);
    out += ",\"height\":" + json::integer(result.height);
    out += ",\"aspect\":" + json::number(result.aspect);
    out += ",\"ray\":{\"origin\":" + jvec3(result.ray.origin) + ",\"direction\":" + jvec3(result.ray.direction) + "}";
    out += ",\"camera\":{\"frame\":" + json::integer(result.camera.frame) +
           ",\"look_at\":" + jvec3(result.camera.look_at) + ",\"rotation\":" + jvec4(result.camera.rotation) +
           ",\"distance\":" + json::number(result.camera.distance) +
           ",\"fov_degrees\":" + json::number(result.camera.fov_degrees) +
           ",\"perspective\":" + std::string(result.camera.perspective ? "true" : "false") +
           ",\"eye\":" + jvec3(result.camera.eye) + "}";
    long long controllers = 0;
    for (const PickCandidate &candidate : result.candidates) {
        if (!candidate.controller.empty())
            controllers += 1;
    }
    out += ",\"counts\":{\"bones\":" + json::integer(static_cast<long long>(result.candidates.size()) - controllers) +
           ",\"controllers\":" + json::integer(controllers) +
           ",\"pickable\":" + json::integer(static_cast<long long>(result.pickable_count)) +
           ",\"hits\":" + json::integer(static_cast<long long>(result.hit_count)) + "}";
    out += ",\"candidates\":" + pick_candidates_json(result.candidates);
    out += ",\"decision\":{\"hit\":" + std::string(result.decision.hit ? "true" : "false") +
           ",\"bone\":" + json::integer(result.decision.bone) + ",\"name\":" + json::quote(result.decision.name) +
           ",\"controller\":" + json::quote(result.decision.controller) +
           ",\"shape\":" + json::quote(marker_shape_name(result.decision.shape)) +
           ",\"source\":" + json::quote(result.decision.source);
    out += ",\"t\":";
    out += (result.decision.t >= 0.0f) ? json::number(result.decision.t) : std::string("null");
    out += ",\"pixel_distance\":" + json::number(result.decision.pixel_distance);
    out += ",\"marker_reach\":" + json::number(result.decision.marker_reach);
    out += "}";
    out += ",\"error\":" + json::quote(result.error);
    out += "}";
    return out;
}

}
}
