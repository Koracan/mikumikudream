#include "operators/external_parents.h"

#include "core/edit_values.h"
#include "core/external_parent.h"
#include "core/model_asset.h"
#include "eval/binding_chain.h"
#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/edit_writes_internal.h"
#include "operators/gesture_writes.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/values.h"
#include "operators/write_gates.h"
#include "session/edit_data_write.h"
#include "session/external_parent.h"

#include <cstddef>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

//   Where the target a record names stands right now, read off the value and that model's skeleton: whether a model of
//   that number is in the scene at all, whether its file was parsed, and whether its skeleton names the bone. Which of
//   them is missing is what the write refuses by and what the reading's own alive cell says.
ExternalParentTarget target_stands(const EditData &edit, int target_model, const std::string &target_bone) {
    const std::size_t at = index_of_model(edit, target_model);
    if (at >= edit.models())
        return ExternalParentTarget::NoSuchModel;
    const ModelAsset *asset = asset_of(edit, at);
    if (asset == nullptr)
        return ExternalParentTarget::Unreadable;
    return asset->skeleton.find(target_bone) >= 0 ? ExternalParentTarget::Stands : ExternalParentTarget::NoSuchBone;
}

//   This scene as one evaluation call reads it: one row per model. The write gate and the cell both ask this frame's
//   graph a question a value cannot answer, and both build it here rather than reading the bindings a second way.
std::vector<EvaluationModelSource> the_binding_table_of(const EditData &edit) {
    std::vector<EvaluationModelSource> out;
    out.reserve(edit.models());
    for (std::size_t at = 0; at < edit.models(); at++) {
        const ModelValue *held = edit.model_at(at);
        out.push_back(EvaluationModelSource{asset_of(edit, at), edit.motion_of(at),
                                            held == nullptr ? 0 : held->model_identity()});
    }
    return out;
}

//   The controllers each model's chain plan names, one row per model: the graph answers where a controller stands and
//   which chain reads it, and that answer is the plan's, not a second reading of the skeleton here.
std::vector<PlannedControllers> the_planned_controllers_of(const EditData &edit) {
    std::vector<PlannedControllers> out(edit.models());
    for (std::size_t at = 0; at < edit.models(); at++) {
        const ModelAsset *asset = asset_of(edit, at);
        if (asset != nullptr)
            out[at] = planned_controllers_of(*asset);
    }
    return out;
}

BindingChain the_bindings_of(const EditData &edit, FrameIndex frame, std::size_t node_model) {
    BindingChain chain;
    const std::vector<PlannedControllers> planned = the_planned_controllers_of(edit);
    const std::vector<std::size_t> asked_about{node_model};
    chain.plan(the_binding_table_of(edit), frame, &planned, &asked_about);
    return chain;
}

//   The frames one track carries a record on, ascending: the record list is the answer to "where does this track say
//   something", so it is read off the keys rather than counted.
void note_record_frames(const PersistentKeyMap<ExternalParentKeyframe> &records, std::vector<FrameIndex> &out) {
    out.clear();
    records.for_each([&out](const ExternalParentKeyframe &record) {
        if (out.empty() || out.back() != record.frame)
            out.push_back(record.frame);
    });
}

//   The frames a node is bound on, ascending: the frame is a bound one when the record the reading takes at it names a
//   target. The record that ends a binding is a record of the track and not a frame the node hangs on, and a frame a file
//   repeated is read by its first record, so the list and the state are one answer.
void note_binding_frames(const PersistentKeyMap<ExternalParentKeyframe> &records, std::vector<FrameIndex> &out) {
    out.clear();
    records.for_each([&out](const ExternalParentKeyframe &record) {
        if (!out.empty() && out.back() == record.frame)
            return;
        if (record.has_a_target())
            out.push_back(record.frame);
    });
}

