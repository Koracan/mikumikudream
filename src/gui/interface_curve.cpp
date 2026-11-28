#include "gui/interface_curve.h"

#include "core/gesture_override.h"
#include "eval/motion_edit.h"
#include "gui/interface_support.h"
#include "gui/panel_fields.h"
#include "core/text_builder.h"
#include "operators/edit_writes_internal.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/values.h"
#include "session/view_write.h"

#include <array>
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

using operators::add_operator;
using operators::AnswerWith;
using operators::ChannelCurves;
using operators::curve_problem;
using operators::OperatorData;
using operators::Params;
using session::View;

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
    const std::string asked{operators::param_text(params, "phase")};
    if (curve_phase_from(asked, phase))
        return true;
    TextBuilder why;
    why.literal(op)
        .literal(": refusing: phase '")
        .literal(asked)
        .literal("' is not a phase this call has (")
        .literal(curve_phase_values(","))
        .literal("): nothing was held");
    *refused = a_view_refusal(view, why.take());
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
        const std::array<double, operators::kCurveNumbers> &numbers = given.value[slot];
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
    const std::string op = "hold_bone_curve";
    CurveHeld held;
    CurvePhase phase = CurvePhase::Hold;
    AnswerWith<View> refused;
    if (!a_curve_phase(params, op, view, &phase, &refused))
        return refused;
    held.phase = phase;
    held.frame = static_cast<FrameIndex>(operators::param_integer(params, "frame"));
    held.name = std::string(operators::param_text(params, "bone"));
    if (held.frame < 0 || held.frame > operators::kTheAbsurdFrameBound)
        return a_view_refusal(view, TextBuilder()
                                        .literal(op)
                                        .literal(": refusing: frame ")
                                        .integer(held.frame)
                                        .literal(" is not a frame a key stands on (0..")
                                        .integer(operators::kTheAbsurdFrameBound)
                                        .literal("): nothing was held")
                                        .take());
    if (phase == CurvePhase::Drop) {
        write_curve_held_data(data, held);
        return a_view_write(without_a_candidate_curve(view));
    }
    operators::ModelCells cells;
    std::string why;
    if (!operators::model_of_this_call(params, edit, view, &cells, &why))
        return a_view_refusal(
            view, TextBuilder().literal(op).literal(": refusing: ").literal(why).literal("; nothing was held").take());
    //   A key that carries the four curves is one record, so the candidate names the row it belongs to by that row's own
    //   name: a bone's, or a controller the plan names. The one judge of which of the two it is decides whether there is
    //   anything to hold at all.
    if (operators::place_of_a_name(*cells.asset, held.name).kind == ControllerKind::Missing)
        return a_view_refusal(view, operators::name_refused(op, *cells.asset, held.name, "nothing was held"));
    const ChannelCurves *given = operators::param_curves(params, "interpolation");
    if (given == nullptr)
        return a_view_refusal(view, TextBuilder()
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
        return a_view_refusal(view, problem);
    const int identity = cells.model == nullptr ? 0 : cells.model->model_identity();
    GestureOverride candidate = view.candidate();
    if (!candidate.belongs_to(identity))
        candidate = GestureOverride{};
    candidate = candidate.placed_on(operators::frame_this_session_stands_on(edit, view), identity);
    candidate.curve = curve;
    held.held = true;
    write_curve_held_data(data, held);
    return a_view_write(session::write_candidate(view, candidate));
}

