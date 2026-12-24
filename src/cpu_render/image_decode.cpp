module;

#include "core/path_text.h"
#include <fstream>
#include <iterator>
#include <cstdint>
#include <string>
#include <vector>
#include <cstddef>
#include <initializer_list>
#include <ios>

module mmdm.cpu_render;

import mmdm.text;

namespace mmdm {
namespace cpu_render {
namespace {

HostImageDecoder host_decoder = nullptr;

// 文件名的写法：理由里点名的是调用方交进来的那一条路径，不是它在盘上的另一副样子。
std::string quoted(const std::string &text) { return TextBuilder().literal("'").literal(text).literal("'").take(); }

std::uint16_t little_u16(const std::vector<std::uint8_t> &data, std::size_t at) {
    if (at + 2 > data.size())
        return 0;
    return static_cast<std::uint16_t>(data[at] | (data[at + 1] << 8));
}

std::uint32_t little_u32(const std::vector<std::uint8_t> &data, std::size_t at) {
    if (at + 4 > data.size())
        return 0;
    return static_cast<std::uint32_t>(data[at]) | (static_cast<std::uint32_t>(data[at + 1]) << 8) |
           (static_cast<std::uint32_t>(data[at + 2]) << 16) | (static_cast<std::uint32_t>(data[at + 3]) << 24);
}

std::int32_t little_i32(const std::vector<std::uint8_t> &data, std::size_t at) {
    return static_cast<std::int32_t>(little_u32(data, at));
}

bool starts_with(const std::vector<std::uint8_t> &data, std::initializer_list<std::uint8_t> signature) {
    if (data.size() < signature.size())
        return false;
    std::size_t at = 0;
    for (const std::uint8_t byte : signature) {
        if (data[at] != byte)
            return false;
        at++;
    }
    return true;
}

bool host_decodes(const std::string &path, const char *format, DecodedImage *out, std::string *why) {
    if (host_decoder == nullptr) {
        refuse(why, TextBuilder()
                        .literal("the file ")
                        .literal(quoted(path))
                        .literal(" is a ")
                        .literal(format)
                        .literal(" and this build registered no host image decoder for it (the window build hands one"
                                 " in; the command line build has no image stack at all)"));
        return false;
    }
    if (!host_decoder(path, out, why))
        return false;
    if (out->width <= 0 || out->height <= 0 ||
        out->rgba8.size() != static_cast<std::size_t>(out->width) * static_cast<std::size_t>(out->height) * 4) {
        refuse(why, TextBuilder()
                        .literal("the host image decoder handed back ")
                        .integer(static_cast<long long>(out->rgba8.size()))
                        .literal(" byte(s) for ")
                        .integer(out->width)
                        .literal("x")
                        .integer(out->height)
                        .literal(" pixel(s) of ")
                        .literal(quoted(path)));
        return false;
    }
    return true;
}

bool decode_tga(const std::string &path, const std::vector<std::uint8_t> &data, DecodedImage *out, std::string *why) {
    if (data.size() < 18) {
        refuse(why, TextBuilder()
                        .literal("the file ")
                        .literal(quoted(path))
                        .literal(" is shorter than a TGA header (18 bytes)"));
        return false;
    }
    const int id_length = data[0];
    const int colour_map_type = data[1];
    const int image_type = data[2];
    const int map_first = little_u16(data, 3);
    const int map_length = little_u16(data, 5);
    const int map_entry_bits = data[7];
    const int width = little_u16(data, 12);
    const int height = little_u16(data, 14);
    const int depth = data[16];
    const int descriptor = data[17];

    const bool rle = image_type == 9 || image_type == 10 || image_type == 11;
    const bool palette = image_type == 1 || image_type == 9;
    const bool true_colour = image_type == 2 || image_type == 10;
    if (!palette && !true_colour) {
        refuse(why, TextBuilder()
                        .literal("the TGA ")
                        .literal(quoted(path))
                        .literal(" has image type ")
                        .integer(image_type)
                        .literal(" and this decoder reads 2 (uncompressed true colour) and 10 (run length encoded"
                                 " true colour), plus 1 and 9 with an 8 bit palette; nothing was guessed"));
        return false;
    }
    if (width <= 0 || height <= 0) {
        refuse(why, TextBuilder()
                        .literal("the TGA ")
                        .literal(quoted(path))
                        .literal(" declares ")
                        .integer(width)
                        .literal("x")
                        .integer(height)
                        .literal(" pixel(s) and a picture needs two positive sides"));
        return false;
    }
    if (true_colour && depth != 24 && depth != 32) {
        refuse(why, TextBuilder()
                        .literal("the TGA ")
                        .literal(quoted(path))
                        .literal(" is ")
                        .integer(depth)
                        .literal(" bits per pixel and this decoder reads 24 and 32 bits of true colour; nothing was"
                                 " guessed"));
        return false;
    }
    if (palette && depth != 8) {
        refuse(why, TextBuilder()
                        .literal("the TGA ")
                        .literal(quoted(path))
                        .literal(" is a palette image with ")
                        .integer(depth)
                        .literal(" bit indices and this decoder reads 8 bit indices; nothing was guessed"));
        return false;
    }

    std::vector<std::uint8_t> palette_bytes;
    int palette_entry_bytes = 0;
    if (palette) {
        if (colour_map_type != 1) {
            refuse(why, TextBuilder()
                            .literal("the TGA ")
                            .literal(quoted(path))
                            .literal(" is a palette image but declares no colour map"));
            return false;
        }
        if (map_entry_bits != 24 && map_entry_bits != 32) {
            refuse(why, TextBuilder()
                            .literal("the TGA ")
                            .literal(quoted(path))
                            .literal(" has ")
                            .integer(map_entry_bits)
                            .literal(" bit palette entries and this decoder reads 24 and 32 bit entries; nothing was"
                                     " guessed"));
            return false;
        }
        palette_entry_bytes = map_entry_bits / 8;
    } else if (colour_map_type != 0) {
        refuse(why, TextBuilder()
                        .literal("the TGA ")
                        .literal(quoted(path))
                        .literal(" declares a colour map and then draws true colour pixels"));
        return false;
    }

    std::size_t at = 18 + static_cast<std::size_t>(id_length);
    if (palette) {
        const std::size_t bytes = static_cast<std::size_t>(map_length) * static_cast<std::size_t>(palette_entry_bytes);
        if (at + bytes > data.size()) {
            refuse(why, TextBuilder()
                            .literal("the TGA ")
                            .literal(quoted(path))
                            .literal(" ends before its ")
                            .integer(map_length)
                            .literal(" colour map entries do"));
            return false;
        }
        palette_bytes.assign(data.begin() + static_cast<std::ptrdiff_t>(at),
                             data.begin() + static_cast<std::ptrdiff_t>(at + bytes));
        at += bytes;
    }

    const std::size_t pixel_bytes = palette ? 1 : static_cast<std::size_t>(depth / 8);
    const std::size_t pixels = static_cast<std::size_t>(width) * static_cast<std::size_t>(height);
    std::vector<std::uint8_t> flat;
    flat.reserve(pixels * pixel_bytes);
    if (!rle) {
        const std::size_t bytes = pixels * pixel_bytes;
        if (at + bytes > data.size()) {
            refuse(why, TextBuilder()
                            .literal("the TGA ")
                            .literal(quoted(path))
                            .literal(" ends ")
                            .integer(static_cast<long long>(at + bytes - data.size()))
                            .literal(" byte(s) before its ")
                            .integer(width)
                            .literal("x")
                            .integer(height)
                            .literal(" pixels do"));
            return false;
        }
        flat.assign(data.begin() + static_cast<std::ptrdiff_t>(at),
                    data.begin() + static_cast<std::ptrdiff_t>(at + bytes));
    } else {
        std::size_t taken = 0;
        while (taken < pixels) {
            if (at >= data.size()) {
                refuse(why, TextBuilder()
                                .literal("the TGA ")
                                .literal(quoted(path))
                                .literal(" ends inside its run length encoded pixels (")
                                .integer(static_cast<long long>(taken))
                                .literal(" of ")
                                .integer(static_cast<long long>(pixels))
                                .literal(" read)"));
                return false;
            }
            const std::uint8_t packet = data[at++];
            const std::size_t count = static_cast<std::size_t>(packet & 0x7f) + 1;
            if ((packet & 0x80) != 0) {
                if (at + pixel_bytes > data.size() || taken + count > pixels) {
                    refuse(why, TextBuilder()
                                    .literal("the TGA ")
                                    .literal(quoted(path))
                                    .literal(" has a run length packet that overflows its ")
                                    .integer(static_cast<long long>(pixels))
                                    .literal(" pixels"));
                    return false;
                }
                for (std::size_t index = 0; index < count; index++)
                    flat.insert(flat.end(), data.begin() + static_cast<std::ptrdiff_t>(at),
                                data.begin() + static_cast<std::ptrdiff_t>(at + pixel_bytes));
                at += pixel_bytes;
            } else {
                const std::size_t bytes = count * pixel_bytes;
                if (at + bytes > data.size() || taken + count > pixels) {
                    refuse(why, TextBuilder()
                                    .literal("the TGA ")
                                    .literal(quoted(path))
                                    .literal(" has a raw packet that overflows its ")
                                    .integer(static_cast<long long>(pixels))
                                    .literal(" pixels"));
                    return false;
                }
                flat.insert(flat.end(), data.begin() + static_cast<std::ptrdiff_t>(at),
                            data.begin() + static_cast<std::ptrdiff_t>(at + bytes));
                at += bytes;
            }
            taken += count;
        }
    }

    const int origin = (descriptor >> 5) & 0x03;
    const bool rows_top_down = origin == 1 || origin == 2;
    const bool right_first = (origin == 2 || origin == 3) != ((descriptor & 0x10) != 0);

    out->width = width;
    out->height = height;
    out->rgba8.assign(pixels * 4, 255);
    for (int y = 0; y < height; y++) {
        const int source_row = rows_top_down ? y : (height - 1 - y);
        for (int x = 0; x < width; x++) {
            const int source_column = right_first ? (width - 1 - x) : x;
            const std::size_t source = static_cast<std::size_t>(source_row) * static_cast<std::size_t>(width) +
                                       static_cast<std::size_t>(source_column);
            const std::uint8_t *texel = flat.data() + source * pixel_bytes;
            std::uint8_t red = 0;
            std::uint8_t green = 0;
            std::uint8_t blue = 0;
            std::uint8_t alpha = 255;
            if (palette) {
                const int entry = static_cast<int>(texel[0]) - map_first;
                if (entry < 0 || entry >= map_length) {
                    refuse(why, TextBuilder()
                                    .literal("the TGA ")
                                    .literal(quoted(path))
                                    .literal(" uses the palette index ")
                                    .integer(texel[0])
                                    .literal(" and it declares ")
                                    .integer(map_length)
                                    .literal(" entries from ")
                                    .integer(map_first));
                    return false;
                }
                const std::uint8_t *colour =
                    palette_bytes.data() + static_cast<std::size_t>(entry) * palette_entry_bytes;
                blue = colour[0];
                green = colour[1];
                red = colour[2];
                if (palette_entry_bytes == 4)
                    alpha = colour[3];
            } else {
                blue = texel[0];
                green = texel[1];
                red = texel[2];
                if (pixel_bytes == 4)
                    alpha = texel[3];
            }
            const std::size_t target =
                (static_cast<std::size_t>(y) * static_cast<std::size_t>(width) + static_cast<std::size_t>(x)) * 4;
            out->rgba8[target] = red;
            out->rgba8[target + 1] = green;
            out->rgba8[target + 2] = blue;
            out->rgba8[target + 3] = alpha;
        }
    }
    return true;
}

bool decode_bmp(const std::string &path, const std::vector<std::uint8_t> &data, DecodedImage *out, std::string *why) {
    if (data.size() < 14 + 40) {
        refuse(why, TextBuilder()
                        .literal("the file ")
                        .literal(quoted(path))
                        .literal(" is shorter than a BMP file header plus an info header"));
        return false;
    }
    const std::uint32_t pixel_offset = little_u32(data, 10);
    const std::uint32_t header_bytes = little_u32(data, 14);
    if (header_bytes < 40) {
        refuse(why, TextBuilder()
                        .literal("the BMP ")
                        .literal(quoted(path))
                        .literal(" carries a ")
                        .integer(static_cast<long long>(header_bytes))
                        .literal(" byte info header (the OS/2 core header) and this decoder reads the 40 byte one and"
                                 " its extensions; nothing was guessed"));
        return false;
    }
    const std::int32_t raw_width = little_i32(data, 18);
    const std::int32_t raw_height = little_i32(data, 22);
    const int planes = little_u16(data, 26);
    const int bits = little_u16(data, 28);
    const std::uint32_t compression = little_u32(data, 30);
    if (planes != 1) {
        refuse(why, TextBuilder()
                        .literal("the BMP ")
                        .literal(quoted(path))
                        .literal(" declares ")
                        .integer(planes)
                        .literal(" colour planes"));
        return false;
    }
    if (compression != 0) {
        const char *name = compression == 1   ? "BI_RLE8"
                           : compression == 2 ? "BI_RLE4"
                           : compression == 3 ? "BI_BITFIELDS"
                                              : "an unnamed method";
        refuse(why, TextBuilder()
                        .literal("the BMP ")
                        .literal(quoted(path))
                        .literal(" is compressed with method ")
                        .integer(static_cast<long long>(compression))
                        .literal(" (")
                        .literal(name)
                        .literal(") and this decoder reads uncompressed 24 and 32 bit bitmaps only; nothing was"
                                 " guessed"));
        return false;
    }
    if (bits != 24 && bits != 32) {
        refuse(why, TextBuilder()
                        .literal("the BMP ")
                        .literal(quoted(path))
                        .literal(" is ")
                        .integer(bits)
                        .literal(" bits per pixel and this decoder reads 24 and 32; nothing was guessed"));
        return false;
    }
    if (raw_width <= 0 || raw_height == 0) {
        refuse(why, TextBuilder()
                        .literal("the BMP ")
                        .literal(quoted(path))
                        .literal(" declares ")
                        .integer(raw_width)
                        .literal("x")
                        .integer(raw_height)
                        .literal(" pixel(s) and a picture needs two positive sides"));
        return false;
    }
    const int width = raw_width;
    const bool rows_top_down = raw_height < 0;
    const int height = rows_top_down ? -raw_height : raw_height;
    const std::size_t stride = ((static_cast<std::size_t>(width) * static_cast<std::size_t>(bits) + 31) / 32) * 4;
    if (pixel_offset + stride * static_cast<std::size_t>(height) > data.size()) {
        refuse(why, TextBuilder()
                        .literal("the BMP ")
                        .literal(quoted(path))
                        .literal(" ends before its ")
                        .integer(width)
                        .literal("x")
                        .integer(height)
                        .literal(" pixels do"));
        return false;
    }
    const std::size_t bytes_per_pixel = static_cast<std::size_t>(bits / 8);
    out->width = width;
    out->height = height;
    out->rgba8.assign(static_cast<std::size_t>(width) * static_cast<std::size_t>(height) * 4, 255);
    for (int y = 0; y < height; y++) {
        const int source_row = rows_top_down ? y : (height - 1 - y);
        const std::size_t row_at = pixel_offset + stride * static_cast<std::size_t>(source_row);
        for (int x = 0; x < width; x++) {
            const std::uint8_t *texel = data.data() + row_at + static_cast<std::size_t>(x) * bytes_per_pixel;
            const std::size_t target =
                (static_cast<std::size_t>(y) * static_cast<std::size_t>(width) + static_cast<std::size_t>(x)) * 4;
            out->rgba8[target] = texel[2];
            out->rgba8[target + 1] = texel[1];
            out->rgba8[target + 2] = texel[0];
            out->rgba8[target + 3] = bytes_per_pixel == 4 ? texel[3] : 255;
        }
    }
    return true;
}

} // namespace

void set_host_image_decoder(HostImageDecoder decoder) { host_decoder = decoder; }

bool decode_image_file(const std::string &path, DecodedImage *out, std::string *why) {
    if (out == nullptr || why == nullptr) {
        if (why != nullptr)
            *why = "the decoder was handed nowhere to put the picture";
        return false;
    }
    *out = DecodedImage();
    *why = std::string();
    std::ifstream file(from_utf8(path), std::ios::binary);
    if (!file) {
        refuse(why,
               TextBuilder().literal("the file ").literal(quoted(path)).literal(" is not there (it cannot be opened)"));
        return false;
    }
    std::vector<std::uint8_t> data((std::istreambuf_iterator<char>(file)), std::istreambuf_iterator<char>());
    const bool read_failed = file.bad();
    file.close();
    if (read_failed) {
        refuse(why, TextBuilder()
                        .literal("the file ")
                        .literal(quoted(path))
                        .literal(" could not be read to its end (the read failed part way)"));
        return false;
    }
    if (data.empty()) {
        refuse(why, TextBuilder().literal("the file ").literal(quoted(path)).literal(" is empty"));
        return false;
    }
    if (starts_with(data, {0x89, 'P', 'N', 'G'}))
        return host_decodes(path, "PNG", out, why);
    if (starts_with(data, {0xFF, 0xD8, 0xFF}))
        return host_decodes(path, "JPEG", out, why);
    if (starts_with(data, {'B', 'M'}))
        return decode_bmp(path, data, out, why);
    const int image_type = data.size() > 2 ? data[2] : 0;
    const bool tga_shape = image_type == 1 || image_type == 2 || image_type == 3 || image_type == 9 ||
                           image_type == 10 || image_type == 11;
    if (tga_shape)
        return decode_tga(path, data, out, why);
    refuse(why, TextBuilder()
                    .literal("the file ")
                    .literal(quoted(path))
                    .literal(" carries no signature this decoder knows (not a TGA image type 1/2/3/9/10/11, not a"
                             " BMP 'BM', not a PNG or a JPEG); nothing was guessed"));
    return false;
}

} // namespace cpu_render
} // namespace mmdm
