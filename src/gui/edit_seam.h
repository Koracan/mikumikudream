// 票 16：**唯一**的写回缝（ADR-0007「算子就是 API」）。票 33 把它接上了票 32 的 invoke 入口。
//
// 票面第 4 条：拖拽的结果必须**通过算子**写回，不许在 GUI 里直接改 Motion / Scene。
// 本文件就是那条缝，而且是 src/gui/** 里**唯一**一处会改编辑数据的地方 —— 这件事不许靠
// "我 grep 过没有"来断言：它有一条会失败的路（见下面的反证）。
//
// ---- 缝的形状（票 16 定，票 33 没改）与它指向的东西（票 33 改了）----
//
//   请求 = （哪一种编辑、帧、骨名、目标变换、覆盖哪些分量）—— 就这些。GUI 侧只做
//   "鼠标 -> 射线 -> 纯函数 -> 请求"，**不**在 GUI 里实现"怎么落到键上"的任何判断：
//
//     * **插值曲线从哪来**：票 16 的 EditRequest 里曾有一个 InterpolationCurve 字段，
//       **票 33 删掉了**。曲线是"新插入的键"这条规则的产物（右邻 -> 左邻 -> MMD 默认），
//       唯一实现在 eval/vmd_draft.h 的 inserted_key_curves()，由票 32 的核心在插入时取。
//       GUI 侧从此**没有这个概念** —— 这也是"GUI 里不许有怎么落到键上的判断"最硬的那一半。
//     * **file_record / raw_* 怎么摆**：同上，是算子（票 25/32）的规则，GUI 一个字都不写。
//     * **覆盖哪些分量**：这是**这一次拖拽**的事实（拉平移手柄只写平移、拉旋转手柄只写旋转），
//       用 has_translation / has_rotation 如实说；算子只改被点到的那几个分量，另一个分量原样保留。
//
//   算子名与参数表是**钉死**的常量（kEditOperatorSetName / kEditOperatorDeleteName）：
//   命令行可达的复现就是"把同一批参数喂给那个算子"，两条路必须给出**同一批字节**。
//
//   ★ 两条入口，一份核心（ADR-0007 的后半，票 32 交付）★
//
//     缝调 run_operator_invoke(名字, 参数, ctx)，ctx 里带着**宿主会话那份 Scene**（借用视图，不拷贝）。
//     于是"GUI 写回" = "内存内驱动算子"，而 CLI 的 execute 走的是同一个核心函数
//     （eval/motion_edit.h 的 apply_bone_key_edit）⇒ 两侧的产品字节应当逐位相同。
//     这一条不是自述：tests/test_33_write_back.py 把**两个 sha256 自己比一遍**
//     （GUI 的 product_sha256 vs CLI 产物文件的 sha256），原始输出见票面 Comments。
//
//   ★ 产品字节从哪来（invoke 不写文件）★
//
//     票 32 的 invoke 入口**不读文件、不写文件**（会话自带数据，产物由宿主保存）。所以宿主这一侧要
//     自己把编辑后的动作编码成字节：eval/vmd_draft.h 的**唯一**一份草稿
//     （UnkeyedPlacement::Anchored，与 execute 用的是同一个枚举值）+ io::write_vmd_bytes。
//     **调用**票 25/32 的实现，不重写、也不碰 src/io/** —— 编码器只有一份，所以这里不存在第二份写路径。
//
//   ★ 编辑之后会话要重算的东西（票 33 的追加条目）★
//
//     max_frame 是**派生量**（VMD 里没有这个字段），删掉末帧的键之后它不再等于真实末帧。
//     票 32 的核心**故意不重算**（重算 = 改场景时间轴，是第二件事），只打一条
//     motion_edit.stale_max_frame 的点名 WARN。**重算是缝的宿主（会话）的事**：
//     gui/timeline.h 的 TimelineSession::refresh_after_edit() 重算 max_frame 与时间轴末帧、
//     并让帧缓存失效（缓存里那份是**编辑前**的数据），然后调用方重跑求值。
//     本缝**不**做这件事（它只有 Scene&，没有会话）—— 见 gizmo_session.cpp 的 run_edit_op()。
//
// ---- 反证（会失败的路）----
//
//   * $MMDM_EDIT_BYPASS=direct-write（**测试注入**）：缝里那条被禁止的路 —— 直接往动作里塞一个键。
//     缝自己会发现"编辑数据变了、但算子一次都没跑"⇒ 点名 + rc 非零（不许静默通过）。
//   * 源码级（四条，先红 -> 还原 + touch -> 绿）：
//     ① 缝改成直接改会话数据（绕开 invoke）⇒ 对账用例红；
//     ② invoke 的产物从**另一份**数据取（例如另搭一个临时 Scene）⇒ 对账用例红；
//     ③ 编辑后不重算 max_frame / 时间轴末帧 ⇒ 时间轴范围那条用例红；
//     ④ 编辑后不重跑求值（可见性不刷新）⇒ 可见性那条用例红。
#pragma once