//   The cells a binding call answers with: one node, the frame its record starts at, and where it hangs on after the
//   call. The answer and the declaration are written by this one function, so what a caller is told the answer carries
//   and what it carries are one code path.
struct ExternalParentBinding {
    std::string model;
    std::string model_name;
    std::string node;
    FrameIndex frame = 0;
    bool bound = false;
    std::string target_model;
    std::string target_bone;
    bool written = false;
    bool deleted = false;
};

void write_binding_data(OperatorData data, const ExternalParentBinding &binding) {
    data.key("model").text(binding.model);
    data.key("model_name").text(binding.model_name);
    data.key("node").text(binding.node);
    data.key("frame").integer(static_cast<long long>(binding.frame));
    data.key("bound").truth(binding.bound);
    data.key("target_model").text(binding.target_model);
    data.key("target_bone").text(binding.target_bone);
    data.key("deleted").truth(binding.deleted);
    if (binding.written)
        data.key("written").truth(true);
    else
        data.key("no_op").truth(true);
}

//   What the binding call answers: where the node hangs on after the call, read off the value the write landed. A record
//   that names no target is the answer an unbind writes, and a delete hands the frame back to the record before it, so
//   the one reading of "where does it hang on now" answers all three calls.
ExternalParentBinding binding_after(const EditData &landed, const ExternalParentWrite &write,
                                    const std::string &model_name) {
    ExternalParentBinding binding;
    binding.model = model_identity_cell(landed, write.model);
    binding.model_name = model_name;
    binding.node = write.node;
    binding.frame = write.frame;
    binding.written = true;
    binding.deleted = write.delete_the_record;
    const MotionValue *motion = landed.motion_of(write.model);
    const ExternalParentTrackValue *track =
        motion == nullptr ? nullptr : external_parent_track_named(*motion, write.node);
    if (track == nullptr)
        return binding;
    const ExternalParentReading at = external_parent_at(*track, write.frame);
    if (!at.bound)
        return binding;
    binding.bound = true;
    binding.target_model = model_identity_text(at.target_model);
    binding.target_bone = at.target_bone;
    return binding;
}

//   One node of one model as the reading answers it: where it hangs on at this frame, whether that target still stands,
//   and the frames its track carries records on.
struct ExternalParentRow {
    std::string node;
    bool bound = false;
    std::string target_model;
    std::string target_bone;
    bool alive = false;
    std::vector<FrameIndex> records;
};

struct ExternalParentsReading {
    std::string model;
    std::string model_name;
    FrameIndex frame = 0;
    std::vector<ExternalParentRow> rows;
};

void write_external_parents_data(OperatorData data, const ExternalParentsReading &reading) {
    data.key("model").text(reading.model);
    data.key("model_name").text(reading.model_name);
    data.key("frame").integer(static_cast<long long>(reading.frame));
    data.key("nodes").begin_array();
    for (const ExternalParentRow &row : reading.rows) {
        data.begin_object();
        data.key("node").text(row.node);
        data.key("bound").truth(row.bound);
        data.key("target_model").text(row.target_model);
        data.key("target_bone").text(row.target_bone);
        data.key("alive").truth(row.alive);
        data.key("records").begin_array();
        for (const FrameIndex frame : row.records)
            data.integer(static_cast<long long>(frame));
        data.end_array();
        data.end_object();
    }
    data.end_array();
}

