#pragma once

#include "operators/operator.h"

#include <Python.h>

#include <string>

namespace mmdm {
namespace host {

//   One value read as the alternative its declaration names, once: no value is spelled into text here and no text is
//   parsed back, so a kind the declaration does not take is refused as a TypeError naming the operator and the
//   parameter rather than converted.
bool put_one_parameter(const std::string &operator_name, const operators::Operator &op,
                       const operators::OperatorParam &spec, PyObject *value, operators::Params &out);

}
}
