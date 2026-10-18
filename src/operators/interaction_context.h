// 所有权：**它只借用，不拥有** 
//   ① 求值器**每次求值都从传进来的 Scene 读动作**（eval/skeleton_evaluator.h:107），改一份副本 GUI 看不见
//   ② 「execute 与 invoke 产出的动作逐位相同」这条判据只有在「invoke 改的就是宿主那份」时才成立。
//   ③ context 是**每调用一次**的便宜视图：算子拿到的就是一个引用，没有生命周期/所有权问题。
//   为什么从第一天起就是异构的：一次抓取 = **两处状态变化**
//   （Motion 里一条键 + 图里一条标记）⇒ 事务不能等于"一条记录"。
#pragma once

#include "core/scene.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

// 算子层不许依赖 GUI 层（GUI 与 Python 是同一批算子的两个前端）。
struct BoneSelection {
    std::size_t model = 0;
    std::vector<BoneIndex> bones;
};

enum class BoneKeyEditKind { Set, Delete };

struct BoneKeyEdit {
    std::size_t model = 0;      // scene.models 的下标（invoke 来自 ctx.active_model）
    std::string bone;           // 形变骨架里的骨名（Bone::name，与 VMD 的名字段同一把尺子）
    FrameIndex frame = 0;
    bool has_translation = false;
    Vec3 translation;
    bool has_rotation = false;
    Vec4 rotation;              // 四元数 (x,y,z,w)，与 VMD 文件里同序：**原样写入，不静默归一化**
};

enum class EditDeltaKind { BoneKey, IkTakeover };

//   * `before` / `after` 是**整条** BoneKeyframe 的原样副本 —— 含 `file_record`（源槽位）、
//     **没有它就给不出槽位**：撤销"删键"用逆算子会把记录摆到"同轨按帧号的前一条之后"或整段末尾
//   * `track_created` = 这次编辑**建出了**这条轨（E2 的洞）：撤销"插键"如果只删键、把空轨留在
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

//     **只有一份序列化器**）。为什么不是"哪一帧被标了"这种差分：恢复要能被算子**逐字节对账**
//     （恢复之后的图必须与记录里那一份**逐字节相同**；差一位 ⇒ 算子拒绝并一个字节都不写）。
struct IkTakeoverDelta {
    std::size_t model = 0;
    FrameIndex frame = 0;           // 这一次手势落在哪一帧
    std::string chain;              // 哪条链（IK 骨名；日志/可见性证据/点名用）
    bool had_mark = false;          // 编辑前这一帧在不在图的脏标记里
    bool has_mark = false;          // 编辑后
    std::string graph_before;       // 编辑前**整幅图**的文本（撤销的依据）
    std::string graph_after;        // 编辑后**整幅图**的文本（重做的依据）
};

struct EditDelta {
    EditDeltaKind kind = EditDeltaKind::BoneKey;
    BoneKeyDelta bone;
    IkTakeoverDelta graph;
};

// 恰好调一次 record()；没有改动的调用一次都不调**；journal == nullptr（无头 execute 的默认）一次都不调。
class EditJournal {
public:
    virtual ~EditJournal() = default;
    virtual void record(const EditDelta& delta) = 0;
};

// 为什么不是"再推一次逆变换"：逆算子做不到逐位回到过去（E1：槽位；E2：空轨）。恢复要给得出的
// 恰好是那两件事 —— **槽位**（`record.file_record` 带着）与**容器**（`drop_track_if_empty`）。
struct BoneKeyRestore {
    std::size_t model = 0;
    std::string bone;
    FrameIndex frame = 0;
    bool record_present = false;      // true = 把 record 原样写回；false = 该处**不许有**记录
    BoneKeyframe record;              // record_present 时的那条记录（原样，含槽位）
    bool drop_track_if_empty = false; // 写回/删除之后该轨为空 ⇒ 删掉整条 track
};

// 语义：graph_text = 恢复之后那张图**必须逐字节等于**的文本（记录字节）。算子按它把整幅图的标记
// 恢复成记录里那一份，并且**逐字节对账**：对不上就拒绝，一个字节都不写。
struct IkTakeoverRestore {
    std::size_t model = 0;
    FrameIndex frame = 0;        // 这一条 delta 是关于哪一帧的（日志/点名用）
    std::string chain;           // 哪条链（IK 骨名；日志/点名用）
    std::string graph_text;      // 恢复之后图**应当逐字节等于**的那份文本（唯一的恢复依据）
};

// eval 层，只拿一个指针；需要读它的地方（ik_takeover 的交互入口）自己 include
// eval -> operators/registry.h 这一条）。
struct IkConstraintGraph;

