#pragma once

#include "session/edit_data.h"
#include "eval/ik_constraint_graph.h"

#include <cstddef>
#include <string>

namespace mmdm {
namespace operators {

//   The graph one model stands on, the text it was made from, and where it came from: the document's own cell when it
//   carries one, the half its skeleton derives otherwise.
struct GraphCell {
    const IkConstraintGraph *graph = nullptr;
    std::string text;
    std::string source;
};

//   The graph the document's own cell carries, parsed once by the identity of that text: null when that cell is absent,
//   or when the text is not one this layer can parse. It is the document half only, because a graph derived from a
//   skeleton carries no controller constraint and so drives nothing.
const IkConstraintGraph *the_carried_graph(const EditData &edit, std::size_t model);

//   The graph a model stands on, read out of the store: the document's text is parsed once by its own identity and the
//   half a skeleton derives is derived once by the asset's file identity, so neither key is a pointer into a cache a
//   later session could refill.
GraphCell the_constraint_graph_of(const EditData &edit, std::size_t model);

}
}
