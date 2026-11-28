#pragma once

#include <cstddef>
#include <cstdint>

namespace mmdm {
namespace cpu_render {

//   一种颜色就是三个字节：图是 RGB8，答案里那三个整数是它的原样，着色器按它除以 255 取那一格。
struct PartColour {
    std::uint8_t red = 0;
    std::uint8_t green = 0;
    std::uint8_t blue = 0;
};

//   The palette a vertex-side part is painted in: one fixed table of triples that stay apart from each other on screen
//   and from the background grey, so that two patches of the same picture can be told apart by the eye and by a pixel
//   reading. A group past the last entry wraps around, because what a group needs is a function of its index and not a
//   hash - a hash would let two groups come out the same colour, and then the table could not say which is which.
constexpr PartColour kPartColours[] = {
    {230, 25, 75},  {60, 180, 75}, {0, 130, 200},  {245, 130, 48}, {145, 30, 180}, {0, 200, 200},
    {210, 245, 60}, {128, 0, 0},   {170, 110, 40}, {0, 0, 128},    {128, 128, 0},  {250, 190, 190},
};

constexpr std::size_t kPartColourCount = sizeof(kPartColours) / sizeof(kPartColours[0]);

//   The colour of one group: the one function both the picture and the table in the answer read, so a patch and the row
//   naming it cannot be coloured from two places.
inline PartColour part_colour_of(std::size_t group) { return kPartColours[group % kPartColourCount]; }

}
}
