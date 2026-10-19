#include "cpu_render/renderer_registry.h"

#include "cpu_render/raster.h"

namespace mmdm {
namespace cpu_render {

std::vector<Renderer> cpu_renderers() {
    Renderer renderer;
    renderer.name = "cpu";
    renderer.backend = "cpu-raster";
    renderer.adapter = "the host CPU (this renderer creates no graphics backend and no device)";
    renderer.render = [](const RenderRequest &request) { return raster_the_frame(request); };
    return {renderer};
}

RendererRegistry &RendererRegistry::instance() {
    static RendererRegistry registry;
    return registry;
}

bool RendererRegistry::add(const Renderer &renderer) {
    if (renderer.name.empty() || !renderer.render) return false;
    if (renderers_.find(renderer.name) != renderers_.end()) return false;
    renderers_.emplace(renderer.name, renderer);
    return true;
}

const Renderer *RendererRegistry::find(const std::string &name) const {
    const auto at = renderers_.find(name);
    return at == renderers_.end() ? nullptr : &at->second;
}

std::vector<std::string> RendererRegistry::names() const {
    std::vector<std::string> out;
    out.reserve(renderers_.size());
    for (const auto &entry : renderers_) out.push_back(entry.first);
    return out;
}

}  // namespace cpu_render
}  // namespace mmdm
