// 约束图 + 逐帧脏标记（票 08）：**惰性接管**的显式载体（ADR-0011）。
//
// 术语一律用 CONTEXT.md 的词：
//   * **约束图**：控制层到形变层的映射关系集合。本结构里的条目就是票 07 的**内部 IK 约束**
//     （`IkConstraint`，结构按任意链设计）；将来票 10 会把付与/轴限制那几条也放进来。
//   * **FK↔IK 匹配 / 快照**：把一个 FK 姿态解成 IK 目标。转换（fk_to_ik）只建立约束、**一个字节的
//     FK 值都不改写**；只有用户真正动过某帧的目标，那一帧才被**接管**（标脏）。
//   * **塌陷**：把「模型 + 动作 + 约束图」变成纯 FK 关键帧的等价变换（collapse 算子）。
//
// ★ 「未触碰」的**定义**（写死在这里，别处不许改口径）★
//   脏标记是**逐帧**的：`takeover` 列出**哪一帧**被接管。**转换之后它必须是空的**（没有任何一帧被
//   触碰）—— 于是「转换 → 立刻塌陷」把源动作逐字节抄回去（ADR-0011 的验收），而「只动一帧的目标」
//   只让那一帧（或它所在的那一段）变。逐帧而不是逐段/逐链，是因为「用户拖了一下帧 12 的脚踝」这句
//   话里的粒度就是帧；段/链的粒度会让「其余帧逐位不变」变成一句无法直接断言的话。
//
// ★ 它只活在**工程内**（ADR-0010）★
//   本结构不进 PMX、不进 VMD、不进导出面：唯一持久化形态是 `ik_constraint_graph_to_text()` 的那份
//   文本（.ikgraph），而那份文本**删掉之后交付物不变**——`collapse` 没有 `--bindings` 时把源动作
//   原样塌陷出来（tests/test_08b_fk_to_ik_snapshot.py 把这条钉成断言）。
#pragma once

#include "core/scene.h"
#include "eval/internal_ik.h"

#include <string>
#include <vector>

namespace mmdm {

// 一帧的接管标记。「接管」= 这一帧的链由约束图驱动、塌陷时要写回解算结果。
// 目标点（目标的来源）：
//   * has_goal == false：**快照语义** —— 目标点 = 该帧末端骨的世界位置（ADR-0011 的
//     「把 IK 目标放在末端当前位置」）。解算因此从源姿态出发、一步不动（逐位守得住 ADR-0011）。
//   * has_goal == true：用户动过这一帧的目标（ik_takeover --goal）。
struct IkTakeoverFrame {
    FrameIndex frame = 0;
    bool has_goal = false;
    Vec3 goal;   // 显式目标（模型空间的世界坐标，MMD 单位）
};

// 约束图 + 逐帧脏标记。**可序列化、可断言**（票 08 的设计约束 1）。
struct IkConstraintGraph {
    std::string model_name;                  // 建档时的模型名（回读时对账）
    std::size_t model_bone_count = 0;        // 建档时的骨数（回读时对账）
    std::vector<IkConstraint> constraints;   // 约束图的条目（票 07 的内部 IK 约束）
    std::vector<IkTakeoverFrame> takeover;   // 逐帧脏标记（**升序、去重**；转换之后为空）

    bool covered(FrameIndex frame) const;
    const IkTakeoverFrame* takeover_of(FrameIndex frame) const;
    // 标脏（幂等）：已有该帧则更新目标。返回值只用于链式调用。
    void mark(FrameIndex frame, bool has_goal, const Vec3& goal);
};

// 建档：把模型的身份（名字 + 骨数）记进图里，供回读时对账。
void ik_constraint_graph_capture_model(IkConstraintGraph& graph, const ModelInstance& model);

// 序列化（确定性：无时间戳、无随机数、无路径；同一图两次调用逐字节相同）。
// 文本格式固定，见 .cpp 顶部的格式说明。UTF-8、LF。
std::string ik_constraint_graph_to_text(const IkConstraintGraph& graph);

// 解析（**严格**）：未知键、缺键、数字格式错、重复键一律失败并给出人话。
// 静默忽略一个 typo 的 takeover.0.frame= 会让验收变成假绿，所以这里宁可拒绝。
bool ik_constraint_graph_from_text(const std::string& text, IkConstraintGraph& graph, std::string& error);

// 与模型对账：模型名 / 骨数 / 每个末端骨与链节骨的**名字**必须与建档时一致。
// 对不上就拒绝 —— 把 A 的约束图套到 B 上会静默改坏 B 的动作，那是本项目最不能接受的一类事故。
bool ik_constraint_graph_matches_model(const IkConstraintGraph& graph, const ModelInstance& model,
                                       std::string& error);

// --limits 的文本规格（**度**）→ 约束里逐节的限位盒：分号分隔的 'bone=lx,ly,lz,ux,uy,uz'（三个下界
// 再三个上界）或 'bone=off'。语法与 internal_ik 算子的 --limits **逐字相同**（同一件事一份实现：
// 三处各解析一遍必然漂）。限位盒属于链节 —— 点名不在链上的骨一律失败（否则那个盒子永不生效）。
bool ik_parse_limits(const DeformSkeleton& skeleton, const std::string& spec, IkConstraint& constraint,
                     std::string& error);

// 约束图里被约束影响到的骨集合：每个链节的**子树**（CCD 绕链节原点刚性旋转整棵子树）。
// 塌陷写回、模型自带 IK 的冲突判定、自检的对账范围都用它，只有一份实现。
std::vector<BoneIndex> ik_constraint_affected_bones(const DeformSkeleton& skeleton,
                                                    const std::vector<IkConstraint>& constraints);

}  // namespace mmdm
