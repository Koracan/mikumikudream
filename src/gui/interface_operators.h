#pragma once

namespace mmdm {
namespace gui {

//   The calls this front end adds to the one table. They are the menu rows, the panels and the pointer read as calls: a
//   name whose answer is about the window in front of the session rather than about the session itself. Their home is
//   this layer because this layer is the one that knows what a window is; the operator layer keeps only the hook a
//   family registers through.
void register_the_interface_operators();

}
}
