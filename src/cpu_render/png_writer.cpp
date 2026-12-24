module;

#include "core/path_text.h"
#include <array>
#include <cstddef>
#include <filesystem>
#include <fstream>
#include <string>
#include <cstdint>
#include <vector>
#include <algorithm>
#include <cmath>
#include <ios>
#include <system_error>

module mmdm.cpu_render;

import mmdm.text;

namespace mmdm {
namespace cpu_render {
namespace {

std::uint32_t crc32_of(const std::uint8_t *data, std::size_t size, std::uint32_t seed) {
    static const std::array<std::uint32_t, 256> table = [] {
        std::array<std::uint32_t, 256> built{};
        for (std::uint32_t i = 0; i < 256; i++) {
            std::uint32_t value = i;
            for (int bit = 0; bit < 8; bit++) {
                value = (value & 1u) != 0u ? (value >> 1) ^ 0xEDB88320u : value >> 1;
            }
            built[i] = value;
        }
        return built;
    }();
    std::uint32_t crc = seed ^ 0xFFFFFFFFu;
    for (std::size_t i = 0; i < size; i++) {
        crc = table[(crc ^ data[i]) & 0xFFu] ^ (crc >> 8);
    }
    return crc ^ 0xFFFFFFFFu;
}

std::uint32_t adler32_of(const std::uint8_t *data, std::size_t size) {
    std::uint32_t a = 1;
    std::uint32_t b = 0;
    for (std::size_t i = 0; i < size; i++) {
        a = (a + data[i]) % 65521u;
        b = (b + a) % 65521u;
    }
    return (b << 16) | a;
}

void put_be32(std::vector<std::uint8_t> &out, std::uint32_t value) {
    out.push_back(static_cast<std::uint8_t>((value >> 24) & 0xFFu));
    out.push_back(static_cast<std::uint8_t>((value >> 16) & 0xFFu));
    out.push_back(static_cast<std::uint8_t>((value >> 8) & 0xFFu));
    out.push_back(static_cast<std::uint8_t>(value & 0xFFu));
}

void put_chunk(std::vector<std::uint8_t> &out, const char type[4], const std::vector<std::uint8_t> &body) {
    put_be32(out, static_cast<std::uint32_t>(body.size()));
    const std::size_t at = out.size();
    for (int i = 0; i < 4; i++)
        out.push_back(static_cast<std::uint8_t>(type[i]));
    out.insert(out.end(), body.begin(), body.end());
    put_be32(out, crc32_of(out.data() + at, out.size() - at, 0));
}

// 不用压缩算法：压缩率进判据就会变成一道新的性能账，而这一份要的是同一份像素给出同一串字节。
std::vector<std::uint8_t> deflate_stored(const std::vector<std::uint8_t> &raw) {
    constexpr std::size_t kBlockLimit = 65535;
    std::vector<std::uint8_t> out;
    out.reserve(raw.size() + raw.size() / kBlockLimit * 5 + 16);
    out.push_back(0x78);
    out.push_back(0x01);
    std::size_t at = 0;
    do {
        const std::size_t count = raw.size() - at < kBlockLimit ? raw.size() - at : kBlockLimit;
        const bool last = at + count >= raw.size();
        out.push_back(last ? 1u : 0u);
        out.push_back(static_cast<std::uint8_t>(count & 0xFFu));
        out.push_back(static_cast<std::uint8_t>((count >> 8) & 0xFFu));
        out.push_back(static_cast<std::uint8_t>(~count & 0xFFu));
        out.push_back(static_cast<std::uint8_t>((~count >> 8) & 0xFFu));
        out.insert(out.end(), raw.begin() + static_cast<std::ptrdiff_t>(at),
                   raw.begin() + static_cast<std::ptrdiff_t>(at + count));
        at += count;
    } while (at < raw.size());
    put_be32(out, adler32_of(raw.data(), raw.size()));
    return out;
}

} // namespace

bool write_png_rgb8(const std::string &path, int width, int height, const std::vector<std::uint8_t> &rgba8,
                    std::string *problem) {
    if (width <= 0 || height <= 0) {
        if (problem != nullptr) {
            refuse(problem, TextBuilder()
                                .literal("a PNG needs a positive width and height, got ")
                                .integer(width)
                                .literal("x")
                                .integer(height));
        }
        return false;
    }
    const std::size_t pixels = static_cast<std::size_t>(width) * static_cast<std::size_t>(height);
    if (rgba8.size() != pixels * 4) {
        if (problem != nullptr) {
            refuse(problem, TextBuilder()
                                .literal("the pixel buffer is ")
                                .integer(static_cast<long long>(rgba8.size()))
                                .literal(" bytes, and ")
                                .integer(width)
                                .literal("x")
                                .integer(height)
                                .literal(" RGBA8 needs ")
                                .integer(static_cast<long long>(pixels * 4)));
        }
        return false;
    }

    std::vector<std::uint8_t> raw;
    raw.reserve(pixels * 3 + static_cast<std::size_t>(height));
    for (int y = 0; y < height; y++) {
        raw.push_back(0);
        const std::uint8_t *row = rgba8.data() + static_cast<std::size_t>(y) * static_cast<std::size_t>(width) * 4;
        for (int x = 0; x < width; x++) {
            raw.push_back(row[x * 4 + 0]);
            raw.push_back(row[x * 4 + 1]);
            raw.push_back(row[x * 4 + 2]);
        }
    }

    std::vector<std::uint8_t> png;
    png.reserve(raw.size() + 1024);
    const std::uint8_t signature[8] = {0x89, 'P', 'N', 'G', '\r', '\n', 0x1A, '\n'};
    png.insert(png.end(), signature, signature + 8);
    std::vector<std::uint8_t> header;
    put_be32(header, static_cast<std::uint32_t>(width));
    put_be32(header, static_cast<std::uint32_t>(height));
    header.push_back(8);
    header.push_back(2);
    header.push_back(0);
    header.push_back(0);
    header.push_back(0);
    put_chunk(png, "IHDR", header);
    put_chunk(png, "IDAT", deflate_stored(raw));
    put_chunk(png, "IEND", {});

    const std::filesystem::path fs_path = from_utf8(path);
    {
        std::ofstream stream(fs_path, std::ios::binary | std::ios::trunc);
        if (!stream) {
            if (problem != nullptr)
                refuse(problem, TextBuilder().literal("cannot open '").literal(path).literal("' for writing"));
            return false;
        }
        stream.write(reinterpret_cast<const char *>(png.data()), static_cast<std::streamsize>(png.size()));
        stream.flush();
        if (!stream) {
            if (problem != nullptr)
                refuse(problem,
                       TextBuilder().literal("writing '").literal(path).literal("' failed (disk full / read-only?)"));
            return false;
        }
    }
    std::error_code io_error;
    const auto on_disk = std::filesystem::file_size(fs_path, io_error);
    if (io_error || on_disk != png.size()) {
        if (problem != nullptr) {
            TextBuilder why;
            why.literal("the file '").literal(path).literal("' the encoder wrote is ");
            if (io_error)
                why.literal("unreadable (").literal(io_error.message()).literal(")");
            else
                why.integer(static_cast<long long>(on_disk)).literal(" bytes");
            why.literal(" while the PNG it encoded is ").integer(static_cast<long long>(png.size())).literal(" bytes");
            refuse(problem, why);
        }
        std::error_code ignored;
        std::filesystem::remove(fs_path, ignored);
        return false;
    }
    return true;
}

} // namespace cpu_render
} // namespace mmdm
