#include "gui_next/interface_help.h"

#include "gui_next/interface_support.h"
#include "gui_next/window.h"

#include "io/json_writer.h"
#include "operators/operator.h"

#include <QtCore/QString>
#include <QtCore/qglobal.h>
#include <QtGui/QGuiApplication>

#include <string>

namespace mmdm {
namespace gui {
namespace {

using operators::add_operator;
using operators::Answer;
using operators::AnswerData;
using operators::AnswerWith;
using operators::DataType;
using operators::Params;

//   What this build is: the versions it was built with and the front end that holds this window.
std::string the_help_about_text() {
    std::string text = "MikuMikuDream mmdm_gui\n";
    text += std::string("  Qt: build ") + QT_VERSION_STR + " / runtime " + qVersion() + "\n";
    text += "  platform: " + QGuiApplication::platformName().toStdString() + "\n";
    text += "  this front end: the interface layer; it holds the three values and asks the operator door"
            " for every write\n";
    return text;
}

//   The lines this front end takes on the command line, as the help panel shows them.
std::string the_help_usage_text() {
    std::string text = "mmdm_gui (MikuMikuDream) - the interface layer\n\n";
    text += "  python <script.py> [-- args...]  one Python file on this window's session\n";
    text += "  --api-json     the operator table, the exit codes and the schema string, as JSON\n";
    text += "  --self-test    one plain window, measured\n";
    text += "  --smoke-test   the whole window tree, every key widget checked by name\n";
    text += "  --version      this program's version\n";
    text += "  --help         this text\n\n";
    text += "A call of the interface layer is answered by the same door the readings come from: pass its name and its"
            " parameters, and the answer says what it read or what it wrote.\n";
    return text;
}

//   The two help pages land the same way: the text this window shows and the panel it stands in are one write, so the
//   call hands back the view the write door builds and the publish that follows opens the panel it names.
operators::AnswerWith<session::View> a_help_page(operators::AnswerWith<session::View> answer, MainWindow &window,
                                                 const std::string &kind, const std::string &text) {
    answer.reading.shape = operators::AnswerShape::Text;
    answer.view() = window.show_the_help(text);
    answer.reading.text = std::string("{\"help\":") + json::quote(kind) +
                          ",\"bytes\":" + an_integer(static_cast<long long>(text.size())) +
                          ",\"payload\":" + a_quoted(text) + "}";
    return answer;
}

}

void register_the_help_calls() {
    add_operator(a_call_with_data(
        "console", "run one line of Python in the console panel on this window's session and answer what it printed",
        {
            {"code", true, "the Python to run, unchanged (the console panel keeps the namespace)", "",
             operators::ParamType::Text},
        },
        AnswerData{"",
                   {},
                   "the object the printed line produced: its own text is what this call carries, so no key"
                   " of it is this layer's to declare"},
        [](const Params &params, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = the_window_or_nothing("console", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            answer.reading.text = window->run_the_console_line(operators::param_text(params, "code"));
            return answer;
        }));

    add_operator(a_call_with_data(
        "help_about", "what this build is: the versions it was built with and the front end this window is", {},
        AnswerData{"what this build is, as the text this window showed",
                   {{"help", DataType::Text}, {"bytes", DataType::Integer}, {"payload", DataType::Text}}},
        [](const Params &, const EditData &, const session::View &view, const session::EditStack &) {
            AnswerWith<session::View> answer = a_view_write(view, std::string());
            MainWindow *window = the_window_or_nothing("help_about", answer);
            if (window == nullptr)
                return answer;
            return a_help_page(answer, *window, "about", the_help_about_text());
        }));

    add_operator(a_call_with_data(
        "help_usage", "the lines this front end takes on the command line", {},
        AnswerData{"the command line this front end takes, as the text this window showed",
                   {{"help", DataType::Text}, {"bytes", DataType::Integer}, {"payload", DataType::Text}}},
        [](const Params &, const EditData &, const session::View &view, const session::EditStack &) {
            AnswerWith<session::View> answer = a_view_write(view, std::string());
            MainWindow *window = the_window_or_nothing("help_usage", answer);
            if (window == nullptr)
                return answer;
            return a_help_page(answer, *window, "usage", the_help_usage_text());
        }));
}

}
}
