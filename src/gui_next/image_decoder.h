#pragma once

#include "cpu_render/image_decode.h"

namespace mmdm {
namespace gui {

//   The image stack this host already carries: PNG comes with the widget library and JPEG with its plugins, so the
//   window build reads both without a third decoder. What it answers is one picture as 8 bit RGBA, or the reason the
//   file it opened holds none.
cpu_render::HostImageDecoder the_image_decoder();

}
}