//   One camera key's candidate curve: the same draft, one subject over. The camera belongs to the scene and not to a
//   model, so only the candidate's frame cell follows this call: the model it stands on and every other candidate cell
//   are left exactly as they were. A framing a gesture holds stays the framing the picture looks through.
AnswerWith<View> camera_curve_held(const Params &params, OperatorData data, const EditData &edit, const View &view,
                                   const session::EditStack &) {
    const std::string op = "hold_camera_curve";
    CurveHeld held;
    CurvePhase phase = CurvePhase::Hold;
    AnswerWith<View> refused;
    if (!a_curve_phase(params, op, view, &phase, &refused))
        return refused;
    held.phase = phase;
    held.frame = static_cast<FrameIndex>(operators::param_integer(params, "frame"));
    if (held.frame < 0 || held.frame > operators::kTheAbsurdFrameBound)
        return a_view_refusal(view, TextBuilder()
                                        .literal(op)
                                        .literal(": refusing: frame ")
                                        .integer(held.frame)
                                        .literal(" is not a frame a key stands on (0..")
                                        .integer(operators::kTheAbsurdFrameBound)
                                        .literal("): nothing was held")
                                        .take());
    if (phase == CurvePhase::Drop) {
        write_curve_held_data(data, held);
        return a_view_write(without_a_candidate_curve(view));
    }
    const ChannelCurves *given = operators::param_curves(params, "interpolation");
    if (given == nullptr)
        return a_view_refusal(view, TextBuilder()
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
        return a_view_refusal(view, problem);
    GestureOverride candidate = view.candidate();
    candidate.frame = operators::frame_this_session_stands_on(edit, view);
    candidate.curve = curve;
    held.held = true;
    write_curve_held_data(data, held);
    return a_view_write(session::write_candidate(view, candidate));
}

//   The pre-roll's blend curve, held as one cell of the view: the four numbers a drag is moving, which the world is
//   seeded with while they are in hand. Holding writes nothing of the document and lands no key - the numbers travel with
//   the document only through set_preroll, so a drag that never lets go leaves the pre-roll where it was. Dropping clears
//   this cell and leaves the pose, the framing, the weights and the key's curve where they are.
AnswerWith<View> preroll_curve_held(const Params &params, OperatorData data, const EditData &edit, const View &view,
                                    const session::EditStack &) {
    const std::string op = "hold_preroll_curve";
    CurveHeld held;
    CurvePhase phase = CurvePhase::Hold;
    AnswerWith<View> refused;
    if (!a_curve_phase(params, op, view, &phase, &refused))
        return refused;
    held.phase = phase;
    GestureOverride candidate = view.candidate();
    if (phase == CurvePhase::Drop) {
        candidate.preroll_curve = GestureOverridePrerollCurve{};
        write_preroll_curve_held_data(data,
                                      PrerollCurveHeld{false, phase, operators::preroll_in_effect(edit, view).curve});
        if (!candidate.holds())
            candidate = GestureOverride{};
        return a_view_write(session::write_candidate(view, candidate));
    }
    if (!operators::param_named(params, "curve"))
        return a_view_refusal(view, TextBuilder()
                                        .literal(op)
                                        .literal(": refusing: this call gave no curve of the blend segment, so the"
                                                 " candidate would hold nothing: nothing was held")
                                        .take());
    std::array<double, operators::kCurveNumbers> numbers{};
    const operators::NumbersView given = operators::param_numbers(params, "curve");
    for (std::size_t at = 0; at < numbers.size(); at++)
        numbers[at] = given[at];
    const std::string problem = operators::curve_problem("the pre-roll curve", numbers);
    if (!problem.empty())
        return a_view_refusal(
            view,
            TextBuilder().literal(op).literal(": refusing: ").literal(problem).literal("; nothing was held").take());
    candidate.preroll_curve.held = true;
    candidate.preroll_curve.curve =
        InterpolationCurve{static_cast<std::uint8_t>(numbers[0]), static_cast<std::uint8_t>(numbers[1]),
                           static_cast<std::uint8_t>(numbers[2]), static_cast<std::uint8_t>(numbers[3])};
    const View held_view = session::write_candidate(view, candidate);
    held.held = true;
    write_preroll_curve_held_data(data,
                                  PrerollCurveHeld{true, phase, operators::preroll_in_effect(edit, held_view).curve});
    return a_view_write(held_view);
}

using BoneCurveHold = decltype(&bone_curve_held);
using CameraCurveHold = decltype(&camera_curve_held);
using PrerollCurveHold = decltype(&preroll_curve_held);

static_assert(kBoneCurveChannelCount <= operators::kChannelCurvesAtMost);
static_assert(kCameraCurveChannelCount <= operators::kChannelCurvesAtMost);
static_assert(operators::writes_of_implementation<BoneCurveHold> == operators::Writes{false, true, false});
static_assert(operators::writes_of_implementation<CameraCurveHold> == operators::Writes{false, true, false});
static_assert(operators::writes_of_implementation<PrerollCurveHold> == operators::Writes{false, true, false});
static_assert(!operators::touches_state_of_implementation<BoneCurveHold>);
static_assert(!operators::touches_state_of_implementation<CameraCurveHold>);
static_assert(!operators::touches_state_of_implementation<PrerollCurveHold>);

std::vector<operators::OperatorParam> a_curve_face(bool on_camera) {
    std::vector<operators::OperatorParam> face = {
        {"phase", true,
         "hold puts this draft curve into the view, drop takes it out again and leaves every other"
         " candidate where it is",
         curve_phase_values(","), operators::ParamType::Text},
        {"frame", true,
         "the frame of the key this draft belongs to: a curve is a field of the key that follows it, so this is the"
         " end of the section the draft covers",
         "", operators::ParamType::Integer},
    };
    if (!on_camera) {
        face.push_back({"bone", true, "the bone whose key this draft belongs to, matched the way MMD matches it", "",
                        operators::ParamType::Text});
        face.push_back({"model", false,
                        "which model this call is about, by the identity the readings report (#3); left out (or None)"
                        " means the model this session is on",
                        "", operators::ParamType::Text});
    }
    face.push_back({"interpolation", false,
                    TextBuilder()
                        .literal("the draft curves this call gives, one per channel it names: four whole numbers in ")
                        .literal(operators::curve_range_text())
                        .literal(", in the VMD order x1,y1,x2,y2")
                        .take(),
                    on_camera ? camera_curve_channel_names() : bone_curve_channel_names(),
                    operators::ParamType::ChannelCurves});
    return face;
}

}

