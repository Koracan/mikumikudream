#include "gpu_render/texture_table.h"

#include "core/text_builder.h"
#include "cpu_render/texture_cache.h"

#include <QtGui/QColor>
#include <QtGui/QImage>

#include <cmath>
#include <cstddef>
#include <string>

namespace mmdm {
namespace gui {
namespace {

QImage picture_of(const cpu_render::TexturePixels &pixels) {
    return QImage(pixels.rgba8.data(), pixels.width, pixels.height, pixels.width * 4, QImage::Format_RGBA8888);
}

QImage solid(std::uint8_t red, std::uint8_t green, std::uint8_t blue) {
    QImage image(1, 1, QImage::Format_RGBA8888);
    image.setPixelColor(0, 0, QColor(red, green, blue, 255));
    return image;
}

//   那张渐变：一列、kGeneratedRampRows 行，第 0 行（v = 0 那一端）是白，最后一行是地板——与 MMD 的 ramp 同
//   一个朝向（顶亮底暗），正对灯的表面取到的是最亮那一行。
QImage rendered_ramp() {
    QImage image(1, kGeneratedRampRows, QImage::Format_RGBA8888);
    for (int row = 0; row < kGeneratedRampRows; row++) {
        const double at = 1.0 - (static_cast<double>(row) + 0.5) / static_cast<double>(kGeneratedRampRows);
        const double floor = static_cast<double>(kGeneratedRampFloor) / 255.0;
        const auto level = static_cast<std::uint8_t>(std::lround(255.0 * (floor + (1.0 - floor) * at)));
        image.setPixelColor(0, row, QColor(level, level, level, 255));
    }
    return image;
}

} // namespace

TextureTable::~TextureTable() { release(); }

void TextureTable::release_entries() {
    for (auto &entry : entries_)
        delete entry.second.texture;
    entries_.clear();
}

void TextureTable::drop_uploaded_pixels() { uploaded_pixels_.clear(); }

void TextureTable::begin_round() { round_ += 1; }

void TextureTable::end_round() {
    for (auto at = entries_.begin(); at != entries_.end();) {
        if (at->second.round == round_) {
            at++;
            continue;
        }
        delete at->second.texture;
        at = entries_.erase(at);
    }
}

void TextureTable::release_textures() {
    release_entries();
    uploaded_pixels_.clear();
    delete white_;
    white_ = nullptr;
    delete magenta_;
    magenta_ = nullptr;
    delete ramp_;
    ramp_ = nullptr;
    delete sampler_;
    sampler_ = nullptr;
    delete ramp_sampler_;
    ramp_sampler_ = nullptr;
    delete float_table_sampler_;
    float_table_sampler_ = nullptr;
    built_ins_uploaded_ = false;
}

void TextureTable::release() {
    release_textures();
    graphics_ = nullptr;
}

bool TextureTable::prepare(QRhi *graphics, std::string *failure) {
    if (graphics == nullptr) {
        *failure = "[FAIL] viewport: the texture table was given no graphics device";
        return false;
    }
    if (graphics_ != graphics)
        release_textures();
    graphics_ = graphics;
    if (sampler_ != nullptr)
        return true;
    //   采样：线性过滤、wrap 寻址、不生成 mipmap。后两件事与"不做 sRGB 线性化"一起记在射程里。
    sampler_ = graphics->newSampler(QRhiSampler::Linear, QRhiSampler::Linear, QRhiSampler::None, QRhiSampler::Repeat,
                                    QRhiSampler::Repeat);
    if (sampler_ == nullptr || !sampler_->create()) {
        *failure = "[FAIL] viewport: cannot create the sampler the diffuse texture is read through";
        return false;
    }
    //   toon ramp 的采样器与贴图那个只差寻址：夹取，于是 v = 0 与 v = 1 两端都不会绕到另一头去。
    ramp_sampler_ = graphics->newSampler(QRhiSampler::Linear, QRhiSampler::Linear, QRhiSampler::None,
                                         QRhiSampler::ClampToEdge, QRhiSampler::ClampToEdge);
    if (ramp_sampler_ == nullptr || !ramp_sampler_->create()) {
        *failure = "[FAIL] viewport: cannot create the sampler the toon ramp is read through";
        return false;
    }
    float_table_sampler_ = graphics->newSampler(QRhiSampler::Nearest, QRhiSampler::Nearest, QRhiSampler::None,
                                                QRhiSampler::ClampToEdge, QRhiSampler::ClampToEdge);
    if (float_table_sampler_ == nullptr || !float_table_sampler_->create()) {
        *failure = "[FAIL] viewport: cannot create the sampler the bone matrix stream and the morph offset table are "
                   "bound with";
        return false;
    }
    //   两张 1x1 的标记：白 = 没挂贴图（于是着色那句只有一份），品红 = 挂了解不开。
    const auto make = [&](const QImage &image, const char *what) -> QRhiTexture * {
        QRhiTexture *texture = graphics->newTexture(QRhiTexture::RGBA8, image.size());
        if (texture == nullptr || !texture->create()) {
            delete texture;
            refuse(failure,
                   TextBuilder().literal("[FAIL] viewport: cannot create the 1x1 ").literal(what).literal(" texture"));
            return nullptr;
        }
        return texture;
    };
    white_ = make(solid(255, 255, 255), "white");
    if (white_ == nullptr)
        return false;
    magenta_ = make(solid(kMarkerRgba[0], kMarkerRgba[1], kMarkerRgba[2]), "magenta");
    if (magenta_ == nullptr)
        return false;
    ramp_ = graphics->newTexture(QRhiTexture::RGBA8, QSize(1, kGeneratedRampRows));
    if (ramp_ == nullptr || !ramp_->create()) {
        delete ramp_;
        ramp_ = nullptr;
        *failure = "[FAIL] viewport: cannot create the generated toon ramp texture";
        return false;
    }
    return true;
}

bool TextureTable::upload_built_in_textures(QRhiResourceUpdateBatch *batch, std::string *failure) {
    if (built_ins_uploaded_ || batch == nullptr)
        return true;
    if (white_ == nullptr || magenta_ == nullptr || ramp_ == nullptr) {
        *failure = "[FAIL] viewport: the texture table has no 1x1 marker texture or no generated toon ramp";
        return false;
    }
    batch->uploadTexture(white_, solid(255, 255, 255));
    batch->uploadTexture(magenta_, solid(kMarkerRgba[0], kMarkerRgba[1], kMarkerRgba[2]));
    batch->uploadTexture(ramp_, rendered_ramp());
    built_ins_uploaded_ = true;
    return true;
}

TextureTable::Lookup TextureTable::acquire(QRhiResourceUpdateBatch *batch, const std::string &model_path,
                                           const std::string &texture_path, std::string *failure) {
    Lookup lookup;
    if (!upload_built_in_textures(batch, failure))
        return lookup;
    if (texture_path.empty()) {
        lookup.texture = white_;
        return lookup;
    }
    const std::string absolute = cpu_render::resolve_texture_path(model_path, texture_path);
    const auto known = entries_.find(absolute);
    if (known != entries_.end()) {
        known->second.round = round_;
        lookup.texture = known->second.texture;
        return lookup;
    }
    const std::shared_ptr<const cpu_render::TexturePixels> pixels = cpu_render::TextureCache::instance().load(absolute);
    if (!pixels->ok) {
        //   解不开的那一格不进表：下一个文件要是能读了，这一格就该画回贴图。表里只有解开的贴图。
        lookup.texture = magenta_;
        lookup.problem = pixels->problem;
        lookup.marker = true;
        return lookup;
    }
    QRhiTexture *texture = graphics_->newTexture(QRhiTexture::RGBA8, QSize(pixels->width, pixels->height));
    if (texture == nullptr || !texture->create()) {
        delete texture;
        refuse(failure, TextBuilder()
                            .literal("[FAIL] viewport: cannot create a ")
                            .integer(pixels->width)
                            .literal("x")
                            .integer(pixels->height)
                            .literal(" texture for '")
                            .literal(absolute)
                            .literal("'"));
        return lookup;
    }
    if (batch != nullptr) {
        const QImage picture = picture_of(*pixels);
        batch->uploadTexture(texture, picture);
        //   这一批拿的是这几份字节的指针（不是副本）：它交出去之前这几份像素得活着，哪怕缓存已经放手了。
        uploaded_pixels_.push_back(pixels);
    }
    lookup.texture = texture;
    entries_.emplace(absolute, Entry{texture, round_});
    return lookup;
}

} // namespace gui
} // namespace mmdm
