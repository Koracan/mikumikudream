#include "eval/camera_edit.h"

#include "eval/ik_cli_text.h"
#include "eval/motion_sampler.h"
#include "io/json_writer.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <string>

namespace mmdm {
namespace {

constexpr FrameIndex kAbsurdFrame = 2147483647;

const std::string *present(const Params &params, const char *key) {
    const auto it = params.find(key);
    if (it == params.end() || it->second.empty())
        return nullptr;
    return &it->second;
}

std::string float_text(float value) { return json::number(value); }

std::string vec3_text(const Vec3 &value) {
    return float_text(value.x) + "," + float_text(value.y) + "," + float_text(value.z);
}

int degrees_without_the_fraction(float degrees) { return static_cast<int>(std::lround(degrees)); }

bool the_same_key(const CameraKeyframe &left, const CameraKeyframe &right) {
    return left.frame == right.frame && left.look_at.x == right.look_at.x && left.look_at.y == right.look_at.y &&
           left.look_at.z == right.look_at.z && left.angle.x == right.angle.x && left.angle.y == right.angle.y &&
           left.angle.z == right.angle.z && left.distance == right.distance && left.fov == right.fov &&
           left.perspective == right.perspective && left.ix.x1 == right.ix.x1 && left.ix.y1 == right.ix.y1 &&
           left.ix.x2 == right.ix.x2 && left.ix.y2 == right.ix.y2 && left.iy.x1 == right.iy.x1 &&
           left.iy.y1 == right.iy.y1 && left.iy.x2 == right.iy.x2 && left.iy.y2 == right.iy.y2 &&
           left.iz.x1 == right.iz.x1 && left.iz.y1 == right.iz.y1 && left.iz.x2 == right.iz.x2 &&
           left.iz.y2 == right.iz.y2 && left.irotation.x1 == right.irotation.x1 &&
           left.irotation.y1 == right.irotation.y1 && left.irotation.x2 == right.irotation.x2 &&
           left.irotation.y2 == right.irotation.y2 && left.idistance.x1 == right.idistance.x1 &&
           left.idistance.y1 == right.idistance.y1 && left.idistance.x2 == right.idistance.x2 &&
           left.idistance.y2 == right.idistance.y2 && left.ifov.x1 == right.ifov.x1 && left.ifov.y1 == right.ifov.y1 &&
           left.ifov.x2 == right.ifov.x2 && left.ifov.y2 == right.ifov.y2;
}

std::size_t insert_in_frame_order(std::vector<CameraKeyframe> &keys, const CameraKeyframe &key) {
    std::size_t at = 0;
    while (at < keys.size() && keys[at].frame <= key.frame)
        at++;
    keys.insert(keys.begin() + static_cast<std::ptrdiff_t>(at), key);
    return at;
}

}

std::vector<std::size_t> camera_keys_at(const std::vector<CameraKeyframe> &keys, FrameIndex frame) {
    std::vector<std::size_t> out;
    for (std::size_t index = 0; index < keys.size(); index++) {
        if (keys[index].frame == frame)
            out.push_back(index);
    }
    return out;
}

std::string camera_key_text(const CameraKeyframe &key) {
    char buffer[512];
    std::snprintf(
        buffer, sizeof(buffer),
        "frame=%d,look_at=(%s),angle=(%s),distance=%s,fov=%d,perspective=%s,ix=(%u,%u,%u,%u),ifov=(%u,%u,%u,%u)",
        static_cast<int>(key.frame), vec3_text(key.look_at).c_str(), vec3_text(key.angle).c_str(),
        float_text(key.distance).c_str(), key.fov, key.perspective ? "1" : "0", static_cast<unsigned>(key.ix.x1),
        static_cast<unsigned>(key.ix.y1), static_cast<unsigned>(key.ix.x2), static_cast<unsigned>(key.ix.y2),
        static_cast<unsigned>(key.ifov.x1), static_cast<unsigned>(key.ifov.y1), static_cast<unsigned>(key.ifov.x2),
        static_cast<unsigned>(key.ifov.y2));
    return buffer;
}

EditOutcome apply_camera_key_edit(InteractionContext &ctx, const CameraKeyEdit &edit) {
    EditOutcome out;
    const auto refuse = [&out](const std::string &text) {
        out.ok = false;
        out.refused = true;
        out.changed = false;
        out.message = text;
        return out;
    };
    if (ctx.scene == nullptr)
        return refuse(std::string(kCameraSetKeyOperatorName) +
                      ": the interactive context carries no scene (ctx.scene == nullptr), so there is no camera"
                      " track to write -- refusing instead of exiting 0 on an edit that never happened");
    if (edit.frame < 0 || edit.frame > kAbsurdFrame)
        return refuse(std::string(kCameraSetKeyOperatorName) + ": frame " + std::to_string(edit.frame) +
                      " is outside [0, " + std::to_string(kAbsurdFrame) +
                      "]: a camera key lands on a frame that can be walked to");
    if (!std::isfinite(edit.distance) || !std::isfinite(edit.fov_degrees) || !std::isfinite(edit.look_at.x) ||
        !std::isfinite(edit.look_at.y) || !std::isfinite(edit.look_at.z) || !std::isfinite(edit.angle.x) ||
        !std::isfinite(edit.angle.y) || !std::isfinite(edit.angle.z))
        return refuse(std::string(kCameraSetKeyOperatorName) +
                      ": one of the six numbers is not a finite number: a camera key with a NaN in it would make"
                      " every frame it drives unrenderable, so nothing was written");

    std::vector<CameraKeyframe> &keys = ctx.scene->camera_keyframes;
    const std::vector<std::size_t> at = camera_keys_at(keys, edit.frame);
    if (at.size() >= 2) {
        std::string which;
        for (std::size_t index = 0; index < at.size(); index++)
            which += (index == 0 ? "" : ", ") + std::to_string(at[index]);
        return refuse(std::string(kCameraSetKeyOperatorName) + ": the camera track already carries " +
                      std::to_string(at.size()) + " keys at frame " + std::to_string(edit.frame) + " (records " +
                      which +
                      "). The key at this frame is AMBIGUOUS: the evaluator would silently pick the later"
                      " one, so this operator refuses instead of picking for you -- nothing was written");
    }

    CameraKeyframe written;
    written.frame = edit.frame;
    written.look_at = edit.look_at;
    written.angle = edit.angle;
    written.distance = edit.distance;
    written.fov = degrees_without_the_fraction(edit.fov_degrees);
    written.perspective = edit.perspective;

    out.delta.kind = EditDeltaKind::CameraKey;
    out.delta.camera.frame = edit.frame;
    out.delta.camera.index = at.empty() ? keys.size() : at[0];
    out.delta.camera.had_key = !at.empty();
    if (!at.empty()) {
        out.delta.camera.before = keys[at[0]];
        if (the_same_key(keys[at[0]], written)) {
            out.ok = true;
            out.changed = false;
            out.delta.camera.has_key = true;
            out.delta.camera.after = keys[at[0]];
            out.message = std::string(kCameraSetKeyOperatorName) + ": frame " + std::to_string(edit.frame) +
                          " already carries exactly this key; nothing was written and no edit was recorded";
            return out;
        }
        keys[at[0]] = written;
    } else {
        out.delta.camera.index = insert_in_frame_order(keys, written);
    }
    out.ok = true;
    out.changed = true;
    out.delta.camera.has_key = true;
    out.delta.camera.after = written;
    out.note = std::string(kCameraSetKeyOperatorName) + ": frame " + std::to_string(edit.frame) + " " +
               (out.delta.camera.had_key ? "replaced" : "added") + " one camera key (" + camera_key_text(written) +
               "); the six curves are VMD's linear ones and the field of view landed as " +
               std::to_string(written.fov) + " whole degree(s)";
    if (ctx.journal != nullptr)
        ctx.journal->record(out.delta);
    ctx.writable_session.note_the_camera_track_edit(edit.frame);
    return out;
}

bool apply_camera_key_restore(Scene &scene, const CameraKeyRestore &restore, std::string &error) {
    std::vector<CameraKeyframe> &keys = scene.camera_keyframes;
    const std::vector<std::size_t> at = camera_keys_at(keys, restore.frame);
    if (at.size() > 1) {
        error = "the camera track carries " + std::to_string(at.size()) + " keys at frame " +
                std::to_string(restore.frame) + " and a restore cannot say which of them it means";
        return false;
    }
    if (!restore.record_present) {
        if (at.empty())
            return true;
        keys.erase(keys.begin() + static_cast<std::ptrdiff_t>(at[0]));
        return true;
    }
    if (at.empty()) {
        const std::size_t landing = std::min(restore.index, keys.size());
        keys.insert(keys.begin() + static_cast<std::ptrdiff_t>(landing), restore.record);
        return true;
    }
    keys[at[0]] = restore.record;
    return true;
}

namespace {

bool parse_edit(const Params &params, CameraKeyEdit *out, std::string &error) {
    const std::string op = kCameraSetKeyOperatorName;
    const std::string *frame_text = present(params, "frame");
    if (frame_text == nullptr) {
        error = op + ": --frame is required (a camera key lands on one frame); nothing was written";
        return false;
    }
    long long frame = 0;
    if (!ik_parse_int(*frame_text, frame) || frame < 0 || frame > kAbsurdFrame) {
        error =
            op + ": --frame must be an integer in [0, " + std::to_string(kAbsurdFrame) + "], got '" + *frame_text + "'";
        return false;
    }
    const std::string *look_at_text = present(params, "look_at");
    const std::string *angle_text = present(params, "angle");
    const std::string *distance_text = present(params, "distance");
    const std::string *fov_text = present(params, "fov");
    if (look_at_text == nullptr || angle_text == nullptr || distance_text == nullptr || fov_text == nullptr) {
        error = op + ": --look_at, --angle, --distance and --fov are all required: one camera key is the whole"
                     " framing (six numbers), and a write that left one of them out would rewrite that number with"
                     " something nobody named";
        return false;
    }
    std::string parse_error;
    if (!ik_parse_triple(*look_at_text, out->look_at, parse_error)) {
        error = op + ": --look_at: " + parse_error;
        return false;
    }
    if (!ik_parse_triple(*angle_text, out->angle, parse_error)) {
        error = op + ": --angle: " + parse_error;
        return false;
    }
    double distance = 0.0;
    if (!ik_parse_float(*distance_text, distance)) {
        error = op + ": --distance expects a number, got '" + *distance_text + "'";
        return false;
    }
    double fov = 0.0;
    if (!ik_parse_float(*fov_text, fov)) {
        error = op + ": --fov expects a number of degrees, got '" + *fov_text + "'";
        return false;
    }
    out->frame = static_cast<FrameIndex>(frame);
    out->distance = static_cast<float>(distance);
    out->fov_degrees = static_cast<float>(fov);
    if (const std::string *perspective = present(params, "perspective"))
        out->perspective = *perspective != "off";
    return true;
}

OperatorResult refused(const std::string &message) {
    OperatorResult result;
    result.ok = false;
    result.log.push_back(log_line(LogLevel::Fail, message));
    return result;
}

OperatorResult run_camera_set_key(const Params &params, InteractionContext &ctx) {
    OperatorResult result;
    CameraKeyEdit edit;
    std::string error;
    if (!parse_edit(params, &edit, error))
        return refused(error);
    const EditOutcome outcome = apply_camera_key_edit(ctx, edit);
    if (!outcome.ok)
        return refused(outcome.message);
    result.changed_edit_data = outcome.changed;
    if (!outcome.changed)
        result.log.push_back(log_line(LogLevel::Warn, outcome.message));
    else
        result.log.push_back(log_line(LogLevel::Info, outcome.note));
    result.log.push_back(log_line(LogLevel::Ok, std::string(kCameraSetKeyOperatorName) + " (interactive entry)"));
    ctx.writable_session.note_what_this_call_did(kCameraSetKeyOperatorName, result);
    return result;
}

std::string flag_scope_error(const Params &params) {
    for (const char *key : {"model", "motion", "output"}) {
        if (present(params, key) != nullptr) {
            return std::string(kCameraSetKeyOperatorName) + ": --" + key +
                   " is not accepted by the interactive entry: the camera track belongs to the scene the session"
                   " holds, so the file you named would be silently ignored -- refusing instead";
        }
    }
    return {};
}

}

Operator make_camera_set_key_operator() {
    Operator op{kCameraSetKeyOperatorName, {AnswerShape::None, OperatorVisibility::Visible}};
    op.summary = "insert or replace one camera key of the scene's track: the whole key (look-at, angle, distance,"
                 " field of view, perspective), linear curves, a whole degree of field of view";
    op.params = {
        {"frame", true, "the frame to key: any non-negative frame below the absurd bound", "", ParamType::Integer},
        {"look_at", true, "the point the camera looks at, three comma separated numbers (the MMD camera's own units)",
         "", ParamType::Numbers},
        {"angle", true, "the camera's own rotation in radians, three comma separated numbers", "", ParamType::Numbers},
        {"distance", true,
         "the MMD camera's distance: NEGATIVE means the eye stands in front of the look-at point, which is what a"
         " camera looks like",
         "", ParamType::Number},
        {"fov", true,
         "the field of view in degrees; the key carries it rounded to whole degrees, because that is what a VMD"
         " camera key holds",
         "", ParamType::Number},
        {"perspective", false,
         "on for the perspective camera (the default) and off for the orthographic one: a VMD camera key writes"
         " this as one flag",
         "on,off", ParamType::Switch},
        {"model", false, "not accepted by the window: the camera track belongs to the scene", "", ParamType::Text},
        {"motion", false, "not accepted by the window: the camera track belongs to the scene", "", ParamType::Text},
        {"output", false, "not accepted by the window: it leaves saving to the host", "", ParamType::Text},
    };
    op.rules_of_the_call = flag_scope_error;
    op.set_does([](const Params &params, InteractionContext &ctx) { return run_camera_set_key(params, ctx); });
    return op;
}

}
