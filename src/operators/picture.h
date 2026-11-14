#pragma once

#include "session/edit_data.h"
#include "core/viewport_site.h"
#include "operators/operator.h"

#include <string>

namespace mmdm {
namespace session {
class View;
}
namespace operators {

//   The pixel pair a call stands on, read off the two cells the call itself names: the canvas belongs to whoever asked
//   (the window's own widget, a script's own declaration) and this layer reaches no widget, so a call that names none is
//   refused here by name instead of being handed one nobody asked for.
ViewportSite the_canvas_a_call_names(const Params &params, const std::string &op, std::string *refusal);
//   The sentences the three calls that stand on a canvas carry in their parameter tables, so the two cells are
//   described in one place instead of three paraphrases of one fact.
const char *the_width_parameter_summary();
const char *the_height_parameter_summary();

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
