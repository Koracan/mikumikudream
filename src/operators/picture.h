#pragma once

#include "session/edit_data.h"
#include "core/viewport_site.h"

#include <functional>
#include <string>

namespace mmdm {
namespace session {
class View;
}
namespace operators {

//   The canvas this run's calls stand on: the pixel pair the view carries, and when it carries none the one this front
//   end draws at (0x0 = neither has one). The widget that draws a batch is the only thing that knows how big it is, so
//   the front end installs that one answer here; a front end with no window installs nothing and answers 0x0.
using CanvasInHand = std::function<ViewportSite()>;
void set_the_canvas_in_hand(CanvasInHand canvas);
ViewportSite the_canvas_in_hand(const session::View &view);

//   Where one bone of the model this session stands on lands in a viewport of this size, on the frame the session
//   stands on: the same camera, pose and projection the picture is drawn and the pick is judged by, so a script that
//   aims a pointer at a bone aims it at the pixel the picture puts it on. A reading: nothing is written.
struct BonePixel {
    bool ok = false;
    std::string refusal;
    int model = -1;
    std::string model_cell;
    int bone = -1;
    std::string bone_name;
    int frame = -1;
    int width = 0;
    int height = 0;
    float pixel_x = 0.0f;
    float pixel_y = 0.0f;
    Vec3 world;
};
BonePixel the_pixel_of_a_bone(const EditData &edit, const session::View &view, ViewportSite site, int bone);

//   The two calls that answer for the picture: render_frame draws the frame this session stands on into a file on
//   disk, and pick says what one viewport pixel has under it. Neither of them writes one of the three values.
void register_the_picture_family();

}
}
