#include "gui/edit_seam.h"

#include "eval/ik_constraint_graph.h"   // ★ 票 40：约束图的唯一序列化器/解析器（会话持有的那份）
#include "eval/vmd_draft.h"        // ★ 唯一一份「内部动作 -> 文件级 VMD」（票 32 从 collapse 搬出来的）
#include "gui/timeline.h"          // TimelineSession（唯一的可变 Scene 出口 + 会话级 edit_digest()）
#include "io/json_writer.h"
#include "io/vmd_file.h"           // io::write_vmd_bytes（写字节的唯一实现）
#include "operators/registry.h"
#include "report/sha256.h"

#include <cstdint>
#include <cstdlib>
#include <cstring>

namespace mmdm {
namespace gui {
namespace {

std::string float_text(float value) { return json::number(value); }

std::string vec3_text(const Vec3 &value) {
    return float_text(value.x) + "," + float_text(value.y) + "," + float_text(value.z);
}

std::string quat_text(const Quat &value) {
    return float_text(value.x) + "," + float_text(value.y) + "," + float_text(value.z) + "," +
           float_text(value.w);
}

std::string status_text(InvokeStatus status, bool ok) {
    switch (status) {
        case InvokeStatus::Ok: return ok ? "ok" : "operator-failed";
        case InvokeStatus::UnknownOperator: return "unknown-operator";
        case InvokeStatus::InvalidParams: return "invalid-params";
        case InvokeStatus::FlagScopeRefused: return "flag-scope-refused";
        case InvokeStatus::NoInvoke: return "no-invoke";
    }
    return "?";
}

constexpr const char *kFailPrefix = "[FAIL] ";

std::string first_fail_text(const std::vector<std::string> &lines) {
    for (const std::string &line : lines) {
        if (line.compare(0, std::strlen(kFailPrefix), kFailPrefix) == 0) {
            return line.substr(std::strlen(kFailPrefix));
        }
    }
    return std::string();
}

std::string joined_log(const std::vector<std::string> &lines) {
    std::string out;
    for (const std::string &line : lines) {
        if (!out.empty()) out += "\n";
        out += line;
    }
    return out;
}

std::string bytes_sha256(const std::vector<std::uint8_t> &bytes) {
    Sha256 hash;
    if (!bytes.empty()) hash.update(bytes.data(), bytes.size());
    return hash.hex_digest();
}

bool encode_product(const Scene &scene, std::vector<std::uint8_t> &bytes, std::string *error) {
    if (scene.models.empty()) {
        *error = "会话里没有模型实例，编不出产物";
        return false;
    }
    Motion camera_motion;
    camera_motion.camera_keyframes = scene.camera_keyframes;
    const VmdDraft draft =
        draft_from_motion(scene.models[0], camera_motion, UnkeyedPlacement::Anchored);
    std::string write_error;
    std::vector<std::string> write_warnings;
    if (!io::write_vmd_bytes(draft.to_vmd_file(), bytes, &write_error, &write_warnings)) {
        *error = write_error;
        return false;
    }
    return true;
}

void bypass_direct_write(Scene &scene, const EditRequest &request) {
    if (scene.models.empty()) return;
    Motion &motion = scene.models[0].motion;
    BoneTrack *track = nullptr;
    for (BoneTrack &candidate : motion.bone_tracks) {
        if (!request.bone_name.empty() && candidate.bone_name == request.bone_name) {
            track = &candidate;
            break;
        }
    }
    if (request.kind == EditKind::Delete) {
        if (track == nullptr) return;
        for (std::size_t i = 0; i < track->keyframes.size(); i++) {
            if (track->keyframes[i].frame == static_cast<FrameIndex>(request.frame)) {
                track->keyframes.erase(track->keyframes.begin() + static_cast<std::ptrdiff_t>(i));
                return;
            }
        }
        return;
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
    track->keyframes.push_back(key);
}

void bypass_direct_restore(Scene &scene, const BoneKeyRestore &restore) {
    if (scene.models.empty() || restore.model >= scene.models.size()) return;
    Motion &motion = scene.models[restore.model].motion;
    BoneTrack *track = nullptr;
    for (BoneTrack &candidate : motion.bone_tracks) {
        if (candidate.bone_name == restore.bone) {
            track = &candidate;
            break;
        }
    }
    if (!restore.record_present) {
        if (track == nullptr) return;
        for (std::size_t i = 0; i < track->keyframes.size(); i++) {
            if (track->keyframes[i].frame == restore.frame) {
                track->keyframes.erase(track->keyframes.begin() + static_cast<std::ptrdiff_t>(i));
                return;
            }
        }
        return;
    }
    if (track == nullptr) {
        BoneTrack fresh;
        fresh.bone_name = restore.bone;
        motion.bone_tracks.push_back(fresh);
        track = &motion.bone_tracks.back();
    }
    for (BoneKeyframe &key : track->keyframes) {
        if (key.frame == restore.frame) {
            key = restore.record;
            return;
        }
    }
    track->keyframes.push_back(restore.record);
}

void bypass_direct_takeover(TimelineSession &session, const std::string &chain, int frame,
                            const IkTakeoverRestore *restore) {
    (void)chain;
    IkConstraintGraph *graph = session.ik_graph_for_write_back();
    if (graph == nullptr) return;
    if (restore != nullptr) {
        IkConstraintGraph recorded;
        std::string error;
        if (!ik_constraint_graph_from_text(restore->graph_text, recorded, error)) return;
        graph->takeover = recorded.takeover;
        return;
    }
    graph->mark(static_cast<FrameIndex>(frame), false, Vec3{});
}
}  // namespace

std::string carrier_not_reproducible_text(const CarrierVerdict &verdict) {
    char buffer[2048];
    std::snprintf(buffer, sizeof(buffer),
                  "motion_edit.source_not_reproducible: re-encoding the source motion WITHOUT any edit gives "
                  "%zu bytes against the source file's %zu, and the first difference is at byte %zu. The GUI "
                  "does NOT refuse the save, and that is a DELIBERATE difference from the CLI's motion_set_key "
                  "(which refuses the same file with the same judgement): in a GUI, losing the work you just "
                  "did is worse than bytes changing WITH the reason named out loud. So the file this session "
                  "writes is NOT byte-identical to the source in the sections the internal motion cannot carry. "
                  "Typical causes: a light or self shadow section (the internal motion has no channel for "
                  "them), an IK section whose 'visible' byte is not 0/1, or a file whose record order the "
                  "internal representation cannot carry (vmd.file_order_unavailable). collapse and "
                  "motion_set_key refuse the same files with the same judgement",
                  verdict.reencoded_bytes, verdict.source_bytes, verdict.first_difference);
    return std::string(buffer);
}

std::string carrier_identical_text(const CarrierVerdict &verdict) {
    char buffer[512];
    std::snprintf(buffer, sizeof(buffer),
                  "motion_edit.carrier: re_encoded=%zu bytes source=%zu bytes identical=true (the untouched "
                  "records are the source file's own bytes -- verified at load, not assumed)",
                  verdict.reencoded_bytes, verdict.source_bytes);
    return std::string(buffer);
}

const char *edit_kind_name(EditKind kind) { return kind == EditKind::Set ? "set" : "delete"; }

const char *edit_operator_name(EditKind kind) {
    return kind == EditKind::Set ? kEditOperatorSetName : kEditOperatorDeleteName;
}

bool restore_bypass_from_environment(std::string *warn_line) {
    const char *text = std::getenv("MMDM_RESTORE_BYPASS");
    const bool bypass = (text != nullptr && std::strcmp(text, "direct-write") == 0);
    if (warn_line != nullptr) {
        warn_line->clear();
        if (bypass) {
            *warn_line = "[WARN] edit seam: $MMDM_RESTORE_BYPASS=direct-write 已注入：**绕过算子**直接改动作"
                         "（撤销的恢复路径被直接写掉了）。这是**测试注入**（反证：绕过算子直接改数据必须"
                         "红 —— 与票 33 的 $MMDM_EDIT_BYPASS 同一条守卫），不是正常路径。";
        } else if (text != nullptr && *text != '\0') {
            *warn_line = std::string("[WARN] edit seam: $MMDM_RESTORE_BYPASS='") + text +
                         "' 认不出来（只认 'direct-write'）；按**没注入**处理 —— 拼错的注入不许静默生效。";
        }
    }
    return bypass;
}

bool edit_bypass_from_environment(std::string *warn_line) {
    const char *text = std::getenv("MMDM_EDIT_BYPASS");
    const bool bypass = (text != nullptr && std::strcmp(text, "direct-write") == 0);
    if (warn_line != nullptr) {
        warn_line->clear();
        if (bypass) {
            *warn_line = "[WARN] edit seam: $MMDM_EDIT_BYPASS=direct-write 已注入：**绕过缝**直接往动作里"
                         "塞了一个键（= 票面第 4 条禁止的那条路）。这是**测试注入**（反证："
                         "绕过算子直接改数据必须红），不是正常路径。";
        } else if (text != nullptr && *text != '\0') {
            *warn_line = std::string("[WARN] edit seam: $MMDM_EDIT_BYPASS='") + text +
                         "' 认不出来（只认 'direct-write'）；按**没注入**处理 —— 拼错的注入不许静默生效。";
        }
    }
    return bypass;
}

EditOutcome apply_edit_request(TimelineSession &session, const EditRequest &request,
                               const mmdm::BoneSelection *selection,
                               const CarrierVerdict *carrier) {
    Scene &scene = session.scene_for_write_back();
    EditOutcome outcome;
    outcome.attempted = true;
    outcome.carrier_checked = carrier != nullptr && carrier->checked;
    outcome.carrier_not_reproducible = carrier != nullptr && carrier->not_reproducible();
    if (carrier != nullptr && carrier->checked) {
        outcome.carrier_problem = outcome.carrier_not_reproducible
                                      ? carrier_not_reproducible_text(*carrier)
                                      : carrier_identical_text(*carrier);
        outcome.log = log_line(outcome.carrier_not_reproducible ? LogLevel::Warn : LogLevel::Info,
                               outcome.carrier_problem);
    }
    outcome.operator_name = edit_operator_name(request.kind);
    outcome.before_sha256 = session.edit_digest();

    std::string bypass_warning;
    const bool bypass = edit_bypass_from_environment(&bypass_warning);
    if (!bypass_warning.empty()) {
        outcome.log += (outcome.log.empty() ? "" : "\n") + bypass_warning;
    }

    Params params;
    params["bone"] = request.bone_name;
    params["frame"] = std::to_string(request.frame);
    if (request.kind == EditKind::Set) {
        if (request.has_translation) params["translation"] = vec3_text(request.transform.translate);
        if (request.has_rotation) params["rotation"] = quat_text(request.transform.rotate);
    }

    InteractionContext ctx;
    ctx.scene = &scene;
    ctx.active_model = 0;                       // 单实例（票 15/16 的会话形状；多实例是票 20）
    ctx.frame = static_cast<FrameIndex>(request.frame);
    ctx.journal = &session.undo_stack();
    ctx.selection = selection;                  // 宿主的选择状态（只读视图；两个编辑算子不读它）

    outcome.operator_found = (Registry::instance().find(outcome.operator_name) != nullptr);

    // 为什么不是"注册表里有没有这个名字"：算子存在但**没被调用**（例如缝被人改成直接改数据）也必须红。
    bool ran_operator = false;
    if (bypass) {
        bypass_direct_write(scene, request);
        outcome.status = "bypassed";
        outcome.problem = "写回**绕过了**算子（$MMDM_EDIT_BYPASS=direct-write）：编辑数据被直接改掉了";
        outcome.ok = false;
    } else {
        OperatorResult result;
        std::string problem;
        const InvokeStatus status = run_operator_invoke(outcome.operator_name, params, ctx, result, &problem);
        outcome.status = status_text(status, result.ok);
        outcome.problem = !problem.empty() ? problem : first_fail_text(result.log);
        outcome.log = joined_log(result.log);
        outcome.ok = (status == InvokeStatus::Ok && result.ok);
        ran_operator = (status == InvokeStatus::Ok && result.ok);
    }

    outcome.after_sha256 = session.edit_digest();
    outcome.wrote_edit = (outcome.before_sha256 != outcome.after_sha256);
    outcome.changed = outcome.wrote_edit;

    //（实测踩过：$MMDM_EDIT_BYPASS 一度因为算子已存在而溜过去，rc=0）。★
    if (outcome.wrote_edit && !ran_operator) {
        outcome.bypassed = true;
        outcome.ok = false;
        outcome.problem = "写回之后**编辑数据变了**（" + outcome.before_sha256 + " -> " +
                          outcome.after_sha256 + "），可是算子 '" + outcome.operator_name +
                          "' 一次都没跑成（" +
                          (outcome.operator_found ? "它在注册表里，但这一跑没走到它" : "注册表里没有它") +
                          "）⇒ 有人绕过了唯一的写回缝，直接改了 Motion/Scene。"
                          "票面第 4 条禁止这件事（ADR-0007：GUI 层不含业务逻辑、数据只有算子能改）。";
        outcome.log += (outcome.log.empty() ? "" : "\n") +
                       log_line(LogLevel::Fail, outcome.problem);
    }
    if (outcome.bypassed) return outcome;

    if (outcome.ok && outcome.wrote_edit) {
        std::vector<std::uint8_t> bytes;
        std::string encode_error;
        if (!encode_product(scene, bytes, &encode_error)) {
            outcome.ok = false;
            outcome.product_error = "写回缝：把会话的动作编码成 VMD 字节失败（" + encode_error + "）";
            outcome.problem = outcome.product_error;
            outcome.log += (outcome.log.empty() ? "" : "\n") +
                           log_line(LogLevel::Fail, outcome.product_error);
        } else {
            outcome.product_bytes = bytes.size();
            outcome.product_sha256 = bytes_sha256(bytes);
        }
    }
    return outcome;
}


EditOutcome apply_restore_request(TimelineSession &session, const BoneKeyRestore &restore,
                                  const mmdm::BoneSelection *selection, const CarrierVerdict *carrier) {
    Scene &scene = session.scene_for_write_back();
    EditOutcome outcome;
    outcome.attempted = true;
    outcome.operator_name = kEditOperatorRestoreName;
    outcome.carrier_checked = carrier != nullptr && carrier->checked;
    outcome.carrier_not_reproducible = carrier != nullptr && carrier->not_reproducible();
    if (carrier != nullptr && carrier->checked) {
        outcome.carrier_problem = outcome.carrier_not_reproducible ? carrier_not_reproducible_text(*carrier)
                                                                  : carrier_identical_text(*carrier);
        outcome.log = log_line(outcome.carrier_not_reproducible ? LogLevel::Warn : LogLevel::Info,
                               outcome.carrier_problem);
    }
    outcome.before_sha256 = session.edit_digest();   // 会话级（Scene + 图那一格）

    std::string bypass_warning;
    const bool bypass = restore_bypass_from_environment(&bypass_warning);
    if (!bypass_warning.empty()) {
        outcome.log += (outcome.log.empty() ? "" : "\n") + bypass_warning;
    }

    Params params;
    params["bone"] = restore.bone;
    params["frame"] = std::to_string(restore.frame);

    InteractionContext ctx;
    ctx.scene = &scene;
    ctx.active_model = restore.model;
    ctx.frame = restore.frame;
    ctx.journal = nullptr;          // ★ 恢复不压栈 ★（栈动的是游标；见头文件）
    ctx.selection = selection;
    ctx.restore = &restore;

    outcome.operator_found = (Registry::instance().find(outcome.operator_name) != nullptr);

    bool ran_operator = false;
    if (bypass) {
        bypass_direct_restore(scene, restore);
        outcome.status = "bypassed";
        outcome.problem = "恢复**绕过了**算子（$MMDM_RESTORE_BYPASS=direct-write）：编辑数据被直接改掉了";
        outcome.ok = false;
    } else {
        OperatorResult result;
        std::string problem;
        const InvokeStatus status = run_operator_invoke(outcome.operator_name, params, ctx, result, &problem);
        outcome.status = status_text(status, result.ok);
        outcome.problem = !problem.empty() ? problem : first_fail_text(result.log);
        outcome.log = joined_log(result.log);
        outcome.ok = (status == InvokeStatus::Ok && result.ok);
        ran_operator = outcome.ok;
    }

    outcome.after_sha256 = session.edit_digest();
    outcome.wrote_edit = (outcome.before_sha256 != outcome.after_sha256);
    outcome.changed = outcome.wrote_edit;

    if (outcome.wrote_edit && !ran_operator) {
        outcome.bypassed = true;
        outcome.ok = false;
        outcome.problem = "恢复之后**编辑数据变了**（" + outcome.before_sha256 + " -> " + outcome.after_sha256 +
                          "），可是算子 '" + outcome.operator_name + "' 一次都没跑成（" +
                          (outcome.operator_found ? "它在注册表里，但这一跑没走到它" : "注册表里没有它") +
                          "）⇒ 有人绕过了唯一的写回缝，直接改了 Motion/Scene。撤销与编辑走的是**同一条**"
                          "守卫（ADR-0007 / ADR-0012）。";
        outcome.log += (outcome.log.empty() ? "" : "\n") + log_line(LogLevel::Fail, outcome.problem);
    }
    if (outcome.bypassed) return outcome;

    if (outcome.ok && outcome.wrote_edit) {
        std::vector<std::uint8_t> bytes;
        std::string encode_error;
        if (!encode_product(scene, bytes, &encode_error)) {
            outcome.ok = false;
            outcome.product_error = "写回缝：把会话的动作编码成 VMD 字节失败（" + encode_error + "）";
            outcome.problem = outcome.product_error;
            outcome.log += (outcome.log.empty() ? "" : "\n") + log_line(LogLevel::Fail, outcome.product_error);
        } else {
            outcome.product_bytes = bytes.size();
            outcome.product_sha256 = bytes_sha256(bytes);
        }
    }
    return outcome;
}

TakeoverBypass takeover_bypass_from_environment(std::string *warn_line) {
    const char *text = std::getenv("MMDM_TAKEOVER_BYPASS");
    TakeoverBypass bypass = TakeoverBypass::None;
    std::string why;
    if (text != nullptr && *text != '\0') {
        if (std::strcmp(text, "direct-write") == 0) {
            bypass = TakeoverBypass::Both;
            why = "（IK 接管标记与按记录恢复**两个方向**都被直接写掉了）";
        } else if (std::strcmp(text, "direct-write-mark") == 0) {
            bypass = TakeoverBypass::Mark;
            why = "（只绕**标记**方向：恢复方向仍然走算子）";
        } else if (std::strcmp(text, "direct-write-restore") == 0) {
            bypass = TakeoverBypass::Restore;
            why = "（只绕**恢复**方向：标记方向仍然走算子）";
        }
    }
    if (warn_line != nullptr) {
        warn_line->clear();
        if (bypass != TakeoverBypass::None) {
            *warn_line = "[WARN] edit seam: $MMDM_TAKEOVER_BYPASS=" + std::string(text) + " 已注入：**绕过算子**"
                         "直接改图" + why + "。这是**测试注入**（反证：绕过算子直接改数据必须红 —— 与票 33 的"
                         "$MMDM_EDIT_BYPASS、票 17 的 $MMDM_RESTORE_BYPASS 同一条守卫），不是正常路径。";
        } else if (text != nullptr && *text != '\0') {
            *warn_line = std::string("[WARN] edit seam: $MMDM_TAKEOVER_BYPASS='") + text +
                         "' 认不出来（只认 'direct-write' / 'direct-write-mark' / 'direct-write-restore'）；"
                         "按**没注入**处理 —— 拼错的注入不许静默生效。";
        }
    }
    return bypass;
}

namespace {
EditOutcome apply_takeover_call(TimelineSession &session, const Params &params, int frame,
                                const IkTakeoverRestore *restore, bool journal_edit,
                                const mmdm::BoneSelection *selection, TakeoverBypass bypass,
                                const std::string &bypass_warning) {
    EditOutcome outcome;
    outcome.attempted = true;
    outcome.operator_name = kTakeoverOperatorName;
    outcome.before_sha256 = session.edit_digest();
    // 打一行"已注入"会让读日志的人以为这一跑也绕过了）。
    const bool bypass_here = (bypass == TakeoverBypass::Both) ||
                             (bypass == TakeoverBypass::Mark && journal_edit) ||
                             (bypass == TakeoverBypass::Restore && !journal_edit);
    // （Bypass::None + 非空 warning = "认不出来"）—— 后者若被吞掉，拼错的注入就成了静默无操作。
    if (!bypass_warning.empty() && (bypass_here || bypass == TakeoverBypass::None)) {
        outcome.log = bypass_warning;
    }

    InteractionContext ctx;
    ctx.scene = &session.scene_for_write_back();   // 借用视图（ik_takeover 不读动作，但"非空 = 会话可用"）
    ctx.active_model = 0;
    ctx.frame = static_cast<FrameIndex>(frame);
    ctx.journal = journal_edit ? &session.undo_stack() : nullptr;
    ctx.selection = selection;
    ctx.ik_graph = session.ik_graph_for_write_back();
    ctx.takeover_restore = restore;

    outcome.operator_found = (Registry::instance().find(outcome.operator_name) != nullptr);
    bool ran_operator = false;
    if (bypass_here) {
        const std::string chain = params.count("chain") != 0 ? params.at("chain") : std::string();
        bypass_direct_takeover(session, chain, frame, restore);
        outcome.status = "bypassed";
        outcome.problem = "图那一半的写回**绕过了**算子（$MMDM_TAKEOVER_BYPASS=direct-write）："
                          "会话持有的那份图被直接改掉了";
        outcome.ok = false;
    } else {
        OperatorResult result;
        std::string problem;
        const InvokeStatus status = run_operator_invoke(outcome.operator_name, params, ctx, result, &problem);
        outcome.status = status_text(status, result.ok);
        outcome.problem = !problem.empty() ? problem : first_fail_text(result.log);
        outcome.log += (outcome.log.empty() ? "" : "\n") + joined_log(result.log);
        outcome.ok = (status == InvokeStatus::Ok && result.ok);
        ran_operator = (status == InvokeStatus::Ok && result.ok);
    }

    outcome.after_sha256 = session.edit_digest();
    outcome.wrote_edit = (outcome.before_sha256 != outcome.after_sha256);
    outcome.changed = outcome.wrote_edit;

    if (outcome.wrote_edit && !ran_operator) {
        outcome.bypassed = true;
        outcome.ok = false;
        outcome.problem = "图那一半写回之后**编辑数据变了**（" + outcome.before_sha256 + " -> " +
                          outcome.after_sha256 + "），可是算子 '" + outcome.operator_name +
                          "' 一次都没跑成（" +
                          (outcome.operator_found ? "它在注册表里，但这一跑没走到它" : "注册表里没有它") +
                          "）⇒ 有人绕过了唯一的写回缝，直接改了会话持有的约束图（IK 接管标记）。"
                          "ADR-0011 的补记：图的写与动作的写是同一条不变量 —— 一个状态只有一个写者。";
        outcome.log += (outcome.log.empty() ? "" : "\n") + log_line(LogLevel::Fail, outcome.problem);
    }
    if (outcome.bypassed) return outcome;

    // 为什么不是动作字节：这一半改的不是动作（动作那一半的产品由 apply_edit_request 编）。
    if (outcome.ok) {
        const std::string text = session.ik_graph_text();
        outcome.product_bytes = text.size();
        Sha256 hash;
        if (!text.empty()) hash.update(reinterpret_cast<const std::uint8_t *>(text.data()), text.size());
        outcome.product_sha256 = hash.hex_digest();
    }
    return outcome;
}
}  // namespace

EditOutcome apply_takeover_request(TimelineSession &session, const IkTakeoverRequest &request,
                                   const mmdm::BoneSelection *selection) {
    std::string bypass_warning;
    const TakeoverBypass bypass = takeover_bypass_from_environment(&bypass_warning);
    Params params;
    params["chain"] = request.chain;
    params["frame"] = std::to_string(request.frame);
    return apply_takeover_call(session, params, request.frame, nullptr, /*journal_edit=*/true, selection, bypass,
                               bypass_warning);
}

EditOutcome apply_takeover_restore_request(TimelineSession &session, const IkTakeoverRestore &restore,
                                           const mmdm::BoneSelection *selection) {
    std::string bypass_warning;
    const TakeoverBypass bypass = takeover_bypass_from_environment(&bypass_warning);
    const Params params;
    return apply_takeover_call(session, params, static_cast<int>(restore.frame), &restore, /*journal_edit=*/false,
                               selection, bypass, bypass_warning);
}

std::string edit_request_json(const EditRequest &request) {
    return "{\"kind\":" + json::quote(edit_kind_name(request.kind)) +
           ",\"frame\":" + json::integer(request.frame) +
           ",\"bone\":" + json::integer(request.bone) +
           ",\"bone_name\":" + json::quote(request.bone_name) +
           ",\"has_translation\":" + std::string(request.has_translation ? "true" : "false") +
           ",\"has_rotation\":" + std::string(request.has_rotation ? "true" : "false") +
           ",\"transform\":" + gizmo_transform_json(request.transform) + "}";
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
           ",\"carrier_checked\":" + std::string(outcome.carrier_checked ? "true" : "false") +
           ",\"carrier_not_reproducible\":" + std::string(outcome.carrier_not_reproducible ? "true" : "false") +
           ",\"carrier_problem\":" + json::quote(outcome.carrier_problem) +
           ",\"wrote_edit\":" + std::string(outcome.wrote_edit ? "true" : "false") +
           ",\"changed\":" + std::string(outcome.changed ? "true" : "false") +
           ",\"bypassed\":" + std::string(outcome.bypassed ? "true" : "false") +
           ",\"product_bytes\":" + json::integer(static_cast<long long>(outcome.product_bytes)) +
           ",\"product_sha256\":" + json::quote(outcome.product_sha256) +
           ",\"product_error\":" + json::quote(outcome.product_error) +
           ",\"log\":" + json::quote(outcome.log) + "}";
}

}  // namespace gui
}  // namespace mmdm
