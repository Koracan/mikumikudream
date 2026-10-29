#include "render/frame_image.h"

#include "cpu_render/png_writer.h"
#include "cpu_render/renderer_registry.h"
#include "cpu_render/vertex_format.h"
#include "report/manifest.h"
#include "session/bone_overlay.h"

#include <filesystem>
#include <string>
#include <system_error>
#include <vector>

namespace mmdm {
namespace render {

const char *const kRenderDeviceNames = "cpu,gpu";
const char *const kDefaultRenderDevice = "cpu";

FrameImageOutcome render_a_frame(const FrameImageRequest &request) {
    FrameImageOutcome outcome;
    outcome.device = request.device.empty() ? std::string(kDefaultRenderDevice) : request.device;
    //   这里不判第二遍：有没有 gpu 由渲染器表那一个答复说。
    if (const std::string why = cpu_render::RendererRegistry::instance().why_not_available(outcome.device);
        !why.empty()) {
        outcome.refused = true;
        outcome.problem = "render_frame cannot draw with '" + outcome.device + "': " + why + "; nothing was done";
        return outcome;
    }
    const cpu_render::Renderer *renderer = cpu_render::RendererRegistry::instance().find(outcome.device);
    if (request.scene == nullptr) {
        outcome.problem = "render_frame was handed no assembly to draw; nothing was done";
        return outcome;
    }

    cpu_render::RenderRequest frame;
    frame.width = request.width;
    frame.height = request.height;
    frame.display = request.display;
    frame.view = request.scene->matrices.view;
    frame.projection = request.scene->matrices.projection;
    frame.eye = request.scene->camera.eye;
    //   贴图表在核心那边是指针表：转换出来的这一份要活到 render() 返回。
    std::vector<std::vector<const char *>> texture_tables(request.scene->instances.size());
    frame.instances.reserve(request.scene->instances.size());
    for (std::size_t index = 0; index < request.scene->instances.size(); index++) {
        const gui::ViewportInstanceData &instance = request.scene->instances[index];
        cpu_render::RenderInstanceView view;
        view.vertex_count = instance.vertices.size() / cpu_render::kViewportVertexFloats;
        view.vertices = instance.vertices.data();
        view.index_count = instance.indices.size();
        view.indices = instance.indices.data();
        view.materials = instance.materials.data();
        view.material_count = instance.materials.size();
        //   资产几何的身份随这一批走：离屏那一侧靠它决定索引流与材质段是命中还是重传。
        view.asset_geometry_id = instance.geometry ? instance.geometry->id : 0;
        for (const std::string &texture : instance.textures)
            texture_tables[index].push_back(texture.c_str());
        view.textures = texture_tables[index].data();
        view.texture_count = texture_tables[index].size();
        view.model_path = instance.model_path.c_str();
        frame.instances.push_back(view);
    }

    //   骨骼叠加层的事实随这一批走：渲染器入口只有一条 RenderRequest，离开这一处就没有第二个来源。
    hand_the_bone_overlay_facts(request.scene->bone_overlay);
    const cpu_render::RenderImage image = renderer->render(frame);
    if (!image.ok) {
        outcome.problem = image.problem.empty() ? std::string("the renderer drew nothing") : image.problem;
        return outcome;
    }
    std::string write_problem;
    if (!cpu_render::write_png_rgb8(request.path, image.width, image.height, image.rgba8, &write_problem)) {
        outcome.problem = "the frame was drawn but not written: " + write_problem;
        return outcome;
    }
    std::error_code io_error;
    const auto on_disk = std::filesystem::file_size(std::filesystem::u8path(request.path), io_error);
    std::string hash_problem;
    const std::string digest = sha256_file(request.path, &hash_problem);
    if (io_error || digest.empty()) {
        outcome.problem = "the picture on disk cannot be read back ('" + request.path +
                          "': " + (io_error ? io_error.message() : hash_problem) + ")";
        return outcome;
    }
    outcome.ok = true;
    outcome.facts = image.facts;
    outcome.log = image.log;
    outcome.renderer = renderer->name;
    //   画这一帧的设备自己报了就用它报的；没建设备的渲染器由表里那两格说它是谁。
    outcome.backend = image.backend.empty() ? renderer->backend : image.backend;
    outcome.adapter = image.adapter.empty() ? renderer->adapter : image.adapter;
    outcome.path = request.path;
    outcome.bytes = static_cast<long long>(on_disk);
    outcome.sha256 = digest;
    outcome.width = image.width;
    outcome.height = image.height;
    return outcome;
}

} // namespace render
} // namespace mmdm
