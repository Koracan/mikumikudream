#include "cpu_render/interface_layer_image_decoder.h"

#include <QtGui/QImage>

#include <algorithm>
#include <cstddef>
#include <string>

namespace mmdm {
namespace {

// 宿主自带的那一套图形栈：png 由 qtbase 内置，jpeg 由插件带。
bool decode_with_the_image_stack(const std::string &path, cpu_render::DecodedImage *out, std::string *why) {
    QImage loaded;
    if (!loaded.load(QString::fromUtf8(path.c_str()))) {
        *why = "the file '" + path +
               "' is a PNG or a JPEG this host's image stack cannot read (it opened it and"
               " found no picture inside)";
        return false;
    }
    const QImage rgba = loaded.convertToFormat(QImage::Format_RGBA8888);
    if (rgba.isNull() || rgba.width() <= 0 || rgba.height() <= 0) {
        *why = "the file '" + path + "' loaded as " + std::to_string(loaded.width()) + "x" +
               std::to_string(loaded.height()) + " and cannot be handed over as 8 bit RGBA";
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

} // namespace

// 有界面层的那一版多一格解码器：pixels 走的是这一台宿主自己的图形栈，不引第三方解码器。
cpu_render::HostImageDecoder interface_layer_image_decoder() { return decode_with_the_image_stack; }

} // namespace mmdm
