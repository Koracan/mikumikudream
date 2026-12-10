#include "operators/gesture_writes.h"

#include "core/gesture_override.h"
#include "eval/camera_components.h"
#include "eval/key_space.h"
#include "eval/motion_edit.h"
#include "eval/pose_components.h"
#include "core/text_builder.h"
#include "operators/answer.h"
#include "operators/edit_writes_internal.h"
#include "operators/gizmo_machine_detail.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/values.h"
#include "operators/scene_camera.h"
#include "operators/text_lists.h"
#include "session/selection.h"
#include "session/view_write.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

using session::CurrentModel;
using session::FixedAxisProjection;
using session::View;

//   The value list a parameter declaration spells, from the closed set's own names.
template <std::size_t Count> std::string values_of(const char *const (&names)[Count], std::string_view separator) {
    TextBuilder values;
    write_joined(values, names, Count, separator);
    return values.take();
}

//   The facts of a held pose component: the bone, the frame and the number the candidate carries, and what the bone's
//   fixed axis did with the rotation that number makes.
void write_pose_component_data(OperatorData &data, const std::string &bone, FrameIndex frame,
                               const std::string &component, double value, const FixedAxisProjection &projection) {
    data.key("held").truth(true);
    data.key("bone").text(bone);
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("component").text(component);
    data.key("value").number(value);
    if (projection.applied) {
        data.key("axis").begin_array();
        data.number(projection.axis.x);
        data.number(projection.axis.y);
        data.number(projection.axis.z);
        data.end_array();
        data.key("kept_degrees").number(projection.kept_degrees);
        data.key("dropped_degrees").number(projection.dropped_degrees);
    }
}

//   The facts of a held camera number: the frame and the number the candidate carries. A commit's facts are the ones the
//   one camera-key writer writes, because that is the door the key goes through.
void write_held_camera_data(OperatorData &data, const std::string &component, FrameIndex frame, double value) {
    data.key("held").truth(true);
    data.key("component").text(component);
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("value").number(value);
}

//   The facts of a held morph weight. A weight the call had to pull into [0, 1] is the value that warned.
void write_held_morph_data(OperatorData &data, const std::string &morph, FrameIndex frame, double weight,
                           bool clamped) {
    data.key("held").truth(true);
    data.key("morph").text(morph);
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("weight").number(weight);
    if (clamped)
        data.key("clamped").number(weight);
}

AnswerWith<View> a_component_answer(View view) {
    AnswerWith<View> answer;
    answer.view() = std::move(view);
    return answer;
}

template <class Why> AnswerWith<View> a_component_refusal(const View &view, const Why &why) {
    AnswerWith<View> answer;
    answer.view() = view;
    answer.refuse(why);
    return answer;
}

//   The frame these calls land on: the one the session stands on, pulled into the document's own range. A number typed
//   into the panel belongs to the frame the panel shows, and the panel shows the frame the session stands on.
FrameIndex frame_number_lands_on(const EditData &edit, const View &view) {
    return frame_this_session_stands_on(edit, view);
}

//   The model the selection stands on, with the three cells a key write reads. A scene with no model, or a selection that
//   stands on none, leaves every cell empty and the caller refuses in its own words.
ModelCells model_under_selection(const EditData &edit, const View &view) {
    ModelCells cells;
    const CurrentModel standing = current_model(edit, view);
    if (!standing.present)
        return cells;
    cells.index = standing.index;
    cells.model = edit.model_at(standing.index);
    cells.motion = edit.motion_of(standing.index);
    cells.asset = asset_of(edit, standing.index);
    return cells;
}

