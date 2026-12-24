module;
#include "core/project_value.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"
#include "operators/bind.inc"

#include "core/gesture_override.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>
#include <utility>
#include <vector>
#include <optional>
#include "io/data_sink_declaring.h"
#include "core/camera.h"
#include "core/physics_profile.h"
#include "io/declared_shape.h"
#include <concepts>
#include <type_traits>
#include "core/viewport_site.h"
#include <atomic>
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>
#include <span>

module mmdm.operators;

import mmdm.crossings;
import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.operator_base;
import mmdm.operator_gizmo;
import mmdm.operator_values;
import mmdm.session;
import mmdm.text;
import mmdm.types;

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

VerdictWith<View> a_component_answer(View view) {
    VerdictWith<View> answer;
    answer.view() = std::move(view);
    return answer;
}

template <class Why> VerdictWith<View> a_component_refusal(const View &view, const Why &why) {
    VerdictWith<View> answer;
    answer.view() = view;
    answer.refuse(why);
    return answer;
}

void write_pose_component_data(OperatorData data, const std::string &bone, FrameIndex frame, std::string_view component,
                               double value, const FixedAxisProjection &projection) {
    data.key("held").truth(true);
    data.key("bone").text(bone);
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("component").text(component);
    data.key("value").number(value);
    data.key("axis")
        .nullable(projection.applied)
        .begin_array()
        .number(projection.axis.x)
        .number(projection.axis.y)
        .number(projection.axis.z)
        .end_array();
    data.key("kept_degrees").nullable(projection.applied).number(projection.kept_degrees);
    data.key("dropped_degrees").nullable(projection.applied).number(projection.dropped_degrees);
}

void declare_pose_component_data(io::DataSink &sink) {
    write_pose_component_data(OperatorData(sink), {}, 0, {}, 0.0, FixedAxisProjection{});
}

void write_held_camera_data(OperatorData data, std::string_view component, FrameIndex frame, double value) {
    data.key("held").truth(true);
    data.key("component").text(component);
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("value").number(value);
}

void declare_held_camera_data(io::DataSink &sink) { write_held_camera_data(OperatorData(sink), {}, 0, 0.0); }

void write_held_morph_data(OperatorData data, const std::string &morph, FrameIndex frame, double weight, bool clamped) {
    data.key("held").truth(true);
    data.key("morph").text(morph);
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("weight").number(weight);
    data.key("clamped").nullable(clamped).number(weight);
}

void declare_held_morph_data(io::DataSink &sink) { write_held_morph_data(OperatorData(sink), {}, 0, 0.0, false); }

void write_curve_held_data(OperatorData data, bool held, CurvePhase phase, FrameIndex frame, bool has_bone,
                           const std::string &bone, const std::vector<std::string> &channels) {
    data.key("held").truth(held);
    data.key("phase").text(curve_phase_name(phase));
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("bone").nullable(has_bone).text(bone);
    data.key("channels").begin_array();
    for (const std::string &channel : channels)
        data.text(channel);
    data.end_array();
}

void declare_curve_held_data(io::DataSink &sink) {
    write_curve_held_data(OperatorData(sink), false, CurvePhase::Hold, 0, false, {}, {});
}

void write_preroll_curve_held_data(OperatorData data, bool held, CurvePhase phase, const InterpolationCurve &curve) {
    data.key("held").truth(held);
    data.key("phase").text(curve_phase_name(phase));
    data.key("curve").begin_array().integer(curve.x1).integer(curve.y1).integer(curve.x2).integer(curve.y2).end_array();
}

void declare_preroll_curve_held_data(io::DataSink &sink) {
    write_preroll_curve_held_data(OperatorData(sink), false, CurvePhase::Hold, InterpolationCurve{});
}

