#include "operators/state.h"

namespace mmdm {
namespace operators {

State &state() {
    static State state;
    return state;
}

}
}
