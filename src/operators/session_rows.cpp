#include "operators/session_rows.h"

#include "core/switch.h"
#include "core/log_line.h"
#include "eval/ik_cli_text.h"
#include "eval/motion_edit.h"
#include "operators/content_digest_operator.h"
#include "operators/edit_actions.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"
#include "operators/the_readings.h"
#include "core/editor_camera.h"
#include "session/app_session.h"
#include "session/content_digest.h"
#include "session/digest_sources.h"
#include "session/phase_ledger.h"
#include "session/readings.h"
#include "session/model_usage_cells.h"
#include "session/row_model.h"
#include "session/session_borrow.h"
#include "session/the_answer.h"
#include "io/json_writer.h"
#include "session/session_state_json.h"

#include <memory>
#include <string>

namespace mmdm {
namespace session {
namespace {

//   点名那一格：没写这一格就是没点名（落在当前模型上），写了（哪怕写的是空串）就交给会话按名认。
ModelAddress the_model_this_call_names(const Params &params, const char *param_name = "model") {
    ModelAddress address;
    address.written = mmdm::param_named(params, param_name);
    address.text = mmdm::param_text(params, param_name);
    return address;
}

//  这一行没有前置拒绝：参数自己那一半校验在别的行里，这一行什么都不先拒。
std::string nothing_to_refuse(const ReadingContext &, const Params &, const std::string &) { return {}; }

OperatorResult the_answer(const AppSession &session, const char *name, const AppOutcome &outcome,
                          const std::string &surface, const AppEvidence *evidence = nullptr,
                          const AppAppearance *appearance = nullptr, const AppDigest *digest = nullptr,
                          const AppIkGraph *ik_graph = nullptr, const AppControllerValue *controller = nullptr) {
    OperatorResult result;
    if (!outcome.ok) {
        result.refuse(outcome.message.empty() ? std::string(name) + ": the action on this session refused it (status " +
                                                    outcome.status + "); nothing was done"
                                              : mmdm::one_line(outcome.message));
    } else {
        result.ok = true;
        result.log.assign(1, mmdm::log_line(LogLevel::Ok, mmdm::one_line(outcome.message)));
    }
    result.data_json = session_state_json(session, surface, (evidence != nullptr && outcome.ok) ? evidence : nullptr,
                                          (appearance != nullptr && outcome.ok) ? appearance : nullptr,
                                          (digest != nullptr && outcome.ok) ? digest : nullptr,
                                          (ik_graph != nullptr && outcome.ok) ? ik_graph : nullptr,
                                          (controller != nullptr && outcome.ok) ? controller : nullptr);
    //  这一次调用在会话上留下的那一份（它写下的话、点过的路径、挪过的相机、写回的那一笔）跟着答案走：
    //  读者不必再回去翻会话，答案自己就是那一次调用的记录。
    result.record = std::make_shared<const AppOutcome>(outcome);
    return result;
}

OperatorResult the_refusal(const std::string &why) {
    OperatorResult result;
    result.refuse(mmdm::one_line(why));
    return result;
}

//   The rows and the sentence come from session/model_usage_cells.h and from nowhere else: this row hands the
//   evaluator's own account to the script side instead of keeping a second copy of those counts.

std::string refusal_controller_value(const ReadingContext &ticket, const Params &params, const std::string &) {
    const std::string frame = mmdm::param_text(params, "frame");
    if (frame.empty() || frame == "None")
        return {};
    int number = 0;
    return mmdm::param_integer(params, "controller_value", "frame", &number);
}

//   重排的寻址：一份模型的身份（#3）与一个位置。两个都写成数，但不是同一件事 —— 位置不是身份。
std::string refusal_move_model(const ReadingContext &ticket, const Params &params, const std::string &) {
    int to = 0;
    return mmdm::param_integer(params, "move_model", "to", &to);
}

std::string refusal_open_camera(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (mmdm::param_text(params, "path").empty()) {
        return "open_camera: refusing: it has to name the .vmd whose camera track this scene takes (an unnamed"
               " import would write nothing and a green exit code would then be read as a track that landed);"
               " nothing was done";
    }
    return {};
}

std::string refusal_export_camera(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (mmdm::param_text(params, "path").empty()) {
        return "export_camera: refusing: this call names no path, and a camera track is written to a file - name the"
               " file to write it to; nothing was written";
    }
    return {};
}

std::string refusal_dump_bones(const ReadingContext &ticket, const Params &params, const std::string &) {
    const std::string format = mmdm::param_text(params, "format");
    if (!format.empty() && format != "json") {
        return std::string("dump_bones: refusing: --format '") + format +
               "' is not one this entry writes (it writes json) - not one byte was written";
    }
    return {};
}

std::string refusal_set_frame(const ReadingContext &ticket, const Params &params, const std::string &) {
    int frame = 0;
    return mmdm::param_integer(params, "set_frame", "frame", &frame);
}

std::string refusal_select_bone(const ReadingContext &ticket, const Params &params, const std::string &) {
    int index = 0;
    if (const std::string bad = mmdm::param_integer(params, "select_bone", "index", &index); !bad.empty()) {
        return bad;
    }
    if (index < 0) {
        return std::string("operator 'select_bone': refusing: --index must be a non-negative integer"
                           " (got '") +
               mmdm::param_text(params, "index") + "'); nothing was done";
    }
    return {};
}

float pick_pixel_of(const Params &params, const char *name) {
    double value = 0.0;
    (void)mmdm::param_number(params, "pick", name, &value);
    return static_cast<float>(value);
}

std::string refusal_pick(const ReadingContext &ticket, const Params &params, const std::string &) {
    double x = 0.0;
    if (const std::string bad = mmdm::param_number(params, "pick", "x", &x); !bad.empty())
        return bad;
    double y = 0.0;
    return mmdm::param_number(params, "pick", "y", &y);
}

std::string refusal_edit_pose(const ReadingContext &ticket, const Params &params, const std::string &) {
    const std::string phase = mmdm::param_text(params, "phase");
    if (!phase.empty() && phase != "commit" && phase != "preview") {
        return "edit_pose: refusing: --phase must be one of commit / preview (got '" + phase + "'); nothing was done";
    }
    double value = 0.0;
    return mmdm::param_number(params, "edit_pose", "value", &value);
}

std::string refusal_edit_morph(const ReadingContext &ticket, const Params &params, const std::string &) {
    const std::string morph = mmdm::param_text(params, "morph");
    if (morph.empty() || morph == "None") {
        return "edit_morph: refusing: --morph is required (it is the name this model wrote down); nothing was done";
    }
    const std::string phase = mmdm::param_text(params, "phase");
    if (!phase.empty() && phase != "commit" && phase != "preview") {
        return "edit_morph: refusing: --phase must be one of preview / commit (got '" + phase + "'); nothing was done";
    }
    double weight = 0.0;
    return mmdm::param_number(params, "edit_morph", "weight", &weight);
}

std::string refusal_edit_camera(const ReadingContext &ticket, const Params &params, const std::string &) {
    const std::string phase = mmdm::param_text(params, "phase");
    if (!phase.empty() && phase != "commit" && phase != "preview") {
        return "edit_camera: refusing: --phase must be one of commit / preview (got '" + phase + "'); nothing was done";
    }
    double value = 0.0;
    return mmdm::param_number(params, "edit_camera", "value", &value);
}

std::string refusal_keypose(const ReadingContext &ticket, const Params &params, const std::string &) {
    int frame = 0;
    return mmdm::param_integer(params, "keypose", "frame", &frame);
}

namespace {

//   一条镜头键的六个数：哪一帧、注视点、角度、距离、视场角、透视。缺一个就按名拒绝（缺的那一个会被静默改写）。
struct CameraKeyWriteRequest {
    int frame = 0;
    Vec3 look_at;
    Vec3 angle;
    float distance = 0.0f;
    float fov_degrees = 30.0f;
    bool perspective = true;
};

std::string parse_camera_key_write(const Params &params, CameraKeyWriteRequest *out) {
    if (const std::string bad = mmdm::param_integer(params, "camera_set_key", "frame", &out->frame); !bad.empty())
        return bad;
    if (out->frame < 0) {
        return std::string("camera_set_key: refusing: --frame must be a non-negative whole number (got '") +
               mmdm::param_text(params, "frame") + "'); nothing was done";
    }
    for (const char *name : {"look_at", "angle", "distance", "fov"}) {
        if (!mmdm::param_named(params, name)) {
            return std::string("camera_set_key: refusing: --") + name +
                   " is required: one camera key is the whole framing (six numbers), and a write that left one of"
                   " them out would rewrite that number with something nobody named; nothing was done";
        }
    }
    std::string why;
    if (!mmdm::ik_parse_triple(mmdm::param_text(params, "look_at"), out->look_at, why)) {
        return "camera_set_key: refusing: --look_at needs x,y,z (" + why + "); nothing was written";
    }
    if (!mmdm::ik_parse_triple(mmdm::param_text(params, "angle"), out->angle, why)) {
        return "camera_set_key: refusing: --angle needs x,y,z in radians (" + why + "); nothing was written";
    }
    double distance = 0.0;
    if (const std::string bad = mmdm::param_number(params, "camera_set_key", "distance", &distance); !bad.empty())
        return bad;
    double fov = 0.0;
    if (const std::string bad = mmdm::param_number(params, "camera_set_key", "fov", &fov); !bad.empty())
        return bad;
    out->distance = static_cast<float>(distance);
    out->fov_degrees = static_cast<float>(fov);
    const std::string perspective = mmdm::param_text(params, "perspective");
    if (!perspective.empty() && perspective != "on" && perspective != "off") {
        return "camera_set_key: refusing: --perspective must be on or off (got '" + perspective +
               "'); nothing was done";
    }
    out->perspective = perspective != "off";
    return {};
}

}

std::string refusal_camera_set_key(const ReadingContext &ticket, const Params &params, const std::string &) {
    CameraKeyWriteRequest request;
    return parse_camera_key_write(params, &request);
}

namespace {

//   set_key_curve 的参数：哪一条通道、那四条数。闭集与范围都在这里拒绝（参数表把它们再声明一次给读者）。
struct CurveWriteRequest {
    std::string bone;
    int frame = 0;
    std::string channel;
    InterpolationCurve curve;
};

std::string parse_curve_write(const Params &params, CurveWriteRequest *out) {
    out->bone = mmdm::param_text(params, "bone");
    if (out->bone.empty() || out->bone == "None") {
        return "set_key_curve: refusing: it has to name the bone whose key is rewritten -- a curve belongs to one"
               " bone's own key, and an unnamed write would have no target; nothing was done";
    }
    if (const std::string bad = mmdm::param_integer(params, "set_key_curve", "frame", &out->frame); !bad.empty())
        return bad;
    out->channel = mmdm::param_text(params, "channel");
    BoneCurveChannel channel = BoneCurveChannel::TranslationX;
    if (!mmdm::bone_curve_channel_from_name(out->channel, &channel)) {
        return "set_key_curve: refusing: '" + out->channel + "' is not one of the four channels (" +
               std::string(mmdm::kBoneCurveChannelNames) +
               ") - one channel one curve, and a key has no fifth one;"
               " nothing was done";
    }
    const std::string curve = mmdm::param_text(params, "curve");
    const std::vector<std::string> parts = mmdm::ik_split(curve, ',');
    if (parts.size() != 4) {
        return "set_key_curve: refusing: the curve needs four comma separated whole numbers (x1,y1,x2,y2), got '" +
               curve + "'; nothing was done";
    }
    std::uint8_t values[4] = {0, 0, 0, 0};
    for (std::size_t i = 0; i < 4; i++) {
        long long number = 0;
        if (!mmdm::ik_parse_int(parts[i], number) || number < 0 || number > 255) {
            return "set_key_curve: refusing: the curve's numbers are whole numbers in 0..255 (the VMD format's"
                   " quantisation), and '" +
                   mmdm::ik_trim(parts[i]) + "' is not one of them (in '" + curve + "'); nothing was done";
        }
        values[i] = static_cast<std::uint8_t>(number);
    }
    out->curve = InterpolationCurve{values[0], values[1], values[2], values[3]};
    return {};
}

}

std::string refusal_set_key_curve(const ReadingContext &ticket, const Params &params, const std::string &) {
    CurveWriteRequest request;
    return parse_curve_write(params, &request);
}

namespace {

struct ControllerWriteRequest {
    std::string name;
    int frame = 0;
    bool has_position = false;
    Vec3 position;
    bool has_rotation = false;
    Vec4 rotation;
};

std::string parse_controller_write(const Params &params, ControllerWriteRequest *out) {
    out->name = mmdm::param_text(params, "name");
    if (out->name.empty() || out->name == "None") {
        return "set_controller_value: refusing: it has to name the controller (or the bone) whose value is written"
               " -- an unnamed write would have no target; nothing was done";
    }
    if (const std::string bad = mmdm::param_integer(params, "set_controller_value", "frame", &out->frame); !bad.empty())
        return bad;
    const std::string position = mmdm::param_text(params, "position");
    if (!position.empty() && position != "None") {
        std::string why;
        if (!mmdm::ik_parse_triple(position, out->position, why)) {
            return "set_controller_value: refusing: the position needs x,y,z in MMD units (" + why +
                   "); nothing"
                   " was written";
        }
        out->has_position = true;
    }
    const std::string rotation = mmdm::param_text(params, "rotation");
    if (!rotation.empty() && rotation != "None") {
        const std::vector<std::string> parts = mmdm::ik_split(rotation, ',');
        if (parts.size() != 4) {
            return "set_controller_value: refusing: the rotation needs four comma separated numbers (x,y,z,w), got '" +
                   rotation + "'; nothing was written";
        }
        double values[4] = {0.0, 0.0, 0.0, 0.0};
        for (int i = 0; i < 4; i++) {
            if (!mmdm::ik_parse_float(parts[static_cast<std::size_t>(i)], values[i])) {
                return "set_controller_value: refusing: the rotation expects a number, got '" +
                       mmdm::ik_trim(parts[static_cast<std::size_t>(i)]) + "' (in '" + rotation +
                       "'); nothing was written";
            }
        }
        out->rotation = Vec4{static_cast<float>(values[0]), static_cast<float>(values[1]),
                             static_cast<float>(values[2]), static_cast<float>(values[3])};
        out->has_rotation = true;
    }
    if (!out->has_position && !out->has_rotation) {
        return "set_controller_value: refusing: name the position and/or the rotation to write -- a call that names"
               " neither would write no value at all and a green exit code would then be read as an edit that never"
               " happened; nothing was written";
    }
    return {};
}

}

std::string refusal_set_controller_value(const ReadingContext &ticket, const Params &params, const std::string &) {
    ControllerWriteRequest request;
    return parse_controller_write(params, &request);
}

//   这一跑用哪个渲染器（设值，不是取反）：落不落得下去由会话那一侧问渲染器表，这一行只转名字。

std::string refusal_switch_physics(const ReadingContext &ticket, const Params &params, const std::string &) {
    mmdm::Switch value;
    if (!mmdm::parse_switch(mmdm::param_text(params, "on"), &value)) {
        return "switch_physics: refusing: --on takes " + mmdm::switch_expectation() + " (got '" +
               mmdm::param_text(params, "on") + "'); nothing was done";
    }
    return {};
}

bool param_is_given(const Params &params, const char *name) { return params.find(name) != params.end(); }

std::string refusal_move_view(const ReadingContext &ticket, const Params &params, const std::string &) {
    EditorCameraGesture gesture = EditorCameraGesture::Orbit;
    if (!editor_camera_gesture_from(mmdm::param_text(params, "gesture"), &gesture)) {
        return std::string("move_view: refusing: --gesture '") + mmdm::param_text(params, "gesture") +
               "' is not one of " + editor_camera_gesture_names_text(" / ") + "; nothing was done";
    }
    const std::string which = editor_camera_gesture_name(gesture);
    const EditorCameraGestureNumbers wanted = editor_camera_gesture_numbers(gesture);
    const bool has_dx = param_is_given(params, "dx");
    const bool has_dy = param_is_given(params, "dy");
    const bool has_steps = param_is_given(params, "steps");
    if (!wanted.dx && has_dx) {
        return "move_view: refusing: --dx belongs to orbit and to pan, and this is " + which + "; nothing was done";
    }
    if (!wanted.dy && has_dy) {
        return "move_view: refusing: --dy belongs to orbit and to pan, and this is " + which + "; nothing was done";
    }
    if (!wanted.steps && has_steps) {
        return "move_view: refusing: --steps belongs to zoom, and this is " + which + "; nothing was done";
    }
    if (wanted.dx && !has_dx) {
        return "move_view: refusing: --gesture " + which +
               " needs --dx and --dy (the pixel delta that"
               " was dragged); nothing was done";
    }
    if (wanted.dy && !has_dy) {
        return "move_view: refusing: --gesture " + which +
               " needs --dx and --dy (the pixel delta that"
               " was dragged); nothing was done";
    }
    if (wanted.steps && !has_steps) {
        return "move_view: refusing: --gesture zoom needs --steps (the wheel notch count); nothing was"
               " done";
    }
    double number = 0.0;
    if (const std::string bad = mmdm::param_number(params, "move_view", "dx", &number); !bad.empty()) {
        return bad;
    }
    if (const std::string bad = mmdm::param_number(params, "move_view", "dy", &number); !bad.empty()) {
        return bad;
    }
    int steps = 0;
    if (const std::string bad = mmdm::param_integer(params, "move_view", "steps", &steps); !bad.empty()) {
        return bad;
    }
    if (wanted.steps && steps == 0) {
        return "move_view: refusing: --steps 0 scrolls nowhere (a zero notch count is not a dolly);"
               " nothing was done";
    }
    return {};
}

std::string refusal_attach_view(const ReadingContext &ticket, const Params &params, const std::string &) {
    const std::string text = mmdm::param_text(params, "attached");
    if (text.empty())
        return {};
    mmdm::Switch value;
    if (!mmdm::parse_switch(text, &value)) {
        return "attach_view: refusing: --attached takes " + mmdm::switch_expectation() + " (got '" + text +
               "'); nothing was done";
    }
    return {};
}

//  开播前那一条拒绝：手还按着（或者还握着一份没落笔的候选）时开播，第一拍就把游标走掉、候选被收走，
//  那条拖拽在指针底下消失。手势现场由调用者带着（read.gesture），会话一个字节都不留。
std::string the_gesture_in_the_way(const AppSession &session, const GizmoGesture &gesture) {
    const AppState state = the_state(session);
    std::string what;
    for (const std::string &bone : state.gesture_bones)
        what += (what.empty() ? "bone(s) '" : "', '") + bone;
    if (!state.gesture_bones.empty())
        what += "'";
    for (const std::string &morph : state.gesture_morphs)
        what += (what.empty() ? "morph weight(s) '" : ", '") + morph;
    if (!state.gesture_morphs.empty())
        what += "'";
    const std::string standing = what.empty() ? "the gesture was opened on frame " + std::to_string(state.frame)
                                              : what + " held on frame " + std::to_string(state.frame);
    if (session.gizmo().dragging(gesture))
        return "a drag is still held open (the pointer has not let go; " + standing + ")";
    if (session.gizmo().holding_a_candidate())
        return "a gesture still holds a candidate pose that has not been written to a key (" + standing + ")";
    return std::string();
}

std::string refusal_play_pause(const ReadingContext &ticket, const Params &, const std::string &) {
    const AppSession &session = static_cast<const AppSession &>(ticket.session);
    //  停播不问手势：这一格只挡"开播"。
    if (session.playing() || ticket.gesture == nullptr)
        return {};
    const std::string in_the_way = the_gesture_in_the_way(session, *ticket.gesture);
    if (in_the_way.empty())
        return {};
    return "play_pause: the playback cannot start: " + in_the_way +
           " - a beat walks the cursor off the frame the gesture was started on, so the gesture would be"
           " taken away under the pointer; finish the drag (Return writes it, Esc drops it) or let go of"
           " the pointer first; nothing was done and the playback is still stopped";
}

std::string refusal_switch_panel(const ReadingContext &ticket, const Params &params, const std::string &) {
    AppPanel panel;
    if (!app_panel_from_name(mmdm::param_text(params, "panel"), &panel)) {
        return std::string("switch_panel: refusing: --panel '") + mmdm::param_text(params, "panel") +
               "' is not one of " + app_panel_names_text(" / ") + "; nothing was done";
    }
    mmdm::Switch value;
    if (!mmdm::parse_switch(mmdm::param_text(params, "on"), &value)) {
        return "switch_panel: refusing: --on takes " + mmdm::switch_expectation() + " (got '" +
               mmdm::param_text(params, "on") + "'); nothing was done";
    }
    return {};
}

std::string refusal_build_ik_graph(const ReadingContext &ticket, const Params &params, const std::string &) {
    mmdm::Switch value;
    const std::string text = mmdm::param_text(params, "force");
    if (!text.empty() && !mmdm::parse_switch(text, &value)) {
        return "build_ik_graph: refusing: --force takes " + mmdm::switch_expectation() + "; nothing was done";
    }
    return {};
}

std::string refusal_build_controllers(const ReadingContext &ticket, const Params &params, const std::string &) {
    mmdm::Switch value;
    const std::string text = mmdm::param_text(params, "force");
    if (!text.empty() && !mmdm::parse_switch(text, &value)) {
        return "build_controllers: refusing: --force takes " + mmdm::switch_expectation() + "; nothing was done";
    }
    return {};
}

//   给了、而且读得出来才算点名（--grid 后面没跟值时读成空串，与"没给"同一支）。
bool a_named_switch(const Params &params, const char *name, mmdm::Switch *value) {
    const std::string text = mmdm::param_text(params, name);
    if (text.empty())
        return false;
    return mmdm::parse_switch(text, value);
}

std::string refusal_render_display(const ReadingContext &ticket, const Params &params, const std::string &) {
    mmdm::Switch value;
    if (!a_named_switch(params, "gizmo", &value) && !a_named_switch(params, "grid", &value) &&
        !a_named_switch(params, "axes", &value) && !a_named_switch(params, "overlay", &value)) {
        return "render_display: refusing: it has to name at least one of --gizmo / --grid / --axes /"
               " --overlay (a call that changes nothing is refused rather than counted as a press);"
               " nothing was done";
    }
    return {};
}

//   一行一行的寻址：这一格收的是一串身份（row_model 给出的那一串），它说的是"哪一行"，不是"第可见几行"。
std::string refusal_select_row(const ReadingContext &ticket, const Params &params, const std::string &) {
    session::RowIdentity identity;
    const std::string text = mmdm::param_text(params, "row");
    if (!session::parse_row_identity(text, &identity)) {
        return std::string("select_row: refusing: --row '") + text + "' is not a row identity (" +
               session::row_identity_syntax_text() + "); nothing was done";
    }
    SelectMode mode = SelectMode::Replace;
    const std::string mode_text = mmdm::param_text(params, "mode");
    if (!mode_text.empty() && !parse_select_mode(mode_text, &mode)) {
        return std::string("select_row: refusing: --mode must be one of ") + select_mode_list() + " (got '" +
               mode_text + "'); nothing was done";
    }
    return {};
}

std::string refusal_delete_model(const ReadingContext &ticket, const Params &params, const std::string &) { return {}; }

//   一个键的寻址：行身份 + 帧。它选的是"那一行在那一帧的那一个键"，不是"第几个键"。
std::string refusal_select_key(const ReadingContext &ticket, const Params &params, const std::string &) {
    session::RowIdentity identity;
    const std::string text = mmdm::param_text(params, "row");
    if (!session::parse_row_identity(text, &identity)) {
        return std::string("select_key: refusing: --row '") + text + "' is not a row identity (" +
               session::row_identity_syntax_text() + "); nothing was done";
    }
    int frame = 0;
    return mmdm::param_integer(params, "select_key", "frame", &frame);
}

std::string refusal_step_frame(const ReadingContext &ticket, const Params &params, const std::string &) {
    int frames = 0;
    if (const std::string bad = mmdm::param_integer(params, "step_frame", "frames", &frames); !bad.empty()) {
        return bad;
    }
    if (frames == 0) {
        return std::string("step_frame: refusing: --frames 0 walks nowhere (a press that changes nothing is"
                           " refused rather than counted as a step); nothing was done");
    }
    return {};
}

OperatorResult run_state(const ReadingContext &read, const Params &) {
    const AppSession &session = static_cast<const AppSession &>(read.session);
    const SessionDecl *row = find_session_decl("state");
    OperatorResult result;
    result.ok = true;
    result.log.assign(1, mmdm::log_line(LogLevel::Ok, mmdm::one_line(std::string("state") + ": " +
                                                                     (row != nullptr ? row->doc : std::string()))));
    result.answer = state_answer(session, read.surface);
    return result;
}

OperatorResult run_log(const ReadingContext &, const Params &) {
    return the_refusal("log: this row has no operator face (it is only that one count of the "
                       "session's own account); nothing was done");
}

//   顶点流缓冲那几格只有这一处说法：写了几次、新分配了几块、写进了别人还拿着的那一块的几次。
std::string vertex_buffer_cells(const AppSession &session) {
    return "vertex_buffer_writes=" + std::to_string(session.vertex_buffer_writes()) +
           " vertex_buffer_allocations=" + std::to_string(session.vertex_buffer_allocations()) +
           " vertex_buffer_writes_on_a_held_buffer=" + std::to_string(session.vertex_buffer_writes_on_a_held_buffer()) +
           " (the session never writes a buffer somebody else is holding: the pool only hands out a block"
           " nobody has, and the allocations are how many blocks it ever had to ask for)";
}

//   资产几何那几格：这一批每一条实例各说一句（同一个对象 = 索引流与材质段命中）。
std::string asset_geometry_cells(const std::vector<AppAssetGeometry> &geometries) {
    std::string text;
    for (std::size_t at = 0; at < geometries.size(); at++) {
        text += (text.empty() ? "" : "; ") + std::string("instance ") + std::to_string(at) +
                " asset_geometry_id=" + std::to_string(geometries[at].id) +
                " asset_geometry_reused=" + (geometries[at].reused ? "yes" : "no");
    }
    return text.empty() ? std::string("no instance was assembled") : text;
}

OperatorResult run_model_usage(const ReadingContext &read, const Params &params) {
    const AppSession &session = static_cast<const AppSession &>(read.session);
    const TimelineSession &timeline = session.timeline_session();
    std::vector<std::string> notes;
    const std::vector<ModelUsageRow> rows = model_usage_rows(timeline.evaluator(), timeline.model_identities(), &notes);
    const ModelUsageTotals totals = model_usage_totals(timeline.evaluator());
    SessionModelUsage row_cells;
    row_cells.rows = model_usage_rebuild_json(rows);
    row_cells.columns = model_usage_rebuild_columns(rows, totals);
    OperatorResult result;
    result.ok = true;
    result.data_json =
        session_state_json(session, read.surface, nullptr, nullptr, nullptr, nullptr, nullptr, &row_cells);
    result.log.push_back(log_line(
        LogLevel::Ok, "model_usage: " + row_cells.columns +
                          " (what the rebuild of each model of this scene cost so far: the state it was built with"
                          " and the sampler bound to its motion - one row per model in scene order, with the"
                          " two batch sums of those rows; the skin count is the assembly's own reading, not"
                          " this one's; this is a reading: not one accounting line was written)"));
    result.log.insert(result.log.end(), notes.begin(), notes.end());
    return result;
}
} // namespace

//  声明表里会改会话的那几行：声明表在它那一处把会话这一份交进来，于是可写的那一半只在这一族的签名里出现，
//  而几条会话动作只在这里够得到 —— 库外仍旧只剩算子这一条路。
struct SessionRows {

