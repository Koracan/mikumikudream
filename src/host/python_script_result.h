#pragma once

#include "host/python_script.h"

namespace mmdm {

struct PortResult {
    std::string json = "{}";
    std::string problem;

    bool preset(PyObject *globals);
    void collect(PyObject *globals);
};

}
