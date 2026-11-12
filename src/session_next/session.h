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
    friend Session land(Session &&onto, Nothing parcel);
    friend Session land(Session &&onto, TheView parcel);
    friend Session land(Session &&onto, TheEdit parcel);
    friend Session land(Session &&onto, TheBoth parcel);
    friend Session land(Session &&onto, TheHistory parcel);
    friend Session land(Session &&onto, TheBothAndTheHistory parcel);

    EditData edit_;
    View view_;
    EditStack history_;
};

}
}
