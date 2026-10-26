#pragma once

#include "core/scene.h"
#include "eval/camera.h"
#include "eval/math.h"
#include "eval/skeleton_evaluator.h"
#include "session/bone_overlay.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

struct Ray {
    Vec3 origin;
    Vec3 direction;
};

bool viewport_pixel_ray(const CameraParameters &camera, float aspect, int width, int height, float px, float py,
                        Ray *out, std::string *error);

//  视口里操作得动的那一根骨：可见、可操作，且不是物理骨骼（挂在动态刚体上的宿主骨由物理驱动，人挪它不算数）。
//  骨骼叠加层画哪几根与视口点得中哪一根读的是这一处，于是"画出来的"与"点得到的"永远是同一组骨；
//  结构视图不读它：要选一根被滤掉的骨，走那条路。
bool the_bone_can_be_handled(const ModelInstance &model, std::size_t bone);

//  叠加层的事实：画出来的骨就是上面那一组（同一处过滤），形状、颜色与尺寸由 session/bone_overlay.h 说。
//  selected 与 main 是骨架里的号；不在这一层里的那几根不算标成选中，主选中也一样。
BoneOverlayFacts bone_overlay_facts_of(const ModelInstance &model, const ModelEvaluation &evaluation,
                                       const std::vector<int> &selected, int main);

struct PickCandidate {
    int bone = -1;
    std::string name;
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
    std::string source;
    float t = -1.0f;
    float pixel_distance = 0.0f;
    float marker_reach = 0.0f;
};

enum class PickRule { Marker, MarkerCentre, NearestBone };

PickDecision decide_pick_core(const std::vector<PickCandidate> &candidates, PickRule rule);

struct PickInjection {
    bool ignore_marker = false;
    bool nearest_bone = false;
    bool active() const { return ignore_marker || nearest_bone; }
};
PickInjection pick_injection_from_environment(std::string *warn_line);

struct PickResult {
    bool ok = false;
    std::string error;
    std::string violation;
    float px = 0.0f, py = 0.0f;
    int width = 0, height = 0;
    float aspect = 1.6f;
    Ray ray;
    CameraParameters camera;
    std::vector<PickCandidate> candidates;
    std::size_t pickable_count = 0;
    std::size_t hit_count = 0;
    PickDecision decision;
    PickInjection injection;
};

//  拾取只认"画出来的那个标记"：投影后的圆心加它的像素半径，于是点哪个标记就选哪根骨。它不读选中项：
//  标记的尺寸与颜色都不随选中变，谁来点都一样。
PickResult pick_bone(const Scene &scene, const ModelEvaluation &eval, const CameraParameters &camera, int width,
                     int height, float px, float py);

std::string pick_result_json(const PickResult &result);

std::string pick_candidates_json(const std::vector<PickCandidate> &candidates);

}
}
