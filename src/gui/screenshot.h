#pragma once

#include <QtCore/QString>
#include <QtCore/QtGlobal>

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
    //   报告与失败文本里点名的**那一处**：命令行那条入口是 --screenshot，会话命令那条是
    //   session.screenshot。默认值让入口那一侧的字节逐字不变。
    QString label = QString::fromUtf8("--screenshot");
};

struct ScreenshotOutcome {
    bool ok = false;
    QString line;
    QString failure;
    //   同样的那几个读数，**结构化**的一份：会话命令的响应就搭在它上面（不解析自己那句话）。
    QString path;          // 落在盘上的绝对路径（文件读写用的就是它）
    qint64 bytes = 0;
    QString sha256;
    int width = 0;         // 写出去的那张图自己的尺寸
    int height = 0;
};

bool parse_screenshot_size(const QString& text, int* width, int* height, QString* failure);

ScreenshotOutcome capture_screenshot(QWidget& window, const ScreenshotRequest& request);

}  // namespace gui
}  // namespace mmdm
