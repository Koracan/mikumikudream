#include "operators/viewport_steps.h"
#include "core/editor_camera.h"
#include "core/gesture_override.h"
#include "core/text_builder.h"
#include "operators/answer.h"
#include "operators/door_internal.h"
#include "operators/gizmo_machine.h"
#include "operators/gizmo_machine_detail.h"
#include "operators/operator.h"
#include "operators/picture.h"
#include "operators/reading_text.h"
#include "operators/rig_family.h"
#include "operators/scene_camera.h"
#include "operators/text_lists.h"
#include "operators/values.h"
#include "operators/viewport_scene.h"
#include "operators/world.h"
#include "session/phase_ledger.h"
#include "session/selection.h"
#include "session/view_write.h"

#include <cstddef>
#include <optional>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

using session::View;

//   The eight keys this viewport judges. One table behind the values cell a script reads, the key a press lands on and
//   the sentence a refusal names, so the three cannot say different things.
enum class ViewportKey {
    Translate,
    Rotate,
    AxisX,
    AxisY,
    AxisZ,
    Cancel,
    Play,
    HandOver,
    Typing,
};

struct ViewportKeyName {
    ViewportKey key;
    const char *name;
};

const ViewportKeyName kTheViewportKeys[] = {
    {ViewportKey::Translate, "g"},     {ViewportKey::Rotate, "r"},      {ViewportKey::AxisX, "x"},
    {ViewportKey::AxisY, "y"},         {ViewportKey::AxisZ, "z"},       {ViewportKey::Cancel, "escape"},
    {ViewportKey::HandOver, "return"}, {ViewportKey::Play, "space"},    {ViewportKey::HandOver, "enter"},
    {ViewportKey::Typing, "0"},        {ViewportKey::Typing, "1"},      {ViewportKey::Typing, "2"},
    {ViewportKey::Typing, "3"},        {ViewportKey::Typing, "4"},      {ViewportKey::Typing, "5"},
    {ViewportKey::Typing, "6"},        {ViewportKey::Typing, "7"},      {ViewportKey::Typing, "8"},
    {ViewportKey::Typing, "9"},        {ViewportKey::Typing, "period"}, {ViewportKey::Typing, "decimal"},
    {ViewportKey::Typing, "minus"},    {ViewportKey::Typing, "plus"},   {ViewportKey::Typing, "backspace"},
};

bool a_viewport_key(const std::string &name, ViewportKey *out) {
    for (const ViewportKeyName &one : kTheViewportKeys) {
        if (name != one.name)
            continue;
        if (out != nullptr)
            *out = one.key;
        return true;
    }
    return false;
}

const char *viewport_key_name(ViewportKey key) {
    for (const ViewportKeyName &one : kTheViewportKeys) {
        if (one.key == key)
            return one.name;
    }
    return "";
}

std::vector<std::string> viewport_key_values() {
    std::vector<std::string> names;
    for (const auto &key : kTheViewportKeys)
        names.emplace_back(key.name);
    return names;
}

//   The three handles of each drag, one per letter: the axis a key locks a drag to is the handle of that drag that
//   stands on it.
values::GizmoHandle handle_along_axis(char axis, bool rotate) {
    if (axis == 'y')
        return rotate ? values::GizmoHandle::RotateY : values::GizmoHandle::TranslateY;
    if (axis == 'z')
        return rotate ? values::GizmoHandle::RotateZ : values::GizmoHandle::TranslateZ;
    return rotate ? values::GizmoHandle::RotateX : values::GizmoHandle::TranslateX;
}

//   Whether the bone the drag stands on turns around its own fixed axis: such a bone answers a turn in no other
//   direction, so a letter cannot lock a rotation of it to one.
bool selection_turns_around_a_fixed_axis(const EditData &edit, const View &view) {
    const ModelAsset *asset = gizmo_detail::standing_asset(edit, view);
    const int selected = view.selection().main_bone();
    if (asset == nullptr || selected < 0 || static_cast<std::size_t>(selected) >= asset->skeleton.bones.size())
        return false;
    return asset->skeleton.bones[static_cast<std::size_t>(selected)].has_fixed_axis;
}

