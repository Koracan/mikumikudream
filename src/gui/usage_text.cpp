#include "gui/usage_text.h"

#include "gui/entries.h"

#include <string>

namespace mmdm {
namespace gui {

std::string usage_text() { return help_header_text(); }

std::string one_line(const std::string &text) {
    std::string out;
    out.reserve(text.size());
    for (const char ch : text) {
        if (ch == '\n')
            out += " / ";
        else
            out.push_back(ch);
    }
    return out;
}

HelpDisplayDecision help_display_decision(bool headless, bool interactive) {
    HelpDisplayDecision decision;
    if (headless) {
        decision.display = HelpDisplay::LogOnly;
        decision.name = "log-only";
        decision.reason =
            "headless (platform=offscreen): there is no window to show a panel in, and nobody to click a modal dialog"
            " (a modal exec() under a headless platform would wait forever) => log only: the verdict goes to the status bar"
            " and the command log; the full text stays in the help panel (not shown).";
        return decision;
    }
    if (!interactive) {
        decision.display = HelpDisplay::LogOnly;
        decision.name = "log-only";
        decision.reason =
            "there is a real platform, but the window is not on screen (not shown yet / hidden) => nowhere to show it to a person"
            " => log only: the verdict goes to the status bar line.";
        return decision;
    }
    decision.display = HelpDisplay::Show;
    decision.name = "show";
    decision.reason =
        "real window and the window is visible => show the help panel (non-modal: never exec(), so nobody clicking"
        " can never wedge the window on any of these paths).";
    return decision;
}

}
}
