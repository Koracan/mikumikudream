#pragma once

#include "session_next/session.h"

#include <type_traits>
#include <utility>

namespace mmdm {
namespace session {

namespace the_parcel {

//   The member a payload keeps a cell in, and none when it does not carry that cell. A payload carries a cell exactly
//   when it has a member of that cell's type.
template <class Written, class Cell, class = void> struct the_member {
    static constexpr Cell Written::*value = nullptr;
};

template <class Written> struct the_member<Written, EditData, std::void_t<decltype(&Written::edit)>> {
    static constexpr EditData Written::*value = &Written::edit;
};

template <class Written> struct the_member<Written, View, std::void_t<decltype(&Written::view)>> {
    static constexpr View Written::*value = &Written::view;
};

template <class Written> struct the_member<Written, EditStack, std::void_t<decltype(&Written::history)>> {
    static constexpr EditStack Written::*value = &Written::history;
};

template <class Cell, class Written> Cell the_landed_cell(Cell &onto, Written &parcel) {
    constexpr Cell Written::*member = the_member<Written, Cell>::value;
    if constexpr (member != nullptr)
        return std::move(parcel.*member);
    else
        return std::move(onto);
}

}

//   Landing: the cells the call wrote come from the payload, every other cell moves over from the session it landed
//   on. The session it lands on is an rvalue reference, so a landing cannot copy the session it replaces: an lvalue
//   argument does not compile.
template <class Written> Session land(Session &&onto, Written parcel) {
    return Session(the_parcel::the_landed_cell<EditData>(onto.edit_, parcel),
                   the_parcel::the_landed_cell<View>(onto.view_, parcel),
                   the_parcel::the_landed_cell<EditStack>(onto.history_, parcel));
}

}
}
