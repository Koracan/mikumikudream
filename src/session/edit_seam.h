#pragma once

#include "core/edit_payloads.h"
#include "core/model_asset.h"
#include "session/gizmo.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace session {

enum class EditKind { Set, Delete };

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

struct IkTakeoverRequest {
    std::size_t model = 0;
    std::string chain;
    int frame = 0;
};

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

}
}