//   The three curve gestures of this layer. They write the view and nothing else: the curve a caller sees while the draft
//   moves is a candidate, and the numbers themselves are written by the one door that owns them - the key's by the key's
//   write, the pre-roll's by set_preroll.
void register_curve_calls() {
    add_operator(a_call_with_data(
        "hold_bone_curve",
        "hold or drop the candidate curve of one bone key: hold_bone_curve(phase, frame, bone, model, interpolation)."
        " The evaluation reads the channels it names on that key's own section, so the picture follows the draft while"
        " the key keeps its numbers; drop clears the draft curve and leaves the pose, camera and morph candidates alone",
        a_curve_face(false),
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_curve_held_data(data, CurveHeld{});
        },
        bone_curve_held));

    add_operator(a_call_with_data(
        "hold_camera_curve",
        "hold or drop the candidate curve of one camera key: hold_camera_curve(phase, frame, interpolation). The scene"
        " camera reads it for that key's own section, a framing a gesture holds still wins over it, and drop clears the"
        " draft curve and nothing else",
        a_curve_face(true),
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_curve_held_data(data, CurveHeld{});
        },
        camera_curve_held));

    std::vector<operators::OperatorParam> preroll_face;
    preroll_face.push_back(operators::OperatorParam{
        "phase", true,
        "hold puts this curve into the view, drop takes it out again and leaves every other candidate where it is",
        curve_phase_values(","), operators::ParamType::Text});
    preroll_face.push_back(operators::OperatorParam{
        "curve", false,
        TextBuilder()
            .literal("the four whole numbers of the blend segment's curve, in the VMD order x1,y1,x2,y2, each in ")
            .literal(operators::curve_range_text())
            .literal("; the numbers the world is seeded with are answered back")
            .take(),
        std::string(), operators::ParamType::Numbers, static_cast<std::uint8_t>(operators::kCurveNumbers)});
    add_operator(a_call_with_data(
        "hold_preroll_curve",
        "hold or drop the candidate curve of the pre-roll's blend segment: hold_preroll_curve(phase, curve). The world the"
        " picture reads is seeded with the four numbers while they are in hand, so a drag moves the picture and not one"
        " byte of the document; set_preroll is what lands them, and drop clears this candidate and nothing else",
        preroll_face,
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_preroll_curve_held_data(data, PrerollCurveHeld{});
        },
        preroll_curve_held));
}

}
}
