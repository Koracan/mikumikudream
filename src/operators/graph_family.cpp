#include "operators/graph_family.h"

#include "core/model_asset.h"
#include "eval/ik_constraint_graph.h"
#include "eval/ik_derive.h"
#include "eval/ik_generate.h"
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

DocumentGraph graph_the_document_holds(const EditData &edit, std::size_t model) {
    DocumentGraph out;
    const GraphValue *carried = edit.graph_of(model);
    if (carried == nullptr || !carried->present())
        return out;
    out.holds = true;
    out.text = carried->text();
    return out;
}

const char *document_cell(const DocumentGraph &held, const std::string &derived) {
    if (!held.holds)
        return kTheDocumentHoldsNoGraph;
    return held.text == derived ? kTheDocumentHoldsThisGraph : kTheDocumentHoldsAnotherGraph;
}

//   What a derivation read: the model it was asked about, the graph the store's cell holds for it (how many constraints
//   and bytes), whether that cell answered this call or was built now, and what the document's own graph cell holds.
void write_the_derived_graph_data(OperatorData data, const std::string &model_identity, const std::string &model_name,
                                  bool hit, std::size_t constraints, std::size_t stored_bytes, const char *document) {
    data.key("model").text(model_identity);
    data.key("model_name").text(model_name);
    data.key("source").text(kTheGraphComesFromTheModel);
    data.key("hit").truth(hit);
    data.key("constraints").integer(static_cast<long long>(constraints));
    data.key("stored_bytes").integer(static_cast<long long>(stored_bytes));
    data.key("document").text(document);
}

//   What a controller build did: the constraints it derived and generated, the chains it recognized, the controllers its
//   plan names, the tracks it created (and how many of those replaced one captured in another place), the bytes the
//   store's cell holds, and what the document's graph cell holds afterwards.
void write_the_controller_build_data(OperatorData data, const std::string &model_identity,
                                     const std::string &model_name, bool hit, std::size_t constraints,
                                     std::size_t derived, std::size_t generated, std::size_t chains,
                                     const std::vector<std::string> &controllers, std::size_t created,
                                     std::size_t replaced, std::size_t stored_bytes, const char *document,
                                     bool landed) {
    data.key("model").text(model_identity);
    data.key("model_name").text(model_name);
    data.key("source").text(kTheGraphComesFromTheControllers);
    data.key("hit").truth(hit);
    data.key("constraints").integer(static_cast<long long>(constraints));
    data.key("derived").integer(static_cast<long long>(derived));
    data.key("generated").integer(static_cast<long long>(generated));
    data.key("chains").integer(static_cast<long long>(chains));
    data.key("controllers").begin_array();
    for (const std::string &name : controllers)
        data.text(name);
    data.end_array();
    data.key("created").integer(static_cast<long long>(created));
    data.key("replaced").integer(static_cast<long long>(replaced));
    data.key("stored_bytes").integer(static_cast<long long>(stored_bytes));
    data.key("document").text(document);
    data.key(landed ? "written" : "no_op").truth(true);
}

//   The derivation the model's own PMX IK carries, put in the store's derived-graph cell: the cell's key is the file's
//   own identity, so one file is derived once however many calls ask about it.
Answer graph_derived(const Params &params, OperatorData data, const EditData &edit, const session::View &view,
                     const session::EditStack &) {
    Answer answer;
    if (edit.models() == 0) {
        answer.refuse("build_ik_graph: refusing: this scene holds 0 model instance(s), so there is no PMX IK to derive"
                      " a constraint graph from; nothing was written");
        return answer;
    }
    std::size_t model = 0;
    std::string refusal;
    if (!model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model, &refusal)) {
        answer.refuse("build_ik_graph: refusing: " + refusal + "; nothing was done");
        return answer;
    }
    bind_the_assets(edit);
    const ModelAsset *asset = asset_of(edit, model);
    if (asset == nullptr) {
        answer.refuse("build_ik_graph: refusing: the model this call names names no file this session parsed, so there"
                      " is no skeleton to derive a constraint graph from; nothing was written");
        return answer;
    }
    DerivedStore &store = derived_store();
    const std::string key = asset->key.text();
    const DerivedStore::DerivedGraphSlot *held = store.graph_derived_from(key);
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
            return answer;
        }
        IkConstraintGraph built;
        ik_constraint_graph_capture_model(built, asset->skeleton, asset->name);
        built.constraints = std::move(constraints);
        text = ik_constraint_graph_to_text(built);
        store.note_the_graph_derived_from(key, text, std::make_shared<const IkConstraintGraph>(std::move(built)));
    }
    const DocumentGraph document = graph_the_document_holds(edit, model);
    const bool differs = document.holds && document.text != text;
    if (differs && !param_switch(params, "force")) {
        answer.refuse("build_ik_graph: refusing: the graph the document holds for '" + asset->name +
                      "' is not the one a derivation from it produces. This call derives and stores its own result and"
                      " writes no cell of the value, so it will not answer as if the document stood on that graph - ask"
                      " for force to read the derivation anyway; nothing was written");
        return answer;
    }
    const DerivedStore::DerivedGraphSlot *slot = store.graph_derived_from(key);
    if (slot == nullptr || slot->graph == nullptr) {
        answer.refuse("build_ik_graph: refusing: the derivation could not be held in this layer's store; nothing was"
                      " written");
        return answer;
    }
    write_the_derived_graph_data(data, model_identity_cell(edit, model), asset->name, hit,
                                 slot->graph->constraints.size(), slot->bytes(), document_cell(document, text));
    return answer;
}

