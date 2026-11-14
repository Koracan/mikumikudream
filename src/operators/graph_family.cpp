#include "operators/graph_family.h"

#include "core/log_line.h"
#include "core/model_asset.h"
#include "eval/ik_constraint_graph.h"
#include "eval/ik_derive.h"
#include "eval/ik_generate.h"
#include "io/json_writer.h"
#include "eval/motion_edit.h"
#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/edit_writes_internal.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/values.h"
#include "operators/write_gates.h"
#include "session/edit_data_write.h"

#include <cstddef>
#include <memory>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

//   The two names this layer gives the graph a build produces. A graph the document carries answers with its own
//   origin cell instead, and neither of these is one of them.
constexpr const char *kTheGraphComesFromTheModel = "model";
constexpr const char *kTheGraphComesFromTheControllers = "controller";
constexpr const char *kTheDocumentHoldsNoGraph = "none";
constexpr const char *kTheDocumentHoldsThisGraph = "same";
constexpr const char *kTheDocumentHoldsAnotherGraph = "different";

//   The graph cell the document's own value carries for one model: a build compares itself against this, and it is
//   never written by a call that only derives.
struct DocumentGraph {
    bool holds = false;
    std::string text;
};

DocumentGraph the_graph_the_document_holds(const EditData &edit, std::size_t model) {
    DocumentGraph out;
    const GraphValue *carried = edit.graph_of(model);
    if (carried == nullptr || !carried->present())
        return out;
    out.holds = true;
    out.text = carried->text();
    return out;
}

const char *the_document_cell(const DocumentGraph &held, const std::string &derived) {
    if (!held.holds)
        return kTheDocumentHoldsNoGraph;
    return held.text == derived ? kTheDocumentHoldsThisGraph : kTheDocumentHoldsAnotherGraph;
}

std::string a_name_list(const std::vector<std::string> &names) {
    if (names.empty())
        return "(none)";
    std::string text;
    for (const std::string &name : names)
        text += (text.empty() ? "" : ", ") + ("'" + name + "'");
    return text;
}

std::string a_json_list(const std::vector<std::string> &names) {
    std::string text;
    for (const std::string &name : names)
        text += (text.empty() ? "" : ",") + json::quote(name);
    return "[" + text + "]";
}

std::string a_json_cell(const char *name, const std::string &value) { return json::quote(name) + ":" + value; }

//   The one sentence a build's log line reads: which model, how many constraints, and the fact that the value stood
//   still.
std::string the_build_line(const EditData &edit, std::size_t model, const ModelAsset &asset, std::size_t constraints,
                           std::size_t bytes, bool hit, const char *document) {
    return the_model_cell(edit, &asset, model) + ": " + std::to_string(constraints) + " constraint(s) in " +
           std::to_string(bytes) + " byte(s) of this layer's store (" +
           (hit ? "the cell answered this call" : "the cell was built now") + "); the document's own graph cell is " +
           document + " and not one cell of it was written";
}

