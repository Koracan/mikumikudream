#include <QtCore/QByteArray>
#include <QtCore/QElapsedTimer>
#include <QtCore/QEventLoop>
#include <QtCore/QSize>
#include <QtCore/QString>
#include <QtCore/QTimer>
#include <QtCore/qglobal.h>
#include <QtGui/QGuiApplication>
#include <QtWidgets/QApplication>
#include <QtWidgets/QLabel>
#include <QtWidgets/QMainWindow>
#include <QtWidgets/QProgressBar>
#include <QtWidgets/QStatusBar>
#include <QtWidgets/QToolButton>
#include <QtWidgets/QVBoxLayout>
#include <QtWidgets/QWidget>

#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include "cli/api_json.h"
#include "cli/embedded_python.h"
#include "gui/control_port.h"
#include "session/digest_sources.h"
#include "gui/entries.h"
#include "gui/gizmo_cli.h"
#include "gui/i18n.h"
#include "gui/screenshot.h"
#include "gui/session_executor.h"
#include "gui/timeline_cli.h"
#include "gui/viewport.h"
#include "gui/viewport_cli.h"
#include "gui/shell.h"
#include "gui/timeline_panel.h"
#include "gui/usage_text.h"
#include "registration/registration.h"
#include "report/digest.h"
#include "physics/physics_profile.h"

#include "gui/main_internal.h"

using namespace mmdm::gui::main_detail;

namespace mmdm {
namespace gui {
namespace main_detail {
void printUsage() { std::fputs(mmdm::gui::usage_text().c_str(), stdout); }
}
}
}

namespace {

struct HelpRequest {
    bool asked = false;
    bool for_entry = false;
    std::string entry;
    int exit_code = 0;
    std::string message;
};

HelpRequest refuse_help_argument(HelpRequest request, const std::string &argument) {
    request.exit_code = mmdm::exit_code_refused();
    request.message = "[FAIL] unexpected argument after --help: " + argument +
                      " (--help takes at most one entry name; an extra argument would be silently "
                      "ignored, so it is rejected)";
    return request;
}

HelpRequest parse_help_request(const std::vector<std::string> &args) {
    HelpRequest request;
    std::size_t asked_at = args.size();
    for (std::size_t i = 0; i < args.size(); ++i) {
        if (args[i] == "--help" || args[i] == "-h") {
            asked_at = i;
            break;
        }
    }
    if (asked_at == args.size())
        return request;
    request.asked = true;

    for (std::size_t i = asked_at + 1; i < args.size(); ++i) {
        const std::string &arg = args[i];
        if (arg == "--")
            break;
        if (!request.for_entry && mmdm::gui::find_entry(arg) != nullptr) {
            request.for_entry = true;
            request.entry = arg;
            continue;
        }
        return refuse_help_argument(request, arg);
    }
    return request;
}
}

int main(int argc, char **argv) {
    mmdm::install_the_operators_or_stop();
    const std::vector<std::string> args(argv + 1, argv + argc);

    if (!args.empty()) {
        if (const mmdm::gui::Entry *entry = mmdm::gui::find_entry(args.front())) {
            return run_gui_entry(*entry, args, argc, argv);
        }
        if (args.front()[0] != '-') {
            std::fprintf(stderr,
                         "[FAIL] mmdm_gui: no entry named '%s' (an entry takes --key value parameters; "
                         "'mmdm_gui --help' lists them)\n",
                         args.front().c_str());
            std::fflush(stderr);
            return mmdm::exit_code_refused();
        }
    }

    if (!args.empty() && args.front() == "--api-json") {
        if (args.size() != 1) {
            std::fprintf(stderr, "[FAIL] --api-json takes no arguments\n");
            std::fflush(stderr);
            return mmdm::exit_code_refused();
        }
        const std::string text = mmdm::api_json_text();
        std::fwrite(text.data(), 1, text.size(), stdout);
        std::fflush(stdout);
        return mmdm::exit_code_judged(true);
    }

    const HelpRequest help = parse_help_request(args);
    if (!help.message.empty()) {
        std::fprintf(stderr, "%s\n", help.message.c_str());
        std::fflush(stderr);
        return help.exit_code;
    }
    if (help.asked) {
        if (help.for_entry) {
            std::fputs(render_entry_help(*mmdm::gui::find_entry(help.entry)).c_str(), stdout);
        } else {
            printUsage();
        }
        std::fflush(stdout);
        return mmdm::exit_code_judged(true);
    }

    // 不接走的话 vector 上 front() 是未定义行为（实测：双击 exe 直接崩在读 front() 上）。

    if (args.empty())
        return runWindow(argc, argv, mmdm::gui::ControlPortRequest{});

    const mmdm::gui::EntryLegacyFlag *legacy = nullptr;
    if (const mmdm::gui::Entry *spelled = mmdm::gui::find_legacy_flag(args.front(), &legacy)) {
        std::vector<std::string> translated;
        translated.push_back(spelled->name);
        std::size_t start = 1;
        if (!legacy->parameter.empty()) {
            translated.push_back("--" + legacy->parameter);
            if (start < args.size())
                translated.push_back(args[start++]);
        }
        for (std::size_t i = start; i < args.size(); ++i) {
            const mmdm::gui::EntryLegacyFlag *again = nullptr;
            if (mmdm::gui::find_legacy_flag(args[i], &again) == spelled) {
                if (again->parameter.empty())
                    continue;
                translated.push_back("--" + again->parameter);
                if (i + 1 < args.size())
                    translated.push_back(args[++i]);
                continue;
            }
            translated.push_back(args[i]);
        }
        return run_gui_entry(*spelled, translated, argc, argv);
    }

    if (args.front() == "--python") {
        if (args.size() < 2) {
            std::fprintf(stderr, "[FAIL] --python needs a script path\n");
            printUsage();
            return mmdm::exit_code_refused();
        }
        std::vector<std::string> script_args;
        for (std::size_t j = 2; j < args.size(); ++j) {
            if (args[j] == "--")
                continue;
            script_args.push_back(args[j]);
        }
        return runPythonScript(args[1], script_args);
    }

    for (const std::string &arg : args) {
        if (arg == "--port" || arg == "--no-port" || arg.compare(0, 7, "--port=") == 0) {
            const mmdm::gui::ControlPortRequestParse parsed = mmdm::gui::parse_control_port_request(args);
            if (parsed.refused) {
                std::fprintf(stderr, "%s\n", parsed.message.c_str());
                std::fflush(stderr);
                return parsed.exit_code;
            }
            return runWindow(argc, argv, parsed.request);
        }
    }

    if (!args.front().empty() && args.front()[0] == '-') {
        std::fprintf(stderr,
                     "[FAIL] mmdm_gui: no flag named '%s' that this front end takes\n"
                     "       ('mmdm_gui --help' lists the entries and the flags)\n",
                     args.front().c_str());
        printUsage();
        return mmdm::exit_code_refused();
    }

    return runWindow(argc, argv, mmdm::gui::ControlPortRequest{});
}
