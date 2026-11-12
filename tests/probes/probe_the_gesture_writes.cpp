#include "probe_the_gesture_writes.h"

#include "core/edit_data.h"
#include "core/edit_data_write.h"
#include "core/log_line.h"
#include "eval/ik_cli_text.h"
#include "eval/ik_constraint_graph.h"
#include "operators_next/answer.h"
#include "operators_next/derived_store.h"
#include "operators_next/door.h"
#include "operators_next/gizmo_machine_detail.h"
#include "operators_next/operator.h"
#include "operators_next/registry.h"
#include "operators_next/values.h"
#include "session_next/selection.h"
#include "session/the_answer.h"
#include "probe.h"

#include <algorithm>
#include <cstddef>
#include <cstdio>
#include <string>
#include <vector>

using mmdm::BoneIndex;
using mmdm::ControllerKeyWrite;
using mmdm::EditData;
using mmdm::FrameIndex;
using mmdm::GraphWrite;
using mmdm::IkConstraint;
using mmdm::IkConstraintGraph;
using mmdm::IkConstraintLink;
using mmdm::IkConstraintSource;
using mmdm::IkGoalKind;
using mmdm::ModelAsset;
using mmdm::Vec3;
using mmdm::Vec4;
using mmdm::operators::AnswerWith;
using mmdm::operators::OperatorResult;
using mmdm::operators::Params;
using mmdm::session::EditStack;
using mmdm::session::View;

