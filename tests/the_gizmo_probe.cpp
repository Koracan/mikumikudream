#include "the_gizmo_probe.h"

#include "core/log_line.h"
#include "operators_next/gizmo_machine.h"
#include "operators_next/operator.h"
#include "operators_next/registry.h"
#include "operators_next/values.h"
#include "the_probe.h"

#include <string>

using mmdm::EditData;
using mmdm::operators::AnswerWith;
using mmdm::operators::Params;
using mmdm::session::EditStack;
using mmdm::session::View;

//   The three instrument calls that drive the gizmo machine's gesture: a pointer goes down, moves and lets go. They
//   are instrument-only doors: the machine computes, the answer carries the view, and the door lands it. No product
//   operator is registered by this ticket.
mmdm::operators::GestureAt the_pointer_of(const Params &params) {
    mmdm::operators::GestureAt at;
    at.px = static_cast<float>(std::stof(mmdm::operators::param_text(params, "px")));
    at.py = static_cast<float>(std::stof(mmdm::operators::param_text(params, "py")));
    at.site.width = std::stoi(mmdm::operators::param_text(params, "width"));
    at.site.height = std::stoi(mmdm::operators::param_text(params, "height"));
    return at;
}

AnswerWith<View> the_gesture_begins_here(const Params &params, const EditData &document, const View &view,
                                         const EditStack &history) {
    mmdm::operators::ModalDrag request;
    request.mode = mmdm::session::GizmoHandleMode::Translate;
    request.spec.handle = mmdm::session::GizmoHandle::TranslateX;
    request.spec.space = mmdm::session::GizmoSpace::World;
    request.spec.constraint = mmdm::session::GizmoConstraint::Axis;
    const mmdm::operators::GestureAt at = the_pointer_of(params);
    request.px = at.px;
    request.py = at.py;
    request.site = at.site;
    const mmdm::operators::GestureStep step =
        mmdm::operators::the_gizmo_machine().the_gesture_begins_a_modal_drag(request, document, view, history);
    AnswerWith<View> answer;
    answer.view() = step.view;
    answer.reading.shape = AnswerShape::Text;
    if (!step.ok) {
        answer.refuse(step.problem);
        answer.reading.text = step.problem;
        return answer;
    }
    const std::string message = "instrument: the gesture began on " + std::to_string(step.moved_bones) +
                                " bone(s), axis " + step.axis_name + "; it holds a drag and no candidate yet";
    answer.reading.text = message;
    answer.log.assign(1, mmdm::log_line(mmdm::LogLevel::Ok, message));
    return answer;
}

AnswerWith<View> the_gesture_moves_here(const Params &params, const EditData &document, const View &view,
                                        const EditStack &history) {
    const mmdm::operators::GestureStep step =
        mmdm::operators::the_gizmo_machine().the_gesture_moves(the_pointer_of(params), document, view, history);
    AnswerWith<View> answer;
    answer.view() = step.view;
    answer.reading.shape = AnswerShape::Text;
    if (!step.ok) {
        answer.refuse(step.problem);
        answer.reading.text = step.problem;
        return answer;
    }
    const std::string message =
        "instrument: the drag moved " + std::to_string(step.moved_bones) + " bone(s) along " + step.axis_name +
        " by " + std::to_string(step.amount) + (step.store_hit ? " (the store answered the step)" : " (computed)");
    answer.reading.text = message;
    answer.log.assign(1, mmdm::log_line(mmdm::LogLevel::Ok, message));
    return answer;
}

AnswerWith<View> the_gesture_ends_here(const Params &params, const EditData &document, const View &view,
                                       const EditStack &history) {
    const mmdm::operators::GestureStep step =
        mmdm::operators::the_gizmo_machine().the_gesture_ends(the_pointer_of(params), document, view, history);
    AnswerWith<View> answer;
    answer.view() = step.view;
    answer.reading.shape = AnswerShape::Text;
    if (!step.ok) {
        answer.refuse(step.problem);
        answer.reading.text = step.problem;
        return answer;
    }
    const std::string message = "instrument: the drag ended and the " + std::to_string(step.moved_bones) +
                                " bone(s) it moved are still held as a candidate";
    answer.reading.text = message;
    answer.log.assign(1, mmdm::log_line(mmdm::LogLevel::Ok, message));
    return answer;
}


