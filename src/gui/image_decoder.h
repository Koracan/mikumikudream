#pragma once

#include "cpu_render/image_decode.h"

namespace mmdm {
namespace gui {

//   The image stack this host already carries: PNG comes with the widget library and JPEG with its plugins, so the
//   window build reads both without a third decoder. What it answers is one picture as 8 bit RGBA, or the reason the
//   file it opened holds none.
cpu_render::HostImageDecoder image_decoder();

//   图形栈有它自己那道闸：一张图超过它自己的上限（默认 256 MB）就在任何解码之前被拒。本仓带得动多大由
//   cpu_render::kPictureBytesCeiling 说了算，于是把闸门抬到那一个数；它跟着这一次安装走，之后再没人动它。
void adopt_image_allocation_limit();

}
}
