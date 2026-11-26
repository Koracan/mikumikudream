#include "gui/interface_properties.h"

#include "gui/interface_support.h"
#include "gui/language.h"
#include "gui/properties_panel.h"
#include "gui/window.h"

#include "core/gesture_override.h"
#include "core/math.h"
#include "core/text_builder.h"
#include "eval/motion_edit.h"
#include "operators/derived_store.h"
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
using operators::AnswerWith;
using operators::OperatorData;
using operators::Params;

double a_number_of(const std::string &text, double fallback) {
    if (text.empty())
        return fallback;
    return std::strtod(text.c_str(), nullptr);
}

double size_of(const Quat &q) {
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
double cell_number(const PropertiesPanel &panel, PoseComponent component) {
    return a_number_of(panel.field_text(pose_component_name(component)), 0.0);
}

//   The candidate this field holds: the numbers the cells stand on, which is what the hand sees and what the keys will
//   carry. Every press of the keyboard holds it and none writes a key, so a preview has no delta and no step; the Return
//   (keypose) is what writes the keys, and the confirm is the one moment four cells have to be one rotation. It is the
//   fixed axis that is projected on every press and not only on the confirm: dropping the swing changes the rotation the
//   picture shows, while a quaternion and its unit spelling are the one rotation and can wait for the confirm.
//   The rotation four cells carry, as the subject they are held on takes it. A bone that wrote down a fixed axis turns
//   around no other one, so the projection is what its cells mean - while they are being typed as well, because the swing
//   it drops is a rotation the hand would otherwise see and then lose; the projection makes the quaternion unit itself,
//   so the confirm cannot normalize a second time. A controller has no axis and takes the rotation whole. Typing otherwise
//   holds the number as it stands, and only the confirm makes it unit.
std::string rotation_of_the_cells(const Bone *subject, const Quat &cells, bool confirming, ThePoseHeld *pose,
                                  Quat *out) {
    if (subject != nullptr) {
        pose->projection = session::project_onto_fixed_axis(*subject, cells);
        if (pose->projection.applied) {
            *out = pose->projection.rotation;
            return std::string();
        }
    }
    if (!confirming) {
        *out = cells;
        return std::string();
    }
    if (size_of(cells) < kTheShortestRotation)
        return "the four rotation cells hold the zero quaternion, which is no rotation at all";
    *out = quat_normalize(cells);
    return std::string();
}

std::string pose_candidate_held(const PropertiesPanel &panel, const EditData &edit, const session::View &view,
                                PanelField field, bool confirming, session::View *out, ThePoseHeld *pose) {
    const ModelAsset *asset = operators::gizmo_detail::standing_asset(edit, view);
    const BoneIndex bone = view.selection().main_bone();
    const bool a_bone_stands =
        bone >= 0 && asset != nullptr && static_cast<std::size_t>(bone) < asset->skeleton.bones.size();
    const std::string controller = view.selection().controller;
    if (asset == nullptr)
        return "the model this session stands on names no file this session parsed, so there is no pose field to hold";
    if (!a_bone_stands && controller.empty())
        return "no bone and no controller is selected, so there is no pose field to hold";
    //   A controller is not a bone of the model: the plan is what says whether that name still stands, and its two halves
    //   are writable without asking any bone's bits.
    if (!a_bone_stands &&
        locate_controller(asset->skeleton, operators::planned_controllers_of(*asset), controller).kind !=
            ControllerKind::Controller)
        return TextBuilder()
            .literal("the selected controller '")
            .literal(controller)
            .literal("' is not one this model's own chains name any more, so there is no value to hold")
            .take();
    const FrameIndex frame = operators::frame_this_session_stands_on(edit, view);
    if (field.kind != PanelFieldKind::Pose)
        return TextBuilder()
            .literal("'")
            .literal(panel_field_name(field))
            .literal("' is not one of the seven pose cells")
            .take();
    const bool rotation = pose_component_is_a_rotation(field.pose);
    const Quat rotation_cells{static_cast<float>(cell_number(panel, PoseComponent::Rx)),
                              static_cast<float>(cell_number(panel, PoseComponent::Ry)),
                              static_cast<float>(cell_number(panel, PoseComponent::Rz)),
                              static_cast<float>(cell_number(panel, PoseComponent::Rw))};
    const Vec3 position_cells{static_cast<float>(cell_number(panel, PoseComponent::Px)),
                              static_cast<float>(cell_number(panel, PoseComponent::Py)),
                              static_cast<float>(cell_number(panel, PoseComponent::Pz))};
    Quat rotation_held = rotation_cells;
    if (rotation) {
        const Bone *subject = a_bone_stands ? &asset->skeleton.bones[static_cast<std::size_t>(bone)] : nullptr;
        const std::string problem = rotation_of_the_cells(subject, rotation_cells, confirming, pose, &rotation_held);
        if (!problem.empty())
            return problem;
    }
    pose->rotation = rotation_held;
    GestureOverride candidate = view.candidate();
    if (!candidate.belongs_to(view.selection().model_identity))
        candidate = GestureOverride{};
    candidate = candidate.placed_on(frame, view.selection().model_identity);
    if (!a_bone_stands) {
        GestureOverrideController entry;
        entry.name = controller;
        entry.has_rotation = rotation;
        entry.rotation = rotation_held;
        entry.has_position = !rotation;
        entry.position = position_cells;
        candidate.put_controller(entry);
    } else {
        GestureOverrideBone entry;
        entry.bone = bone;
        entry.has_rotation = rotation;
        entry.rotation = rotation_held;
        entry.has_translation = !rotation;
        entry.translation = position_cells;
        candidate.put(entry);
    }
    *out = session::write_candidate(view, candidate);
    return std::string();
}

//   The cells a pose confirm writes back: a rotation is one number in four cells, and making it unit (or projecting it
//   onto the fixed axis) moves all four, so the whole quaternion is shown and not only the cell that was typed. A
//   translation cell is its own number and shows the one it landed.
void show_confirmed_pose(PropertiesPanel &panel, PanelField field, const ThePoseHeld &pose, double typed) {
    if (field.kind != PanelFieldKind::Pose || !pose_component_is_a_rotation(field.pose)) {
        panel.show_confirmed(panel_field_name(field), typed);
        return;
    }
    panel.show_confirmed(pose_component_name(PoseComponent::Rx), pose.rotation.x);
    panel.show_confirmed(pose_component_name(PoseComponent::Ry), pose.rotation.y);
    panel.show_confirmed(pose_component_name(PoseComponent::Rz), pose.rotation.z);
    panel.show_confirmed(pose_component_name(PoseComponent::Rw), pose.rotation.w);
}

//   The rotation the candidate holds and what the bone's fixed axis did with it: whether it was projected, the axis it
//   was projected onto, and the degrees of the typed rotation the axis kept and the swing it dropped. A typed rotation
//   180 degrees off the axis keeps none of itself, which is written as kept_degrees 0 with dropped_degrees at least 180.
void write_pose_cells(OperatorData data, const ThePoseHeld &pose) {
    data.key("rotation").begin_array();
    data.number(pose.rotation.x);
    data.number(pose.rotation.y);
    data.number(pose.rotation.z);
    data.number(pose.rotation.w);
    data.end_array();
    data.key("projection").truth(pose.projection.applied);
    data.key("fixed_axis").begin_array();
    data.number(pose.projection.axis.x);
    data.number(pose.projection.axis.y);
    data.number(pose.projection.axis.z);
    data.end_array();
    data.key("kept_degrees").number(pose.projection.kept_degrees);
    data.key("dropped_degrees").number(pose.projection.dropped_degrees);
}

//   The typing phase holds the cell as it stands: the text the hand put there, and the candidate that text makes.
void write_held_text_data(OperatorData data, PanelField field, const std::string &text, const ThePoseHeld &pose) {
    data.key("component").text(panel_field_name(field));
    data.key("phase").text(edit_phase_name(EditPhase::Typing));
    data.key("text").text(text);
    data.key("held").truth(true);
    write_pose_cells(data, pose);
}

//   Every phase that closes the number holds it as the rotation or the translation it landed, on the frame it landed on.
void write_held_number_data(OperatorData data, PanelField field, EditPhase phase, const std::string &value,
                            FrameIndex frame, const ThePoseHeld &pose) {
    data.key("component").text(panel_field_name(field));
    data.key("phase").text(edit_phase_name(phase));
    data.key("value").text(value);
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("held").truth(true);
    write_pose_cells(data, pose);
}

//   The cancel drops the candidate: there is no rotation to name and nothing is held.
void write_cancel_data(OperatorData data, PanelField field) {
    data.key("component").text(panel_field_name(field));
    data.key("phase").text(edit_phase_name(EditPhase::Cancel));
}

}

