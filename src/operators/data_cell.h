#pragma once

#include "operators/operator.h"

#include <string>
#include <vector>

namespace mmdm {
namespace operators {

//   One path the data cell of an answer writes, as the declaration spells it: the names it takes from the top level
//   down, 'a.b' for a key of an object and 'a[].b' for a key of the object each element of a list carries. A list of
//   plain values is its own key alone, because nothing under it has a name.
struct DataPath {
    std::string path;
    DataType type;
    bool optional = false;
};

std::vector<DataPath> the_paths_of_the_declaration(const AnswerData &data);

//   Whether this run reconciles the answers it makes against their declarations. A run that says nothing pays for
//   nothing: the reconciliation reads the answer's text a second time, and no ordinary run does that.
bool the_data_cell_is_reconciled();

//   The declaration against what the answer really wrote: empty when they agree, otherwise the paths that are
//   missing, written and not declared, or written as a kind of value the declaration does not name. An answer whose
//   declaration says it has no fixed keys is passed over, and so is a refused one: a refusal answers its own sentence
//   and hands over no data cell, so a declaration behind it has nothing to be weighed against.
std::string data_cell_problem(const Operator &op, const std::string &reading_text, bool refused);

}
}
