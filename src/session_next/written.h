#pragma once

#include "core/edit_data.h"
#include "session/undo.h"
#include "session/view.h"

namespace mmdm {
namespace session {

//   A call's write face is the cells it wrote and nothing else: one type per face that is used.
struct Nothing {};

struct TheView {
    View view;
};

struct TheEdit {
    EditData edit;
};

struct TheBoth {
    EditData edit;
    View view;
};

struct TheHistory {
    EditStack history;
};

struct TheBothAndTheHistory {
    EditData edit;
    EditStack history;
};

}
}
