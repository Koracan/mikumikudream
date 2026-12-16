#pragma once

#include "session/edit_data.h"
#include "core/text_builder.h"
#include "core/viewport_site.h"
#include "operators/operator.h"

#include <cstddef>
#include <string>
#include <string_view>
#include <vector>

namespace mmdm {
namespace session {
class View;
}
namespace operators {

//   The pixel pair a call stands on, read off the two cells the call itself names: the canvas belongs to whoever asked
//   (the window's own widget, a script's own declaration) and this layer reaches no widget, so a call that names none is
//   refused here by name instead of being handed one nobody asked for.
template <class Args> ViewportSite canvas_a_call_names(const Args &params, std::string_view op, std::string *refusal) {
    ViewportSite site;
    const bool named_width = static_cast<bool>(params.width);
    const bool named_height = static_cast<bool>(params.height);
    if (named_width)
        site.width = static_cast<int>(*params.width);
    if (named_height)
        site.height = static_cast<int>(*params.height);
    if (!named_width || !named_height) {
        TextBuilder why;
        why.literal(op).literal(": refusing: this call names no canvas (");
        if (!named_width)
            why.literal("width");
        if (!named_width && !named_height)
            why.literal(" and ");
        if (!named_height)
            why.literal("height");
        why.literal(
            " of the viewport that asked): a canvas belongs to the caller, so there is none to stand on; nothing"
            " was done");
        refuse(refusal, why);
        return ViewportSite();
    }
    if (!site.known()) {
        refuse(refusal, TextBuilder()
                            .literal(op)
                            .literal(": refusing: the canvas this call names is ")
                            .integer(site.width)
                            .literal("x")
                            .integer(site.height)
                            .literal(" (both sides must be > 0), so it stands on no pixels; nothing was done"));
        return ViewportSite();
    }
    return site;
}
//   The sentences the three calls that stand on a canvas carry in their parameter tables, so the two cells are
//   described in one place instead of three paraphrases of one fact.
const char *width_parameter_summary();
const char *height_parameter_summary();

void install_cpu_renderer_once();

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
BonePixel pixel_of_a_bone(const EditData &edit, const session::View &view, ViewportSite site, int bone);

struct PickReading {
    int frame = -1;
    int width = 0;
    int height = 0;
    double x = 0.0;
    double y = 0.0;
    int model = -1;
    std::string model_identity;
    std::string model_name;
    std::string camera_source;
    bool hit = false;
    std::string handle;
    std::string shape;
    int bone = -1;
    std::string bone_name;
    std::string controller;
    double t = -1.0;
    double depth = 0.0;
    double pixel_distance = 0.0;
    double marker_reach = 0.0;
    std::size_t candidates = 0;
    std::size_t hits = 0;
    std::string problem;
};

}
}
