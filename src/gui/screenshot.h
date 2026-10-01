#pragma once

#include <QtCore/QString>

class QWidget;

namespace mmdm {
namespace gui {

constexpr int kDefaultScreenshotWidth = 1280;
constexpr int kDefaultScreenshotHeight = 800;

constexpr int kMaxScreenshotSide = 16384;

struct ScreenshotRequest {
    QString path;                                 // 目标 .png（相对路径按进程 cwd 解析；报告里印绝对路径）
    int width = kDefaultScreenshotWidth;
    int height = kDefaultScreenshotHeight;
};

struct ScreenshotOutcome {
    bool ok = false;
    QString line;
    QString failure;
};

bool parse_screenshot_size(const QString& text, int* width, int* height, QString* failure);

ScreenshotOutcome capture_screenshot(QWidget& window, const ScreenshotRequest& request);

}  // namespace gui
}  // namespace mmdm