int axis_index_of_handle(values::GizmoHandle handle) {
    switch (handle) {
    case values::GizmoHandle::TranslateX:
    case values::GizmoHandle::RotateX:
    case values::GizmoHandle::TranslateYZ:
        return 0;
    case values::GizmoHandle::TranslateY:
    case values::GizmoHandle::RotateY:
    case values::GizmoHandle::TranslateZX:
        return 1;
    case values::GizmoHandle::TranslateZ:
    case values::GizmoHandle::RotateZ:
    case values::GizmoHandle::TranslateXY:
        return 2;
    case values::GizmoHandle::TranslateView:
    case values::GizmoHandle::RotateView:
        return -1;
    }
    return -1;
}

bool an_axis_handle(values::GizmoHandle handle) {
    return handle == values::GizmoHandle::TranslateX || handle == values::GizmoHandle::TranslateY ||
           handle == values::GizmoHandle::TranslateZ || handle == values::GizmoHandle::RotateX ||
           handle == values::GizmoHandle::RotateY || handle == values::GizmoHandle::RotateZ;
}

bool an_exclusion_handle(values::GizmoHandle handle) {
    return handle == values::GizmoHandle::TranslateYZ || handle == values::GizmoHandle::TranslateZX ||
           handle == values::GizmoHandle::TranslateXY;
}

values::GizmoHandle exclusion_handle_for(char axis) {
    if (axis == 'x')
        return values::GizmoHandle::TranslateYZ;
    if (axis == 'y')
        return values::GizmoHandle::TranslateZX;
    return values::GizmoHandle::TranslateXY;
}

struct AxisSpecChoice {
    session::GizmoDragSpec spec;
    bool locked = false;
};

AxisSpecChoice next_axis_spec(const session::GizmoGesture &gesture, char axis, bool shift, bool rotates) {
    const session::GizmoDragSpec current = gesture.drag_spec;
    const int requested = axis == 'x' ? 0 : (axis == 'y' ? 1 : 2);
    const bool same_axis = axis_index_of_handle(current.handle) == requested;
    const session::GizmoDragSpec base{rotates ? values::GizmoHandle::RotateView : values::GizmoHandle::TranslateView,
                                      values::GizmoSpace::World, values::GizmoConstraint::View, 0.0f};
    AxisSpecChoice choice;
    if (!rotates && shift) {
        if (an_exclusion_handle(current.handle) && same_axis) {
            if (current.space == values::GizmoSpace::World) {
                choice.spec = session::GizmoDragSpec{exclusion_handle_for(axis), values::GizmoSpace::Local,
                                                     values::GizmoConstraint::Plane, 0.0f};
                choice.locked = true;
            } else {
                choice.spec = base;
                choice.locked = false;
            }
        } else {
            choice.spec = session::GizmoDragSpec{exclusion_handle_for(axis), values::GizmoSpace::World,
                                                 values::GizmoConstraint::Plane, 0.0f};
            choice.locked = true;
        }
        return choice;
    }
    if (an_axis_handle(current.handle) && current.constraint == values::GizmoConstraint::Axis && same_axis) {
        if (current.space == values::GizmoSpace::World) {
            choice.spec =
                session::GizmoDragSpec{current.handle, values::GizmoSpace::Local, values::GizmoConstraint::Axis, 0.0f};
            choice.locked = true;
        } else {
            choice.spec = base;
            choice.locked = false;
        }
        return choice;
    }
    choice.spec = session::GizmoDragSpec{handle_along_axis(axis, rotates), values::GizmoSpace::World,
                                         values::GizmoConstraint::Axis, 0.0f};
    choice.locked = true;
    return choice;
}

//   One navigation of the camera this view looks through. Free, that is the editor camera: the step is immediate and
//   the camera becomes the one the picture is drawn through. Attached, that is the scene camera: the step is held as
//   that camera's candidate framing, which camera_set_key lands as this frame's key.
void camera_navigated(const EditData &edit, View *view, bool pan, float dx, float dy, int height) {
    if (view->attached()) {
        const FrameIndex frame = frame_this_session_stands_on(edit, *view);
        CameraParameters camera = scene_camera_at(edit, *view, frame).camera;
        camera =
            pan ? values::scene_camera_pan(camera, dx, dy, height).camera : values::scene_camera_orbit(camera, dx, dy);
        GestureOverride candidate = view->candidate();
        GestureOverrideCamera entry;
        entry.held = true;
        entry.camera = camera;
        candidate.put_camera(entry);
        *view = session::write_candidate(*view, candidate);
        return;
    }
    //   The first gesture seats the editor camera on the framing the picture already had (this frame's scene camera),
    //   so the step is the gesture's own and the eye does not jump.
    const FrameIndex frame = frame_this_session_stands_on(edit, *view);
    EditorCamera camera = view->editor_camera().active ? view->editor_camera()
                                                       : editor_camera_from(scene_camera_at(edit, *view, frame).camera);
    if (pan)
        (void)editor_camera_pan(&camera, dx, dy, height);
    else
        (void)editor_camera_orbit(&camera, dx, dy);
    *view = session::write_editor_camera(*view, camera);
}