void register_properties_calls() {
    operators::Operator field = a_call(
        "properties_field",
        "drive one field of the properties panel through one phase of editing and answer what it holds. Every phase but"
        " typing and cancel holds the cell's number as the gesture candidate: the Enter a cell takes, or the keyboard"
        " leaving it, confirms what was typed and writes no key, and one Return (keypose) is what writes the keys of"
        " every selected row. Its data names the field and the phase it was driven in, the text or the number the cell"
        " holds (text, value), the frame that number was held on, and the rotation the candidate holds with what the"
        " bone's fixed axis did with it: projection is whether it was projected, fixed_axis the axis it was cast onto,"
        " kept_degrees how much of the typed rotation that axis kept, dropped_degrees how much swing went off it (a"
        " rotation 180 degrees off the axis keeps none: kept_degrees 0 with dropped_degrees at least 180), and held"
        " whether this call held the number as the candidate",
        {
            {"component", true,
             "which field of the panel to drive: one of the seven pose components, morph for the"
             " weight of the morph the session has selected, or one of the scene camera's numbers"
             " (the values cell lists them)",
             panel_field_values(","), operators::ParamType::Text},
            {"phase", true, "which part of editing this is (the values cell lists the five)", edit_phase_values(","),
             operators::ParamType::Text},
            {"text", false,
             "what the field holds after this typing (the typing phase: empty is a field whose text"
             " was selected and deleted), or how many notches one press of a step key means (the step"
             " phase)",
             "", operators::ParamType::Text},
        },
        [](const Params &params, OperatorData data, const EditData &edit, const session::View &view,
           const session::EditStack &) {
            AnswerWith<EditData, session::View> answer;
            answer.edit() = edit;
            answer.view() = view;
            MainWindow *window = window_of_this_run();
            PropertiesPanel *panel = window != nullptr ? window->properties() : nullptr;
            const std::string asked{operators::param_text(params, "component")};
            PanelField field;
            if (!panel_field_from(asked, &field)) {
                answer.refuse(TextBuilder()
                                  .literal("properties_field: refusing: '")
                                  .literal(asked)
                                  .literal("' is not a field of the panel; nothing was done"));
                return answer;
            }
            const std::string asked_phase{operators::param_text(params, "phase")};
            EditPhase phase = EditPhase::Typing;
            if (!edit_phase_from(asked_phase, &phase)) {
                answer.refuse(TextBuilder()
                                  .literal("properties_field: refusing: '")
                                  .literal(asked_phase)
                                  .literal("' is not a part of editing (")
                                  .literal(edit_phase_values(", "))
                                  .literal("); nothing was done"));
                return answer;
            }
            if (panel == nullptr) {
                answer.refuse("properties_field: this run has no properties panel; nothing was done");
                return answer;
            }
            const std::string component{panel_field_name(field)};
            const std::string text{operators::param_text(params, "text")};
            //   A caller may name the words it is typing; the window's own preview names none, so the cell keeps what
            //   the hand put there instead of a number formatted back into it.
            const bool text_was_named = operators::param_named(params, "text");
            //   Typing holds the number as it stands, so the picture follows the hand on every press: this call writes no
            //   key, no delta and no step, and the number it holds is closed by the confirm.
            if (phase == EditPhase::Typing) {
                if (text_was_named)
                    panel->type_into(component, text);
                ThePoseHeld pose;
                session::View held;
                const std::string problem = pose_candidate_held(*panel, edit, view, field, false, &held, &pose);
                if (!problem.empty()) {
                    answer.refuse(TextBuilder()
                                      .literal("properties_field: refusing: ")
                                      .literal(problem)
                                      .literal("; nothing was held"));
                    return answer;
                }
                answer.view() = std::move(held);
                write_held_text_data(data, field, panel->field_text(component), pose);
                return answer;
            }
            if (phase == EditPhase::Cancel) {
                answer.view() = session::write_candidate(view, GestureOverride());
                write_cancel_data(data, field);
                return answer;
            }
            //   A step is the arrow at one end of a cell and one notch of a drag: the text says how many notches to
            //   add, the panel adds them to the number the cell holds, and the number it landed on is held below
            //   exactly like a typed one. Nothing is added twice: the panel is the one place a notch is counted. This
            //   call holds the seven pose cells and no others, so a weight or a framing number is refused here before
            //   the cell is moved: those two are held by the doors of their own.
            if (phase == EditPhase::Step) {
                if (field.kind != PanelFieldKind::Pose) {
                    answer.refuse(TextBuilder()
                                      .literal("properties_field: refusing: '")
                                      .literal(component)
                                      .literal("' is not one of the seven pose cells, so this call holds no step of it;"
                                               " nothing was done"));
                    return answer;
                }
                if (!panel->step_cell(component, a_number_of(text, 0.0), nullptr)) {
                    answer.refuse(TextBuilder()
                                      .literal("properties_field: refusing: the cell '")
                                      .literal(component)
                                      .literal("' holds no number a step could move; nothing was done"));
                    return answer;
                }
            }
            //   The confirm is the one phase that closes the number: an Enter in the cell and the keyboard leaving it are
            //   the same confirm, and it holds the number as the rotation or the translation it landed. The Return that
            //   writes keys is keypose, which reads this candidate first.
            const std::string value_text = panel->field_text(component);
            const bool confirming = phase == EditPhase::Commit || phase == EditPhase::Blur;
            ThePoseHeld pose;
            session::View held;
            const std::string problem = pose_candidate_held(*panel, edit, view, field, confirming, &held, &pose);
            if (!problem.empty()) {
                answer.refuse(TextBuilder()
                                  .literal("properties_field: refusing: ")
                                  .literal(problem)
                                  .literal("; nothing was held"));
                return answer;
            }
            answer.view() = std::move(held);
            if (confirming)
                show_confirmed_pose(*panel, field, pose, a_number_of(value_text, 0.0));
            write_held_number_data(data, field, phase, value_text, operators::frame_this_session_stands_on(edit, view),
                                   pose);
            return answer;
        });
    field.declares_data = [](io::DataSink &sink) {
        const OperatorData data(sink);
        const ThePoseHeld nothing;
        write_held_text_data(data, PanelField{}, std::string(), nothing);
        write_held_number_data(data, PanelField{}, EditPhase::Typing, std::string(), 0, nothing);
        write_cancel_data(data, PanelField{});
    };
    add_operator(field);
}

}
}
