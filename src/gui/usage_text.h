#pragma once

#include <string>

namespace mmdm {
namespace gui {

std::string usage_text();

std::string one_line(const std::string &text);

enum class HelpDisplay { Show, LogOnly };

struct HelpDisplayDecision {
    HelpDisplay display = HelpDisplay::LogOnly;
    std::string name;    // "show" / "log-only"（探针与测试读的就是它）
    std::string reason;  // 为什么这么决定（**点名**；log-only 时说清为什么不能显示）
};

HelpDisplayDecision help_display_decision(bool headless, bool interactive);

}  // namespace gui
}  // namespace mmdm
