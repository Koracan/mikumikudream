#pragma once

#include <Python.h>

import mmdm.gizmo;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;

import mmdm.operators;

#include <string>

namespace mmdm {
namespace host {

bool read_parameter(operators::OperatorId operator_id, const operators::OperatorParam &spec, PyObject *value,
                    std::string_view &out);
bool read_parameter(operators::OperatorId operator_id, const operators::OperatorParam &spec, PyObject *value,
                    operators::Texts &out);
bool read_parameter(operators::OperatorId operator_id, const operators::OperatorParam &spec, PyObject *value,
                    operators::TextGroups &out);
bool read_parameter(operators::OperatorId operator_id, const operators::OperatorParam &spec, PyObject *value,
                    long long &out);
bool read_parameter(operators::OperatorId operator_id, const operators::OperatorParam &spec, PyObject *value,
                    double &out);
bool read_parameter(operators::OperatorId operator_id, const operators::OperatorParam &spec, PyObject *value,
                    bool &out);
bool read_parameter(operators::OperatorId operator_id, const operators::OperatorParam &spec, PyObject *value,
                    operators::Numbers &out);
bool read_parameter(operators::OperatorId operator_id, const operators::OperatorParam &spec, PyObject *value,
                    operators::ChannelCurves &out);
bool read_parameter(operators::OperatorId operator_id, const operators::OperatorParam &spec, PyObject *value,
                    operators::PoseGroups &out);

}
}
