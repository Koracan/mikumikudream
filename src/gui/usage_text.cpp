#include "gui/usage_text.h"

#include "gui/gizmo_cli.h"
#include "gui/screenshot.h"      // kDefaultScreenshotWidth / Height（--screenshot-size 的默认值）
#include "gui/timeline_cli.h"
#include "gui/viewport_cli.h"

#include <cstdio>
#include <string>

namespace mmdm {
namespace gui {

std::string usage_text() {
    const char *const format =
"用法：mmdm_gui\n"
"  [--version|-v] [--self-test] [--smoke-test]\n"
"  [--window-probe [--profile <name|path>] [--window-op <op>]... [--window-shot <png>]]\n"
"  [--screenshot <path.png> [--screenshot-size WxH]]\n"
"  [--timeline-dump <file.json>] [--timeline-scrub <帧[,帧...]]\n"
"  [--timeline-play <首>-<末>] [--timeline-window] [--timeline-probe]\n"
"  [--no-frame-cache] [--viewport-dump <file.json>]\n"
"  [--viewport-render [--viewport-shot <png>]] [--rhi-probe]\n"
"  [--rhi <name>] [--python <script> [-- args...]] [--help|-h]\n"
"  --version    打印编译期 / 运行期的 Qt 版本（不建窗口）\n"
"  --help, -h   打印这一份用法（就是现在这屏）然后退出；它不吃任何参数，多给的名字一律拒绝\n"
"  --self-test  最小窗口自检：无头建起窗口，逐条打印检查结果\n"
"  --smoke-test 无头冒烟：建起整个控件树，按 objectName 逐条断言（这才是验收）\n"
"  --window-probe 无头探针：把菜单项真的触发一遍，逐条打印结论 + 命令日志长了几行 + 会话状态 +\n"
"                要上传的那批字节的 sha256。每条 trigger 恰好一行命令日志；摘掉一处接线就当场\n"
"                点名那个动作并以非零码退出\n"
"  --window-op <op> --window-probe 的脚本（可重复、按顺序执行）：trigger:<动作稳定名> /\n"
"               open-model:<path> / open-motion:<path> / open-project:<path> / save-project:<path> /\n"
"               export-baked-vmd:<path>（导出烘焙 VMD：把会话的动作经算子入口跑 bake 塌陷成纯 FK；\n"
"               产物的字节与命令行那条命令逐字节相同）/ frame:<帧> / undo / redo / select:<骨下标> /\n"
"               pick:<x>,<y> / outline:<行号> / pose:<分量>:<值> / keypose[:<骨名>[:<帧>]] / drag:... /\n"
"               grab:...（与 --gizmo-op 同一套语法）/ assemble / ledger / play:<滴答数> /\n"
"               dump-bones:<path> / orbit:<dx>,<dy> / pan:<dx>,<dy> / zoom:<格数> / align-camera /\n"
"               pixel-of:<骨下标> / view-mouse:press:<left|middle|right>[:shift] / view-mouse:move:<x>,<y> /\n"
"               view-mouse:release[:<键>] / view-mouse:wheel:<格数>[:<x>,<y>]。\n"
"               完整的 op 语法见 --gizmo-op 与下面的 --timeline-* / --viewport-* 那一批\n"
"  --profile <name|path> 窗口会话使用的物理 profile（默认 \"stable\"，与命令行默认的那份相同：真的推进\n"
"               物理）。none = 纯 FK/IK。名字在装载时就地解析一次：.json 路径不存在 / 名字打错 ⇒\n"
"               点名拒绝；\"stable\" 找不到文件时退回内置等价物并给一条警告。窗口里的开关是\n"
"               View → 物理预览，状态栏的 physics= 那一格说的是它现在的状态\n"
"  --window-shot <png>  只在 --window-probe 下：装好模型、擦到某一帧之后截一张真窗口图给眼睛看\n"
"               （不比对像素、不存基线、不参与判定）\n"
"  --screenshot 建起与 --smoke-test 同一棵控件树，把主窗口存成 PNG（给眼睛看，不是验收）\n"
"  --screenshot-size WxH   PNG 的宽高（默认 %dx%d；两边都必须 > 0，例：640x480）\n"
"  --python     无头建起外壳后跑一段嵌入 CPython 脚本（脚本里用 mmdm.execute_operator）\n"
"  平台：没设 QT_QPA_PLATFORM 时默认 offscreen（无头）；设成 windows 就抓真窗口，实现同一份\n"
"  （不带参数 = 开一个窗口：菜单 / 面板 / 时间轴占位 / 视口占位）\n";
    const int needed = std::snprintf(nullptr, 0, format, kDefaultScreenshotWidth, kDefaultScreenshotHeight);
    std::string text(needed > 0 ? static_cast<std::size_t>(needed) : std::size_t(0), '\0');
    if (needed > 0) {
        std::snprintf(&text[0], text.size() + 1, format, kDefaultScreenshotWidth, kDefaultScreenshotHeight);
    }
    text += timeline_usage_text();
    text += gizmo_usage_text();
    text += viewport_usage_text();
    return text;
}

std::string one_line(const std::string &text) {
    std::string out;
    out.reserve(text.size());
    for (const char ch : text) {
        if (ch == '\n') out += " / ";
        else out.push_back(ch);
    }
    return out;
}

HelpDisplayDecision help_display_decision(bool headless, bool interactive) {
    HelpDisplayDecision decision;
    if (headless) {
        decision.display = HelpDisplay::LogOnly;
        decision.name = "log-only";
        decision.reason = "无头（platform=offscreen）：没有窗口可以显示面板、也没有人点得动模态对话框"
                          "（票 02 的规矩：无头下模态 exec() 会永远等下去）⇒ 只记日志：结论进状态栏"
                          "那一行 + 命令日志，完整文本留在帮助面板里（不亮出来）。";
        return decision;
    }
    if (!interactive) {
        decision.display = HelpDisplay::LogOnly;
        decision.name = "log-only";
        decision.reason = "有真平台，但窗口没有显示在屏幕上（还没 show() / 已经隐藏）⇒ 没有地方给人看"
                          " ⇒ 只记日志：结论进状态栏那一行。";
        return decision;
    }
    decision.display = HelpDisplay::Show;
    decision.name = "show";
    decision.reason = "真窗口 + 窗口可见 ⇒ 把帮助面板亮出来（非模态：绝不 exec()，于是「没有人点」"
                      "这件事在任何一条路上都不可能把窗口挂住）。";
    return decision;
}

}  // namespace gui
}  // namespace mmdm