    static OperatorResult run_evidence(AppSession &session, const ReadingContext &read, const Params &params) {
        AppOutcome outcome = begin("evidence", std::string());
        AppEvidence evidence;
        std::size_t target = 0;
        if (!session.the_model_this_call_names(the_model_this_call_names(params), "evidence", &outcome, &target))
            return the_answer(session, "evidence", finish(std::move(outcome), the_state(session), read.verdict),
                              read.surface, &evidence);
        evidence = the_evidence(session, target);
        if (!evidence.product_ok) {
            outcome.status = "refused";
            outcome.message = "evidence: the product the motion of " + model_cell(session.timeline_session(), target) +
                              " encodes to right now cannot be produced (" + evidence.problem + "); nothing was done";
            return the_answer(session, "evidence", finish(std::move(outcome), the_state(session), read.verdict),
                              read.surface, &evidence);
        }
        outcome.ok = true;
        outcome.status = "ok";
        outcome.message = "evidence: " + model_cell(session.timeline_session(), target) + " encodes to " +
                          std::to_string(evidence.product_bytes) + " bytes, sha256=" + evidence.product_sha256 + " (" +
                          std::to_string(evidence.bones) + " bones, " + std::to_string(evidence.bone_keys) +
                          " bone key(s), " + std::to_string(evidence.morph_keys) + " morph key(s), " +
                          std::to_string(evidence.camera_keys) +
                          " camera key(s); named by this request (a model's product carries no camera track - the"
                          " scene's track has its own door), and one version of that motion is encoded once: a version"
                          " this session has already handed over answers this request without encoding it again)";
        return the_answer(session, "evidence", finish(std::move(outcome), the_state(session), read.verdict),
                          read.surface, &evidence);
    }

