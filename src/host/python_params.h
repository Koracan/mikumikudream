#pragma once

#include "operators/operator.h"

#include <Python.h>

#include <functional>
#include <string>

namespace mmdm {
namespace host {

//   How one parameter that is not the kind its declaration names is turned into this surface's exception: the sentence
//   names the operator and the parameter, and which class carries it is the calling surface's choice.
using RefuseAParameter = std::function<void(const std::string &problem)>;

//   One value read as the alternative its declaration names, once: no value is spelled into text here and no text is
//   parsed back, so a kind the declaration does not take is refused by name rather than converted.
bool put_one_parameter(const std::string &operator_name, const operators::Operator &op,
                       const operators::OperatorParam &spec, PyObject *value, operators::Params &out,
                       const RefuseAParameter &refuse);

}
}
