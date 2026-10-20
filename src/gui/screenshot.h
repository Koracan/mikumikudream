#pragma once

#include "session/screenshot_limits.h"

#include <QtCore/QString>
#include <QtCore/QtGlobal>

class QWidget;

namespace mmdm {
namespace gui {

constexpr int kDefaultScreenshotWidth = 1280;
constexpr int kDefaultScreenshotHeight = 800;

struct ScreenshotRequest {
    QString path;
    int width = kDefaultScreenshotWidth;
    int height = kDefaultScreenshotHeight;
    QString label = QString::fromUtf8("--screenshot");
};

struct ScreenshotOutcome {
    bool ok = false;
    QString line;
    QString failure;
    QString path;
    qint64 bytes = 0;
    QString sha256;
    int width = 0;
    int height = 0;
    int grab_width = 0;
    int grab_height = 0;
    bool normalized = false;
};

bool parse_screenshot_size(const QString &text, int *width, int *height, QString *failure);

ScreenshotOutcome capture_screenshot(QWidget &window, const ScreenshotRequest &request);

}
}
