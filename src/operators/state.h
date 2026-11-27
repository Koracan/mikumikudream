#pragma once

#include "core/merkle.h"
#include "operators/export_table.h"

#include <string>

namespace mmdm {
namespace operators {

//   Where the document was last saved: the identity of the edit data at that moment, and the file it stands on disk.
struct SavePoint {
    Identity identity;
};

//   What an operator that touches the outside world may write, and a pure one may not: the layer's own state, held
//   beside the store. An implementation that takes it is impure, and its signature is the one place that says so.
struct State {
    SavePoint save_point;
    std::string project_path;
    ExportTable exports;
    //   The shape of this run, written once by the host that is born with it: whether a real window stands in front of
    //   the session. It is the one form a birth view is drawn from, and this layer has no other way to ask.
    bool real_window = false;
};

//   The one instance: this layer holds it, one per process, and the door hands it to the implementations whose
//   signature asks for it.
State &state();

}
}
