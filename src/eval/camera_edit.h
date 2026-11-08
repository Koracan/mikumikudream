#pragma once

#include "core/scene.h"
#include "eval/motion_edit.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"

#include <string>
#include <vector>

namespace mmdm {

//   写回缝里那一条算子的名字（与 motion_set_key / motion_set_morph_key 同一族）：会话那一面的门叫
//   camera_set_key，它借的是这一条。
constexpr const char *kCameraSetKeyOperatorName = "motion_set_camera_key";

//   一条镜头键的一笔：这一次写下去的是哪一帧的整键（六个数一起），以及这一帧原来有没有键、那一条是什么。
//   它是场景的，不挂任何一份模型：镜头轨属于场景。
struct CameraKeyEdit {
    FrameIndex frame = 0;
    Vec3 look_at;
    Vec3 angle;
    float distance = 0.0f;
    float fov_degrees = 30.0f;
    bool perspective = true;
};

//   一条镜头键的撤销项：哪一帧、那一条键原来站在轨道上的第几个位置、原来那一份是什么。位置也记下来，
//   因为工程文件按轨道顺序写盘：撤销放回去的必须是原来那一个位置上的那一条。
struct CameraKeyRestore {
    FrameIndex frame = 0;
    std::size_t index = 0;
    bool record_present = false;
    CameraKeyframe record;
};

//   场景的镜头轨上一条键的写入口：同帧已有则整条替换（含六条曲线），没有则按帧序插入。
//   视场角落成整数度、六条曲线取 VMD 的线性 —— 两条都是写者的事，窗口与脚本各说各的六个数。
EditOutcome apply_camera_key_edit(InteractionContext &ctx, const CameraKeyEdit &edit);
bool apply_camera_key_restore(std::vector<CameraKeyframe> &keys, const CameraKeyRestore &restore, std::string &error);

//   一条键在不在这一帧、在的话是第几条：写者与还原读同一处（轨道允许同帧多条，写者按名拒绝）。
std::vector<std::size_t> camera_keys_at(const std::vector<CameraKeyframe> &keys, FrameIndex frame);

std::string camera_key_text(const CameraKeyframe &key);

Operator make_camera_set_key_operator();

}