//   The phases this call takes: a wheel turns the view through the call that owns it, so it is not one of them.
const ViewPointerPhase kThePhases[] = {
    ViewPointerPhase::Press,
    ViewPointerPhase::Move,
    ViewPointerPhase::Release,
};

std::vector<std::string> phase_values() {
    std::vector<std::string> names;
    for (const ViewPointerPhase phase : kThePhases)
        names.push_back(view_pointer_phase_name(phase));
    return names;
}

bool a_phase_this_call_takes(std::string_view text, ViewPointerPhase *out) {
    for (const ViewPointerPhase phase : kThePhases) {
        if (text != view_pointer_phase_name(phase))
            continue;
        *out = phase;
        return true;
    }
    return false;
}

//   The buttons a pointer call may name, in the spelling a declaration lists them.
std::vector<std::string> button_values() { return param_values(kViewPointerButtonNames); }

//   The key every input of one beat's assembly is spelled into: the edit data the picture stands on, the view's own
//   picture projection, how far the world has moved, and the canvas the batch is laid out for. A world that took a step
//   hands over a picture the caller does not hold even when every cell of the view stands still.
std::string batch_key_of(const EditData &edit, const View &view, long long world_moves, const ViewportSite &site) {
    return TextBuilder()
        .literal(edit.identity().hex())
        .literal("/")
        .literal(view.picture_key().hex())
        .literal("/")
        .integer(world_moves)
        .literal("/")
        .integer(site.width)
        .literal("x")
        .integer(site.height)
        .take();
}

//   The batch this beat leaves for the front end that draws it, spelled from the view the beat walked.
BeatBatchSlot a_batch_of(const EditData &edit, const View &stepped, const ViewportSite &site, const std::string &key) {
    session::SessionSceneRequest request;
    request.width = site.width;
    request.height = site.height;
    request.overlay = stepped.overlay();
    //   The overlay belongs to the model the selection stands on, and the selection names it by its identity while
    //   assembly wants its position: the one door that turns the one into the other.
    const std::size_t selected = index_of_model(edit, stepped.selection().model_identity);
    request.selected_model = selected < edit.models() ? selected : 0;
    stepped.selection().bones.for_each([&](const BoneIndex bone) { request.selected_bones.push_back(bone); });
    request.selected_controller = stepped.selection().controller;
    request.main_bone = stepped.selection().main_bone();
    request.camera_selected = stepped.selection().on_scene_camera;
    BeatBatchSlot batch;
    batch.scene = session::assemble_viewport_scene(request, edit, stepped);
    if (!batch.scene.ok)
        return batch;
    batch.holds = true;
    batch.key = key;
    batch.site = site;
    batch.display = stepped.display();
    if (stepped.display().gizmo)
        batch.handles = handle_overlay_of(edit, stepped, static_cast<FrameIndex>(batch.scene.frame), site);
    return batch;
}

