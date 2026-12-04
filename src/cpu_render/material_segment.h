#pragma once

#include <cstdint>
#include <string>

namespace mmdm {
namespace cpu_render {

// PMX 的球面模式原值：0 关、1 乘算、2 加算、3 subtexture（各家实现对它的算式互相矛盾）。
constexpr int kSphereModeOff = 0;
constexpr int kSphereModeMultiply = 1;
constexpr int kSphereModeAdd = 2;
constexpr int kSphereModeSubTexture = 3;

// 一个材质里形态能改写的那几格：材质色与不透明度、环境色、高光色与它的幂。它与资产里那几格同一个来源，
// 由求值算了形态之后交给渲染器；形态改不了的（贴图槽、剔除、球面模式、边）留在 MaterialSegment 里。
// 三格都是四个 float：着色器的 MaterialValues 块就是三个 vec4，高光色与它的幂挤在第三格里。
struct MaterialValues {
    float diffuse[4] = {1.0f, 1.0f, 1.0f, 1.0f};
    float ambient[4] = {0.0f, 0.0f, 0.0f, 0.0f};
    float specular[4] = {0.0f, 0.0f, 0.0f, 0.0f};
};
static_assert(sizeof(MaterialValues) == 3 * 4 * sizeof(float),
              "the shader reads the material values as three float4s, so the three cells have to be tight");

// 一条材质段：PMX 的材质就是索引流里一段连续区间。
struct MaterialSegment {
    std::uint32_t index_offset = 0; // 以索引（不是三角形）为单位，与资产的索引数同单位
    std::uint32_t index_count = 0;
    float edge_colour[3] = {0.0f, 0.0f, 0.0f};
    float edge_size = 0.0f;
    // 贴图槽：-1 = 没挂，否则是指向这一实例贴图表的下标。
    int diffuse_texture = -1;
    int sphere_texture = -1;
    int toon_texture = -1;
    // PMX 的球面模式原值，取值见上面那四个常量。
    int sphere_mode = kSphereModeOff;
    bool toon_is_shared = true;
    bool culling_disabled = false;
    bool edge_enabled = false;
    // 名字只给读数用，两个渲染器都不读它。
    std::string name;
};

}
}
