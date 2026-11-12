#pragma once

#include "core/merkle.h"

#include <string>

namespace mmdm {
namespace operators {

//   Where the document was last saved: the identity of the edit data at that moment.
struct TheSavePoint {
    Identity identity;
};

//   The export jobs this run holds: the one in flight and the one it ran last.
struct TheExportTable {};

//   What an operator that touches the outside world may write, and a pure one may not: the layer's own state, held
//   beside the store. An implementation that takes it is impure, and its signature is the one place that says so.
struct State {
    TheSavePoint save_point;
    std::string project_path;
    TheExportTable exports;
};

//   The one instance: this layer holds it, one per process, and the door hands it to the implementations whose
//   signature asks for it.
State &the_state();

}
}
