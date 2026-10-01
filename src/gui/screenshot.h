// 票 28：把主窗口 grab() 成一张 PNG —— **给眼睛用的**，不是验收。
//
// ★ 这不是验收 ★ 像素字节依赖 Qt 版本 / 字体 / DPI / 平台插件 ⇒ 拿 PNG 做**金值比对**必然跨机假红，
// 而一条会假红的检查比没有检查更糟（它会训练人忽略红；见 docs/agents/test-disciplines.md §1 与
// .scratch/gui-motion-editing/issues/28-window-screenshot-for-eyeballing.md 的「为什么它不是验收」）。
//
// 所以本文件的契约只有一条：**接口成立** ——
//   * 把 PNG 写出来了；
//   * 报告里的字节数 / sha256 与**盘上那份**逐字节一致；
//   * PNG 的宽高等于**请求的尺寸**（--screenshot-size）；
//   * 失败要么响亮（rc=1 且点名是哪一种），要么**什么都不留**（不留 0 字节 / 1x1 的半成品）。
// 「看起来对不对」由**人看图**判断 —— 这是它存在的唯一目的。跨机可比的那部分（rc / 魔数 / IHDR
// 宽高 / sha256）由 tests/test_28_gui_screenshot.py 钉住；报告里的颜色数 / nonblank 只是
// 「是不是一片纯色」的**弱**判据，不许当验收（GUI 的验收是票 13 的 --smoke-test）。
//
// 平台：**同一份实现**服务 offscreen 与真窗口，不分叉（选哪条路由 QT_QPA_PLATFORM 决定，
// main.cpp 在它为空时默认设 offscreen）。两条路的差别只有一个：真窗口会真的短暂显示一下。
#pragma once

#include <QtCore/QString>

class QWidget;

namespace mmdm {
namespace gui {

// --screenshot-size 的默认值（唯一定义处；main.cpp 的用法文本取它，--help 里印的就是这两个数）。
constexpr int kDefaultScreenshotWidth = 1280;
constexpr int kDefaultScreenshotHeight = 800;

// 尺寸上限。超过它多半是打错了（多写一个 0）：一张 16384x16384 的 ARGB32 就已经是 1 GiB。
constexpr int kMaxScreenshotSide = 16384;

// 一次 PNG 落盘请求。width/height 是**请求的尺寸**：截图前窗口按它 resize，PNG 的宽高必须等于它。
struct ScreenshotRequest {
    QString path;                                 // 目标 .png（相对路径按进程 cwd 解析；报告里印绝对路径）
    int width = kDefaultScreenshotWidth;
    int height = kDefaultScreenshotHeight;
};

// 一次截图的结果。
//   ok=true  -> line 是**一行可核对**的信息，**字段 schema 固定**（键名与顺序都固定）：
//                 path=<绝对路径> size=WxH requested=WxH bytes=<N> sha256=<64hex>
//                 colors=<C> nonblank=<true|false> scaled=<0|1> platform=<name>
//                 fontdir=<字体目录|none>
//               其中 requested= 与 scaled= 是「**偏离永远被说出来**」的那两个字段：谁把它们
//               删掉（= 变成默默缩放），tests/test_28_gui_screenshot.py 里那条 schema 断言就红。
//               fontdir= 回答的是"它到底有没有被指到字体目录"（offscreen 插件没有自己的字体库，
//               没有这个提示时画面文字全是豆腐块；字据在 tests/test_28_gui_screenshot.py 的 fontdir 那两条）。
//               调用方原样打出来即可；
//   ok=false -> failure 里**点名**是哪一种失败（尺寸非法 / 写不进去 / 截图失败 / 编码失败…），
//               调用方据此给 rc=1。
struct ScreenshotOutcome {
    bool ok = false;
    QString line;
    QString failure;
};

// "WxH" -> (width, height)。**尺寸合法性的唯一判据**（两边都 > 0 且 <= kMaxScreenshotSide）。
// 非法时返回 false 且 failure **点名**拿到的那个字符串与原因（缺分隔符 / 不是十进制整数 /
// 0 或负 / 太大）。--screenshot-size 0x0 走的就是这里（rc=1 且点名尺寸非法）。
bool parse_screenshot_size(const QString& text, int* width, int* height, QString* failure);

// 把**已经 show() 过、布局已经落定**的窗口 grab() 成 PNG。
// 前置条件由调用方保证（show() + 抽干事件队列），因为那两件事是 QApplication 的活。
ScreenshotOutcome capture_screenshot(QWidget& window, const ScreenshotRequest& request);

}  // namespace gui
}  // namespace mmdm