    static OperatorResult run_appearance(AppSession &session, const ReadingContext &read, const Params &) {
        AppOutcome outcome = begin("appearance", std::string());
        const AppAppearance appearance = the_appearance(session, read.viewport);
        if (!appearance.ok) {
            outcome.status = "refused";
            outcome.message = "appearance: " + appearance.problem;
        } else {
            outcome.ok = true;
            outcome.status = "ok";
            outcome.message =
                "appearance: the picture in hand (the one the last assembly this session produced; this"
                " reading assembles nothing): frame " +
                std::to_string(appearance.frame) + ", " + std::to_string(appearance.vertices) + " vertices + " +
                std::to_string(appearance.indices) + " indices, identity " + appearance.identity + ", batch_sha256 " +
                appearance.batch_sha256 + ", camera_matrix_sha256 " +
                (appearance.camera_matrix_sha256.empty() ? std::string("-") : appearance.camera_matrix_sha256) +
                (appearance.is_the_session_version
                     ? "; it is the session's current version (the version this call's pixel pair asks for)"
                     : "; it is NOT the session's current version (the session has moved since this picture was"
                       " assembled: call beat_viewport first to take it as it is now)");
            outcome.message += "; " + asset_geometry_cells(appearance.geometries) +
                               " (the index stream and the material segments live in those shared objects: the same"
                               " object means they hit, a new one means they were rebuilt; each model of the scene has"
                               " its own, so which one is current does not throw the other away)";
            outcome.message += "; bone matrices " + std::to_string(appearance.bone_matrix_rows) +
                               " x 64 = " + std::to_string(appearance.bone_matrix_bytes) + " bytes and morph weights " +
                               std::to_string(appearance.morph_weight_bytes) +
                               " bytes this beat (the half that changes every beat), batch digest version " +
                               appearance.digest_version;
            outcome.message +=
                "; " + viewport_skin_cells(appearance.skins, appearance.skins_by_model, appearance.written_streams) +
                " (how many times this assembly wrote a vertex stream for each model, the batch total, and"
                " how many instances' vertex streams this beat wrote: one record, three readers; a beat"
                " whose pose and asset did not change writes none)";
            outcome.message +=
                "; " + viewport_stream_cells(appearance.stream_standings) +
                " (one row per instance in scene order: whether this beat wrote that instance's vertex"
                " stream or the bytes the batch holds are still the device's, and which condition decided"
                " it - the pose identity, this instance's own version and the asset identity each answer"
                " half)";
            outcome.message +=
                "; " + viewport_version_cells(appearance.version_bone_matrix_rows) +
                " (how many bone matrix rows this beat's versions were computed from: only the instances"
                " whose pose moved are hashed again, the ones the batch already holds keep the version they"
                " were written with)";
            outcome.message += "; " + vertex_buffer_cells(session);
        }
        OperatorResult result =
            the_answer(session, "appearance", finish(std::move(outcome), the_state(session), read.verdict),
                       read.surface, nullptr, &appearance);
        //  手里那一张画面按类型答：装配按哪一对像素、宽高比多少、试过没有、为什么没有，与它站哪一帧说的是同一张。
        //  文本那一半就是这一次已经写下的那份机器 JSON，不为第二个读者再拼一遍。
        const std::string text = result.data_json;
        result.answer =
            OperatorAnswer::of_appearance(std::make_shared<const AppAppearance>(appearance), [text]() { return text; });
        return result;
    }

