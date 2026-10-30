// render_frame 的无头那一路：模型、动作、起始帧、帧号、三个显示开关与输出路径进，盘上一张 PNG 出。
#include "cpu_render/renderer_registry.h"
#include "io/json_writer.h"
#include "operators/registry.h"
#include "render/frame_image.h"
#include "render/render_frame_declaration.h"
#include "session/viewport_scene.h"

#include <string>
#include <vector>

namespace mmdm {
namespace {

std::string answer_data(const render::FrameImageOutcome &outcome) {
    return std::string("{\"path\":") + json::quote(outcome.path) + ",\"bytes\":" + json::integer(outcome.bytes) +
           ",\"sha256\":" + json::quote(outcome.sha256) + ",\"width\":" + json::integer(outcome.width) +
           ",\"height\":" + json::integer(outcome.height) + ",\"renderer\":" + json::quote(outcome.renderer) +
           ",\"backend\":" + json::quote(outcome.backend) + ",\"adapter\":" + json::quote(outcome.adapter) +
           ",\"devices\":" + json::integer(static_cast<long long>(outcome.facts.devices)) +
           ",\"targets\":" + json::integer(static_cast<long long>(outcome.facts.targets)) +
           ",\"pipelines\":" + json::integer(static_cast<long long>(outcome.facts.pipelines)) +
           ",\"static_geometry_uploads\":" +
           json::integer(static_cast<long long>(outcome.facts.static_geometry_uploads)) +
           ",\"bone_overlay_beats\":" + json::integer(static_cast<long long>(outcome.facts.bone_overlay_beats)) +
           ",\"bone_overlay_rebuilds\":" + json::integer(static_cast<long long>(outcome.facts.bone_overlay_rebuilds)) +
           ",\"bone_overlay_expanded_vertices\":" +
           json::integer(static_cast<long long>(outcome.facts.bone_overlay_expanded_vertices)) +
           ",\"bone_overlay_capacity_bytes\":" +
           json::integer(static_cast<long long>(outcome.facts.bone_overlay_capacity_bytes)) + "}";
}

} // namespace

Operator make_render_frame_operator() {
    //   这一条只把会话此刻那一帧画成一张图交出去：它不推世界、不上传、不改那一批字节的身份。
    Operator op{"render_frame",
                {kWayExecute, /*writes_edit_data=*/false,
                 /*answer_carries_data=*/true, OperatorVisibility::Visible, /*a_reading=*/true}};
    op.summary = render::kRenderFrameSummary;
    //   参数表与交互那一半是同一份（render_frame_params()）。
    op.params = render::render_frame_params();
    op.execute = [](const Params &params) -> OperatorResult {
        OperatorResult result;
        const std::string output = param_text(params, "output");
        if (output.empty()) {
            result.refuse("render_frame needs --output: a frame that is written nowhere is not a frame;"
                          " nothing was done");
            return result;
        }
        //   --model 不是两条路都必填（会话那一路画会话自己的模型），所以由这条路自己具名拒绝。
        const std::string model_path = param_text(params, "model");
        if (model_path.empty()) {
            result.refuse("render_frame needs --model on the headless entry: this entry assembles the"
                          " frame from that file (the session entry draws the model the session already"
                          " has, so it takes no --model); nothing was done");
            return result;
        }
        const std::string device = param_text(params, "device");
        cpu_render::DisplayOptions display;
        if (const std::string why = render::render_frame_display_options(params, &display); !why.empty()) {
            result.refuse(why);
            return result;
        }
        //   --bones 落到哪个渲染器上由这一句答：cpu 渲染器不画骨骼叠加层，那是一次具名拒绝。
        const std::string unnamed_device = device.empty() ? std::string(render::kDefaultRenderDevice) : device;
        bool asked_for_bones = false;
        if (const std::string why = render::render_frame_bones(params, unnamed_device, &asked_for_bones);
            !why.empty()) {
            result.refuse(why);
            return result;
        }

        gui::ViewportSceneRequest scene_request;
        scene_request.model_path = model_path;
        scene_request.motion_path = param_text(params, "motion");
        //   这一条路没有选中项：要画叠加层时，整组选中是空的、主选中也没有。
        scene_request.bones = asked_for_bones;
        // 装配的缺省摆放（第二个实例沿 x +12）：留空会让两个实例叠在同一处。
        scene_request.instances_spec = gui::kDefaultInstancesSpec;
        for (const char *const name : {"start", "frame"}) {
            int frame = 0;
            if (const std::string why = param_integer(params, "render_frame", name, &frame); !why.empty()) {
                result.refuse(why);
                return result;
            }
            if (frame < 0) {
                result.refuse("render_frame does not take a negative --" + std::string(name) +
                              " (both the frame to start from and the frame to draw count from 0);"
                              " nothing was done");
                return result;
            }
            if (std::string(name) == "start")
                scene_request.start_frame = frame;
            else
                scene_request.frame = frame;
        }
        if (scene_request.frame < scene_request.start_frame) {
            result.refuse("render_frame cannot draw frame " + std::to_string(scene_request.frame) +
                          " which is before --start " + std::to_string(scene_request.start_frame) +
                          ": the frame to draw has to be evaluated first; nothing was done");
            return result;
        }

        const gui::ViewportScene scene = gui::build_viewport_scene(scene_request);
        for (const std::string &line : scene.log)
            result.log.push_back(line);
        if (!scene.ok) {
            if (!scene.error.empty())
                result.log.push_back(log_line(LogLevel::Fail, scene.error));
            result.log.push_back(log_line(LogLevel::Fail, "render_frame: the frame cannot be assembled (the reason is"
                                                          " named above), so no picture was written"));
            result.ok = false;
            return result;
        }

        render::FrameImageRequest request;
        request.scene = &scene;
        // 一帧的尺寸就是装配那一份请求的缺省那一对，这里不写第二份字面量。
        request.width = scene_request.width;
        request.height = scene_request.height;
        request.display = display;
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
        //   画这一帧时画不出来的那几张贴图（每材质一行，带材质名、路径与原因）原样进答案。
        for (const std::string &line : outcome.log)
            result.log.push_back(line);
        result.log.push_back(log_line(LogLevel::Ok, render::render_frame_answer_line(outcome)));
        result.data_json = answer_data(outcome);
        result.ok = true;
        return result;
    };
    return op;
}

} // namespace mmdm