//   The one beat: the playback walks one frame, a stopped view carries the real-time world one frame on, and the batch
//   this frame stands on is assembled for the canvas the call names - unless the caller's own picture already holds it.
AnswerWith<View> beat_this_call_walks(const op::beat &params, ReportTo<BeatReport> output, const EditData &edit,
                                      const View &view, const session::EditStack &) {
    AnswerWith<View> answer;
    answer.view() = view;
    std::string no_canvas;
    const ViewportSite site = canvas_a_call_names(params, "beat", &no_canvas);
    if (!site.known()) {
        answer.refuse(no_canvas);
        return answer;
    }
    const View stepped = playback_beat(edit, view);
    const std::string walked = !view.playing() ? "idle" : (stepped.playing() ? "walked" : "stopped");
    answer.view() = stepped;
    //   A stop still runs the world: the real-time preview carries its world one frame on every beat, and the playback
    //   is the only beat that moves the cursor instead.
    WorldBeat advanced;
    if (!stepped.playing()) {
        const values::PhaseTimer advancing(values::Phase::RealTimeWorldAdvance);
        advanced = world_advances_one_beat(edit, stepped);
    }
    const long long world_moves = world_account().moves;
    const std::string batch_key = batch_key_of(edit, stepped, world_moves, site);
    const std::string held{params.held.value_or(std::string_view{})};
    const bool nothing_to_assemble = !held.empty() && held == batch_key;
    if (nothing_to_assemble) {
        values::phase_note_us(values::Phase::ViewportBeatSkipped, 0.0);
    } else {
        BeatBatchSlot batch = a_batch_of(edit, stepped, site, batch_key);
        if (!batch.holds) {
            answer.refuse(TextBuilder()
                              .literal("beat: refusing: this beat's batch was not assembled: ")
                              .literal(batch.scene.error)
                              .take());
            return answer;
        }
        derived_store().beat_batch = std::move(batch);
    }
    BeatReport facts;
    facts.beat = walked;
    facts.playing = stepped.playing();
    facts.world_advanced = advanced.advanced;
    facts.world_carried = advanced.carried;
    facts.world_moves = world_moves;
    facts.assembled = !nothing_to_assemble;
    facts.frame = static_cast<long long>(frame_this_session_stands_on(edit, stepped));
    facts.pixels = TextBuilder().integer(site.width).literal("x").integer(site.height).take();
    facts.batch_key = batch_key;
    output(std::move(facts));
    return answer;
}

