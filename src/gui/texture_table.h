#pragma once

#include <rhi/qrhi.h>

#include <map>
#include <string>

namespace mmdm {
namespace gui {

//   一台设备一张贴图表：解析后的绝对路径 -> 一张 RGBA8 纹理，采样器只有一份（线性过滤、wrap 寻址、
//   不生成 mipmap）。设备释放时整张一起删。
class TextureTable {
  public:
    struct Lookup {
        QRhiTexture *texture = nullptr;
        // 非空 = 这张贴图解不开（画的是 1x1 品红），这一句点名为什么。
        std::string problem;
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