namespace {

//   The instrument's own write of the two cells the two rules read: a constraint graph on the model this call names, and
//   (when the call names one) a controller track whose one key drives that graph on one frame. The graph is the
//   document's own cell and the track is the motion's, so both go through the write doors and one answer is one step.
AnswerWith<EditData> the_controllers_are_set_up_here(const Params &params, const EditData &edit, const View &view,
                                                     const EditStack &) {
    AnswerWith<EditData> answer;
    answer.reading.shape = AnswerShape::Text;
    std::size_t model = 0;
    std::string why;
    if (!mmdm::operators::the_model_a_call_names(edit, view, true, mmdm::operators::param_text(params, "model"), &model,
                                                 &why))
        return mmdm::operators::keep_the_document(std::move(answer), edit, "instrument: " + why);
    GraphWrite graph;
    graph.model = model;
    graph.present = true;
    graph.text = mmdm::operators::param_text(params, "graph");
    graph.source = "instrument";
    graph.origin = "instrument";
    std::string problem;
    EditData landed = mmdm::write_the_graph(edit, graph, nullptr, &problem);
    if (!problem.empty())
        return mmdm::operators::keep_the_document(std::move(answer), edit,
                                                  "instrument: the graph was refused: " + problem);
    const std::string controller = mmdm::operators::param_text(params, "controller");
    if (!controller.empty()) {
        Vec3 rest;
        std::string unread;
        if (!mmdm::ik_parse_triple(mmdm::operators::param_text(params, "rest"), rest, unread))
            return mmdm::operators::keep_the_document(std::move(answer), edit,
                                                      "instrument: --rest needs x,y,z (" + unread + ")");
        int frame = 0;
        (void)mmdm::operators::param_integer(params, "instrument_set_up_the_controllers", "frame", &frame);
        ControllerKeyWrite key;
        key.model = model;
        key.name = controller;
        key.has_track = true;
        key.rest = rest;
        key.frame = static_cast<FrameIndex>(frame);
        key.has_key = true;
        key.key.frame = static_cast<FrameIndex>(frame);
        key.key.rotation = Vec4{0.0f, 0.0f, 0.0f, 1.0f};
        landed = mmdm::write_a_controller_key(landed, key, nullptr, nullptr, &problem);
        if (!problem.empty())
            return mmdm::operators::keep_the_document(std::move(answer), edit,
                                                      "instrument: the controller was refused: " + problem);
    }
    answer.edit() = std::move(landed);
    const std::string message = "instrument: the graph and the controller track are the value's, and the frames the"
                                " graph drives are the ones its controller carries keys on";
    answer.reading.text = message;
    answer.log.assign(1, mmdm::log_line(mmdm::LogLevel::Ok, message));
    return answer;
}

//   The chain one bone hangs from, root first: the links a constraint names, read off the skeleton's own parents instead
//   of a list of names, so the same builder works on any fixture.
std::vector<BoneIndex> the_chain_ending_at(const mmdm::DeformSkeleton &skeleton, BoneIndex end) {
    std::vector<BoneIndex> chain;
    for (BoneIndex walk = end; walk >= 0 && chain.size() <= skeleton.bones.size();
         walk = skeleton.bones[static_cast<std::size_t>(walk)].parent)
        chain.push_back(walk);
    std::reverse(chain.begin(), chain.end());
    return chain;
}

//   The graph text one rule reads: the chain this model's bones make, ending at its last bone, whose goal is either a
//   controller of the motion's own or one of the model's IK bones. The probe writes it because a graph is the document's
//   cell and no product operator has to exist for the two rules to be read.
std::string the_graph_text(const ModelAsset &asset, IkGoalKind goal, const std::string &controller) {
    const mmdm::DeformSkeleton &skeleton = asset.skeleton;
    IkConstraintGraph graph;
    mmdm::ik_constraint_graph_capture_model(graph, skeleton, asset.name);
    IkConstraint constraint;
    constraint.name = "chain";
    constraint.end_bone = static_cast<BoneIndex>(skeleton.bones.size() - 1);
    constraint.end_name = skeleton.bones.back().name;
    for (BoneIndex bone : the_chain_ending_at(skeleton, constraint.end_bone)) {
        IkConstraintLink link;
        link.bone = bone;
        link.bone_name = skeleton.bones[static_cast<std::size_t>(bone)].name;
        constraint.links.push_back(link);
    }
    constraint.goal_kind = goal;
    if (goal == IkGoalKind::kController) {
        constraint.goal_controller = controller;
        constraint.source = IkConstraintSource::kController;
    } else {
        constraint.goal_bone = skeleton.find(controller);
        constraint.goal_bone_name = controller;
        constraint.source = IkConstraintSource::kModel;
    }
    graph.constraints.push_back(constraint);
    return mmdm::ik_constraint_graph_to_text(graph);
}

std::string the_name_of(const ModelAsset &asset, BoneIndex bone) {
    if (bone < 0 || static_cast<std::size_t>(bone) >= asset.skeleton.bones.size())
        return std::string("(none)");
    return asset.skeleton.bones[static_cast<std::size_t>(bone)].name;
}

BoneIndex the_first_ik_bone(const mmdm::DeformSkeleton &skeleton) {
    for (std::size_t at = 0; at < skeleton.bones.size(); at++) {
        if (skeleton.bones[at].ik.enabled)
            return static_cast<BoneIndex>(at);
    }
    return -1;
}

//   The first bone a translate gesture applies to: a drag is only a drag when the bone's own bits let it be moved, and
//   the fixture's first bone is not necessarily one of those.
BoneIndex the_first_bone_a_drag_moves(const mmdm::DeformSkeleton &skeleton) {
    for (std::size_t at = 0; at < skeleton.bones.size(); at++) {
        if (mmdm::session::the_gesture_applies_to(skeleton.bones[at], false))
            return static_cast<BoneIndex>(at);
    }
    return -1;
}

Params the_pointer(float px, float py) {
    Params pointer;
    pointer["px"] = std::to_string(px);
    pointer["py"] = std::to_string(py);
    pointer["width"] = "800";
    pointer["height"] = "600";
    return pointer;
}

//   One write read the whole way round: the edit data moved, the view moved when the call dropped the candidate it held,
//   the history cell stood still, and one undo takes the value back. The call is made inside a scope of its own so the
//   history cell is read while the scope that will push the step is still open: the operator wrote two cells and the step
//   is the scope's, and the two facts are read apart.
struct WholeWrite {
    OperatorResult answer;
    bool edit_moved = false;
    bool view_moved = false;
    bool history_still = false;
    bool back_after_one_undo = false;
};

WholeWrite the_write_read_whole(Probe &probe, mmdm::host::SessionHost &host, const char *name, const Params &params) {
    WholeWrite step;
    const std::string edit_before = host.the_session().edit().identity().hex();
    const std::string view_before = host.the_session().view().identity().hex();
    const std::string history_before = host.the_session().history().history_cell_identity().hex();
    {
        mmdm::operators::OperatorDoor::Scope the_script;
        step.answer = probe.ask_with(host, name, params);
        step.history_still = host.the_session().history().history_cell_identity().hex() == history_before;
    }
    step.edit_moved = host.the_session().edit().identity().hex() != edit_before;
    step.view_moved = host.the_session().view().identity().hex() != view_before;
    probe.ask(host, "undo");
    step.back_after_one_undo = host.the_session().edit().identity().hex() == edit_before;
    return step;
}

}