    static OperatorResult run_digest(AppSession &session, const ReadingContext &read, const Params &params) {
        AppOutcome outcome = begin("digest", std::string());
        AppDigest digest;
        AppSessionDigests sources(&session);
        sources.the_site_is(read.viewport);
        const long long digests_before = content_digests_computed();
        Params wanted;
        wanted["scope"] = mmdm::param_text(params, "scope");
        for (const char *name : {"frame", "start_frame", "preview"}) {
            const std::string text = mmdm::param_text(params, name);
            if (!text.empty() && text != "None")
                wanted[name] = text;
        }
        WritingContext ctx(session);
        borrow_session_for_operator(kContentDigestOperatorName, session.timeline_session(), ctx);
        ctx.read.viewport = read.viewport;
        ctx.read.active_model = the_current_model(session.timeline_session()).index;
        ctx.read.digest_sources = &sources;

        //  这一条读数问的就是内容摘要那一份实现本身：两条路在同一层里，经口那一次调用不再需要。
        const OperatorResult result = run_the_content_digest(wanted, ctx.read);
        if (!result.ok) {
            outcome.status = "refused";
            const std::string why = one_line_verdict(result.log);
            outcome.message = !why.empty()
                                  ? why
                                  : ("digest: the content digest operator '" + std::string(kContentDigestOperatorName) +
                                     "' did not run, so no digest was"
                                     " computed");
            return the_answer(session, "digest", finish(std::move(outcome), the_state(session), read.verdict),
                              read.surface, nullptr, nullptr, &digest);
        }
        digest.scope = mmdm::param_text(params, "scope");
        digest.value = sources.last_value();
        if (digest.scope != std::string(kDigestScopeEditData))
            digest.frame = session.timeline_session().display_frame();
        //   这一趟算了几份内容摘要：这一条请求自己算出来的那几份（默认路径上一份都不算，所以它是 0；
        //   点名一帧就是 1）。它不拿上一次的旧值，也不拿整个会话的累计数。
        digest.content_digests = content_digests_computed() - digests_before;
        outcome.ok = true;
        outcome.status = "ok";
        outcome.message = one_line_verdict(result.log);
        OperatorResult answer =
            the_answer(session, "digest", finish(std::move(outcome), the_state(session), read.verdict), read.surface,
                       nullptr, nullptr, &digest);
        //  这一趟求出来的那一枚摘要按类型答（哪一段字节、值、帧、算了几份）：读者要一格就取一格，不必拆文本。
        //  文本那一半就是这一次已经写下的那份机器 JSON。
        const std::string text = answer.data_json;
        answer.answer = OperatorAnswer::of_digest(std::make_shared<const AppDigest>(digest), [text]() { return text; });
        return answer;
    }

