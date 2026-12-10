#pragma once

namespace mmdm {
namespace gui {

//   The one table this front end reads a call by name out of: the families the operator layer answers for. A family is
//   registered through its own hook, so adding a family is one line here and nothing else.
void install_operators();

}
}