//   One pose component of the selected bone: the number the properties panel types, held as the gesture candidate the
//   evaluation reads over the motion. Holding writes no key and moves no step - the Return that writes keys is keypose,
//   which reads this candidate first, so the picture shows exactly what that key will say. What the bone's fixed axis does
//   with a typed rotation is part of the candidate, and the answer names it.
AnswerWith<View> pose_component_written(const Params &params, OperatorData data, const EditData &edit, const View &view,
                                        const session::EditStack &) {
    const std::string component{param_text(params, "component")};
    const double value = param_number(params, "value");
    const std::string what = TextBuilder()
                                 .literal("_edit_pose: refusing: hold number (")
                                 .literal(component)
                                 .literal(" = ")
                                 .number(value)
                                 .literal(")")
                                 .take();
    if (edit.models() == 0)
        return a_component_refusal(view, TextBuilder().literal(what).literal(
                                             ": this scene holds no model - a candidate pose is a rotation of a"
                                             " bone, and this scene has none to hold it on"));
    const ModelCells cells = model_under_selection(edit, view);
    if (cells.asset == nullptr || cells.motion == nullptr)
        return a_component_refusal(view, TextBuilder().literal(what).literal(
                                             ": the model the selection stands on names no skeleton and no motion"
                                             " this scene parsed, so there is no pose to hold"));
    const BoneIndex bone = view.selection().main_bone();
    const std::string controller = view.selection().controller;
    if ((bone < 0 || static_cast<std::size_t>(bone) >= cells.asset->skeleton.bones.size()) && controller.empty())
        return a_component_refusal(
            view,
            TextBuilder().literal(what).literal(
                ": NO ROW IS SELECTED YET - on which bone or controller should this number be held? (click a bone"
                " or a controller marker in the viewport, or a bone row or a controller row in the structure view;"
                " the model row is the MODEL)"));
    PoseComponent which = PoseComponent::Px;
    if (!pose_component_from(component, &which))
        return a_component_refusal(view, TextBuilder()
                                             .literal(what)
                                             .literal(": that is not a pose component (only ")
                                             .literal(values_of(kPoseComponentNames, " / "))
                                             .literal(")"));
    const bool rotates = pose_component_is_a_rotation(which);
    const int axis = pose_component_axis(which);
    if (!std::isfinite(value))
        return a_component_refusal(view, TextBuilder().literal(what).literal(
                                             ": that is not a finite number, and a pose component has to be one"));
    if (bone < 0 || static_cast<std::size_t>(bone) >= cells.asset->skeleton.bones.size()) {
        const FrameIndex frame = frame_number_lands_on(edit, view);
        const ControllerReading reading =
            read_controller_value(*cells.asset, *cells.motion, planned_controllers_of(*cells.asset), controller, frame);
        if (reading.place.kind != ControllerKind::Controller)
            return a_component_refusal(view, TextBuilder()
                                                 .literal(what)
                                                 .literal(": the selected controller '")
                                                 .literal(controller)
                                                 .literal("' is not one this model's own chains name, so there is no"
                                                          " value to hold a component of"));
        GestureOverrideController entry;
        entry.name = controller;
        if (!rotates) {
            entry.has_position = true;
            entry.position = reading.value;
            (&entry.position.x)[axis] = static_cast<float>(value);
        } else {
            //   A controller has no bits and no fixed axis: the typed rotation is the one it holds, whole.
            entry.has_rotation = true;
            entry.rotation = Quat{reading.rotation.x, reading.rotation.y, reading.rotation.z, reading.rotation.w};
            (&entry.rotation.x)[axis] = static_cast<float>(value);
        }
        GestureOverride candidate = GestureOverride{}.placed_on(frame, view.selection().model_identity);
        candidate.put_controller(entry);
        write_pose_component_data(data, controller, frame, pose_component_name(which), value, FixedAxisProjection{});
        return a_component_answer(session::write_candidate(view, candidate));
    }
    const Bone &bone_here = cells.asset->skeleton.bones[static_cast<std::size_t>(bone)];
    const std::string bone_name = bone_here.name;
    if (!session::gesture_applies_to(bone_here, rotates))
        return a_component_refusal(
            view, TextBuilder()
                      .literal(what)
                      .literal(": refusing to hold the ")
                      .literal(rotates ? "rotation" : "translation")
                      .literal(" component ")
                      .literal(component)
                      .literal(" of bone #")
                      .integer(bone)
                      .literal(" '")
                      .literal(bone_name)
                      .literal("': this bone's own bits say it cannot be ")
                      .literal(rotates ? "rotated" : "moved")
                      .literal(", so the panel's number does not apply to it; NOTHING was held and the undo stack did"
                               " not move"));
    const FrameIndex frame = frame_number_lands_on(edit, view);
    const std::vector<ModelEvaluation> &poses = gizmo_detail::pose_before_write_back(edit, view, frame);
    if (cells.index >= poses.size() || static_cast<std::size_t>(bone) >= poses[cells.index].bones.size())
        return a_component_refusal(view, TextBuilder()
                                             .literal(what)
                                             .literal(": frame ")
                                             .integer(static_cast<int>(frame))
                                             .literal(" has no evaluated pose for bone #")
                                             .integer(bone));
    const BonePose &pose = poses[cells.index].bones[static_cast<std::size_t>(bone)];
    Vec3 translation = key_space_translate(pose);
    Quat rotation = key_space_rotation(pose);
    bool holds_translation = false;
    bool holds_rotation = false;
    FixedAxisProjection projection;
    if (!rotates) {
        holds_translation = true;
        (&translation.x)[axis] = static_cast<float>(value);
    } else {
        holds_rotation = true;
        (&rotation.x)[axis] = static_cast<float>(value);
        projection = session::project_onto_fixed_axis(bone_here, rotation);
        rotation = projection.rotation;
    }
    GestureOverrideBone entry;
    entry.bone = bone;
    entry.has_translation = holds_translation;
    entry.translation = translation;
    entry.has_rotation = holds_rotation;
    entry.rotation = rotation;
    GestureOverride candidate = GestureOverride{}.placed_on(frame, view.selection().model_identity);
    candidate.put(entry);
    write_pose_component_data(data, bone_name, frame, pose_component_name(which), value, projection);
    return a_component_answer(session::write_candidate(view, candidate));
}

