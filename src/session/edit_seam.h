#pragma once

#include "core/model_asset.h"
#include "eval/camera_edit.h"
#include "session/gizmo.h"
#include "operators/interaction_context.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace session {

class TimelineSession;

constexpr const char *kEditOperatorSetName = "motion_set_key";
constexpr const char *kEditOperatorDeleteName = "motion_delete_key";
constexpr const char *kEditOperatorName = kEditOperatorSetName;

enum class EditKind { Set, Delete };

const char *edit_kind_name(EditKind kind);
const char *edit_operator_name(EditKind kind);

struct EditRequest {
    //   这一笔写进哪一个模型：调用者按当前模型那一格填它（与 BoneKeyRestore::model 同一个形状）。
    std::size_t model = 0;
    EditKind kind = EditKind::Set;
    int frame = 0;
    int bone = -1;
    std::string bone_name;
    GizmoTransform transform;
    bool has_translation = false;
    bool has_rotation = false;
};

struct CarrierVerdict {
    bool checked = false;
    bool ok = false;
    std::string error;
    bool matches_source = false;
    std::size_t reencoded_bytes = 0;
    std::size_t source_bytes = 0;
    std::size_t first_difference = 0;
    std::string unchecked_reason;
    bool not_reproducible() const { return checked && ok && !matches_source; }
};

std::string carrier_not_reproducible_text(const CarrierVerdict &verdict);
//   判词之后那一段：这一份动作留在会话里、写回去时同一句还会说一遍，以及"GUI 为什么不拒绝存盘"。两条装载路
//   （工程文件那一路与动作那道门）说的是同一段话，所以它只写在这一处。
std::string carrier_stays_in_the_session_text();
std::string carrier_identical_text(const CarrierVerdict &verdict);

struct EditOutcome {
    bool attempted = false;
    bool operator_found = false;
    bool ok = false;
    std::string operator_name;
    std::string status;
    std::string problem;
    std::string log;
    std::string before_sha256;
    std::string after_sha256;
    bool wrote_edit = false;
    bool changed = false;
    std::size_t product_bytes = 0;
    std::string product_sha256;
    std::string product_error;
    bool carrier_checked = false;
    bool carrier_not_reproducible = false;
    std::string carrier_problem;
};

constexpr const char *kEditOperatorRestoreName = "motion_restore_record";

//   一个形态键的一笔：与骨键那条同一个形状（哪一份、哪一帧、哪一个数），走的是同一个写回缝的另一条算子。
struct MorphEditRequest {
    std::size_t model = 0;
    int frame = 0;
    std::string morph;
    float weight = 0.0f;
};

//   场景镜头轨上的一条键：与骨键、形态键同一个形状（哪一帧、哪六个数），走同一道写回缝的那一条算子。
//   它没有模型维度 —— 镜头轨属于场景。
struct CameraKeyRequest {
    int frame = 0;
    Vec3 look_at;
    Vec3 angle;
    float distance = 0.0f;
    float fov_degrees = 30.0f;
    bool perspective = true;
};

EditOutcome apply_camera_key_request(TimelineSession &session, const CameraKeyRequest &request);

constexpr const char *kTakeoverOperatorName = "ik_takeover";

struct IkTakeoverRequest {
    std::size_t model = 0;
    std::string chain;
    int frame = 0;
};

EditOutcome apply_takeover_request(TimelineSession &session, const IkTakeoverRequest &request,
                                   const mmdm::BoneSelection *selection = nullptr);

EditOutcome apply_edit_request(TimelineSession &session, const EditRequest &request,
                               const mmdm::BoneSelection *selection = nullptr, const CarrierVerdict *carrier = nullptr);

EditOutcome apply_restore_request(TimelineSession &session, const BoneKeyRestore &restore,
                                  const mmdm::BoneSelection *selection = nullptr,
                                  const CarrierVerdict *carrier = nullptr);

EditOutcome apply_morph_edit_request(TimelineSession &session, const MorphEditRequest &request,
                                     const CarrierVerdict *carrier = nullptr);

//   场景镜头轨上的一帧：这一笔走 motion_delete_camera_key，一条键一条撤销项（撤销项由那一次算子写进撤销栈）。
EditOutcome apply_camera_delete_request(TimelineSession &session, int frame);

//   形态键的"拿掉一条记录"与撤销共用这一处实现：an_edit=true 时这一笔记到撤销栈上（删一个键是一次编辑），
//   false 时它什么都不记（撤销 / 重做自己那一趟不能再记一次）。
EditOutcome apply_morph_restore_request(TimelineSession &session, const MorphKeyRestore &restore,
                                        const CarrierVerdict *carrier = nullptr, bool an_edit = false);

struct EditProductEvidence {
    bool ok = false;
    std::size_t bytes = 0;
    std::string sha256;
    //   产物里那几样键各几条（读的是写出去的那一份文件）。
    std::size_t bone_keys = 0;
    std::size_t morph_keys = 0;
    std::size_t camera_keys = 0;
    std::string problem;
};

void fill_product_evidence(EditOutcome &outcome, const TimelineSession &session, std::size_t model);

std::string edit_request_json(const EditRequest &request);
std::string edit_outcome_json(const EditOutcome &outcome);

}
}
