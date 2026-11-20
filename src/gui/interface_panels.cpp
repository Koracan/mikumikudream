#include "gui/interface_panels.h"

#include "gui/interface_support.h"
#include "gui/language.h"
#include "gui/window.h"

#include "io/json_writer.h"
#include "operators/operator.h"
#include "operators/values.h"

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

std::string panel_switches_text(const session::AppViewFlags &panels) {
    std::string cells;
    for (const session::AppPanel panel : session::app_panels()) {
        const bool *cell = session::panel_cell(&panels, panel);
        cells += (cells.empty() ? "" : ",") + json::quote(session::app_panel_name(panel)) + ":" +
                 (cell != nullptr && *cell ? "true" : "false");
    }
    return "{" + cells + "}";
}

const std::vector<operators::DataField> &panel_cell_declaration() {
    static const std::vector<operators::DataField> cells{
        {"viewport", operators::DataType::Boolean},  {"timeline", operators::DataType::Boolean},
        {"structure", operators::DataType::Boolean}, {"properties", operators::DataType::Boolean},
        {"console", operators::DataType::Boolean},   {"help", operators::DataType::Boolean}};
    return cells;
}

namespace {

using operators::add_operator;
using operators::Answer;
using operators::AnswerData;
using operators::DataType;
using operators::Params;

}

//   Four readings and one mover. The readings answer the view's own cells, so a script parses them instead of reading
//   prose; the mover takes pixels from one pane of this window and gives them to the sheet's neighbour, which is a fact
//   of the window and not of the session.
void register_the_panel_calls() {
    add_operator(a_call_with_data(
        "display_switches",
        "the display switches this viewport is drawn with: the handles, the grid, the axes and the bone overlay", {},
        AnswerData{"the four switches the picture this viewport draws is made of",
                   {{"gizmo", DataType::Boolean},
                    {"grid", DataType::Boolean},
                    {"axes", DataType::Boolean},
                    {"overlay", DataType::Boolean}}},
        [](const Params &, const EditData &, const session::View &view, const session::EditStack &) {
            const cpu_render::DisplayOptions &display = view.display();
            Answer answer;
            answer.reading.shape = operators::AnswerShape::Switches;
            answer.reading.text = std::string("{\"gizmo\":") + (display.gizmo ? "true" : "false") +
                                  ",\"grid\":" + (display.grid ? "true" : "false") +
                                  ",\"axes\":" + (display.axes ? "true" : "false") +
                                  ",\"overlay\":" + (view.overlay() ? "true" : "false") + "}";
            return answer;
        }));

    add_operator(
        a_call_with_data("panel_switches", "which of the panels this window shows", {},
                         AnswerData{"one true-or-false cell per panel this window can show", panel_cell_declaration()},
                         [](const Params &, const EditData &, const session::View &view, const session::EditStack &) {
                             Answer answer;
                             answer.reading.shape = operators::AnswerShape::Switches;
                             answer.reading.text = panel_switches_text(view.panels());
                             return answer;
                         }));

    add_operator(a_call_with_data(
        "playback", "how the playback stands: whether it runs, the frame it stands on and the speed it runs at", {},
        AnswerData{"whether the playback runs and which frame it stands on",
                   {{"playing", DataType::Boolean}, {"frame", DataType::Integer}}},
        [](const Params &, const EditData &edit, const session::View &view, const session::EditStack &) {
            Answer answer;
            answer.reading.shape = operators::AnswerShape::Switches;
            answer.reading.text = std::string("{\"playing\":") + (view.playing() ? "true" : "false") +
                                  ",\"frame\":" + an_integer(operators::display_frame(edit, view)) + "}";
            return answer;
        }));

    //   The language is one cell of the projection, so this call moves that cell and publishes: every panel reads the
    //   catalog again off the same publish, and the menu titles in the answer are read off the same catalog.
    add_operator(a_visible_call_with_data(
        "set_language",
        {
            {"language", true, "which language to put this window into (the values cell lists the ones this build has)",
             "en,zh", operators::ParamType::Text},
        },
        "put this window into one language and answer the one it speaks now: every menu row, panel title and status"
        " line is re-read from the catalog in it",
        AnswerData{"the language this window speaks now and the menu titles it carries",
                   {{"language", DataType::Text}, {"menus", DataType::Text}}},
        [](const Params &params, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("set_language", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            const std::string code = operators::param_text(params, "language");
            Language chosen = Language::English;
            if (!a_language_is_named(code, &chosen)) {
                std::string names;
                for (const std::string &one : supported_languages())
                    names += (names.empty() ? "" : ", ") + one;
                answer.refuse("set_language: refusing: '" + code + "' is not a language this build has (" + names +
                              "); nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            choose_the_language(chosen);
            window->retranslate();
            answer.reading.text = std::string("{\"language\":") + a_quoted(language_code(language())) +
                                  ",\"menus\":" + a_quoted(window->menu_title_lines()) + "}";
            return answer;
        }));

    add_operator(a_call_with_data(
        "divider", "set how many pixels one panel of this window gets",
        {
            {"panel", true, "which panel gets the pixels (the values cell lists the ones a divider divides)",
             "viewport,timeline,structure,properties,console", operators::ParamType::Text},
            {"pixels", true,
             "how many pixels that panel gets: a whole number inside what it can take (the answer"
             " reports the range it used)",
             "", operators::ParamType::Integer},
        },
        AnswerData{"which panel this call moved, where it stood, where it stands and the range it can"
                   " take",
                   {{"panel", DataType::Text},
                    {"before", DataType::Integer},
                    {"after", DataType::Integer},
                    {"minimum", DataType::Integer},
                    {"maximum", DataType::Integer}}},
        [](const Params &params, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("divider", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            const std::string name = operators::param_text(params, "panel");
            session::AppPanel panel = session::AppPanel::Viewport;
            if (!session::app_panel_from_name(name, &panel)) {
                answer.refuse("divider: refusing: '" + name + "' is not a panel (" +
                              session::app_panel_names_text(", ") + "); nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            if (panel == session::AppPanel::Help) {
                answer.refuse("divider: refusing: the help panel is a dock of its own and no divider"
                              " of this window divides it; nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            int pixels = 0;
            const std::string bad = operators::param_integer(params, "divider", "pixels", &pixels);
            if (!bad.empty()) {
                answer.refuse(bad + "; nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            const MainWindow::PaneExtent extent = window->pane_extent(panel);
            const int before = window->pane_pixels(panel);
            if (!window->put_the_pane_at(panel, pixels)) {
                answer.refuse("divider: refusing: " + std::to_string(pixels) +
                              " pixels is outside what"
                              " the panel '" +
                              name + "' can take right now (" + std::to_string(extent.minimum) + ".." +
                              std::to_string(extent.maximum) + "; it holds " + std::to_string(before) +
                              "); nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            answer.reading.text = std::string("{\"panel\":") + a_quoted(name) + ",\"before\":" + an_integer(before) +
                                  ",\"after\":" + an_integer(window->pane_pixels(panel)) +
                                  ",\"minimum\":" + an_integer(extent.minimum) +
                                  ",\"maximum\":" + an_integer(extent.maximum) + "}";
            return answer;
        }));
}

}
}
