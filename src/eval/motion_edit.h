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
//   * ★ 票 37：模型自带 IK 解出来的链节骨 ⇒ 点名拒绝（**结构性判定**，不是数值比较）★
//     判据：该骨在**这一帧**的**局部旋转**里有「该帧使能的模型自带 IK」的贡献 ——
//     即 骨 ∈ joints(b) 且 b 在该帧开着（skeleton_evaluator.cpp:261-265：local = ik*(anim*base)*append），
//     或者骨的**付与量**里混进了链节的 ik_rotate（skeleton_evaluator.cpp:310）。数据源只有三处既有实现：
//     PMX 的 BoneIk（core/scene.h:65）、BoneAppend（core/scene.h:55）、MotionSampler 的 ik_enabled
//     （motion_sampler.h:60：没有表示枠记录的骨默认 1 = 开）。**故意不判** pose.rotate != pose.anim_rotate：
//     那条对付与/骨形態骨同样成立，而那些骨的键是承载得住的（consumers 自己重算 append）⇒ 拿它当拒绝条件会过拒
//     （票 19 的裁决）。**位置与旋转分开**：只给 --translation ⇒ 允许（IK 只给链节贡献**局部旋转**；平移 =
//     静置 + 动画平移 + 付与平移，键承载得住），并在 EditOutcome::note 里说明；给了 --rotation ⇒ 拒绝。
//     Delete 没有分量可拆（一条记录同时带平移与旋转）⇒ 一律拒绝（理由写进拒绝文本）。
#pragma once

#include "core/scene.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"   // Operator（恢复算子的工厂声明；见文件末尾）

#include <string>

namespace mmdm {

struct EditOutcome {
    bool ok = false;
    bool refused = false;
    std::string message;        // 拒绝时非空（点名：谁、期望什么、实际拿到什么）
    // ★ 票 17：载荷从 BoneKeyEditRecord 换成 EditDelta（异构 delta 里的一条）★
    // 一次编辑 = **恰好一条** delta；no-op 时 changed=false（delta 里各格仍然是那次调用的事实）。
    EditDelta delta;            // changed=true 时有效
    bool changed = false;
    // 三个**派生**读法（唯一的来源是 delta 里那两格 bool —— 不许在别处再判一次）：
    //   inserted = 编辑前没有、编辑后有；removed = 编辑前有、编辑后没有；replaced = 两头都有。
    bool inserted() const { return !delta.bone.had_key && delta.bone.has_key; }
    bool removed() const { return delta.bone.had_key && !delta.bone.has_key; }
    bool replaced() const { return delta.bone.had_key && delta.bone.has_key; }
    // ★ 票 37 ★：**允许**但要说明的那一条事实（当前只有一种：链节骨在 IK 开着的那一帧上只给了
    // --translation）。空 = 没有要说的。两条入口把它原样打进日志（它是判据的一部分，不是装饰）。
    std::string note;
};

// ★ 唯一的编辑核心 ★（execute 与 invoke 都只调它，没有第二条写路径）
EditOutcome apply_bone_key_edit(InteractionContext& ctx, BoneKeyEditKind kind, const BoneKeyEdit& edit);

// ★ 票 17：**唯一的恢复核心**（ADR-0012 —— 撤销 = 把编辑数据按记录原样恢复，由算子动词做）★
//
// 它**只走**交互入口（算子 motion_restore_record 的 execute 位留空 ⇒ CLI 给既有的 NoExecute rc=3）。
// 语义表写在 operators/interaction_context.h 的 BoneKeyRestore 上（那份是**承诺**，这里是实现）。
// 为什么恢复也走**算子**而不是宿主直接写 Scene：ADR-0007 的「变了 ⇒ 算子成功跑过」这条守卫是
// 承重的（票 33 用它抓出绕开缝的直接写），撤销不许绕开它。
EditOutcome apply_bone_key_restore(InteractionContext& ctx, const BoneKeyRestore& restore);

// 恢复算子的**稳定名字**（拒绝文本/日志用它；名字一旦公开就是兼容性承诺）。
constexpr const char* kMotionRestoreRecordOperatorName = "motion_restore_record";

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

// 恢复算子的**工厂**（ADR-0012 的算子面：motion_restore_record 只走 invoke）。
// 声明放这里（而不是 operators/registry.h）：它只有**一处**使用者 —— 本 .h/.cpp 那一对的注册点；
// 注册表头里的那三个工厂是"别人也要造"的算子，本算子不是。
Operator make_motion_restore_record_operator();

}  // namespace mmdm