//   One node, one frame: a call that names a target writes this frame's record, and one that names none writes the record
//   that says the node hangs on nothing from here. A record the frame already carries is no write at all, so a scope that
//   binds twice pushes one step.
AnswerWith<EditData> external_parent_written(const Params &params, OperatorData data, const EditData &edit,
                                             const session::View &view, const session::EditStack &) {
    const std::string op = "external_parent";
    ModelCells cells;
    std::string refusal;
    if (!model_of_this_call(params, edit, view, &cells, &refusal))
        return a_refusal(edit, model_refused(op, refusal));
    const long long frame_number = param_integer(params, "frame");
    if (const std::string outside = frame_refused(op, frame_number); !outside.empty())
        return a_refusal(edit, outside);
    const std::string node{param_text(params, "node")};
    if (node.empty())
        return a_refusal(edit, TextBuilder()
                                   .literal(op)
                                   .literal(": refusing: no node was named: --node wants the name of a bone of that"
                                            " model or of a controller its chain plan names -- nothing was written")
                                   .take());
    const std::string target_text{param_text(params, "target_model")};
    const std::string target_bone{param_text(params, "target_bone")};
    ExternalParentWrite write;
    write.model = cells.index;
    write.node = node;
    write.frame = static_cast<FrameIndex>(frame_number);
    write.delete_the_record = param_switch(params, "delete");
    write.has_a_target = !target_text.empty() || !target_bone.empty();
    write.writer = node_local_writer(*cells.asset, planned_controllers_of(*cells.asset), node);
    if (write.has_a_target) {
        int target_model = 0;
        if (!target_text.empty() && !model_identity_in_text(target_text, &target_model))
            return a_refusal(edit, TextBuilder()
                                       .literal(op)
                                       .literal(": refusing: ")
                                       .literal(not_a_model_identity(edit, target_text))
                                       .literal("; nothing was written")
                                       .take());
        write.target_model = target_model;
        write.target_bone = target_bone;
        write.target = target_stands(edit, target_model, target_bone);
        //   The ring question is the scene's: one more edge closes a ring when the target already stands on that node
        //   this frame, which the graph of every model answers and no single value does.
        const std::size_t target_at = index_of_model(edit, target_model);
        const ModelAsset *target_asset = target_at < edit.models() ? asset_of(edit, target_at) : nullptr;
        const BoneIndex bone = target_asset == nullptr ? -1 : target_asset->skeleton.find(target_bone);
        if (bone >= 0) {
            const BindingChain bindings = the_bindings_of(edit, write.frame, cells.index);
            write.closes_a_ring = bindings.would_close_a_ring(cells.index, node, target_at, bone);
        }
    }
    WrittenEdit written = an_external_parent_written(edit, write);
    if (!written.landed())
        return a_refusal(edit, TextBuilder()
                                   .literal(op)
                                   .literal(": refusing: ")
                                   .literal(written.problem)
                                   .literal("; nothing was written")
                                   .take());
    ExternalParentBinding binding = binding_after(written.value, write, cells.asset->name);
    //   The record the frame already carried is what the write hands back: the value reads the same, and the answer says
    //   so rather than letting a scope push a step that undoes to itself.
    if (written.value.identity() == edit.identity())
        binding.written = false;
    write_binding_data(data, binding);
    if (!binding.written)
        return an_answer_that_moved_nothing(edit);
    return an_answer(std::move(written.value));
}

//   One model's nodes as this frame finds them: a track whose name no skeleton answers any more is left out of the plan's
//   own list but not out of the answer - a record that is dead is a fact the author has to see.
Answer external_parents_of_one_model(const Params &params, OperatorData data, const EditData &edit,
                                     const session::View &view, const session::EditStack &) {
    Answer answer;
    const std::string op = "external_parents";
    std::size_t model = 0;
    std::string refusal;
    if (!model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model, &refusal)) {
        answer.refuse(
            TextBuilder().literal(op).literal(": refusing: ").literal(refusal).literal("; nothing was read").take());
        return answer;
    }
    const ModelValue *held = edit.model_at(model);
    const ModelAsset *asset = asset_of(edit, model);
    if (held == nullptr || asset == nullptr) {
        answer.refuse(TextBuilder()
                          .literal(op)
                          .literal(": refusing: the model this call names names no file this session parsed, so its"
                                   " bones cannot be answered; nothing was read")
                          .take());
        return answer;
    }
    FrameIndex frame = frame_this_session_stands_on(edit, view);
    if (const bool named = param_named(params, "frame"); named) {
        const long long asked = param_integer(params, "frame");
        if (asked < 0 || asked > kTheAbsurdFrameBound) {
            answer.refuse(TextBuilder()
                              .literal(op)
                              .literal(": refusing: frame ")
                              .integer(asked)
                              .literal(" is outside the timeline (0..")
                              .integer(kTheAbsurdFrameBound)
                              .literal("); nothing was read")
                              .take());
            return answer;
        }
        frame = static_cast<FrameIndex>(asked);
    }
    ExternalParentsReading reading;
    reading.model = model_identity_cell(edit, model);
    reading.model_name = asset->name;
    reading.frame = frame;
    held->motion().external_parent_tracks().for_each([&reading, &edit, frame](const ExternalParentTrackValue &track) {
        ExternalParentRow row;
        row.node = track.node_name;
        note_record_frames(track.keyframes, row.records);
        const ExternalParentReading at = external_parent_at(track, frame);
        row.bound = at.bound;
        if (at.bound) {
            row.target_model = model_identity_text(at.target_model);
            row.target_bone = at.target_bone;
            row.alive = target_stands(edit, at.target_model, at.target_bone) == ExternalParentTarget::Stands;
        }
        reading.rows.push_back(std::move(row));
    });
    write_external_parents_data(data, reading);
    return answer;
}