//   One number of the scene camera's framing, held as the gesture candidate: the framing this frame already reads with
//   that one number replaced, which the assembly, the picking and the camera gizmo read off the candidate. Holding writes
//   no key and moves no step; the Return that writes the whole framing as one key is keypose.
AnswerWith<View> camera_number_written(const Params &params, OperatorData data, const EditData &edit, const View &view,
                                       const session::EditStack &) {
    const std::string component{param_text(params, "component")};
    const double value = param_number(params, "value");
    const std::string what = TextBuilder()
                                 .literal("_edit_camera: refusing: hold a camera number (")
                                 .literal(component)
                                 .literal(" = ")
                                 .number(value)
                                 .literal(")")
                                 .take();
    const FrameIndex frame = frame_number_lands_on(edit, view);
    CameraParameters framing = scene_camera_at(edit, view, frame).camera;
    framing.frame = frame;
    CameraComponent which = CameraComponent::LookAtX;
    std::string problem;
    if (!camera_component_from(component, &which)) {
        TextBuilder refused;
        refused.literal("that is not one of the camera's numbers (only ")
            .literal(values_of(kCameraComponentNames, " / "))
            .literal(")");
        problem = refused.take();
    } else {
        set_camera_component(&framing, which, value, &problem);
    }
    if (!problem.empty())
        return a_component_refusal(view, TextBuilder().literal(what).literal(": ").literal(problem).literal(
                                             "; NOTHING was held, the undo stack did not move and the picture"
                                             " is the framing this frame already has"));
    GestureOverride candidate = GestureOverride{}.placed_on(frame, view.selection().model_identity);
    GestureOverrideCamera entry;
    entry.held = true;
    entry.camera = framing;
    candidate.put_camera(entry);
    write_held_camera_data(data, camera_component_name(which), frame, value);
    return a_component_answer(session::write_candidate(view, candidate));
}

