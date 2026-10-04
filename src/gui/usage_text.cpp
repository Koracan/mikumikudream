#include "gui/usage_text.h"

#include "gui/entries.h"        // help_header_text()：整份帮助由**声明表**渲染（不是第二份手抄文字）

#include <string>

namespace mmdm {
namespace gui {

//   mmdm_gui --help 的全部形状：用法综述、全局 flag、入口清单 —— 三段都是一份渲染的输出，
//   源头只有那张声明表（gui/entries.cpp 的 help_header_text()）。旧形态留下的那几段手工拼接的
//   用法文字（全局 flag 段、"还没迁成入口的那几族仍然按 flag 收"那一段、视口那一段）已经整段删掉：
//   它们写的那些名字不再有解析器会比（那几个族都是入口了），却还在第一段里被印下来 —— 帮助对用户说了谎。
//   入口那一层的完整参数表由 "mmdm_gui --help <入口>" 渲染，窗口 Help → 用法 的载荷与 --help 的
//   stdout 逐字相同（不许窗口那边手抄第二份）。
std::string usage_text() {
    return help_header_text();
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
