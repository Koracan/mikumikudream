#include "gui_next/interface_support.h"

#include "gui_next/window.h"

#include "operators/answer.h"
#include "operators/operator.h"
#include "session/view_write.h"

#include <QtCore/QFileInfo>
#include <QtCore/QString>
#include <QtGui/QGuiApplication>
#include <QtGui/QImage>
#include <QtQuick/QQuickWindow>

#include <cstdio>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

using operators::add_operator;
using operators::Answer;
using operators::AnswerData;
using operators::DataType;
using operators::Params;

//   The six panel cells as one object: the reading of the switches, and the two sides of a close, spell them the same
//   way, and the declaration below is the same list once.
std::string the_panel_switches_text(const session::AppViewFlags &panels) {
    std::string cells;
    for (const session::AppPanel panel : session::the_app_panels()) {
        const bool *cell = session::the_panel_cell(&panels, panel);
        cells += (cells.empty() ? "" : ",") + std::string("\"") + session::app_panel_name(panel) +
                 "\":" + (cell != nullptr && *cell ? "true" : "false");
    }
    return "{" + cells + "}";
}

const std::vector<operators::DataField> &the_panel_cell_declaration() {
    static const std::vector<operators::DataField> cells{
        {"viewport", DataType::Boolean},   {"timeline", DataType::Boolean}, {"structure", DataType::Boolean},
        {"properties", DataType::Boolean}, {"console", DataType::Boolean},  {"help", DataType::Boolean}};
    return cells;
}

}

//   The three calls this window owes its own scene: the shot of it, the end of it, and one panel's close button pressed
//   by a script. The rest of this surface (the window reading, the widgets roster, the keyboard, the menu rows) arrives
//   with the ticket that answers for it; these three are here because a walk of this window cannot take a picture of
//   itself, end itself, or prove where a close lands without them.
void register_the_window_calls() {
    add_operator(a_visible_call_with_data(
        "screenshot",
        {
            {"path", true, "where to write the PNG of the whole window", "", operators::ParamType::Text},
        },
        "grab the whole window and write it as a PNG: the answer names the size, the colours and the byte count of"
        " what it wrote",
        AnswerData{"the PNG this call wrote and how big it is",
                   {{"path", DataType::Text},
                    {"width", DataType::Integer},
                    {"height", DataType::Integer},
                    {"bytes", DataType::Integer}}},
        [](const Params &params, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = the_window_or_nothing("screenshot", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            const std::string path = operators::param_text(params, "path");
            if (path.empty()) {
                answer.refuse("screenshot: refusing: the path is empty; nothing was written");
                answer.reading.text = answer.refusal;
                return answer;
            }
            QQuickWindow *the_window = window->the_window();
            if (the_window == nullptr) {
                answer.refuse("screenshot: refusing: this run has no window on a display; nothing was written");
                answer.reading.text = answer.refusal;
                return answer;
            }
            //   The scene draws into its own render target, so the grab is asked of the window itself: what comes back
            //   is the whole window at the device pixels this display gives it, the picture and the controls together.
            const QImage shot = the_window->grabWindow();
            if (shot.isNull() || !shot.save(QString::fromStdString(path), "PNG")) {
                answer.refuse("screenshot: refusing: '" + path + "' cannot be written as a PNG; nothing was written");
                answer.reading.text = answer.refusal;
                return answer;
            }
            const QFileInfo written(QString::fromStdString(path));
            answer.reading.text =
                std::string("{\"path\":") + a_quoted(path) + ",\"width\":" + an_integer(shot.width()) +
                ",\"height\":" + an_integer(shot.height()) + ",\"bytes\":" + an_integer(written.size()) + "}";
            return answer;
        }));

    add_operator(a_call_with_data(
        "close_window", "ask the person whether to close this window, and close it when they say yes", {},
        AnswerData{"whether this window is closed now", {{"closed", DataType::Boolean}}},
        [](const Params &, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = the_window_or_nothing("close_window", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            QQuickWindow *the_window = window->the_window();
            if (the_window == nullptr) {
                answer.refuse("close_window: refusing: this run has no window on a display; nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            the_window->close();
            answer.reading.text = std::string("{\"closed\":") + (the_window->isVisible() ? "false" : "true") + "}";
            return answer;
        }));

    add_operator(a_call_with_data(
        "dock_close",
        "close one panel the way its close button does, and answer the panel cells on both sides of the request",
        {
            {"dock", true,
             "which panel to close by its close button (one name per panel: the structure view, the properties, the"
             " help text and the console)",
             MainWindow::the_dock_names_text(","), operators::ParamType::Text},
        },
        AnswerData{"which panel was asked to close, how, whether it was up, how many closes it has taken, and the panel"
                   " cells on both sides of the request",
                   {{"dock", DataType::Text},
                    {"panel", DataType::Text},
                    {"how", DataType::Text},
                    {"was_visible", DataType::Boolean},
                    {"closes_before", DataType::Integer},
                    {"closes_after", DataType::Integer},
                    {"visible", DataType::Boolean},
                    {"before", DataType::Object, false, the_panel_cell_declaration()},
                    {"after", DataType::Object, false, the_panel_cell_declaration()}}},
        [](const Params &params, const EditData &, const session::View &view, const session::EditStack &) {
            Answer answer;
            MainWindow *window = the_window_or_nothing("dock_close", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            const std::string name = operators::param_text(params, "dock");
            if (name != "structure" && name != "properties" && name != "help" && name != "console") {
                answer.refuse("dock_close: refusing: this window carries no panel named '" + name + "' (" +
                              MainWindow::the_dock_names_text(", ") + "); nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            const session::AppPanel cell = window->the_cell_of_a_dock(name);
            const bool was_visible = window->the_pane_is_shown(cell);
            const long long closes_before = window->the_closes_of(cell);
            //   The request is the button's own path: the panel's cell is written by the View menu row this window
            //   triggers, so a request made inside a call waits for that call's scope to close.
            window->close_the_panel(QString::fromStdString(name));
            const long long closes_after = window->the_closes_of(cell);
            answer.reading.text =
                std::string("{\"dock\":") + a_quoted(name) + ",\"panel\":" + a_quoted(session::app_panel_name(cell)) +
                ",\"how\":\"button\",\"was_visible\":" + (was_visible ? "true" : "false") +
                ",\"closes_before\":" + an_integer(closes_before) + ",\"closes_after\":" + an_integer(closes_after) +
                ",\"visible\":" + (window->the_pane_is_shown(cell) ? "true" : "false") +
                ",\"before\":" + the_panel_switches_text(view.panels()) +
                ",\"after\":" + the_panel_switches_text(window->the_session().view().panels()) + "}";
            return answer;
        }));
}

}
}
