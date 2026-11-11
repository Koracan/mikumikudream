#include "core/__TO_REMOVE_operator_call.h"

namespace mmdm {

std::string missing_interface_layer_reason(const std::string &what) {
    return what +
           ": refusing: this front end has no window layer at all (this version composes the interface layer into the front end that links it, and the one asking here does not link it), so the interface layer's own things are not here and nothing was done";
}

}