//   One phase of a pointer at one pixel of the canvas the call names: a middle drag navigates the camera this view
//   looks through, and the left or the right button takes one step of the gizmo's own state machine.
AnswerWith<View> pointer_this_call_steps(const op::_pointer_step &params, ReportTo<PointerStepReport> output,
                                         const EditData &edit, const View &view, const session::EditStack &history) {
    AnswerWith<View> answer;
    answer.view() = view;
    const std::string_view spelled_phase{*params.phase};
    ViewPointerPhase phase = ViewPointerPhase::Press;
    if (!a_phase_this_call_takes(spelled_phase, &phase)) {
        answer.refuse(TextBuilder()
                          .literal("_pointer_step: refusing: '")
                          .literal(spelled_phase)
                          .literal("' is not a phase of a pointer (")
                          .literal(joined(phase_values(), ", "))
                          .literal("); nothing was done")
                          .take());
        return answer;
    }
    const std::string_view spelled_button{params.button.value_or(std::string_view{})};
    ViewPointerButton button = ViewPointerButton::Left;
    if (!spelled_button.empty() && !view_pointer_button_from(spelled_button, &button)) {
        answer.refuse(TextBuilder()
                          .literal("_pointer_step: refusing: '")
                          .literal(spelled_button)
                          .literal("' is not a button of a mouse (")
                          .literal(joined(button_values(), ", "))
                          .literal("); nothing was done")
                          .take());
        return answer;
    }
    std::string no_canvas;
    const ViewportSite site = canvas_a_call_names(params, "_pointer_step", &no_canvas);
    if (!site.known()) {
        answer.refuse(no_canvas);
        return answer;
    }
    //   A press or a release names the button it carries; a move carries none unless that button is still down, and a
    //   press that names none is the left one.
    const bool held = params.held.value_or(false);
    const double x = *params.x;
    const double y = *params.y;
    const bool shift = params.shift.value_or(false);
    std::optional<ViewPointerButton> carried;
    if (!spelled_button.empty())
        carried = button;
    if (phase == ViewPointerPhase::Move && !held)
        carried.reset();
    if (!carried && phase != ViewPointerPhase::Move)
        carried = ViewPointerButton::Left;
    const std::string phase_name{view_pointer_phase_name(phase)};
    if (carried == ViewPointerButton::Middle) {
        const session::GizmoGesture gesture = view.gesture();
        if (phase == ViewPointerPhase::Move && !gesture.pointer_held) {
            output(PointerStepReport{phase_name, true, false, 0, {}, 0.0, false, {}, true});
            return answer;
        }
        const float dx = static_cast<float>(x) - gesture.pointer_x;
        const float dy = static_cast<float>(y) - gesture.pointer_y;
        //   The anchor the drag stands on lives in the view's gesture cell: a press records it and moves nothing by
        //   itself, a move is the step away from it and advances it, a release lets it go.
        session::GizmoGesture dragged = gesture;
        dragged.pointer_held = phase == ViewPointerPhase::Press || (phase == ViewPointerPhase::Move && held);
        dragged.pointer_x = static_cast<float>(x);
        dragged.pointer_y = static_cast<float>(y);
        View landed = session::write_gesture(view, dragged);
        if (phase == ViewPointerPhase::Move)
            camera_navigated(edit, &landed, shift, dx, dy, site.height);
        answer.view() = landed;
        output(PointerStepReport{phase_name, true, false, 0, {}, 0.0, false, {}, true});
        return answer;
    }
    if (carried != ViewPointerButton::Left && carried != ViewPointerButton::Right &&
        !(phase == ViewPointerPhase::Move && held)) {
        output(PointerStepReport{phase_name, false, false, 0, {}, 0.0, false, {}, false});
        return answer;
    }
    GestureAt at;
    at.px = static_cast<float>(x);
    at.py = static_cast<float>(y);
    at.site = site;
    at.mode = params.ctrl.value_or(false) ? values::SelectMode::Add : values::SelectMode::Replace;
    at.ctrl = params.ctrl.value_or(false);
    at.shift = params.shift.value_or(false);
    at.alt = params.alt.value_or(false);
    const GizmoMachine &machine = gizmo_machine();
    GestureStep step;
    if (phase == ViewPointerPhase::Press && view.gesture().dragging) {
        //   A press while a drag runs does not pick a bone or grab a handle: the left button confirms the drag where the
        //   pose stands and the right one drops it.
        step = carried == ViewPointerButton::Right ? machine.gesture_is_cancelled(edit, view, history)
                                                   : machine.gesture_ends(at, edit, view, history);
    } else if (phase == ViewPointerPhase::Press) {
        //   A press is the one a mouse makes: a gizmo handle under the pointer is grabbed first, and a press that hits
        //   no handle picks. It never arms a drag of its own: the drag of the gizmo is the one a key began, and its
        //   progress comes from moves, not from a held button.
        GestureBegin begin;
        begin.at = at;
        begin.grab_mode = view.gesture().grab_mode;
        begin.grab_spec = view.gesture().grab_spec;
        begin.drag_spec = view.gesture().drag_spec;
        begin.grab_armed = !view.selection().empty() && [&machine, &at, &edit, &view] {
            const values::GizmoHandleHit hit = machine.handle_under_pointer(at, edit, view);
            return hit.ok && hit.hit;
        }();
        begin.drag_armed = false;
        step = machine.gesture_begins(begin, edit, view, history);
    } else if (phase == ViewPointerPhase::Move) {
        step = machine.gesture_moves(at, edit, view, history);
    } else {
        step = machine.gesture_ends(at, edit, view, history);
    }
    answer.view() = step.view;
    if (!step.ok && !step.problem.empty()) {
        answer.refuse(TextBuilder().literal("_pointer_step: ").literal(step.problem));
        return answer;
    }
    PointerStepReport report;
    report.phase = phase_name;
    report.camera = false;
    report.store_hit = step.store_hit;
    report.moved_bones = static_cast<long long>(step.moved_bones);
    report.axis = step.axis_name;
    report.amount = step.amount;
    report.snapped = step.snapped;
    report.controller = step.controller;
    report.moved_camera = step.moved_camera;
    report.feedback = step.feedback;
    output(std::move(report));
    return answer;
}

//   The pixel and the canvas a drag-opening key stands on, or the sentence a call that leaves one of them out is refused
//   with: a g or r drag begins at the pixel the pointer stood at, and a letter locks the drag that runs around that same
//   pixel, so a call that gives neither places the drag nowhere.
std::string a_drag_stands_on_a_pixel_of_a_canvas(const op::_drag_key &params, const std::string &key,
                                                 ViewportSite *site) {
    std::string no_canvas;
    *site = canvas_a_call_names(params, "_drag_key", &no_canvas);
    const bool pixel = static_cast<bool>(params.x) && static_cast<bool>(params.y);
    if (site->known() && pixel)
        return std::string();
    TextBuilder why;
    why.literal("_drag_key: refusing: the '")
        .literal(key)
        .literal("' drag stands on a pointer pixel of a canvas, and this call gives ");
    if (!pixel && !site->known())
        why.literal("no pixel (x and y) and no canvas (width and height)");
    else if (!pixel)
        why.literal("no pixel (x and y)");
    else
        why.literal("no canvas (width and height, a pair both greater than 0)");
    why.literal("; nothing was done");
    return why.take();
}

