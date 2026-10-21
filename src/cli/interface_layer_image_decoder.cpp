#include "cpu_render/interface_layer_image_decoder.h"

// 这个前端没有界面层，于是它交的是空函数：png 与 jpeg 对它是一句具名拒绝。
namespace mmdm {

cpu_render::HostImageDecoder interface_layer_image_decoder() { return nullptr; }

} // namespace mmdm
