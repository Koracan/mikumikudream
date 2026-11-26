#include "gui/image_decoder.h"

#include "core/text_builder.h"

#include <QtCore/QString>
#include <QtGui/QImage>

#include <algorithm>
#include <cstddef>
#include <string>

namespace mmdm {
namespace gui {
namespace {

bool decode_with_image_stack(const std::string &path, cpu_render::DecodedImage *out, std::string *why) {
    QImage loaded;
    if (!loaded.load(QString::fromUtf8(path.c_str()))) {
        refuse(why, TextBuilder()
                        .literal("the file '")
                        .literal(path)
                        .literal("' is a PNG or a JPEG this host's image stack cannot read (it opened it and found no"
                                 " picture inside)"));
        return false;
    }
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
        return false;
    }
    out->width = rgba.width();
    out->height = rgba.height();
    out->rgba8.assign(static_cast<std::size_t>(out->width) * static_cast<std::size_t>(out->height) * 4, 255);
    const int row_bytes = rgba.width() * 4;
    for (int y = 0; y < rgba.height(); y++) {
        const uchar *row = rgba.constScanLine(y);
        std::copy(row, row + row_bytes, out->rgba8.begin() + static_cast<std::ptrdiff_t>(y) * row_bytes);
    }
    return true;
}

}

cpu_render::HostImageDecoder image_decoder() { return decode_with_image_stack; }

}
}
