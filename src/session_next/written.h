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

//   Which of the three values a payload writes. An empty face writes none of them.
struct Writes {
    bool document = false;
    bool view = false;
    bool history = false;

    constexpr bool empty() const { return !document && !view && !history; }
    constexpr bool operator==(const Writes &other) const {
        return document == other.document && view == other.view && history == other.history;
    }
    constexpr bool operator!=(const Writes &other) const { return !(*this == other); }
};

//   The face each payload names, beside the payloads it describes: a payload writes the cells whose members it carries,
//   so this is the only place a face is named and the landing reads the members themselves.
template <class Written> struct the_face_of;

template <> struct the_face_of<Nothing> {
    static constexpr Writes value{};
};

template <> struct the_face_of<TheView> {
    static constexpr Writes value{false, true, false};
};

template <> struct the_face_of<TheEdit> {
    static constexpr Writes value{true, false, false};
};

template <> struct the_face_of<TheBoth> {
    static constexpr Writes value{true, true, false};
};

template <> struct the_face_of<TheHistory> {
    static constexpr Writes value{false, false, true};
};

template <> struct the_face_of<TheBothAndTheHistory> {
    static constexpr Writes value{true, false, true};
};

}
}
