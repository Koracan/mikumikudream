module;

#include <cstdint>
#include <string>
#include "core/display_options.h"
#include <vector>
#include <cstddef>
#include <functional>
#include <map>

module mmdm.cpu_render;

import mmdm.text;

namespace mmdm {
namespace cpu_render {

std::vector<Renderer> cpu_renderers() {
    Renderer renderer;
    renderer.name = kCpuRendererName;
    renderer.backend = "cpu-raster";
    renderer.adapter = "the host CPU (this renderer creates no graphics backend and no device)";
    renderer.render = [](const RenderRequest &request) { return raster_frame(request); };
    return {renderer};
}

RendererRegistry &RendererRegistry::instance() {
    static RendererRegistry registry;
    return registry;
}

bool RendererRegistry::add(const Renderer &renderer) {
    if (renderer.name.empty() || !renderer.render)
        return false;
    if (renderers_.find(renderer.name) != renderers_.end())
        return false;
    renderers_.emplace(renderer.name, renderer);
    return true;
}

const Renderer *RendererRegistry::find(const std::string &name) const {
    const auto at = renderers_.find(name);
    return at == renderers_.end() ? nullptr : &at->second;
}

std::string RendererRegistry::why_not_available(const std::string &name) const {
    const Renderer *renderer = find(name);
    if (renderer == nullptr) {
        TextBuilder known;
        for (const std::string &one : names()) {
            if (known.value().size() != 0)
                known.literal(", ");
            known.literal(one);
        }
        TextBuilder why;
        why.literal("this build of the program has no renderer named '")
            .literal(name)
            .literal("' (it draws frames with ");
        if (known.value().size() == 0)
            why.literal("none");
        else
            why.literal(known.value());
        why.literal("): which renderers a build carries is decided when it is linked");
        return why.take();
    }
    if (renderer->why_it_cannot_draw_now) {
        const std::string reason = renderer->why_it_cannot_draw_now();
        if (!reason.empty())
            return TextBuilder().literal("'").literal(name).literal("' cannot draw right now: ").literal(reason).take();
    }
    return {};
}

std::vector<std::string> RendererRegistry::names() const {
    std::vector<std::string> out;
    out.reserve(renderers_.size());
    for (const auto &entry : renderers_)
        out.push_back(entry.first);
    return out;
}

} // namespace cpu_render
} // namespace mmdm
