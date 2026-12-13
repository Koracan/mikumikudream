#pragma once

#include "host/python_script.h"

#include <functional>

namespace mmdm {

struct PortResult {
    std::string json = "{}";
    std::string problem;

    bool preset(PyObject *globals);
    void collect(PyObject *globals);
};

struct PortScript {
    std::function<bool()> begin;
    PortResult result;
};

}
