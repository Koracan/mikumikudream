// 票 32：交互会话上下文（ADR-0007 的 invoke 半）—— src/operators/registry.h 里那句
// 「struct InteractionContext;（只有前向声明）」的落地。
//
// ★ 所有权（本票最承重的一条）：**它只借用，不拥有** ★
//   * Scene 由**宿主会话**持有：
//       GUI  = gui/timeline.h 的 TimelineSession::scene_（票 16 给它一个可变出口）；
//       无头 = 算子自己栈上的那个 Scene（先例：dump_bones_operator.cpp:174-190）。
//   * 选择状态由票 16 拥有，这里只放一个**只读视图**（BoneSelection）。
//   * 编辑记录的**策略**由票 17 拥有，这里只放「记录一次编辑」的钩子（EditJournal）。
//
// 为什么不做成持有者（三条，都是「两份必然漂」）：
//   ① 求值器**每次求值都从传进来的 Scene 读动作**（eval/skeleton_evaluator.h:107），改一份副本 GUI 看不见
//      —— 那就是「第二份场景」，破 ADR-0010 的一份实现。同一条纪律的先例：core/scene.h:528-529
//      （实例变换只有 ModelInstance::transform 一处）、:558-566（SceneObject 不复制一份变换）。
//   ② 「execute 与 invoke 产出的动作逐位相同」这条判据只有在「invoke 改的就是宿主那份」时才成立。
//   ③ context 是**每调用一次**的便宜视图：算子拿到的就是一个引用，没有生命周期/所有权问题。
//
// ★ 票 17：载荷从「一条键的记录」变成**异构 delta 列表里的一条**（ADR-0012）★
//   为什么现在就做成可扩展的（票 40 还没落地图那一半）：一次抓取 = **两处状态变化**
//   （Motion 里一条键 + 图里一条标记，ADR-0011 补记）⇒ 事务不能等于"一条记录"。
//   今天只有**一个** variant（EditDeltaKind::BoneKey）；票 40 落地时**只加 variant**，
//   EditJournal::record() 的签名与它唯一的虚函数都**不用改**。
#pragma once

#include "core/scene.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

// 「当前选择」的**只读视图**（状态由票 16 拥有）。定义在算子层而不是 src/gui：
// 算子层不许依赖 GUI 层（ADR-0007：GUI 与 Python 是同一批算子的两个前端）。
// 本票的两个编辑算子**不读它**（骨名与帧走参数，这样两条入口拿的是同一组字符串）。
struct BoneSelection {
    std::size_t model = 0;
    std::vector<BoneIndex> bones;
};

// 一次键编辑的两种语义（两条入口共用同一份核心，见 eval/motion_edit.h）。
enum class BoneKeyEditKind { Set, Delete };

// 一次键编辑的**参数**（纯数据：没有文件路径，也没有字符串参数表）。
struct BoneKeyEdit {
    std::size_t model = 0;      // scene.models 的下标（invoke 来自 ctx.active_model）
    std::string bone;           // 形变骨架里的骨名（Bone::name，与 VMD 的名字段同一把尺子）
    FrameIndex frame = 0;
    bool has_translation = false;
    Vec3 translation;
    bool has_rotation = false;
    Vec4 rotation;              // 四元数 (x,y,z,w)，与 VMD 文件里同序：**原样写入，不静默归一化**
};

// ---- ★ 票 17：一条 delta 的**种类**（今天只有一种）★ ----
//
// 「一次抓取 = 两处状态变化」（ADR-0011 补记）⇒ 事务的载荷**从第一天起就是异构的**；
// 票 40 落地图那一半时**只加一个枚举值 + 一个 variant 成员**，两个入口的签名一个字都不改。
enum class EditDeltaKind { BoneKey };

// 一条键的增 / 删 / 改（**一次编辑 = 恰好一条 delta**；这是 EditJournal 的载荷）。
//
// 载荷**必须带够撤销所需的一切**（票 17 的 E1/E2 实测推翻了两个想当然）：
//   * `before` / `after` 是**整条** BoneKeyframe 的原样副本 —— 含 `file_record`（源槽位）、
//     `raw_name_field` / `raw_interpolation`（非规范的 64 字节插值块）、4 条曲线、物理位。
//     **没有它就给不出槽位**：撤销"删键"用逆算子会把记录摆到"同轨按帧号的前一条之后"或整段末尾
//     （E1：センター@10 源里扁平 366 -> 撤销后 3，首差 byte 395）。
//   * `track_created` = 这次编辑**建出了**这条轨（E2 的洞）：撤销"插键"如果只删键、把空轨留在
//     `bone_tracks` 里，会话编辑状态摘要就回不来（实测 47b0dbfd… != 826ccd21…；控制组"轨已存在"
//     同判据相等 ⇒ 这一位正是能区分两个候选的那一位）。
struct BoneKeyDelta {
    std::size_t model = 0;
    std::string bone;
    FrameIndex frame = 0;
    bool track_created = false;   // 这次编辑**建出了**这条轨
    bool had_key = false;         // 编辑前该 (骨,帧) 上有键
    bool has_key = false;         // 编辑后该 (骨,帧) 上有键
    BoneKeyframe before;          // 编辑前那条记录的**原样副本**（had_key=false 时不成立）
    BoneKeyframe after;           // 编辑后那条（has_key=false 时不成立）
};

// 一条 delta（tagged union 的落地形状：一个 kind + 每个 kind 一个成员）。
struct EditDelta {
    EditDeltaKind kind = EditDeltaKind::BoneKey;
    BoneKeyDelta bone;            // 今天唯一的 variant
};

