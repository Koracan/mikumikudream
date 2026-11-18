#include "gui/interface_properties.h"

#include "gui/interface_support.h"
#include "gui/language.h"
#include "gui/properties_panel.h"
#include "gui/window.h"

#include "core/gesture_override.h"
#include "core/log_line.h"
#include "core/math.h"
#include "io/json_writer.h"
#include "io/text_spelling.h"
#include "operators/gizmo_machine_detail.h"
#include "operators/values.h"
#include "session/selection.h"
#include "session/view_write.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <string>
#include <utility>

namespace mmdm {
namespace gui {
namespace {

using operators::add_operator;
using operators::Answer;
using operators::AnswerData;
using operators::AnswerWith;
using operators::DataType;
using operators::Params;

double a_number_of(const std::string &text, double fallback) {
    if (text.empty())
        return fallback;
    return std::strtod(text.c_str(), nullptr);
}

bool a_component_of_the_pose(const std::string &component, int *axis, bool *rotation) {
    static const std::pair<const char *, int> kTheCells[] = {
        {"px", 0}, {"py", 1}, {"pz", 2}, {"rx", 0}, {"ry", 1}, {"rz", 2}, {"rw", 3},
    };
    for (const auto &one : kTheCells) {
        if (component != one.first)
            continue;
        *axis = one.second;
        *rotation = one.first[0] == 'r';
        return true;
    }
    return false;
}

double the_size_of(const Quat &q) {
    return std::sqrt(static_cast<double>(q.x) * q.x + static_cast<double>(q.y) * q.y + static_cast<double>(q.z) * q.z +
                     static_cast<double>(q.w) * q.w);
}

//   Below this the four rotation cells are no rotation at all, and normalizing them would divide by nothing.
constexpr double kTheShortestRotation = 1.0e-6;

//   What the panel's number holds: the rotation the candidate carries (the fixed axis projected) and the projection
//   that made it.
struct ThePoseHeld {
    Quat rotation;
    session::FixedAxisProjection projection;
};

//   One number of the cells as the hand left it. An empty cell reads as zero, which is the number four cells of a
//   rotation mean once one of them has been cleared.
double the_cell_number(const PropertiesPanel &panel, const char *component) {
    return a_number_of(panel.field_text(component), 0.0);
}

//   The candidate this field holds: the numbers the cells stand on, which is what the hand sees and what the keys will
//   carry. Every press of the keyboard holds it and none writes a key, so a preview has no delta and no step; the Return
//   (keypose) is what writes the keys, and the confirm is the one moment four cells have to be one rotation. It is the
//   fixed axis that is projected on every press and not only on the confirm: dropping the swing changes the rotation the
//   picture shows, while a quaternion and its unit spelling are the one rotation and can wait for the confirm.
std::string the_pose_candidate_held(const PropertiesPanel &panel, const EditData &edit, const session::View &view,
                                    const std::string &component, bool confirming, session::View *out,
                                    ThePoseHeld *pose) {
    const ModelAsset *asset = operators::gizmo_detail::the_standing_asset(edit, view);
    const BoneIndex bone = view.selection().main_bone();
    if (asset == nullptr || bone < 0 || static_cast<std::size_t>(bone) >= asset->skeleton.bones.size())
        return "no bone is selected, so there is no pose field to hold";
    const FrameIndex frame = operators::the_frame_this_session_stands_on(edit, view);
    int axis = 0;
    bool rotation = false;
    if (!a_component_of_the_pose(component, &axis, &rotation))
        return "'" + component + "' is not one of the seven pose cells";
    const Quat the_rotation_cells{
        static_cast<float>(the_cell_number(panel, "rx")), static_cast<float>(the_cell_number(panel, "ry")),
        static_cast<float>(the_cell_number(panel, "rz")), static_cast<float>(the_cell_number(panel, "rw"))};
    GestureOverrideBone entry;
    entry.bone = bone;
    if (rotation) {
        const Quat turn = the_rotation_cells;
        pose->projection =
            session::project_onto_the_fixed_axis(asset->skeleton.bones[static_cast<std::size_t>(bone)], turn);
        if (pose->projection.applied) {
            //   A bone that wrote down a fixed axis turns around no other one, so the projection is what its four cells
            //   mean: it is the candidate while they are being typed as well, because the swing it drops is a rotation
            //   the hand would otherwise see and then lose. It makes the quaternion unit itself, so the confirm does not
            //   normalize a second time and the two corrections cannot fight.
            entry.rotation = pose->projection.rotation;
        } else if (!confirming) {
            //   Typing holds the number as it stands: a quaternion and its unit spelling are the same rotation, so the
            //   picture is the one the confirm lands, and the cells stay as editable as they were typed.
            entry.rotation = turn;
        } else if (the_size_of(turn) < kTheShortestRotation) {
            return "the four rotation cells hold the zero quaternion, which is no rotation at all";
        } else {
            entry.rotation = quat_normalize(turn);
        }
        entry.has_rotation = true;
    } else {
        entry.has_translation = true;
        entry.translation =
            Vec3{static_cast<float>(the_cell_number(panel, "px")), static_cast<float>(the_cell_number(panel, "py")),
                 static_cast<float>(the_cell_number(panel, "pz"))};
    }
    pose->rotation = entry.has_rotation ? entry.rotation : the_rotation_cells;
    GestureOverride candidate = view.candidate();
    if (!candidate.belongs_to(view.selection().model_identity))
        candidate = GestureOverride{};
    candidate = candidate.placed_on(frame, view.selection().model_identity);
    candidate.put(entry);
    *out = session::write_the_candidate(view, candidate);
    return std::string();
}

//   Whether the projection left nothing of the typed rotation: the 180-degree branch, where the scalar and the
//   component along the axis are both zero and no twist about that axis exists.
bool the_projection_kept_nothing(const session::FixedAxisProjection &projection) {
    return projection.kept_degrees == 0.0 && projection.dropped_degrees >= 180.0;
}

//   The cells that say what the fixed-axis projection did: whether it happened, the axis it happened about, and how
//   many degrees the key kept and how many it dropped. A number outside the rotation cells reports the zeros.
std::string the_projection_cells(const ThePoseHeld &pose) {
    const session::FixedAxisProjection &projection = pose.projection;
    return std::string(",\"projection\":") + (projection.applied ? "true" : "false") + ",\"fixed_axis\":[" +
           json::number(projection.axis.x) + "," + json::number(projection.axis.y) + "," +
           json::number(projection.axis.z) + "],\"kept_degrees\":" + json::number(projection.kept_degrees) +
           ",\"dropped_degrees\":" + json::number(projection.dropped_degrees);
}

std::string the_rotation_cells(const Quat &rotation) {
    return std::string(",\"rotation\":[") + json::number(rotation.x) + "," + json::number(rotation.y) + "," +
           json::number(rotation.z) + "," + json::number(rotation.w) + "]";
}

//   The one log line a projection earns. The 180-degree branch kept nothing about that axis, and this line says so
//   instead of leaving a reader with a zero in a cell.
std::string the_projection_line(BoneIndex bone, const session::FixedAxisProjection &projection) {
    return "properties_field: bone #" + std::to_string(bone) + " turns only around its fixed axis (" +
           io::vec3_text(projection.axis) + "): the typed rotation was projected onto it, " +
           io::number_text(projection.kept_degrees) + " deg kept and " + io::number_text(projection.dropped_degrees) +
           " deg of swing dropped" +
           (the_projection_kept_nothing(projection)
                ? "; that rotation was 180 degrees off the axis, so the candidate holds no rotation about it"
                : "");
}

//   The cells a pose confirm writes back: a rotation is one number in four cells, and making it unit (or projecting it
//   onto the fixed axis) moves all four, so the whole quaternion is shown and not only the cell that was typed. A
//   translation cell is its own number and shows the one it landed.
void show_the_confirmed_pose(PropertiesPanel &panel, const std::string &component, const ThePoseHeld &pose,
                             double typed) {
    if (component.empty() || component[0] != 'r') {
        panel.show_the_confirmed(component, typed);
        return;
    }
    panel.show_the_confirmed("rx", pose.rotation.x);
    panel.show_the_confirmed("ry", pose.rotation.y);
    panel.show_the_confirmed("rz", pose.rotation.z);
    panel.show_the_confirmed("rw", pose.rotation.w);
}

}

void register_the_properties_calls() {
    add_operator(a_call_with_data(
        "properties_field",
        "drive one field of the properties panel through one phase of editing and answer what it holds. Every phase but"
        " typing and cancel holds the cell's number as the gesture candidate: the Enter a cell takes, or the keyboard"
        " leaving it, confirms what was typed and writes no key, and one Return (keypose) is what writes the keys of"
        " every selected row",
        {
            {"component", true,
             "which field of the panel to drive: one of the seven pose components, morph for the"
             " weight of the morph the session has selected, or one of the scene camera's numbers"
             " (the values cell lists them)",
             "px,py,pz,rx,ry,rz,rw,morph,camera_look_at_x,camera_look_at_y,camera_look_at_z,"
             "camera_angle_x,camera_angle_y,camera_angle_z,camera_distance,camera_fov,"
             "camera_perspective",
             operators::ParamType::Text},
            {"phase", true, "which part of editing this is (the values cell lists the six)",
             "typing,step,commit,blur,cancel,toggle", operators::ParamType::Text},
            {"text", false,
             "what the field holds after this typing (the typing phase: empty is a field whose text"
             " was selected and deleted), or how many notches one press of a step key means (the step"
             " phase)",
             "", operators::ParamType::Text},
        },
        AnswerData{
            "the field this call drove, the part of editing it was in, and what the field holds",
            {{"component", DataType::Text},
             {"phase", DataType::Text},
             {"text", DataType::Text, true, {}, "the text the field holds, said by the typing phase"},
             {"value", DataType::Text, true, {}, "the number the field holds once it was written"},
             {"frame", DataType::Integer, true},
             {"rotation",
              DataType::List,
              true,
              {},
              "the rotation the candidate holds as x, y, z, w: the typed numbers while they are being typed, and"
              " the one rotation they are once they are confirmed"},
             {"projection",
              DataType::Boolean,
              true,
              {},
              "whether a fixed-axis bone turned the rotation onto its own axis"},
             {"fixed_axis", DataType::List, true, {}, "the axis of that bone, as x, y, z"},
             {"kept_degrees", DataType::Number, true, {}, "how much of the typed rotation the axis kept"},
             {"dropped_degrees", DataType::Number, true, {}, "how much of it went off the axis"},
             {"held", DataType::Boolean, true, {}, "whether this call held the number as the gesture candidate"}}},
        [](const Params &params, const EditData &edit, const session::View &view, const session::EditStack &) {
            AnswerWith<EditData, session::View> answer;
            answer.edit() = edit;
            answer.view() = view;
            answer.reading.shape = operators::AnswerShape::Text;
            MainWindow *window = the_window_of_this_run();
            PropertiesPanel *panel = window != nullptr ? window->properties() : nullptr;
            const std::string component = operators::param_text(params, "component");
            const std::string phase = operators::param_text(params, "phase");
            bool known = false;
            for (const std::string &one : PropertiesPanel::the_components()) {
                if (one == component)
                    known = true;
            }
            if (!known) {
                answer.refuse("properties_field: refusing: '" + component +
                              "' is not a field of the"
                              " panel; nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            static const char *const kThePhases[] = {"typing", "step", "commit", "blur", "cancel", "toggle"};
            bool a_phase = false;
            for (const char *one : kThePhases) {
                if (phase == one)
                    a_phase = true;
            }
            if (!a_phase) {
                answer.refuse("properties_field: refusing: '" + phase +
                              "' is not a part of editing"
                              " (typing, step, commit, blur, cancel,"
                              " toggle); nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            if (panel == nullptr) {
                answer.refuse("properties_field: this run has no properties panel; nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            const std::string text = operators::param_text(params, "text");
            //   A caller may name the words it is typing; the window's own preview names none, so the cell keeps what
            //   the hand put there instead of a number formatted back into it.
            const bool text_was_named = params.find("text") != params.end();
            //   Typing holds the number as it stands, so the picture follows the hand on every press: this call writes no
            //   key, no delta and no step, and the number it holds is closed by the confirm.
            if (phase == "typing") {
                if (text_was_named)
                    panel->type_into(component, text);
                ThePoseHeld pose;
                session::View held;
                const std::string problem = the_pose_candidate_held(*panel, edit, view, component, false, &held, &pose);
                if (!problem.empty()) {
                    answer.refuse("properties_field: refusing: " + problem + "; nothing was held");
                    answer.reading.text = answer.refusal;
                    return answer;
                }
                answer.view() = std::move(held);
                answer.reading.text = std::string("{\"component\":") + a_quoted(component) +
                                      ",\"phase\":\"typing\",\"text\":" + a_quoted(panel->field_text(component)) +
                                      the_rotation_cells(pose.rotation) + the_projection_cells(pose) +
                                      ",\"held\":true}";
                return answer;
            }
            if (phase == "cancel") {
                answer.view() = session::write_the_candidate(view, GestureOverride());
                answer.reading.text = std::string("{\"component\":") + a_quoted(component) + ",\"phase\":\"cancel\"}";
                return answer;
            }
            //   A step is the arrow at one end of a cell and one notch of a drag: the text says how many notches to
            //   add, the panel adds them to the number the cell holds, and the number it landed on is held below
            //   exactly like a typed one. Nothing is added twice: the panel is the one place a notch is counted. This
            //   call holds the seven pose cells and no others, so a weight or a framing number is refused here before
            //   the cell is moved: those two are held by the doors of their own.
            if (phase == "step") {
                int axis = 0;
                bool rotation = false;
                if (!a_component_of_the_pose(component, &axis, &rotation)) {
                    answer.refuse("properties_field: refusing: '" + component +
                                  "' is not one of the seven pose cells, so this call holds no step of it; nothing was"
                                  " done");
                    answer.reading.text = answer.refusal;
                    return answer;
                }
                if (!panel->step_the_cell(component, a_number_of(text, 0.0), nullptr)) {
                    answer.refuse("properties_field: refusing: the cell '" + component +
                                  "' holds no number a step could move; nothing was done");
                    answer.reading.text = answer.refusal;
                    return answer;
                }
            } else if (!text.empty() && phase != "commit" && phase != "blur") {
                panel->type_into(component, text);
            }
            //   The confirm is the one phase that closes the number: an Enter in the cell and the keyboard leaving it are
            //   the same confirm, and it holds the number as the rotation or the translation it landed. The Return that
            //   writes keys is keypose, which reads this candidate first.
            const std::string value_text = panel->field_text(component);
            const bool confirming = phase == "commit" || phase == "blur";
            ThePoseHeld pose;
            session::View held;
            const std::string problem =
                the_pose_candidate_held(*panel, edit, view, component, confirming, &held, &pose);
            if (!problem.empty()) {
                answer.refuse("properties_field: refusing: " + problem + "; nothing was held");
                answer.reading.text = answer.refusal;
                return answer;
            }
            answer.view() = std::move(held);
            if (confirming)
                show_the_confirmed_pose(*panel, component, pose, a_number_of(value_text, 0.0));
            answer.reading.text = std::string("{\"component\":") + a_quoted(component) +
                                  ",\"phase\":" + a_quoted(phase) + ",\"value\":" + a_quoted(value_text) +
                                  ",\"frame\":" + an_integer(operators::the_frame_this_session_stands_on(edit, view)) +
                                  the_rotation_cells(pose.rotation) + the_projection_cells(pose) + ",\"held\":true}";
            if (pose.projection.applied)
                answer.log.assign(1,
                                  log_line(the_projection_kept_nothing(pose.projection) ? LogLevel::Warn : LogLevel::Ok,
                                           the_projection_line(view.selection().main_bone(), pose.projection)));
            return answer;
        }));
}

}
}