void register_the_gesture_writes_doors() {
    mmdm::operators::Operator the_set_up{"instrument_set_up_the_controllers",
                                         mmdm::operators::OperatorVisibility::Internal};
    the_set_up.set_the_implementation(the_controllers_are_set_up_here);
    the_set_up.summary = "the instrument's own write of a model's constraint graph and of a controller track";
    the_set_up.params = {
        mmdm::operators::OperatorParam{"model", true, "the model whose graph is written", "",
                                       mmdm::operators::ParamType::Text, false},
        mmdm::operators::OperatorParam{"graph", true, "the graph text", "", mmdm::operators::ParamType::Text, false},
        mmdm::operators::OperatorParam{"controller", false, "the controller track written, empty for none", "",
                                       mmdm::operators::ParamType::Text, false},
        mmdm::operators::OperatorParam{"rest", false, "x,y,z: where that controller was captured, in its parent's space",
                                       "", mmdm::operators::ParamType::Numbers, false},
        mmdm::operators::OperatorParam{"frame", false, "the frame its one key stands on", "",
                                       mmdm::operators::ParamType::Integer, false}};
    mmdm::operators::add_operator(the_set_up);
}

//   The gesture writes: the five calls that land a gesture's number in the three values. One host of its own, one project
//   with the chain fixture in it, and one more model for the two rules whose subject is a model's own IK. Every call is
//   read on its own cells - the edit data moved, the view moved when the candidate it held was dropped, the history cell
//   did not - and every step is taken back with one undo and read again, so "one call is one step" is a reading and not
//   a claim.
void probe_the_gesture_writes(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("gesture-writes", host.the_session());

    struct Face {
        const char *name;
        bool view;
    };
    for (const Face &one : {Face{"edit_pose", true}, Face{"edit_camera", true}, Face{"edit_morph", true},
                            Face{"ik_takeover", false}, Face{"collapse_controllers", false}}) {
        const mmdm::operators::Operator *registered = mmdm::operators::Registry::instance().find(one.name);
        const bool there = registered != nullptr;
        const mmdm::operators::Writes face = there ? registered->declaration.writes : mmdm::operators::Writes{};
        std::printf("face name=%s document=%s view=%s history=%s\n", one.name, yes_no(face.document),
                    yes_no(face.view), yes_no(face.history));
        probe.check(there && face.document && face.view == one.view && !face.history,
                    std::string("the face of '") + one.name + "' writes " +
                        (one.view ? "the edit data and the view, and no history" : "the edit data and nothing else"));
    }

    probe.ask(host, "new_project");
    Params the_shape;
    the_shape["start"] = "0";
    the_shape["end"] = "30";
    probe.ask_with(host, "open_session", the_shape);
    Params the_character;
    the_character["path"] = "assets/fixtures/chain-hang.pmx";
    probe.ask_with(host, "add_model", the_character);
    const std::string chain_model = mmdm::operators::the_model_identity_cell(host.the_session().edit(), 0);
    const ModelAsset *chain_asset = mmdm::operators::the_asset_of(host.the_session().edit(), 0);
    const BoneIndex dragged = chain_asset == nullptr ? -1 : the_first_bone_a_drag_moves(chain_asset->skeleton);
    Params the_model_row;
    the_model_row["row"] = mmdm::session::RowIdentity{mmdm::session::RowKind::Model, 0, std::string(), 0}.text();
    probe.ask_with(host, "select_row", the_model_row);
    std::printf("step=%d gesture when=standing models=%zu model=%s bone=%d morphs=%zu\n", probe.next_step(),
                host.the_session().edit().models(), chain_model.c_str(), dragged,
                chain_asset == nullptr ? 0 : chain_asset->morphs.size());
    probe.check(host.the_session().edit().models() == 1 && dragged >= 0 && chain_asset != nullptr &&
                    !chain_asset->morphs.empty(),
                "the fixture this probe writes on is in the scene, with a bone a drag moves and a morph");

    //   A pose number with the model selected and no bone: refused by name, and nothing of the three values moved. This
    //   is the reading taken before any drag has begun.
    const std::string edit_at_start = host.the_session().edit().identity().hex();
    const std::string view_at_start = host.the_session().view().identity().hex();
    Params the_pose_number;
    the_pose_number["component"] = "px";
    the_pose_number["value"] = "1.5";
    const OperatorResult no_bone = probe.ask_with(host, "edit_pose", the_pose_number);
    std::printf("step=%d gesture when=refused-edit_pose-no-bone refused=%s says-no-bone=%s edit_same=%s view_same=%s"
                " refusal=\"%s\"\n",
                probe.next_step(), yes_no(no_bone.refused),
                yes_no(no_bone.refusal.find("NO BONE IS SELECTED YET") != std::string::npos),
                yes_no(host.the_session().edit().identity().hex() == edit_at_start),
                yes_no(host.the_session().view().identity().hex() == view_at_start), no_bone.refusal.c_str());
    probe.check(no_bone.refused && no_bone.refusal.find("NO BONE IS SELECTED YET") != std::string::npos,
                "edit_pose with no bone selected is refused by name, before any drag has begun");
    probe.check(host.the_session().edit().identity().hex() == edit_at_start &&
                    host.the_session().view().identity().hex() == view_at_start,
                "that refusal left the edit data and the view where they stood");

    Params the_bone;
    the_bone["index"] = std::to_string(static_cast<int>(dragged));
    the_bone["model"] = chain_model;
    probe.ask_with(host, "select_bone", the_bone);

    //   A component that is not one of the seven: refused by name too, and read after a bone is selected so the two
    //   by-name refusals of the same call are told apart.
    Params the_bad_component = the_pose_number;
    the_bad_component["component"] = "not_a_component";
    const std::string edit_before_the_component = host.the_session().edit().identity().hex();
    const OperatorResult bad_component = probe.ask_with(host, "edit_pose", the_bad_component);
    std::printf("step=%d gesture when=refused-edit_pose-component refused=%s says-not-a-component=%s edit_same=%s"
                " refusal=\"%s\"\n",
                probe.next_step(), yes_no(bad_component.refused),
                yes_no(bad_component.refusal.find("that is not a pose component") != std::string::npos),
                yes_no(host.the_session().edit().identity().hex() == edit_before_the_component),
                bad_component.refusal.c_str());
    probe.check(bad_component.refused &&
                    bad_component.refusal.find("that is not a pose component") != std::string::npos,
                "edit_pose refuses a name that is not one of the seven components");
    probe.check(host.the_session().edit().identity().hex() == edit_before_the_component,
                "the component refusal wrote no edit data");

    //   The drag, begun and moved and let go through the instrument's own three doors: after the move the view holds the
    //   candidate the commit is about to drop.
    const OperatorResult began = probe.ask_with(host, "instrument_begin_the_gesture", the_pointer(400.0f, 300.0f));
    const OperatorResult moved = probe.ask_with(host, "instrument_move_the_gesture", the_pointer(460.0f, 300.0f));
    const OperatorResult ended = probe.ask_with(host, "instrument_end_the_gesture", the_pointer(460.0f, 300.0f));
    const View &after_the_drag = host.the_session().view();
    std::printf("step=%d gesture when=dragged begun=%s moved=%s ended=%s dragging=%s candidate_bones=%zu\n",
                probe.next_step(), yes_no(began.ok), yes_no(moved.ok), yes_no(ended.ok),
                yes_no(after_the_drag.gesture().dragging), after_the_drag.candidate().bones.size());
    probe.check(began.ok && moved.ok && ended.ok && !after_the_drag.gesture().dragging &&
                    !after_the_drag.candidate().bones.empty(),
                "the three instrument doors began, moved and let go of one drag, and the candidate it made is held");

    //   edit_pose writes the number and drops that candidate.
    const WholeWrite pose = the_write_read_whole(probe, host, "edit_pose", the_pose_number);
    std::printf("step=%d gesture when=edit_pose ok=%s edit_moved=%s view_moved=%s history_still=%s back=%s"
                " candidate_after=%zu\n",
                probe.next_step(), yes_no(pose.answer.ok), yes_no(pose.edit_moved), yes_no(pose.view_moved),
                yes_no(pose.history_still), yes_no(pose.back_after_one_undo),
                host.the_session().view().candidate().bones.size());
    probe.check(pose.answer.ok && pose.edit_moved, "edit_pose landed the number in the edit data");
    probe.check(pose.view_moved && host.the_session().view().candidate().bones.empty(),
                "edit_pose dropped the candidate the drag was holding, so the view moved with the key");
    probe.check(pose.history_still, "edit_pose wrote no cell of the history itself");
    probe.check(pose.back_after_one_undo, "one undo puts the value edit_pose wrote back, byte for byte");

    //   edit_camera: a preview holds the framing (the view moves, the edit data does not), and a commit writes this
    //   frame's whole camera key and drops the candidate.
    const std::string edit_before_camera = host.the_session().edit().identity().hex();
    const std::string view_before_camera = host.the_session().view().identity().hex();
    Params the_camera_number;
    the_camera_number["component"] = "camera_distance";
    the_camera_number["value"] = "42";
    the_camera_number["phase"] = "preview";
    const OperatorResult camera_preview = probe.ask_with(host, "edit_camera", the_camera_number);
    std::printf("step=%d gesture when=edit_camera-preview ok=%s edit_same=%s view_moved=%s\n", probe.next_step(),
                yes_no(camera_preview.ok),
                yes_no(host.the_session().edit().identity().hex() == edit_before_camera),
                yes_no(host.the_session().view().identity().hex() != view_before_camera));
    probe.check(camera_preview.ok && host.the_session().edit().identity().hex() == edit_before_camera &&
                    host.the_session().view().identity().hex() != view_before_camera,
                "a camera preview holds the framing in the view and writes no key");
    the_camera_number["phase"] = "commit";
    const WholeWrite camera = the_write_read_whole(probe, host, "edit_camera", the_camera_number);
    std::printf("step=%d gesture when=edit_camera ok=%s edit_moved=%s view_moved=%s history_still=%s back=%s"
                " candidate_after=%zu\n",
                probe.next_step(), yes_no(camera.answer.ok), yes_no(camera.edit_moved),
                yes_no(camera.view_moved), yes_no(camera.history_still), yes_no(camera.back_after_one_undo),
                static_cast<std::size_t>(host.the_session().view().candidate().camera_at() == nullptr ? 0 : 1));
    probe.check(camera.answer.ok && camera.edit_moved, "edit_camera wrote this frame's whole camera key");
    probe.check(camera.view_moved && host.the_session().view().candidate().camera_at() == nullptr,
                "edit_camera dropped the framing candidate it had held, so the view moved with the key");
    probe.check(camera.history_still, "edit_camera wrote no cell of the history itself");
    probe.check(camera.back_after_one_undo, "one undo puts the camera key edit_camera wrote back, byte for byte");

    //   edit_morph: the weight is the morph's own name; a preview holds it and a commit writes this frame's morph key.
    const std::string morph = chain_asset->morphs.front().name;
    const std::string edit_before_morph = host.the_session().edit().identity().hex();
    const std::string view_before_morph = host.the_session().view().identity().hex();
    Params the_weight;
    the_weight["morph"] = morph;
    the_weight["weight"] = "0.5";
    the_weight["phase"] = "preview";
    const OperatorResult morph_preview = probe.ask_with(host, "edit_morph", the_weight);
    std::printf("step=%d gesture when=edit_morph-preview ok=%s edit_same=%s view_moved=%s\n", probe.next_step(),
                yes_no(morph_preview.ok),
                yes_no(host.the_session().edit().identity().hex() == edit_before_morph),
                yes_no(host.the_session().view().identity().hex() != view_before_morph));
    probe.check(morph_preview.ok && host.the_session().edit().identity().hex() == edit_before_morph &&
                    host.the_session().view().identity().hex() != view_before_morph,
                "a morph preview holds the weight in the view and writes no key");
    the_weight["phase"] = "commit";
    const WholeWrite morph_written = the_write_read_whole(probe, host, "edit_morph", the_weight);
    std::printf("step=%d gesture when=edit_morph ok=%s edit_moved=%s view_moved=%s history_still=%s back=%s"
                " candidate_after=%zu\n",
                probe.next_step(), yes_no(morph_written.answer.ok), yes_no(morph_written.edit_moved),
                yes_no(morph_written.view_moved), yes_no(morph_written.history_still),
                yes_no(morph_written.back_after_one_undo), host.the_session().view().candidate().morphs.size());
    probe.check(morph_written.answer.ok && morph_written.edit_moved, "edit_morph wrote this frame's morph key");
    probe.check(morph_written.view_moved && host.the_session().view().candidate().morphs.empty(),
                "edit_morph dropped the weight it had held, so the view moved with the key");
    probe.check(morph_written.history_still, "edit_morph wrote no cell of the history itself");
    probe.check(morph_written.back_after_one_undo, "one undo puts the morph key edit_morph wrote back, byte for byte");

    //   The two rules on the model that carries no graph: both are refused by name, and neither writes a byte.
    const std::string edit_before_the_rules = host.the_session().edit().identity().hex();
    Params the_chain;
    the_chain["chain"] = the_name_of(*chain_asset, dragged);
    the_chain["frame"] = "0";
    const OperatorResult takeover_before = probe.ask_with(host, "ik_takeover", the_chain);
    std::printf("step=%d gesture when=refused-ik_takeover refused=%s says-no-graph=%s edit_same=%s refusal=\"%s\"\n",
                probe.next_step(), yes_no(takeover_before.refused),
                yes_no(takeover_before.refusal.find("NO constraint graph") != std::string::npos),
                yes_no(host.the_session().edit().identity().hex() == edit_before_the_rules),
                takeover_before.refusal.c_str());
    probe.check(takeover_before.refused && takeover_before.refusal.find("NO constraint graph") != std::string::npos,
                "ik_takeover refuses a model that carries no constraint graph, and names what to build first");
    Params the_fold_params;
    the_fold_params["model"] = chain_model;
    const OperatorResult fold_before = probe.ask_with(host, "collapse_controllers", the_fold_params);
    std::printf("step=%d gesture when=refused-collapse_controllers refused=%s says-no-graph=%s edit_same=%s"
                " refusal=\"%s\"\n",
                probe.next_step(), yes_no(fold_before.refused),
                yes_no(fold_before.refusal.find("no constraint graph") != std::string::npos),
                yes_no(host.the_session().edit().identity().hex() == edit_before_the_rules),
                fold_before.refusal.c_str());
    probe.check(fold_before.refused && fold_before.refusal.find("no constraint graph") != std::string::npos,
                "collapse_controllers refuses a model whose document carries no graph, and names what to build first");
    probe.check(host.the_session().edit().identity().hex() == edit_before_the_rules,
                "the two refusals wrote no edit data");

    //   The second model, whose own IK the takeover is about: an IK bone is the one thing a grab needs, and the chain
    //   fixture has none.
    Params the_leg;
    the_leg["path"] = "assets/fixtures/single-leg-ik.pmx";
    probe.ask_with(host, "add_model", the_leg);
    const std::string leg_model = mmdm::operators::the_model_identity_cell(host.the_session().edit(), 1);
    const ModelAsset *leg_asset = mmdm::operators::the_asset_of(host.the_session().edit(), 1);
    const BoneIndex ik_bone = leg_asset == nullptr ? -1 : the_first_ik_bone(leg_asset->skeleton);
    const std::string ik_name = leg_asset == nullptr ? std::string() : the_name_of(*leg_asset, ik_bone);
    Params the_leg_bone;
    the_leg_bone["index"] = std::to_string(static_cast<int>(ik_bone));
    the_leg_bone["model"] = leg_model;
    probe.ask_with(host, "select_bone", the_leg_bone);
    std::printf("step=%d gesture when=leg standing models=%zu model=%s ik_bone=%d name=%s\n", probe.next_step(),
                host.the_session().edit().models(), leg_model.c_str(), ik_bone, ik_name.c_str());
    probe.check(ik_bone >= 0 && leg_asset != nullptr && host.the_session().edit().models() == 2,
                "the second fixture carries a bone with the model's own IK on it, and the selection stands on it");

    Params the_set_up;
    the_set_up["model"] = leg_model;
    the_set_up["graph"] = the_graph_text(*leg_asset, IkGoalKind::kBone, ik_name);
    const OperatorResult set_up = probe.ask_with(host, "instrument_set_up_the_controllers", the_set_up);
    Params the_grab;
    the_grab["chain"] = ik_name;
    the_grab["frame"] = "0";
    const WholeWrite takeover = the_write_read_whole(probe, host, "ik_takeover", the_grab);
    std::printf("step=%d gesture when=ik_takeover ok=%s edit_moved=%s view_still=%s history_still=%s back=%s"
                " refusal=\"%s\"\n",
                probe.next_step(), yes_no(takeover.answer.ok), yes_no(takeover.edit_moved),
                yes_no(!takeover.view_moved), yes_no(takeover.history_still), yes_no(takeover.back_after_one_undo),
                takeover.answer.refusal.c_str());
    probe.check(set_up.ok, "the graph the takeover resolves its chain in is the value's");
    probe.check(takeover.answer.ok && takeover.edit_moved, "ik_takeover wrote the controller's own key on that frame");
    probe.check(!takeover.view_moved, "ik_takeover wrote no cell of the view");
    probe.check(takeover.history_still, "ik_takeover wrote no cell of the history itself");
    probe.check(takeover.back_after_one_undo, "one undo puts the controller key ik_takeover wrote back, byte for byte");

    //   The fold, on the chain fixture: its graph's goal is a controller of the motion's own, captured on the chain end's
    //   own world position, so the fold solves a frame that is already where the goal is and hands out the keys that keep
    //   it there.
    const EditData &standing = host.the_session().edit();
    const std::vector<mmdm::ModelEvaluation> &poses =
        mmdm::operators::gizmo_detail::the_pose_before_write_back(standing, host.the_session().view(), 0);
    const std::size_t end_bone = chain_asset->skeleton.bones.size() - 1;
    Vec3 goal;
    if (!poses.empty() && end_bone < poses[0].bones.size()) {
        const mmdm::Mat4 &world = poses[0].bones[end_bone].world;
        goal = Vec3{world.m[3], world.m[7], world.m[11]};
    }
    const std::string controller = "chain-controller";
    Params the_fold_set_up;
    the_fold_set_up["model"] = chain_model;
    the_fold_set_up["graph"] = the_graph_text(*chain_asset, IkGoalKind::kController, controller);
    the_fold_set_up["controller"] = controller;
    the_fold_set_up["rest"] = mmdm::session::number_text(goal.x) + "," + mmdm::session::number_text(goal.y) + "," +
                               mmdm::session::number_text(goal.z);
    the_fold_set_up["frame"] = "0";
    const OperatorResult controllers = probe.ask_with(host, "instrument_set_up_the_controllers", the_fold_set_up);
    std::printf("step=%d gesture when=controllers-set-up ok=%s rest=(%s)\n", probe.next_step(), yes_no(controllers.ok),
                mmdm::session::vec3_text(goal).c_str());
    probe.check(controllers.ok, "the graph and the controller track the fold reads are the value's");
    const WholeWrite fold = the_write_read_whole(probe, host, "collapse_controllers", the_fold_params);
    std::printf("step=%d gesture when=collapse_controllers ok=%s changed=%s view_still=%s history_still=%s back=%s"
                " refusal=\"%s\"\n",
                probe.next_step(), yes_no(fold.answer.ok), yes_no(fold.edit_moved), yes_no(!fold.view_moved),
                yes_no(fold.history_still), yes_no(fold.back_after_one_undo), fold.answer.refusal.c_str());
    probe.check(fold.answer.ok && fold.edit_moved, "collapse_controllers folded the driven frame into plain FK");
    probe.check(!fold.view_moved, "collapse_controllers wrote no cell of the view");
    probe.check(fold.history_still, "collapse_controllers wrote no cell of the history itself");
    probe.check(fold.back_after_one_undo,
                "one undo puts the bone keys and the controller key the fold wrote back, byte for byte");

    probe.say_done("gesture-writes");
}
