#pragma once

#include "session/screenshot_limits.h"   // 一张图最宽能有多少像素：那一份声明住会话库，这里是薄壳

#include <QtCore/QString>
#include <QtCore/QtGlobal>

class QWidget;

namespace mmdm {
namespace gui {

constexpr int kDefaultScreenshotWidth = 1280;
constexpr int kDefaultScreenshotHeight = 800;

struct ScreenshotRequest {
    QString path;                                 // 目标 .png（相对路径按进程 cwd 解析；报告里印绝对路径）
    int width = kDefaultScreenshotWidth;
    int height = kDefaultScreenshotHeight;
    //   报告与失败文本里点名的**那一处**：命令行那条入口是 --screenshot，会话上那条动作是
    //   screenshot。默认值让入口那一侧的字节逐字不变。
    QString label = QString::fromUtf8("--screenshot");
};

struct ScreenshotOutcome {
    bool ok = false;
    QString line;
    QString failure;
    //   同样的那几个读数，**结构化**的一份：会话上那条动作的响应就搭在它上面（不解析自己那句话）。
    QString path;          // 落在盘上的绝对路径（文件读写用的就是它）
    qint64 bytes = 0;
    QString sha256;
    int width = 0;         // 写出去的那张图自己的尺寸
    int height = 0;
    //   归一化这件事是**说出来**的，不是静默的：grab() 交出来的那一对原生像素，与"它被缩到
    //   请求的那一对"这个事实。两者相等 = 一个像素都没动过。
    int grab_width = 0;
    int grab_height = 0;
    bool normalized = false;
};

bool parse_screenshot_size(const QString& text, int* width, int* height, QString* failure);

ScreenshotOutcome capture_screenshot(QWidget& window, const ScreenshotRequest& request);

}  // namespace gui
}  // namespace mmdm
