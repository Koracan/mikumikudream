#include "cpu_render/interface_layer_renderers.h"

// 这个前端此刻没有自己的渲染器。
namespace mmdm {

std::vector<cpu_render::Renderer> interface_layer_renderers()
{
    return {};
}

}  // namespace mmdm
