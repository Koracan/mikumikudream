// 票 16：写回缝的实现。票 33 把它接到票 32 的 invoke 入口上（设计/反证写在 edit_seam.h）。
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

// 旋转：GizmoTransform 里是 Quat，算子要的是 "x,y,z,w" 四个数（**与 VMD 文件里同序**）。
// 不归一化、不动符号：算子的口径是"按你给的数字写"（票 32）。
std::string quat_text(const Quat &value) {
    return float_text(value.x) + "," + float_text(value.y) + "," + float_text(value.z) + "," +
           float_text(value.w);
}

// 票 32 的交互入口的五个状态 -> 本缝的字（与 CLI 的 rc 口径同源：前三个拒绝都是"参数/名字"的问题）。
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

// 算子的**判定**失败（例如"没有键可删"）时，票 32 的 invoke 入口只把话说在日志里
//（problem 那一格留给"参数/名字"那三种拒绝）—— 缝要把它取出来当 problem（不然 rc 红了却没有点名）。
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

// 产品字节：会话的动作 -> 草稿（**唯一**一份规则）-> 字节（**唯一**一个写者）。
// 为什么宿主也要编码一次：算子的 invoke 不写文件（票 32），而"GUI 写回 == 算子产物"这条判据要能
// 无头地被比 —— 比的正是这里算出来的 sha256 与 CLI 产物文件的 sha256。
bool encode_product(const Scene &scene, std::vector<std::uint8_t> &bytes, std::string *error) {
    if (scene.models.empty()) {
        *error = "会话里没有模型实例，编不出产物";
        return false;
    }
    // 相机段来自**场景级**的相机轨（core/scene.h:585；装载时来自 --motion 的相机段）——
    // 与 CLI 的 execute 喂给草稿的是同一批键（它从 load_motion_file 的 camera_out 拿）。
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

// ★ 被禁止的那条路（只有 $MMDM_EDIT_BYPASS=direct-write 会走到）★：直接改动作。
// 它写出来的东西**必须**被 apply_edit_request 末尾那条不变量抓住（"编辑数据变了、算子却没跑"）。
// 反证注入要**两种语义都对**：Set 塞一个键、Delete 删掉 (骨, 帧) 上那条键。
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

// ★ 被禁止的那条路（只有 $MMDM_RESTORE_BYPASS=direct-write 会走到）★：恢复**绕过算子**直接改动作。
// 它是"撤销也不许绕开唯一的写回缝"这条守卫的反证靶子：它写出来的东西**必须**被
// apply_restore_request 末尾那条不变量抓住（"编辑数据变了、算子却没跑"）。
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

// ★ 被禁止的那条路（只有 $MMDM_TAKEOVER_BYPASS=direct-write 会走到）★：**绕过算子**直接改图。
// 两个方向都要能走（tech lead 的裁决：J5 从此覆盖标记与恢复两个方向）：
//   * 标记方向 —— 直接往图里塞一条标记（快照语义：has_goal = false，与算子核心那一步等价）；
//   * 恢复方向 —— 直接按记录重写整幅图的标记（解析记录 + 覆盖 takeover；这正是被禁止的那条路）。
// 它写出来的东西**必须**被 apply_takeover_* 末尾那条不变量抓住；而且它必须**真的**改了图
//（图文本 sha 变了），否则那是一发**空子弹**（ADR-0011 的补记点名要求）。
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

// ★ 票 36（i）：不可复现时那句**响亮**的点名 —— 代码、数字、句式都照 CLI 的
// motion_edit.source_not_reproducible（唯一的区别是尾巴：GUI **不拒绝保存**，而且要说出为什么）。★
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
    // 唯一的可变 Scene 出口（票 16 定）：本函数是它在 src/gui/** 里**唯一**的调用点。
    Scene &scene = session.scene_for_write_back();
    EditOutcome outcome;
    outcome.attempted = true;
    outcome.carrier_checked = carrier != nullptr && carrier->checked;
    outcome.carrier_not_reproducible = carrier != nullptr && carrier->not_reproducible();
    if (carrier != nullptr && carrier->checked) {
        // ★ 票 36（i）：写回路径**不许静默** ★ —— 不可复现就点名（首差偏移 + 两个长度），
        // 但**照样写**（这是与 CLI 那条拒绝**有意**的差别 —— CLI 侧的拒绝在 eval/motion_edit_operator.cpp 的 motion_set_key）。
        outcome.carrier_problem = outcome.carrier_not_reproducible
                                      ? carrier_not_reproducible_text(*carrier)
                                      : carrier_identical_text(*carrier);
        // 信息级 vs 警告级：可复现是事实（INFO），不可复现是**必须响亮**的那一件事（WARN）。
        outcome.log = log_line(outcome.carrier_not_reproducible ? LogLevel::Warn : LogLevel::Info,
                               outcome.carrier_problem);
    }
    outcome.operator_name = edit_operator_name(request.kind);
    // ★ 票 17 提交 1：会话级摘要（Scene + 图那一格）★ —— 只拿 Scene 会漏掉图，
    // 而"图变了 ⇒ 也必须走算子"是 ADR-0011 补记要的同一条不变量（票 40）。
    outcome.before_sha256 = session.edit_digest();

    std::string bypass_warning;
    const bool bypass = edit_bypass_from_environment(&bypass_warning);
    if (!bypass_warning.empty()) {
        outcome.log += (outcome.log.empty() ? "" : "\n") + bypass_warning;
    }

    // ---- 参数表：**完全**按票 32 的算子面 ----
    //   --bone <名> / --frame <n> / --translation x,y,z / --rotation x,y,z,w
    // ★ 这里**没有** model / motion / output，也**没有** interp ★
    //   * 前三个：票 32 的 invoke 入口会**点名拒绝**它们（会话自带数据、产物由宿主保存）——
    //     不是"忘了传"，是设计；用例钉着这条（把 execute 那条路误接进来会当场红）。
    //   * interp：曲线是"新插入的键"的**算子规则**（票 35 的唯一实现 inserted_key_curves），
    //     GUI 侧没有这个概念（票 33 把那个字段从 EditRequest 删掉了）。
    //   * 四元数**原样**传（不归一化）：口径由算子定（票 32：|q| 退化就拒绝，非单位就照写 + WARN）。
    Params params;
    params["bone"] = request.bone_name;
    params["frame"] = std::to_string(request.frame);
    if (request.kind == EditKind::Set) {
        if (request.has_translation) params["translation"] = vec3_text(request.transform.translate);
        if (request.has_rotation) params["rotation"] = quat_text(request.transform.rotate);
    }

    // 会话上下文：**借用**宿主那份 Scene（ADR-0010 的一份实现：invoke 改的就是会话那一份）。
    InteractionContext ctx;
    ctx.scene = &scene;
    ctx.active_model = 0;                       // 单实例（票 15/16 的会话形状；多实例是票 20）
    ctx.frame = static_cast<FrameIndex>(request.frame);
    // ★ 票 17：记录一次编辑的钩子接上**会话的撤销栈** ★（策略住在会话里：gui/undo.h）。
    // 事务边界由宿主的手势开合（gizmo_session.cpp 的 EditGesture）——缝只**报告事实**，不决定栈怎么长。
    ctx.journal = &session.undo_stack();
    ctx.selection = selection;                  // 宿主的选择状态（只读视图；两个编辑算子不读它）

    outcome.operator_found = (Registry::instance().find(outcome.operator_name) != nullptr);

    // 这一次**真的把编辑交给算子跑过且它成功了吗** —— 下面那条不变量的唯一依据。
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
        // ★ 票 32 的**交互入口**（不是 run_operator）★：它把 ctx 里的会话交给同一个核心函数。
        const InvokeStatus status = run_operator_invoke(outcome.operator_name, params, ctx, result, &problem);
        outcome.status = status_text(status, result.ok);
        // problem 那一格只在"参数/名字"那三种拒绝里被填（票 32 的设计）；算子的**判定**失败
        //（没有键可删 / 未知骨 / 越界帧 / 载体不可复现 / 退化四元数）只写在日志里 —— 取出来点名。
        outcome.problem = !problem.empty() ? problem : first_fail_text(result.log);
        outcome.log = joined_log(result.log);
        outcome.ok = (status == InvokeStatus::Ok && result.ok);
        // ★ "走的是算子"的判据是**成功跑过** ★：算子跑过了但**拒绝了**（判定失败）不算 ——
        // 那种情形不许改数据，而它的 ok=false 已经由 result.ok 兜住。
        ran_operator = (status == InvokeStatus::Ok && result.ok);
    }

    outcome.after_sha256 = session.edit_digest();
    outcome.wrote_edit = (outcome.before_sha256 != outcome.after_sha256);
    outcome.changed = outcome.wrote_edit;

    // ★ 不变量（票面第 4 条的守卫，票 33 之后更强）★：编辑数据变了 ⇒ 变的来源只能是**算子成功跑过**。
    // 变了却没跑成算子（算子不在注册表里 / 缝被人改成直接改数据 / 注入绕过）= 有人绕过了这条缝
    // ——当场点名、判红（不许静默通过）。★ 为什么判据是「跑过」而不是「注册表里有」：票 33 之后
    // motion_set_key **存在**了，「名字在不在」再也兜不住「有人绕开算子改数据」这件事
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

    // ---- 产品字节（只有真的改了才编：no-op 的"产物"没有新信息，而拒绝 = 一个字节都不留）----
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


