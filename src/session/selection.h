#pragma once

#include "core/scene.h"
#include "eval/camera.h"
#include "eval/math.h"
#include "eval/skeleton_evaluator.h"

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

struct PickCandidate {
    int bone = -1;
    std::string name;
    bool pickable = false;
    Vec3 joint;
    //  这一根骨的标记有多大（MMD 单位）与它在屏幕上的中心、伸手范围（像素）：三个数都来自画那一份。
    float marker_radius = 0.0f;
    Vec2 marker_center;
    float marker_reach = 0.0f;
    bool inside = false;
    //  选中那一根的标记画得更大；那个更大的圈只在没有别的骨自己的标记盖住这个像素时才可拾。
    bool inside_normal = false;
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
    int selected_bone = -1;
    Ray ray;
    CameraParameters camera;
    std::vector<PickCandidate> candidates;
    std::size_t pickable_count = 0;
    std::size_t hit_count = 0;
    PickDecision decision;
    PickInjection injection;
};

PickResult pick_bone(const Scene &scene, const ModelEvaluation &eval, const CameraParameters &camera, int width,
                     int height, float px, float py, const std::vector<int> &selected_bones, int main_bone);

std::string pick_result_json(const PickResult &result);

std::string pick_candidates_json(const std::vector<PickCandidate> &candidates);

}
}
