#include "cpu_render/texture_cache.h"

#include "cpu_render/image_decode.h"

#include "core/path_text.h"
#include "core/text_builder.h"

#include <filesystem>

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

const TexturePixels &TextureCache::load(const std::string &absolute_path) {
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
    //   解不开是这一次尝试的结论，不是这个文件的事实：同一份文件下一次再问一遍。留下的只有像素。
    if (entry.size == size && entry.modified == modified && entry.pixels.ok)
        return entry.pixels;

    entry.size = size;
    entry.modified = modified;
    entry.pixels = TexturePixels();
    DecodedImage image;
    std::string why;
    if (size < 0) {
        entry.pixels.problem =
            TextBuilder().literal("the file '").literal(absolute_path).literal("' is not there").take();
        return entry.pixels;
    }
    if (!decode_image_file(absolute_path, &image, &why)) {
        entry.pixels.problem =
            why.empty()
                ? TextBuilder().literal("the file '").literal(absolute_path).literal("' cannot be decoded").take()
                : why;
        return entry.pixels;
    }
    entry.pixels.ok = true;
    entry.pixels.width = image.width;
    entry.pixels.height = image.height;
    entry.pixels.rgba8 = std::move(image.rgba8);
    return entry.pixels;
}

std::size_t TextureCache::size() const {
    std::lock_guard<std::mutex> held(mutex_);
    return entries_.size();
}

void TextureCache::clear() {
    std::lock_guard<std::mutex> held(mutex_);
    entries_.clear();
}

} // namespace cpu_render
} // namespace mmdm
