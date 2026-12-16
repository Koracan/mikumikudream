#pragma once

#include "session/edit_data.h"
#include "session/undo.h"
#include "session/view.h"

namespace mmdm {
namespace operators {
class OperatorDoor;
struct Operator;
}
namespace session {

//   The session is its three values and nothing else: it is built once, read through three accessors, and only a
//   landing replaces it.
class Session {
  public:
    Session(EditData edit, View view, EditStack history);

    const EditData &edit() const;
    const View &view() const;
    const EditStack &history() const;

  private:
    friend class operators::OperatorDoor;
    friend struct operators::Operator;
    template <class Given> void land(Given &&given);

    EditData edit_;
    View view_;
    EditStack history_;
};

}
}