    static OperatorResult run_ik_graph(AppSession &session, const ReadingContext &read, const Params &params) {
        AppIkGraph reading;
        const AppOutcome outcome = session.ik_graph_command(&reading, the_model_this_call_names(params));
        return the_answer(session, "ik_graph", outcome, read.surface, nullptr, nullptr, nullptr, &reading);
    }

    static OperatorResult run_controller_value(AppSession &session, const ReadingContext &read, const Params &params) {
        const std::string early = refusal_controller_value(read, params, read.surface);
        if (!early.empty())
            return the_refusal(early);
        AppControllerValue reading;
        const AppOutcome outcome =
            session.controller_value_command(&reading, mmdm::param_text(params, "name"),
                                             mmdm::param_text(params, "frame"), the_model_this_call_names(params));
        return the_answer(session, "controller_value", outcome, read.surface, nullptr, nullptr, nullptr, nullptr,
                          &reading);
    }

    static OperatorResult run_new_project(AppSession &session, const ReadingContext &read, const Params &params) {
        return the_answer(session, "new_project", session.new_project(), read.surface);
    }

    static OperatorResult run_add_model(AppSession &session, const ReadingContext &read, const Params &params) {
        return the_answer(session, "add_model", session.add_model(mmdm::param_text(params, "path")), read.surface);
    }

    static OperatorResult run_move_model(AppSession &session, const ReadingContext &read, const Params &params) {
        const std::string early = refusal_move_model(read, params, read.surface);
        if (!early.empty())
            return the_refusal(early);
        int to = 0;
        (void)mmdm::param_integer(params, "move_model", "to", &to);
        return the_answer(session, "move_model", session.move_model(the_model_this_call_names(params, "identity"), to),
                          read.surface);
    }

    static OperatorResult run_open_motion(AppSession &session, const ReadingContext &read, const Params &params) {
        return the_answer(session, "open_motion", session.open_motion(mmdm::param_text(params, "path")), read.surface);
    }

    static OperatorResult run_open_camera(AppSession &session, const ReadingContext &read, const Params &params) {
        const std::string early = refusal_open_camera(read, params, read.surface);
        if (!early.empty())
            return the_refusal(early);
        return the_answer(session, "open_camera", session.open_camera(mmdm::param_text(params, "path")), read.surface);
    }

    static OperatorResult run_open_project(AppSession &session, const ReadingContext &read, const Params &params) {
        return the_answer(session, "open_project", session.open_project(mmdm::param_text(params, "path")),
                          read.surface);
    }

    static OperatorResult run_save_project(AppSession &session, const ReadingContext &read, const Params &params) {
        return the_answer(session, "save_project", session.save_project(mmdm::param_text(params, "path")),
                          read.surface);
    }

