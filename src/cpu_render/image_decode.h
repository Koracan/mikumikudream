#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace cpu_render {

// 解开的像素一律自上而下（第 0 行是图的最上面那一行）：TGA 的原点与 BMP 的高度的两种取值都在解码时归一化。
struct DecodedImage {
    int width = 0;
    int height = 0;
    std::vector<std::uint8_t> rgba8;
};

//   一张图最多带多少字节：超过它的文件连解都不解。这是"这份文件要吃掉多少内存"的唯一一个数——贴图缓存与
//   设备贴图都按它对齐，宿主的图形栈也把它的分配上限调到这里——所以一道解压炸弹要过的是这一道闸，不是别人
//   自己那一份（实测最大的一份是 15770x6308 的丝袜贴图，380 MB）。
constexpr std::int64_t kPictureBytesCeiling = 512LL * 1024 * 1024;

// 宿主自带的那一份（界面层的图形栈认得 png 与 jpeg）。没有界面层的那一版注册空函数，于是那两种格式对它
// 是一句具名拒绝，而不是一段猜出来的像素。
using HostImageDecoder = bool (*)(const std::string &path, DecodedImage *out, std::string *why);

void set_host_image_decoder(HostImageDecoder decoder);

// 空 = 解开了；非空 = 一句具名理由（点名格式、位深与为什么拒绝，并点名文件）。
bool decode_image_file(const std::string &path, DecodedImage *out, std::string *why);

} // namespace cpu_render
} // namespace mmdm
