#pragma once

import mmdm.types;
import mmdm.math;
import mmdm.edit;
import mmdm.model;
#include "core/camera.h"
#include "core/gesture_override.h"
#include "eval/ik_apply.h"
#include "eval/ik_chains.h"
#include "eval/skeleton_evaluator.h"
#include "session/bone_overlay.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace session {

struct Ray {
    Vec3 origin;
    Vec3 direction;
};

bool viewport_pixel_ray(const CameraParameters &camera, float aspect, int width, int height, float px, float py,
                        Ray *out, std::string *error);

//  视口里操作得动的那一根骨：可见、可操作，且不是物理骨骼（挂在动态刚体上的宿主骨由物理驱动，人挪它不算数）。
//  骨骼叠加层画哪几根与视口点得中哪一根读的是这一处，于是"画出来的"与"点得到的"永远是同一组骨；
//  结构视图不读它：要选一根被滤掉的骨，走那条路。
bool bone_can_be_handled(const ModelAsset &asset, std::size_t bone);

//  能平移 / 能旋转：PMX 写在骨上的两个操作许可位。它们只说编辑面，求值、付与、IK、物理写回与 VMD 编码都不读，
//  所以"动作与物理真的动了这根骨"不因为这两位而改变。
bool bone_can_be_translated(const Bone &bone);
bool bone_can_be_rotated(const Bone &bone);

//  骨自己写下的那一根固定轴，方向在它的键空间里（没有写下它时是零向量）。旋转手势只许绕它转。
Vec3 fixed_axis_of(const Bone &bone);

//  数值输入打下去的那一份旋转折到骨自己写下的那一根轴上：q = swing * twist，留下绕那一根的 twist（写进键里
//  的那一份），丢掉的是 swing。没有写下固定轴的骨原样返回（applied=false，一个字节都不改）。这一处读的就是
//  fixed_axis_of 那一格，与旋转手势同一个事实；预览与落笔都从它这里拿旋转，于是两处是同一份旋转。
struct FixedAxisProjection {
    bool applied = false;
    Vec3 axis;                    // 键空间，单位向量；applied=false 时是零向量
    Quat rotation;                // 折算之后写下去的那一份（applied=false 时就是给进来的那一份）
    double kept_degrees = 0.0;    // 留下的 twist：绕那一根转了多少
    double dropped_degrees = 0.0; // 丢掉的 swing：原样写下去会偏出那一根多少
};
FixedAxisProjection project_onto_fixed_axis(const Bone &bone, const Quat &rotation);

//  这一门手势对这一根骨成不成立：平移读"能平移"、旋转读"能旋转"，旋转还要绕 key_axis 那一根（键空间；
//  零向量 = 这一次手势没点名轴，谁都可以）。骨写下了固定轴而这一根不是同一条线时不成立。两条手势入口与属性
//  面板的数值输入都从这里问，视口点选不问它（它读的是上面那条可操作，一根骨可以既点得中又不能平移）。
bool gesture_applies_to(const Bone &bone, bool gesture_rotates, const Vec3 &key_axis = Vec3{});
//  它不成立的时候是哪一条说的：骨自己写下的位，还是骨只绕它自己写下的那一根轴转。
enum class GestureScope { Applies, BitsSayNo, AnotherAxis };
GestureScope gesture_scope_of(const Bone &bone, bool gesture_rotates, const Vec3 &key_axis);

//  叠加层的事实：画出来的骨就是上面那一组（同一处过滤），形状、颜色与尺寸由 session/bone_overlay.h 说。
//  selected 与 main 是骨架里的号；不在这一层里的那几根不算标成选中，主选中也一样。
//  非骨控制器也在这份事实里（它自成一档形状）：位置是它这一帧的世界位置，手势候选压过键。
//  链条的静态事实来自计划那一份（控制器站在哪、哪些骨是链上骨），nullptr = 这份模型没有可读的计划。
values::BoneOverlayFacts bone_overlay_facts_of(int model_identity, const ModelAsset &asset, const MotionValue &motion,
                                               const IkChainPlan *plan, const ModelEvaluation &evaluation,
                                               FrameIndex frame, const GestureOverride &candidate,
                                               const std::vector<int> &selected, const std::string &selected_controller,
                                               int main, const HangingWorld *hanging = nullptr);