void register_the_gizmo_doors() {
    mmdm::operators::Operator the_gesture_begin{"instrument_begin_the_gesture",
                                                       mmdm::operators::OperatorVisibility::Internal};
    the_gesture_begin.set_the_implementation(the_gesture_begins_here);
    the_gesture_begin.summary = "the instrument's own begin of a gizmo drag";
    the_gesture_begin.params = {
        mmdm::operators::OperatorParam{"px", true, "pointer x in widget pixels", "", mmdm::operators::ParamType::Number,
                                       false},
        mmdm::operators::OperatorParam{"py", true, "pointer y in widget pixels", "", mmdm::operators::ParamType::Number,
                                       false},
        mmdm::operators::OperatorParam{"width", true, "the widget width in pixels", "",
                                       mmdm::operators::ParamType::Integer, false},
        mmdm::operators::OperatorParam{"height", true, "the widget height in pixels", "",
                                       mmdm::operators::ParamType::Integer, false}};
    mmdm::operators::add_operator(the_gesture_begin);

    mmdm::operators::Operator the_gesture_move{"instrument_move_the_gesture",
                                               mmdm::operators::OperatorVisibility::Internal};
    the_gesture_move.set_the_implementation(the_gesture_moves_here);
    the_gesture_move.summary = "the instrument's own move of a gizmo drag";
    the_gesture_move.params = the_gesture_begin.params;
    mmdm::operators::add_operator(the_gesture_move);

    mmdm::operators::Operator the_gesture_end{"instrument_end_the_gesture",
                                              mmdm::operators::OperatorVisibility::Internal};
    the_gesture_end.set_the_implementation(the_gesture_ends_here);
    the_gesture_end.summary = "the instrument's own end of a gizmo drag";
    the_gesture_end.params = the_gesture_begin.params;
    mmdm::operators::add_operator(the_gesture_end);

}