bool same_position(const Vec3 &left, const Vec3 &right) {
    return left.x == right.x && left.y == right.y && left.z == right.z;
}

//   The graph a controller build produces: the derived half plus one constraint per recognized arm chain, with the
//   controller tracks that come with them. The build is the two writes that make the controllers usable - one track per
//   controller, then the graph the document's own cell carries - and they land together, so one undo step takes both back.
//   The store's own cell answers a second call on the same value and model.
AnswerWith<EditData> controllers_built(const Params &params, OperatorData data, const EditData &edit,
                                       const session::View &view, const session::EditStack &) {
    const std::string op = "build_controllers";
    if (edit.models() == 0)
        return a_refusal(edit, op + ": refusing: this scene holds 0 model instance(s), so there is no skeleton to"
                                    " recognize a chain in; nothing was written");
    std::size_t model = 0;
    std::string refusal;
    if (!model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model, &refusal))
        return a_refusal(edit, op + ": refusing: " + refusal + "; nothing was done");
    bind_the_assets(edit);
    const ModelAsset *asset = asset_of(edit, model);
    const ModelValue *held_model = edit.model_at(model);
    if (asset == nullptr || held_model == nullptr)
        return a_refusal(edit, op + ": refusing: the model this call names names no file this session parsed, so there"
                                    " is no skeleton to recognize a chain in; nothing was written");
    DerivedStore &store = derived_store();
    const bool hit = store.controller_graph_answers(edit.identity(), model);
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
            return a_refusal(edit,
                             op + ": refusing: no chain of this model could be recognized, so nothing was built (" +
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
        if (existing->parent_bone == wanted.parent_bone && same_position(existing->rest, wanted.rest)) {
            kept[index] = 1;
            continue;
        }
        if (!param_switch(params, "force"))
            return a_refusal(edit,
                             op + ": refusing: the motion already holds a controller named '" + wanted.name +
                                 "' captured in a different place (parent bone '" +
                                 (existing->parent_bone.empty() ? std::string("(the world)") : existing->parent_bone) +
                                 "', rest " + std::to_string(static_cast<double>(existing->rest.x)) + "," +
                                 std::to_string(static_cast<double>(existing->rest.y)) + "," +
                                 std::to_string(static_cast<double>(existing->rest.z)) +
                                 "). Ask for force to replace it as ONE undoable action - nothing was written");
        replaced[index] = 1;
    }
    const DocumentGraph document = graph_the_document_holds(edit, model);
    const bool differs = document.holds && document.text != text;
    if (differs && !param_switch(params, "force"))
        return a_refusal(edit, op + ": refusing: the graph the document holds for '" + asset->name +
                                   "' is not the one a derivation from it plus these generated chains produces."
                                   " Something was changed after the last derivation, and this call would replace it"
                                   " with nothing left to say it was there. Ask for force to replace it as ONE"
                                   " undoable action - nothing was written");
    EditData next = edit;
    std::size_t created = 0;
    for (std::size_t index = 0; index < tracks.size(); index++) {
        if (kept[index] != 0)
            continue;
        if (replaced[index] != 0) {
            WrittenEdit dropped = a_controller_track_dropped(next, ControllerTrackDrop{model, tracks[index].name});
            if (!dropped.landed())
                return a_refusal(edit, op + ": " + dropped.problem + " - nothing was written");
            next = std::move(dropped.value);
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
            return a_refusal(edit, op + ": the graph this call would install does not match '" + asset->name +
                                       "': " + match_error + " - nothing was written");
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
    }
    std::size_t replaces = 0;
    for (const char one : replaced)
        replaces += one != 0 ? 1 : 0;
    const bool landed = next.identity() != edit.identity();
    if (!hit || landed)
        store.hold_the_controller_graph(landed ? next.identity() : edit.identity(), model, asset->key.text(), text,
                                        built, controllers, tracks, derived, generated, chains);
    const DerivedStore::ControllerGraphSlot &cell = store.controller_graph;
    const DocumentGraph after = graph_the_document_holds(landed ? next : edit, model);
    write_the_controller_build_data(data, model_identity_cell(edit, model), asset->name, hit,
                                    cell.graph->constraints.size(), derived, generated, chains, controllers, created,
                                    replaces, cell.bytes(), document_cell(after, text), landed);
    if (!landed)
        return AnswerWith<EditData>(edit);
    return AnswerWith<EditData>(std::move(next));
}