//   One key of the viewport's own key set: g and r open a drag on the pixel the pointer last stood at, x, y and z lock
//   the axis of the drag that runs, escape lets it go, space plays, and return is refused here because the key pose call
//   writes a candidate and this one never has.
AnswerWith<EditData, View> drag_key_this_call_types(const op::_drag_key &params, ReportTo<DragKeyReport> output,
                                                    const EditData &edit, const View &view,
                                                    const session::EditStack &history) {
    AnswerWith<EditData, View> answer;
    answer.edit() = edit;
    answer.view() = view;
    const std::string key{*params.key};
    ViewportKey pressed = ViewportKey::Translate;
    if (!a_viewport_key(key, &pressed)) {
        answer.refuse(TextBuilder()
                          .literal("_drag_key: refusing: '")
                          .literal(key)
                          .literal("' is not a key of this viewport (")
                          .literal(joined(viewport_key_values(), ", "))
                          .literal("); nothing was done")
                          .take());
        return answer;
    }
    const GizmoMachine &machine = gizmo_machine();
    if (pressed == ViewportKey::Translate || pressed == ViewportKey::Rotate) {
        ViewportSite site;
        const std::string refusal = a_drag_stands_on_a_pixel_of_a_canvas(params, key, &site);
        if (!refusal.empty()) {
            answer.refuse(refusal);
            return answer;
        }
        if (view.selection().main_bone() < 0 && view.selection().main_morph().empty() &&
            view.selection().controller.empty() && !view.selection().on_scene_camera) {
            answer.refuse(TextBuilder()
                              .literal("_drag_key: refusing: nothing is selected, so the '")
                              .literal(key)
                              .literal("' drag has no subject; nothing was done")
                              .take());
            return answer;
        }
        //   G and R are the two free drags: the subject follows the pointer in the view plane, and the handle is what
        //   says which of the two a drag is (a rotate handle is the only thing that turns it into a rotation). The drag
        //   stands on the pixel the pointer is at, never on the corner of the canvas: the ray it starts from is the one
        //   every later move is measured against.
        ModalDrag drag;
        drag.spec.space = values::GizmoSpace::World;
        drag.spec.constraint = values::GizmoConstraint::View;
        drag.spec.handle =
            pressed == ViewportKey::Translate ? values::GizmoHandle::TranslateView : values::GizmoHandle::RotateView;
        drag.site = site;
        drag.px = static_cast<float>(params.x.value_or(0.0));
        drag.py = static_cast<float>(params.y.value_or(0.0));
        //   A second g or r is the other drag, not a second one on top of the first: the begin takes the running drag
        //   back to the state it started on, so the state the last left press left is kept.
        const GestureStep step = machine.gesture_begins_a_modal_drag(drag, edit, view, history);
        answer.view() = step.view;
        DragKeyReport cells;
        cells.locked = false;
        cells.key = key;
        cells.drag = true;
        cells.gesture = pressed == ViewportKey::Translate ? "translate" : "rotate";
        cells.ok = step.ok;
        cells.feedback = step.feedback;
        output(std::move(cells));
        return answer;
    }
    if (pressed == ViewportKey::Cancel) {
        const GestureStep step = machine.gesture_is_cancelled(edit, view, history);
        answer.view() = step.view;
        DragKeyReport cells;
        cells.locked = false;
        cells.key = "escape";
        cells.cancelled = true;
        cells.candidate = step.view.candidate().holds();
        cells.feedback = step.feedback;
        output(std::move(cells));
        return answer;
    }
    if (pressed == ViewportKey::Play) {
        answer.view() = session::write_playback(view, !view.playing());
        DragKeyReport cells;
        cells.locked = false;
        cells.key = "space";
        cells.playing = true;
        cells.playing_now = !view.playing();
        output(std::move(cells));
        return answer;
    }
    if (pressed == ViewportKey::AxisX || pressed == ViewportKey::AxisY || pressed == ViewportKey::AxisZ) {
        const session::GizmoGesture &gesture = view.gesture();
        const bool rotates = values::gizmo_handle_is_rotate(gesture.drag_spec.handle);
        if (!gesture.dragging || !gesture.modal_dragging ||
            (rotates && selection_turns_around_a_fixed_axis(edit, view))) {
            DragKeyReport cells;
            cells.locked = false;
            cells.key = key;
            cells.axis_letter = true;
            if (gesture.dragging && gesture.modal_dragging && rotates &&
                selection_turns_around_a_fixed_axis(edit, view)) {
                session::GizmoGesture noted = gesture;
                noted.feedback.unavailable = "fixed axis only";
                answer.view() = session::write_gesture(view, noted);
                cells.feedback = noted.feedback;
            }
            output(std::move(cells));
            return answer;
        }
        ViewportSite site;
        const std::string refusal = a_drag_stands_on_a_pixel_of_a_canvas(params, key, &site);
        if (!refusal.empty()) {
            answer.refuse(refusal);
            return answer;
        }
        const AxisSpecChoice choice =
            next_axis_spec(gesture, viewport_key_name(pressed)[0], params.shift.value_or(false), rotates);
        ModalDrag drag;
        drag.spec = choice.spec;
        drag.site = site;
        drag.px = static_cast<float>(params.x.value_or(0.0));
        drag.py = static_cast<float>(params.y.value_or(0.0));
        const GestureStep step = machine.gesture_reconstrains_modal(drag, edit, view, history);
        answer.view() = step.view;
        DragKeyReport cells;
        cells.locked = false;
        cells.key = key;
        cells.drag = true;
        cells.axis_letter = true;
        cells.locked = choice.locked;
        cells.gesture = rotates ? "rotate" : "translate";
        cells.axis = key;
        cells.ok = step.ok;
        cells.feedback = step.feedback;
        output(std::move(cells));
        return answer;
    }
    if (pressed == ViewportKey::Typing) {
        if (!view.gesture().dragging) {
            DragKeyReport cells;
            cells.key = key;
            cells.ok = false;
            output(std::move(cells));
            return answer;
        }
        const GestureStep step = machine.gesture_types_a_key(key, edit, view, history);
        answer.view() = step.view;
        DragKeyReport cells;
        cells.key = key;
        cells.drag = true;
        cells.gesture = step.feedback.mode;
        cells.axis = step.feedback.axis_name;
        cells.ok = step.ok;
        cells.feedback = step.feedback;
        output(std::move(cells));
        if (!step.ok && !step.problem.empty()) {
            answer.refuse(TextBuilder().literal("_drag_key: ").literal(step.problem));
        }
        return answer;
    }
    if (pressed == ViewportKey::HandOver) {
        const session::GizmoGesture &gesture = view.gesture();
        if (gesture.dragging) {
            GestureAt at;
            at.px = static_cast<float>(params.x.value_or(gesture.drag_pointer_x));
            at.py = static_cast<float>(params.y.value_or(gesture.drag_pointer_y));
            at.site.width = static_cast<int>(params.width.value_or(gesture.drag_width));
            at.site.height = static_cast<int>(params.height.value_or(gesture.drag_height));
            const GestureStep step = machine.gesture_ends(at, edit, view, history);
            answer.view() = step.view;
            DragKeyReport cells;
            cells.key = key;
            cells.drag = true;
            cells.gesture = step.feedback.mode;
            cells.axis = step.feedback.axis_name;
            cells.ok = step.ok;
            cells.feedback = step.feedback;
            output(std::move(cells));
            if (!step.ok && !step.problem.empty())
                answer.refuse(TextBuilder().literal("_drag_key: ").literal(step.problem));
            return answer;
        }
        answer.refuse("_drag_key: refusing: the candidate pose is written by the key pose"
                      " call (keypose), not by this key: Return hands the key over and"
                      " writes nothing here; nothing was done");
        return answer;
    }
    return answer;
}

}

