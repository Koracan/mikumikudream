#pragma once

#include "session_next/session.h"

#include <utility>

namespace mmdm {
namespace session {

//   Landing: the cells the call wrote come from the payload, every other cell moves over from the session it landed
//   on. The session it lands on is an rvalue reference, so a landing cannot copy the session it replaces: an lvalue
//   argument does not compile.
inline Session land(Session &&onto, Nothing) { return std::move(onto); }

inline Session land(Session &&onto, TheView parcel) {
    return Session(std::move(onto.edit_), std::move(parcel.view), std::move(onto.history_));
}

inline Session land(Session &&onto, TheEdit parcel) {
    return Session(std::move(parcel.edit), std::move(onto.view_), std::move(onto.history_));
}

inline Session land(Session &&onto, TheBoth parcel) {
    return Session(std::move(parcel.edit), std::move(parcel.view), std::move(onto.history_));
}

inline Session land(Session &&onto, TheHistory parcel) {
    return Session(std::move(onto.edit_), std::move(onto.view_), std::move(parcel.history));
}

inline Session land(Session &&onto, TheBothAndTheHistory parcel) {
    return Session(std::move(parcel.edit), std::move(onto.view_), std::move(parcel.history));
}

}
}