    static OperatorResult run_export_baked_vmd(AppSession &session, const ReadingContext &read, const Params &params) {
        return the_answer(session, "export_baked_vmd",
                          session.export_baked_vmd(the_model_this_call_names(params), mmdm::param_text(params, "path")),
                          read.surface);
    }

    static OperatorResult run_export_camera(AppSession &session, const ReadingContext &read, const Params &params) {
        const std::string early = refusal_export_camera(read, params, read.surface);
        if (!early.empty())
            return the_refusal(early);
        return the_answer(session, "export_camera", session.export_camera(mmdm::param_text(params, "path")),
                          read.surface);
    }

    static OperatorResult run_dump_bones(AppSession &session, const ReadingContext &read, const Params &params) {
        const std::string early = refusal_dump_bones(read, params, read.surface);
        if (!early.empty())
            return the_refusal(early);
        return the_answer(
            session, "dump_bones",
            session.dump_bones(mmdm::param_text(params, "output"), std::string(), mmdm::param_text(params, "model")),
            read.surface);
    }

    static OperatorResult run_set_frame(AppSession &session, const ReadingContext &read, const Params &params) {
        const std::string early = refusal_set_frame(read, params, read.surface);
        if (!early.empty())
            return the_refusal(early);
        int frame = 0;
        (void)mmdm::param_integer(params, "set_frame", "frame", &frame);
        return the_answer(session, "set_frame", session.set_frame(frame), read.surface);
    }

    static OperatorResult run_select_bone(AppSession &session, const ReadingContext &read, const Params &params) {
        const std::string early = refusal_select_bone(read, params, read.surface);
        if (!early.empty())
            return the_refusal(early);
        int index = 0;
        (void)mmdm::param_integer(params, "select_bone", "index", &index);
        return the_answer(session, "select_bone",
                          session.select_bone(*read.gesture, index, SelectMode::Replace, std::string(),
                                              the_model_this_call_names(params)),
                          read.surface);
    }

    static OperatorResult run_pick(AppSession &session, const ReadingContext &read, const Params &params) {
        const std::string early = refusal_pick(read, params, read.surface);
        if (!early.empty())
            return the_refusal(early);
        return the_answer(
            session, "pick",
            session.pick(*read.gesture, pick_pixel_of(params, "x"), pick_pixel_of(params, "y"), read.viewport),
            read.surface);
    }

    static OperatorResult run_select_model(AppSession &session, const ReadingContext &read, const Params &params) {
        return the_answer(session, "select_model", session.select_model(read.active_model), read.surface);
    }

    static OperatorResult run_edit_pose(AppSession &session, const ReadingContext &read, const Params &params) {
        const std::string early = refusal_edit_pose(read, params, read.surface);
        if (!early.empty())
            return the_refusal(early);
        double value = 0.0;
        (void)mmdm::param_number(params, "edit_pose", "value", &value);
        if (mmdm::param_text(params, "phase") == "preview") {
            return the_answer(session, "edit_pose",
                              preview_pose_component(session, read.verdict, mmdm::param_text(params, "component"),
                                                     value, std::string()),
                              read.surface);
        }
        return the_answer(session, "edit_pose",
                          edit_pose(session, read.verdict, *read.gesture, mmdm::param_text(params, "component"), value,
                                    std::string()),
                          read.surface);
    }

    static OperatorResult run_edit_morph(AppSession &session, const ReadingContext &read, const Params &params) {
        const std::string early = refusal_edit_morph(read, params, read.surface);
        if (!early.empty())
            return the_refusal(early);
        double weight = 0.0;
        (void)mmdm::param_number(params, "edit_morph", "weight", &weight);
        const MorphPhase phase =
            mmdm::param_text(params, "phase") == "commit" ? MorphPhase::Commit : MorphPhase::Preview;
        return the_answer(session, "edit_morph",
                          session.hold_morph_weight(mmdm::param_text(params, "morph"), weight, phase,
                                                    the_model_this_call_names(params)),
                          read.surface);
    }

    static OperatorResult run_edit_camera(AppSession &session, const ReadingContext &read, const Params &params) {
        const std::string early = refusal_edit_camera(read, params, read.surface);
        if (!early.empty())
            return the_refusal(early);
        double value = 0.0;
        (void)mmdm::param_number(params, "edit_camera", "value", &value);
        if (mmdm::param_text(params, "phase") == "preview") {
            return the_answer(session, "edit_camera",
                              preview_camera_component(session, read.verdict, mmdm::param_text(params, "component"),
                                                       value, std::string()),
                              read.surface);
        }
        return the_answer(
            session, "edit_camera",
            edit_camera(session, read.verdict, mmdm::param_text(params, "component"), value, std::string()),
            read.surface);
    }

    static OperatorResult run_keypose(AppSession &session, const ReadingContext &read, const Params &params) {
        const std::string early = refusal_keypose(read, params, read.surface);
        if (!early.empty())
            return the_refusal(early);
        int frame = 0;
        (void)mmdm::param_integer(params, "keypose", "frame", &frame);
        const std::string bone = mmdm::param_text(params, "bone");
        return the_answer(session, "keypose",
                          session.keypose(*read.gesture, bone == "None" ? std::string() : bone, frame), read.surface);
    }

    static OperatorResult run_camera_set_key(AppSession &session, const ReadingContext &read, const Params &params) {
        const std::string early = refusal_camera_set_key(read, params, read.surface);
        if (!early.empty())
            return the_refusal(early);
        CameraKeyWriteRequest request;
        (void)parse_camera_key_write(params, &request);
        return the_answer(session, "camera_set_key",
                          camera_set_key(session, read.verdict, request.frame, request.look_at, request.angle,
                                         request.distance, request.fov_degrees, request.perspective, std::string()),
                          read.surface);
    }

    static OperatorResult run_set_key_curve(AppSession &session, const ReadingContext &read, const Params &params) {
        const std::string early = refusal_set_key_curve(read, params, read.surface);
        if (!early.empty())
            return the_refusal(early);
        CurveWriteRequest request;
        (void)parse_curve_write(params, &request);
        return the_answer(session, "set_key_curve",
                          session.set_key_curve(request.bone, request.frame, request.channel, request.curve,
                                                the_model_this_call_names(params)),
                          read.surface);
    }

    static OperatorResult run_set_controller_value(AppSession &session, const ReadingContext &read,
                                                   const Params &params) {
        const std::string early = refusal_set_controller_value(read, params, read.surface);
        if (!early.empty())
            return the_refusal(early);
        ControllerWriteRequest request;
        (void)parse_controller_write(params, &request);
        return the_answer(session, "set_controller_value",
                          session.set_controller_value(request.name, request.frame, request.has_position,
                                                       request.position, request.has_rotation, request.rotation,
                                                       the_model_this_call_names(params)),
                          read.surface);
    }

    //   推检查点：编辑史的三条写者之一。它读这一份编辑数据与它自己那一条史（游标站着的那一格），不读视图、
    //   不碰画面；身份没动时它什么都不压，并把这件事说在答案里。
    static OperatorResult run_push_checkpoint(AppSession &session, const ReadingContext &read, const Params &params) {
        const CheckpointOutcome step = session.push_the_checkpoint(mmdm::param_text(params, "label"));
        OperatorResult result;
        result.ok = true;
        //  它不说一句判词：这一条是作用域收尾时自动走的一步，会话上那句"上一次说了什么"不该被它盖掉。
        result.data_json = std::string("{\"surface\":") + json::quote(read.surface) +
                           ",\"checkpoint\":" + (step.pushed ? "true" : "false") +
                           ",\"label\":" + json::quote(step.label) + ",\"deltas\":" + std::to_string(step.deltas) +
                           ",\"undo_depth\":" + std::to_string(step.depth_after) +
                           ",\"undo_cursor\":" + std::to_string(step.cursor_after) + "}";
        return result;
    }

