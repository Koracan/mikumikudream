// 票 16：**唯一**的写回缝（ADR-0007「算子就是 API」）。
//
// 票面第 4 条：拖拽的结果必须**通过算子**写回，不许在 GUI 里直接改 Motion / Scene。
// 本文件就是那条缝，而且是 src/gui/** 里**唯一**一处会改编辑数据的地方 —— 这件事不许靠
// "我 grep 过没有"来断言：它有一条会失败的路（见下面的反证）。
//
// ---- 缝的形状（tech lead 裁决 2026-09-29 的具体要求）----
//
//   请求 = （帧、骨、目标变换、插值）—— 就这些。GUI 侧只做"鼠标 -> 射线 -> 纯函数 -> 请求"，
//   **不**在 GUI 里实现"怎么落到键上"的任何判断（那是算子的业务逻辑，正是 ADR-0007 禁止 GUI 拥有的东西）。
//   算子名与参数表是**钉死**的常量（kEditOperatorName / kEditOperatorParams），命令行可达的复现是
//   "把同一批参数喂给那个算子"；两条路必须给出**同一批字节**。
//
// ---- ★ 阻塞（票面第 4 条）★：写回算子还不存在，而且它**不能**由本票落地 ----
//
//   全仓 16 个注册算子里没有任何一个接受"骨骼姿态/变换"，也没有任何一个会往 Motion/Scene 里写编辑数据
//   （fk_to_ik 的注释明说它故意没有 --output；ik_takeover 明说它不碰动作；collapse/bake 是"从求值结果
//   重新生成整段动作"，给不出"未触碰的键逐位不变"这条本票要的性质）。更根本的是 **ADR-0007 的后半
//   （invoke / InteractionContext）只是一个预留槽位**：Operator::execute 只收字符串参数，没有一个算子
//   实现 invoke（src/operators/registry.h:37-38/55-56）⇒ 内存内的编辑**无法**经由算子 API 回写。
//   这件事已经上报给 tech lead，裁决 = **由票 32**（ADR-0007 的后半：InteractionContext + 写键/删键算子 +
//   invoke 与 execute 共用同一份核心函数）拥有；票 18 记成 Blocked by 32。
//
//   所以本缝今天只交付**两件可证的事**：
//     ① 写回**只**走算子（run_operator(名字, 参数)）—— 绕过缝直接改数据 ⇒ 当场点名（反证，见下）；
//     ② 算子不在时：**拒绝**（点名 unknown operator: set_bone_key）+ 编辑数据的只读摘要**逐位不变**
//        （"拒绝 = 什么都没做"）。
//   它今天**没有**"写回成功且与算子产物逐位相同"的绿证据 —— 那是票 32 落地后由本缝的
//   apply_with_product() 分支点亮的（产品字节 -> 摘要 -> 重装 -> 与内存摘要对账）。
//
// ---- 反证（会失败的路，两条都在 tests/test_16_selection.py 里）----
//
//   * $MMDM_EDIT_BYPASS=direct-write（**测试注入**）：缝里那条被禁止的路 —— 直接往动作里塞一个键。
//     缝自己会发现"编辑数据变了、但算子一次都没跑"⇒ 点名 + rc 非零（不许静默通过）。
//   * 源码级：在 src/gui/** 里任何一处直接写 Scene / Motion / BoneTrack（例如 gizmo_session.cpp），
//     对账用例必须红（先红 -> 还原 -> 绿，记录在票面与 docs/build/qt-gui.md）。
#pragma once

#include "core/scene.h"
#include "gui/gizmo.h"

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

// 写回算子的**名字**（票 32 的算子面；名字一旦公开就是兼容性承诺）。
// 语义：在该帧插入/替换该骨的一个键；其余键、其余轨道、扁平记录顺序（票 25 的 file_record /
// raw_interpolation / raw_name_field）**原样保留**；同样输入两次逐位相同。
constexpr const char *kEditOperatorName = "set_bone_key";

// 写回的请求：**只有**这几样（帧、骨、目标变换、插值 + 算子的输入/输出路径）。
struct EditRequest {
    int frame = 0;
    int bone = -1;                       // 骨下标（算子按名还是按下标找由算子定；两个都给）
    std::string bone_name;
    GizmoTransform transform;            // 拖拽的输出 = 目标变换
    InterpolationCurve interp;           // 插值（默认就是 MMD 的线性 20,20,107,107）
    std::string model_path;              // 算子的输入（GUI 只是把它喂给算子）
    std::string motion_path;
    std::string output_path;             // 空 = 不给 --output（由算子的核心在内存里接住；票 32 定）
};

struct EditOutcome {
    bool attempted = false;
    bool operator_found = false;         // 注册表里有这个名字
    bool ok = false;                     // 走完且自洽（今天：被拒绝但"编辑数据没动"也算 ok=false）
    std::string operator_name;
    std::string status;                  // ok / unknown-operator / invalid-params / flag-scope-refused / no-execute / operator-failed
    std::string problem;                 // 拒绝 / 失败的一行点名（裸文本，不含前缀）
    std::string log;                     // 算子 / 拒绝的日志（每行一条，已带前缀）
    std::string before_sha256;           // 编辑数据只读摘要（gui/timeline.h 的 scene_edit_digest）
    std::string after_sha256;
    bool wrote_edit = false;             // 编辑数据真的变了没有
    bool bypassed = false;               // 变了、但算子没跑 ⇒ 有人绕过了缝（票面禁止）
    std::string product_sha256;          // 算子产物（存在时）的字节摘要
};

// 一次写回。**唯一**的入口：GUI 的其它地方不许改编辑数据。
EditOutcome apply_edit_request(Scene &scene, const EditRequest &request);

// 环境注入（只有测试会用）：$MMDM_EDIT_BYPASS=direct-write。
bool edit_bypass_from_environment(std::string *warn_line);

std::string edit_request_json(const EditRequest &request);
std::string edit_outcome_json(const EditOutcome &outcome);

}  // namespace gui
}  // namespace mmdm
