#include "operators_next/the_picture.h"

namespace mmdm {
namespace operators {

bool ThePictureVersion::the_same_version(const ThePictureVersion &other) const {
    return view == other.view && edit == other.edit && pose == other.pose && physics_advanced == other.physics_advanced;
}

ThePicture &the_picture_in_hand() {
    static ThePicture picture;
    return picture;
}

}
}
