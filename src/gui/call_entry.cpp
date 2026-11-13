#include "gui/call_entry.h"

#include "gui/operator_table.h"
#include "gui/platform.h"
#include "gui/window.h"

#include "operators_next/answer.h"
#include "operators_next/door.h"
#include "operators_next/operator.h"
#include "operators_next/registry.h"

#include <QtWidgets/QApplication>

#include <cstdio>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

int the_one_call(int argc, char **argv, const std::string &name, const std::vector<std::string> &pairs) {
    start_on_the_offscreen_platform_unless_one_was_named();
    if (const std::string refusal = the_platform_refusal(); !refusal.empty()) {
        std::fprintf(stderr, "%s\n", refusal.c_str());
        std::fflush(stderr);
        return operators::kRefused;
    }
    if (operators::Registry::instance().find(name) == nullptr) {
        std::fprintf(stderr, "[FAIL] there is no operator '%s' in this front end's table; nothing was done\n",
                     name.c_str());
        std::fflush(stderr);
        return operators::kNoSuchName;
    }
    operators::Params params;
    for (const std::string &pair : pairs) {
        const std::size_t equals = pair.find('=');
        if (equals == std::string::npos) {
            std::fprintf(stderr, "[FAIL] '%s' is not name=value; nothing was done\n", pair.c_str());
            std::fflush(stderr);
            return operators::kRefused;
        }
        params[pair.substr(0, equals)] = pair.substr(equals + 1);
    }
    QApplication app(argc, argv);
    //   One window, because a call of this layer reads one: the front end that answers a call is a window.
    MainWindow window;
    window.show();
    app.processEvents();

    operators::OperatorResult answer;
    const operators::CallStatus status = window.call(name, params, answer);
    const std::string verdict = operators::call_status_text(status, answer.ok);
    std::printf("[%s] %s status=%s ok=%s refused=%s\n", answer.ok ? "OK" : "FAIL", name.c_str(), verdict.c_str(),
                answer.ok ? "yes" : "no", answer.refused ? "yes" : "no");
    if (!answer.refusal.empty())
        std::printf("  refusal: %s\n", answer.refusal.c_str());
    if (!answer.reading.text.empty())
        std::printf("  text: %s\n", answer.reading.text.c_str());
    for (const std::string &line : answer.log)
        std::printf("  log: %s\n", line.c_str());
    std::fflush(stdout);
    if (status != operators::CallStatus::Ran)
        return operators::kRefused;
    return answer.ok ? operators::kJudgedYes : operators::kJudgedNo;
}

}
}
