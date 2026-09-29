// 票 32：内存内动作编辑的**算子面**（ADR-0007 的 invoke 半 + 它的 execute 兄弟）。
//
//   mmdm motion_set_key    --bone <name> --frame <n> [--translation x,y,z] [--rotation x,y,z,w]
//                          --model <pmx> --motion <vmd> --output <vmd>      (execute)
//   mmdm motion_delete_key --bone <name> --frame <n>
//                          --model <pmx> --motion <vmd> --output <vmd>      (execute)
//
// ★ 两条入口走**同一份核心**（eval/motion_edit.h 的 apply_bone_key_edit）★：
//   execute —— 读文件起一个**栈上的会话**（Scene），然后把同样的编辑交给核心，最后写出产物；
//   invoke  —— 宿主把会话交进来（GUI 的 TimelineSession / 测试自己搭的 Scene），核心改的就是**那一份**
//              数据，本入口不读任何文件、也不写任何文件（产物是宿主的事）。
//   判据：同一组编辑，两条入口产出的动作**逐位相同**（tests/test_32_invoke_identity.cpp）。
//
// ★ 写路径与载体自检 ★
//   写字节只有一份（io::write_vmd）；「内部动作 → 文件级 VMD」也只有一份（eval/vmd_draft.h，票 32 从
//   collapse_operator.cpp 搬出来的）。写之前先做**载体自检**：把**没有任何编辑**的那份内部动作重新编码，
//   与源文件的**原始字节**逐字节比 —— 不相等就点名拒绝（首差偏移），绝不「照常写、悄悄改键序或丢段」。
//   这与 collapse 的基线是**同一条判据**（票 25 已在 那份第三方动作见证 与 12 份样机上证过），所以：
//   **可编辑域 == collapse 可复现域**（实测表见票面 Comments）。
//
// ★ rc 纪律（tech lead 裁决 D2 = R1，票面原话「拒绝 ⇒ rc=2」被本条取代）★
//   rc=2 只有三个来源：未知算子 / 参数表校验 / flag 适用域（registry.h:95-101 + main.cpp:139-155），
//   它们都是**纯字符串就能判**、且入口无关的。本算子需要**看文件**才能判的那些拒绝（未知骨、越界帧、
//   没有键可删、源不可复现、退化四元数）一律 rc=1：execute 真的跑过了，判定是「拒绝，什么都没做」，
//   与 tests/test_11_cli_closure.py:287-330 用三个算子钉住的既有口径一致。被拒绝的运行**一个产物都不留**
//   （写文件只在所有判定都过了之后发生）。
#include "eval/ik_cli_text.h"
#include "eval/motion_edit.h"
#include "eval/skeleton_evaluator.h"
#include "eval/vmd_draft.h"
#include "io/pmx_reader.h"
#include "io/text_encoding.h"
#include "io/vmd_file.h"
#include "io/vmd_reader.h"
#include "operators/registry.h"

#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