//   One morph weight, held as the gesture candidate the evaluation reads after the motion's own sampled weight, so the
//   picture is the one those keys make. A weight outside [0, 1] is not a larger weight, it is not a weight: holding 5 would
//   draw a five-times mesh no key could ever say, so the nearer end of the slider's range is held instead and the answer
//   names the number that was typed beside the one held. Holding writes no key and moves no step. The candidate a drag
//   holds on another bone is kept when it belongs to this model, and dropped when it does not: a candidate belongs to one
//   frame and one model.
AnswerWith<View> morph_weight_written(const Params &params, OperatorData data, const EditData &edit, const View &view,
                                      const session::EditStack &) {
    const std::string morph{param_text(params, "morph")};
    const double asked = param_number(params, "weight");
    const std::string what = TextBuilder()
                                 .literal("_edit_morph: refusing: hold morph weight ('")
                                 .literal(morph)
                                 .literal("' = ")
                                 .number(asked)
                                 .literal(")")
                                 .take();
    if (edit.models() == 0)
        return a_component_refusal(view, TextBuilder().literal(what).literal(
                                             ": this scene holds no model - a morph belongs to one model, so there"
                                             " is no weight of it to hold"));
    if (!std::isfinite(asked))
        return a_component_refusal(view, TextBuilder().literal(what).literal(
                                             ": a morph weight that is not a finite number has no nearer end to be"
                                             " held at; NOTHING was held and the undo stack did not move"));
    const double weight = std::clamp(asked, 0.0, 1.0);
    const bool clamped = weight != asked;
    ModelCells cells;
    std::string why;
    if (!model_of_this_call(params, edit, view, &cells, &why))
        return a_component_refusal(view, TextBuilder().literal(what).literal(": ").literal(why));
    bool carries = false;
    for (const Morph &one : cells.asset->morphs)
        carries = carries || one.name == morph;
    if (!carries)
        return a_component_refusal(
            view, TextBuilder()
                      .literal(what)
                      .literal(": ")
                      .literal(model_cell(edit, cells.asset, cells.index))
                      .literal(" carries no morph named '")
                      .literal(morph)
                      .literal("' (")
                      .integer(static_cast<long long>(cells.asset->morphs.size()))
                      .literal(" morph(s)) - a weight is keyed by a morph this model wrote down, and creating one is a"
                               " separate operation; NOTHING was held and the undo stack did not move"));
    const FrameIndex frame = frame_number_lands_on(edit, view);
    const int identity = cells.model == nullptr ? 0 : cells.model->model_identity();
    GestureOverride candidate = view.candidate();
    if (!candidate.belongs_to(identity))
        candidate = GestureOverride{};
    candidate = candidate.placed_on(frame, identity);
    GestureOverrideMorph entry;
    entry.name = morph;
    entry.weight = static_cast<float>(weight);
    candidate.put_morph(entry);
    write_held_morph_data(data, morph, frame, weight, clamped);
    return a_component_answer(session::write_candidate(view, candidate));
}

//   The facts of one candidate curve: whether the view holds one now, the phase that was asked, the key frame it names,
//   the bone it belongs to (empty for the scene camera) and the channels it gives.
struct CurveHeld {
    bool held = false;
    CurvePhase phase = CurvePhase::Hold;
    FrameIndex frame = 0;
    std::string name;
    std::vector<std::string> channels;
};

void write_curve_held_data(OperatorData &data, const CurveHeld &held) {
    data.key("held").truth(held.held);
    data.key("phase").text(curve_phase_name(held.phase));
    data.key("frame").integer(static_cast<long long>(held.frame));
    data.key("bone").text(held.name);
    data.key("channels").begin_array();
    for (const std::string &channel : held.channels)
        data.text(channel);
    data.end_array();
}

//   The facts of one candidate pre-roll curve: whether the view holds one now, the phase that was asked, and the four
//   numbers the world is seeded with after this call - the candidate's while one is in hand, the resolved curve's
//   otherwise.
struct PrerollCurveHeld {
    bool held = false;
    CurvePhase phase = CurvePhase::Hold;
    InterpolationCurve curve;
};

void write_preroll_curve_held_data(OperatorData &data, const PrerollCurveHeld &held) {
    data.key("held").truth(held.held);
    data.key("phase").text(curve_phase_name(held.phase));
    data.key("curve").begin_array();
    data.integer(held.curve.x1);
    data.integer(held.curve.y1);
    data.integer(held.curve.x2);
    data.integer(held.curve.y2);
    data.end_array();
}

//   The phase one of the two curve calls was driven in: the refusal is the answer itself, and it names every value the
//   set has.
bool a_curve_phase(const Params &params, const std::string &op, const View &view, CurvePhase *phase,
                   AnswerWith<View> *refused) {
    const std::string asked{param_text(params, "phase")};
    if (curve_phase_from(asked, phase))
        return true;
    TextBuilder why;
    why.literal(op)
        .literal(": refusing: phase '")
        .literal(asked)
        .literal("' is not a phase this call has (")
        .literal(curve_phase_values(","))
        .literal("): nothing was held");
    *refused = a_component_refusal(view, why);
    return false;
}