// 「记录一次编辑」的**唯一**钩子。
// 契约（可判定、也有牙 —— 见 tests/test_32_* 的反证）：**每一次真的改动了动作的核心调用，
// 恰好调一次 record()；没有改动的调用一次都不调**；journal == nullptr（无头 execute 的默认）一次都不调。
// 为什么它不把撤销策略拉进本票：接口里没有 undo/redo、没有栈、没有容量与事务、没有合并 ——
// 票 17 自己决定记录多少条、怎么把连续拖拽并成一步、跨会话怎么办（gui/undo.h 是那份策略）。
class EditJournal {
public:
    virtual ~EditJournal() = default;
    virtual void record(const EditDelta& delta) = 0;
};

// ---- ★ 票 17：**恢复**的载荷（ADR-0012：撤销 = 把编辑数据原样恢复，由算子动词做）★ ----
//
// 为什么不是"再推一次逆变换"：逆算子做不到逐位回到过去（E1：槽位；E2：空轨）。恢复要给得出的
// 恰好是那两件事 —— **槽位**（`record.file_record` 带着）与**容器**（`drop_track_if_empty`）。
//
// 语义表（实现在 eval/motion_edit.cpp 的 apply_bone_key_restore）：
//   * `record_present = true`  —— 在 (model, bone, frame) 上把 `record` 的**全部字段原样**写回；
//     该轨不存在就建轨（名字 = bone，追加在 bone_tracks 末尾，与既有插入同形）；
//     `record.file_record >= 0` ⇒ 按源槽位插回（E1 的修法）。
//   * `record_present = false` —— 该处必须有键并删掉它；`drop_track_if_empty` 且该轨随后为空
//     ⇒ 删掉整条 track（E2 的修法）。该处没有键 = **响亮拒绝**（会话与记录分叉了，不许静默成功）。
//   * 共同：**不**取邻域曲线、**不**采样、**不**设 `file_record = -1`；`frame` **允许 > 当前
//     `Motion::max_frame`**（撤销"删掉末帧的键"时 max_frame 已经被上一次重算**变小**了）；
//     **不**重算 max_frame（那是宿主 `refresh_after_edit()` 的事）；**不**调 judge_ik_solved_key
//     （票 37 判的是"用户想写的键能不能承载姿态"，恢复放回的是**已经记录过的字节**）。
struct BoneKeyRestore {
    std::size_t model = 0;
    std::string bone;
    FrameIndex frame = 0;
    bool record_present = false;      // true = 把 record 原样写回；false = 该处**不许有**记录
    BoneKeyframe record;              // record_present 时的那条记录（原样，含槽位）
    bool drop_track_if_empty = false; // 写回/删除之后该轨为空 ⇒ 删掉整条 track
};

// ★ 票 40：约束图的**一格借用视图**（tech lead 的裁决 A，逐条写在 ADR-0011 的补记里）★
//
// 前向声明（与 registry.h:38 的 `struct InteractionContext;` 同一个形状）：算子层的头文件**不**依赖
// eval 层，只拿一个指针；需要读它的地方（ik_takeover 的交互入口）自己 include
// eval/ik_constraint_graph.h。这样 src/operators 的构建图不必依赖 mmdm_eval（方向仍然只有
// eval -> operators/registry.h 这一条）。
struct IkConstraintGraph;

// 会话上下文：**借用视图**，每调用构造一次，一个指针都不拥有。
struct InteractionContext {
    Scene* scene = nullptr;                    // 非空 = 会话可用
    std::size_t active_model = 0;              // 改哪个模型实例（动作挂在 ModelInstance::motion）
    FrameIndex frame = 0;                      // 时间轴游标（诊断/日志用；t16 的 display_frame）
    EditJournal* journal = nullptr;            // 空 = 不记录（无头 execute）
    const BoneSelection* selection = nullptr;  // 票 16/17/18/19 用；本票的两个算子不读它
    // ★ 票 40：会话持有的**约束图**（约束集 + 逐帧脏标记；ADR-0011 的惰性接管）★
    //   * 谁持有：**会话**（与 Scene 同级；像票 33 的 carrier_ 那样是"会话的一份结论"）。
    //     ★ 不放 Scene ★ —— 依赖方向不允许（mmdm_core 不能依赖 mmdm_eval）。
    //   * 存在哪：内存一份；持久化用**既有的** ik_constraint_graph_to_text()（.ikgraph 文本，唯一一份
    //     序列化器）；**不进 EditRequest**（缝不带路径，也不带第二份真值）。
    //   * 谁写它：**只能通过算子**（ik_takeover 的核心是唯一的标记写点）—— 与"动动作必须走算子"同一条
    //     不变量；所以这里放的是**可变指针**（非 const），但写入路径只有那一条。
    //   * 空 = 这个会话没有约束图：交互入口必须**点名拒绝**，不许假装接管成功（票 19 的教训）。
    IkConstraintGraph* ik_graph = nullptr;

    // ★ 票 17 新增：恢复动词的载荷（**借用视图**，与 selection 同一形状；只有 motion_restore_record
    //   读它）。为什么载荷走这里而不是字符串参数表：整条记录含 64 字节原字节与非规范字段，
    //   放不进参数表，而**参数表一旦公开就是承诺**（ADR-0012 的 Consequences）。
    const BoneKeyRestore* restore = nullptr;
};

}  // namespace mmdm
