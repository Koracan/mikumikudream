// ★ 票 11：用法文本的**唯一**实现（见头文件的两条）。
//
// 为什么在这里而不在 main.cpp：票面要求 Help → 用法 与 --help **同源**，而「同源」只有写成
// **一个函数**才是代码事实（两处各自拼一份 ≠ 同源）。
//
// 下面那个字面量是从 main.cpp 的 printUsage() **原样**搬过来的（当时用 build/logs 下的脚本搬，
// 转义一个字符都没动）⇒ 打出来的字节与搬家之前逐字节相同；本票有意加进去的只有 Help 那两行说明。
#include "gui/usage_text.h"

#include "gui/gizmo_cli.h"       // 票 16 的用法（--gizmo-*）
#include "gui/screenshot.h"      // kDefaultScreenshotWidth / Height（--screenshot-size 的默认值）
#include "gui/timeline_cli.h"    // 票 15 的用法（--timeline-*）
#include "gui/viewport_cli.h"    // 票 14 的用法（--viewport-* / --rhi-*）

#include <cstdio>
#include <string>

namespace mmdm {
namespace gui {

std::string usage_text() {
    const char *const format =
"用法：mmdm_gui [--version|-v] [--self-test] [--smoke-test] "
                "[--window-probe [--profile <name|path>] [--window-op <op>]... [--window-shot <png>]] "
                "[--screenshot <path.png> [--screenshot-size WxH]] "
                "[--timeline-dump <file.json>] [--timeline-scrub <帧[,帧...]>] [--timeline-play <首>-<末>] "
                "[--timeline-window] [--timeline-probe] [--no-frame-cache] "
                "[--viewport-dump <file.json>] [--viewport-render [--viewport-shot <png>]] "
                "[--rhi-probe] [--rhi <name>] "
                "[--python <script> [-- args...]] [--help|-h]\n"
                "  --version    打印编译期 / 运行期的 Qt 版本（不建窗口）\n"
                "  --self-test  票 12 的最小窗口自检（offscreen，320x200）\n"
                "  --smoke-test 票 13 的无头冒烟：整个控件树 + 按 objectName 的逐条断言（**这才是验收**）\n"
                "  --window-probe 票 01 的**接线判据**（无头）：把菜单项**真的** QAction::trigger() 一遍，逐条打出\n"
                "               结论 + 命令日志长了**几行** + 会话状态 + 要上传的那批字节的 sha256。\n"
                "               每条 trigger **恰好一行**命令日志；摘掉一处 connect ⇒ 当场点名那个动作、rc=1\n"
                "  --window-op <op>  --window-probe 的脚本（可重复、按顺序）：trigger:<动作稳定名> /\n"
                "               open-model:<path> / open-motion:<path> / open-project:<path> / save-project:<path>\n"
                "               ★ 票 05 ★ export-baked-vmd:<path>（导出烘焙 VMD：把这个会话的动作经**算子入口**\n"
                "               跑 bake 塌陷成纯 FK；产物的字节与 CLI 那条命令**逐字节相同**；没有会话 / 没有\n"
                "               动作 / 目标目录不存在 / 路径是目录 / 写盘失败 ⇒ 点名拒绝且**不留半个产物**）\n"
                "               ★ 票 12 ★ 导出期间界面**不冻结**（烘焙在**工作线程**上跑，UI 线程只泵事件\n"
                "               循环）并且有一条**跟着真实帧数走**的进度（探针每条 op 打一行 [PROGRESS]：ticks=\n"
                "               是探针自己的 1ms 定时器滴答次数 —— 0 就是冻结；frames= / per_frame= 是探针自己记的\n"
                "               帧序列）。进度**不进产物**。$MMDM_EXPORT_PROGRESS=off 关掉进度反馈（判据拿它做\n"
                "               “开了与不开，产物逐字节相同”的现场）；=throw 让进度回调抛异常（判据拿它证\n"
                "               “回调坏了也不许把窗口卡住”）。**本票不提供取消**（开始就跑到完）\n"
                "               （**路径留空 = 走文件对话框**：无头下答案来自 $MMDM_FILE_DIALOG_ANSWERS，\n"
                "               队列空 / 没注入 ⇒ 点名拒绝；真窗口下弹真 QFileDialog）/ frame:<n> / undo / redo /\n"
                "               select:<骨下标>（动作稳定名 = app_actions() 里的那一个；见 docs/build/qt-gui.md）\n"
                "               ★ 票 03 ★ pick:<px>,<py> / outline:<行号>（0 = 模型、r = 骨 r-1）/\n"
                "               pose:<分量>:<值>（分量 px/py/pz/rx/ry/rz/rw）/ keypose[:<骨名>[:<帧>]] /\n"
                "               drag:... / grab:...（与 --gizmo-op 同一套语法：视口的鼠标那一路）\n"
                "               ★ 票 04 ★ assemble（把此刻要交给视口的那份字节装配出来；没有会话 / 没有模型 /\n"
                "               尺寸没交进来 ⇒ 点名拒绝）/ ledger（读 Viewport::uploads() 的**真**上传账本；\n"
                "               无头 ⇒ 点名说清\"要真窗口\"，绝不把空账本当绿）/ play:<滴答数>（**真的**驱动\n"
                "               时间轴控件：play -> tick × n -> pause，每一滴答走会话的 advance()）\n"
                "               ★ 票 09 ★ dump-bones:<path>（把**这个会话此刻那一帧**的每骨世界矩阵写成\n"
                "               JSONL，与 dump_bones --format json 同一批字段 —— \"窗口里看见的那一帧\"与\n"
                "               \"导出的那一帧\"因此可以在同一帧、同一批骨上逐位对账；没有会话 ⇒ 点名拒绝）\n"
                "               ★ 票 10 ★ 视图导航（编辑器相机；与 Blender 一致）：orbit:<dx>,<dy>（中键拖）/\n"
                "               pan:<dx>,<dy>（Shift+中键拖）/ zoom:<格数>（滚轮；正 = 上滚 = 推近）/\n"
                "               align-camera（View → 对齐会话相机：回到**会话相机**）—— 没有会话 / 视口像素\n"
                "               是 0x0 ⇒ 点名拒绝；到界（俯仰上限 / 距离上下限）⇒ 夹取**并点名**（不许静默夹取）。\n"
                "               pixel-of:<骨下标>（那根骨的世界位置**投影到的像素**：投影的唯一实现在 gui/gizmo.h，\n"
                "               拾取的反解在 gui/selection.h —— 两支独立实现）/\n"
                "               view-mouse:press:<left|middle|right>[:shift] / view-mouse:move:<x>,<y> /\n"
                "               view-mouse:release[:<键>] / view-mouse:wheel:<格数>[:<x>,<y>]（**真的**把一次\n"
                "               鼠标/滚轮事件交给视口控件：控件 -> 回调 -> 一条命令 —— 左键 == 拾取那条老路）\n"
                "  --profile <name|path>  ★ 票 09：窗口会话这一次运行要用的物理 profile ★（默认 \"stable\"，\n"
                "               与 CLI 的默认同一份：真的推进物理）。none = 纯 FK/IK。名字在这里就用**唯一**的\n"
                "               resolve_physics_profile 判一次：.json 路径不存在 / 打错的名字 ⇒ **点名拒绝**\n"
                "               （rc=2；\"stable\" 这个名字找不到文件时按内置等价物 + 那条 [WARN] 走 —— 与 CLI\n"
                "               的默认同一个兜底）。会话里的开关是 View → 物理预览，见状态栏的 physics= 那一格\n"
                "  --window-shot <png>  ★ 票 07：**给眼睛看**的真窗口图（装好模型、擦到某一帧）★ ——\n"
                "               只在 --window-probe 下有意义；**不是判据**（不比对像素、不存基线、不进\n"
                "               tools\\test.bat 的判定）。要真窗口 + 有会话 + 视口像素非零，缺一条**点名拒绝**\n"
                "  --screenshot 建起**与 --smoke-test 同一棵**控件树，grab() 主窗口存成 PNG（★给眼睛用的）\n"
                "               **这不是验收**（验收 = --smoke-test）：不做金值比对、不存基线 PNG\n"
                "               不做像素 / 金值比对；报告里给绝对路径 / 宽高 / 字节数 / sha256 / 颜色数\n"
                "  --screenshot-size WxH   PNG 的宽高（默认 %dx%d；两边都必须 > 0，例：640x480）\n"
                "  --python     无头建起外壳后跑一段嵌入 CPython 脚本（脚本里用 mmdm.execute_operator）\n"
                "  平台：没设 QT_QPA_PLATFORM 时默认 offscreen（无头）；设成 windows 就抓真窗口，实现同一份\n"
                "  （不带参数 = 开一个窗口：菜单 / 面板 / 时间轴占位 / 视口占位）\n";
    // 两个 %d 占位（--screenshot-size 的默认宽高）与原来那一行 printf 同一批实参。
    // 先问长度再写一次：任何长度都不会被截断（截断会让"同源"这条判据变成空转）。
    const int needed = std::snprintf(nullptr, 0, format, kDefaultScreenshotWidth, kDefaultScreenshotHeight);
    std::string text(needed > 0 ? static_cast<std::size_t>(needed) : std::size_t(0), '\0');
    if (needed > 0) {
        std::snprintf(&text[0], text.size() + 1, format, kDefaultScreenshotWidth, kDefaultScreenshotHeight);
    }
    // 各模式自己那一份用法（实现在各自的 *_cli.cpp）：这里只把**顺序**钉一次。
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
        // 平台先判：无头下**什么都不弹**。理由是票 02 立的：模态 exec() 在无头下没有人点，会永远
        // 等下去（探针会挂住）；而且 offscreen 下也没有人看得到那个面板。
        // 结论走状态栏那一行 + 命令日志（载荷仍然写进面板，只是**不亮**它）。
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
