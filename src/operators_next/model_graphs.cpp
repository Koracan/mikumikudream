#include "operators_next/model_graphs.h"

#include "eval/ik_derive.h"
#include "operators_next/derived_store.h"

#include <memory>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

//   The two names this layer gives a graph it derived itself or found nowhere. A graph the document carries answers with
//   that document's own origin cell instead.
constexpr const char *kTheGraphComesFromTheModel = "model";
constexpr const char *kTheGraphComesFromNowhere = "none";

}

const IkConstraintGraph *the_carried_graph(const EditData &edit, std::size_t model) {
    const GraphValue *carried = edit.graph_of(model);
    if (carried == nullptr || !carried->present())
        return nullptr;
    DerivedStore &derived = the_derived_store();
    const Identity key = carried->identity();
    if (derived.the_graph_parsed_for(key) == nullptr) {
        IkConstraintGraph parsed;
        std::string problem;
        if (!ik_constraint_graph_from_text(carried->text(), parsed, problem))
            return nullptr;
        derived.note_the_graph_parsed_for(key, std::move(parsed));
    }
    return derived.the_graph_parsed_for(key);
}

GraphCell the_constraint_graph_of(const EditData &edit, std::size_t model) {
    GraphCell out;
    if (const GraphValue *carried = edit.graph_of(model); carried != nullptr && carried->present()) {
        out.graph = the_carried_graph(edit, model);
        out.text = carried->text();
        out.source = carried->origin().empty() ? std::string(kTheGraphComesFromNowhere) : carried->origin();
        return out;
    }
    const ModelAsset *asset = the_asset_of(edit, model);
    if (asset == nullptr)
        return out;
    DerivedStore &derived = the_derived_store();
    const std::string key = asset->key.text();
    if (derived.the_graph_derived_from(key) == nullptr) {
        std::vector<IkConstraint> constraints;
        IkDeriveReport report;
        std::string problem;
        std::shared_ptr<const IkConstraintGraph> made;
        std::string text;
        if (ik_derive_constraints(asset->skeleton, constraints, report, problem)) {
            IkConstraintGraph graph;
            ik_constraint_graph_capture_model(graph, asset->skeleton, asset->name);
            graph.constraints = constraints;
            text = ik_constraint_graph_to_text(graph);
            made = std::make_shared<const IkConstraintGraph>(std::move(graph));
        }
        derived.note_the_graph_derived_from(key, std::move(text), std::move(made));
    }
    const DerivedStore::DerivedGraphSlot *slot = derived.the_graph_derived_from(key);
    if (slot == nullptr || slot->graph == nullptr)
        return out;
    out.graph = slot->graph.get();
    out.text = slot->text;
    out.source = kTheGraphComesFromTheModel;
    return out;
}

}
}
