#include "session_next/session.h"

#include <utility>

namespace mmdm {
namespace session {

Session::Session(EditData edit, View view, EditStack history)
    : edit_(std::move(edit)), view_(std::move(view)), history_(std::move(history)) {}

const EditData &Session::edit() const { return edit_; }

const View &Session::view() const { return view_; }

const EditStack &Session::history() const { return history_; }

}
}
