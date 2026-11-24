#pragma once

#include "session/session.h"

#include <cstddef>
#include <tuple>
#include <type_traits>
#include <utility>

namespace mmdm {
namespace session {

namespace written_cells {

//   Where a cell stands in the pack an answer wrote, and past the end of the pack when the answer did not write it.
template <class Cell, class... Written> struct rank_of : std::integral_constant<std::size_t, 0> {};

template <class Cell, class First, class... Rest>
struct rank_of<Cell, First, Rest...>
    : std::integral_constant<std::size_t, std::is_same<Cell, First>::value ? 0 : 1 + rank_of<Cell, Rest...>::value> {};

template <class Cell, class... Written> constexpr bool carries = rank_of<Cell, Written...>::value < sizeof...(Written);

//   The cell an answer wrote, out of the pack it wrote. An answer that did not write it has none to hand out.
template <class Cell, class... Written> Cell &cell_of(std::tuple<Written...> &cells) {
    static_assert(carries<Cell, Written...>, "the answer wrote no cell of this type");
    return std::get<rank_of<Cell, Written...>::value>(cells);
}

//   The cell a landing keeps: the answer's own when it wrote it, the one the landing stood on otherwise, which is the
//   one it already holds and nothing is moved over it.
template <class Cell, class... Written> void land_cell(Cell &onto, std::tuple<Written...> &cells) {
    if constexpr (carries<Cell, Written...>)
        onto = std::move(std::get<rank_of<Cell, Written...>::value>(cells));
}

template <class Given, class = void> struct pack_of {
    static constexpr bool there = false;
};

template <class Given> struct pack_of<Given, std::void_t<decltype(std::declval<Given &>().cells)>> {
    static constexpr bool there = true;
};

}

//   Landing: the cells the answer wrote come out of it into the session it lands on, and every other cell is the one that
//   session already holds. The session is landed where it stands, so a call moves the cells it wrote and not the session
//   itself around them; an answer that wrote nothing writes no cell at all.
//
//   A whole session is the other shape a landing takes: every cell of the one given comes over, which is what a failed
//   layer puts back, and it is still this one place that writes a session.
template <class Given> void land(Session &onto, Given &&given) {
    if constexpr (std::is_same_v<std::decay_t<Given>, Session>) {
        onto.edit_ = std::move(given.edit_);
        onto.view_ = std::move(given.view_);
        onto.history_ = std::move(given.history_);
    } else if constexpr (written_cells::pack_of<Given>::there) {
        written_cells::land_cell(onto.edit_, given.cells);
        written_cells::land_cell(onto.view_, given.cells);
        written_cells::land_cell(onto.history_, given.cells);
    }
}

}
}