//   The curves one call gives, in the closed set's own slot order: a number the format cannot carry is refused by the
//   channel it was given for, and the channels it landed are named back in the answer.
template <class Channel, class NameOf>
std::string land_the_curves(const std::string &op, const ChannelCurves &given, std::size_t count, NameOf name_of,
                            GestureOverrideCurve *into, std::vector<std::string> *channels) {
    for (std::size_t slot = 0; slot < count; slot++) {
        if (!given.named(slot))
            continue;
        const char *name = name_of(static_cast<Channel>(slot));
        const std::string why = curve_problem(name, given.value[slot]);
        if (!why.empty())
            return TextBuilder().literal(op).literal(": refusing: ").literal(why).literal("; nothing was held").take();
        const std::array<double, kCurveNumbers> &numbers = given.value[slot];
        into->put(slot,
                  InterpolationCurve{static_cast<std::uint8_t>(numbers[0]), static_cast<std::uint8_t>(numbers[1]),
                                     static_cast<std::uint8_t>(numbers[2]), static_cast<std::uint8_t>(numbers[3])});
        channels->push_back(name);
    }
    return std::string();
}

//   The value with the candidate curve taken out of it: the pose, camera and morph candidates stay where they are, so
//   dropping a draft curve is not a way to drop a pose. A candidate that no longer holds anything is the empty one.
View without_a_candidate_curve(const View &view) {
    GestureOverride candidate = view.candidate();
    candidate.curve = GestureOverrideCurve{};
    return session::write_candidate(view, candidate.holds() ? candidate : GestureOverride{});
}

//   One four-curve key's candidate curve: the view holds it, and the evaluation reads the channels it names on the key
//   it names at exactly the section they cover. The key itself is untouched, so nothing enters the undo history.
AnswerWith<View> bone_curve_held(const Params &params, OperatorData data, const EditData &edit, const View &view,
                                 const session::EditStack &) {
    const std::string op = "_hold_bone_curve";
    CurveHeld held;
    CurvePhase phase = CurvePhase::Hold;
    AnswerWith<View> refused;
    if (!a_curve_phase(params, op, view, &phase, &refused))
        return refused;
    held.phase = phase;
    held.frame = static_cast<FrameIndex>(param_integer(params, "frame"));
    held.name = std::string(param_text(params, "bone"));
    if (held.frame < 0 || held.frame > kTheAbsurdFrameBound)
        return a_component_refusal(view, TextBuilder()
                                             .literal(op)
                                             .literal(": refusing: frame ")
                                             .integer(held.frame)
                                             .literal(" is not a frame a key stands on (0..")
                                             .integer(kTheAbsurdFrameBound)
                                             .literal("): nothing was held")
                                             .take());
    if (phase == CurvePhase::Drop) {
        write_curve_held_data(data, held);
        return a_component_answer(without_a_candidate_curve(view));
    }
    ModelCells cells;
    std::string why;
    if (!model_of_this_call(params, edit, view, &cells, &why))
        return a_component_refusal(
            view, TextBuilder().literal(op).literal(": refusing: ").literal(why).literal("; nothing was held").take());
    //   A key that carries the four curves is one record, so the candidate names the row it belongs to by that row's own
    //   name: a bone's, or a controller the plan names. The one judge of which of the two it is decides whether there is
    //   anything to hold at all.
    if (place_of_a_name(*cells.asset, held.name).kind == ControllerKind::Missing)
        return a_component_refusal(view, name_refused(op, *cells.asset, held.name, "nothing was held"));
    const ChannelCurves *given = param_curves(params, "interpolation");
    if (given == nullptr)
        return a_component_refusal(view,
                                   TextBuilder()
                                       .literal(op)
                                       .literal(": refusing: this call gave no channel of the key's interpolation, so"
                                                " the candidate would hold nothing: nothing was held")
                                       .take());
    GestureOverrideCurve curve;
    curve.held = true;
    curve.name = held.name;
    curve.frame = held.frame;
    const std::string problem = land_the_curves<BoneCurveChannel>(op, *given, kBoneCurveChannelCount,
                                                                  bone_curve_channel_name, &curve, &held.channels);
    if (!problem.empty())
        return a_component_refusal(view, problem);
    const int identity = cells.model == nullptr ? 0 : cells.model->model_identity();
    GestureOverride candidate = view.candidate();
    if (!candidate.belongs_to(identity))
        candidate = GestureOverride{};
    candidate = candidate.placed_on(frame_this_session_stands_on(edit, view), identity);
    candidate.curve = curve;
    held.held = true;
    write_curve_held_data(data, held);
    return a_component_answer(session::write_candidate(view, candidate));
}

