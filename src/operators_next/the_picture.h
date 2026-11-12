#pragma once

#include "core/merkle.h"
#include "session/app_picture.h"

#include <string>

namespace mmdm {
namespace operators {

//   The version a picture is: the value, the view, and what the pose of that frame was then. Every cell is one a
//   reader can compute out of the three values and the store, so "is this picture the session's version" is a
//   comparison and never second bookkeeping.
struct ThePictureVersion {
    Identity view;
    Identity edit;
    std::string pose;
    bool physics_advanced = false;

    bool the_same_version(const ThePictureVersion &other) const;
};

//   The picture in hand: the batch the last assembly handed over and the version it was assembled for.
struct ThePicture {
    session::AppViewport view;
    ThePictureVersion version;
};

//   The one instance: the assembly that fills it is a machine of this layer, and a reading that answers "which picture
//   is in hand" takes it here.
ThePicture &the_picture_in_hand();

}
}
