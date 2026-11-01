#include "render/render_frame_declaration.h"

#include "cpu_render/renderer.h"
#include "render/frame_image.h"

namespace mmdm {
namespace render {

const char *const kRenderFrameSummary =
    "draw the frame this session stands on into a PNG with the session's own camera and display switches,"
    " and move nothing; the answer names the file it wrote";

std::vector<OperatorParam> render_frame_params() {
    return {
        {"output", true, "where the PNG is written (an empty path writes nothing)", "", ParamType::Text, kWayInvoke},
        {"device", false,
         "the renderer this run draws with, one of the values cell (cpu or gpu); without it this run draws with"
         " the renderer the session carries, and an override changes nothing outside this one run",
         std::string(std::string(cpu_render::kCpuRendererName) + "," + cpu_render::kGpuRendererName), ParamType::Text,
         kWayInvoke},
    };
}

std::string render_frame_answer_line(const FrameImageOutcome &outcome) {
    return "render_frame: path=\"" + outcome.path + "\" bytes=" + std::to_string(outcome.bytes) +
           " sha256=" + outcome.sha256 + " width=" + std::to_string(outcome.width) +
           " height=" + std::to_string(outcome.height) + " renderer=\"" + outcome.renderer + "\" backend=\"" +
           outcome.backend + "\" adapter=\"" + outcome.adapter + "\"" +
           " devices=" + std::to_string(outcome.facts.devices) + " targets=" + std::to_string(outcome.facts.targets) +
           " pipelines=" + std::to_string(outcome.facts.pipelines) +
           " static_geometry_uploads=" + std::to_string(outcome.facts.static_geometry_uploads) +
           " bone_overlay_beats=" + std::to_string(outcome.facts.bone_overlay_beats) +
           " bone_overlay_rebuilds=" + std::to_string(outcome.facts.bone_overlay_rebuilds) +
           " bone_overlay_capacity_bytes=" + std::to_string(outcome.facts.bone_overlay_capacity_bytes);
}

} // namespace render
} // namespace mmdm
