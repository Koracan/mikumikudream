#pragma once

#include "cpu_render/image_decode.h"

namespace mmdm {

// 每个前端各定义一次：有界面层的那一版交它自己那一套图形栈（认得 png 与 jpeg），没有界面层的那一版交空函数。
cpu_render::HostImageDecoder interface_layer_image_decoder();

} // namespace mmdm