BeatBatchSlot take_beat_batch() {
    BeatBatchSlot &held = derived_store().beat_batch;
    BeatBatchSlot batch = std::move(held);
    held = BeatBatchSlot{};
    return batch;
}

void BeatReport::write(OperatorData data) const {
    data.key("beat").text(beat);
    data.key("playing").truth(playing);
    data.key("world_advanced").truth(world_advanced);
    data.key("world_carried").truth(world_carried);
    data.key("world_moves").integer(world_moves);
    data.key("assembled").truth(assembled);
    data.key("frame").integer(frame);
    data.key("pixels").text(pixels);
    data.key("batch_key").text(batch_key);
}

namespace {

void write_feedback_data(OperatorData data, const values::GizmoFeedback &feedback) {
    data.key("active").truth(feedback.active);
    data.key("modal").truth(feedback.modal);
    data.key("numeric").truth(feedback.numeric);
    data.key("numeric_text").text(feedback.numeric_text);
    data.key("mode").text(feedback.mode);
    data.key("space").text(feedback.space);
    data.key("constraint").text(feedback.constraint);
    data.key("handle").text(feedback.handle);
    data.key("axis_name").text(feedback.axis_name);
    data.key("axis_vector")
        .begin_array()
        .number(feedback.axis.x)
        .number(feedback.axis.y)
        .number(feedback.axis.z)
        .end_array();
    data.key("translation")
        .begin_array()
        .number(feedback.translation.x)
        .number(feedback.translation.y)
        .number(feedback.translation.z)
        .end_array();
    data.key("degrees").number(feedback.degrees);
    data.key("precision").truth(feedback.precision);
    data.key("snap_step").number(feedback.snap_step);
    data.key("selected_bones").integer(feedback.selected_bones);
    data.key("skipped_bones").integer(feedback.skipped_bones);
    data.key("unavailable").text(feedback.unavailable);
}

}

