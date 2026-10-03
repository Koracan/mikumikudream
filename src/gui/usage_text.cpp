#include "gui/usage_text.h"

#include "gui/entries.h"        // help_header_text()：入口清单由声明表渲染（不是第二份手抄文字）
#include "gui/gizmo_cli.h"
#include "gui/param_groups.h"   // 会话来源那份声明：下面那段「仍然按 flag 收」的行由它渲染
#include "gui/screenshot.h"      // kDefaultScreenshotWidth / Height（--screenshot-size 的默认值）
#include "gui/viewport_cli.h"

#include <cstdio>
#include <iterator>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

namespace {

//   过渡段（英文，接口文本）：上面那段是入口清单，下面这段是**还没迁成入口**的那些 flag 家族
//   与它们仍然认得的旧拼写。这一段随着那几个家族各自迁走而变短，最后一段会整段消失。
const char *const kLegacyNote =
"The entries above take a parameter table of their own. The flags below are the\n"
"other spellings this program takes: each one still selects a mode by itself, and\n"
"each one keeps working.\n";

//   下面这几行是**会话来源**那几个名字（模型 / 动作 / profile / 子步 / 起止帧 / 约束图）：
//   它们已经进了入口的参数表，而手柄与视口两族还没迁，所以那两族仍然按 flag 收它们。
//   这一段由会话来源那份声明渲染 —— 同一个名字在那两边是同一个意思、同一个默认值。
const char *const kSessionSourceNote =
"\nThe families that are not entries yet still take the session-source names below as plain\n"
"flags. The entries that share a parameter group declare each of them once, so the meaning and\n"
"the default here are the same ones.\n";

std::string legacy_flag_usage_text() {
    const char *const format =
"用法：mmdm_gui\n"
"  [--version|-v] [--self-test] [--smoke-test]\n"
"  [--window-probe [--profile <name|path>] [--window-op <op>]... [--window-shot <png>]]\n"
"  [--screenshot <path.png> [--screenshot-size WxH]]\n"
"  [--viewport-dump <file.json>]\n"
"  [--viewport-render [--viewport-shot <png>]] [--rhi-probe]\n"
"  [--rhi <name>] [--python <script> [-- args...]] [--help|-h]\n"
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
"               完整的 op 语法见 --gizmo-op 与下面的 --viewport-* 那一批\n"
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
    return text;
}

}  // namespace

//   mmdm_gui --help 的形状（第一段）：入口清单由**声明表**渲染（gui/entries.cpp），后面接上
//   还没迁成入口的那些 flag 家族各自那一段。三段拼成的这一份就是窗口 Help → 用法 那个载荷
//   （两个前端共用同一份用法文本，不许窗口那边手抄第二份）。
std::string usage_text() {
    //   会话来源那几个名字里，还有几个**仍然按 flag 收**（手柄与视口两族还没迁成入口）。
    //   那一段由会话来源那份声明渲染（名字、含义、默认值都不在这里重抄一遍）；两族各自迁走之后
    //   这个名单就空了，整段随之消失。
    static const char *const kStillPlainFlags[] = {"model", "motion", "profile", "substeps", "start", "end",
                                                    "ik-graph"};
    std::vector<std::string> still_plain_flags(std::begin(kStillPlainFlags),
                                                std::end(kStillPlainFlags));
    std::string text = help_header_text();
    text += kLegacyNote;
    text += legacy_flag_usage_text();
    text += kSessionSourceNote;
    text += session_source_flag_lines(still_plain_flags);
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
