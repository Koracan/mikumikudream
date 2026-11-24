#pragma once

#include "core/model_asset.h"
#include "core/gesture_override.h"
#include "eval/ik_chains.h"
#include "eval/internal_ik.h"
#include "eval/skeleton_evaluator.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

//  一条被看过一眼的约束：这一帧它有没有值、解出来是什么、残差是多少、写回了哪几根骨。
struct IkApplyEntry {
    std::string constraint;
    std::string controller;
    bool has_value = false;
    bool switched_off = false;
    bool applied = false;
    std::string outcome;
    float residual = 0.0f;
    //  解完之后那条链的末端在哪、目标在哪（世界坐标）：姿态与残差读的都是这两个点。
    Vec3 end;
    Vec3 goal;
    //  作者写的目标与末端到它的距离：夹只发生在解算里，这一格说的是作者拖到的那个地方。
    Vec3 requested_goal;
    float requested_distance = 0.0f;
    std::vector<std::string> bones;
    std::string problem;
};

//  求值之后、蒙皮之前那一半的读数。只解 source=kController 的那几条：
//  模型自带的链今天由求值器自己那套 PMX IK 解（同一帧不许解两遍）。
struct IkApplyReadings {
    bool ran = false;
    //   What this half paid for to say anything at all: the whole poses it copied, the samplers it built to read a
    //   controller, the controller values it sampled, and what the internal solver cost on the way (the hierarchies
    //   it built, the whole poses it copied). The solver's two cells belong to the constraints this half solved, not
    //   to the process.
    std::size_t pose_copies = 0;
    std::size_t sampler_builds = 0;
    std::size_t controller_samples = 0;
    std::size_t hierarchy_builds = 0;
    std::size_t internal_pose_copies = 0;
    std::size_t constraints = 0;
    std::size_t controller_sourced = 0;
    std::size_t without_a_value = 0;
    std::size_t switched_off = 0;
    std::size_t solved = 0;
    std::size_t refused = 0;
    //  这一帧解出来的最大残差（米）与它属于哪条约束：产品自报的那一格，与 internal_ik 的 residual 同义。
    float max_residual = 0.0f;
    std::string worst;
    std::vector<IkApplyEntry> entries;
};

//  一行读数：几条约束里有几条来自控制器、几条这一帧有值、解出几条、最大残差多少。
std::string ik_apply_text(const IkApplyReadings &readings);

//  「这一帧的目标在哪」只有一处：控制器名 -> 世界位置。手势候选压过键（拖动期间画面跟的是手上那一份），
//  非骨控制器按捕获骨的世界变换把它捕获的 rest 与键上的偏移搬到世界，骨型控制器就是那根骨的头。
//  A candidate pose names the model it belongs to by the number its document gives it, not by the slot it happens to
//  stand in: that number is what the two doors below take, and a slot passed here would silently drop the candidate.
bool controller_world_position(int model_identity, const ModelAsset &asset, const MotionValue &motion,
                               const PlannedControllers &planned, const std::vector<BonePose> &bones, FrameIndex frame,
                               const GestureOverride &candidate, const std::string &name, Vec3 *out,
                               IkTurn *out_turn = nullptr);

inline bool controller_world_position(int model_identity, const ModelAsset &asset, const MotionValue &motion,
                                      const PlannedControllers &planned, const ModelEvaluation &evaluation,
                                      FrameIndex frame, const GestureOverride &candidate, const std::string &name,
                                      Vec3 *out, IkTurn *out_turn = nullptr) {
    return controller_world_position(model_identity, asset, motion, planned, evaluation.bones, frame, candidate, name,
                                     out, out_turn);
}

//   一条链的目标（或极向量）住在哪：骨键里，还是它自己的一条控制器轨道里。捕获骨与捕获位置是计划那一份，
//   这一格只是把它带到写的那一侧去（读的那一侧读 read_controller_value 的同一份）。
struct IkValuePlace {
    bool in_a_bone = false;
    std::string name;
    std::string capture_bone;
    Vec3 rest;
};

//   让这个住处的世界点落在给定点上要写的值（骨键的平移 / 控制器键的偏移）：controller_world_position 的逆，
//   与它并排，两个方向不会各算一套。
bool ik_value_landing_at(const ModelAsset &asset, const MotionValue &motion, const ModelEvaluation &evaluation,
                         const IkValuePlace &place, const Vec3 &world, Vec3 *out, std::string &error);

//  求值之后、蒙皮之前的那一半：解 source=kController、这一帧目标有值、且这条链的开关在这一帧开着的
//  那几条约束，把解出来的链上骨旋转写进这一帧的姿态（写的是世界变换，蒙皮读的就是它）。
//   The sampler is the evaluator's own (the one the beat already samples this model with); nullptr means this
//   frame has none to borrow, and the half then builds one and says so in its sampler_builds cell.
IkApplyReadings apply_controller_ik(const std::vector<IkConstraint> &constraints, int model_identity,
                                    const ModelAsset &asset, const MotionValue &motion,
                                    const PlannedControllers &planned, FrameIndex frame,
                                    const GestureOverride &candidate, ModelEvaluation &evaluation,
                                    const MotionSampler *sampler);

}
