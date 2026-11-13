#pragma once

#include "session_next/session.h"

#include <cstddef>
#include <tuple>
#include <type_traits>
#include <utility>

namespace mmdm {
namespace session {

namespace the_written_cells {

//   Where a cell stands in the pack an answer wrote, and past the end of the pack when the answer did not write it.
template <class Cell, class... Written> struct the_rank_of : std::integral_constant<std::size_t, 0> {};

template <class Cell, class First, class... Rest>
struct the_rank_of<Cell, First, Rest...>
    : std::integral_constant<std::size_t,
                             std::is_same<Cell, First>::value ? 0 : 1 + the_rank_of<Cell, Rest...>::value> {};

template <class Cell, class... Written>
constexpr bool the_carries = the_rank_of<Cell, Written...>::value < sizeof...(Written);

//   The cell an answer wrote, out of the pack it wrote. An answer that did not write it has none to hand out.
template <class Cell, class... Written> Cell &the_cell_of(std::tuple<Written...> &cells) {
    static_assert(the_carries<Cell, Written...>, "the answer wrote no cell of this type");
    return std::get<the_rank_of<Cell, Written...>::value>(cells);
}

//   The cell a landing keeps: the answer's own when it wrote it, the one the landing stood on otherwise.
template <class Cell, class... Written> Cell the_landed_cell(Cell &onto, std::tuple<Written...> &cells) {
    if constexpr (the_carries<Cell, Written...>)
        return std::move(std::get<the_rank_of<Cell, Written...>::value>(cells));
    else
        return std::move(onto);
}

template <class Given, class = void> struct the_pack_of {
    static constexpr bool there = false;
};

template <class Given> struct the_pack_of<Given, std::void_t<decltype(std::declval<Given &>().cells)>> {
    static constexpr bool there = true;
};

//   The account of what the call wrote: one delta per write it made. An answer that names no cell wrote nothing, so it
//   has none to hand over.
template <class Given, class = void> struct the_account_of {
    static constexpr bool there = false;
};

template <class Given> struct the_account_of<Given, std::void_t<decltype(std::declval<Given &>().deltas)>> {
    static constexpr bool there = true;
};

}

//   Landing: the cells the answer wrote come out of it and every other cell moves over from the session it lands on. An
//   answer that wrote nothing lands by handing that session back. That session is an rvalue reference, so a landing
//   cannot copy the session it replaces.
template <class Given> Session land(Session &&onto, Given &&given) {
    if constexpr (the_written_cells::the_pack_of<Given>::there) {
        Session landed(the_written_cells::the_landed_cell<EditData>(onto.edit_, given.cells),
                       the_written_cells::the_landed_cell<View>(onto.view_, given.cells),
                       the_written_cells::the_landed_cell<EditStack>(onto.history_, given.cells));
        //   The account follows the value onto the history the landing stood on: noting a delta is an append to a value,
        //   so this stays a whole replacement and the cells themselves are still moved instead of copied.
        if constexpr (the_written_cells::the_account_of<Given>::there)
            for (const auto &delta : given.deltas)
                landed.history_.note_the_delta_of_this_scope(delta);
        return landed;
    } else {
        return std::move(onto);
    }
}

}
}
