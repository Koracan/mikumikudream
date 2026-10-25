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

constexpr float kBonePickRadius = 0.4f;

bool viewport_pixel_ray(const CameraParameters &camera, float aspect, int width, int height, float px, float py,
                        Ray *out, std::string *error);

bool ray_capsule_hit(const Ray &ray, const Vec3 &a, const Vec3 &b, float radius, float *t);
bool ray_aabb_hit(const Ray &ray, const Vec3 &mn, const Vec3 &mx, float *t);

//  视口里操作得动的那一根骨：可见、可操作，且不是物理骨骼（挂在动态刚体上的宿主骨由物理驱动，人挪它不算数）。
//  骨骼叠加层画哪几根与视口点得中哪一根读的是这一处，于是"画出来的"与"点得到的"永远是同一组骨；
//  结构视图不读它：要选一根被滤掉的骨，走那条路。
bool the_bone_can_be_handled(const ModelInstance &model, std::size_t bone);

struct PickCandidate {
    int bone = -1;
    std::string name;
    bool pickable = false;
    Vec3 head, tail;
    float radius = kBonePickRadius;
    std::size_t influence = 0;
    bool has_bounds = false;
    Vec3 bounds_min, bounds_max;
    float t_bone = -1.0f;
    float t_bounds = -1.0f;
};

struct PickDecision {
    bool hit = false;
    int bone = -1;
    std::string name;
    std::string source;
    float t = -1.0f;
};

PickDecision decide_pick_core(const std::vector<PickCandidate> &candidates, int dropped);

struct PickInjection {
    bool ignore_bounds = false;
    bool nearest_bone = false;
    bool active() const { return ignore_bounds || nearest_bone; }
};
PickInjection pick_injection_from_environment(std::string *warn_line);

struct PickResult {
    bool ok = false;
    std::string error;
    std::string violation;
    float px = 0.0f, py = 0.0f;
    int width = 0, height = 0;
    float aspect = 1.6f;
    float radius = kBonePickRadius;
    Ray ray;
    CameraParameters camera;
    std::vector<PickCandidate> candidates;
    std::size_t pickable_count = 0;
    std::size_t hit_count = 0;
    PickDecision decision;
    PickInjection injection;
};

PickResult pick_bone(const Scene &scene, const ModelEvaluation &eval, const CameraParameters &camera, int width,
                     int height, float px, float py, float radius);

std::string pick_result_json(const PickResult &result);

std::string pick_candidates_json(const std::vector<PickCandidate> &candidates);

}
}
