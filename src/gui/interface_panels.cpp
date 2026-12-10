#include "gui/interface_panels.h"

#include "gui/interface_support.h"
#include "gui/language.h"
#include "gui/window.h"

#include "core/text_builder.h"
#include "operators/operator.h"

#include <string>

namespace mmdm {
namespace gui {
namespace {

using operators::add_operator;
using operators::Answer;
using operators::OperatorData;
using operators::Params;

//   Whether a divider divides this panel: the help panel is a dock of its own, and dividing it is no divider's job.
bool a_divider_divides(session::AppPanel panel) { return panel != session::AppPanel::Help; }

//   The panels a divider divides, from the one table of panel names: adding a panel puts it here without anything else
//   being edited, unless it is a dock like the help one.
std::string divided_panel_names_text(const std::string &separator) {
    TextBuilder text;
    for (const session::AppPanel panel : session::app_panels()) {
        if (!a_divider_divides(panel))
            continue;
        if (text.value().size() != 0)
            text.literal(separator);
        text.literal(session::app_panel_name(panel));
    }
    return text.take();
}

//   The language this window speaks now and the menu titles it carries in it.
void write_language_data(OperatorData &data, const std::string &code, const std::string &menus) {
    data.key("language").text(code);
    data.key("menus").text(menus);
}

//   Which pane a divider moved, where it stood, where it stands, and the range it can take.
void write_divider_data(OperatorData &data, const std::string &panel, long long before, long long after,
                        long long minimum, long long maximum) {
    data.key("panel").text(panel);
    data.key("before").integer(before);
    data.key("after").integer(after);
    data.key("minimum").integer(minimum);
    data.key("maximum").integer(maximum);
}

}

//   Two calls of this window's own shell and one mover. The mover takes pixels from one pane of this window and gives
//   them to the sheet's neighbour, which is a fact of the window and not of the session.
void register_panel_calls() {
    //   The language is one cell of the projection, so this call moves that cell; the publish the closing scope brings
    //   makes every panel read the catalog again, and the menu titles in the answer are read off the same catalog.
    add_operator(a_visible_call_with_data(
        "set_language",
        {
            {"language", true, "which language to put this window into (the values cell lists the ones this build has)",
             supported_languages_text(","), operators::ParamType::Text},
        },
        "put this window into one language and answer the one it speaks now: every menu row, panel title and status"
        " line is re-read from the catalog in it",
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_language_data(data, std::string(), std::string());
        },
        [](const Params &params, OperatorData data, const EditData &, const session::View &,
           const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("set_language", answer);
            if (window == nullptr)
                return answer;
            const std::string code{operators::param_text(params, "language")};
            Language chosen = Language::English;
            if (!a_language_is_named(code, &chosen)) {
                answer.refuse(TextBuilder()
                                  .literal("set_language: refusing: '")
                                  .literal(code)
                                  .literal("' is not a language this build has (")
                                  .literal(supported_languages_text(", "))
                                  .literal("); nothing was done"));
                return answer;
            }
            choose_language(chosen);
            write_language_data(data, language_code(language()), menu_titles_text());
            return answer;
        }));

    add_operator(a_call_with_data(
        "divider", "set how many pixels one panel of this window gets",
        {
            {"panel", true, "which panel gets the pixels (the values cell lists the ones a divider divides)",
             divided_panel_names_text(","), operators::ParamType::Text},
            {"pixels", true,
             "how many pixels that panel gets: a whole number inside what it can take (the refusal names the range it"
             " used)",
             "", operators::ParamType::Integer},
        },
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_divider_data(data, std::string(), 0, 0, 0, 0);
        },
        [](const Params &params, OperatorData data, const EditData &, const session::View &,
           const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("divider", answer);
            if (window == nullptr)
                return answer;
            const std::string name{operators::param_text(params, "panel")};
            session::AppPanel panel = session::AppPanel::Viewport;
            if (!session::app_panel_from_name(name, &panel)) {
                answer.refuse(TextBuilder()
                                  .literal("divider: refusing: '")
                                  .literal(name)
                                  .literal("' is not a panel (")
                                  .literal(session::app_panel_names_text(", "))
                                  .literal("); nothing was done"));
                return answer;
            }
            if (!a_divider_divides(panel)) {
                answer.refuse("divider: refusing: the help panel is a dock of its own and no divider"
                              " of this window divides it; nothing was done");
                return answer;
            }
            const int pixels = static_cast<int>(operators::param_integer(params, "pixels"));
            const MainWindow::PaneExtent extent = window->pane_extent(panel);
            const int before = window->pane_pixels(panel);
            if (!window->put_pane_at(panel, pixels)) {
                answer.refuse(TextBuilder()
                                  .literal("divider: refusing: ")
                                  .integer(pixels)
                                  .literal(" pixels is outside what the panel '")
                                  .literal(name)
                                  .literal("' can take right now (")
                                  .integer(extent.minimum)
                                  .literal("..")
                                  .integer(extent.maximum)
                                  .literal("; it holds ")
                                  .integer(before)
                                  .literal("); nothing was done"));
                return answer;
            }
            write_divider_data(data, name, before, window->pane_pixels(panel), extent.minimum, extent.maximum);
            return answer;
        }));
}

}
}
