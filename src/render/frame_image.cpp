#include "render/frame_image.h"

#include "cpu_render/png_writer.h"
#include "cpu_render/renderer_registry.h"
#include "cpu_render/vertex_format.h"
#include "report/manifest.h"

#include <filesystem>
#include <string>
#include <system_error>
#include <vector>

namespace mmdm {
namespace render {

const char *const kRenderDeviceNames = "cpu,gpu";
const char *const kDefaultRenderDevice = "cpu";

namespace {

std::string names_text() {
    std::string text;
    for (const std::string &name : cpu_render::RendererRegistry::instance().names()) {
        if (!text.empty()) text += ", ";
        text += name;
    }
    return text.empty() ? std::string("none") : text;
}

}  // namespace

FrameImageOutcome render_a_frame(const FrameImageRequest &request) {
    FrameImageOutcome outcome;
    outcome.device = request.device.empty() ? std::string(kDefaultRenderDevice) : request.device;
    const cpu_render::Renderer *renderer =
        cpu_render::RendererRegistry::instance().find(outcome.device);
    if (renderer == nullptr) {
        // 这一版有没有那个渲染器由链接回答，所以表里没有它就是具名拒绝。
        outcome.refused = true;
        outcome.problem = "render_frame has no renderer named '" + outcome.device +
                          "': this build of the program draws frames with " + names_text() +
                          " (which renderers a build carries is decided when it is linked, so a name"
                          " this one does not have is refused here instead of writing an empty picture);"
                          " nothing was done";
        return outcome;
    }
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
    frame.instances.reserve(request.scene->instances.size());
    for (const gui::ViewportInstanceData &instance : request.scene->instances) {
        cpu_render::RenderInstanceView view;
        view.vertex_count = instance.vertices.size() / cpu_render::kViewportVertexFloats;
        view.vertices = instance.vertices.data();
        view.index_count = instance.indices.size();
        view.indices = instance.indices.data();
        view.model_matrix = instance.model_matrix.m;
        frame.instances.push_back(view);
    }

    const cpu_render::RenderImage image = renderer->render(frame);
    if (!image.ok) {
        outcome.problem = image.problem.empty() ? std::string("the renderer drew nothing") : image.problem;
        return outcome;
    }
    std::string write_problem;
    if (!cpu_render::write_png_rgb8(request.path, image.width, image.height, image.rgba8,
                                    &write_problem)) {
        outcome.problem = "the frame was drawn but not written: " + write_problem;
        return outcome;
    }
    std::error_code io_error;
    const auto on_disk = std::filesystem::file_size(std::filesystem::u8path(request.path), io_error);
    std::string hash_problem;
    const std::string digest = sha256_file(request.path, &hash_problem);
    if (io_error || digest.empty()) {
        outcome.problem = "the picture on disk cannot be read back ('" + request.path + "': " +
                          (io_error ? io_error.message() : hash_problem) + ")";
        return outcome;
    }
    outcome.ok = true;
    outcome.renderer = renderer->name;
    outcome.backend = renderer->backend;
    outcome.adapter = renderer->adapter;
    outcome.path = request.path;
    outcome.bytes = static_cast<long long>(on_disk);
    outcome.sha256 = digest;
    outcome.width = image.width;
    outcome.height = image.height;
    return outcome;
}

}  // namespace render
}  // namespace mmdm