    static OperatorResult run_undo(AppSession &session, const ReadingContext &read, const Params &params) {
        return the_answer(session, "undo", session.undo(*read.gesture), read.surface);
    }

    static OperatorResult run_redo(AppSession &session, const ReadingContext &read, const Params &params) {
        return the_answer(session, "redo", session.redo(*read.gesture), read.surface);
    }

    static OperatorResult run_set_preview(AppSession &session, const ReadingContext &read, const Params &params) {
        return the_answer(session, "set_preview", session.set_preview(mmdm::param_text(params, "name")), read.surface);
    }

    static OperatorResult run_set_render_device(AppSession &session, const ReadingContext &read, const Params &params) {
        return the_answer(session, "set_render_device", session.set_render_device(mmdm::param_text(params, "device")),
                          read.surface);
    }

    static OperatorResult run_reset_physics(AppSession &session, const ReadingContext &read, const Params &params) {
        return the_answer(session, "reset_physics", session.reset_physics(), read.surface);
    }

    static OperatorResult run_switch_physics(AppSession &session, const ReadingContext &read, const Params &params) {
        const std::string early = refusal_switch_physics(read, params, read.surface);
        if (!early.empty())
            return the_refusal(early);
        mmdm::Switch value = mmdm::Switch::Off;
        (void)mmdm::parse_switch(mmdm::param_text(params, "on"), &value);
        return the_answer(session, "switch_physics", session.switch_physics(value == mmdm::Switch::On), read.surface);
    }

    //  播放这一格是视图的一格，所以开播 / 停播是会话的算子：菜单行、P 键、时间视图那个按钮、控制口与命令行
    //  读到的是同一格。拍子不在这里走 —— 钟是宿主的事实，走一拍由窗口那一侧问。
    static OperatorResult run_play_pause(AppSession &session, const ReadingContext &read, const Params &params) {
        const std::string early = refusal_play_pause(read, params, read.surface);
        if (!early.empty())
            return the_refusal(early);
        const bool was = session.playing();
        session.note_the_playback(!was);
        const bool now = session.playing();
        const int frame = the_state(session).frame;
        OperatorResult result;
        result.ok = true;
        result.log.assign(1, log_line(LogLevel::Ok, std::string("play_pause: the playback ") +
                                                        (now ? "runs" : "is stopped") + " (it was " +
                                                        (was ? "running" : "stopped") +
                                                        "; the cursor stands on frame " + std::to_string(frame) + ")"));
        result.data_json = std::string("{\"surface\":") + json::quote(read.surface) +
                           ",\"playing\":" + (now ? "true" : "false") + ",\"was_playing\":" + (was ? "true" : "false") +
                           ",\"frame\":" + json::integer(frame) + "}";
        session.note_what_this_call_did("play_pause", result);
        return result;
    }

    static OperatorResult run_cancel_export(AppSession &session, const ReadingContext &read, const Params &params) {
        return the_answer(session, "cancel_export", session.cancel_export(), read.surface);
    }

    static OperatorResult run_discard_candidate_pose(AppSession &session, const ReadingContext &read,
                                                     const Params &params) {
        return the_answer(session, "discard_candidate_pose", session.discard_candidate_pose(*read.gesture),
                          read.surface);
    }

    static OperatorResult run_move_view(AppSession &session, const ReadingContext &read, const Params &params) {
        const std::string early = refusal_move_view(read, params, read.surface);
        if (!early.empty())
            return the_refusal(early);
        EditorCameraGesture gesture = EditorCameraGesture::Orbit;
        (void)editor_camera_gesture_from(mmdm::param_text(params, "gesture"), &gesture);
        double dx = 0.0;
        double dy = 0.0;
        int steps = 0;
        (void)mmdm::param_number(params, "move_view", "dx", &dx);
        (void)mmdm::param_number(params, "move_view", "dy", &dy);
        (void)mmdm::param_integer(params, "move_view", "steps", &steps);
        return the_answer(
            session, "move_view",
            session.move_view(gesture, static_cast<float>(dx), static_cast<float>(dy), steps, read.viewport),
            read.surface);
    }

    static OperatorResult run_attach_view(AppSession &session, const ReadingContext &read, const Params &params) {
        const std::string early = refusal_attach_view(read, params, read.surface);
        if (!early.empty())
            return the_refusal(early);
        const std::string text = mmdm::param_text(params, "attached");
        const bool named = mmdm::param_named(params, "attached");
        mmdm::Switch value = mmdm::Switch::Off;
        if (!text.empty())
            (void)mmdm::parse_switch(text, &value);
        return the_answer(session, "attach_view", session.attach_view(value == mmdm::Switch::On, named), read.surface);
    }

    static OperatorResult run_switch_panel(AppSession &session, const ReadingContext &read, const Params &params) {
        const std::string early = refusal_switch_panel(read, params, read.surface);
        if (!early.empty())
            return the_refusal(early);
        AppPanel panel = AppPanel::Viewport;
        (void)app_panel_from_name(mmdm::param_text(params, "panel"), &panel);
        mmdm::Switch value = mmdm::Switch::Off;
        (void)mmdm::parse_switch(mmdm::param_text(params, "on"), &value);
        return the_answer(session, "switch_panel", session.switch_panel(panel, value == mmdm::Switch::On),
                          read.surface);
    }

    static OperatorResult run_build_ik_graph(AppSession &session, const ReadingContext &read, const Params &params) {
        const std::string early = refusal_build_ik_graph(read, params, read.surface);
        if (!early.empty())
            return the_refusal(early);
        mmdm::Switch value = mmdm::Switch::Off;
        const std::string text = mmdm::param_text(params, "force");
        if (!text.empty())
            (void)mmdm::parse_switch(text, &value);
        return the_answer(session, "build_ik_graph",
                          session.build_ik_graph(value == mmdm::Switch::On, the_model_this_call_names(params)),
                          read.surface);
    }

    static OperatorResult run_build_controllers(AppSession &session, const ReadingContext &read, const Params &params) {
        const std::string early = refusal_build_controllers(read, params, read.surface);
        if (!early.empty())
            return the_refusal(early);
        mmdm::Switch value = mmdm::Switch::Off;
        const std::string text = mmdm::param_text(params, "force");
        if (!text.empty())
            (void)mmdm::parse_switch(text, &value);
        const ModelAddress address = the_model_this_call_names(params);
        const AppOutcome outcome = session.build_controllers(value == mmdm::Switch::On, address);
        std::size_t named = 0;
        const AppIkGraph reading = session.model_index_of(address, &named) ? session.ik_graph(named) : AppIkGraph{};
        return the_answer(session, "build_controllers", outcome, read.surface, nullptr, nullptr, nullptr, &reading);
    }

    static OperatorResult run_collapse_controllers(AppSession &session, const ReadingContext &read,
                                                   const Params &params) {
        const ModelAddress address = the_model_this_call_names(params);
        const AppOutcome outcome = session.collapse_controllers(address);
        std::size_t named = 0;
        const AppIkGraph reading = session.model_index_of(address, &named) ? session.ik_graph(named) : AppIkGraph{};
        return the_answer(session, "collapse_controllers", outcome, read.surface, nullptr, nullptr, nullptr, &reading);
    }

    static OperatorResult run_render_display(AppSession &session, const ReadingContext &read, const Params &params) {
        const std::string early = refusal_render_display(read, params, read.surface);
        if (!early.empty())
            return the_refusal(early);
        cpu_render::DisplayOptions wanted = session.display_options();
        bool overlay = session.overlay();
        mmdm::Switch value = mmdm::Switch::On;
        if (a_named_switch(params, "gizmo", &value))
            wanted.gizmo = value == mmdm::Switch::On;
        if (a_named_switch(params, "grid", &value))
            wanted.grid = value == mmdm::Switch::On;
        if (a_named_switch(params, "axes", &value))
            wanted.axes = value == mmdm::Switch::On;
        if (a_named_switch(params, "overlay", &value))
            overlay = value == mmdm::Switch::On;
        return the_answer(session, "render_display", session.render_display(wanted, overlay), read.surface);
    }

