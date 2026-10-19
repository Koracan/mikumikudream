#pragma once

#include <string>

namespace mmdm {
namespace gui {

std::string usage_text();

std::string one_line(const std::string &text);

enum class HelpDisplay { Show, LogOnly };

struct HelpDisplayDecision {
    HelpDisplay display = HelpDisplay::LogOnly;
    std::string name;
    std::string reason;
};

HelpDisplayDecision help_display_decision(bool headless, bool interactive);

}
}
