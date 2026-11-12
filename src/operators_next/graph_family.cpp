#include "operators_next/graph_family.h"

#include "core/log_line.h"
#include "core/model_asset.h"
#include "eval/ik_constraint_graph.h"
#include "eval/ik_derive.h"
#include "eval/ik_generate.h"
#include "io/json_writer.h"
#include "operators_next/answer.h"
#include "operators_next/derived_store.h"
#include "operators_next/operator.h"
#include "operators_next/registry.h"
#include "operators_next/values.h"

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

//   The graph a controller build produces: the derived half plus one constraint per recognized arm chain, with the
//   controller tracks that come with them. The store's own cell answers a second call on the same value and model; the
//   value's graph cell is compared with, never written.
Answer the_controllers_built(const Params &params, const EditData &edit, const session::View &view,
                             const session::EditStack &) {
    Answer answer;
    answer.reading.shape = AnswerShape::Text;
    if (edit.models() == 0) {
        answer.refuse("build_controllers: refusing: this scene holds 0 model instance(s), so there is no skeleton to"
                      " recognize a chain in; nothing was written");
        answer.reading.text = answer.refusal;
        return answer;
    }
    std::size_t model = 0;
    std::string refusal;
    if (!the_model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model,
                                &refusal)) {
        answer.refuse("build_controllers: refusing: " + refusal + "; nothing was done");
        answer.reading.text = answer.refusal;
        return answer;
    }
    bind_the_assets(edit);
    const ModelAsset *asset = the_asset_of(edit, model);
    const ModelValue *held_model = edit.model_at(model);
    if (asset == nullptr || held_model == nullptr) {
        answer.refuse("build_controllers: refusing: the model this call names names no file this session parsed, so"
                      " there is no skeleton to recognize a chain in; nothing was written");
        answer.reading.text = answer.refusal;
        return answer;
    }
    DerivedStore &store = the_derived_store();
    const bool hit = store.the_controller_graph_answers(edit.identity(), model);
    std::string text;
    std::vector<std::string> controllers;
    std::size_t derived = 0;
    std::size_t generated = 0;
    std::size_t chains = 0;
    if (hit) {
        text = store.controller_graph.text;
        controllers = store.controller_graph.controllers;
        derived = store.controller_graph.derived;
        generated = store.controller_graph.generated;
        chains = store.controller_graph.chains;
    } else {
        std::vector<IkConstraint> constraints;
        IkDeriveReport derived_report;
        std::string derive_error;
        if (!ik_derive_constraints(asset->skeleton, constraints, derived_report, derive_error) &&
            derived_report.ik_bones != 0) {
            answer.refuse("build_controllers: this model's own PMX IK cannot be turned into a constraint graph:" +
                          derive_error + " - nothing was written");
            answer.reading.text = answer.refusal;
            return answer;
        }
        IkControllerPlan plan;
        ik_plan_controllers(asset->skeleton, held_model->motion(), constraints, plan);
        if (plan.usable == 0) {
            std::string refused_sides;
            for (const GeneratedArmChain &chain : plan.chains) {
                if (chain.usable)
                    continue;
                refused_sides += (refused_sides.empty() ? "" : "; ") + chain.side + ": " + chain.refusal;
            }
            answer.refuse("build_controllers: refusing: no chain of this model could be recognized, so nothing was"
                          " built (" +
                          refused_sides + ") - nothing was written");
            answer.reading.text = answer.refusal;
            return answer;
        }
        IkConstraintGraph built;
        ik_constraint_graph_capture_model(built, asset->skeleton, asset->name);
        built.constraints = constraints;
        for (const IkConstraint &constraint : plan.constraints)
            built.constraints.push_back(constraint);
        text = ik_constraint_graph_to_text(built);
        derived = constraints.size();
        generated = plan.constraints.size();
        chains = plan.usable;
        for (const ControllerTrack &track : plan.tracks)
            controllers.push_back(track.name);
        const DocumentGraph document = the_graph_the_document_holds(edit, model);
        const bool differs = document.holds && document.text != text;
        if (differs && param_text(params, "force") != "on") {
            answer.refuse("build_controllers: refusing: the graph the document holds for '" + asset->name +
                          "' is not the one a derivation from it plus these generated chains produces. This call"
                          " derives and stores its own result and writes no cell of the value, so it will not answer as"
                          " if the document stood on that graph - ask for force to read the derivation anyway; nothing"
                          " was written");
            answer.reading.text = answer.refusal;
            return answer;
        }
        store.hold_the_controller_graph(edit.identity(), model, asset->key.text(), text,
                                        std::make_shared<const IkConstraintGraph>(std::move(built)), controllers,
                                        derived, generated, chains);
    }
    const DerivedStore::ControllerGraphSlot &slot = store.controller_graph;
    if (!slot.holds || slot.graph == nullptr) {
        answer.refuse("build_controllers: refusing: the build could not be held in this layer's store; nothing was"
                      " written");
        answer.reading.text = answer.refusal;
        return answer;
    }
    const DocumentGraph document = the_graph_the_document_holds(edit, model);
    const bool differs = document.holds && document.text != text;
    const std::string message =
        "build_controllers: " +
        the_build_line(edit, model, *asset, slot.graph->constraints.size(), slot.bytes(), hit,
                       the_document_cell(document, text)) +
        "; " + std::to_string(generated) + " constraint(s) were generated over " + std::to_string(chains) +
        " chain(s), " + std::to_string(derived) +
        " came from the model's own IK untouched, and the plan names the controller(s) " + a_name_list(controllers) +
        "; the plan travels in this layer's store and is never one of the three values" +
        (differs ? "; force was named, and this call still wrote no cell: the document's graph is the one it already"
                   " held"
                 : "");
    answer.reading.text =
        "{" + a_json_cell("model", json::quote(the_model_identity_cell(edit, model))) + "," +
        a_json_cell("model_name", json::quote(asset->name)) + "," +
        a_json_cell("source", json::quote(kTheGraphComesFromTheControllers)) + "," +
        a_json_cell("hit", hit ? "true" : "false") + "," +
        a_json_cell("constraints", json::integer(static_cast<long long>(slot.graph->constraints.size()))) + "," +
        a_json_cell("derived", json::integer(static_cast<long long>(derived))) + "," +
        a_json_cell("generated", json::integer(static_cast<long long>(generated))) + "," +
        a_json_cell("chains", json::integer(static_cast<long long>(chains))) + "," +
        a_json_cell("controllers", a_json_list(controllers)) + "," +
        a_json_cell("stored_bytes", json::integer(slot.bytes())) + "," +
        a_json_cell("document", json::quote(the_document_cell(document, text))) + "}";
    answer.log.assign(1, log_line(LogLevel::Ok, message));
    return answer;
}

//   The face and the purity are read off the implementations, never written in a declaration: these lines are what
//   proves it. Both calls fill this layer's store and write none of the three values.
static_assert(writes_of_the_implementation<decltype(&the_graph_derived)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_controllers_built)>.empty());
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
    add_operator(build_ik_graph);

    Operator build_controllers =
        a_graph_reading("build_controllers", OperatorVisibility::Visible, the_controllers_built);
    build_controllers.summary =
        "derive this model's arm chains into a constraint graph and hold the result in this layer's store: one"
        " constraint per recognized chain (source=controller), with the two controller tracks that come with it, then"
        " answer which model, how many constraints were derived and how many generated, how many chains were"
        " recognized, which controllers the plan names, how many bytes the store's cell holds, and whether the cell"
        " answered this call or was built now. A model whose arms cannot be recognized is refused by name, and a graph"
        " the document carries that is not the one this build produces is refused unless force is given: no cell of the"
        " value is written";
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
    add_operator(build_controllers);
}

}
}
