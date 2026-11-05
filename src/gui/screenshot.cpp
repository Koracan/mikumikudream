#include "core/sha256.h"
#include "gui/screenshot.h"

#include <QtCore/QByteArray>
#include <QtCore/QBuffer>
#include <QtCore/QDir>
#include <QtCore/QFile>
#include <QtCore/QFileInfo>
#include <QtCore/QSaveFile>
#include <QtCore/QSet>
#include <QtCore/QtGlobal>
#include <QtGui/QGuiApplication>
#include <QtGui/QImage>
#include <QtGui/QPixmap>
#include <QtWidgets/QWidget>

namespace mmdm {
namespace gui {
namespace {

QString fail(const QString &label, const QString &kind, const QString &detail) {
    return QString::fromUtf8("[FAIL] %1 %2: %3").arg(label).arg(kind).arg(detail);
}

QString fail(const QString &kind, const QString &detail) { return fail(ScreenshotRequest().label, kind, detail); }

QString size_text(int width, int height) { return QString::fromUtf8("%1x%2").arg(width).arg(height); }

struct ColorStats {
    int colors = 0;
    bool nonblank = false;
};

ColorStats count_colors(const QImage &image) {
    QSet<QRgb> seen;
    for (int y = 0; y < image.height(); ++y) {
        const QRgb *row = reinterpret_cast<const QRgb *>(image.constScanLine(y));
        for (int x = 0; x < image.width(); ++x) {
            seen.insert(row[x]);
        }
    }
    ColorStats stats;
    stats.colors = static_cast<int>(seen.size());
    stats.nonblank = stats.colors > 1;
    return stats;
}

}

ScreenshotOutcome capture_screenshot(QWidget &window, const ScreenshotRequest &request) {
    ScreenshotOutcome outcome;
    if (request.path.isEmpty()) {
        outcome.failure =
            fail(request.label, QString::fromUtf8("argument"),
                 QString::fromUtf8(
                     "no output path given (the operator writes the window into a .png at the path it is given)"));
        return outcome;
    }
    if (request.width <= 0 || request.height <= 0) {
        outcome.failure = fail(
            request.label, QString::fromUtf8("bad size"),
            QString::fromUtf8("%1: width and height must both be > 0").arg(size_text(request.width, request.height)));
        return outcome;
    }

    const QPixmap pixmap = window.grab();
    if (pixmap.isNull() || pixmap.width() <= 0 || pixmap.height() <= 0) {
        outcome.failure =
            fail(request.label, QString::fromUtf8("screenshot failed"),
                 QString::fromUtf8(
                     "grab() returned an empty pixmap (did the %1 platform plugin fail to paint the widget tree?)")
                     .arg(QGuiApplication::platformName()));
        return outcome;
    }
    QImage image = pixmap.toImage();
    const int grab_width = image.width();
    const int grab_height = image.height();
    bool scaled = false;
    if (image.width() != request.width || image.height() != request.height) {
        image = image.scaled(request.width, request.height, Qt::IgnoreAspectRatio, Qt::SmoothTransformation);
        scaled = true;
    }
    image = image.convertToFormat(QImage::Format_ARGB32);

    QByteArray bytes;
    QBuffer buffer(&bytes);
    if (!buffer.open(QIODevice::WriteOnly) || !image.save(&buffer, "PNG")) {
        outcome.failure = fail(request.label, QString::fromUtf8("PNG encoding failed"),
                               QString::fromUtf8("QImage::save(PNG) failed (is the PNG plugin of qtbase missing?)"));
        return outcome;
    }
    buffer.close();

    const QString absolute = QFileInfo(request.path).absoluteFilePath();
    const QString display = QDir::toNativeSeparators(absolute);
    QSaveFile file(absolute);
    if (!file.open(QIODevice::WriteOnly)) {
        outcome.failure = fail(request.label, QString::fromUtf8("cannot write"),
                               QString::fromUtf8("%1 (%2)").arg(display, file.errorString()));
        return outcome;
    }
    if (file.write(bytes) != static_cast<qint64>(bytes.size()) || !file.commit()) {
        file.cancelWriting();
        outcome.failure = fail(request.label, QString::fromUtf8("cannot write"),
                               QString::fromUtf8("%1 (%2; the damaged temporary file has been discarded)")
                                   .arg(display, file.errorString()));
        return outcome;
    }

    QFile readback(absolute);
    if (!readback.open(QIODevice::ReadOnly)) {
        QFile::remove(absolute);
        outcome.failure = fail(request.label, QString::fromUtf8("the product cannot be read back"),
                               QString::fromUtf8("%1 (%2)").arg(display, readback.errorString()));
        return outcome;
    }
    const QByteArray on_disk = readback.readAll();
    readback.close();
    if (on_disk.size() != bytes.size()) {
        QFile::remove(absolute);
        outcome.failure = fail(request.label, QString::fromUtf8("the product is incomplete"),
                               QString::fromUtf8("%1: wrote %2 bytes, read back %3 bytes")
                                   .arg(display)
                                   .arg(bytes.size())
                                   .arg(on_disk.size()));
        return outcome;
    }
    Sha256 hasher;
    if (!on_disk.isEmpty())
        hasher.update(on_disk.constData(), static_cast<std::size_t>(on_disk.size()));
    const QByteArray sha256 = QByteArray::fromStdString(hasher.hex_digest());
    const ColorStats colors = count_colors(image);

    outcome.ok = true;
    outcome.path = absolute;
    outcome.bytes = static_cast<qint64>(on_disk.size());
    outcome.sha256 = QString::fromUtf8(sha256);
    outcome.width = image.width();
    outcome.height = image.height();
    outcome.grab_width = grab_width;
    outcome.grab_height = grab_height;
    outcome.normalized = scaled;
    outcome.colors = colors.colors;
    outcome.nonblank = colors.nonblank;
    return outcome;
}

}
}