#include "core/scene.h"
#include "gui/gizmo.h"
#include "operators/interaction_context.h"   // 票 32：BoneSelection（选择状态的只读视图形状）

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

// 会话（gui/timeline.h）。这里只要一个**前向声明**：缝拿它做两件事 —— `scene_for_write_back()`
// （唯一的可变 Scene 出口）与 `edit_digest()`（会话级的编辑状态摘要，票 17 提交 1 起同时读 Scene 与图）。
// 不 include gui/timeline.h：那个头反过来要 edit_seam.h 的 CarrierVerdict（票 36），include 会成环。
class TimelineSession;

// 两个写回算子的**名字**（票 32 的算子面；名字一旦公开就是兼容性承诺）。
// 语义：在该帧插入/替换（或删掉）该骨的那一条键；其余键、其余轨道、扁平记录顺序
// （票 25 的 file_record / raw_interpolation / raw_name_field）**原样保留**；同样输入两次逐位相同。
constexpr const char *kEditOperatorSetName = "motion_set_key";
constexpr const char *kEditOperatorDeleteName = "motion_delete_key";
// 票 16 的记录与用例按这个名字写"写回算子是谁"。它是**一个**算子的名字（Set 那条），不是第二份定义。
constexpr const char *kEditOperatorName = kEditOperatorSetName;

// 一次编辑的两种语义（与票 32 的 BoneKeyEditKind 一一对应，取值同一批字符串）。
enum class EditKind { Set, Delete };

const char *edit_kind_name(EditKind kind);        // "set" / "delete"（日志/JSON 用）
const char *edit_operator_name(EditKind kind);    // 上面两个常量里的一个

// 写回的请求：**只有**这几样。没有路径（invoke 不读不写文件）、没有曲线（那是算子的规则）。
struct EditRequest {
    EditKind kind = EditKind::Set;
    int frame = 0;
    int bone = -1;                       // 骨下标（日志/不变量用；算子按**名字**找，与本票的拾取同一把尺子）
    std::string bone_name;               // 必填：Bone::name（与 VMD 名字段同一把尺子）
    GizmoTransform transform;            // Set：目标变换（平移 + 旋转四元数，四元数与 VMD 文件里同序）
    bool has_translation = false;        // Set：这一次要写平移分量
    bool has_rotation = false;           // Set：这一次要写旋转分量
    // Delete 不看 transform 与上面两个开关（它只按 (骨, 帧) 删）。
};

// ★ 票 36（i）：**载体自检**的结论 ★
//
// 判据与 CLI 的 execute **同一份实现**（eval/vmd_draft.h 的 reproduce_motion："把刚读进来的内部动作
// 重新编码，与源文件的原始字节逐字节比"）。差别只有一处，而且是有意的：
//
//   * CLI 的 motion_set_key 在不可复现时**拒绝**（"不许在用户背后改字节"）；
//   * GUI 的缝**不拒绝保存**，但**响亮地点名**（首差偏移 + 两个长度 + 那条 CLI 的句式）。
//
// 为什么不一样：在 GUI 里把用户刚做的活弄没，比"几个字节变了、而且说清楚了"更糟 —— 那条口径差异的
// 唯一实现在下面的 carrier_not_reproducible_text()（CLI 侧的拒绝在 eval/motion_edit_operator.cpp 的 motion_set_key）。**结论是装载时算一次、留在会话里**的：
// 载体不可复现是**源文件**的性质，与用户后来编辑了什么无关。
struct CarrierVerdict {
    bool checked = false;                       // 装载时真的跑过（没有动作文件 / 读不到字节 ⇒ false）
    bool ok = false;                            // 重编码本身成功（false 时 error 非空）
    std::string error;                          // ok=false 时的点名
    bool matches_source = false;                // 重编码的字节 == 源文件字节
    std::size_t reencoded_bytes = 0;             // 重编码产物长度
    std::size_t source_bytes = 0;                // 源文件长度
    std::size_t first_difference = 0;            // 第一处不同的偏移（相等时 = 公共长度）
    // ★ 票 20 跟进（tech lead 裁决）：checked=false 时**点名**为什么没有结论 ★
    //   "没有结论"与"通过了"是两件事；不说清是哪一件，读 dump 的人就会把"文件不在"读成"工程不完整"。
    //   非空 = 没有结论的理由（没记引用 / 引用的文件读不到 —— 点名那个引用与错误）。
    std::string unchecked_reason;
    // "不可复现" = 自检跑过、编码成功、但字节不等于源文件。
    bool not_reproducible() const { return checked && ok && !matches_source; }
};