void write_external_parent_targets_data(OperatorData data, const ExternalParentTargetsReading &reading) {
    data.key("model").text(reading.model);
    data.key("name").text(reading.name);
    data.key("bones").begin_array();
    for (const std::string &bone : reading.bones)
        data.text(bone);
    data.end_array();
}

//   The bones one model offers as a parent, in skeleton order: the write refuses a target only when that model or that
//   name is not there, so every bone this model parsed is a candidate and nothing is filtered a second time here.
Answer external_parent_targets_of_one_model(const Params &params, OperatorData data, const EditData &edit,
                                            const session::View &view, const session::EditStack &) {
    Answer answer;
    const std::string op = "_external_parent_targets";
    std::size_t model = 0;
    std::string refusal;
    if (!model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model, &refusal)) {
        answer.refuse(
            TextBuilder().literal(op).literal(": refusing: ").literal(refusal).literal("; nothing was read").take());
        return answer;
    }
    const ModelValue *held = edit.model_at(model);
    const ModelAsset *asset = asset_of(edit, model);
    if (held == nullptr || asset == nullptr) {
        answer.refuse(TextBuilder()
                          .literal(op)
                          .literal(": refusing: the model this call names names no file this session parsed, so its"
                                   " bones cannot be answered; nothing was read")
                          .take());
        return answer;
    }
    ExternalParentTargetsReading reading;
    reading.model = model_identity_text(held->model_identity());
    reading.name = asset->name;
    reading.bones.reserve(asset->skeleton.bones.size());
    for (const Bone &bone : asset->skeleton.bones)
        reading.bones.push_back(bone.name);
    write_external_parent_targets_data(data, reading);
    return answer;
}

using ExternalParentWriteOp = decltype(&external_parent_written);
using ExternalParentsReadOp = decltype(&external_parents_of_one_model);
using ExternalParentTargetsOp = decltype(&external_parent_targets_of_one_model);

//   The face and the form are read off the implementation and never written in a declaration: the write may write the
//   edit data, the reading writes none of the three values, and neither touches a cell of this layer's state.
static_assert(writes_of_implementation<ExternalParentWriteOp> == Writes{true, false, false});
static_assert(writes_of_implementation<ExternalParentsReadOp>.empty());
static_assert(writes_of_implementation<ExternalParentTargetsOp>.empty());
static_assert(!touches_state_of_implementation<ExternalParentWriteOp>);
static_assert(!touches_state_of_implementation<ExternalParentsReadOp>);
static_assert(!touches_state_of_implementation<ExternalParentTargetsOp>);

template <class Implementation>
Operator a_binding_operator(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_implementation(run);
    return op;
}

}

