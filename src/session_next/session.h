#pragma once

#include "core/edit_data.h"
#include "session/undo.h"
#include "session/view.h"
#include "session_next/written.h"

namespace mmdm {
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
    template <class Written> friend Session land(Session &&onto, Written parcel);

    EditData edit_;
    View view_;
    EditStack history_;
};

}
}
