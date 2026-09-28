// 实例变换的**唯一**实现（票 05）。
//
// 为什么单独一个文件：CONTEXT.md 的阶段二 spec 要求「求值器、蒙皮、物理初值、dump 输出都经过这个
// transform，而且仓库里只有一套实现」（ADR-0010 的精神：不许有第二条「把模型挪过去」的路径）。
// 本文件提供：
//   * instance_transform_basis() —— 四元数归一化 + 展开成行主序 3x3（**全仓唯一的四元数→旋转矩阵**）；
//   * instance_transform_point() / _direction() / 逆 —— 语义 p_scene = R * p_model + T 的逐分量实现；
//   * instance_transform_parse() —— API 层（CLI flag / 算子参数）的文本规格解析与**拒绝表**：
//     非均匀缩放、未知实例号、坏字段名、坏元数、退化四元数一律在这里当场报错并返回一行点名信息，
//     绝不静默取平均/取 x/忽略字段。求值、物理、自检算子都调这一份，不存在第二份会漂的解析。
//
// 坐标系：MMD 左手系、Y-up、内部不做镜像（ADR-0008）。实例变换的数值照 MMD 坐标与单位收，
// 不做任何单位或坐标换算。
#pragma once

#include "core/scene.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

// 归一化后的旋转（行主序 3x3：rotation[row * 3 + col]）+ 平移。
// 求值侧用它拼 4x4、物理侧用它拼 btMatrix3x3，两边取的是**同一组**浮点值。
struct InstanceTransformBasis {
    float rotation[9] = {1.0f, 0.0f, 0.0f, 0.0f, 1.0f, 0.0f, 0.0f, 0.0f, 1.0f};
    Vec3 translation;
};

bool instance_transform_is_identity(const InstanceTransform& transform);

// 单位变换的返回必须是**精确**单位矩阵（1/0 逐位），这样 identity 路径与「不乘」逐位相同。
InstanceTransformBasis instance_transform_basis(const InstanceTransform& transform);

// p_scene = R * p_model + T（先旋转、再平移；绕模型自己的原点，语义写死在 scene.h 的注释里）。
Vec3 instance_transform_point(const InstanceTransform& transform, const Vec3& point);
// 方向量（法线、轴）只旋转、不平移。
Vec3 instance_transform_direction(const InstanceTransform& transform, const Vec3& direction);
// 逆变换：场景世界 → 模型空间（物理把刚体姿态写回姿态通道时用）。
Vec3 instance_transform_inverse_point(const InstanceTransform& transform, const Vec3& point);
Vec3 instance_transform_inverse_direction(const InstanceTransform& transform, const Vec3& direction);

// 一行文本（日志/JSON 用）：translation=(x, y, z) rotation=(x, y, z, w)
std::string instance_transform_text(const InstanceTransform& transform);

// 规格文本 → 每个实例的变换（transforms 按实例下标，长度 = instance_count；未提到的实例保持收到的原值
// —— 调用方一般传全零单位的向量进来）。
//
// 语法（一次给多个实例时用 `|` 分隔条目、条目内用 `;` 分隔字段、字段内用 `,` 分隔数字）：
//     <实例号>:t=x,y,z[;r=x,y,z,w][;s=x,y,z]    |    <实例号>:...
//   t = 平移（3 个数）  r = 旋转四元数（4 个数，(x, y, z, w)）  s = 缩放（3 个数，**只接受 (1,1,1)**）
//
// 返回空串 = 成功；否则返回**一行**人读信息（点名坏在哪里 + 后果）。给非空文本而 instance_count 为 0、
// 或文本为空、实例号越界、字段重名、条目重名、数字个数不对、非数字、缩放不等于 1（含非均匀）、
// 四元数长度为 0，全部返回错误 —— 调用方负责把它变成 rc≠0。
std::string instance_transform_parse(const std::string& text, std::size_t instance_count,
                                    std::vector<InstanceTransform>& transforms);

}  // namespace mmdm