//   The cell the dialog and the panel's one line stand on for one node at one frame: whether a record can be indexed by
//   that node at all, where it hangs on here, whether that target still stands, the frames it is bound on, whether this
//   frame carries a record to take away, and the models of this scene it could hang on. The writer question and the
//   target question are answered where the write answers them, so the cell and the call that would refuse say the same
//   thing.
ExternalParentCellReading external_parent_cell_of(const EditData &edit, std::size_t model, const std::string &node,
                                                  FrameIndex frame) {
    ExternalParentCellReading out;
    out.frame = static_cast<int>(frame);
    out.node = node;
    const ModelValue *held = edit.model_at(model);
    if (held != nullptr)
        out.model = model_identity_text(held->model_identity());
    const ModelAsset *asset = asset_of(edit, model);
    const MotionValue *motion = edit.motion_of(model);
    if (node.empty()) {
        out.problem = "nothing is selected (click a bone in the viewport or a row in the structure view): a record is"
                      " indexed by one node of this model";
        return out;
    }
    if (held == nullptr || asset == nullptr || motion == nullptr) {
        out.problem = "the model this session stands on names no file this session parsed, so no node of it can hang on"
                      " another model";
        return out;
    }
    switch (node_local_writer(*asset, planned_controllers_of(*asset), node)) {
    case NodeLocalWriter::Missing:
        out.problem = TextBuilder()
                          .literal("'")
                          .literal(node)
                          .literal("' is neither a bone of this model nor a controller its chain plan names, so no"
                                   " record can be indexed by it")
                          .take();
        return out;
    case NodeLocalWriter::AnIkChain:
        out.problem = TextBuilder()
                          .literal("'")
                          .literal(node)
                          .literal("' is a bone an IK chain of its model solves, and a solve writes that bone's"
                                   " rotation: a binding here would be a second writer of one cell")
                          .take();
        return out;
    case NodeLocalWriter::ThePhysicsWriteBack:
        out.problem = TextBuilder()
                          .literal("'")
                          .literal(node)
                          .literal("' is a physics bone, and the world's write-back writes its local: a binding here"
                                   " would be a second writer of one cell")
                          .take();
        return out;
    case NodeLocalWriter::TheNodeItself:
    case NodeLocalWriter::ItsControllerTrack:
        break;
    }
    out.selected = true;
    if (const ExternalParentTrackValue *track = external_parent_track_named(*motion, node)) {
        note_binding_frames(track->keyframes, out.bindings);
        out.has_record = track->keyframes.find(frame) != nullptr;
        const ExternalParentReading at = external_parent_at(*track, frame);
        out.bound = at.bound;
        if (at.bound) {
            out.target_model = model_identity_text(at.target_model);
            out.target_bone = at.target_bone;
            out.alive = target_stands(edit, at.target_model, at.target_bone) == ExternalParentTarget::Stands;
        }
    }
    //   The bones every model already stands on this node with: hanging the node on one of them would close a ring, which
    //   the dialog says before a call asks the write. One walk of this frame's graph answers every model at once.
    std::vector<std::vector<BoneIndex>> standing_on;
    the_bindings_of(edit, frame, model).bones_standing_on(model, node, &standing_on);
    std::vector<std::vector<std::string>> ring_rows(edit.models());
    for (std::size_t at = 0; at < edit.models(); ++at) {
        const ModelAsset *target = asset_of(edit, at);
        if (target == nullptr)
            continue;
        for (const BoneIndex bone : standing_on[at]) {
            if (bone >= 0 && static_cast<std::size_t>(bone) < target->skeleton.bones.size())
                ring_rows[at].push_back(target->skeleton.bones[static_cast<std::size_t>(bone)].name);
        }
    }
    for (std::size_t at = 0; at < edit.models(); ++at) {
        const ModelValue *model_at = edit.model_at(at);
        const ModelAsset *target = asset_of(edit, at);
        if (model_at == nullptr || target == nullptr)
            continue;
        ExternalParentTargetModelReading one;
        one.model = model_identity_text(model_at->model_identity());
        one.label = model_label_text(model_at->model_identity(), target->name);
        one.ring = ring_rows[at];
        out.models.push_back(std::move(one));
    }
    return out;
}

