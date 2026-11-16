#pragma once

namespace mmdm {
namespace gui {

//   The properties panel's own calls: one field of it driven through one phase of editing. Their home is this layer
//   because a field is a cell of this window; the number they hold lands on the entry that owns the cell's subject.
void register_the_properties_calls();

}
}