//   摘要算子（session/content_digest_operator.cpp）要的那三份字节**都不在 Scene 里**：
//   整份编辑数据的口径含「图那一格」与版本前缀（只有会话知道）、视口那一批要先装配出来
//   （蒙皮 + 填缓冲）、某一帧要读会话记住的那一帧的摘要。而算子的上下文里没有会话这个东西
//   （这一层是算子 API：它不认识会话，所以谁也拿不到一份会话来读）。
//   所以宿主把这一份**只读视图**借进来 —— 与 EditJournal / Selection 同一种形状：接口住在这里，
//   实现住在能同时看见会话与算子声明的那一层（session/digest_sources.cpp）。
//
//   为什么这三份值由宿主给、而不是算子自己算：值的定义（喂什么字节、什么顺序）是**契约**，
//   今天产出这三份值的三处代码都住在 gui（TimelineSession::edit_digest_now / 装配 / 帧摘要）——
//   算子照抄一遍就是第二份定义，两处迟早会漂。
//
//   空 = 这个前端给不出摘要（没有会话）：算子**具名拒绝**，不许答一份空摘要。
struct DigestSources {
    virtual ~DigestSources() = default;
    // 会话此刻的三格。算子的上下文参数是**钉子**：点名了就必须与会话说的一致，对不上就具名拒绝
    // （静默用会话那一份顶替会让调用方以为自己要的那一份被算出来了）。
    virtual int current_frame() const = 0;    // 游标停在哪一帧；-1 = 还没求值过
    virtual int start_frame() const = 0;
    virtual std::string preview() const = 0;  // 会话此刻在看哪一份预览（那两个名字之一）
    // 三个作用域各自的喂字节入口。false + 一句点名 = 这一份算不出来（越界 / 没有模型 / …）。
    virtual bool edit_data(std::string* hex, std::string* problem) = 0;
    virtual bool viewport_batch(std::string* hex, std::string* problem) = 0;
    virtual bool one_frame(int frame, std::string* hex, std::string* problem) = 0;
};

//   会话那一格：**不透明标记**。这一层是算子 API（一个叶子库），它不认识任何一份会话实现 ——
//   所以这里只有一个空基类（没有一格成员、没有一个虚函数），会话实现继承它，算子实现用静态向下
//   转换拿回自己那一份。于是"这个前端有没有能动的会话"在类型上就是"这一格是不是空"。
//
//   为什么不是那族动作的接口（一条虚函数 / 一个字符串门）：那会让"一条会话动作有两处实现"永远
//   有地方可以长回来，也会让这一层认识会话上的事；而"有哪几条动作"只剩声明表一处（每一行带着
//   它自己的实现）。
struct SessionMarker {
protected:
    SessionMarker() = default;
    ~SessionMarker() = default;
};

//   宿主那一格：同样是一个**不透明标记**。要**真窗口**的算子（把眼前那个窗口写成 PNG / 读它的
//   几何）只有界面层做得了，那两条算子也住在界面层，所以它们在自己的实现里把这一格静态向下转换
//   成那个窗口。空 = 这一台宿主没有窗口 ⇒ 那两条按注册表那唯一一句具名拒绝结束。
struct HostMarker {
protected:
    HostMarker() = default;
    ~HostMarker() = default;
};

struct InteractionContext {
    //   「这个前端有没有会话」与「给不给可变引用」是**两件事**，各占一格：
    //     * scene      = **可变**借用。拿到它就是"这份数据可能变"（那一扇门自己记一笔），所以它只给
    //                    声明了 writes_edit_data 的算子 —— 借哪一份由**算子自己的声明**决定，宿主里
    //                    没有"哪些算子只读"的名单（名单一长出来就会与声明漂）；
    //     * scene_read = **只读**视图。要一个会话的算子都有它；读类算子只拿得到它，于是"读一次"
    //                    结构上写不了，也就不会涨编辑版本号（身份那一格因此不因为有人读过而不同）。
    Scene* scene = nullptr;
    const Scene* scene_read = nullptr;
    std::size_t active_model = 0;              // 改哪个模型实例（动作挂在 ModelInstance::motion）
    FrameIndex frame = 0;                      // 时间轴游标（诊断/日志用；t16 的 display_frame）
    EditJournal* journal = nullptr;            // 空 = 不记录（无头 execute）
    const BoneSelection* selection = nullptr;
    //     不放 Scene —— 依赖方向不允许（mmdm_core 不能依赖 mmdm_eval）。
    //   * 谁写它：**只能通过算子**（ik_takeover 的核心是唯一的标记写点）—— 与"动动作必须走算子"同一条
    //   * 空 = 这个会话没有约束图：交互入口必须**点名拒绝**，不许假装接管成功。
    //   图是编辑数据的另一半 ⇒ 与 Scene 同一种分法：可变那份只给声明了 writes_edit_data 的算子。
    IkConstraintGraph* ik_graph = nullptr;
    const IkConstraintGraph* ik_graph_read = nullptr;

    //   读它）。为什么载荷走这里而不是字符串参数表：整条记录含 64 字节原字节与非规范字段，
    //   放不进参数表，而**参数表一旦公开就是承诺**。
    const BoneKeyRestore* restore = nullptr;

    const IkTakeoverRestore* takeover_restore = nullptr;

    //   摘要算子的宿主视图（上面那一段）。它**不是**"会话"：算子的三个作用域各自要什么、
    //   怎么喂字节，由宿主实现说了算（算子只认作用域名字与那三个上下文钉子）。
    DigestSources* digest_sources = nullptr;

    //   这个前端的会话（上面那两段）：空 = 这个前端没有能动的会话（命令行那个程序就是这样）⇒
    //   会话面那几行自己的上下文规则具名拒绝，一个字节都不做。
    //   摆进这个上下文的每一格（含这三格怎么被拿到）只有一处说（session/session_borrow.cpp）。
    SessionMarker* session = nullptr;
    //   这个前端的**宿主**（上面那一段）：空 = 这一台没有窗口。只有界面层那两条算子读它。
    HostMarker* host = nullptr;
    //   「谁在问」：这一份答案从哪条前端出去（console / window_probe / script_entry / control_port）。
    //   它进会话状态那一份的 surface 那一格 —— 由借条那一处填，前端各说各的。
    std::string surface;
};

}  // namespace mmdm
