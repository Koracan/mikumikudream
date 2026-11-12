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
    friend Session land(Session onto, Nothing);
    friend Session land(Session onto, TheView owned);
    friend Session land(Session onto, TheEdit owned);
    friend Session land(Session onto, TheBoth owned);
    friend Session land(Session onto, TheHistory owned);
    friend Session land(Session onto, TheBothAndTheHistory owned);

    EditData edit_;
    View view_;
    EditStack history_;
};

}
}
