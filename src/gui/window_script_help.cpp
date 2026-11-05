#include "gui/main_internal.h"

#include "gui/shell.h"
#include "gui/usage_text.h"
#include "report/digest.h"

#include <QtCore/QString>
#include <QtGui/QGuiApplication>
#include <QtWidgets/QStatusBar>

#include <cstdio>
#include <string>

namespace mmdm {
namespace gui {
namespace main_detail {

void print_help_evidence(const mmdm::gui::MainWindow &window, std::size_t index,
                         const mmdm::session::AppOutcome &outcome) {
    if (outcome.help_payload.empty())
        return;
    const mmdm::gui::MainWindow::HelpDisplayReport report = window.help_display_report();
    const std::string payload = outcome.help_payload;
    const std::string payload_sha256 = mmdm::sha256_of_text(payload);
    const QString panel = window.help_panel_text();
    const std::string panel_text = panel.toStdString();
    const std::string panel_text_sha256 = mmdm::sha256_of_text(panel_text);
    QStatusBar *bar = window.findChild<QStatusBar *>(QString::fromUtf8("mmdm_statusbar"));
    const QString held = bar != nullptr ? bar->currentMessage() : QString();
    const std::string statusbar = held.toStdString();
    const std::string folded = mmdm::gui::one_line(payload);
    const bool statusbar_has_payload = !folded.empty() && statusbar.size() >= folded.size() &&
                                       statusbar.compare(statusbar.size() - folded.size(), folded.size(), folded) == 0;
    std::size_t lines = 0;
    for (const char ch : payload) {
        if (ch == '\n')
            ++lines;
    }
    const mmdm::gui::HelpDisplayDecision arm_headless = mmdm::gui::help_display_decision(true, true);
    const mmdm::gui::HelpDisplayDecision arm_hidden = mmdm::gui::help_display_decision(false, false);
    const mmdm::gui::HelpDisplayDecision arm_window = mmdm::gui::help_display_decision(false, true);
    std::printf("[HELP] window op %d kind=%s platform=%s headless=%d interactive=%d display=%s "
                "reason='%s' display_calls=%zu shown=%zu panel_found=%d panel_visible=%d "
                "payload_bytes=%zu payload_lines=%zu payload_sha256=%s panel_text_bytes=%zu "
                "panel_text_sha256=%s panel_text_matches_payload=%d statusbar_has_payload=%d "
                "truth_table=headless:%s,hidden:%s,window:%s\n",
                static_cast<int>(index), outcome.help_kind.c_str(), qPrintable(QGuiApplication::platformName()),
                report.headless ? 1 : 0, report.interactive ? 1 : 0, report.display.c_str(), report.reason.c_str(),
                report.display_calls, report.shown, report.panel_found ? 1 : 0, report.panel_visible ? 1 : 0,
                payload.size(), lines, payload_sha256.c_str(), panel_text.size(), panel_text_sha256.c_str(),
                panel_text == payload ? 1 : 0, statusbar_has_payload ? 1 : 0, arm_headless.name.c_str(),
                arm_hidden.name.c_str(), arm_window.name.c_str());
    std::printf("[HELP-PAYLOAD] window op %d kind=%s begin bytes=%zu lines=%zu sha256=%s\n", static_cast<int>(index),
                outcome.help_kind.c_str(), payload.size(), lines, payload_sha256.c_str());
    std::fputs(payload.c_str(), stdout);
    if (payload.empty() || payload.back() != '\n')
        std::fputc('\n', stdout);
    std::printf("[HELP-PAYLOAD] window op %d kind=%s end\n", static_cast<int>(index), outcome.help_kind.c_str());
}

}
}
}
