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

//   label 是**那一处**的名字：命令行那条入口是 --screenshot，会话命令那条是 session.screenshot
//   （ScreenshotRequest::label 的默认值就是入口那一个）。
QString fail(const QString& label, const QString& kind, const QString& detail)
{
    return QString::fromUtf8("[FAIL] %1 %2: %3").arg(label).arg(kind).arg(detail);
}

//   尺寸解析（parse_screenshot_size）只服务命令行那条入口，所以它的名字是默认的那一个。
QString fail(const QString& kind, const QString& detail)
{
    return fail(ScreenshotRequest().label, kind, detail);
}

QString size_text(int width, int height)
{
    return QString::fromUtf8("%1x%2").arg(width).arg(height);
}

// 为什么要有它：截图最容易的坏法是"一片空白 / 一片灰"，肉眼翻图之前先有个数。但它**不是**验收判据
struct ColorStats {
    int colors = 0;
    bool nonblank = false;
};

ColorStats count_colors(const QImage& image)
{
    QSet<QRgb> seen;
    for (int y = 0; y < image.height(); ++y) {
        const QRgb* row = reinterpret_cast<const QRgb*>(image.constScanLine(y));
        for (int x = 0; x < image.width(); ++x) {
            seen.insert(row[x]);
        }
    }
    ColorStats stats;
    stats.colors = static_cast<int>(seen.size());
    stats.nonblank = stats.colors > 1;
    return stats;
}

}  // namespace

bool parse_screenshot_size(const QString& text, int* width, int* height, QString* failure)
{
    const QString trimmed = text.trimmed();
    const QString shape = QString::fromUtf8("decimal integers in WxH form (for example %1)")
                              .arg(size_text(kDefaultScreenshotWidth, kDefaultScreenshotHeight));
    const qsizetype separator = trimmed.indexOf(QLatin1Char('x'), 0, Qt::CaseInsensitive);
    const qsizetype last = trimmed.lastIndexOf(QLatin1Char('x'), -1, Qt::CaseInsensitive);
    if (separator <= 0 || separator != last || separator == trimmed.size() - 1) {
        if (failure != nullptr) *failure = fail(QString::fromUtf8("bad size"),
                                                QString::fromUtf8("%1: %2").arg(text, shape));
        return false;
    }
    bool ok_width = false;
    bool ok_height = false;
    const int parsed_width = trimmed.left(separator).toInt(&ok_width);
    const int parsed_height = trimmed.mid(separator + 1).toInt(&ok_height);
    if (!ok_width || !ok_height) {
        if (failure != nullptr) *failure = fail(QString::fromUtf8("bad size"),
                                                QString::fromUtf8("%1: %2").arg(text, shape));
        return false;
    }
    if (parsed_width <= 0 || parsed_height <= 0) {
        if (failure != nullptr) {
            *failure = fail(QString::fromUtf8("bad size"),
                            QString::fromUtf8("%1: width and height must both be > 0 (0 and negatives cannot produce a picture)")
                                .arg(text));
        }
        return false;
    }
    if (parsed_width > kMaxScreenshotSide || parsed_height > kMaxScreenshotSide) {
        if (failure != nullptr) {
            *failure = fail(QString::fromUtf8("bad size"),
                            QString::fromUtf8("%1: the upper bound is %2 (anything larger is usually a typo'd zero)")
                                .arg(text, size_text(kMaxScreenshotSide, kMaxScreenshotSide)));
        }
        return false;
    }
    if (width != nullptr) *width = parsed_width;
    if (height != nullptr) *height = parsed_height;
    return true;
}

ScreenshotOutcome capture_screenshot(QWidget& window, const ScreenshotRequest& request)
{
    ScreenshotOutcome outcome;
    if (request.path.isEmpty()) {
        outcome.failure = fail(request.label, QString::fromUtf8("argument"),
                               QString::fromUtf8("no output path given (--screenshot <path.png>)"));
        return outcome;
    }
    if (request.width <= 0 || request.height <= 0) {
        outcome.failure = fail(request.label, QString::fromUtf8("bad size"),
                               QString::fromUtf8("%1: width and height must both be > 0")
                                   .arg(size_text(request.width, request.height)));
        return outcome;
    }

    const QPixmap pixmap = window.grab();
    if (pixmap.isNull() || pixmap.width() <= 0 || pixmap.height() <= 0) {
        outcome.failure = fail(request.label, QString::fromUtf8("screenshot failed"),
                               QString::fromUtf8("grab() returned an empty pixmap (did the %1 platform plugin fail to paint the widget tree?)")
                                   .arg(QGuiApplication::platformName()));
        return outcome;
    }
    QImage image = pixmap.toImage();
    //   grab() 交出来的那一对原生像素：归一化之后，它就是"没有别处可查"的那个来源。
    const int grab_width = image.width();
    const int grab_height = image.height();
    bool scaled = false;
    if (image.width() != request.width || image.height() != request.height) {
        image = image.scaled(request.width, request.height, Qt::IgnoreAspectRatio,
                             Qt::SmoothTransformation);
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
        file.cancelWriting();   // 半成品丢掉（0 字节 / 1x1 的假货比"没有文件"更坏）
        outcome.failure = fail(request.label, QString::fromUtf8("cannot write"),
                               QString::fromUtf8("%1 (%2; the damaged temporary file has been discarded)")
                                   .arg(display, file.errorString()));
        return outcome;
    }

    QFile readback(absolute);
    if (!readback.open(QIODevice::ReadOnly)) {
        QFile::remove(absolute);   // 读不回来 = 留着一个没人算过的东西没有意义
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
                                   .arg(display).arg(bytes.size()).arg(on_disk.size()));
        return outcome;
    }
    Sha256 hasher;
    if (!on_disk.isEmpty()) hasher.update(on_disk.constData(), static_cast<std::size_t>(on_disk.size()));
    const QByteArray sha256 = QByteArray::fromStdString(hasher.hex_digest());
    const ColorStats colors = count_colors(image);
    const QString fontdir = qEnvironmentVariable("QT_QPA_FONTDIR");

    outcome.ok = true;
    outcome.path = absolute;
    outcome.bytes = static_cast<qint64>(on_disk.size());
    outcome.sha256 = QString::fromUtf8(sha256);
    outcome.width = image.width();
    outcome.height = image.height();
    outcome.grab_width = grab_width;
    outcome.grab_height = grab_height;
    outcome.normalized = scaled;
    outcome.line =
        QString::fromUtf8("[OK] gui screenshot: path=%1 size=%2 requested=%3 bytes=%4 sha256=%5 "
                          "colors=%6 nonblank=%7 scaled=%8 platform=%9 fontdir=%10")
            .arg(display, size_text(image.width(), image.height()),
                 size_text(request.width, request.height))
            .arg(static_cast<qulonglong>(on_disk.size()))
            .arg(QString::fromUtf8(sha256))
            .arg(colors.colors)
            .arg(colors.nonblank ? QString::fromUtf8("true") : QString::fromUtf8("false"))
            .arg(scaled ? 1 : 0)
            .arg(QGuiApplication::platformName())
            .arg(fontdir.isEmpty() ? QString::fromUtf8("none") : fontdir);
    return outcome;
}

}  // namespace gui
}  // namespace mmdm
