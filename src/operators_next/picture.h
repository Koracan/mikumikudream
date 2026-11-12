#pragma once

namespace mmdm {
namespace operators {

//   The two calls that answer for the picture: render_frame draws the frame this session stands on into a file on
//   disk, and pick says what one viewport pixel has under it. Neither of them writes one of the three values.
void register_the_picture_family();

}
}
