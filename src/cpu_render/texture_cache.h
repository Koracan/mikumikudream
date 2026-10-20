#pragma once

#include <cstdint>
#include <map>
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

// 身份 = 绝对路径 + 文件大小 + 修改时间（不算内容摘要）：文件被换掉、改时间或换大小就重解一次。
class TextureCache {
  public:
    static TextureCache &instance();

    const TexturePixels &load(const std::string &absolute_path);
    std::size_t size() const;
    void clear();

  private:
    struct Entry {
        long long size = -1;
        long long modified = -1;
        TexturePixels pixels;
    };

    mutable std::mutex mutex_;
    std::map<std::string, Entry> entries_;
};

} // namespace cpu_render
} // namespace mmdm
