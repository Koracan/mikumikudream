#pragma once

#include "core/edit_data.h"
#include "session_next/row_model.h"

namespace mmdm {
namespace operators {

//   The rows the timeline panel shows, spelled from this value and from the assets its own records name: the scene's
//   camera lane at the top level, then one tree per model. The store holds the one copy, and the key it stands on is
//   the value's identity together with the identity of every asset those rows were spelled from.
const values::RowModel &the_rows_of(const EditData &edit);

//   The rows family's one registration hook: the reading that answers the panel's rows and writes none of the values.
void register_the_rows_family();

}
}
