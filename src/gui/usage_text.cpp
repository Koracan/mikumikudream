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
        decision.reason = "headless (platform=offscreen): there is no window to show a panel in, and nobody to click a modal dialog"
        " (a modal exec() under a headless platform would wait forever) => log only: the verdict goes to the status bar"
                          " and the command log; the full text stays in the help panel (not shown).";
        return decision;
    }
    if (!interactive) {
        decision.display = HelpDisplay::LogOnly;
        decision.name = "log-only";
        decision.reason = "there is a real platform, but the window is not on screen (not shown yet / hidden) => nowhere to show it to a person"
                          " => log only: the verdict goes to the status bar line.";
        return decision;
    }
    decision.display = HelpDisplay::Show;
    decision.name = "show";
    decision.reason = "real window and the window is visible => show the help panel (non-modal: never exec(), so nobody clicking"
    " can never wedge the window on any of these paths).";
    return decision;
}

}  // namespace gui
}  // namespace mmdm
