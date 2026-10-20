#pragma once

#include "control/control_port_declaration.h"

#include <string>
#include <vector>

namespace mmdm {

struct ControlPortInterfaceOpDecl {
    const char *op;
    const char *summary;
    const char *takes;
    const ControlPortOpBlock *block;
};

struct ControlPortLifeOwner {
    bool the_host_owns_it;
    const char *refusal;
};

struct ControlPortInterfaceHalf {
    const std::vector<ControlPortInterfaceOpDecl> *ops;
    const ControlPortLifeOwner *life;
};

const ControlPortInterfaceHalf *control_port_interface_half();

}