//   The gizmo probe: a drag begins, moves, replays the same pointer position, lets go, and its candidate dies. The
//   identities are read as "did it move", never as a fixed value: this is the ticket that moves the gesture machine, so
//   every view cell under it can move. The store's gesture cell is the one cache the replay reads: the same drag inputs
//   at the same frame with the same pointer are one hit, and the pose the store holds is not evaluated again either.
void probe_the_gizmo(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("gizmo", host.the_session());

    for (const char *name : {"instrument_begin_the_gesture", "instrument_move_the_gesture",
                             "instrument_end_the_gesture"}) {
        const mmdm::operators::Operator *registered = mmdm::operators::Registry::instance().find(name);
        const bool there = registered != nullptr;
        const mmdm::operators::Writes face = there ? registered->declaration.writes : mmdm::operators::Writes{};
        std::printf("face name=%s document=%s view=%s history=%s\n", name, yes_no(face.document), yes_no(face.view),
                    yes_no(face.history));
        probe.check(there && !face.document && face.view && !face.history,
                    std::string("the face of '") + name + "' writes the view and nothing else");
    }

    Params the_session;
    the_session["start"] = "0";
    the_session["end"] = "30";
    probe.ask_with(host, "open_session", the_session);
    Params the_model_file;
    the_model_file["path"] = "assets/fixtures/arms-without-ik.pmx";
    const OperatorResult added = probe.ask_with(host, "add_model", the_model_file);
    const std::string model = mmdm::operators::the_model_identity_cell(host.the_session().edit(), 0);
    Params the_bone;
    the_bone["index"] = "0";
    the_bone["model"] = model;
    probe.ask_with(host, "select_bone", the_bone);
    std::printf("step=%d gizmo when=standing models=%zu bone=%d identity=%s\n", probe.next_step(),
                host.the_session().edit().models(), host.the_session().view().selection().main_bone(),
                model.c_str());
    probe.check(added.ok && host.the_session().edit().models() == 1 &&
                    host.the_session().view().selection().main_bone() == 0,
                "the model and the bone this probe drags are in the scene and the selection");

    const std::string view_before = host.the_session().view().identity().hex();
    const std::string picture_before = host.the_session().view().picture_key().hex();
    const std::string edit_before = host.the_session().edit().identity().hex();
    std::printf("step=%d gizmo when=before view_identity=%s picture_key=%s edit_identity=%s\n", probe.next_step(),
                view_before.c_str(), picture_before.c_str(), edit_before.c_str());

    Params the_begin;
    the_begin["px"] = "400";
    the_begin["py"] = "300";
    the_begin["width"] = "800";
    the_begin["height"] = "600";
    const OperatorResult began = probe.ask_with(host, "instrument_begin_the_gesture", the_begin);
    const View &after_begin = host.the_session().view();
    const std::string after_begin_identity = after_begin.identity().hex();
    const std::string after_begin_picture = after_begin.picture_key().hex();
    std::printf("step=%d gizmo when=begun ok=%s dragging=%s drag_bones=%zu frame=%d view_moved=%s"
                " picture_moved=%s edit_same=%s\n",
                probe.next_step(), yes_no(began.ok), yes_no(after_begin.gesture().dragging),
                after_begin.gesture().drag_bones.size(), after_begin.gesture().frame,
                yes_no(after_begin_identity != view_before), yes_no(after_begin_picture != picture_before),
                yes_no(host.the_session().edit().identity().hex() == edit_before));
    probe.check(began.ok && after_begin.gesture().dragging && !after_begin.gesture().drag_bones.empty(),
                "the pointer went down and the gesture cell holds the drag it began");
    probe.check(after_begin_picture != picture_before,
                "the gesture landed in the view's cell: the picture key that draws it moved");
    probe.check(after_begin_identity == view_before,
                "a gesture-only write leaves the root identity where it stood: the gesture is not one of its cells");
    probe.check(host.the_session().edit().identity().hex() == edit_before,
                "beginning a drag wrote no edit data, byte for byte");

    Params the_move = the_begin;
    the_move["px"] = "460";
    const OperatorResult moved = probe.ask_with(host, "instrument_move_the_gesture", the_move);
    const View &after_move = host.the_session().view();
    const std::string after_move_identity = after_move.identity().hex();
    const mmdm::operators::DerivedStore &store = mmdm::operators::the_derived_store();
    const long long builds_after_the_move = store.gesture.builds;
    const long long rig_changes_after_the_move = store.rig.changes;
    std::printf("step=%d gizmo when=moved ok=%s group=%zu candidate_bones=%zu view_moved=%s edit_same=%s"
                " store_builds=%lld store_hits=%lld rig_changes=%lld\n",
                probe.next_step(), yes_no(moved.ok), after_move.gesture().group.size(),
                after_move.candidate().bones.size(), yes_no(after_move_identity != view_before),
                yes_no(host.the_session().edit().identity().hex() == edit_before), builds_after_the_move,
                store.gesture.hits, rig_changes_after_the_move);
    probe.check(moved.ok && !after_move.gesture().group.empty() && !after_move.candidate().bones.empty(),
                "the move computed the key-space group and the candidate pose it holds");
    probe.check(after_move_identity != view_before,
                "the move wrote a candidate into the view, and the root identity names the candidate");
    probe.check(host.the_session().edit().identity().hex() == edit_before,
                "the move wrote no edit data: a candidate is a gesture override, not a key");
    probe.check(builds_after_the_move == 1 && store.gesture.hits == 0,
                "the first move computed the gesture step once and held it in the store");

    const long long hits_before_the_replay = store.gesture.hits;
    const long long rig_changes_before_the_replay = store.rig.changes;
    const OperatorResult replayed = probe.ask_with(host, "instrument_move_the_gesture", the_move);
    std::printf("step=%d gizmo when=replayed ok=%s hit=%s store_builds=%lld store_hits=%lld rig_changes=%lld"
                " view_moved=%s\n",
                probe.next_step(), yes_no(replayed.ok), yes_no(store.gesture.hit), store.gesture.builds,
                store.gesture.hits, store.rig.changes,
                yes_no(host.the_session().view().identity().hex() != after_move_identity));
    probe.check(replayed.ok && store.gesture.hit && store.gesture.builds == builds_after_the_move &&
                    store.gesture.hits == hits_before_the_replay + 1,
                "the same drag at the same pointer position was answered by the store's one gesture cell: hit=yes");
    probe.check(store.rig.changes == rig_changes_before_the_replay,
                "the replay did not recompute the pose either: the candidate did not move the frame key");

    const OperatorResult ended = probe.ask_with(host, "instrument_end_the_gesture", the_move);
    const View &after_end = host.the_session().view();
    const std::string after_end_identity = after_end.identity().hex();
    std::printf("step=%d gizmo when=ended ok=%s dragging=%s candidate_still_held=%s group=%zu edit_same=%s"
                " view_moved=%s\n",
                probe.next_step(), yes_no(ended.ok), yes_no(after_end.gesture().dragging),
                yes_no(!after_end.candidate().bones.empty()), after_end.gesture().group.size(),
                yes_no(host.the_session().edit().identity().hex() == edit_before),
                yes_no(after_end_identity != after_move_identity));
    probe.check(ended.ok && !after_end.gesture().dragging && !after_end.candidate().bones.empty(),
                "the release ended the drag and kept the candidate, as the old tree's release did");
    probe.check(host.the_session().edit().identity().hex() == edit_before,
                "the release wrote no edit data: the candidate is still a gesture override");
    probe.check(after_end_identity == after_move_identity,
                "the release moved no cell the root identity names");

    const OperatorResult discarded = probe.ask(host, "discard_candidate_pose");
    const View &after_discard = host.the_session().view();
    const std::string after_discard_identity = after_discard.identity().hex();
    std::printf("step=%d gizmo when=discarded ok=%s candidate_bones=%zu group=%zu dragging=%s seed_bone=%d"
                " edit_same=%s view_moved=%s\n",
                probe.next_step(), yes_no(discarded.ok), after_discard.candidate().bones.size(),
                after_discard.gesture().group.size(), yes_no(after_discard.gesture().dragging),
                after_discard.gesture().candidate_seed_bone,
                yes_no(host.the_session().edit().identity().hex() == edit_before),
                yes_no(after_discard_identity != after_end_identity));
    probe.check(discarded.ok && after_discard.candidate().bones.empty() && after_discard.gesture().group.empty() &&
                    !after_discard.gesture().dragging && after_discard.gesture().candidate_seed_bone == -1,
                "discard_candidate_pose dropped the candidate and the drag cells with it: the gesture cell is empty");
    probe.check(host.the_session().edit().identity().hex() == edit_before,
                "dropping the candidate wrote no edit data either");
    probe.check(after_discard_identity != after_end_identity,
                "dropping the candidate moved the root identity: the candidate is one of its cells");

    const std::string view_before_the_refusal = after_discard.identity().hex();
    const OperatorResult refused = probe.ask_with(host, "instrument_move_the_gesture", the_move);
    std::printf("step=%d gizmo when=moved-with-no-drag refused=%s says-no-drag=%s view_same=%s\n",
                probe.next_step(), yes_no(refused.refused),
                yes_no(refused.refusal.find("no drag is in progress") != std::string::npos),
                yes_no(host.the_session().view().identity().hex() == view_before_the_refusal));
    probe.check(refused.refused && refused.refusal.find("no drag is in progress") != std::string::npos,
                "a move with no drag in progress is refused by name");
    probe.check(host.the_session().view().identity().hex() == view_before_the_refusal,
                "the refusal left the view where it stood");

    //   The two rules the machine carries besides the gesture: which chain a grabbed IK bone would take over, and the
    //   fold a controller graph would ask for. This model carries no graph, so both are read as the refusal they are,
    //   and neither answer moves the edit data.
    const EditData &standing = host.the_session().edit();
    const mmdm::ModelAsset *asset = mmdm::operators::the_asset_of(standing, 0);
    const std::string bone_name = asset != nullptr && !asset->skeleton.bones.empty() ? asset->skeleton.bones[0].name : "";
    const mmdm::operators::TakeoverSubject subject =
        mmdm::operators::the_gizmo_machine().the_takeover_subject_of(standing, 0, bone_name, 0);
    std::printf("step=%d gizmo when=takeover-subject bone=%s is_ik=%s graph_chain=%s ik_on=%s\n", probe.next_step(),
                bone_name.c_str(), yes_no(subject.is_ik_bone), yes_no(subject.is_graph_chain),
                yes_no(subject.ik_on_at_frame));
    probe.check(!subject.is_graph_chain,
                "a model that carries no constraint graph has no chain a grabbed IK bone could take over");

    mmdm::operators::TakeoverRequest the_takeover;
    the_takeover.model = 0;
    the_takeover.chain = bone_name;
    the_takeover.frame = 0;
    const mmdm::operators::TakeoverStep taken =
        mmdm::operators::the_gizmo_machine().the_frame_is_taken_over(the_takeover, standing,
                                                                     host.the_session().view());
    std::printf("step=%d gizmo when=takeover ok=%s refused=%s says-no-chain=%s edit_same=%s\n", probe.next_step(),
                yes_no(taken.ok), yes_no(taken.refused),
                yes_no(taken.problem.find("no chain in this constraint graph matches") != std::string::npos),
                yes_no(taken.edit.identity().hex() == standing.identity().hex()));
    probe.check(taken.refused && taken.problem.find("no chain in this constraint graph matches") != std::string::npos,
                "IK takeover refuses a chain this model's graph does not carry, and names the graph it did read");
    probe.check(taken.edit.identity().hex() == standing.identity().hex(),
                "a refused takeover wrote no edit data");

    const mmdm::operators::ControllerFold fold =
        mmdm::operators::the_gizmo_machine().the_controllers_are_collapsed(0, standing);
    std::printf("step=%d gizmo when=collapse ok=%s changed=%s says-no-graph=%s edit_same=%s\n", probe.next_step(),
                yes_no(fold.ok), yes_no(fold.changed),
                yes_no(fold.problem.find("no constraint graph") != std::string::npos),
                yes_no(fold.edit.identity().hex() == standing.identity().hex()));
    probe.check(!fold.ok && !fold.changed && fold.problem.find("no constraint graph") != std::string::npos,
                "the controller fold refuses a session whose model carries no graph, and names what to build first");
    probe.check(fold.edit.identity().hex() == standing.identity().hex(),
                "a refused fold wrote no edit data");

    probe.say_done("gizmo");
}

