#pragma once

import mmdm.types;
import mmdm.math;
#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

//  一条被看过一眼的约束：这一帧它有没有值、解出来是什么、残差是多少、写回了哪几根骨。
struct IkApplyEntry {
    std::string constraint;
    std::string controller;
    //  Which row of the pose table this entry was solved in: one model's reading is found by its own row, never by a
    //  name another instance of the same asset happens to share.
    std::size_t model = 0;
    //  This frame the controller's own track carries a value here (a track extrapolates its two ends, so a frame
    //  between two keys has one too, which is what makes a chain solve every frame a PMX IK bone does).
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

//   One model's readings folded into the frame's: every count is a sum, the residual is the worst one with the
//  constraint it belongs to, and the per-constraint entries are appended.
void fold_ik_readings(const IkApplyReadings &one, IkApplyReadings *into);

//  What a reading costs the cell that holds it: the entries with the texts they carry.
long long bytes_of_ik_readings(const IkApplyReadings &readings);

}
