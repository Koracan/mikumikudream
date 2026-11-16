#pragma once

namespace mmdm {
namespace gui {

//   The calls this front end adds to the one table. Their home is this layer because this layer is the one that knows
//   what a window is; the operator layer keeps only the hook a family registers through.
void register_the_interface_operators();

}
}
