// 票 16：写回缝的实现（形状、阻塞与两条反证写在 edit_seam.h）。
#include "gui/edit_seam.h"

#include "gui/gizmo.h"
#include "gui/timeline.h"          // scene_edit_digest（编辑数据只读摘要的唯一实现）
#include "io/json_writer.h"
#include "operators/registry.h"
#include "report/sha256.h"

#include <cstdlib>
#include <cstring>

namespace mmdm {
namespace gui {
namespace {

std::string float_text(float value) { return json::number(value); }

std::string status_text(RunStatus status, bool ok) {
    switch (status) {
        case RunStatus::Ok: return ok ? "ok" : "operator-failed";
        case RunStatus::UnknownOperator: return "unknown-operator";
        case RunStatus::InvalidParams: return "invalid-params";
        case RunStatus::FlagScopeRefused: return "flag-scope-refused";
        case RunStatus::NoExecute: return "no-execute";
    }
    return "?";
}

std::string joined_log(const std::vector<std::string> &lines) {
    std::string out;
    for (const std::string &line : lines) {
        if (!out.empty()) out += "\n";
        out += line;
    }
    return out;
}

}  // namespace

bool edit_bypass_from_environment(std::string *warn_line) {
    const char *text = std::getenv("MMDM_EDIT_BYPASS");
    const bool bypass = (text != nullptr && std::strcmp(text, "direct-write") == 0);
    if (warn_line != nullptr) {
        warn_line->clear();
        if (bypass) {
            *warn_line = "[WARN] edit seam: $MMDM_EDIT_BYPASS=direct-write 已注入：**绕过缝**直接往动作里"
                         "塞了一个键（= 票面第 4 条禁止的那条路）。这是**测试注入**（票 16 的反证："
                         "绕过算子直接改数据必须红），不是正常路径。";
        } else if (text != nullptr && *text != '\0') {
            *warn_line = std::string("[WARN] edit seam: $MMDM_EDIT_BYPASS='") + text +
                         "' 认不出来（只认 'direct-write'）；按**没注入**处理 —— 拼错的注入不许静默生效。";
        }
    }
    return bypass;
}

EditOutcome apply_edit_request(Scene &scene, const EditRequest &request) {
    EditOutcome outcome;
    outcome.attempted = true;
    outcome.operator_name = kEditOperatorName;
    outcome.before_sha256 = scene_edit_digest(scene);

    std::string bypass_warning;
    const bool bypass = edit_bypass_from_environment(&bypass_warning);
    if (!bypass_warning.empty()) outcome.log = bypass_warning;

    // ---- 参数表：命令行可达的那一份（与算子的 --help 逐字同源；名字是兼容性承诺）----
    Params params;
    params["frame"] = std::to_string(request.frame);
    if (!request.bone_name.empty()) params["bone"] = request.bone_name;
    else if (request.bone >= 0) params["bone"] = std::to_string(request.bone);
    params["translate"] = float_text(request.transform.translate.x) + "," +
                          float_text(request.transform.translate.y) + "," +
                          float_text(request.transform.translate.z);
    params["rotate"] = float_text(request.transform.rotate.x) + "," +
                       float_text(request.transform.rotate.y) + "," +
                       float_text(request.transform.rotate.z) + "," +
                       float_text(request.transform.rotate.w);
    params["interp"] = std::to_string(request.interp.x1) + "," + std::to_string(request.interp.y1) + "," +
                       std::to_string(request.interp.x2) + "," + std::to_string(request.interp.y2);
    if (!request.model_path.empty()) params["model"] = request.model_path;
    if (!request.motion_path.empty()) params["motion"] = request.motion_path;
    if (!request.output_path.empty()) params["output"] = request.output_path;

    outcome.operator_found = (Registry::instance().find(kEditOperatorName) != nullptr);

    if (bypass) {
        // ★ 被禁止的那条路（只有测试注入会走）★：直接改动作。
        // 它写出来的东西**必须**被下面那条不变量抓住（"编辑数据变了、算子却一次都没跑"）。
        if (!scene.models.empty()) {
            Motion &motion = scene.models[0].motion;
            BoneTrack *track = nullptr;
            for (BoneTrack &candidate : motion.bone_tracks) {
                if (!request.bone_name.empty() && candidate.bone_name == request.bone_name) {
                    track = &candidate;
                    break;
                }
            }
            if (track == nullptr) {
                BoneTrack fresh;
                fresh.bone_name = request.bone_name;
                motion.bone_tracks.push_back(fresh);
                track = &motion.bone_tracks.back();
            }
            BoneKeyframe key;
            key.frame = static_cast<FrameIndex>(request.frame);
            key.translation = request.transform.translate;
            key.rotation = Vec4{request.transform.rotate.x, request.transform.rotate.y,
                                request.transform.rotate.z, request.transform.rotate.w};
            key.ix = request.interp;
            key.iy = request.interp;
            key.iz = request.interp;
            key.irotation = request.interp;
            track->keyframes.push_back(key);
        }
        outcome.status = "bypassed";
        outcome.problem = "写回**绕过了**算子（$MMDM_EDIT_BYPASS=direct-write）：编辑数据被直接改掉了";
    } else if (!outcome.operator_found) {
        // 算子不在注册表里：**拒绝**，一个字节都不改（"拒绝 = 什么都没做"）。
        OperatorResult refused;
        std::string problem;
        std::string op_log;
        run_operator(kEditOperatorName, params, refused, &problem);
        outcome.status = "unknown-operator";
        outcome.problem = problem;
        const std::string refused_log = joined_log(refused.log);
        if (!refused_log.empty()) {
            if (!outcome.log.empty()) outcome.log += "\n";
            outcome.log += refused_log;
        }
        outcome.ok = false;
    } else {
        OperatorResult result;
        std::string problem;
        const RunStatus status = run_operator(kEditOperatorName, params, result, &problem);
        outcome.status = status_text(status, result.ok);
        outcome.problem = problem;
        outcome.log = joined_log(result.log);
        outcome.ok = (status == RunStatus::Ok && result.ok);
        // 产品字节（算子真的写了 --output 时）：它的摘要就是"GUI 写回 == 算子产物"的通货。
        // 重装那一半属于票 32 的核心函数（in-memory），留在这里等它落地 —— 现在**没有**绿的证据。
    }

    outcome.after_sha256 = scene_edit_digest(scene);
    outcome.wrote_edit = (outcome.before_sha256 != outcome.after_sha256);

    // ★ 不变量（票面第 4 条的守卫）★：编辑数据变了 ⇒ 变的来源只能是**算子跑过**。
    // 变了却连算子都没跑 = 有人绕过了这条缝 —— 当场点名、判红（不许静默通过）。
    if (outcome.wrote_edit && !outcome.operator_found) {
        outcome.bypassed = true;
        outcome.ok = false;
        outcome.problem = "写回之后**编辑数据变了**（" + outcome.before_sha256 + " -> " +
                          outcome.after_sha256 + "），可是算子 '" + kEditOperatorName +
                          "' 一次都没跑（注册表里没有它）⇒ 有人绕过了唯一的写回缝，直接改了 Motion/Scene。"
                          "票面第 4 条禁止这件事（ADR-0007：GUI 层不含业务逻辑、数据只有算子能改）。";
        outcome.log += (outcome.log.empty() ? "" : "\n") +
                       log_line(LogLevel::Fail, outcome.problem);
    }
    return outcome;
}

std::string edit_request_json(const EditRequest &request) {
    return "{\"frame\":" + json::integer(request.frame) +
           ",\"bone\":" + json::integer(request.bone) +
           ",\"bone_name\":" + json::quote(request.bone_name) +
           ",\"transform\":" + gizmo_transform_json(request.transform) +
           ",\"interp\":[" + json::integer(request.interp.x1) + "," + json::integer(request.interp.y1) +
           "," + json::integer(request.interp.x2) + "," + json::integer(request.interp.y2) + "]" +
           ",\"model\":" + json::quote(request.model_path) +
           ",\"motion\":" + json::quote(request.motion_path) +
           ",\"output\":" + json::quote(request.output_path) + "}";
}

std::string edit_outcome_json(const EditOutcome &outcome) {
    return "{\"attempted\":" + std::string(outcome.attempted ? "true" : "false") +
           ",\"operator\":" + json::quote(outcome.operator_name) +
           ",\"operator_found\":" + std::string(outcome.operator_found ? "true" : "false") +
           ",\"ok\":" + std::string(outcome.ok ? "true" : "false") +
           ",\"status\":" + json::quote(outcome.status) +
           ",\"problem\":" + json::quote(outcome.problem) +
           ",\"before_sha256\":" + json::quote(outcome.before_sha256) +
           ",\"after_sha256\":" + json::quote(outcome.after_sha256) +
           ",\"wrote_edit\":" + std::string(outcome.wrote_edit ? "true" : "false") +
           ",\"bypassed\":" + std::string(outcome.bypassed ? "true" : "false") +
           ",\"product_sha256\":" + json::quote(outcome.product_sha256) + "}";
}

}  // namespace gui
}  // namespace mmdm