// 不可复现时那句**响亮**的点名（唯一的实现：装载时与写回时打的是同一句话）。
std::string carrier_not_reproducible_text(const CarrierVerdict &verdict);
// 可复现时那句 INFO（形状照 CLI 的 motion_edit.carrier 行）。
std::string carrier_identical_text(const CarrierVerdict &verdict);

struct EditOutcome {
    bool attempted = false;
    bool operator_found = false;         // 注册表里有这个名字
    bool ok = false;                     // 走完且自洽（含"产品字节编码成功"）
    std::string operator_name;
    std::string status;                  // ok / unknown-operator / invalid-params / flag-scope-refused / no-invoke
                                         // / operator-failed / bypassed
    std::string problem;                 // 拒绝 / 失败的一行点名（裸文本，不含前缀）
    std::string log;                     // 算子 / 拒绝的日志（每行一条，已带前缀）
    std::string before_sha256;           // 编辑数据只读摘要（会话的 edit_digest()：Scene + 图那一格）
    std::string after_sha256;
    bool wrote_edit = false;             // 编辑数据真的变了没有（= 算子真的改了；见下面 changed 的说明）
    bool changed = false;                // 与 wrote_edit 同义（唯一的写者就是算子；这一格是给人读的）
    bool bypassed = false;               // 变了、但算子没跑 ⇒ 有人绕过了缝（票面禁止）
    std::size_t product_bytes = 0;       // 会话自己编码出来的产品字节数（编码器只有一份：eval/vmd_draft.h）
    std::string product_sha256;          // 它的 sha256（"GUI 写回 == 算子产物"这条判据的通货）
    std::string product_error;           // 编码失败时的点名（非空 ⇒ ok=false）
    // ★ 票 36（i）：这一次写回有没有撞上"载体不可复现"★（撞上了**照样写**，只是**不许静默**）
    bool carrier_checked = false;        // 装载时自检跑过（会话给得起结论）
    bool carrier_not_reproducible = false;   // 结论 = 不可复现（"用户没碰过的字节会被改"）
    std::string carrier_problem;         // 那句点名的原文（与日志里那行同字）
};

// ★ 票 17：恢复算子的名字（ADR-0012；名字一旦公开就是兼容性承诺）★
constexpr const char *kEditOperatorRestoreName = "motion_restore_record";

// ---- ★ 票 40（GUI 轮）：**图那一半**的写回 —— 与上面两个入口同一条缝 ★ ----
//
// 一次"抓 IK 骨"的手势 = **两处状态变化**（Motion 里一条键 + 图里一条标记，ADR-0011 的补记），
// 而 ADR-0011 的补记把"图"判给了**会话**（与 Scene 同级、持久化是既有的 .ikgraph 文本、不进编辑请求）。
// 于是键那一半走 apply_edit_request()，图那一半走下面这两个入口；三条路由**同一条**不变量兜着：
//   **编辑数据变了 ⇒ 变的来源只能是算子成功跑过**（而票 17 把图纳进会话级 edit_digest()，正是为了
//   让这条不变量**看得见图** —— 它以前看不见，那是一个洞）。
//
// ★ 目标点**不进**这两个入口 ★：它已经在 IK 骨自己的键里（MMD 语义：目标就是那根骨的世界位置），
// 通道里再放一份就是第二份真值 —— 这就是 ik_takeover 的交互入口**点名拒绝 --goal** 的同一条理由。
constexpr const char *kTakeoverOperatorName = "ik_takeover";

// 一次"接管一帧"的请求：哪条链（IK 骨名；也接受约束名/下标，由算子解析）+ 哪一帧。
struct IkTakeoverRequest {
    std::string chain;
    int frame = 0;
};

// 图那一半的**两个方向**（名字是兼容性承诺）：
//   * apply_takeover_request()  —— **标记**：这一帧交给约束图驱动（算子 ik_takeover 的交互入口）；
//   * apply_takeover_restore_request() —— **按记录恢复**：撤销/重做那一半（同一个算子的"按记录恢复"
//     分支；依据是记录里的**整幅图文本**，逐字节对账，差一位就拒绝）。
// 两者的产物（product_bytes / product_sha256）= 会话那份图的**文本**（唯一的 .ikgraph 序列化器写出来的
// 字节；宿主保存的就是它）—— 与键那一半的"产物 = 会话自己编码的 VMD 字节"是同一条口径：
// 产物是**宿主**的，算子只改内存里那一份会话状态。
EditOutcome apply_takeover_request(TimelineSession &session, const IkTakeoverRequest &request,
                                   const mmdm::BoneSelection *selection = nullptr);
