// 票 32：交互会话上下文（ADR-0007 的 invoke 半）—— src/operators/registry.h 里那句
// 「struct InteractionContext;（只有前向声明）」的落地。
//
// ★ 所有权（本票最承重的一条）：**它只借用，不拥有** ★
//   * Scene 由**宿主会话**持有：
//       GUI  = gui/timeline.h:233 的 TimelineSession::scene_（:217 只给 const Scene&，票 16 要加可变出口）；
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
#pragma once

#include "core/scene.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

// 「当前选择」的**只读视图**（状态由票 16 拥有）。定义在算子层而不是 src/gui：
// 算子层不许依赖 GUI 层（ADR-0007：GUI 与 Python 是同一批算子的两个前端）。
// 本票的两个编辑算子**不读它**（骨名与帧号走参数，这样两条入口拿的是同一组字符串）。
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

// 一次编辑的**事实**（journal 的载荷）。只有事实，**没有**任何撤销策略字段（栈/合并/容量/跨会话 = 票 17）。
struct BoneKeyEditRecord {
    BoneKeyEditKind kind = BoneKeyEditKind::Set;
    std::size_t model = 0;
    std::string bone;
    FrameIndex frame = 0;
    bool had_key = false;     // 编辑前该 (骨,帧) 上有键
    bool inserted = false;    // Set：新插了一条
    bool replaced = false;    // Set：改了已有的一条
    bool removed = false;     // Delete：删了一条
    bool changed = false;     // 真的改动了数据（false = no-op；那种情况**不调** record）
    BoneKeyframe before;      // 编辑前那条键的**原样副本**（含 file_record 与 raw_*）
    BoneKeyframe after;       // 编辑后那条键
};

// 「记录一次编辑」的**唯一**钩子。
// 契约（可判定、也有牙 —— 见 tests/test_32_* 的反证）：**每一次真的改动了动作的核心调用，
// 恰好调一次 record()；没有改动的调用一次都不调**；journal == nullptr（无头 execute 的默认）一次都不调。
// 为什么它不把撤销策略拉进本票：接口里没有 undo/redo、没有栈、没有容量与事务、没有合并 ——
// 票 17 自己决定记录多少条、怎么把连续拖拽并成一步、跨会话怎么办。
class EditJournal {
public:
    virtual ~EditJournal() = default;
    virtual void record(const BoneKeyEditRecord& record) = 0;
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
};

}  // namespace mmdm