//   The derivation the model's own PMX IK carries, put in the store's derived-graph cell: the cell's key is the file's
//   own identity, so one file is derived once however many calls ask about it.
Answer the_graph_derived(const Params &params, const EditData &edit, const session::View &view,
                         const session::EditStack &) {
    Answer answer;
    answer.reading.shape = AnswerShape::Text;
    if (edit.models() == 0) {
        answer.refuse("build_ik_graph: refusing: this scene holds 0 model instance(s), so there is no PMX IK to derive"
                      " a constraint graph from; nothing was written");
        answer.reading.text = answer.refusal;
        return answer;
    }
    std::size_t model = 0;
    std::string refusal;
    if (!the_model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model,
                                &refusal)) {
        answer.refuse("build_ik_graph: refusing: " + refusal + "; nothing was done");
        answer.reading.text = answer.refusal;
        return answer;
    }
    bind_the_assets(edit);
    const ModelAsset *asset = the_asset_of(edit, model);
    if (asset == nullptr) {
        answer.refuse("build_ik_graph: refusing: the model this call names names no file this session parsed, so there"
                      " is no skeleton to derive a constraint graph from; nothing was written");
        answer.reading.text = answer.refusal;
        return answer;
    }
    DerivedStore &store = the_derived_store();
    const std::string key = asset->key.text();
    const DerivedStore::DerivedGraphSlot *held = store.the_graph_derived_from(key);
    const bool hit = held != nullptr && held->graph != nullptr;
    std::string text;
    if (hit) {
        text = held->text;
    } else {
        std::vector<IkConstraint> constraints;
        IkDeriveReport report;
        std::string problem;
        if (!ik_derive_constraints(asset->skeleton, constraints, report, problem)) {
            answer.refuse(
                "build_ik_graph: refusing: this model's own PMX IK cannot be turned into a constraint graph:" +
                problem + " - nothing was written");
            answer.reading.text = answer.refusal;
            return answer;
        }
        IkConstraintGraph built;
        ik_constraint_graph_capture_model(built, asset->skeleton, asset->name);
        built.constraints = std::move(constraints);
        text = ik_constraint_graph_to_text(built);
        store.note_the_graph_derived_from(key, text, std::make_shared<const IkConstraintGraph>(std::move(built)));
    }
    const DocumentGraph document = the_graph_the_document_holds(edit, model);
    const bool differs = document.holds && document.text != text;
    if (differs && param_text(params, "force") != "on") {
        answer.refuse("build_ik_graph: refusing: the graph the document holds for '" + asset->name +
                      "' is not the one a derivation from it produces. This call derives and stores its own result and"
                      " writes no cell of the value, so it will not answer as if the document stood on that graph - ask"
                      " for force to read the derivation anyway; nothing was written");
        answer.reading.text = answer.refusal;
        return answer;
    }
    const DerivedStore::DerivedGraphSlot *slot = store.the_graph_derived_from(key);
    if (slot == nullptr || slot->graph == nullptr) {
        answer.refuse("build_ik_graph: refusing: the derivation could not be held in this layer's store; nothing was"
                      " written");
        answer.reading.text = answer.refusal;
        return answer;
    }
    const std::string message =
        "build_ik_graph: " +
        the_build_line(edit, model, *asset, slot->graph->constraints.size(), slot->bytes(), hit,
                       the_document_cell(document, text)) +
        "; the derived graph travels in this layer's store and is never one of the three values";
    answer.reading.text =
        "{" + a_json_cell("model", json::quote(the_model_identity_cell(edit, model))) + "," +
        a_json_cell("model_name", json::quote(asset->name)) + "," +
        a_json_cell("source", json::quote(kTheGraphComesFromTheModel)) + "," +
        a_json_cell("hit", hit ? "true" : "false") + "," +
        a_json_cell("constraints", json::integer(static_cast<long long>(slot->graph->constraints.size()))) + "," +
        a_json_cell("stored_bytes", json::integer(slot->bytes())) + "," +
        a_json_cell("document", json::quote(the_document_cell(document, text))) + "}";
    answer.log.assign(1, log_line(LogLevel::Ok, message));
    return answer;
}

bool the_same_position(const Vec3 &left, const Vec3 &right) {
    return left.x == right.x && left.y == right.y && left.z == right.z;
}

