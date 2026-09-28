#include "gui/screenshot.h"

#include <QtCore/QByteArray>
#include <QtCore/QBuffer>
#include <QtCore/QCryptographicHash>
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

QString fail(const QString& kind, const QString& detail)
{
    return QString::fromUtf8("[FAIL] --screenshot %1：%2").arg(kind, detail);
}

QString size_text(int width, int height)
{
    return QString::fromUtf8("%1x%2").arg(width).arg(height);
}

// 不同颜色数 —— **弱**判据：它只回答"是不是一片纯色"。
//
// 为什么要有它：截图最容易的坏法是"一片空白 / 一片灰"，肉眼翻图之前先有个数。但它**不是**验收判据
// （换字体、换 Qt 版本、换主题、换 DPI 都会改这个数）。nonblank 的定义就一条：> 1 色。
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
    const QString shape = QString::fromUtf8("要 WxH 形态的十进制整数（例如 %1）")
                              .arg(size_text(kDefaultScreenshotWidth, kDefaultScreenshotHeight));
    const qsizetype separator = trimmed.indexOf(QLatin1Char('x'), 0, Qt::CaseInsensitive);
    const qsizetype last = trimmed.lastIndexOf(QLatin1Char('x'), -1, Qt::CaseInsensitive);
    if (separator <= 0 || separator != last || separator == trimmed.size() - 1) {
        // 0 个分隔符 / 两个分隔符 / 分隔符在头上或尾上：都不叫 WxH。
        if (failure != nullptr) *failure = fail(QString::fromUtf8("尺寸非法"),
                                                QString::fromUtf8("“%1”：%2").arg(text, shape));
        return false;
    }
    bool ok_width = false;
    bool ok_height = false;
    const int parsed_width = trimmed.left(separator).toInt(&ok_width);
    const int parsed_height = trimmed.mid(separator + 1).toInt(&ok_height);
    if (!ok_width || !ok_height) {
        if (failure != nullptr) *failure = fail(QString::fromUtf8("尺寸非法"),
                                                QString::fromUtf8("“%1”：%2").arg(text, shape));
        return false;
    }
    if (parsed_width <= 0 || parsed_height <= 0) {
        if (failure != nullptr) {
            *failure = fail(QString::fromUtf8("尺寸非法"),
                            QString::fromUtf8("“%1”：宽和高都必须 > 0（0 和负数都不行 —— 那截不出图）")
                                .arg(text));
        }
        return false;
    }
    if (parsed_width > kMaxScreenshotSide || parsed_height > kMaxScreenshotSide) {
        if (failure != nullptr) {
            *failure = fail(QString::fromUtf8("尺寸非法"),
                            QString::fromUtf8("“%1”：上限是 %2（再大多半是打错了一个 0）")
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
        outcome.failure = fail(QString::fromUtf8("参数"),
                               QString::fromUtf8("没有给输出路径（--screenshot <path.png>）"));
        return outcome;
    }
    if (request.width <= 0 || request.height <= 0) {
        // 正常路径上 parse_screenshot_size() 已经挡掉了；这是同一个判据留给"直接调本函数"的调用方。
        outcome.failure = fail(QString::fromUtf8("尺寸非法"),
                               QString::fromUtf8("%1：宽和高都必须 > 0")
                                   .arg(size_text(request.width, request.height)));
        return outcome;
    }

    // ---- 1) grab()：主窗口**整棵**控件树画进 QPixmap ----
    //
    // offscreen 与真窗口走的是这一行（没有分支）：平台由 QT_QPA_PLATFORM 决定，这里只认像素。
    const QPixmap pixmap = window.grab();
    if (pixmap.isNull() || pixmap.width() <= 0 || pixmap.height() <= 0) {
        outcome.failure = fail(QString::fromUtf8("截图失败"),
                               QString::fromUtf8("grab() 拿到的是空 pixmap（平台插件 %1 没把控件树画出来？）")
                                   .arg(QGuiApplication::platformName()));
        return outcome;
    }
    QImage image = pixmap.toImage();
    bool scaled = false;
    if (image.width() != request.width || image.height() != request.height) {
        // 高 DPI 的真窗口上 grab() 给的是**设备像素**（请求尺寸 × DPR）；请求比窗口最小尺寸还小时
        // Qt 也不会把窗口缩到那么小。两种情形都缩回**请求尺寸**，好让「PNG 宽高 == 请求尺寸」这条
        // 接口契约在任何 DPR / 任何平台上都成立。缩的是我们自己刚画出来的画面，**不是**金值比对。
        image = image.scaled(request.width, request.height, Qt::IgnoreAspectRatio,
                             Qt::SmoothTransformation);
        scaled = true;
    }
    // 定一个确定的每像素形态（颜色数统计要它；PNG 编码本身与它无关）。
    image = image.convertToFormat(QImage::Format_ARGB32);

    // ---- 2) 先在**内存**里编成 PNG：编码失败不该在盘上留下任何东西 ----
    QByteArray bytes;
    QBuffer buffer(&bytes);
    if (!buffer.open(QIODevice::WriteOnly) || !image.save(&buffer, "PNG")) {
        outcome.failure = fail(QString::fromUtf8("PNG 编码失败"),
                               QString::fromUtf8("QImage::save(PNG) 失败（qtbase 的 PNG 插件不在？）"));
        return outcome;
    }
    buffer.close();

    // ---- 3) 落盘：QSaveFile = 要么整份都在，要么**一份都不留** ----
    const QString absolute = QFileInfo(request.path).absoluteFilePath();
    const QString display = QDir::toNativeSeparators(absolute);
    QSaveFile file(absolute);
    if (!file.open(QIODevice::WriteOnly)) {
        outcome.failure = fail(QString::fromUtf8("写不进去"),
                               QString::fromUtf8("%1（%2）").arg(display, file.errorString()));
        return outcome;
    }
    if (file.write(bytes) != static_cast<qint64>(bytes.size()) || !file.commit()) {
        file.cancelWriting();   // 半成品丢掉（0 字节 / 1x1 的假货比"没有文件"更坏）
        outcome.failure = fail(QString::fromUtf8("写不进去"),
                               QString::fromUtf8("%1（%2；写坏的临时文件已丢弃）")
                                   .arg(display, file.errorString()));
        return outcome;
    }

    // ---- 4) 从**盘上**读回来算字节数与 sha256：报告里的值必须就是那份文件的值 ----
    QFile readback(absolute);
    if (!readback.open(QIODevice::ReadOnly)) {
        QFile::remove(absolute);   // 读不回来 = 留着一个没人算过的东西没有意义
        outcome.failure = fail(QString::fromUtf8("产物读不回来"),
                               QString::fromUtf8("%1（%2）").arg(display, readback.errorString()));
        return outcome;
    }
    const QByteArray on_disk = readback.readAll();
    readback.close();
    if (on_disk.size() != bytes.size()) {
        QFile::remove(absolute);
        outcome.failure = fail(QString::fromUtf8("产物不完整"),
                               QString::fromUtf8("%1：写进去 %2 字节，读回来 %3 字节")
                                   .arg(display).arg(bytes.size()).arg(on_disk.size()));
        return outcome;
    }
    const QByteArray sha256 = QCryptographicHash::hash(on_disk, QCryptographicHash::Sha256).toHex();
    const ColorStats colors = count_colors(image);
    // 字体目录：offscreen 插件没有自己的字体库（Qt 6.11 不带字体），没有提示时文字全是豆腐块。
    // 这一格只是**如实回显**调用者给 Qt 的那个提示（原样，不改分隔符），人看图时不用猜。
    const QString fontdir = qEnvironmentVariable("QT_QPA_FONTDIR");

    outcome.ok = true;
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