EditOutcome apply_takeover_restore_request(TimelineSession &session, const IkTakeoverRestore &restore,
                                           const mmdm::BoneSelection *selection = nullptr);

// 环境注入（只有测试会用）：$MMDM_TAKEOVER_BYPASS=direct-write（**两个方向**都绕）。
// 形状照票 33 的 $MMDM_EDIT_BYPASS / 票 17 的 $MMDM_RESTORE_BYPASS：注入走的是被禁止的那条路
//（绕过算子直接改图），而下面那条不变量**必须**抓住它。★ 反证要先证明"注入真的改了图"
//（图文本 sha 变了）—— 否则是**空反证**（ADR-0011 的补记点名要求）。
//
// ★ 两个**分方向**的取值（J5 要求两个方向各有牙）★：'direct-write' 两个方向都绕；
// 'direct-write-mark' 只绕**标记**方向、'direct-write-restore' 只绕**恢复**方向。
// 为什么需要分开：一条事务里图 delta 是**算子**记的（绕过算子 ⇒ 那条 delta 根本不存在、
// 撤销也就无从知道图变过）—— 于是"恢复方向真的绕了"这件事只能在不绕标记的同一进程里显形。
// 认不出来的取值一律按**没注入**处理并点名（拼错的注入不许静默生效）。
enum class TakeoverBypass { None, Mark, Restore, Both };
TakeoverBypass takeover_bypass_from_environment(std::string *warn_line);

// 一次写回。**唯一**的入口：GUI 的其它地方不许改编辑数据。
//
// ★ 票 17 提交 1：第一个参数从 `Scene &` 换成 `TimelineSession &` ★ —— 因为"编辑数据变了没有"
// 这条判据（以及 before/after 两格）**必须**锚在会话级的那**一个** `edit_digest()` 上（它同时读
// Scene 与会话持有的图）；只拿一个 `Scene&` 就天然漏掉图那一格，而票 40 的图 delta 要走**同一条**
// 不变量（ADR-0011 补记）。可变 Scene 仍然只有一个出口，而且仍然只在这里被取用：
// `session.scene_for_write_back()`（本函数体里那一行；src/gui/** 里没有第二个调用点）。
//
// selection：宿主的选择状态只读视图（票 32 的 ctx.selection 一格；两个编辑算子**不读**它，
// 但那一格不该是"没人接的 nullptr"—— 调用方给不出选择时传 nullptr 也在契约里）。
// carrier：装载时那次自检的结论（宿主也就是会话持有它）。nullptr = 这次写回没有源动作文件可对
//（例如会话是 --model + --timeline-scrub 而没有 --motion）—— 那时只是没有结论可报，不是"通过了"。
EditOutcome apply_edit_request(TimelineSession &session, const EditRequest &request,
                               const mmdm::BoneSelection *selection = nullptr,
                               const CarrierVerdict *carrier = nullptr);

// ---- ★ 票 17：缝的**第二个入口** —— 恢复（ADR-0012）★ ----
//
// 它与 apply_edit_request 是**同一条缝**里的两个入口：**同一个文件**、**同一条不变量**
//（编辑数据变了 ⇒ 算子成功跑过，否则点名判红）、同样的失败形状（problem 一行 + 非零 rc）。
// 区别只有两处，都是有意的：
//   * 算子名是 motion_restore_record，载荷走 `ctx.restore`（整条记录的字节放不进字符串参数表）；
//   * `ctx.journal` 一定是 **nullptr** —— 撤销/重做不是新的编辑（栈动的是**游标**，
//     gui/undo.h 的 EditStack::set_cursor）；把恢复也记一条 = 撤销自己变成一步新的编辑。
//
// 为什么恢复也必须走算子：ADR-0007 的「变了 ⇒ 算子成功跑过」这条守卫是承重的（票 33 用它抓出绕开缝的
// 直接写）——撤销不许绕开它。反证注入 `$MMDM_RESTORE_BYPASS=direct-write` 就是那条被禁止的路。
EditOutcome apply_restore_request(TimelineSession &session, const BoneKeyRestore &restore,
                                  const mmdm::BoneSelection *selection = nullptr,
                                  const CarrierVerdict *carrier = nullptr);

// 环境注入（只有测试会用）：$MMDM_RESTORE_BYPASS=direct-write。
bool restore_bypass_from_environment(std::string *warn_line);


// 环境注入（只有测试会用）：$MMDM_EDIT_BYPASS=direct-write。
bool edit_bypass_from_environment(std::string *warn_line);

std::string edit_request_json(const EditRequest &request);
std::string edit_outcome_json(const EditOutcome &outcome);

}  // namespace gui
}  // namespace mmdm
