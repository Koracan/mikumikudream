#include "render/render_frame_declaration.h"

#include "core/switch.h"
#include "cpu_render/display_options.h"
#include "cpu_render/renderer.h"
#include "render/frame_image.h" // FrameImageOutcome：那一行答案读的就是它（会话那一路也交它）

namespace mmdm {
namespace render {

const char *const kRenderFrameSummary =
    "draw one frame into a PNG: the headless entry walks one model file through a motion and draws the"
    " frame this run names, the interactive entry draws the frame this session stands on with the"
    " session's own camera and moves nothing; the answer names the file it wrote";

std::vector<OperatorParam> render_frame_params() {
    return {
        {"model", false,
         "the PMX file the headless entry assembles the frame from; the interactive entry draws the"
         " model this session already has, so it refuses --model by name instead of ignoring it",
         "", ParamType::Text, kWayExecute},
        {"motion", false,
         "the VMD file the headless entry plays; the interactive entry draws the frame this session"
         " stands on, so it refuses --motion by name instead of ignoring it",
         "", ParamType::Text, kWayExecute},
        {"start", false,
         "the first frame the headless entry evaluates (default 0); the interactive entry draws the one"
         " frame this session stands on, so it refuses --start by name instead of ignoring it",
         "", ParamType::Integer, kWayExecute},
        {"frame", false,
         "the frame the headless entry draws (default 0); the interactive entry draws the frame this"
         " session stands on, so it refuses --frame by name instead of ignoring it",
         "", ParamType::Integer, kWayExecute},
        {"gizmo", false,
         "draw the translate and rotate handles (default on); the headless entry only: the interactive"
         " entry draws the session's own display switches, so it refuses --gizmo by name instead of"
         " ignoring it",
         "", ParamType::Switch, kWayExecute},
        {"grid", false,
         "draw the ground grid (default on); the headless entry only: the interactive entry draws the"
         " session's own display switches, so it refuses --grid by name instead of ignoring it",
         "", ParamType::Switch, kWayExecute},
        {"axes", false,
         "draw the three world axes (default on); the headless entry only: the interactive entry draws"
         " the session's own display switches, so it refuses --axes by name instead of ignoring it",
         "", ParamType::Switch, kWayExecute},
        {"bones", false,
         "draw the selected model's skeleton over it, a circle at a joint that cannot translate and a"
         " square at one that can (both facing the camera), the IK targets and the selected bone"
         " (default off); the headless entry only: the interactive entry draws the session's own display"
         " switches, so it refuses --bones by name instead of ignoring it",
         "", ParamType::Switch, kWayExecute},
        {"output", true, "where the PNG is written (an empty path writes nothing); both entries write it", "",
         ParamType::Text, kWayInvoke | kWayExecute},
        {"device", false,
         "the renderer this run draws with, one of the values cell (cpu or gpu); without it the headless"
         " entry draws with cpu and the interactive entry draws with the renderer the session carries,"
         " and an override changes nothing outside this one run",
         std::string(std::string(cpu_render::kCpuRendererName) + "," + cpu_render::kGpuRendererName), ParamType::Text,
         kWayInvoke | kWayExecute},
    };
}

std::string render_frame_answer_line(const FrameImageOutcome &outcome) {
    return "render_frame: path=\"" + outcome.path + "\" bytes=" + std::to_string(outcome.bytes) +
           " sha256=" + outcome.sha256 + " width=" + std::to_string(outcome.width) +
           " height=" + std::to_string(outcome.height) + " renderer=\"" + outcome.renderer + "\" backend=\"" +
           outcome.backend + "\" adapter=\"" + outcome.adapter + "\"";
}

std::string render_frame_display_options(const Params &params, cpu_render::DisplayOptions *out) {
    struct One {
        const char *name;
        bool *cell;
        Switch unspoken;
    };
    //   缺省就是显示声明那一份（这里不写第二份缺省）：点了名的开关才把那一格换成点名的值。
    *out = cpu_render::DisplayOptions();
    const One cells[] = {{"gizmo", &out->gizmo, Switch::On},
                         {"grid", &out->grid, Switch::On},
                         {"axes", &out->axes, Switch::On},
                         {"bones", &out->bones, Switch::Off}};
    for (const One &one : cells) {
        const auto at = params.find(one.name);
        const std::string given = at == params.end() ? std::string() : at->second;
        Switch value = one.unspoken;
        if (!parse_switch_or_default(given, one.unspoken, &value)) {
            return std::string("render_frame takes ") + switch_expectation() + " for --" + one.name + ", and '" +
                   given + "' is not one of them; nothing was done";
        }
        *one.cell = value == Switch::On;
    }
    return {};
}

} // namespace render
} // namespace mmdm
