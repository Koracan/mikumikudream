// render_frame 的无头那一路：模型、动作、起始帧、帧号与输出路径进，盘上一张 PNG 出。
#include "core/switch.h"
#include "io/json_writer.h"
#include "operators/registry.h"
#include "render/frame_image.h"
#include "session/viewport_scene.h"

#include <string>
#include <vector>

namespace mmdm {
namespace {

std::string device_help() {
    return std::string("the renderer this run draws with, one of ") + render::kRenderDeviceNames +
           " (default " + render::kDefaultRenderDevice +
           "). A name this build does not carry is refused by name; it changes nothing outside this"
           " one run";
}

bool device_accepted(const std::string &name) {
    const std::string accepted = render::kRenderDeviceNames;
    std::size_t begin = 0;
    while (begin <= accepted.size()) {
        const std::size_t comma = accepted.find(',', begin);
        const std::string item = accepted.substr(begin, comma == std::string::npos ? std::string::npos
                                                                                  : comma - begin);
        if (item == name) return true;
        if (comma == std::string::npos) break;
        begin = comma + 1;
    }
    return false;
}

std::string display_help(const char *what) {
    return std::string("whether this run draws ") + what + " (default on, the value the display"
           " declaration itself carries); a pin for this one run only, exactly like --device - the"
           " session's own switch is set by render_display";
}

//   不给就是 cpu_render 那份声明自己的缺省（三个都是 on），所以不带这三个参数的旧命令字节不变。
bool read_display(const Params &params, cpu_render::DisplayOptions *out, std::string *why) {
    const char *const names[3] = {"gizmo", "grid", "axes"};
    bool *const cells[3] = {&out->gizmo, &out->grid, &out->axes};
    for (int i = 0; i < 3; ++i) {
        mmdm::Switch value = *cells[i] ? mmdm::Switch::On : mmdm::Switch::Off;
        if (!mmdm::parse_switch_or_default(mmdm::param_text(params, names[i]), value, &value)) {
            *why = std::string("render_frame: --") + names[i] + " takes " + mmdm::switch_expectation() +
                   " and '" + mmdm::param_text(params, names[i]) +
                   "' is neither; nothing was done";
            return false;
        }
        *cells[i] = value == mmdm::Switch::On;
    }
    return true;
}

std::string answer_line(const render::FrameImageOutcome &outcome) {
    return "render_frame: path=\"" + outcome.path + "\" bytes=" + std::to_string(outcome.bytes) +
           " sha256=" + outcome.sha256 + " width=" + std::to_string(outcome.width) +
           " height=" + std::to_string(outcome.height) + " renderer=\"" + outcome.renderer +
           "\" backend=\"" + outcome.backend + "\" adapter=\"" + outcome.adapter + "\"";
}

std::string answer_data(const render::FrameImageOutcome &outcome) {
    return std::string("{\"path\":") + json::quote(outcome.path) +
           ",\"bytes\":" + json::integer(outcome.bytes) +
           ",\"sha256\":" + json::quote(outcome.sha256) +
           ",\"width\":" + json::integer(outcome.width) +
           ",\"height\":" + json::integer(outcome.height) +
           ",\"renderer\":" + json::quote(outcome.renderer) +
           ",\"backend\":" + json::quote(outcome.backend) +
           ",\"adapter\":" + json::quote(outcome.adapter) + "}";
}

}  // namespace

Operator make_render_frame_operator() {
    Operator op{"render_frame", {kWayExecute, /*writes_edit_data=*/false,
                                 /*answer_carries_data=*/true, OperatorVisibility::Visible}};
    op.summary =
        "draw one frame into a PNG with no window at all: the model, the motion, the frame this run"
        " names, and where to write it; the answer names the file it wrote (path, bytes, sha256, size,"
        " renderer, backend, adapter)";
    op.params = {
        {"model", true, "the PMX model this frame is assembled from", "", ParamType::Text},
        {"motion", false,
         "the VMD motion to play (optional; without it every frame is the rest pose)", "",
         ParamType::Text},
        {"start", false, "the first frame this run evaluates (default 0)", "", ParamType::Integer},
        {"frame", false, "the frame to draw (default 0)", "", ParamType::Integer},
        {"output", true, "where the PNG is written (an empty path writes nothing)", "", ParamType::Text},
        {"device", false, device_help(), render::kRenderDeviceNames, ParamType::Text},
        {"gizmo", false, display_help("the handles over the selected bone"), "", ParamType::Switch,
         kWayExecute},
        {"grid", false, display_help("the world grid"), "", ParamType::Switch, kWayExecute},
        {"axes", false, display_help("the three world axes (red x, green y, blue z)"), "",
         ParamType::Switch, kWayExecute},
    };
    op.execute = [](const Params &params) -> OperatorResult {
        OperatorResult result;
        const std::string output = param_text(params, "output");
        if (output.empty()) {
            result.refuse("render_frame needs --output: a frame that is written nowhere is not a frame;"
                          " nothing was done");
            return result;
        }
        const std::string device = param_text(params, "device");
        if (!device.empty() && !device_accepted(device)) {
            result.refuse("render_frame cannot draw with '" + device + "': it takes " +
                          render::kRenderDeviceNames +
                          " and a misspelled name is never quietly turned into the default one;"
                          " nothing was done");
            return result;
        }

        gui::ViewportSceneRequest scene_request;
        scene_request.model_path = param_text(params, "model");
        scene_request.motion_path = param_text(params, "motion");
        // 装配的缺省摆放（第二个实例沿 x +12）：留空会让两个实例叠在同一处。
        scene_request.instances_spec = gui::kDefaultInstancesSpec;
        for (const char *const name : {"start", "frame"}) {
            int frame = 0;
            if (const std::string why = param_integer(params, "render_frame", name, &frame);
                !why.empty()) {
                result.refuse(why);
                return result;
            }
            if (frame < 0) {
                result.refuse("render_frame does not take a negative --" + std::string(name) +
                              " (both the frame to start from and the frame to draw count from 0);"
                              " nothing was done");
                return result;
            }
            if (std::string(name) == "start") scene_request.start_frame = frame;
            else scene_request.frame = frame;
        }
        if (scene_request.frame < scene_request.start_frame) {
            result.refuse("render_frame cannot draw frame " + std::to_string(scene_request.frame) +
                          " which is before --start " + std::to_string(scene_request.start_frame) +
                          ": the frame to draw has to be evaluated first; nothing was done");
            return result;
        }

        const gui::ViewportScene scene = gui::build_viewport_scene(scene_request);
        for (const std::string &line : scene.log) result.log.push_back(line);
        if (!scene.ok) {
            if (!scene.error.empty()) result.log.push_back(log_line(LogLevel::Fail, scene.error));
            result.log.push_back(log_line(LogLevel::Fail,
                                          "render_frame: the frame cannot be assembled (the reason is"
                                          " named above), so no picture was written"));
            result.ok = false;
            return result;
        }

        render::FrameImageRequest request;
        request.scene = &scene;
        std::string display_problem;
        if (!read_display(params, &request.display, &display_problem)) {
            result.refuse(display_problem);
            return result;
        }
        // 一帧的尺寸就是装配那一份请求的缺省那一对，这里不写第二份字面量。
        request.width = scene_request.width;
        request.height = scene_request.height;
        request.device = device;
        request.path = output;
        const render::FrameImageOutcome outcome = render::render_a_frame(request);
        if (outcome.refused) {
            result.refuse(outcome.problem);
            return result;
        }
        if (!outcome.ok) {
            result.log.push_back(log_line(LogLevel::Fail, "render_frame: " + outcome.problem));
            result.ok = false;
            return result;
        }

        OperatorOutput product;
        product.role = "png";
        product.path = outcome.path;
        product.bytes = outcome.bytes;
        product.sha256 = outcome.sha256;
        result.outputs.push_back(product);
        result.log.push_back(log_line(LogLevel::Ok, answer_line(outcome)));
        result.data_json = answer_data(outcome);
        result.ok = true;
        return result;
    };
    return op;
}

}  // namespace mmdm
