#pragma once

#include <string>

namespace mmdm {

//   The whole of mmdm.ops as Python source, rendered from the operator table: one private answer type and one
//   definition per operator, each parameter annotated with the type its declaration names. for_a_stub writes the form
//   an editor reads: the same signatures, an empty body and no _call.
std::string python_ops_source(bool for_a_stub);

}