//   One camera key's candidate curve: the same draft, one subject over. The camera belongs to the scene and not to a
//   model, so only the candidate's frame cell follows this call: the model it stands on and every other candidate cell
//   are left exactly as they were. A framing a gesture holds stays the framing the picture looks through.
AnswerWith<View> camera_curve_held(const Params &params, OperatorData data, const EditData &edit, const View &view,
                                   const session::EditStack &) {
    const std::string op = "_hold_camera_curve";
    CurveHeld held;
    CurvePhase phase = CurvePhase::Hold;
    AnswerWith<View> refused;
    if (!a_curve_phase(params, op, view, &phase, &refused))
        return refused;
    held.phase = phase;
    held.frame = static_cast<FrameIndex>(param_integer(params, "frame"));
    if (held.frame < 0 || held.frame > kTheAbsurdFrameBound)
        return a_component_refusal(view, TextBuilder()
                                             .literal(op)
                                             .literal(": refusing: frame ")
                                             .integer(held.frame)
                                             .literal(" is not a frame a key stands on (0..")
                                             .integer(kTheAbsurdFrameBound)
                                             .literal("): nothing was held")
                                             .take());
    if (phase == CurvePhase::Drop) {
        write_curve_held_data(data, held);
        return a_component_answer(without_a_candidate_curve(view));
    }
    const ChannelCurves *given = param_curves(params, "interpolation");
    if (given == nullptr)
        return a_component_refusal(view,
                                   TextBuilder()
                                       .literal(op)
                                       .literal(": refusing: this call gave no channel of the key's interpolation, so"
                                                " the candidate would hold nothing: nothing was held")
                                       .take());
    GestureOverrideCurve curve;
    curve.held = true;
    curve.on_camera = true;
    curve.frame = held.frame;
    const std::string problem = land_the_curves<CameraCurveChannel>(op, *given, kCameraCurveChannelCount,
                                                                    camera_curve_channel_name, &curve, &held.channels);
    if (!problem.empty())
        return a_component_refusal(view, problem);
    GestureOverride candidate = view.candidate();
    candidate.frame = frame_this_session_stands_on(edit, view);
    candidate.curve = curve;
    held.held = true;
    write_curve_held_data(data, held);
    return a_component_answer(session::write_candidate(view, candidate));
}

//   The pre-roll's blend curve, held as one cell of the view: the four numbers a drag is moving, which the world is
//   seeded with while they are in hand. Holding writes nothing of the document and lands no key - the numbers travel with
//   the document only through set_preroll, so a drag that never lets go leaves the pre-roll where it was. Dropping clears
//   this cell and leaves the pose, the framing, the weights and the key's curve where they are.
AnswerWith<View> preroll_curve_held(const Params &params, OperatorData data, const EditData &edit, const View &view,
                                    const session::EditStack &) {
    const std::string op = "_hold_preroll_curve";
    CurveHeld held;
    CurvePhase phase = CurvePhase::Hold;
    AnswerWith<View> refused;
    if (!a_curve_phase(params, op, view, &phase, &refused))
        return refused;
    held.phase = phase;
    GestureOverride candidate = view.candidate();
    if (phase == CurvePhase::Drop) {
        candidate.preroll_curve = GestureOverridePrerollCurve{};
        write_preroll_curve_held_data(data, PrerollCurveHeld{false, phase, preroll_in_effect(edit, view).curve});
        if (!candidate.holds())
            candidate = GestureOverride{};
        return a_component_answer(session::write_candidate(view, candidate));
    }
    if (!param_named(params, "curve"))
        return a_component_refusal(view, TextBuilder()
                                             .literal(op)
                                             .literal(": refusing: this call gave no curve of the blend segment, so the"
                                                      " candidate would hold nothing: nothing was held")
                                             .take());
    std::array<double, kCurveNumbers> numbers{};
    const NumbersView given = param_numbers(params, "curve");
    for (std::size_t at = 0; at < numbers.size(); at++)
        numbers[at] = given[at];
    const std::string problem = curve_problem("the pre-roll curve", numbers);
    if (!problem.empty())
        return a_component_refusal(
            view,
            TextBuilder().literal(op).literal(": refusing: ").literal(problem).literal("; nothing was held").take());
    candidate.preroll_curve.held = true;
    candidate.preroll_curve.curve =
        InterpolationCurve{static_cast<std::uint8_t>(numbers[0]), static_cast<std::uint8_t>(numbers[1]),
                           static_cast<std::uint8_t>(numbers[2]), static_cast<std::uint8_t>(numbers[3])};
    const View held_view = session::write_candidate(view, candidate);
    held.held = true;
    write_preroll_curve_held_data(data, PrerollCurveHeld{true, phase, preroll_in_effect(edit, held_view).curve});
    return a_component_answer(held_view);
}

