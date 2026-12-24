#pragma once

import mmdm.types;
import mmdm.math;
import mmdm.edit;
import mmdm.model;
#include "core/gesture_override.h"
#include "eval/ik_apply.h"
#include "eval/ik_chains.h"
#include "eval/internal_ik.h"
#include "eval/skeleton_evaluator.h"

#include <string>

namespace mmdm {

//  「画面这一份姿势成为目标」的那两格换算。控制器那一格值要的转是 ik_turn_of_value 的逆：一个值带着的转是它按父骨当前
//  朝向换到世界的那一份增量，所以「让末端停在画面这个朝向上」的那个世界增量要换回值所在的那个空间才写得进去。
Quat ik_value_of_turn(const Quat &turn, const Mat4 &parent_world);

//  这一帧这条链的位置解算自己会做掉多少转：姿态是链起始的那一份（链在这一帧还没有值时它就是画面这一份），目标是末端此刻
//  站的那个点，转不施加。目标那一格写进这个转的逆，链的解算就一根骨也不动地停在画面这一份朝向上。
//  解不出这条链时返回 false，理由写进 problem：那一帧本来就一个字都写不下去。
bool ik_turn_keeping_the_shown_pose(int model_identity, const ModelAsset &asset, const MotionValue &motion,
                                    const PlannedControllers &planned, const IkConstraint &constraint,
                                    const ModelEvaluation &pose, FrameIndex frame, const Vec3 &goal, Quat *out,
                                    std::string &problem, const HangingWorld *hanging = nullptr);

}
