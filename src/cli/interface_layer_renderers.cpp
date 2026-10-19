#include "cpu_render/interface_layer_renderers.h"

// 这个前端没有界面层，于是它交的是空表：能画一帧的只有 cpu 那一个。
namespace mmdm {

std::vector<cpu_render::Renderer> interface_layer_renderers()
{
    return {};
}

}  // namespace mmdm