namespace mmdm {
namespace {

OperatorResult fail(const std::string& message) {
    OperatorResult result;
    result.ok = false;
    result.log.push_back(log_line(LogLevel::Fail, message));
    return result;
}

bool read_binary_file(const std::string& path, std::vector<std::uint8_t>& out, std::string& error) {
    std::ifstream file(std::filesystem::path(io::utf8_to_wide(path)), std::ios::binary);
    if (!file) {
        error = "cannot open for reading: " + path;
        return false;
    }
    file.seekg(0, std::ios::end);
    const std::streamoff size = file.tellg();
    file.seekg(0, std::ios::beg);
    if (size < 0) {
        error = "cannot measure the size of " + path;
        return false;
    }
    out.resize(static_cast<std::size_t>(size));
    if (size > 0) file.read(reinterpret_cast<char*>(out.data()), size);
    if (!file) {
        error = "read failed: " + path;
        return false;
    }
    return true;
}

// 两个算子共用的**一次编辑请求**（字符串参数表 → 纯数据；两条入口共用同一个解析函数，
// 所以「同一组编辑」在两条路上的解读不会漂）。
struct EditRequest {
    bool has_model = false, has_motion = false, has_output = false;
    std::string model_path, motion_path, output_path;
    bool has_bone = false, has_frame = false;
    std::string bone;
    FrameIndex frame = 0;
    bool has_translation = false;
    Vec3 translation;
    bool has_rotation = false;
    Vec4 rotation;
};

const std::string* present(const Params& params, const char* key) {
    const auto it = params.find(key);
    if (it == params.end() || it->second.empty()) return nullptr;
    return &it->second;
}

bool parse_edit_request(BoneKeyEditKind kind, const Params& params, EditRequest& out, std::string& error) {
    const std::string op = bone_key_edit_operator_name(kind);
    if (const std::string* value = present(params, "model")) {
        out.has_model = true;
        out.model_path = *value;
    }
    if (const std::string* value = present(params, "motion")) {
        out.has_motion = true;
        out.motion_path = *value;
    }
    if (const std::string* value = present(params, "output")) {
        out.has_output = true;
        out.output_path = *value;
    }
    if (const std::string* value = present(params, "bone")) {
        out.has_bone = true;
        out.bone = *value;
    }
    if (const std::string* value = present(params, "frame")) {
        long long frame = 0;
        if (!ik_parse_int(*value, frame)) {
            error = op + ": --frame must be an integer, got '" + *value + "'";
            return false;
        }
        if (frame < 0 || frame > 0x7fffffffLL) {
            error = op + ": --frame must be in [0, 2147483647], got " + std::to_string(frame);
            return false;
        }
        out.has_frame = true;
        out.frame = static_cast<FrameIndex>(frame);
    }
    if (kind == BoneKeyEditKind::Set) {
        if (const std::string* value = present(params, "translation")) {
            std::string parse_error;
            if (!ik_parse_triple(*value, out.translation, parse_error)) {
                error = op + ": --translation: " + parse_error;
                return false;
            }
            out.has_translation = true;
        }
        if (const std::string* value = present(params, "rotation")) {
            const std::vector<std::string> parts = ik_split(*value, ',');
            if (parts.size() != 4) {
                error = op + ": --rotation expects four comma separated numbers (x,y,z,w), got '" + *value + "'";
                return false;
            }
            double values[4] = {0.0, 0.0, 0.0, 0.0};
            for (int i = 0; i < 4; i++) {
                if (!ik_parse_float(parts[static_cast<std::size_t>(i)], values[i])) {
                    error = op + ": --rotation expects a number, got '" + parts[static_cast<std::size_t>(i)] +
                            "' (in '" + *value + "')";
                    return false;
                }
            }
            out.rotation = Vec4{static_cast<float>(values[0]), static_cast<float>(values[1]),
                                static_cast<float>(values[2]), static_cast<float>(values[3])};
            out.has_rotation = true;
        }
    }
    return true;
}

// flag 适用域（**纯函数、入口无关**，registry.h:45-53）：两个 flag 都没给 = 这次调用在语义上没有任何效果。
std::string motion_set_key_flag_scope_error(const Params& params) {
    const bool has_translation = present(params, "translation") != nullptr;
    const bool has_rotation = present(params, "rotation") != nullptr;
    if (has_translation || has_rotation) return {};
    return "motion_set_key: refusing to run because --translation and --rotation were both omitted (or given with "
           "an empty value): the operator would rewrite the key at (--bone, --frame) with no new value at all, and "
           "the green exit code would then be read as an edit that never happened. Pass --translation x,y,z and/or "
           "--rotation x,y,z,w. The CLI exits 2: rc is the judgement, not 'the run finished'.";
}

std::string text_vec4(const Vec4& v) {
    char buffer[160];
    std::snprintf(buffer, sizeof(buffer), "%.9g,%.9g,%.9g,%.9g", static_cast<double>(v.x), static_cast<double>(v.y),
                  static_cast<double>(v.z), static_cast<double>(v.w));
    return buffer;
}

std::string text_vec3(const Vec3& v) {
    char buffer[128];
    std::snprintf(buffer, sizeof(buffer), "%.9g,%.9g,%.9g", static_cast<double>(v.x), static_cast<double>(v.y),
                  static_cast<double>(v.z));
    return buffer;
}

std::string text_mat4(const Mat4& m) {
    std::string text;
    char buffer[64];
    for (int i = 0; i < 16; i++) {
        if (i != 0) text += ",";
        std::snprintf(buffer, sizeof(buffer), "%.9g", static_cast<double>(m.m[i]));
        text += buffer;
    }
    return text;
}

// ---- invoke：宿主把会话交进来（**不读文件、不写文件**）----
OperatorResult run_motion_edit_invoke(BoneKeyEditKind kind, const Params& params, InteractionContext& ctx) {
    OperatorResult result;
    const std::string op = bone_key_edit_operator_name(kind);
    EditRequest request;
    std::string error;
    if (!parse_edit_request(kind, params, request, error)) return fail(error);
    // 会话由宿主提供、产物由宿主保存 ⇒ 给了这三个就是会被**静默忽略**的 flag，一律点名拒绝
    // （它们不在 flag_scope_error 里：那个钩子是入口无关的，而这三个 flag 只对 execute 有意义）。
    for (const char* key : {"model", "motion", "output"}) {
        if (present(params, key) != nullptr) {
            return fail(op + ": --" + key + " is not accepted by the interactive entry: the scene comes from the "
                        "session and the product is the host's to save, so the file you named would be silently "
                        "ignored -- refusing instead");
        }
    }
    BoneKeyEdit edit;
    edit.model = ctx.active_model;
    edit.bone = request.bone;
    edit.frame = request.frame;
    edit.has_translation = request.has_translation;
    edit.translation = request.translation;
    edit.has_rotation = request.has_rotation;
    edit.rotation = request.rotation;

    const EditOutcome outcome = apply_bone_key_edit(ctx, kind, edit);
    if (!outcome.ok) return fail(outcome.message);
    if (!outcome.changed) {
        result.log.push_back(log_line(LogLevel::Warn,
                                      op + ".unchanged: bone '" + edit.bone + "' frame " + std::to_string(edit.frame) +
                                          " already had exactly these values; nothing was written and no edit was "
                                          "recorded"));
    } else if (outcome.removed()) {
        result.log.push_back(log_line(LogLevel::Info, op + ": model=" + std::to_string(edit.model) + " bone='" +
                                                           edit.bone + "' frame=" + std::to_string(edit.frame) +
                                                           " kind=removed"));
    } else {
        result.log.push_back(log_line(LogLevel::Info,
                                      op + ": model=" + std::to_string(edit.model) + " bone='" + edit.bone +
                                          "' frame=" + std::to_string(edit.frame) + " kind=" +
                                          (outcome.inserted() ? "added" : "changed") +
                                          " file_record=" + std::to_string(outcome.delta.bone.after.file_record) +
                                          (outcome.delta.bone.after.file_record < 0
                                               ? " (a record with no source slot: it is spliced by the frame-neighbour rule)"
                                               : "")));
    }
    if (request.has_rotation) {
        const std::string warning = rotation_norm_warning(request.rotation);
        if (!warning.empty()) result.log.push_back(log_line(LogLevel::Warn, warning));
    }
    // ★ 票 37：**允许**但要说明的那一条事实（链节骨 + 这条 IK 在这一帧开着 + 只给了 --translation）。
    // 它是判据的一部分（「位置与旋转分开判」那条的可见面），不是装饰。
    if (!outcome.note.empty()) result.log.push_back(log_line(LogLevel::Info, outcome.note));
    result.log.push_back(log_line(LogLevel::Ok, op + " (interactive entry)"));
    return result;
}

// ---- execute：读文件起一个**栈上的会话**，把编辑交给同一个核心，然后写产物 ----
OperatorResult run_motion_edit_execute(BoneKeyEditKind kind, const Params& params) {
    OperatorResult result;
    const std::string op = bone_key_edit_operator_name(kind);
    EditRequest request;
    std::string error;
    if (!parse_edit_request(kind, params, request, error)) return fail(error);

    if (!request.has_model || !request.has_motion || !request.has_output) {
        std::string missing;
        if (!request.has_model) missing += " --model <pmx>";
        if (!request.has_motion) missing += " --motion <vmd>";
        if (!request.has_output) missing += " --output <vmd>";
        return fail(op + ": the headless entry needs" + missing +
                    " (the interactive entry takes the model and the motion from the session and leaves saving to "
                    "the host, which is why these three cannot be 'required' in the shared parameter table); "
                    "nothing was written");
    }

    // ---- 源文件的原始字节：载体自检的判据（与 collapse.baseline 同一条）----
    std::vector<std::uint8_t> source_bytes;
    if (!read_binary_file(request.motion_path, source_bytes, error)) {
        return fail(op + ": cannot read the source motion '" + request.motion_path + "': " + error);
    }
    ModelInstance model;
    Motion camera_motion;
    LoadStats load_stats;
    MotionLoadStats motion_stats;
    if (!load_model_file(request.model_path, model, error, &load_stats)) {
        return fail(op + ": cannot read model '" + request.model_path + "': " + error);
    }
    if (!load_motion_file(request.motion_path, model, camera_motion, error, &motion_stats)) {
        return fail(op + ": cannot read motion '" + request.motion_path + "': " + error);
    }
    for (const SceneWarning& warning : model.warnings) {
        result.log.push_back(log_line(LogLevel::Warn, warning.code + ": " + warning.message));
    }

    // ---- ★ 载体自检（写路径的前提）★ ----
    const MotionReproduction carrier =
        reproduce_motion(model, camera_motion, source_bytes, UnkeyedPlacement::Anchored);
    if (!carrier.ok) return fail(op + ": cannot re-encode the source motion: " + carrier.error);
    for (const std::string& text : carrier.warnings) result.log.push_back(log_line(LogLevel::Warn, "vmd: " + text));
    if (!carrier.matches_source) {
        char buffer[1024];
        std::snprintf(buffer, sizeof(buffer),
                      "%s: motion_edit.source_not_reproducible: re-encoding the source motion WITHOUT any edit gives "
                      "%zu bytes against the source file's %zu, and the first difference is at byte %zu. This operator "
                      "promises that ONLY the record(s) you name change (ADR-0010's zero-overhead export surface and "
                      "ADR-0011's byte for byte discipline), so it refuses instead of reordering keys, rewriting "
                      "interpolation blocks or dropping a section behind your back. Typical causes: a light or self "
                      "shadow section (the internal motion has no channel for them), an IK section whose 'visible' "
                      "byte is not 0/1, or a file whose record order the internal representation cannot carry "
                      "(vmd.file_order_unavailable). collapse refuses the same files with the same judgement",
                      op.c_str(), carrier.bytes.size(), source_bytes.size(), carrier.first_difference);
        return fail(buffer);
    }
    {
        char buffer[512];
        std::snprintf(buffer, sizeof(buffer),
                      "motion_edit.carrier: re_encoded=%zu bytes source=%zu bytes identical=true (the untouched "
                      "records are the source file's own bytes -- verified, not assumed)",
                      carrier.bytes.size(), source_bytes.size());
        result.log.push_back(log_line(LogLevel::Info, buffer));
    }

    // ---- 会话 = 一个栈上的 Scene（与 GUI 的 TimelineSession 同一个形状：Scene 由宿主持有）----
    Scene scene;
    scene.timeline.start = 0;
    scene.timeline.end = model.motion.max_frame;
    scene.timeline.fps = kTimelineFPS;
    scene.models.push_back(std::move(model));
    InteractionContext ctx;
    ctx.scene = &scene;
    ctx.active_model = 0;
    ctx.frame = request.frame;
    ctx.journal = nullptr;   // 无头：不记录（记录是票 17 的会话的事）

    // ---- 求值可见：编辑前后各求值一次这一帧 ----
    SkeletonEvaluator evaluator(nullptr, 1, std::string());
    const BoneIndex bone = scene.models[0].skeleton.find(request.bone);
    BonePose before_pose;
    bool have_before = false;
    if (bone >= 0) {
        evaluator.evaluate(scene, request.frame);
        for (const EvalWarning& warning : evaluator.warnings()) {
            result.log.push_back(log_line(LogLevel::Warn, warning.code + ": " + warning.message));
        }
        before_pose = evaluator.results()[0].bones[static_cast<std::size_t>(bone)];
        have_before = true;
    }

    BoneKeyEdit edit;
    edit.model = 0;
    edit.bone = request.bone;
    edit.frame = request.frame;
    edit.has_translation = request.has_translation;
    edit.translation = request.translation;
    edit.has_rotation = request.has_rotation;
    edit.rotation = request.rotation;

    // ---- ★ 唯一的编辑核心 ★ ----
    const EditOutcome outcome = apply_bone_key_edit(ctx, kind, edit);
    if (!outcome.ok) return fail(outcome.message);

    if (have_before && outcome.changed) {
        evaluator.evaluate(scene, request.frame);
        const BonePose after_pose = evaluator.results()[0].bones[static_cast<std::size_t>(bone)];
        const bool pose_changed = text_mat4(before_pose.world) != text_mat4(after_pose.world);
        result.log.push_back(log_line(LogLevel::Info,
                                      "motion_edit.eval: frame=" + std::to_string(request.frame) + " bone='" +
                                          request.bone + "' idx=" + std::to_string(bone) + " kind=" +
                                          (outcome.removed() ? "removed"
                                                             : (outcome.inserted() ? "added" : "changed")) +
                                          " anim_rotate=(" + text_vec4(Vec4{before_pose.anim_rotate.x,
                                                                            before_pose.anim_rotate.y,
                                                                            before_pose.anim_rotate.z,
                                                                            before_pose.anim_rotate.w}) +
                                          ") -> (" + text_vec4(Vec4{after_pose.anim_rotate.x, after_pose.anim_rotate.y,
                                                                    after_pose.anim_rotate.z,
                                                                    after_pose.anim_rotate.w}) +
                                          ") anim_translate=(" + text_vec3(before_pose.anim_translate) + ") -> (" +
                                          text_vec3(after_pose.anim_translate) + ") world=(" +
                                          text_mat4(before_pose.world) + ") -> (" + text_mat4(after_pose.world) +
                                          ") pose_changed=" + (pose_changed ? "true" : "false")));
    }
    if (!outcome.changed) {
        result.log.push_back(log_line(LogLevel::Warn,
                                      op + ".unchanged: bone '" + request.bone + "' frame " +
                                          std::to_string(request.frame) + " already had exactly these values; the "
                                          "output is the source file's own bytes and no edit was recorded"));
    } else {
        result.log.push_back(log_line(LogLevel::Info,
                                      op + ": bone='" + request.bone + "' frame=" + std::to_string(request.frame) +
                                          " kind=" + (outcome.removed() ? "removed"
                                                                        : (outcome.inserted() ? "added"
                                                                                              : "changed"))));
    }
    if (request.has_rotation) {
        const std::string warning = rotation_norm_warning(request.rotation);
        if (!warning.empty()) result.log.push_back(log_line(LogLevel::Warn, warning));
    }
    // ★ 票 37：**允许**但要说明的那一条事实（见 invoke 入口同一处）。
    if (!outcome.note.empty()) result.log.push_back(log_line(LogLevel::Info, outcome.note));

    // ---- 陈旧 max_frame（D4）：只报，不改 ----
    const std::string stale = stale_max_frame_warning(scene.models[0].motion, camera_motion);
    if (!stale.empty()) result.log.push_back(log_line(LogLevel::Warn, stale));

    // ---- 产物（写字节只有一份：io::write_vmd）----
    const VmdDraft draft = draft_from_motion(scene.models[0], camera_motion, UnkeyedPlacement::Anchored);
    std::string write_error;
    std::vector<std::string> write_warnings;
    if (!io::write_vmd(request.output_path, draft.to_vmd_file(), &write_error, &write_warnings)) {
        return fail(op + ": cannot write '" + request.output_path + "': " + write_error);
    }
    for (const std::string& text : write_warnings) result.log.push_back(log_line(LogLevel::Warn, "vmd: " + text));

    const io::VmdFile written = draft.to_vmd_file();
    char summary[512];
    std::snprintf(summary, sizeof(summary),
                  "%s: bone='%s' frame=%d kind=%s bone_keys=%zu morph_keys=%zu camera_keys=%zu ik_frames=%zu -> '%s'",
                  op.c_str(), request.bone.c_str(), static_cast<int>(request.frame),
                  outcome.removed() ? "removed" : (outcome.inserted() ? "added" : "changed"),
                  written.bone_keys.size(), written.morph_keys.size(), written.camera_keys.size(),
                  written.ik_keys.size(), request.output_path.c_str());
    result.log.push_back(log_line(LogLevel::Ok, summary));
    return result;
}

// ---- ★ 票 17：恢复动词的**交互入口**（ADR-0012；execute 位留空 —— invoke-only）★ ----
//
// 参数表只有 --bone / --frame，而且它们**只用于点名与自检**：真正的载荷是整条 BoneKeyframe
// （含 64 字节原字节与非规范插值块），放不进字符串参数表 —— 而参数表一旦公开就是承诺。
// 自检的含义：参数表说的 (骨, 帧) 与 ctx.restore 说的不是同一件事 ⇒ 点名拒绝，**不猜**谁对。
OperatorResult run_motion_restore_invoke(const Params& params, InteractionContext& ctx) {
    OperatorResult result;
    const std::string op = kMotionRestoreRecordOperatorName;
    // 会话由宿主提供、产物由宿主保存 ⇒ 给了这三个就是会被**静默忽略**的 flag，一律点名拒绝
    //（与 motion_set_key 的 invoke 口径**逐字同源**：同一个参数组合在哪条入口上都给同一段话）。
    for (const char* key : {"model", "motion", "output"}) {
        if (present(params, key) != nullptr) {
            return fail(op + ": --" + key + " is not accepted by the interactive entry: the scene comes from the "
                        "session and the product is the host's to save, so the file you named would be silently "
                        "ignored -- refusing instead");
        }
    }
    const std::string* bone = present(params, "bone");
    const std::string* frame_text = present(params, "frame");
    long long frame = 0;
    if (bone == nullptr || frame_text == nullptr) {
        // validate_params 已经保证两者都在（都是 required）；这里只做"参数表自己说的话要能解析"。
        return fail(op + ": --bone and --frame are both required (the parameter table is the public promise and "
                    "these two are what it names)");
    }
    if (!ik_parse_int(*frame_text, frame) || frame < 0 || frame > 0x7fffffffLL) {
        return fail(op + ": --frame must be an integer in [0, 2147483647], got '" + *frame_text + "'");
    }
    if (ctx.restore == nullptr) {
        return fail(op + ": the interactive context carries no restore payload (ctx.restore == nullptr). "
                    "motion_restore_record is an INVOKE-ONLY verb: the record it puts back is a whole "
                    "BoneKeyframe (its raw bytes do not fit the string parameter table), so it cannot be driven "
                    "by --flags -- the host session hands it in through InteractionContext::restore. Nothing was "
                    "written");
    }
    if (*bone != ctx.restore->bone || static_cast<FrameIndex>(frame) != ctx.restore->frame) {
        return fail(op + ": the parameter table and the payload DISAGREE: --bone/--frame say '" + *bone + "'/" +
                    std::to_string(frame) + " while ctx.restore says '" + ctx.restore->bone + "'/" +
                    std::to_string(ctx.restore->frame) +
                    ". The two are meant to be the same fact (the flags are there to NAME the restore), so this "
                    "operator refuses instead of guessing which of the two is meant -- nothing was written");
    }

    const EditOutcome outcome = apply_bone_key_restore(ctx, *ctx.restore);
    if (!outcome.ok) return fail(outcome.message);
    if (!outcome.changed) {
        result.log.push_back(log_line(LogLevel::Warn,
                                      op + ".unchanged: bone '" + ctx.restore->bone + "' frame " +
                                          std::to_string(ctx.restore->frame) +
                                          " already held exactly this record; nothing was written and no edit was "
                                          "recorded"));
    } else {
        result.log.push_back(log_line(LogLevel::Info,
                                      op + ": model=" + std::to_string(ctx.restore->model) + " bone='" +
                                          ctx.restore->bone + "' frame=" + std::to_string(ctx.restore->frame) +
                                          " record_present=" +
                                          (ctx.restore->record_present ? "true" : "false") +
                                          " drop_track_if_empty=" +
                                          (ctx.restore->drop_track_if_empty ? "true" : "false") +
                                          " file_record=" + std::to_string(ctx.restore->record.file_record)));
    }
    if (!outcome.note.empty()) result.log.push_back(log_line(LogLevel::Info, outcome.note));
    result.log.push_back(log_line(LogLevel::Ok, op + " (interactive entry)"));
    return result;
}

}  // namespace

Operator make_motion_set_key_operator() {
    Operator op;
    op.name = "motion_set_key";
    op.summary =
        "insert or replace ONE bone keyframe at (--bone, --frame) in a motion, touching nothing else: every other "
        "record keeps its bytes and the file's flat record order is preserved (verified against the source file's "
        "own bytes). The headless entry reads --model/--motion and writes --output; the interactive entry edits the "
        "session's own Scene and writes nothing. TICKET 37: a bone whose LOCAL ROTATION is produced by the model's "
        "own IK at that frame (a link of an IK this motion has switched ON, or an append child of such a link) is "
        "refused BY NAME, with the two ways out (key the IK bone's own translate handle, or fold the segment into "
        "pure FK); --translation alone is still accepted";
    op.params = {
        {"model", false, true,
         "PMX/PMD file to read (the skeleton: an unknown --bone must be named, and the pose is evaluated for the "
         "visibility log). REQUIRED by the headless entry; the interactive entry takes the model from the session "
         "and refuses the flag"},
        {"motion", false, true,
         "the source VMD motion. REQUIRED by the headless entry (its raw bytes are the reference for 'only your "
         "edit changed'); the interactive entry takes the motion from the session and refuses the flag"},
        {"output", false, true,
         "write the edited motion here (through io::write_vmd, the single VMD writer). REQUIRED by the headless "
         "entry; the interactive entry leaves saving to the host and refuses the flag"},
        {"bone", true, true, "the bone name (matched against the model's Bone::name, exactly like VMD does); "
                             "required by both entries"},
        {"frame", true, true, "the frame to key (0 <= frame <= the motion's max frame; extending a motion's span "
                              "is a separate operation)"},
        {"translation", false, true,
         "x,y,z in MMD units, written VERBATIM. On an existing key only this component changes; on a new key the "
         "rotation is taken from the motion's sampled value at that frame"},
        {"rotation", false, true,
         "x,y,z,w quaternion (the VMD order), written VERBATIM -- this operator never normalizes silently "
         "(a degenerate quaternion is refused, a non unit one is a named WARN). On a new key the translation is "
         "taken from the motion's sampled value at that frame. TICKET 37: a rotation on a bone whose local "
         "rotation is produced by the model's own IK (the bone is a link of an IK this motion has switched ON at "
         "that frame, or it appends one) is REFUSED by name -- a key cannot carry that pose. --translation alone "
         "is still accepted (the IK only produces a local rotation on the link)"},
    };
    op.flag_scope_error = motion_set_key_flag_scope_error;
    op.execute = [](const Params& params) { return run_motion_edit_execute(BoneKeyEditKind::Set, params); };
    op.invoke = [](const Params& params, InteractionContext& ctx) {
        return run_motion_edit_invoke(BoneKeyEditKind::Set, params, ctx);
    };
    return op;
}

Operator make_motion_delete_key_operator() {
    Operator op;
    op.name = "motion_delete_key";
    op.summary =
        "delete ONE bone keyframe at (--bone, --frame), touching nothing else: every other record keeps its bytes "
        "and the file's flat record order is preserved. Inserting and then deleting the same key gives the source "
        "file back byte for byte. No key at that frame (or more than one) is a NAMED refusal, not a silent rc=0. "
        "TICKET 37: a bone whose LOCAL ROTATION is produced by the model's own IK at that frame is refused BY NAME "
        "too -- a bone record carries BOTH components, so there is no translation-only half to delete";
    op.params = {
        {"model", false, true, "PMX/PMD file to read (the skeleton). REQUIRED by the headless entry; the "
                               "interactive entry takes the model from the session and refuses the flag"},
        {"motion", false, true, "the source VMD motion. REQUIRED by the headless entry; the interactive entry takes "
                                "the motion from the session and refuses the flag"},
        {"output", false, true, "write the edited motion here (through io::write_vmd, the single VMD writer). "
                                "REQUIRED by the headless entry; the interactive entry leaves saving to the host"},
        {"bone", true, true, "the bone name (matched against the model's Bone::name, exactly like VMD does)"},
        {"frame", true, true, "the frame whose key is deleted (0 <= frame <= the motion's max frame)"},
    };
    op.execute = [](const Params& params) { return run_motion_edit_execute(BoneKeyEditKind::Delete, params); };
    op.invoke = [](const Params& params, InteractionContext& ctx) {
        return run_motion_edit_invoke(BoneKeyEditKind::Delete, params, ctx);
    };
    return op;
}

// ---- ★ 票 17：motion_restore_record（ADR-0012 的恢复动词；**只走 invoke**）★ ----
//
// 为什么它是一个**算子动词**而不是"宿主直接写 Scene"：ADR-0007 的「变了 ⇒ 算子成功跑过」这条守卫
// 是承重的（票 33 用它抓出绕开缝的直接写），撤销不许绕开它。execute 位**留空** ⇒ CLI 上
// `mmdm motion_restore_record ...` 得到既有的 RunStatus::NoExecute（rc=3，
// "operator 'motion_restore_record' has no headless execute()"）—— **不用改 src/cli**。
Operator make_motion_restore_record_operator() {
    Operator op;
    op.name = kMotionRestoreRecordOperatorName;
    op.summary =
        "put ONE recorded bone keyframe back EXACTLY as it was recorded (ADR-0012): the payload carries the whole "
        "BoneKeyframe -- file_record (its slot in the source file), the raw name/interpolation bytes, all four "
        "curves and the physics bit -- plus the one bit 'was this track created by that edit'. Restoring a "
        "deletion re-creates the track if it is gone and puts the record back into its SOURCE SLOT; restoring an "
        "insertion removes the key and drops the track it had created if the track would be left empty. It does "
        "NOT sample neighbours, does NOT take curves from neighbours, does NOT normalize anything, and does NOT "
        "recompute max_frame (the host does that after the edit). INVOKE ONLY: the record does not fit the string "
        "parameter table, so the headless entry is empty (rc=3, NoExecute) and the host hands the payload in "
        "through InteractionContext::restore. The flags --bone/--frame only NAME the restore and are checked "
        "against the payload (a disagreement is a named refusal)";
    op.params = {
        {"bone", true, true, "the bone name (matched against the model's Bone::name, exactly like VMD does). It "
                             "only NAMES the restore: it must agree with the payload's bone, otherwise this "
                             "operator refuses by name"},
        {"frame", true, true, "the frame being restored. It only NAMES the restore: it must agree with the "
                              "payload's frame, otherwise this operator refuses by name. NOTE: unlike "
                              "motion_set_key there is NO 'frame <= max_frame' bound here -- undoing the deletion "
                              "of a last-frame key has to be able to grow the range back, and the range is "
                              "recomputed by the host's refresh_after_edit() afterwards"},
        {"model", false, true, "NOT accepted by the interactive entry: it takes the model from the session and "
                               "refuses the flag by name (the payload travels through the context, not the "
                               "command line)"},
        {"motion", false, true, "NOT accepted by the interactive entry: it takes the motion from the session and "
                                "refuses the flag by name"},
        {"output", false, true, "NOT accepted by the interactive entry: it leaves saving to the host and refuses "
                                "the flag by name"},
    };
    // execute 位**故意留空**（invoke-only）：CLI 走 run_operator 会得到 RunStatus::NoExecute（rc=3）。
    op.invoke = [](const Params& params, InteractionContext& ctx) {
        return run_motion_restore_invoke(params, ctx);
    };
    return op;
}

}  // namespace mmdm

namespace {
const bool k_motion_set_key_registered = mmdm::add_operator(mmdm::make_motion_set_key_operator());
const bool k_motion_delete_key_registered = mmdm::add_operator(mmdm::make_motion_delete_key_operator());
// 票 17：恢复动词也注册在**同一份**静态初始化里（注册表里多一个名字；没有它 = 撤销只能绕开算子）。
const bool k_motion_restore_record_registered =
    mmdm::add_operator(mmdm::make_motion_restore_record_operator());
}  // namespace
