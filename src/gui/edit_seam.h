// 本文件就是那条缝，而且是 src/gui/** 里**唯一**一处会改编辑数据的地方 —— 这件事不许靠
#pragma once

#include "core/scene.h"
#include "gui/gizmo.h"
#include "operators/interaction_context.h"   // 票 32：BoneSelection（选择状态的只读视图形状）

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

class TimelineSession;

constexpr const char *kEditOperatorSetName = "motion_set_key";
constexpr const char *kEditOperatorDeleteName = "motion_delete_key";
constexpr const char *kEditOperatorName = kEditOperatorSetName;

enum class EditKind { Set, Delete };

const char *edit_kind_name(EditKind kind);        // "set" / "delete"（日志/JSON 用）
const char *edit_operator_name(EditKind kind);    // 上面两个常量里的一个

struct EditRequest {
    EditKind kind = EditKind::Set;
    int frame = 0;
    int bone = -1;                       // 骨下标（日志/不变量用；算子按**名字**找，与本票的拾取同一把尺子）
    std::string bone_name;               // 必填：Bone::name（与 VMD 名字段同一把尺子）
    GizmoTransform transform;            // Set：目标变换（平移 + 旋转四元数，四元数与 VMD 文件里同序）
    bool has_translation = false;        // Set：这一次要写平移分量
    bool has_rotation = false;           // Set：这一次要写旋转分量
};

// 为什么不一样：在 GUI 里把用户刚做的活弄没，比"几个字节变了、而且说清楚了"更糟 —— 那条口径差异的
struct CarrierVerdict {
    bool checked = false;                       // 装载时真的跑过（没有动作文件 / 读不到字节 ⇒ false）
    bool ok = false;                            // 重编码本身成功（false 时 error 非空）
    std::string error;                          // ok=false 时的点名
    bool matches_source = false;                // 重编码的字节 == 源文件字节
    std::size_t reencoded_bytes = 0;             // 重编码产物长度
    std::size_t source_bytes = 0;                // 源文件长度
    std::size_t first_difference = 0;            // 第一处不同的偏移（相等时 = 公共长度）
    std::string unchecked_reason;
    bool not_reproducible() const { return checked && ok && !matches_source; }
};

std::string carrier_not_reproducible_text(const CarrierVerdict &verdict);
std::string carrier_identical_text(const CarrierVerdict &verdict);

struct EditOutcome {
    bool attempted = false;
    bool operator_found = false;         // 注册表里有这个名字
    bool ok = false;                     // 走完且自洽（含"产品字节编码成功"）
    std::string operator_name;
    std::string status;                  // ok / unknown-operator / invalid-params / flag-scope-refused / no-invoke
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
    bool carrier_checked = false;        // 装载时自检跑过（会话给得起结论）
    bool carrier_not_reproducible = false;   // 结论 = 不可复现（"用户没碰过的字节会被改"）
    std::string carrier_problem;         // 那句点名的原文（与日志里那行同字）
};

constexpr const char *kEditOperatorRestoreName = "motion_restore_record";

constexpr const char *kTakeoverOperatorName = "ik_takeover";

struct IkTakeoverRequest {
    std::string chain;
    int frame = 0;
};

EditOutcome apply_takeover_request(TimelineSession &session, const IkTakeoverRequest &request,
                                   const mmdm::BoneSelection *selection = nullptr);
EditOutcome apply_takeover_restore_request(TimelineSession &session, const IkTakeoverRestore &restore,
                                           const mmdm::BoneSelection *selection = nullptr);

// 撤销也就无从知道图变过）—— 于是"恢复方向真的绕了"这件事只能在不绕标记的同一进程里显形。
// 认不出来的取值一律按**没注入**处理并点名（拼错的注入不许静默生效）。
enum class TakeoverBypass { None, Mark, Restore, Both };
TakeoverBypass takeover_bypass_from_environment(std::string *warn_line);

EditOutcome apply_edit_request(TimelineSession &session, const EditRequest &request,
                               const mmdm::BoneSelection *selection = nullptr,
                               const CarrierVerdict *carrier = nullptr);

EditOutcome apply_restore_request(TimelineSession &session, const BoneKeyRestore &restore,
                                  const mmdm::BoneSelection *selection = nullptr,
                                  const CarrierVerdict *carrier = nullptr);

bool restore_bypass_from_environment(std::string *warn_line);


bool edit_bypass_from_environment(std::string *warn_line);

std::string edit_request_json(const EditRequest &request);
std::string edit_outcome_json(const EditOutcome &outcome);

}  // namespace gui
}  // namespace mmdm
