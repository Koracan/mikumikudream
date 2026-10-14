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

// 失败（投影矩阵退化：m[0] 或 m[5] 为 0）时返回 false + error 点名，不产生 nan 射线。
bool viewport_pixel_ray(const CameraParameters &camera, float aspect, int width, int height,
                        float px, float py, Ray *out, std::string *error);


bool ray_capsule_hit(const Ray &ray, const Vec3 &a, const Vec3 &b, float radius, float *t);
bool ray_aabb_hit(const Ray &ray, const Vec3 &mn, const Vec3 &mx, float *t);

struct PickCandidate {
    int bone = -1;
    std::string name;
    bool pickable = false;        // 资产标志：visible && user_handleable
    Vec3 head, tail;              // 世界（场景世界）
    float radius = kBonePickRadius;
    std::size_t influence = 0;    // 权重指向该骨、且权重 > 0 的顶点数
    bool has_bounds = false;
    Vec3 bounds_min, bounds_max;  // 世界 AABB（has_bounds 为假时无意义）
    float t_bone = -1.0f;         // -1 = 该判据没命中
    float t_bounds = -1.0f;
};

struct PickDecision {
    bool hit = false;
    int bone = -1;
    std::string name;
    std::string source;           // "bone" / "bounds" / ""（未命中）
    float t = -1.0f;
};

PickDecision decide_pick_core(const std::vector<PickCandidate> &candidates, int dropped);

struct PickInjection {
    bool ignore_bounds = false;   // $MMDM_PICK_IGNORE_BOUNDS=1
    bool nearest_bone = false;    // $MMDM_PICK_NEAREST_BONE=1
    bool active() const { return ignore_bounds || nearest_bone; }
};
PickInjection pick_injection_from_environment(std::string *warn_line);

struct PickResult {
    bool ok = false;              // 跑得起来（射线 / 候选集都建出来了）
    std::string error;            // 非空 = 跑不起来（点名）
    std::string violation;        // 非空 = 跑起来了但判定不自洽（注入命中）—— 调用方要判红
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

PickResult pick_bone(const Scene &scene, const ModelEvaluation &eval, const CameraParameters &camera,
                     int width, int height, float px, float py, float radius);

std::string pick_result_json(const PickResult &result);

std::string pick_candidates_json(const std::vector<PickCandidate> &candidates);

}  // namespace gui
}  // namespace mmdm
