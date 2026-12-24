module;

#include "core/path_text.h"
#include <filesystem>
#include <utility>
#include <cstdint>
#include <string>
#include <vector>
#include <cstddef>
#include <map>
#include <memory>
#include <mutex>

module mmdm.cpu_render;

import mmdm.text;

namespace mmdm {
namespace cpu_render {
namespace {

std::string slashed(std::string text) {
    for (char &one : text) {
        if (one == '\\')
            one = '/';
    }
    return text;
}

std::string directory_of(const std::string &path) {
    const std::string text = slashed(path);
    const std::size_t at = text.find_last_of('/');
    return at == std::string::npos ? std::string() : text.substr(0, at + 1);
}

std::string normalized(const std::string &path) {
    std::error_code error;
    std::filesystem::path walked = from_utf8(path);
    const std::filesystem::path absolute = walked.is_absolute() ? walked : std::filesystem::absolute(walked, error);
    return slashed(to_utf8(absolute.lexically_normal()));
}

} // namespace

std::string resolve_texture_path(const std::string &model_path, const std::string &texture_path) {
    if (texture_path.empty())
        return std::string();
    const std::string texture = slashed(texture_path);
    const std::filesystem::path given = from_utf8(texture);
    if (given.is_absolute() || (texture.size() > 1 && texture[1] == ':'))
        return normalized(texture);
    return normalized(directory_of(model_path) + texture);
}

TextureCache &TextureCache::instance() {
    static TextureCache cache;
    return cache;
}

std::shared_ptr<const TexturePixels> TextureCache::load(const std::string &absolute_path) {
    std::error_code error;
    const std::filesystem::path on_disk = from_utf8(absolute_path);
    long long size = -1;
    long long modified = -1;
    if (std::filesystem::is_regular_file(on_disk, error)) {
        const std::uintmax_t bytes = std::filesystem::file_size(on_disk, error);
        if (!error)
            size = static_cast<long long>(bytes);
        const auto stamp = std::filesystem::last_write_time(on_disk, error);
        if (!error)
            modified = static_cast<long long>(stamp.time_since_epoch().count());
    }

    std::lock_guard<std::mutex> held(mutex_);
    Entry &entry = entries_[absolute_path];
    entry.asked = ++clock_;
    //   解不开是这一次尝试的结论，不是这个文件的事实：同一份文件下一次再问一遍。留下的只有像素。
    const bool same = entry.size == size && entry.modified == modified && entry.pixels != nullptr && entry.pixels->ok;
    if (!same) {
        auto pixels = std::make_shared<TexturePixels>();
        entry.size = size;
        entry.modified = modified;
        bytes_ -= entry.bytes;
        entry.bytes = 0;
        if (size < 0) {
            pixels->problem =
                TextBuilder().literal("the file '").literal(absolute_path).literal("' is not there").take();
        } else {
            DecodedImage image;
            std::string why;
            if (!decode_image_file(absolute_path, &image, &why)) {
                pixels->problem = why.empty() ? TextBuilder()
                                                    .literal("the file '")
                                                    .literal(absolute_path)
                                                    .literal("' cannot be decoded")
                                                    .take()
                                              : why;
            } else {
                pixels->ok = true;
                pixels->width = image.width;
                pixels->height = image.height;
                pixels->rgba8 = std::move(image.rgba8);
                entry.bytes = pixels->rgba8.size();
            }
        }
        bytes_ += entry.bytes;
        entry.pixels = std::move(pixels);
    }
    //   拿走这一份之后表里那几格可以走人：这一份像素的寿命归拿到它的人。
    const std::shared_ptr<const TexturePixels> handed = entry.pixels;
    forget_beyond_budget();
    return handed;
}

void TextureCache::forget_beyond_budget() {
    while (bytes_ > kPixelBudgetBytes) {
        auto oldest = entries_.end();
        for (auto at = entries_.begin(); at != entries_.end(); at++) {
            //   借出去的那一份不在候选里：它现在正被读着。
            if (at->second.pixels != nullptr && at->second.pixels.use_count() > 1)
                continue;
            if (oldest == entries_.end() || at->second.asked < oldest->second.asked)
                oldest = at;
        }
        if (oldest == entries_.end())
            return;
        bytes_ -= oldest->second.bytes;
        entries_.erase(oldest);
    }
}

} // namespace cpu_render
} // namespace mmdm