//   The graph a controller build produces: the derived half plus one constraint per recognized arm chain, with the
//   controller tracks that come with them. The build is the two writes that make the controllers usable - one track per
//   controller, then the graph the document's own cell carries - and they land together, so one undo step takes both back.
//   The store's own cell answers a second call on the same value and model.
AnswerWith<EditData> the_controllers_built(const Params &params, const EditData &edit, const session::View &view,
                                           const session::EditStack &) {
    const std::string op = "build_controllers";
    if (edit.models() == 0)
        return a_refusal(edit, op + ": refusing: this scene holds 0 model instance(s), so there is no skeleton to"
                                  " recognize a chain in; nothing was written");
    std::size_t model = 0;
    std::string refusal;
    if (!the_model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model,
                                &refusal))
        return a_refusal(edit, op + ": refusing: " + refusal + "; nothing was done");
    bind_the_assets(edit);
    const ModelAsset *asset = the_asset_of(edit, model);
    const ModelValue *held_model = edit.model_at(model);
    if (asset == nullptr || held_model == nullptr)
        return a_refusal(edit, op + ": refusing: the model this call names names no file this session parsed, so there"
                                    " is no skeleton to recognize a chain in; nothing was written");
    DerivedStore &store = the_derived_store();
    const bool hit = store.the_controller_graph_answers(edit.identity(), model);
    std::string text;
    std::vector<std::string> controllers;
    std::vector<ControllerTrack> tracks;
    std::shared_ptr<const IkConstraintGraph> built;
    std::size_t derived = 0;
    std::size_t generated = 0;
    std::size_t chains = 0;
    if (hit) {
        const DerivedStore::ControllerGraphSlot &cell = store.controller_graph;
        text = cell.text;
        controllers = cell.controllers;
        tracks = cell.tracks;
        built = cell.graph;
        derived = cell.derived;
        generated = cell.generated;
        chains = cell.chains;
    } else {
        std::vector<IkConstraint> constraints;
        IkDeriveReport derived_report;
        std::string derive_error;
        if (!ik_derive_constraints(asset->skeleton, constraints, derived_report, derive_error) &&
            derived_report.ik_bones != 0)
            return a_refusal(edit, op + ": this model's own PMX IK cannot be turned into a constraint graph:" +
                                       derive_error + " - nothing was written");
        IkControllerPlan plan;
        ik_plan_controllers(asset->skeleton, held_model->motion(), constraints, plan);
        if (plan.usable == 0) {
            std::string refused_sides;
            for (const GeneratedArmChain &chain : plan.chains) {
                if (chain.usable)
                    continue;
                refused_sides += (refused_sides.empty() ? "" : "; ") + chain.side + ": " + chain.refusal;
            }
            return a_refusal(edit, op + ": refusing: no chain of this model could be recognized, so nothing was built (" +
                                       refused_sides + ") - nothing was written");
        }
        IkConstraintGraph graph;
        ik_constraint_graph_capture_model(graph, asset->skeleton, asset->name);
        graph.constraints = constraints;
        for (const IkConstraint &constraint : plan.constraints)
            graph.constraints.push_back(constraint);
        text = ik_constraint_graph_to_text(graph);
        derived = constraints.size();
        generated = plan.constraints.size();
        chains = plan.usable;
        built = std::make_shared<const IkConstraintGraph>(std::move(graph));
        for (const ControllerTrack &track : plan.tracks) {
            tracks.push_back(track);
            controllers.push_back(track.name);
        }
    }
    if (built == nullptr)
        return a_refusal(edit, op + ": refusing: the build could not be held in this layer's store; nothing was"
                                    " written");
    //   Nothing here renames anything or writes over a track somebody keyed: a controller whose name is a bone's, and a
    //   track that already carries keys, are refused by name, and a track captured in another place is replaced only
    //   when force says so.
    std::vector<char> kept(tracks.size(), 0);
    std::vector<char> replaced(tracks.size(), 0);
    for (std::size_t index = 0; index < tracks.size(); index++) {
        const ControllerTrack &wanted = tracks[index];
        const BoneIndex bone = asset->skeleton.find(wanted.name);
        if (bone >= 0)
            return a_refusal(edit, op + ": refusing: the generated controller name '" + wanted.name +
                                       "' is also the name of a bone of this model ('" +
                                       asset->skeleton.bones[static_cast<std::size_t>(bone)].name +
                                       "'). A controller whose name is a bone's name has its value in that bone's key,"
                                       " so this name cannot carry a controller - and this call does not rename it"
                                       " behind your back; nothing was written");
        const ControllerTrackValue *existing = find_controller_track(held_model->motion(), wanted.name);
        if (existing == nullptr)
            continue;
        if (!existing->keyframes.empty())
            return a_refusal(edit, op + ": refusing: the motion already holds a controller named '" + wanted.name +
                                       "' with " + std::to_string(existing->keyframes.size()) +
                                       " key(s). Generation never writes keys and never drops them: replacing that"
                                       " track would change the action - nothing was written");
        if (existing->parent_bone == wanted.parent_bone && the_same_position(existing->rest, wanted.rest)) {
            kept[index] = 1;
            continue;
        }
        if (param_text(params, "force") != "on")
            return a_refusal(edit, op + ": refusing: the motion already holds a controller named '" + wanted.name +
                                       "' captured in a different place (parent bone '" +
                                       (existing->parent_bone.empty() ? std::string("(the world)")
                                                                      : existing->parent_bone) +
                                       "', rest " + std::to_string(static_cast<double>(existing->rest.x)) + "," +
                                       std::to_string(static_cast<double>(existing->rest.y)) + "," +
                                       std::to_string(static_cast<double>(existing->rest.z)) +
                                       "). Ask for force to replace it as ONE undoable action - nothing was written");
        replaced[index] = 1;
    }
    const DocumentGraph document = the_graph_the_document_holds(edit, model);
    const bool differs = document.holds && document.text != text;
    if (differs && param_text(params, "force") != "on")
        return a_refusal(edit, op + ": refusing: the graph the document holds for '" + asset->name +
                                   "' is not the one a derivation from it plus these generated chains produces."
                                   " Something was changed after the last derivation, and this call would replace it"
                                   " with nothing left to say it was there. Ask for force to replace it as ONE"
                                   " undoable action - nothing was written");
    EditData next = edit;
    WriteAccount deltas;
    std::size_t created = 0;
    for (std::size_t index = 0; index < tracks.size(); index++) {
        if (kept[index] != 0)
            continue;
        if (replaced[index] != 0) {
            WrittenEdit dropped = a_controller_track_dropped(next, ControllerTrackDrop{model, tracks[index].name});
            if (!dropped.landed())
                return a_refusal(edit, op + ": " + dropped.problem + " - nothing was written");
            next = std::move(dropped.value);
            note_the_write(deltas, dropped);
        }
        ControllerKeyWrite write;
        write.model = model;
        write.name = tracks[index].name;
        write.has_track = true;
        write.parent_bone = tracks[index].parent_bone;
        write.rest = tracks[index].rest;
        write.frame = -1;
        WrittenEdit made = a_controller_key_written(next, write);
        if (!made.landed())
            return a_refusal(edit, op + ": " + made.problem + " - nothing was written");
        next = std::move(made.value);
        note_the_write(deltas, made);
        created += 1;
    }
    //   The graph the document carries is what the gesture and the solver read a controller's chain from, so the build
    //   installs it here; the model side is reconciled on the value that already carries these tracks, before any of it
    //   lands, so the write cannot fail halfway.
    const bool document_holds_this_graph = document.holds && document.text == text;
    if (!document_holds_this_graph) {
        const MotionValue *probe = next.motion_of(model);
        std::string match_error;
        if (built == nullptr || probe == nullptr ||
            !ik_constraint_graph_matches_model(*built, asset->skeleton, asset->name, *probe, match_error))
            return a_refusal(edit, op + ": the graph this call would install does not match '" + asset->name + "': " +
                                       match_error + " - nothing was written");
        GraphWrite graph_write;
        graph_write.model = model;
        graph_write.present = true;
        graph_write.text = text;
        graph_write.source = kTheGraphComesFromTheControllers;
        graph_write.origin = kTheGraphComesFromTheControllers;
        WrittenEdit written_graph = a_graph_written(next, graph_write);
        if (!written_graph.landed())
            return a_refusal(edit, op + ": the graph this call built cannot be installed into this session:" +
                                       written_graph.problem + " - nothing was written");
        next = std::move(written_graph.value);
        note_the_write(deltas, written_graph);
    }
    std::size_t replaces = 0;
    for (const char one : replaced)
        replaces += one != 0 ? 1 : 0;
    const std::string named =
        op + ": " + the_model_cell(edit, asset, model) + ": " + std::to_string(built->constraints.size()) +
        " constraint(s) (" + (hit ? "the cell answered this call" : "the cell was built now") + "), " +
        std::to_string(generated) + " generated over " + std::to_string(chains) + " recognized chain(s) and " +
        std::to_string(derived) + " from the model's own IK untouched, and the plan names the controller(s) " +
        a_name_list(controllers);
    const std::string moved = std::to_string(created) + " controller track(s) were created in this model's motion" +
                              (replaces == 0 ? std::string()
                                             : (", " + std::to_string(replaces) +
                                                " of them replacing a track captured in another place (force was"
                                                " named)")) +
                              ", the graph these chains are is the document's own graph cell now"
                              " (source=controller), and one undo step puts back the graph and the controller tracks"
                              " this session held before";
    const std::string still = "the motion already carries every controller track this plan names and the document"
                              " already holds this graph, so nothing was written and no step was made";
    const bool landed = !deltas.empty();
    if (!hit || landed)
        store.hold_the_controller_graph(landed ? next.identity() : edit.identity(), model, asset->key.text(), text, built,
                                        controllers, tracks, derived, generated, chains);
    const DerivedStore::ControllerGraphSlot &cell = store.controller_graph;
    const DocumentGraph after = the_graph_the_document_holds(landed ? next : edit, model);
    const std::string data =
        "{" + a_json_cell("model", json::quote(the_model_identity_cell(edit, model))) + "," +
        a_json_cell("model_name", json::quote(asset->name)) + "," +
        a_json_cell("source", json::quote(kTheGraphComesFromTheControllers)) + "," +
        a_json_cell("hit", hit ? "true" : "false") + "," +
        a_json_cell("constraints", json::integer(static_cast<long long>(cell.graph->constraints.size()))) + "," +
        a_json_cell("derived", json::integer(static_cast<long long>(derived))) + "," +
        a_json_cell("generated", json::integer(static_cast<long long>(generated))) + "," +
        a_json_cell("chains", json::integer(static_cast<long long>(chains))) + "," +
        a_json_cell("controllers", a_json_list(controllers)) + "," +
        a_json_cell("created", json::integer(static_cast<long long>(created))) + "," +
        a_json_cell("replaced", json::integer(static_cast<long long>(replaces))) + "," +
        a_json_cell("stored_bytes", json::integer(cell.bytes())) + "," +
        a_json_cell("document", json::quote(the_document_cell(after, text))) + "}";
    if (!landed) {
        AnswerWith<EditData> answer = an_answer_that_moved_nothing(edit, named + "; " + still);
        answer.reading.text = data;
        return answer;
    }
    AnswerWith<EditData> answer = an_answer(std::move(next), std::move(deltas), named + "; " + moved);
    answer.reading.text = data;
    return answer;
}

