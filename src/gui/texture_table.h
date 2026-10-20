#pragma once

#include <rhi/qrhi.h>

#include <cstdint>
#include <map>
#include <string>

namespace mmdm {
namespace gui {

//   挂着但解不开的那一格画成这个颜色：1x1 贴图上的字节与着色取的那三格是这一份常量的两个读者。
//   它绕开材质的漫反射色——深色材质乘上来会把标记乘成一团近黑，"哪一块坏了"就不再是一眼可见的。
constexpr std::uint8_t kMarkerRgba[4] = {255, 0, 255, 255};

//   一台设备一张贴图表：解析后的绝对路径 -> 一张 RGBA8 纹理，采样器只有一份（线性过滤、wrap 寻址、
//   不生成 mipmap）。设备释放时整张一起删。
class TextureTable {
  public:
    struct Lookup {
        QRhiTexture *texture = nullptr;
        // 非空 = 这张贴图解不开（画的是 1x1 品红），这一句点名为什么。
        std::string problem;
        // true = 这一格贴图是"解不开"的替代品：着色时基色取标记色本身，不乘材质色。
        bool marker = false;
    };

    TextureTable() = default;
    ~TextureTable();
    TextureTable(const TextureTable &) = delete;
    TextureTable &operator=(const TextureTable &) = delete;

    bool prepare(QRhi *graphics, std::string *failure);
    Lookup acquire(QRhiResourceUpdateBatch *batch, const std::string &model_path, const std::string &texture_path,
                   std::string *failure);
    void release();

    QRhiTexture *white() const { return white_; }
    QRhiTexture *magenta() const { return magenta_; }
    QRhiSampler *sampler() const { return sampler_; }

  private:
    struct Entry {
        QRhiTexture *texture = nullptr;
        std::string problem;
        bool marker = false;
    };

    bool make_markers(QRhiResourceUpdateBatch *batch, std::string *failure);
    void release_textures();

    QRhi *graphics_ = nullptr;
    QRhiSampler *sampler_ = nullptr;
    QRhiTexture *white_ = nullptr;
    QRhiTexture *magenta_ = nullptr;
    bool markers_uploaded_ = false;
    std::map<std::string, Entry> entries_;
};

} // namespace gui
} // namespace mmdm