void PointerStepReport::write(OperatorData data) const {
    data.key("phase").text(phase);
    data.key("camera").truth(camera);
    data.key("store_hit").truth(store_hit);
    data.key("moved_bones").integer(moved_bones);
    data.key("axis").text(axis);
    data.key("amount").number(amount);
    data.key("snapped").truth(snapped);
    data.key("controller").text(controller);
    data.key("moved_camera").truth(moved_camera);
    write_feedback_data(data, feedback);
}

void DragKeyReport::write(OperatorData data) const {
    data.key("key").text(key);
    const OperatorData drag_data = data.when(drag || locked);
    drag_data.key("gesture").text(gesture);
    drag_data.key("ok").truth(ok);
    drag_data.key("amount").number(feedback.amount);
    drag_data.key("snapped").truth(feedback.snapped);
    drag_data.key("moved_bones").integer(feedback.moved_bones);
    data.when(cancelled).key("cancelled").truth(true);
    data.when(cancelled).key("candidate").truth(candidate);
    data.when(playing).key("playing").truth(playing_now);
    data.when(axis_letter).key("locked").truth(locked);
    data.when(locked).key("axis").text(axis);
    write_feedback_data(data, feedback);
}

std::vector<std::string> viewport_key_choices() { return viewport_key_values(); }
std::vector<std::string> view_pointer_phase_choices() { return phase_values(); }
std::vector<std::string> view_pointer_button_choices() { return button_values(); }

MMDM_BIND(
    beat, beat_this_call_walks, nullptr, declare_report<Report>,
    "hand the session one beat of the picture: walk the playback one frame, or carry the real-time world one frame on"
    " when the playback stands still, and assemble the batch of bytes this frame stands on for the canvas the call"
    " names. The assembled batch waits in this layer's store for the front end that draws it; a caller that already"
    " holds the batch this beat composes says so with held and nothing is assembled. Its data is the session's own"
    " facts: which way the beat went, whether the world advanced or was carried, how far it has moved, the frame this"
    " session stands on, the canvas, whether a batch was assembled, and the key that names that batch")

MMDM_BIND(
    _pointer_step, pointer_this_call_steps, nullptr, declare_report<Report>,
    "one phase of a pointer event at one pixel of the canvas the call names: a middle drag navigates the camera this"
    " view looks through, and the left or the right button takes one step of the gizmo's own state machine. The pixel"
    " and the canvas belong to whoever holds the widget, so both arrive as parameters and this call reads no widget."
    " Its data is the phase it was, whether it was the camera's step instead of the gizmo's, and the cells of the step"
    " the machine answered")

MMDM_BIND(
    _drag_key, drag_key_this_call_types, nullptr, declare_report<Report>,
    "type one key into the viewport and answer the view it left: g and r open a drag on the pixel the pointer last"
    " stood at, x, y and z cycle the running drag axis world, local and then free (shift excludes that axis), digits,"
    " period, decimal, minus, plus and backspace type an exact number into the drag, return or enter confirms it,"
    " escape lets it go and space plays. The pointer pixel and the canvas arrive as parameters, so this call reads no"
    " widget: a call that opens or retargets a drag without them is refused by name")

}
}