//   The face and the purity are read off the implementations, never written in a declaration: these lines are what
//   proves it. Reading a graph writes nothing; a controller build writes the edit data and nothing else, and neither
//   touches a cell of this layer's state.
static_assert(writes_of_the_implementation<decltype(&the_graph_derived)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_controllers_built)> == Writes{true, false, false});
static_assert(!touches_the_state_of_the_implementation<decltype(&the_graph_derived)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_controllers_built)>);

template <class Implementation>
Operator a_graph_reading(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_the_implementation(run);
    return op;
}

}

void register_the_graph_family() {
    Operator build_ik_graph = a_graph_reading("build_ik_graph", OperatorVisibility::Internal, the_graph_derived);
    build_ik_graph.summary =
        "derive this model's IK constraint graph from its own PMX IK and hold it in this layer's store, then answer what"
        " the derivation carries: which model, how many constraints, how many bytes the store's cell holds, whether the"
        " cell answered this call or was built now, and what the document's own graph cell holds. A graph the document"
        " carries that is not the one a derivation produces is refused by name unless force is given, and force only"
        " lets the reading answer: no cell of the value is written";
    build_ik_graph.params = {
        OperatorParam{"force", false,
                      "on = read the derivation even when the graph the document holds is not the one a derivation"
                      " produces; off = the default: that graph is refused by name",
                      "on,off", ParamType::Switch},
        OperatorParam{"model", false,
                      "which model this call is about, by the identity the readings report (#3); left out (or None)"
                      " means the model this session is on. A position is not an identity, and a name no model of this"
                      " scene carries is refused by name",
                      "", ParamType::Text}};
    build_ik_graph.answer_data = AnswerData{
        "what the derivation of this model's own PMX IK carries, and what the document's graph cell holds",
        {{"model", DataType::Text},
         {"model_name", DataType::Text},
         {"source", DataType::Text},
         {"hit", DataType::Boolean, false, {}, "whether the store answered this call instead of deriving now"},
         {"constraints", DataType::Integer},
         {"stored_bytes", DataType::Integer},
         {"document", DataType::Text}}};
    add_operator(build_ik_graph);

    Operator build_controllers =
        a_graph_reading("build_controllers", OperatorVisibility::Visible, the_controllers_built);
    build_controllers.summary =
        "derive this model's arm chains into a constraint graph and install it: one constraint per recognized chain"
        " (source=controller), the two controller tracks that come with it written into this model's motion, and the"
        " graph itself written into the graph cell the document carries, all as one undoable action. The answer says"
        " which model, how many constraints were derived and how many generated, how many chains were recognized,"
        " which controllers the plan names, how many tracks this call created, how many bytes the store's cell holds,"
        " and whether the cell answered this call or was built now. A model whose arms cannot be recognized, a"
        " controller whose name is a bone's, a track that already carries keys, and a track captured in another place"
        " are refused by name; a graph the document carries that is not the one this build produces is refused unless"
        " force is given, and force replaces it as ONE undoable action";
    build_controllers.params = {
        OperatorParam{"force", false,
                      "on = read the build even when the graph the document holds is not the one this build produces;"
                      " off = the default: that graph is refused by name",
                      "on,off", ParamType::Switch},
        OperatorParam{"model", false,
                      "which model this call is about, by the identity the readings report (#3); left out (or None)"
                      " means the model this session is on. A position is not an identity, and a name no model of this"
                      " scene carries is refused by name",
                      "", ParamType::Text}};
    build_controllers.answer_data = AnswerData{
        "what the controller build carries: how many constraints it derived and generated, which chains it"
        " recognized, and which controllers its plan names",
        {{"model", DataType::Text},
         {"model_name", DataType::Text},
         {"source", DataType::Text},
         {"hit", DataType::Boolean, false, {}, "whether the store answered this call instead of building now"},
         {"constraints", DataType::Integer},
         {"derived", DataType::Integer},
         {"generated", DataType::Integer},
         {"chains", DataType::Integer},
         {"controllers", DataType::List, false, {}, "the name of each controller the plan names"},
         {"created", DataType::Integer, false, {}, "how many controller tracks this call wrote into the motion"},
         {"replaced", DataType::Integer, false, {},
          "how many of those tracks replaced one captured in another place (force was named)"},
         {"stored_bytes", DataType::Integer},
         {"document", DataType::Text}}};
    add_operator(build_controllers);
}

}
}