using BoneCurveHold = decltype(&bone_curve_held);
using CameraCurveHold = decltype(&camera_curve_held);
using PrerollCurveHold = decltype(&preroll_curve_held);

static_assert(kBoneCurveChannelCount <= kChannelCurvesAtMost);
static_assert(kCameraCurveChannelCount <= kChannelCurvesAtMost);
static_assert(writes_of_implementation<BoneCurveHold> == Writes{false, true, false});
static_assert(writes_of_implementation<CameraCurveHold> == Writes{false, true, false});
static_assert(writes_of_implementation<PrerollCurveHold> == Writes{false, true, false});
static_assert(!touches_state_of_implementation<BoneCurveHold>);
static_assert(!touches_state_of_implementation<CameraCurveHold>);
static_assert(!touches_state_of_implementation<PrerollCurveHold>);

std::vector<OperatorParam> a_curve_face(bool on_camera) {
    std::vector<OperatorParam> face = {
        {"phase", true,
         "hold puts this draft curve into the view, drop takes it out again and leaves every other"
         " candidate where it is",
         curve_phase_values(","), ParamType::Text},
        {"frame", true,
         "the frame of the key this draft belongs to: a curve is a field of the key that follows it, so this is the"
         " end of the section the draft covers",
         "", ParamType::Integer},
    };
    if (!on_camera) {
        face.push_back({"bone", true, "the bone whose key this draft belongs to, matched the way MMD matches it", "",
                        ParamType::Text});
        face.push_back({"model", false,
                        "which model this call is about, by the identity the readings report (#3); left out (or None)"
                        " means the model this session is on",
                        "", ParamType::Text});
    }
    face.push_back({"interpolation", false,
                    TextBuilder()
                        .literal("the draft curves this call gives, one per channel it names: four whole numbers in ")
                        .literal(curve_range_text())
                        .literal(", in the VMD order x1,y1,x2,y2")
                        .take(),
                    on_camera ? camera_curve_channel_names() : bone_curve_channel_names(), ParamType::ChannelCurves});
    return face;
}

using PoseComponentWrite = decltype(&pose_component_written);
using CameraNumberWrite = decltype(&camera_number_written);
using MorphWeightWrite = decltype(&morph_weight_written);

//   The face and the form are read off the implementations and never written in a declaration: these lines are what
//   proves it. Each of the three holds one number of the candidate and writes no cell of the edit data, so each writes
//   the view and neither touches a cell of this layer's state.
static_assert(writes_of_implementation<PoseComponentWrite> == Writes{false, true, false});
static_assert(writes_of_implementation<CameraNumberWrite> == Writes{false, true, false});
static_assert(writes_of_implementation<MorphWeightWrite> == Writes{false, true, false});
static_assert(!touches_state_of_implementation<PoseComponentWrite>);
static_assert(!touches_state_of_implementation<CameraNumberWrite>);
static_assert(!touches_state_of_implementation<MorphWeightWrite>);

template <class Implementation> Operator a_component_write(const char *name, Implementation run) {
    Operator op{name, OperatorVisibility::Internal};
    op.set_implementation(run);
    return op;
}

}

