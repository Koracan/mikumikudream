#include "gui/param_groups.h"

#include "gui/screenshot.h"
#include "session/timeline.h"

#include <cstdio>
#include <cstdlib>
#include <utility>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

std::string aspect_help() {
    char buffer[200];
    std::snprintf(buffer, sizeof(buffer), "the picture aspect the session camera matrix uses (default %g = 1280/800)",
                  static_cast<double>(session::TimelineRequest().camera_aspect));
    return std::string(buffer);
}

std::string start_help() {
    char buffer[160];
    std::snprintf(buffer, sizeof(buffer), "the first frame of the range this run evaluates (default %d)",
                  session::TimelineRequest().start_frame);
    return std::string(buffer);
}

// 有真窗口且画得出来则实时预览，否则导出预览：印一个字面量就会变成第二份真相。

std::string preview_help() {
    return std::string("which preview this session is in: '") + session::kPreviewExport +
           "' runs the world continuously from the start frame to the frame asked for (bit-for-bit reproducible; "
           "what delivery and criteria read), '" +
           session::kPreviewRealTime +
           "' continues from the state it has and no scrub resets it, backwards included (the one you look at). "
           "Not given: a session with a real window that can really draw runs the real-time preview, any other "
           "session runs the export preview. The live cell is session state and set_preview changes it: it is not "
           "the project's.";
}

std::string viewport_size_help() {
    char buffer[220];
    std::snprintf(buffer, sizeof(buffer),
                  "the viewport pixels as WxH, both sides above zero (default %dx%d); assembly and "
                  "picking read this one pair",
                  kDefaultScreenshotWidth, kDefaultScreenshotHeight);
    return std::string(buffer);
}

}

const std::vector<EntryParam> &session_source_params() {
    static const std::vector<EntryParam> kParams = {
        {"model", false, true,
         "the model (.pmx) the geometry comes from; the evaluator's own skinning produces every vertex, "
         "normal and bone position this run reports"},
        {"motion", false, true,
         "the motion (.vmd) to play: its bone and morph keys land on the model this run appends, and the camera"
         " keys it carries stay out (a camera track belongs to the scene, and the door that installs one is the"
         " open_camera operator)"},
        {"start", false, true, start_help()},
    };
    return kParams;
}

const std::vector<EntryParam> &session_range_params() {
    static const std::vector<EntryParam> kParams = {
        {"profile", false, true, "the physics profile by name or path, or none for pure FK/IK with no stepping at all"},
        {"substeps", false, true,
         "physics substeps per frame; not given means the profile's own default, and a profile of none "
         "steps nothing at all"},
        {"end", false, true, "the last frame of the range (default: the motion's last frame)"},
        {"ik-graph", false, true,
         "the constraint graph (.ikgraph) this session holds; without it a grab cannot tell which chain it is about"},
    };
    return kParams;
}

const std::vector<EntryParam> &session_load_params() {
    static const std::vector<EntryParam> kParams = {
        {"project-load", false, true,
         "open the session from this project file instead; every other session-source parameter is inside that "
         "file, so it is refused together with them"},
        {"preview", false, true, preview_help()},
        {"no-frame-cache", false, false,
         "turn the frame cache off; it is only an accelerator and every byte of the result stays the same"},
        {"camera-aspect", false, true, aspect_help()},
    };
    return kParams;
}

const std::vector<EntryParam> &scrub_params() {
    static const std::vector<EntryParam> kParams = {
        {"scrub", false, true, "frames to scrub to, in the order given, comma separated (for example 0,1,2,30)"},
    };
    return kParams;
}

const std::vector<std::pair<std::string, const std::vector<EntryParam> *>> &tier_index() {
    static const std::vector<std::pair<std::string, const std::vector<EntryParam> *>> kIndex = {
        {"session_source_params", &session_source_params()},
        {"session_range_params", &session_range_params()},
        {"session_load_params", &session_load_params()},
        {"viewport_params", &viewport_params()},
    };
    return kIndex;
}

EntryParam member_param(const std::string &tier, const std::string &member) {
    for (const auto &row : tier_index()) {
        if (row.first != tier)
            continue;
        for (const EntryParam &param : *row.second) {
            if (param.name == member)
                return param;
        }
    }
    std::fprintf(stderr, "[FAIL] parameter group %s has no member %s\n", tier.c_str(), member.c_str());
    std::fflush(stderr);
    std::abort();
}

const std::vector<EntryParam> &viewport_params() {
    static const std::vector<EntryParam> kParams = {
        {"viewport-size", false, true, viewport_size_help()},
    };
    return kParams;
}

}
}