struct PickCandidate {
    //  骨那一档：骨架里的号；控制器那一档是 -1，名字在 controller 那一格。
    int bone = -1;
    std::string name;
    //  非骨控制器：名字非空时这条候选是它（拾取命中的就是它，不是某根骨）。
    std::string controller;
    //  画出来的那块形状：与叠加层读的是同一处定义（session/bone_overlay.h）。
    values::BoneMarkerShape shape = values::BoneMarkerShape::Circle;
    //  候选在这一张表里的序：深度与像素距离都一样时按它定胜负（骨的号与它同序）。
    int sequence = 0;
    bool pickable = false;
    Vec3 joint;
    //  这一根骨的标记在屏幕上有多大（视口像素，与画那一份读的是同一个数）与它的中心：拾取判的就是这两个，
    //  不再去投影世界里那一圈轮廓。
    float marker_radius = 0.0f;
    Vec2 marker_center;
    float marker_reach = 0.0f;
    bool inside = false;
    float pixel_distance = 0.0f;
    //  沿射线到关节的参数与相机空间深度：重叠的标记里取深度小的那一根。
    float t = -1.0f;
    float depth = 0.0f;
};

struct PickDecision {
    bool hit = false;
    int bone = -1;
    std::string name;
    //  命中的是一个非骨控制器（名字即身份），bone 那一格是 -1。
    std::string controller;
    values::BoneMarkerShape shape = values::BoneMarkerShape::Circle;
    //  候选的序（深度与像素距离都一样时按它定胜负）。
    int sequence = -1;
    std::string source;
    float t = -1.0f;
    float pixel_distance = 0.0f;
    float marker_reach = 0.0f;
};

PickDecision decide_pick_core(const std::vector<PickCandidate> &candidates);

struct PickResult {
    bool ok = false;
    std::string error;
    float px = 0.0f, py = 0.0f;
    int width = 0, height = 0;
    float aspect = 1.6f;
    Ray ray;
    CameraParameters camera;
    std::vector<PickCandidate> candidates;
    std::size_t pickable_count = 0;
    std::size_t hit_count = 0;
    PickDecision decision;
};

//  相机图形里那个注视点圆点：投影后的圆心加它的像素半径（与画它读的是同一处尺寸声明）。
//  半径是屏幕常数，所以它不读远近，也不读选中项。
struct CameraGazePick {
    bool ok = false;
    std::string error;
    bool inside = false;
    Vec2 centre;
    float radius = 0.0f;
    float pixel_distance = 0.0f;
};

//  view_camera 是视口正看着的那台（它把世界投影到像素上）；look_at 是场景相机的注视点（圆点画在哪儿）。
//  这两条是那个圆点的全部事实：一个像素（投影）与一个半径（尺寸声明），画它的、点它的与读它的都是这里。
bool camera_gaze_pixel(const CameraParameters &view_camera, const Vec3 &look_at, int width, int height, Vec2 *centre,
                       std::string *error);
CameraGazePick pick_camera_gaze(const CameraParameters &view_camera, const Vec3 &look_at, int width, int height,
                                float px, float py);

//  拾取只认"画出来的那个标记"：投影后的圆心加它的像素半径，于是点哪个标记就选哪根骨。它不读选中项：
//  标记的尺寸与颜色都不随选中变，谁来点都一样。控制器那几条读的是叠加层画的同一份计划。
PickResult pick_bone(int model_identity, const ModelAsset &asset, const MotionValue &motion,
                     const PlannedControllers &planned, const ModelEvaluation &eval, const CameraParameters &camera,
                     int width, int height, float px, float py, FrameIndex frame, const GestureOverride &candidate,
                     const HangingWorld *hanging = nullptr);

}
}
