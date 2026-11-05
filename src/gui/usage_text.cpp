#include "gui/usage_text.h"

#include <string>

namespace mmdm {
namespace gui {
namespace {

//  这一份就是给人看的那一页：它点名唯一那个名字与那几个旗标，不抄那个名字的参数（参数面由拒绝说全）。
struct UsageLine {
    const char *form;
    const char *meaning;
};

const UsageLine kUsage[] = {
    {"mmdm_gui", "open the window"},
    {"mmdm_gui python --script <file.py>", "run one Python file on that window through the operators"},
    {"mmdm_gui --help", "this text"},
};

const UsageLine kFlags[] = {
    {"--help, -h", "this text (name python for the one line that has it)"},
    {"--version, -v", "the version of this program and the Qt it was built and runs against"},
    {"--port <n>", "with no name: listen on that control port (0 = a free one the system picks)"},
    {"--no-port", "with no name: do not listen on a control port for this run"},
    {"--api-json", "the registry and the Python exit as machine-readable JSON (reads them, runs nothing)"},
    {"--self-test", "one minimal window with no display, one line of check results"},
    {"--smoke-test", "the whole widget tree with no display, every key widget checked by name"},
};

std::size_t the_widest(const UsageLine *lines, std::size_t count) {
    std::size_t width = 0;
    for (std::size_t i = 0; i < count; ++i) {
        const std::string form = lines[i].form;
        if (form.size() > width)
            width = form.size();
    }
    return width;
}

void append_block(std::string *out, const char *heading, const UsageLine *lines, std::size_t count) {
    const std::size_t width = the_widest(lines, count);
    *out += heading;
    for (std::size_t i = 0; i < count; ++i) {
        const std::string form = lines[i].form;
        *out += "  " + form + std::string(width - form.size() + 3, ' ') + lines[i].meaning + "\n";
    }
}

}

std::string usage_text() {
    std::string out;
    append_block(&out, "usage:\n", kUsage, sizeof(kUsage) / sizeof(kUsage[0]));
    out += "\n";
    append_block(&out, "flags:\n", kFlags, sizeof(kFlags) / sizeof(kFlags[0]));
    out += "\n";
    out += "The one name, python, runs one Python file on this window through the operators and prints the\n"
           "facts of every outermost call that file makes. The session it drives is the one the parameters\n"
           "open (a model, a motion, a project); with none of them it is an empty project. A parameter it does\n"
           "not take is refused by name, together with the ones it does take.\n"
           "\n"
           "(--help reads no session and runs nothing; it writes nothing either)\n";
    return out;
}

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
