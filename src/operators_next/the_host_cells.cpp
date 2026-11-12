#include "operators_next/the_host_cells.h"

namespace mmdm {
namespace operators {

bool ThePictureVersion::the_same_version(const ThePictureVersion &other) const {
    return view == other.view && edit == other.edit && pose == other.pose && physics_advanced == other.physics_advanced;
}

namespace {

const TheHostCells *&the_installed() {
    static const TheHostCells *cells = nullptr;
    return cells;
}

}

const TheHostCells &the_host_cells() {
    static const TheHostCells nothing_installed;
    const TheHostCells *installed = the_installed();
    return installed != nullptr ? *installed : nothing_installed;
}

const TheHostCells *install_the_host_cells(const TheHostCells *cells) {
    const TheHostCells *previous = the_installed();
    the_installed() = cells;
    return previous;
}

}
}
