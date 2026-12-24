#pragma once

import mmdm.types;
import mmdm.math;
import mmdm.edit;
import mmdm.model;
#include "core/gesture_override.h"
#include "eval/binding_chain.h"
#include "eval/ik_chains.h"
#include "eval/ik_readings.h"
#include "eval/internal_ik.h"
#include "eval/skeleton_evaluator.h"

#include <string>
#include <vector>

namespace mmdm {

//   Where the nodes of one model stand when they hang on a bone of another model: the world of that bone, read off the
//   pose a caller passes - the evaluation the half answers in, so a chain a layer later than the model it hangs on
//   starts from what that model's half already wrote. A node that hangs on nothing is read the way it always was.
struct HangingWorld {
    const std::vector<ModelEvaluation> *published = nullptr;
    const BindingChain *plan = nullptr;
    std::size_t model = 0;

    //   The bindings one pose table carries: the plan is the one that table was solved from, so a caller holding both
    //   names them once here and reads every node it has in hand off that answer.
    static HangingWorld of(const std::vector<ModelEvaluation> &published, const SkeletonEvaluator &machine,
                           std::size_t model);

    //   The world one controller stands in, by the name its chain plan gives it.
    bool world_of_controller(const std::string &node, Mat4 *out) const;
    //   The world one bone stands in, by its index. Both answer "the bone it hangs on", and both say false for a node
    //   this frame hangs on nothing - the read and the write side of a value ask these two and nothing else.
    bool world_of_bone(BoneIndex bone, Mat4 *out) const;
};

//  「这一帧的目标在哪」只有一处：控制器名 -> 世界位置。手势候选压过键（拖动期间画面跟的是手上那一份），
//  非骨控制器按捕获骨的世界变换把它捕获的 rest 与键上的偏移搬到世界，骨型控制器就是那根骨的头。
//  A candidate pose names the model it belongs to by the number the edit data gives it, not by the slot it happens to
//  stand in: that number is what the two doors below take, and a slot passed here would silently drop the candidate.
//   A controller that hangs on a bone of another model stands in that bone's space, so a caller that has this frame's
//   bindings in hand passes them and reads the one answer the pose itself was solved from; nullptr reads the controller
//   where its own capture bone puts it.
bool controller_world_position(int model_identity, const ModelAsset &asset, const MotionValue &motion,
                               const PlannedControllers &planned, const std::vector<BonePose> &bones, FrameIndex frame,
                               const GestureOverride &candidate, const std::string &name, Vec3 *out,
                               IkTurn *out_turn = nullptr, const HangingWorld *hanging = nullptr);

inline bool controller_world_position(int model_identity, const ModelAsset &asset, const MotionValue &motion,
                                      const PlannedControllers &planned, const ModelEvaluation &evaluation,
                                      FrameIndex frame, const GestureOverride &candidate, const std::string &name,
                                      Vec3 *out, IkTurn *out_turn = nullptr, const HangingWorld *hanging = nullptr) {
    return controller_world_position(model_identity, asset, motion, planned, evaluation.bones, frame, candidate, name,
                                     out, out_turn, hanging);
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
//   与它并排，两个方向不会各算一套。住处所在的那个空间由同一个读者回答：挂在别的模型的骨上时它站在那根骨上，
//   于是它自己的 rest 偏移（捕获骨的捕获位置、骨相对父骨的位移）不进这一格——零偏移就贴在父骨上。
bool ik_value_landing_at(const ModelAsset &asset, const ModelEvaluation &evaluation, const IkValuePlace &place,
                         const Vec3 &world, Vec3 *out, std::string &error, const HangingWorld *hanging = nullptr);

//   Where a value written in that place puts its controller: ik_value_landing_at the other way round, in the same space
//   and with the same rest term, so a point that is written out and read back lands on the point it started from.
bool ik_value_world_of(const ModelAsset &asset, const ModelEvaluation &evaluation, const IkValuePlace &place,
                       const Vec3 &value, Vec3 *out, std::string &error, const HangingWorld *hanging = nullptr);

//   The half of a frame the controller's chains drive: every constraint a controller sources, whose goal carries a
//   value on this frame (its track extrapolates both ends, so a frame between two keys has one) and whose switch is on,
//   is solved on the pose. The links it turned get the world matrix the solver answered, the local that decomposes out
//   of it, and that local's translation and rotation - the cells a key writes - so every reader of the bone, the
//   picture and the bake alike, reads the chain.
//   The sampler is the evaluator's own (the one the beat already samples this model with); nullptr means this frame has
//   none to borrow, and the half then builds one and says so in its sampler_builds cell.
IkApplyReadings apply_controller_ik(const std::vector<IkConstraint> &constraints, int model_identity,
                                    const ModelAsset &asset, const MotionValue &motion,
                                    const PlannedControllers &planned, FrameIndex frame,
                                    const GestureOverride &candidate, ModelEvaluation &evaluation,
                                    const MotionSampler *sampler, const HangingWorld *hanging = nullptr);

}
