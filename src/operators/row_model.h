#pragma once

#include "eval/ik_chains.h"
#include "session/edit_data.h"
#include "session/row_model.h"

#include <string>

namespace mmdm {
namespace operators {

//   The rows the timeline panel shows, spelled from this value and from the assets its own records name: the scene's
//   camera lane at the top level, then one tree per model. The store holds the one copy, and the key it stands on is
//   the value's identity together with the identity of every asset those rows were spelled from.
const values::RowModel &rows_of(const EditData &edit);

//   The chain one of the row model's chain rows names, resolved through the same plan those rows were spelled from: a
//   row identity answers one chain and which of its two cells it is, never a second list of chains. The token is what a
//   call passes on: the chain's own name, or its constraint when two chains share that name.
struct ChainRow {
    bool ok = false;
    std::string problem;
    std::size_t model = 0;
    bool is_switch = false;
    std::string token;
    IkChain ik_chain;
};
ChainRow chain_row_of(const EditData &edit, const values::RowIdentity &identity);

//   The rows family's one registration hook: the reading that answers the panel's rows and writes none of the values.
void register_rows_family();

}
}