void register_external_parents() {
    Operator write = a_binding_operator("external_parent", OperatorVisibility::Visible, external_parent_written);
    write.summary =
        "bind one node of one model to a bone of any model, its own included, from one frame on, end that binding"
        " there, or take this frame's record of that node away: a node is a bone of its model or a controller its chain"
        " plan names, and the target is a model identity (#3) and a bone name. A record holds until the node's next"
        " record; nothing is bound before the first. Both target cells out writes the record saying the node hangs on"
        " nothing from here on; naming only one is refused. --delete takes this frame's record out whole, so the record"
        " before it holds again, and names no target; a call carrying both is refused. Refused by name: the node is the"
        " target itself, the target model or bone is missing, the edge would close a ring this frame, or the node is an"
        " IK-solved or physics bone. A record already there writes nothing (no_op); a delete at a frame with no record is"
        " refused. Its data is the node, the frame, where it hangs on afterwards, and whether this call wrote or took one"
        " away";
    write.params = {
        OperatorParam{"node", true,
                      "the name of the node that hangs: a bone of that model, or a controller its chain plan names", "",
                      ParamType::Text},
        OperatorParam{"frame", true, "the frame this record starts at", "", ParamType::Integer},
        OperatorParam{
            "target_model", false,
            "the identity of the model the node hangs on (#3, written the way the readings write a model); left"
            " out together with target_bone means this frame's record says the node hangs on nothing",
            "", ParamType::Text},
        OperatorParam{"target_bone", false,
                      "the name of the bone the node hangs on, in the target model's skeleton; left out together with"
                      " target_model means this frame's record says the node hangs on nothing",
                      "", ParamType::Text},
        OperatorParam{"delete", false,
                      "true = take this frame's record of that node out whole instead of writing one, so the record"
                      " before it holds again; it names no target, and a frame that carries no record is refused",
                      kSwitchValues, ParamType::Switch},
        OperatorParam{"model", false, kModelNamedHelp, "", ParamType::Text}};
    write.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        ExternalParentBinding bound;
        bound.bound = true;
        bound.written = true;
        write_binding_data(data, bound);
        ExternalParentBinding left_alone;
        left_alone.bound = true;
        write_binding_data(data, left_alone);
        ExternalParentBinding unbound;
        unbound.written = true;
        write_binding_data(data, unbound);
        ExternalParentBinding taken_away;
        taken_away.written = true;
        taken_away.deleted = true;
        write_binding_data(data, taken_away);
    };
    add_operator(write);

    Operator read = a_binding_operator("external_parents", OperatorVisibility::Visible, external_parents_of_one_model);
    read.summary =
        "the nodes of the model this call names that carry records on the action's fifth track, read at one frame (the"
        " one this session stands on unless the call names another): per node where it hangs on at that frame, the"
        " frames its records stand on, and whether that target still stands - a record whose model is gone or whose bone"
        " the skeleton no longer names is dead, and says so rather than reading as never bound. Nothing is written";
    read.params = {OperatorParam{"model", false, kModelNamedHelp, "", ParamType::Text},
                   OperatorParam{"frame", false,
                                 "the frame the bindings are read at; left out means the frame this session stands on",
                                 "", ParamType::Integer}};
    read.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        ExternalParentsReading reading;
        ExternalParentRow row;
        row.bound = true;
        row.alive = true;
        row.records.push_back(0);
        reading.rows.push_back(std::move(row));
        write_external_parents_data(data, reading);
    };
    add_operator(read);

    Operator targets = a_binding_operator("_external_parent_targets", OperatorVisibility::Internal,
                                          external_parent_targets_of_one_model);
    targets.summary =
        "the bones one model offers a node to hang on: that model's identity, its name and every bone its skeleton"
        " names, in skeleton order; a model whose file this session could not parse is refused by name. The target side"
        " of the fifth track refuses only a model or a bone nothing answers, so nothing of that skeleton is left out";
    targets.params = {OperatorParam{"model", false, kModelNamedHelp, "", ParamType::Text}};
    targets.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        ExternalParentTargetsReading reading;
        reading.bones.push_back(std::string());
        write_external_parent_targets_data(data, reading);
    };
    add_operator(targets);
}

}
}
