#pragma once

#include "core/scene.h"
#include "eval/math.h"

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

//   一次拖拽动的是选中的那一组骨：每根骨一份键空间的候选值（同一个世界增量各按自己的父骨换算）。
struct GestureOverride {
    std::vector<GestureOverrideBone> bones;

    bool holds() const {
        for (const GestureOverrideBone &entry : bones) {
            if (entry.holds())
                return true;
        }
        return false;
    }

    const GestureOverrideBone *at(BoneIndex bone) const {
        for (const GestureOverrideBone &entry : bones) {
            if (entry.bone == bone)
                return &entry;
        }
        return nullptr;
    }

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
