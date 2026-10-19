#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace cpu_render {

// RGBA8 进，RGB8 的 PNG 出。同一份像素给出同一串字节。
bool write_png_rgb8(const std::string &path, int width, int height,
                    const std::vector<std::uint8_t> &rgba8, std::string *problem);

}  // namespace cpu_render
}  // namespace mmdm
