#pragma once

#include "cpu_render/renderer.h"

#include <map>
#include <string>
#include <vector>

namespace mmdm {
namespace cpu_render {

std::vector<Renderer> cpu_renderers();

class RendererRegistry {
public:
    static RendererRegistry &instance();

    bool add(const Renderer &renderer);
    const Renderer *find(const std::string &name) const;
    std::vector<std::string> names() const;

private:
    std::map<std::string, Renderer> renderers_;
};

}  // namespace cpu_render
}  // namespace mmdm