void register_gesture_writes() {
    Operator pose = a_component_write("_edit_pose", pose_component_written);
    pose.summary =
        "hold one pose component of the selected bone, or of the selected controller, as the gesture candidate. The"
        " evaluation reads the candidate over the motion, so the picture moves and no key is written; one Return"
        " (keypose) is what lands the keys of every selected row, at exactly the number this candidate shows. A number"
        " the bone's own bits say it cannot take is refused by name, and a rotation is projected onto the bone's fixed"
        " axis, which the answer names";
    pose.params = {OperatorParam{"component", true, "which pose component of the selected bone to hold",
                                 values_of(kPoseComponentNames, ","), ParamType::Text, false},
                   OperatorParam{"value", true, "the number to hold as that component, as a decimal number", "",
                                 ParamType::Number, false}};
    pose.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        FixedAxisProjection projected;
        projected.applied = true;
        write_pose_component_data(data, std::string(), 0, std::string(), 0.0, projected);
        write_pose_component_data(data, std::string(), 0, std::string(), 0.0, FixedAxisProjection{});
    };
    add_operator(pose);

    Operator camera = a_component_write("_edit_camera", camera_number_written);
    camera.summary =
        "hold one number of the scene camera's framing as the gesture candidate. The"
        " framing this frame already reads with that one number replaced is what the assembly, the picking and the"
        " camera gizmo read off the candidate, so the picture moves and no key is written; one Return (keypose) writes"
        " the whole framing as this frame's camera key. The conversion a person reads in the window (degrees, a positive"
        " distance) lives in the window: this entry speaks only the data layer's language";
    camera.params = {
        OperatorParam{"component", true, "which number of the scene camera's framing to hold",
                      values_of(kCameraComponentNames, ","), ParamType::Text, false},
        OperatorParam{"value", true,
                      "the number to hold, in the data layer's own language: radians for an angle"
                      " (not degrees), the MMD camera's own distance (NEGATIVE means the eye stands in front"
                      " of the look-at point), whole degrees for the field of view, 1 / 0 for the"
                      " perspective switch",
                      "", ParamType::Number, false}};
    camera.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_held_camera_data(data, std::string(), 0, 0.0);
    };
    add_operator(camera);

    Operator morph = a_component_write("_edit_morph", morph_weight_written);
    morph.summary =
        "hold one morph weight as the gesture candidate. The evaluation reads the"
        " candidate after the motion's own sampled weight, so the picture moves and no key is written; one Return"
        " (keypose) writes the weight into this frame's morph key. A weight outside [0, 1] is held at the nearer end of"
        " that range, and the answer names the number that was typed beside the one held";
    morph.params = {
        OperatorParam{"morph", true, "the morph whose weight is held, by the name this model wrote down", "",
                      ParamType::Text, false},
        OperatorParam{"weight", true,
                      "the weight to hold; a number outside [0, 1] is held at the nearer end of that range, and the"
                      " answer says which number was typed",
                      "", ParamType::Number, false},
        OperatorParam{"model", false, kModelNamedHelp, "", ParamType::Text, false}};
    morph.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_held_morph_data(data, std::string(), 0, 0.0, true);
        write_held_morph_data(data, std::string(), 0, 0.0, false);
    };
    add_operator(morph);

    Operator bone_curve = a_component_write("_hold_bone_curve", bone_curve_held);
    bone_curve.summary =
        "hold or drop the candidate curve of one bone key."
        " The evaluation reads the channels it names on that key's own section, so the picture follows the draft while"
        " the key keeps its numbers; drop clears the draft curve and leaves the pose, camera and morph candidates alone";
    bone_curve.params = a_curve_face(false);
    bone_curve.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_curve_held_data(data, CurveHeld{});
    };
    add_operator(bone_curve);

    Operator camera_curve = a_component_write("_hold_camera_curve", camera_curve_held);
    camera_curve.summary =
        "hold or drop the candidate curve of one camera key. The scene"
        " camera reads it for that key's own section, a framing a gesture holds still wins over it, and drop clears the"
        " draft curve and nothing else";
    camera_curve.params = a_curve_face(true);
    camera_curve.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_curve_held_data(data, CurveHeld{});
    };
    add_operator(camera_curve);

    Operator preroll_curve = a_component_write("_hold_preroll_curve", preroll_curve_held);
    preroll_curve.summary =
        "hold or drop the candidate curve of the pre-roll's blend segment. The world the"
        " picture reads is seeded with the four numbers while they are in hand, so a drag moves the picture and not one"
        " byte of the document; set_preroll is what lands them, and drop clears this candidate and nothing else";
    preroll_curve.params = {
        OperatorParam{"phase", true,
                      "hold puts this curve into the view, drop takes it out again and leaves every other candidate"
                      " where it is",
                      curve_phase_values(","), ParamType::Text},
        OperatorParam{
            "curve", false,
            TextBuilder()
                .literal("the four whole numbers of the blend segment's curve, in the VMD order x1,y1,x2,y2, each in ")
                .literal(curve_range_text())
                .literal("; the numbers the world is seeded with are answered back")
                .take(),
            std::string(), ParamType::Numbers, static_cast<std::uint8_t>(kCurveNumbers)},
    };
    preroll_curve.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_preroll_curve_held_data(data, PrerollCurveHeld{});
    };
    add_operator(preroll_curve);
}

}
}