//   The frame these calls land on: the one the session stands on, pulled into the edit data's own range. A number typed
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
VerdictWith<View> pose_component_written(const op::_edit_pose &params, OperatorData data, const EditData &edit,
                                         const View &view, const session::EditStack &) {
    const OperatorId op = params.operator_id;
    const std::string component{*params.component};
    const double value = *params.value;
    const std::string what = TextBuilder()
                                 .literal(name_of(op))
                                 .literal(": refusing: hold number (")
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
VerdictWith<View> camera_number_written(const op::_edit_camera &params, OperatorData data, const EditData &edit,
                                        const View &view, const session::EditStack &) {
    const OperatorId op = params.operator_id;
    const std::string component{*params.component};
    const double value = *params.value;
    const std::string what = TextBuilder()
                                 .literal(name_of(op))
                                 .literal(": refusing: hold a camera number (")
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
VerdictWith<View> morph_weight_written(const op::_edit_morph &params, OperatorData data, const EditData &edit,
                                       const View &view, const session::EditStack &) {
    const OperatorId op = params.operator_id;
    const std::string morph{*params.morph};
    const double asked = *params.weight;
    const std::string what = TextBuilder()
                                 .literal(name_of(op))
                                 .literal(": refusing: hold morph weight ('")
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
    if (!model_of_this_call(params.model, edit, view, &cells, &why))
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

//   The phase one of the two curve calls was driven in: the refusal is the answer itself, and it names every value the
//   set has.
bool a_curve_phase(std::string_view asked, OperatorId op, const View &view, CurvePhase *phase,
                   VerdictWith<View> *refused) {
    if (curve_phase_from(asked, phase))
        return true;
    TextBuilder why;
    why.literal(name_of(op))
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
template <class Channel, class NameOf, class Curves>
std::string land_the_curves(OperatorId op, const Curves &given, std::size_t count, NameOf channel_name_of,
                            GestureOverrideCurve *into, std::vector<std::string> *channels) {
    for (std::size_t slot = 0; slot < count; slot++) {
        if (!given.channels[slot])
            continue;
        const char *name = channel_name_of(static_cast<Channel>(slot));
        const std::array<double, kCurveNumbers> &numbers = *given.channels[slot];
        const std::string why = curve_problem(name, numbers);
        if (!why.empty())
            return TextBuilder()
                .literal(name_of(op))
                .literal(": refusing: ")
                .literal(why)
                .literal("; nothing was held")
                .take();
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
VerdictWith<View> bone_curve_held(const op::_hold_bone_curve &params, OperatorData data, const EditData &edit,
                                  const View &view, const session::EditStack &) {
    const OperatorId op = params.operator_id;
    CurvePhase phase = CurvePhase::Hold;
    VerdictWith<View> refused;
    if (!a_curve_phase(*params.phase, op, view, &phase, &refused))
        return refused;
    const FrameIndex frame = static_cast<FrameIndex>(*params.frame);
    const std::string bone_name{*params.bone};
    if (frame < 0 || frame > kTheAbsurdFrameBound)
        return a_component_refusal(view, TextBuilder()
                                             .literal(name_of(op))
                                             .literal(": refusing: frame ")
                                             .integer(frame)
                                             .literal(" is not a frame a key stands on (0..")
                                             .integer(kTheAbsurdFrameBound)
                                             .literal("): nothing was held")
                                             .take());
    if (phase == CurvePhase::Drop) {
        write_curve_held_data(data, false, phase, frame, true, bone_name, {});
        return a_component_answer(without_a_candidate_curve(view));
    }
    ModelCells cells;
    std::string why;
    if (!model_of_this_call(params.model, edit, view, &cells, &why))
        return a_component_refusal(view, TextBuilder()
                                             .literal(name_of(op))
                                             .literal(": refusing: ")
                                             .literal(why)
                                             .literal("; nothing was held")
                                             .take());
    //   A key that carries the four curves is one record, so the candidate names the row it belongs to by that row's own
    //   name: a bone's, or a controller the plan names. The one judge of which of the two it is decides whether there is
    //   anything to hold at all.
    if (place_of_a_name(*cells.asset, bone_name).kind == ControllerKind::Missing)
        return a_component_refusal(view, name_refused(op, *cells.asset, bone_name, "nothing was held"));
    if (!params.interpolation)
        return a_component_refusal(view,
                                   TextBuilder()
                                       .literal(name_of(op))
                                       .literal(": refusing: this call gave no channel of the key's interpolation, so"
                                                " the candidate would hold nothing: nothing was held")
                                       .take());
    GestureOverrideCurve curve;
    curve.held = true;
    curve.name = bone_name;
    curve.frame = frame;
    std::vector<std::string> channels;
    const std::string problem = land_the_curves<BoneCurveChannel>(op, *params.interpolation, kBoneCurveChannelCount,
                                                                  bone_curve_channel_name, &curve, &channels);
    if (!problem.empty())
        return a_component_refusal(view, problem);
    const int identity = cells.model == nullptr ? 0 : cells.model->model_identity();
    GestureOverride candidate = view.candidate();
    if (!candidate.belongs_to(identity))
        candidate = GestureOverride{};
    candidate = candidate.placed_on(frame_this_session_stands_on(edit, view), identity);
    candidate.curve = curve;
    write_curve_held_data(data, true, phase, frame, true, bone_name, channels);
    return a_component_answer(session::write_candidate(view, candidate));
}

//   One camera key's candidate curve: the same draft, one subject over. The camera belongs to the scene and not to a
//   model, so only the candidate's frame cell follows this call: the model it stands on and every other candidate cell
//   are left exactly as they were. A framing a gesture holds stays the framing the picture looks through.
VerdictWith<View> camera_curve_held(const op::_hold_camera_curve &params, OperatorData data, const EditData &edit,
                                    const View &view, const session::EditStack &) {
    const OperatorId op = params.operator_id;
    CurvePhase phase = CurvePhase::Hold;
    VerdictWith<View> refused;
    if (!a_curve_phase(*params.phase, op, view, &phase, &refused))
        return refused;
    const FrameIndex frame = static_cast<FrameIndex>(*params.frame);
    if (frame < 0 || frame > kTheAbsurdFrameBound)
        return a_component_refusal(view, TextBuilder()
                                             .literal(name_of(op))
                                             .literal(": refusing: frame ")
                                             .integer(frame)
                                             .literal(" is not a frame a key stands on (0..")
                                             .integer(kTheAbsurdFrameBound)
                                             .literal("): nothing was held")
                                             .take());
    if (phase == CurvePhase::Drop) {
        write_curve_held_data(data, false, phase, frame, false, {}, {});
        return a_component_answer(without_a_candidate_curve(view));
    }
    if (!params.interpolation)
        return a_component_refusal(view,
                                   TextBuilder()
                                       .literal(name_of(op))
                                       .literal(": refusing: this call gave no channel of the key's interpolation, so"
                                                " the candidate would hold nothing: nothing was held")
                                       .take());
    GestureOverrideCurve curve;
    curve.held = true;
    curve.on_camera = true;
    curve.frame = frame;
    std::vector<std::string> channels;
    const std::string problem = land_the_curves<CameraCurveChannel>(op, *params.interpolation, kCameraCurveChannelCount,
                                                                    camera_curve_channel_name, &curve, &channels);
    if (!problem.empty())
        return a_component_refusal(view, problem);
    GestureOverride candidate = view.candidate();
    candidate.frame = frame_this_session_stands_on(edit, view);
    candidate.curve = curve;
    write_curve_held_data(data, true, phase, frame, false, {}, channels);
    return a_component_answer(session::write_candidate(view, candidate));
}

//   The pre-roll's blend curve, held as one cell of the view: the four numbers a drag is moving, which the world is
//   seeded with while they are in hand. Holding writes nothing of the edit data and lands no key - the numbers travel
//   with the edit data only through set_preroll, so a drag that never lets go leaves the pre-roll where it was. Dropping
//   clears this cell and leaves the pose, the framing, the weights and the key's curve where they are.
VerdictWith<View> preroll_curve_held(const op::_hold_preroll_curve &params, OperatorData data, const EditData &edit,
                                     const View &view, const session::EditStack &) {
    const OperatorId op = params.operator_id;
    CurvePhase phase = CurvePhase::Hold;
    VerdictWith<View> refused;
    if (!a_curve_phase(*params.phase, op, view, &phase, &refused))
        return refused;
    GestureOverride candidate = view.candidate();
    if (phase == CurvePhase::Drop) {
        candidate.preroll_curve = GestureOverridePrerollCurve{};
        write_preroll_curve_held_data(data, false, phase, preroll_in_effect(edit, view).curve);
        if (!candidate.holds())
            candidate = GestureOverride{};
        return a_component_answer(session::write_candidate(view, candidate));
    }
    if (!params.curve)
        return a_component_refusal(view, TextBuilder()
                                             .literal(name_of(op))
                                             .literal(": refusing: this call gave no curve of the blend segment, so the"
                                                      " candidate would hold nothing: nothing was held")
                                             .take());
    std::array<double, kCurveNumbers> numbers{};
    const Quad &given = *params.curve;
    for (std::size_t at = 0; at < numbers.size(); at++)
        numbers[at] = given[at];
    const std::string problem = curve_problem("the pre-roll curve", numbers);
    if (!problem.empty())
        return a_component_refusal(view, TextBuilder()
                                             .literal(name_of(op))
                                             .literal(": refusing: ")
                                             .literal(problem)
                                             .literal("; nothing was held")
                                             .take());
    candidate.preroll_curve.held = true;
    candidate.preroll_curve.curve =
        InterpolationCurve{static_cast<std::uint8_t>(numbers[0]), static_cast<std::uint8_t>(numbers[1]),
                           static_cast<std::uint8_t>(numbers[2]), static_cast<std::uint8_t>(numbers[3])};
    const View held_view = session::write_candidate(view, candidate);
    write_preroll_curve_held_data(data, true, phase, preroll_in_effect(edit, held_view).curve);
    return a_component_answer(held_view);
}

static_assert(kBoneCurveChannelCount <= kChannelCurvesAtMost);
static_assert(kCameraCurveChannelCount <= kChannelCurvesAtMost);

}

MMDM_BIND(_edit_pose, pose_component_written, nullptr, declare_pose_component_data,
          "hold one pose component of the selected bone or controller as the gesture candidate. No key is written "
          "until the candidate's numbers are landed as keys on the selected rows; a number the bone cannot take "
          "is refused by name, and a rotation is projected onto the bone's fixed axis")

MMDM_BIND(_edit_camera, camera_number_written, nullptr, declare_held_camera_data,
          "hold one number of the scene camera's framing as the gesture candidate; the picture follows the "
          "candidate and no key is written until the framing is landed as the camera key")

MMDM_BIND(_edit_morph, morph_weight_written, nullptr, declare_held_morph_data,
          "hold one morph weight as the gesture candidate; the picture follows the candidate and no key is "
          "written until the weight is landed in this frame's morph key")

MMDM_BIND(_hold_bone_curve, bone_curve_held, nullptr, declare_curve_held_data,
          "hold or drop the candidate curves of one bone key. The picture follows the draft while the key keeps "
          "its numbers; drop clears the draft curve and leaves every other candidate as it is")

MMDM_BIND(_hold_camera_curve, camera_curve_held, nullptr, declare_curve_held_data,
          "hold or drop the candidate curves of one camera key. A framing the gesture candidate holds takes "
          "precedence over the draft; drop clears the draft curve and nothing else")

MMDM_BIND(_hold_preroll_curve, preroll_curve_held, nullptr, declare_preroll_curve_held_data,
          "hold or drop the candidate curve of the pre-roll's blend segment. The world the picture reads uses the "
          "four numbers while the candidate is held; no edit data is written until the curve is landed, and drop "
          "clears the candidate and nothing else")

}
}