// ---- ★ 票 17：恢复入口（ADR-0012）★ -----------------------------------------------------------
//
// 与 apply_edit_request **同一个形状**：同一个文件、同一条不变量、同样的 before/after 摘要与 product
// 两格（产品字节的编码器也只有一份：eval/vmd_draft.h 的 Anchored 摆位）。区别在头文件里写着（journal
// 一定是 nullptr；载荷走 ctx.restore）。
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

    // ★ 同一条不变量（票面第 4 条 / 票 33 / 票 40）★：编辑数据变了 ⇒ 变的来源只能是**算子成功跑过**。
    // 恢复**不例外**：撤销也不许绕开唯一的写回缝直接改 Motion/Scene。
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

    // 产品字节（只有真的改了才编：no-op 的"产物"没有新信息）——判据 1/3 比的就是它。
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

// ---- ★ 票 40（GUI 轮）：图那一半的写回（标记 / 按记录恢复）★ --------------------------------
//
// 两个方向共用**一次调用**与**一条守卫**（下面 apply_takeover_call）：与 apply_edit_request /
// apply_restore_request 是同一条缝、同一条不变量、同样的失败形状（problem 一行 + 非零 rc）。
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
// 图那一半**两个方向共用**的一次 seam 调用（before/after 摘要 + 同一条不变量）。
// 两个方向只差三格（参数表 / ctx.takeover_restore / ctx.journal）；其余一律共用 —— 免得"两个方向
// 各写一份守卫"然后在某一格上悄悄漂开（票 33/17 的教训：守卫只有一份）。
EditOutcome apply_takeover_call(TimelineSession &session, const Params &params, int frame,
                                const IkTakeoverRestore *restore, bool journal_edit,
                                const mmdm::BoneSelection *selection, TakeoverBypass bypass,
                                const std::string &bypass_warning) {
    EditOutcome outcome;
    outcome.attempted = true;
    outcome.operator_name = kTakeoverOperatorName;
    // 会话级摘要（Scene + 图那一格）：图变了**必须**在这里看得出来 —— 这条不变量以前看不见图，
    // 票 17 把图纳进来就是为了今天这一步（ADR-0011 的补记）。
    outcome.before_sha256 = session.edit_digest();
    // 注入的那一行日志只在**这一次真的绕了**的时候打（分方向取值下，另一条路是干净的正常路径 ——
    // 打一行"已注入"会让读日志的人以为这一跑也绕过了）。
    const bool bypass_here = (bypass == TakeoverBypass::Both) ||
                             (bypass == TakeoverBypass::Mark && journal_edit) ||
                             (bypass == TakeoverBypass::Restore && !journal_edit);
    // 注入那一行日志的**两种**情形都要能看见：这一次真的绕了（bypass_here）**或者**取值拼错了
    // （Bypass::None + 非空 warning = "认不出来"）—— 后者若被吞掉，拼错的注入就成了静默无操作。
    if (!bypass_warning.empty() && (bypass_here || bypass == TakeoverBypass::None)) {
        outcome.log = bypass_warning;
    }

    InteractionContext ctx;
    ctx.scene = &session.scene_for_write_back();   // 借用视图（ik_takeover 不读动作，但"非空 = 会话可用"）
    ctx.active_model = 0;
    ctx.frame = static_cast<FrameIndex>(frame);
    // ★ 标记方向由**算子**记一条图 delta（它报告的才是"核心真的改了图"这件事的事实）；
    //   恢复方向**不**记（栈动的是游标 —— 票 17 的裁决：撤销/重做不是新的编辑）。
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
        // ★ 票 32 的**交互入口**（不是 run_operator）：它把 ctx 里的会话交给同一个算子核心。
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

    // ★ 同一条不变量（票面第 4 条 / 票 33 / 票 17 / 票 40 的 J5）★：
    //   **编辑数据变了 ⇒ 变的来源只能是算子成功跑过**。图那一半**不例外** —— 两个方向都不例外。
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

    // 图那一半的**产物** = 会话那份图的文本（唯一序列化器现写；宿主保存的就是它）。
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
    // 参数表**空**：恢复要什么全在记录里（算子也点名拒绝 --chain/--frame —— 静默忽略是禁止的）。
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
           // 算子自己说的话（"interactive entry" 这条就在里面 —— 它是"走的是 invoke"的**算子侧**字据，
           // 不是本缝自述的）。日志里可能带换行，JSON 的 quote 会转义。
           ",\"log\":" + json::quote(outcome.log) + "}";
}

}  // namespace gui
}  // namespace mmdm
