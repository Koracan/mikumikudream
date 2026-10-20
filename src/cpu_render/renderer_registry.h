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
    //   空串 = 能画；非空 = 一句具名理由（表里没有这个名字，或它自己说这一刻起不来）。
    //   会话那一格与 render_frame 都问这里，两处各判一次就会漂成两个结论。
    std::string why_not_available(const std::string &name) const;

  private:
    std::map<std::string, Renderer> renderers_;
};

} // namespace cpu_render
} // namespace mmdm
