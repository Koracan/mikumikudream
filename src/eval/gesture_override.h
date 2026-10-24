#pragma once

#include "core/scene.h"
#include "eval/math.h"

namespace mmdm {

//   一条手势的候选姿态：拖动与数值输入期间，求值在动作之后、IK 与付与之前把它叠到那一根骨上，于是子骨、
//   付与与 IK 都跟着重解。它改的是求值读什么，不是编辑数据（不进撤销栈、不进工程文件、导出里看不见）。
struct GestureOverride {
    BoneIndex bone = -1;
    bool has_translation = false;
    Vec3 translation;
    bool has_rotation = false;
    Quat rotation;

    bool holds() const { return bone >= 0 && (has_translation || has_rotation); }
};

}
