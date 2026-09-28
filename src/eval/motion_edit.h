// 票 32：内存内动作编辑的**唯一核心**（execute 与 invoke 两条入口都只调它）。
//
// 语义（逐条对着票面写）：
//   * **插入或替换**「某骨在某帧」的那一条键；其余键、其余轨道、**扁平记录顺序**（票 25 的
//     BoneKeyframe::file_record）一个字节都不动 —— 核心只碰一个 BoneKeyframe 对象。
//   * 替换：只改**被点到的那几个分量**（平移 12 字节 / 旋转 16 字节）；另一个分量、4 条插值曲线、
//     file_record、raw_name_field、raw_interpolation **原样保留**。
//   * 插入：没给的分量取**该帧的采样值**（否则「只写旋转」会把平移清零）；4 条曲线按
//     **右邻 → 左邻 → 默认**（与 collapse_operator.cpp 的 write_link_key 同一条规则，
//     证据见 eval/motion_sampler.h 的「插值曲线归属」：曲线属于区间的右端点）；
//     file_record = -1（core/scene.h:357 的「不是从文件读来的」），raw_* 保持空
//     （= 由规范编码重建，io/vmd_file.h:58-67）。
//   * **拒绝 = 什么都没做**：ok=false + refused=true + message（点名），并且一个字节都没改、
//     一次 journal 都没调。拒绝的码由前端翻译（见 src/eval/motion_edit_operator.cpp 的说明）。
//   * **幂等**：同一条 Set 再来一次 ⇒ 数据已经等于参数值 ⇒ changed=false（写出的字节与上一次相同），
//     而且**不调 journal**（真的没改）。Delete 第二次是点名拒绝（没有键可删，而不是静默 rc=0）。
#pragma once

#include "core/scene.h"
#include "operators/interaction_context.h"

#include <string>

namespace mmdm {

struct EditOutcome {
    bool ok = false;
    bool refused = false;
    std::string message;        // 拒绝时非空（点名：谁、期望什么、实际拿到什么）
    BoneKeyEditRecord record;   // changed=true 时有效
    bool changed = false;
};

// ★ 唯一的编辑核心 ★（execute 与 invoke 都只调它，没有第二条写路径）
EditOutcome apply_bone_key_edit(InteractionContext& ctx, BoneKeyEditKind kind, const BoneKeyEdit& edit);

// 算子的稳定名字（拒绝文本与日志用它，别在别处再拼一份）。
const char* bone_key_edit_operator_name(BoneKeyEditKind kind);

// 四元数的口径（票 32 的有意识决定，**没有 MMD 真值支撑**）：
//   * |q| < 1e-6 ⇒ 退化，拒绝（点名模长）；
//   * ||q| - 1| > 1e-3 ⇒ **照写**，但打一条点名 WARN（说清模长与后果）；
//   * 永不静默归一化 —— 算子是「按你给的数字写」，不是「猜你想要什么」。
constexpr double kRotationDegenerateNorm = 1.0e-6;
constexpr double kRotationNormWarningDelta = 1.0e-3;
bool rotation_is_degenerate(const Vec4& q);
std::string rotation_norm_warning(const Vec4& q);

// 陈旧 max_frame 的点名（tech lead 裁决 D4）：max_frame 是**派生量**（VMD 里没有这个字段），
// 删掉末帧的键之后它不再等于真实末帧 ⇒ 会话的时间轴会偏长。核心**不重算它**（重算 = 改场景时间轴，
// 是第二件事），但必须**响亮**地报出来并说清该谁重算。返回空串 = 一致。
std::string stale_max_frame_warning(const Motion& motion, const Motion& camera_motion);

}  // namespace mmdm
