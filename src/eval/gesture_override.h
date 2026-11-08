#pragma once

#include "core/model_asset.h"
#include "eval/camera.h"
#include "eval/math.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

//   一条手势在一根骨上的候选姿态：拖动与数值输入期间，求值在动作之后、IK 与付与之前把它叠到那一根骨上，
//   于是子骨、付与与 IK 都跟着重解。它改的是求值读什么，不是编辑数据（不进撤销栈、不进工程文件、导出里看不见）。
struct GestureOverrideBone {
    BoneIndex bone = -1;
    bool has_translation = false;
    Vec3 translation;
    bool has_rotation = false;
    Quat rotation;

    bool holds() const { return bone >= 0 && (has_translation || has_rotation); }
};

//   一条手势在一个非骨控制器上的候选值：与控制器键同义（父骨空间里相对捕获位置 rest 的偏移与它自己的旋转）。
//   骨型控制器不走这一格 —— 它的值是那根骨的键，候选就是那条骨上的候选（0029：值按名字落一处）。
//   这一档不参与求值器的 FK 通道：控制器不是骨，读它的是求值之后、蒙皮之前的那一半（eval/ik_apply.h）。
struct GestureOverrideController {
    std::string name;
    bool has_position = false;
    Vec3 position;
    bool has_rotation = false;
    Quat rotation;

    bool holds() const { return !name.empty() && (has_position || has_rotation); }
};

//   一条手势在一个形态上的候选权重：与形态键同义（一帧一个 0..1 的数，没有插值曲线）。
//   求值在动作之后、形变之前读它，于是拉着权重看到的画面就是那一帧按键算出来的画面。
struct GestureOverrideMorph {
    std::string name;
    float weight = 0.0f;

    bool holds() const { return !name.empty(); }
};

//   一条手势在场景相机上的候选取景：整台 MMD 相机（注视点、角度、距离、视场角、透视），与键同义。
//   装配、拾取与叠加层读的是它盖在镜头轨上的那一份，所以画面上没有第二处相机。
struct GestureOverrideCamera {
    bool held = false;
    CameraParameters camera;

    bool holds() const { return held; }
};

//   一次拖拽动的是选中的那一组骨（或者那一个控制器）：每份一处键空间的候选值（同一个世界增量各按自己的父骨换算）。
//   候选属于一个模型：两个模型的同号骨不是同一根骨，所以"这一份候选是谁的"由模型回答，求值与每一处读数都问这里。
//   场景相机不走这一句：它不是任何一份模型的（一份场景一台，镜头轨属于场景），所以"这一份候选是谁的"这个问题
//   它答的是"这份场景的"；读它的那一处问 camera_at()，不问 belongs_to。
struct GestureOverride {
    std::size_t model = 0;
    std::vector<GestureOverrideBone> bones;
    std::vector<GestureOverrideController> controllers;
    std::vector<GestureOverrideMorph> morphs;
    GestureOverrideCamera camera;

    //   The one place that answers "is this candidate this model's": the evaluator and every reading ask here.
    bool belongs_to(std::size_t which) const { return which == model; }

    bool holds() const {
        if (camera.holds())
            return true;
        for (const GestureOverrideBone &entry : bones) {
            if (entry.holds())
                return true;
        }
        for (const GestureOverrideController &entry : controllers) {
            if (entry.holds())
                return true;
        }
        for (const GestureOverrideMorph &entry : morphs) {
            if (entry.holds())
                return true;
        }
        return false;
    }

    const GestureOverrideMorph *morph_at(const std::string &name) const {
        for (const GestureOverrideMorph &entry : morphs) {
            if (entry.name == name)
                return &entry;
        }
        return nullptr;
    }

    void put_morph(const GestureOverrideMorph &entry) {
        for (GestureOverrideMorph &existing : morphs) {
            if (existing.name == entry.name) {
                existing = entry;
                return;
            }
        }
        morphs.push_back(entry);
    }

    const GestureOverrideController *controller_at(const std::string &name) const {
        for (const GestureOverrideController &entry : controllers) {
            if (entry.name == name)
                return &entry;
        }
        return nullptr;
    }

    void put_controller(const GestureOverrideController &entry) {
        for (GestureOverrideController &existing : controllers) {
            if (existing.name == entry.name) {
                existing = entry;
                return;
            }
        }
        controllers.push_back(entry);
    }

    const GestureOverrideBone *at(BoneIndex bone) const {
        for (const GestureOverrideBone &entry : bones) {
            if (entry.bone == bone)
                return &entry;
        }
        return nullptr;
    }

    const GestureOverrideCamera *camera_at() const { return camera.held ? &camera : nullptr; }

    void put_camera(const GestureOverrideCamera &entry) { camera = entry; }

    void put(const GestureOverrideBone &entry) {
        for (GestureOverrideBone &existing : bones) {
            if (existing.bone == entry.bone) {
                existing = entry;
                return;
            }
        }
        bones.push_back(entry);
    }
};

}
