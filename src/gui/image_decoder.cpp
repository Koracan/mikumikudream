#include "gui/image_decoder.h"

#include "core/text_builder.h"

#include <QtCore/QString>
#include <QtGui/QImage>
#include <QtGui/QImageReader>

#include <algorithm>
#include <cstddef>
#include <string>

namespace mmdm {
namespace gui {
namespace {

constexpr qint64 kMegabyte = 1024 * 1024;

//   PNG 与 JPEG 交出来的是 ARGB32 / RGB32（每像素四个字节，红与蓝对调）。这两格直接写成 RGBA：一张 15770x6308
//   的图是 380 MB，先整图转换一次、再拷一次，峰值里就多出 380 MB，而这一份是它在本进程里唯一要留的那一份。
bool copy_rgba_without_a_second_picture(const QImage &image, std::vector<std::uint8_t> *out) {
    const QImage::Format format = image.format();
    if (format != QImage::Format_ARGB32 && format != QImage::Format_RGB32)
        return false;
    const int width = image.width();
    const int height = image.height();
    if (width <= 0 || height <= 0)
        return false;
    const bool opaque = format == QImage::Format_RGB32;
    const std::size_t row_pixels = static_cast<std::size_t>(width);
    out->resize(row_pixels * static_cast<std::size_t>(height) * 4);
    for (int y = 0; y < height; y++) {
        const std::uint32_t *source = reinterpret_cast<const std::uint32_t *>(image.constScanLine(y));
        std::uint32_t *target =
            reinterpret_cast<std::uint32_t *>(out->data() + static_cast<std::size_t>(y) * row_pixels * 4);
        for (std::size_t x = 0; x < row_pixels; x++) {
            const std::uint32_t pixel = source[x];
            const std::uint32_t swapped =
                (pixel & 0xFF00FF00u) | ((pixel & 0x00FF0000u) >> 16) | ((pixel & 0x000000FFu) << 16);
            target[x] = opaque ? (swapped | 0xFF000000u) : swapped;
        }
    }
    return true;
}

bool decode_with_image_stack(const std::string &path, cpu_render::DecodedImage *out, std::string *why) {
    QImageReader reader(QString::fromUtf8(path.c_str()));
    //   先问它是多大，再去解：一道超过上限的图在这里就有一句点名理由，而不是让图形栈在分配到一半时把它扔掉。
    const QSize declared = reader.size();
    if (!reader.canRead() || declared.width() <= 0 || declared.height() <= 0) {
        refuse(why, TextBuilder()
                        .literal("the file '")
                        .literal(path)
                        .literal("' is a PNG or a JPEG this host's image stack cannot read (it opened it and found no"
                                 " picture inside)"));
        return false;
    }
    const qint64 bytes = static_cast<qint64>(declared.width()) * static_cast<qint64>(declared.height()) * 4;
    if (bytes > cpu_render::kPictureBytesCeiling) {
        refuse(why, TextBuilder()
                        .literal("the file '")
                        .literal(path)
                        .literal("' declares ")
                        .integer(declared.width())
                        .literal("x")
                        .integer(declared.height())
                        .literal(" pixel(s), ")
                        .integer(bytes / kMegabyte)
                        .literal(" megabyte(s) as 8 bit RGBA, and this build carries at most ")
                        .integer(cpu_render::kPictureBytesCeiling / kMegabyte)
                        .literal(" megabyte(s) in one picture"));
        return false;
    }
    const QImage loaded = reader.read();
    if (loaded.isNull()) {
        refuse(why, TextBuilder()
                        .literal("the file '")
                        .literal(path)
                        .literal("' declares ")
                        .integer(declared.width())
                        .literal("x")
                        .integer(declared.height())
                        .literal(" pixel(s) and this host's image stack read no picture out of it"));
        return false;
    }
    out->width = loaded.width();
    out->height = loaded.height();
    if (copy_rgba_without_a_second_picture(loaded, &out->rgba8))
        return true;
    const QImage rgba = loaded.convertToFormat(QImage::Format_RGBA8888);
    if (rgba.isNull() || rgba.width() <= 0 || rgba.height() <= 0) {
        refuse(why, TextBuilder()
                        .literal("the file '")
                        .literal(path)
                        .literal("' loaded as ")
                        .integer(loaded.width())
                        .literal("x")
                        .integer(loaded.height())
                        .literal(" and cannot be handed over as 8 bit RGBA"));
        out->width = 0;
        out->height = 0;
        return false;
    }
    out->rgba8.assign(static_cast<std::size_t>(rgba.width()) * static_cast<std::size_t>(rgba.height()) * 4, 255);
    const int row_bytes = rgba.width() * 4;
    for (int y = 0; y < rgba.height(); y++) {
        const uchar *row = rgba.constScanLine(y);
        std::copy(row, row + row_bytes, out->rgba8.begin() + static_cast<std::ptrdiff_t>(y) * row_bytes);
    }
    return true;
}

}

cpu_render::HostImageDecoder image_decoder() { return decode_with_image_stack; }

void adopt_image_allocation_limit() {
    QImageReader::setAllocationLimit(static_cast<int>(cpu_render::kPictureBytesCeiling / kMegabyte));
}

}
}
