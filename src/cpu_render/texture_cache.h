#pragma once

#include <cstddef>
#include <cstdint>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <vector>

namespace mmdm {
namespace cpu_render {

// 一张解开的贴图，或者它解不开的那一句理由。像素按身份缓存，跨帧、跨设备共享。
struct TexturePixels {
    bool ok = false;
    int width = 0;
    int height = 0;
    std::vector<std::uint8_t> rgba8;
    // 非空 = 一句为什么解不开（点名文件）。
    std::string problem;
};

// 贴图路径的解析根是这个实例的模型文件所在的目录：PMX 里写的是相对路径，反斜杠与斜杠都要认。
std::string resolve_texture_path(const std::string &model_path, const std::string &texture_path);

//   解开的像素留多久：留到这一份预算用完为止，再往后从最久没有被问到的那一张开始放手。设备上那一份才是画
//   面读的东西，这一份只省下一次重解，所以它不需要装下整份资产（实测最大的两份是 380 MB 与 256 MB，一次
//   预算给不了它们全都留在手里，也不该给）。
constexpr std::size_t kPixelBudgetBytes = 256 * 1024 * 1024;

// 身份 = 绝对路径 + 文件大小 + 修改时间（不算内容摘要）：文件被换掉、改时间或换大小就重解一次。
class TextureCache {
  public:
    static TextureCache &instance();

    //   交回来的是这一份自己的一份：缓存放手以后，还握着它的人读的仍然是它（一份像素的寿命是等到最后一个
    //   读者放手，不是等到表里那一格走了）。
    std::shared_ptr<const TexturePixels> load(const std::string &absolute_path);

  private:
    struct Entry {
        long long size = -1;
        long long modified = -1;
        std::shared_ptr<const TexturePixels> pixels;
        std::size_t bytes = 0;
        unsigned long long asked = 0;
    };
    void forget_beyond_budget();

    mutable std::mutex mutex_;
    std::map<std::string, Entry> entries_;
    std::size_t bytes_ = 0;
    unsigned long long clock_ = 0;
};

} // namespace cpu_render
} // namespace mmdm
