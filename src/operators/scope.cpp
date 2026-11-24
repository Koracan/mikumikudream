#include "operators/scope.h"

namespace mmdm {
namespace operators {

Scope::Scope(session::Session &session) : session_(session) { OperatorDoor::instance().enter(*this); }

Scope::~Scope() {
    //   A close never throws out of a destructor: the scope is put away even when a listener does throw.
    try {
        OperatorDoor::instance().leave(*this);
    } catch (...) {
    }
}

}
}
