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

OperatorResult fail(const std::string &message) {
    OperatorResult result;
    result.ok = false;
    result.log.push_back(log_line(LogLevel::Fail, message));
    return result;
}

bool read_binary_file(const std::string &path, std::vector<std::uint8_t> &out, std::string &error) {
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
    if (size > 0)
        file.read(reinterpret_cast<char *>(out.data()), size);
    if (!file) {
        error = "read failed: " + path;
        return false;
    }
    return true;
}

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

const std::string *present(const Params &params, const char *key) {
    const auto it = params.find(key);
    if (it == params.end() || it->second.empty())
        return nullptr;
    return &it->second;
}

bool parse_edit_request(BoneKeyEditKind kind, const Params &params, EditRequest &out, std::string &error) {
    const std::string op = bone_key_edit_operator_name(kind);
    if (const std::string *value = present(params, "model")) {
        out.has_model = true;
        out.model_path = *value;
    }
    if (const std::string *value = present(params, "motion")) {
        out.has_motion = true;
        out.motion_path = *value;
    }
    if (const std::string *value = present(params, "output")) {
        out.has_output = true;
        out.output_path = *value;
    }
    if (const std::string *value = present(params, "bone")) {
        out.has_bone = true;
        out.bone = *value;
    }
    if (const std::string *value = present(params, "frame")) {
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
        if (const std::string *value = present(params, "translation")) {
            std::string parse_error;
            if (!ik_parse_triple(*value, out.translation, parse_error)) {
                error = op + ": --translation: " + parse_error;
                return false;
            }
            out.has_translation = true;
        }
        if (const std::string *value = present(params, "rotation")) {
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

std::string not_accepted_by_the_interactive_entry(const std::string &op, const Params &params) {
    for (const char *key : {"model", "motion", "output"}) {
        if (present(params, key) != nullptr) {
            return op + ": --" + key +
                   " is not accepted by the interactive entry: the scene comes from the "
                   "session and the product is the host's to save, so the file you named would be silently "
                   "ignored -- refusing instead";
        }
    }
    return {};
}

std::string motion_set_key_flag_scope_error(const Params &params, const Way way) {
    const bool has_translation = present(params, "translation") != nullptr;
    const bool has_rotation = present(params, "rotation") != nullptr;
    if (!has_translation && !has_rotation) {
        return "motion_set_key: refusing to run because --translation and --rotation were both omitted (or given with "
               "an empty value): the operator would rewrite the key at (--bone, --frame) with no new value at all, and "
               "the green exit code would then be read as an edit that never happened. Pass --translation x,y,z and/or "
               "--rotation x,y,z,w. The CLI exits 2: rc is the judgement, not 'the run finished'.";
    }
    if (way != Way::Invoke)
        return {};
    return not_accepted_by_the_interactive_entry(bone_key_edit_operator_name(BoneKeyEditKind::Set), params);
}

std::string motion_delete_key_flag_scope_error(const Params &params, const Way way) {
    if (way != Way::Invoke)
        return {};
    return not_accepted_by_the_interactive_entry(bone_key_edit_operator_name(BoneKeyEditKind::Delete), params);
}

std::string motion_restore_record_flag_scope_error(const Params &params, const Way way) {
    if (way != Way::Invoke)
        return {};
    return not_accepted_by_the_interactive_entry(kMotionRestoreRecordOperatorName, params);
}

std::string text_vec4(const Vec4 &v) {
    char buffer[160];
    std::snprintf(buffer, sizeof(buffer), "%.9g,%.9g,%.9g,%.9g", static_cast<double>(v.x), static_cast<double>(v.y),
                  static_cast<double>(v.z), static_cast<double>(v.w));
    return buffer;
}

std::string text_vec3(const Vec3 &v) {
    char buffer[128];
    std::snprintf(buffer, sizeof(buffer), "%.9g,%.9g,%.9g", static_cast<double>(v.x), static_cast<double>(v.y),
                  static_cast<double>(v.z));
    return buffer;
}

std::string text_float(float value) {
    char buffer[40];
    std::snprintf(buffer, sizeof(buffer), "%.9g", static_cast<double>(value));
    return buffer;
}

std::string text_mat4(const Mat4 &m) {
    std::string text;
    char buffer[64];
    for (int i = 0; i < 16; i++) {
        if (i != 0)
            text += ",";
        std::snprintf(buffer, sizeof(buffer), "%.9g", static_cast<double>(m.m[i]));
        text += buffer;
    }
    return text;
}

//   这一条借了会话写回编辑数据：它自己不落账，由会话记下这一次调用做了什么（一次调用一行账的唯一判词
//   在窗口那一处调用点上数它）。
void note_the_call(InteractionContext &ctx, const std::string &command, const OperatorResult &answer) {
    if (ctx.session != nullptr)
        ctx.session->note_what_this_call_did(command, answer);
}

OperatorResult run_motion_edit_invoke_here(BoneKeyEditKind kind, const Params &params, InteractionContext &ctx) {
    OperatorResult result;
    const std::string op = bone_key_edit_operator_name(kind);
    EditRequest request;
    std::string error;
    if (!parse_edit_request(kind, params, request, error))
        return fail(error);
    BoneKeyEdit edit;
    edit.model = ctx.active_model;
    edit.bone = request.bone;
    edit.frame = request.frame;
    edit.has_translation = request.has_translation;
    edit.translation = request.translation;
    edit.has_rotation = request.has_rotation;
    edit.rotation = request.rotation;

    const EditOutcome outcome = apply_bone_key_edit(ctx, kind, edit);
    if (!outcome.ok)
        return fail(outcome.message);
    result.changed_edit_data = outcome.changed;
    if (!outcome.changed) {
        result.log.push_back(
            log_line(LogLevel::Warn, op + ".unchanged: bone '" + edit.bone + "' frame " + std::to_string(edit.frame) +
                                         " already had exactly these values; nothing was written and no edit was "
                                         "recorded"));
    } else if (outcome.removed()) {
        result.log.push_back(log_line(LogLevel::Info, op + ": model=" + std::to_string(edit.model) + " bone='" +
                                                          edit.bone + "' frame=" + std::to_string(edit.frame) +
                                                          " kind=removed"));
    } else {
        result.log.push_back(log_line(
            LogLevel::Info, op + ": model=" + std::to_string(edit.model) + " bone='" + edit.bone + "' frame=" +
                                std::to_string(edit.frame) + " kind=" + (outcome.inserted() ? "added" : "changed") +
                                " file_record=" + std::to_string(outcome.delta.bone.after.file_record) +
                                (outcome.delta.bone.after.file_record < 0
                                     ? " (a record with no source slot: it is spliced by the frame-neighbour rule)"
                                     : "")));
    }
    if (request.has_rotation) {
        const std::string warning = rotation_norm_warning(request.rotation);
        if (!warning.empty())
            result.log.push_back(log_line(LogLevel::Warn, warning));
    }
    if (!outcome.note.empty())
        result.log.push_back(log_line(LogLevel::Info, outcome.note));
    result.log.push_back(log_line(LogLevel::Ok, op + " (interactive entry)"));
    return result;
}

OperatorResult run_motion_edit_invoke(BoneKeyEditKind kind, const Params &params, InteractionContext &ctx) {
    const OperatorResult answer = run_motion_edit_invoke_here(kind, params, ctx);
    note_the_call(ctx, bone_key_edit_operator_name(kind), answer);
    return answer;
}

OperatorResult run_motion_edit_execute(BoneKeyEditKind kind, const Params &params) {
    OperatorResult result;
    const std::string op = bone_key_edit_operator_name(kind);
    EditRequest request;
    std::string error;
    if (!parse_edit_request(kind, params, request, error))
        return fail(error);

    if (!request.has_model || !request.has_motion || !request.has_output) {
        std::string missing;
        if (!request.has_model)
            missing += " --model <pmx>";
        if (!request.has_motion)
            missing += " --motion <vmd>";
        if (!request.has_output)
            missing += " --output <vmd>";
        return fail(op + ": the headless entry needs" + missing +
                    " (the interactive entry takes the model and the motion from the session and leaves saving to "
                    "the host, which is why these three cannot be 'required' in the shared parameter table); "
                    "nothing was written");
    }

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
    for (const SceneWarning &warning : model.warnings) {
        result.log.push_back(log_line(LogLevel::Warn, warning.code + ": " + warning.message));
    }

    const MotionReproduction carrier = reproduce_motion(model, camera_motion, source_bytes, UnkeyedPlacement::Anchored);
    if (!carrier.ok)
        return fail(op + ": cannot re-encode the source motion: " + carrier.error);
    for (const std::string &text : carrier.warnings)
        result.log.push_back(log_line(LogLevel::Warn, "vmd: " + text));
    if (!carrier.matches_source) {
        char buffer[1024];
        std::snprintf(buffer, sizeof(buffer),
                      "%s: motion_edit.source_not_reproducible: re-encoding the source motion WITHOUT any edit gives "
                      "%zu bytes against the source file's %zu, and the first difference is at byte %zu. This operator "
                      "promises that ONLY the record(s) you name change (the zero-overhead export surface and "
                      "the byte for byte discipline), so it refuses instead of reordering keys, rewriting "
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

    Scene scene;
    scene.timeline.start = 0;
    scene.timeline.end = model.motion.max_frame;
    scene.timeline.fps = kTimelineFPS;
    scene.models.push_back(std::move(model));
    InteractionContext ctx;
    ctx.scene = &scene;
    ctx.active_model = 0;
    ctx.frame = request.frame;
    ctx.journal = nullptr;

    SkeletonEvaluator evaluator(nullptr, 1, std::string());
    const BoneIndex bone = scene.models[0].skeleton().find(request.bone);
    BonePose before_pose;
    bool have_before = false;
    if (bone >= 0) {
        evaluator.evaluate(scene, request.frame);
        for (const EvalWarning &warning : evaluator.warnings()) {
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

    const EditOutcome outcome = apply_bone_key_edit(ctx, kind, edit);
    if (!outcome.ok)
        return fail(outcome.message);
    result.changed_edit_data = outcome.changed;

    if (have_before && outcome.changed) {
        evaluator.evaluate(scene, request.frame);
        const BonePose after_pose = evaluator.results()[0].bones[static_cast<std::size_t>(bone)];
        const bool pose_changed = text_mat4(before_pose.world) != text_mat4(after_pose.world);
        result.log.push_back(log_line(
            LogLevel::Info,
            "motion_edit.eval: frame=" + std::to_string(request.frame) + " bone='" + request.bone +
                "' idx=" + std::to_string(bone) + " kind=" +
                (outcome.removed() ? "removed" : (outcome.inserted() ? "added" : "changed")) + " anim_rotate=(" +
                text_vec4(Vec4{before_pose.anim_rotate.x, before_pose.anim_rotate.y, before_pose.anim_rotate.z,
                               before_pose.anim_rotate.w}) +
                ") -> (" +
                text_vec4(Vec4{after_pose.anim_rotate.x, after_pose.anim_rotate.y, after_pose.anim_rotate.z,
                               after_pose.anim_rotate.w}) +
                ") anim_translate=(" + text_vec3(before_pose.anim_translate) + ") -> (" +
                text_vec3(after_pose.anim_translate) + ") world=(" + text_mat4(before_pose.world) + ") -> (" +
                text_mat4(after_pose.world) + ") pose_changed=" + (pose_changed ? "true" : "false")));
    }
    if (!outcome.changed) {
        result.log.push_back(log_line(
            LogLevel::Warn, op + ".unchanged: bone '" + request.bone + "' frame " + std::to_string(request.frame) +
                                " already had exactly these values; the "
                                "output is the source file's own bytes and no edit was recorded"));
    } else {
        result.log.push_back(log_line(
            LogLevel::Info, op + ": bone='" + request.bone + "' frame=" + std::to_string(request.frame) + " kind=" +
                                (outcome.removed() ? "removed" : (outcome.inserted() ? "added" : "changed"))));
    }
    if (request.has_rotation) {
        const std::string warning = rotation_norm_warning(request.rotation);
        if (!warning.empty())
            result.log.push_back(log_line(LogLevel::Warn, warning));
    }
    if (!outcome.note.empty())
        result.log.push_back(log_line(LogLevel::Info, outcome.note));

    const std::string stale = stale_max_frame_warning(scene.models[0].motion, camera_motion);
    if (!stale.empty())
        result.log.push_back(log_line(LogLevel::Warn, stale));

    const VmdDraft draft = draft_from_motion(scene.models[0], camera_motion, UnkeyedPlacement::Anchored);
    std::string write_error;
    std::vector<std::string> write_warnings;
    if (!io::write_vmd(request.output_path, draft.to_vmd_file(), &write_error, &write_warnings)) {
        return fail(op + ": cannot write '" + request.output_path + "': " + write_error);
    }
    for (const std::string &text : write_warnings)
        result.log.push_back(log_line(LogLevel::Warn, "vmd: " + text));

    const io::VmdFile written = draft.to_vmd_file();
    char summary[512];
    std::snprintf(summary, sizeof(summary),
                  "%s: bone='%s' frame=%d kind=%s bone_keys=%zu morph_keys=%zu camera_keys=%zu ik_frames=%zu -> '%s'",
                  op.c_str(), request.bone.c_str(), static_cast<int>(request.frame),
                  outcome.removed() ? "removed" : (outcome.inserted() ? "added" : "changed"), written.bone_keys.size(),
                  written.morph_keys.size(), written.camera_keys.size(), written.ik_keys.size(),
                  request.output_path.c_str());
    result.log.push_back(log_line(LogLevel::Ok, summary));
    return result;
}

OperatorResult run_motion_restore_invoke_here(const Params &params, InteractionContext &ctx) {
    OperatorResult result;
    const std::string op = kMotionRestoreRecordOperatorName;
    const std::string *bone = present(params, "bone");
    const std::string *frame_text = present(params, "frame");
    long long frame = 0;
    if (bone == nullptr || frame_text == nullptr) {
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
    if (!outcome.ok)
        return fail(outcome.message);
    result.changed_edit_data = outcome.changed;
    if (!outcome.changed) {
        result.log.push_back(
            log_line(LogLevel::Warn, op + ".unchanged: bone '" + ctx.restore->bone + "' frame " +
                                         std::to_string(ctx.restore->frame) +
                                         " already held exactly this record; nothing was written and no edit was "
                                         "recorded"));
    } else {
        result.log.push_back(log_line(
            LogLevel::Info, op + ": model=" + std::to_string(ctx.restore->model) + " bone='" + ctx.restore->bone +
                                "' frame=" + std::to_string(ctx.restore->frame) +
                                " record_present=" + (ctx.restore->record_present ? "true" : "false") +
                                " drop_track_if_empty=" + (ctx.restore->drop_track_if_empty ? "true" : "false") +
                                " file_record=" + std::to_string(ctx.restore->record.file_record)));
    }
    if (!outcome.note.empty())
        result.log.push_back(log_line(LogLevel::Info, outcome.note));
    result.log.push_back(log_line(LogLevel::Ok, op + " (interactive entry)"));
    return result;
}

OperatorResult run_motion_restore_invoke(const Params &params, InteractionContext &ctx) {
    const OperatorResult answer = run_motion_restore_invoke_here(params, ctx);
    note_the_call(ctx, kMotionRestoreRecordOperatorName, answer);
    return answer;
}

}

Operator make_motion_set_key_operator() {
    Operator op{"motion_set_key", {kWayExecute | kWayInvoke, true, false, OperatorVisibility::Visible, false}};
    op.summary = "insert or replace one bone key at (--bone, --frame), leaving every other key untouched";
    op.params = {
        {"model", false,
         "PMX/PMD file to read: needed to name an unknown bone and to evaluate the pose. Required on the command line; the window takes the model from the session",
         "", ParamType::Text, kWayExecute},
        {"motion", false,
         "the source VMD motion. Required on the command line; the window takes the motion from the session", "",
         ParamType::Text, kWayExecute},
        {"output", false,
         "write the edited motion here. Required on the command line; the window leaves saving to the host", "",
         ParamType::Text, kWayExecute},
        {"bone", true, "the bone name, matched the way MMD matches it", "", ParamType::Text, kWayExecute | kWayInvoke},
        {"frame", true,
         "the frame to key: any non-negative frame below the absurd bound. A frame past the motion's last key"
         " extends the motion there, and the session recomputes the motion's end after the write",
         "", ParamType::Integer, kWayExecute | kWayInvoke},
        {"translation", false,
         "x,y,z in MMD units, written exactly as given. On an existing key only this part changes; on a new key the rotation is taken from the motion's value at that frame",
         "", ParamType::Numbers, kWayExecute | kWayInvoke},
        {"rotation", false,
         "x,y,z,w quaternion in VMD order, written exactly as given: a degenerate quaternion is refused and one that is not unit length is only warned about. On a new key the translation is taken from the motion's value at that frame. A bone whose rotation comes from the model's own IK at that frame is refused: key the IK bone's handle instead, or fold the segment into plain FK",
         "", ParamType::Numbers, kWayExecute | kWayInvoke},
    };
    op.rules_of_the_way = motion_set_key_flag_scope_error;
    op.context_requirements = kNeedsWindow | kNeedsSession;
    op.execute = [](const Params &params) { return run_motion_edit_execute(BoneKeyEditKind::Set, params); };
    op.invoke = [](const Params &params, InteractionContext &ctx) {
        return run_motion_edit_invoke(BoneKeyEditKind::Set, params, ctx);
    };
    return op;
}

Operator make_motion_delete_key_operator() {
    Operator op{"motion_delete_key", {kWayExecute | kWayInvoke, true, false, OperatorVisibility::Visible, false}};
    op.summary = "delete one bone key at (--bone, --frame), leaving every other key untouched";
    op.params = {
        {"model", false,
         "PMX/PMD file to read. Required on the command line; the window takes the model from the session", "",
         ParamType::Text, kWayExecute},
        {"motion", false,
         "the source VMD motion. Required on the command line; the window takes the motion from the session", "",
         ParamType::Text, kWayExecute},
        {"output", false,
         "write the edited motion here. Required on the command line; the window leaves saving to the host", "",
         ParamType::Text, kWayExecute},
        {"bone", true, "the bone name, matched the way MMD matches it", "", ParamType::Text, kWayExecute | kWayInvoke},
        {"frame", true,
         "the frame whose key is deleted (a non-negative frame below the absurd bound; deleting the last key"
         " shrinks the motion's end, and the session recomputes it after the write)",
         "", ParamType::Integer, kWayExecute | kWayInvoke},
    };
    op.rules_of_the_way = motion_delete_key_flag_scope_error;
    op.context_requirements = kNeedsWindow | kNeedsSession;
    op.execute = [](const Params &params) { return run_motion_edit_execute(BoneKeyEditKind::Delete, params); };
    op.invoke = [](const Params &params, InteractionContext &ctx) {
        return run_motion_edit_invoke(BoneKeyEditKind::Delete, params, ctx);
    };
    return op;
}

namespace {

bool parse_morph_set_request(const Params &params, MorphKeyEdit *out, std::string &error) {
    const std::string op = kMorphSetKeyOperatorName;
    const std::string *morph = present(params, "morph");
    const std::string *frame_text = present(params, "frame");
    const std::string *weight_text = present(params, "weight");
    if (morph == nullptr) {
        error = op + ": --morph is required: a morph key is keyed by the morph's name (nothing was written)";
        return false;
    }
    if (frame_text == nullptr) {
        error = op + ": --frame is required (nothing was written)";
        return false;
    }
    long long frame = 0;
    if (!ik_parse_int(*frame_text, frame) || frame < 0 || frame > 0x7fffffffLL) {
        error = op + ": --frame must be an integer in [0, 2147483647], got '" + *frame_text + "'";
        return false;
    }
    if (weight_text == nullptr) {
        error = op + ": --weight is required: a morph key carries exactly that number (nothing was written)";
        return false;
    }
    double weight = 0.0;
    if (!ik_parse_float(*weight_text, weight)) {
        error = op + ": --weight expects a number, got '" + *weight_text + "'";
        return false;
    }
    out->morph = *morph;
    out->frame = static_cast<FrameIndex>(frame);
    out->weight = static_cast<float>(weight);
    return true;
}

std::string morph_set_flag_scope_error(const Params &params, const Way way) {
    if (way != Way::Invoke)
        return {};
    return not_accepted_by_the_interactive_entry(kMorphSetKeyOperatorName, params);
}

std::string morph_restore_flag_scope_error(const Params &params, const Way way) {
    if (way != Way::Invoke)
        return {};
    return not_accepted_by_the_interactive_entry(kMorphRestoreRecordOperatorName, params);
}

}

OperatorResult run_morph_set_invoke(const Params &params, InteractionContext &ctx) {
    const std::string op = kMorphSetKeyOperatorName;
    OperatorResult result;
    MorphKeyEdit edit;
    std::string error;
    if (!parse_morph_set_request(params, &edit, error))
        return fail(error);
    edit.model = ctx.active_model;
    const EditOutcome outcome = apply_morph_key_edit(ctx, edit);
    if (!outcome.ok)
        return fail(outcome.message);
    result.changed_edit_data = outcome.changed;
    if (!outcome.changed) {
        result.log.push_back(log_line(LogLevel::Warn, op + ".unchanged: morph '" + edit.morph + "' frame " +
                                                          std::to_string(edit.frame) +
                                                          " already carried exactly this weight; nothing was written"
                                                          " and no edit was recorded"));
    } else {
        result.log.push_back(log_line(
            LogLevel::Info, op + ": model=" + std::to_string(edit.model) + " morph='" + edit.morph +
                                "' frame=" + std::to_string(edit.frame) + " weight=" + text_float(edit.weight) +
                                " kind=" + (outcome.delta.morph.had_key ? "changed" : "added")));
    }
    if (!outcome.note.empty())
        result.log.push_back(log_line(LogLevel::Info, outcome.note));
    result.log.push_back(log_line(LogLevel::Ok, op + " (interactive entry)"));
    note_the_call(ctx, op, result);
    return result;
}

OperatorResult run_morph_restore_invoke(const Params &params, InteractionContext &ctx) {
    const std::string op = kMorphRestoreRecordOperatorName;
    OperatorResult result;
    const std::string *morph = present(params, "morph");
    const std::string *frame_text = present(params, "frame");
    long long frame = 0;
    if (morph == nullptr || frame_text == nullptr) {
        return fail(op + ": --morph and --frame are both required (the parameter table is the public promise and"
                         " these two are what it names)");
    }
    if (!ik_parse_int(*frame_text, frame) || frame < 0 || frame > 0x7fffffffLL) {
        return fail(op + ": --frame must be an integer in [0, 2147483647], got '" + *frame_text + "'");
    }
    if (ctx.morph_restore == nullptr) {
        return fail(op + ": the interactive context carries no restore payload (ctx.morph_restore == nullptr). This"
                         " operator is an INVOKE-ONLY verb: the record it puts back is a whole MorphKeyframe (its raw"
                         " bytes do not fit the string parameter table), so it cannot be driven by --flags -- the host"
                         " session hands it in through InteractionContext::morph_restore. Nothing was written");
    }
    if (*morph != ctx.morph_restore->morph || static_cast<FrameIndex>(frame) != ctx.morph_restore->frame) {
        return fail(op + ": the parameter table and the payload DISAGREE: --morph/--frame say '" + *morph + "'/" +
                    std::to_string(frame) + " while the payload says '" + ctx.morph_restore->morph + "'/" +
                    std::to_string(ctx.morph_restore->frame) +
                    ". The two are meant to be the same fact (the flags are there to NAME the restore), so this"
                    " operator refuses instead of guessing which of the two is meant -- nothing was written");
    }
    const EditOutcome outcome = apply_morph_key_restore(ctx, *ctx.morph_restore);
    if (!outcome.ok)
        return fail(outcome.message);
    result.changed_edit_data = outcome.changed;
    if (!outcome.changed) {
        result.log.push_back(log_line(LogLevel::Warn, op + ".unchanged: morph '" + ctx.morph_restore->morph +
                                                          "' frame=" + std::to_string(ctx.morph_restore->frame) +
                                                          " already held exactly this record; nothing was written"
                                                          " and no edit was recorded"));
    } else {
        result.log.push_back(log_line(
            LogLevel::Info, op + ": model=" + std::to_string(ctx.morph_restore->model) + " morph='" +
                                ctx.morph_restore->morph + "' frame=" + std::to_string(ctx.morph_restore->frame) +
                                " record_present=" + (ctx.morph_restore->record_present ? "true" : "false")));
    }
    if (!outcome.note.empty())
        result.log.push_back(log_line(LogLevel::Info, outcome.note));
    result.log.push_back(log_line(LogLevel::Ok, op + " (interactive entry)"));
    note_the_call(ctx, op, result);
    return result;
}

Operator make_motion_set_morph_key_operator() {
    Operator op{kMorphSetKeyOperatorName, {kWayInvoke, true, false, OperatorVisibility::Visible, false}};
    op.summary = "insert or replace one morph key at (--morph, --frame), leaving every other key untouched";
    op.params = {
        {"morph", true,
         "the morph name, matched the way MMD matches it; a name this model does not carry is refused by name (a"
         " write never creates a morph)",
         "", ParamType::Text, kWayInvoke},
        {"frame", true,
         "the frame to key: any non-negative frame below the absurd bound. A frame past the motion's last key"
         " extends the motion there, and the session recomputes the motion's end after the write",
         "", ParamType::Integer, kWayInvoke},
        {"weight", true, "the weight, written exactly as given", "", ParamType::Number, kWayInvoke},
        {"model", false, "not accepted by the window: it takes the model from the session", "", ParamType::Text,
         kWaysNowhere},
        {"motion", false, "not accepted by the window: it takes the motion from the session", "", ParamType::Text,
         kWaysNowhere},
        {"output", false, "not accepted by the window: it leaves saving to the host", "", ParamType::Text,
         kWaysNowhere},
    };
    op.rules_of_the_way = morph_set_flag_scope_error;
    op.context_requirements = kNeedsWindow | kNeedsSession;
    op.invoke = [](const Params &params, InteractionContext &ctx) { return run_morph_set_invoke(params, ctx); };
    return op;
}

Operator make_motion_restore_morph_record_operator() {
    Operator op{kMorphRestoreRecordOperatorName, {kWayInvoke, true, false, OperatorVisibility::Visible, false}};
    op.summary = "put one recorded morph key back exactly as it was recorded";
    op.params = {
        {"morph", true, "the morph name; it must agree with the recorded key, otherwise the restore is refused", "",
         ParamType::Text, kWayInvoke},
        {"frame", true,
         "the frame being restored; it must agree with the recorded key. Unlike motion_set_morph_key there is no"
         " upper bound here, because undoing the deletion of a last key has to be able to grow the motion again",
         "", ParamType::Integer, kWayInvoke},
        {"model", false, "not accepted by the window: it takes the model from the session", "", ParamType::Text,
         kWaysNowhere},
        {"motion", false, "not accepted by the window: it takes the motion from the session", "", ParamType::Text,
         kWaysNowhere},
        {"output", false, "not accepted by the window: it leaves saving to the host", "", ParamType::Text,
         kWaysNowhere},
    };
    op.rules_of_the_way = morph_restore_flag_scope_error;
    op.context_requirements = kNeedsWindow | kNeedsSession;
    op.invoke = [](const Params &params, InteractionContext &ctx) { return run_morph_restore_invoke(params, ctx); };
    return op;
}

Operator make_motion_restore_record_operator() {
    Operator op{kMotionRestoreRecordOperatorName, {kWayInvoke, true, false, OperatorVisibility::Visible, false}};
    op.summary = "put one recorded bone key back exactly as it was recorded";
    op.params = {
        {"bone", true, "the bone name; it must agree with the recorded key, otherwise the restore is refused", "",
         ParamType::Text, kWayInvoke},
        {"frame", true,
         "the frame being restored; it must agree with the recorded key. Unlike motion_set_key there is no upper bound here, because undoing the deletion of a last key has to be able to grow the motion again",
         "", ParamType::Integer, kWayInvoke},
        {"model", false, "not accepted by the window: it takes the model from the session", "", ParamType::Text,
         kWaysNowhere},
        {"motion", false, "not accepted by the window: it takes the motion from the session", "", ParamType::Text,
         kWaysNowhere},
        {"output", false, "not accepted by the window: it leaves saving to the host", "", ParamType::Text,
         kWaysNowhere},
    };
    op.rules_of_the_way = motion_restore_record_flag_scope_error;
    op.context_requirements = kNeedsWindow | kNeedsSession;
    op.invoke = [](const Params &params, InteractionContext &ctx) { return run_motion_restore_invoke(params, ctx); };
    return op;
}

}
