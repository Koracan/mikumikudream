#pragma once

import mmdm.cpu_render;

#include <vector>

namespace mmdm {

// 每个前端各定义一次：有界面层的那一版交它自己那几格，没有界面层的那一版交空表。
std::vector<cpu_render::Renderer> interface_layer_renderers();

}
