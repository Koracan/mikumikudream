// 本文件就是那条缝，而且是 src/gui/** 里**唯一**一处会改编辑数据的地方 —— 这件事不许靠
#pragma once

#include "core/scene.h"
#include "session/gizmo.h"
#include "operators/interaction_context.h"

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
    int bone = -1;                       // 骨下标（日志/不变量用；算子按**名字**找，与拾取同一把尺子）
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
    bool ok = false;                     // 走完且自洽（算子那一半的结论；产物不在这条路上编）
    std::string operator_name;
    std::string status;                  // ok / unknown-operator / invalid-params / flag-scope-refused / no-invoke
    std::string problem;                 // 拒绝 / 失败的一行点名（裸文本，不含前缀）
    std::string log;                     // 算子 / 拒绝的日志（每行一条，已带前缀）
    //   这两格**不由这条缝填**：要点名它们的人自己求（探针在编辑前后各求一次，走摘要算子）。
    //   没被点名时它们是缺席（空串 = 没有值，不是"摘要为空"）。
    std::string before_sha256;
    std::string after_sha256;
    bool wrote_edit = false;             // 编辑数据真的变了没有（= 算子真的改了；见下面 changed 的说明）
    bool changed = false;                // 与 wrote_edit 同义（唯一的写者就是算子；这一格是给人读的）
    bool bypassed = false;               // 变了、但算子没跑 ⇒ 有人绕过了缝
    std::size_t product_bytes = 0;       // 点名要来的产物字节数（缝自己不编；编码器只有一份：eval/vmd_draft.h）
    std::string product_sha256;          // 它的 sha256（"GUI 写回 == 算子产物"这条判据的通货）
    std::string product_error;           // 点名那一次编不出来时的点名（非空 ⇒ 这一格没有值）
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

// 产物那一半（整份动作编码成 VMD 字节 + 它的 sha256）的**按需**读数：只有点名要它的请求才走这条路。
// 与写回那一刻用的是同一个编码器与同一份 sha256 实现 ⇒ 点名读到的就是那条路会写出的那批字节；
// 没点名时一次都不算 —— 那正是常规命令不再为它付钱的原因。
struct EditProductEvidence {
    bool ok = false;
    std::size_t bytes = 0;
    std::string sha256;
    std::string problem;                 // 编不出来时的点名（非空 ⇒ ok=false）
};

EditProductEvidence product_evidence(const TimelineSession &session);

// 把点名要来的那一份读数放进一次写回的结果里。读它的人必须**点名**：缝自己不再顺手编一遍，
// 于是「谁读到了产物」这件事在代码里看得见，而不是靠"每条命令都替它算过"。
void fill_product_evidence(EditOutcome &outcome, const TimelineSession &session);

bool restore_bypass_from_environment(std::string *warn_line);


bool edit_bypass_from_environment(std::string *warn_line);

std::string edit_request_json(const EditRequest &request);
std::string edit_outcome_json(const EditOutcome &outcome);

}  // namespace gui
}  // namespace mmdm
