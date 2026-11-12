#pragma once

#include "session_next/session.h"

#include <utility>

namespace mmdm {
namespace session {

//   Landing: the cells the call wrote come from the payload, every other cell moves over from the session it landed
//   on.
inline Session land(Session onto, Nothing) { return onto; }

inline Session land(Session onto, TheView owned) {
    return Session(std::move(onto.edit_), std::move(owned.view), std::move(onto.history_));
}

inline Session land(Session onto, TheEdit owned) {
    return Session(std::move(owned.edit), std::move(onto.view_), std::move(onto.history_));
}

inline Session land(Session onto, TheBoth owned) {
    return Session(std::move(owned.edit), std::move(owned.view), std::move(onto.history_));
}

inline Session land(Session onto, TheHistory owned) {
    return Session(std::move(onto.edit_), std::move(onto.view_), std::move(owned.history));
}

inline Session land(Session onto, TheBothAndTheHistory owned) {
    return Session(std::move(owned.edit), std::move(onto.view_), std::move(owned.history));
}

}
}
