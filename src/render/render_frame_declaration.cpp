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
         "draw the selected model's bone overlay: one marker per bone, a circle for a bone that cannot"
         " translate and a square for one that can (both facing the camera), a line to each child and the"
         " IK bone's gap filled (default off), and the gpu renderer is the only one that draws it, so the"
         " cpu renderer refuses --bones on by name; the headless entry only: the interactive entry draws"
         " the session's own display switches, so it refuses --bones by name instead of ignoring it",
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
           outcome.backend + "\" adapter=\"" + outcome.adapter + "\"" +
           " devices=" + std::to_string(outcome.facts.devices) + " targets=" + std::to_string(outcome.facts.targets) +
           " pipelines=" + std::to_string(outcome.facts.pipelines) +
           " static_geometry_uploads=" + std::to_string(outcome.facts.static_geometry_uploads) +
           " bone_overlay_beats=" + std::to_string(outcome.facts.bone_overlay_beats) +
           " bone_overlay_rebuilds=" + std::to_string(outcome.facts.bone_overlay_rebuilds) +
           " bone_overlay_expanded_vertices=" + std::to_string(outcome.facts.bone_overlay_expanded_vertices) +
           " bone_overlay_capacity_bytes=" + std::to_string(outcome.facts.bone_overlay_capacity_bytes);
}

namespace {

std::string not_a_switch(const char *name, const std::string &given) {
    return std::string("render_frame takes ") + switch_expectation() + " for --" + name + ", and '" + given +
           "' is not one of them; nothing was done";
}

std::string the_switch_given(const Params &params, const char *name) {
    const auto at = params.find(name);
    return at == params.end() ? std::string() : at->second;
}

} // namespace

std::string render_frame_display_options(const Params &params, cpu_render::DisplayOptions *out) {
    struct One {
        const char *name;
        bool *cell;
        Switch unspoken;
    };
    //   缺省就是显示声明那一份（这里不写第二份缺省）：点了名的开关才把那一格换成点名的值。
    *out = cpu_render::DisplayOptions();
    const One cells[] = {
        {"gizmo", &out->gizmo, Switch::On}, {"grid", &out->grid, Switch::On}, {"axes", &out->axes, Switch::On}};
    for (const One &one : cells) {
        const std::string given = the_switch_given(params, one.name);
        Switch value = one.unspoken;
        if (!parse_switch_or_default(given, one.unspoken, &value))
            return not_a_switch(one.name, given);
        *one.cell = value == Switch::On;
    }
    return {};
}

std::string render_frame_bones(const Params &params, const std::string &renderer, bool *asked_out) {
    const std::string given = the_switch_given(params, "bones");
    Switch asked = Switch::Off;
    if (!parse_switch_or_default(given, Switch::Off, &asked))
        return not_a_switch("bones", given);
    if (asked_out != nullptr)
        *asked_out = asked == Switch::On;
    //   骨骼叠加层只有 gpu 渲染器画：cpu 渲染器是渲染下限，不知道这一层存在，--bones on 落到它身上是具名拒绝。
    //   --bones off 什么都不要求，落到哪个渲染器上都照收。
    if (asked == Switch::Off || renderer != cpu_render::kCpuRendererName)
        return {};
    return "render_frame: the cpu renderer does not draw a bone overlay, so --bones on asks this run for a layer"
           " that renderer never draws; nothing was done";
}

} // namespace render
} // namespace mmdm