    static OperatorResult run_select_row(AppSession &session, const ReadingContext &read, const Params &params) {
        const std::string early = refusal_select_row(read, params, read.surface);
        if (!early.empty())
            return the_refusal(early);
        SelectMode mode = SelectMode::Replace;
        const std::string mode_text = mmdm::param_text(params, "mode");
        if (!mode_text.empty())
            (void)parse_select_mode(mode_text, &mode);
        return the_answer(session, "select_row",
                          session.select_row(*read.gesture, mmdm::param_text(params, "row"), mode), read.surface);
    }

    static OperatorResult run_delete_model(AppSession &session, const ReadingContext &read, const Params &params) {
        const std::string early = refusal_delete_model(read, params, read.surface);
        if (!early.empty())
            return the_refusal(early);
        return the_answer(session, "delete_model", session.delete_model(the_model_this_call_names(params)),
                          read.surface);
    }

    static OperatorResult run_select_key(AppSession &session, const ReadingContext &read, const Params &params) {
        const std::string early = refusal_select_key(read, params, read.surface);
        if (!early.empty())
            return the_refusal(early);
        int frame = 0;
        (void)mmdm::param_integer(params, "select_key", "frame", &frame);
        return the_answer(session, "select_key", session.select_key(mmdm::param_text(params, "row"), frame),
                          read.surface);
    }

    static OperatorResult run_delete_key(AppSession &session, const ReadingContext &read, const Params &params) {
        return the_answer(session, "delete_key", delete_key(session, read.verdict, std::string()), read.surface);
    }

    static OperatorResult run_step_frame(AppSession &session, const ReadingContext &read, const Params &params) {
        const std::string early = refusal_step_frame(read, params, read.surface);
        if (!early.empty())
            return the_refusal(early);
        int frames = 0;
        (void)mmdm::param_integer(params, "step_frame", "frames", &frames);
        return the_answer(session, "step_frame", session.step_frame(frames), read.surface);
    }
};

const SessionDeclImpl kStateRow{run_state, nothing_to_refuse};
const SessionDeclImpl kLogRow{run_log, nothing_to_refuse};
const SessionDeclImpl kEvidenceRow{SessionRows::run_evidence, nothing_to_refuse};
const SessionDeclImpl kAppearanceRow{SessionRows::run_appearance, nothing_to_refuse};
const SessionDeclImpl kModelUsageRow{run_model_usage, nothing_to_refuse};
const SessionDeclImpl kDigestRow{SessionRows::run_digest, nothing_to_refuse};
const SessionDeclImpl kNewProjectRow{SessionRows::run_new_project, nothing_to_refuse};
const SessionDeclImpl kAddModelRow{SessionRows::run_add_model, nothing_to_refuse};
const SessionDeclImpl kMoveModelRow{SessionRows::run_move_model, refusal_move_model};
const SessionDeclImpl kOpenMotionRow{SessionRows::run_open_motion, nothing_to_refuse};
const SessionDeclImpl kOpenCameraRow{SessionRows::run_open_camera, refusal_open_camera};
const SessionDeclImpl kOpenProjectRow{SessionRows::run_open_project, nothing_to_refuse};
const SessionDeclImpl kSaveProjectRow{SessionRows::run_save_project, nothing_to_refuse};
const SessionDeclImpl kExportBakedVmdRow{SessionRows::run_export_baked_vmd, nothing_to_refuse};
const SessionDeclImpl kExportCameraRow{SessionRows::run_export_camera, refusal_export_camera};
const SessionDeclImpl kDumpBonesRow{SessionRows::run_dump_bones, refusal_dump_bones};
const SessionDeclImpl kSetFrameRow{SessionRows::run_set_frame, refusal_set_frame};
const SessionDeclImpl kSelectBoneRow{SessionRows::run_select_bone, refusal_select_bone};
const SessionDeclImpl kPickRow{SessionRows::run_pick, refusal_pick};
const SessionDeclImpl kSelectModelRow{SessionRows::run_select_model, nothing_to_refuse};
const SessionDeclImpl kDeleteModelRow{SessionRows::run_delete_model, refusal_delete_model};
const SessionDeclImpl kEditPoseRow{SessionRows::run_edit_pose, refusal_edit_pose};
const SessionDeclImpl kEditMorphRow{SessionRows::run_edit_morph, refusal_edit_morph};
const SessionDeclImpl kEditCameraRow{SessionRows::run_edit_camera, refusal_edit_camera};
const SessionDeclImpl kKeyposeRow{SessionRows::run_keypose, refusal_keypose};
const SessionDeclImpl kCameraSetKeyRow{SessionRows::run_camera_set_key, refusal_camera_set_key};
const SessionDeclImpl kSetControllerValueRow{SessionRows::run_set_controller_value, refusal_set_controller_value};
const SessionDeclImpl kSetKeyCurveRow{SessionRows::run_set_key_curve, refusal_set_key_curve};
const SessionDeclImpl kPushCheckpointRow{SessionRows::run_push_checkpoint, nothing_to_refuse};
const SessionDeclImpl kUndoRow{SessionRows::run_undo, nothing_to_refuse};
const SessionDeclImpl kRedoRow{SessionRows::run_redo, nothing_to_refuse};
const SessionDeclImpl kSetPreviewRow{SessionRows::run_set_preview, nothing_to_refuse};
const SessionDeclImpl kSetRenderDeviceRow{SessionRows::run_set_render_device, nothing_to_refuse};
const SessionDeclImpl kResetPhysicsRow{SessionRows::run_reset_physics, nothing_to_refuse};
const SessionDeclImpl kSwitchPhysicsRow{SessionRows::run_switch_physics, refusal_switch_physics};
const SessionDeclImpl kMoveViewRow{SessionRows::run_move_view, refusal_move_view};
const SessionDeclImpl kAttachViewRow{SessionRows::run_attach_view, refusal_attach_view};
const SessionDeclImpl kSwitchPanelRow{SessionRows::run_switch_panel, refusal_switch_panel};
const SessionDeclImpl kRenderDisplayRow{SessionRows::run_render_display, refusal_render_display};
const SessionDeclImpl kSelectRowRow{SessionRows::run_select_row, refusal_select_row};
const SessionDeclImpl kIkGraphRow{SessionRows::run_ik_graph, nothing_to_refuse};
const SessionDeclImpl kControllerValueRow{SessionRows::run_controller_value, refusal_controller_value};
const SessionDeclImpl kBuildIkGraphRow{SessionRows::run_build_ik_graph, refusal_build_ik_graph};
const SessionDeclImpl kBuildControllersRow{SessionRows::run_build_controllers, refusal_build_controllers};
const SessionDeclImpl kCollapseControllersRow{SessionRows::run_collapse_controllers, nothing_to_refuse};
const SessionDeclImpl kSelectKeyRow{SessionRows::run_select_key, refusal_select_key};
const SessionDeclImpl kDeleteKeyRow{SessionRows::run_delete_key, nothing_to_refuse};
const SessionDeclImpl kStepFrameRow{SessionRows::run_step_frame, refusal_step_frame};
const SessionDeclImpl kPlayPauseRow{SessionRows::run_play_pause, refusal_play_pause};
const SessionDeclImpl kCancelExportRow{SessionRows::run_cancel_export, nothing_to_refuse};
const SessionDeclImpl kDiscardCandidatePoseRow{SessionRows::run_discard_candidate_pose, nothing_to_refuse};

}
}