//   The face and the purity are read off the implementations, never written in a declaration: these lines are what
//   proves it. Reading a graph writes nothing; a controller build writes the edit data and nothing else, and neither
//   touches a cell of this layer's state.
static_assert(writes_of_the_implementation<decltype(&graph_derived)>.empty());
static_assert(writes_of_the_implementation<decltype(&controllers_built)> == Writes{true, false, false});
static_assert(!touches_the_state_of_the_implementation<decltype(&graph_derived)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&controllers_built)>);

template <class Implementation>
Operator a_graph_reading(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_the_implementation(run);
    return op;
}

}

void register_the_graph_family() {
    Operator build_ik_graph = a_graph_reading("build_ik_graph", OperatorVisibility::Internal, graph_derived);
    build_ik_graph.summary =
        "derive this model's IK constraint graph from its own PMX IK and hold it in this layer's store, then answer what"
        " the derivation carries: which model, how many constraints, how many bytes the store's cell holds, whether the"
        " cell answered this call or was built now, and what the document's own graph cell holds. A graph the document"
        " carries that is not the one a derivation produces is refused by name unless force is given, and force only"
        " lets the reading answer: no cell of the value is written. Its data is model, model_name, source, hit,"
        " constraints, stored_bytes and document";
    build_ik_graph.params = {
        OperatorParam{"force", false,
                      "true = read the derivation even when the graph the document holds is not the one a derivation"
                      " produces; false = the default: that graph is refused by name",
                      "true,false", ParamType::Switch},
        OperatorParam{"model", false,
                      "which model this call is about, by the identity the readings report (#3); left out (or None)"
                      " means the model this session is on. A position is not an identity, and a name no model of this"
                      " scene carries is refused by name",
                      "", ParamType::Text}};
    build_ik_graph.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_derived_graph_data(data, std::string(), std::string(), false, 0, 0, kTheDocumentHoldsNoGraph);
    };
    add_operator(build_ik_graph);

    Operator build_controllers = a_graph_reading("build_controllers", OperatorVisibility::Visible, controllers_built);
    build_controllers.summary =
        "derive this model's arm chains into a constraint graph and install it: one constraint per recognized chain"
        " (source=controller), the two controller tracks that come with it written into this model's motion, and the"
        " graph itself written into the graph cell the document carries, all as one undoable action. The answer says"
        " which model, how many constraints were derived and how many generated, how many chains were recognized,"
        " which controllers the plan names, how many tracks this call created, how many bytes the store's cell holds,"
        " and whether the cell answered this call or was built now. A model whose arms cannot be recognized, a"
        " controller whose name is a bone's, a track that already carries keys, and a track captured in another place"
        " are refused by name; a graph the document carries that is not the one this build produces is refused unless"
        " force is given, and force replaces it as ONE undoable action. Its data is model, model_name, source, hit,"
        " constraints, derived, generated, chains, the controllers the plan names, created, replaced, stored_bytes,"
        " document, and no_op when the motion already carried every track and the document already held this graph";
    build_controllers.params = {
        OperatorParam{"force", false,
                      "true = read the build even when the graph the document holds is not the one this build produces;"
                      " false = the default: that graph is refused by name",
                      "true,false", ParamType::Switch},
        OperatorParam{"model", false,
                      "which model this call is about, by the identity the readings report (#3); left out (or None)"
                      " means the model this session is on. A position is not an identity, and a name no model of this"
                      " scene carries is refused by name",
                      "", ParamType::Text}};
    build_controllers.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_controller_build_data(data, std::string(), std::string(), false, 0, 0, 0, 0,
                                        std::vector<std::string>{std::string()}, 0, 0, 0, kTheDocumentHoldsAnotherGraph,
                                        true);
        write_the_controller_build_data(data, std::string(), std::string(), true, 0, 0, 0, 0,
                                        std::vector<std::string>{}, 0, 0, 0, kTheDocumentHoldsThisGraph, false);
    };
    add_operator(build_controllers);
}

}
}
