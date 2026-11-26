#include "gui/interface_help.h"

#include "gui/interface_support.h"
#include "gui/window.h"

#include "core/text_builder.h"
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
using operators::AnswerWith;
using operators::OperatorData;
using operators::Params;

//   One help page as this window answered it: which page it was and the text it put in the panel, whose length is the
//   third value.
void write_help_data(OperatorData data, const std::string &kind, const std::string &text) {
    data.key("help").text(kind);
    data.key("bytes").integer(static_cast<long long>(text.size()));
    data.key("payload").text(text);
}

//   What a line of the console printed: the text the script's own object spelled, not a sentence of this layer's.
void write_console_data(OperatorData data, const std::string &output) { data.key("output").text(output); }

//   What this build is: the versions it was built with and the front end that holds this window.
std::string help_about_text() {
    return TextBuilder()
        .literal("MikuMikuDream mmdm_gui\n")
        .literal("  Qt: build ")
        .literal(QT_VERSION_STR)
        .literal(" / runtime ")
        .literal(qVersion())
        .literal("\n  platform: ")
        .literal(QGuiApplication::platformName().toStdString())
        .literal("\n  this front end: the interface layer; it holds the three values and asks the operator door"
                 " for every write\n")
        .take();
}

//   The lines this front end takes on the command line, as the help panel shows them.
std::string help_usage_text() {
    return TextBuilder()
        .literal("mmdm_gui (MikuMikuDream) - the interface layer\n\n")
        .literal("  python <script.py|-> [-- args...]  one Python script on this window's session ('-' reads it from"
                 " standard input)\n")
        .literal("  --api-json     the operator table, the exit codes and the schema string, as JSON\n")
        .literal("  --version      this program's version\n")
        .literal("  --help         this text\n\n")
        .literal("Everything else this window can do is a name in its operator table: read it with --api-json, and call"
                 " it from a script. A call is answered by the same door the readings come from, so the answer says"
                 " what it read or what it wrote.\n")
        .take();
}

//   The two help pages land the same way: the text this window shows and the panel it stands in are one write, so the
//   call hands back the view the write door builds and the publish that follows opens the panel it names.
operators::AnswerWith<session::View> a_help_page(operators::AnswerWith<session::View> answer, MainWindow &window,
                                                 OperatorData data, const std::string &kind, const std::string &text) {
    answer.view() = window.show_help(text);
    write_help_data(data, kind, text);
    return answer;
}

}

void register_help_calls() {
    operators::Operator console = a_call(
        "console",
        "run one line of Python in the console panel on this window's session and answer what it printed: its data"
        " carries the text that line spelled",
        {
            {"code", true, "the Python to run, unchanged (the console panel keeps the namespace)", "",
             operators::ParamType::Text},
        },
        [](const Params &params, OperatorData data, const EditData &, const session::View &,
           const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("console", answer);
            if (window == nullptr)
                return answer;
            write_console_data(data, window->run_console_line(std::string(operators::param_text(params, "code"))));
            return answer;
        });
    console.declares_data = [](io::DataSink &sink) { write_console_data(OperatorData(sink), std::string()); };
    add_operator(console);

    operators::Operator about = a_call(
        "help_about",
        "what this build is: the versions it was built with and the front end this window is. Its data names the page"
        " it showed, the text it put there and that text's length",
        {},
        [](const Params &, OperatorData data, const EditData &, const session::View &view, const session::EditStack &) {
            AnswerWith<session::View> answer = a_view_write(view, std::string());
            MainWindow *window = window_or_nothing("help_about", answer);
            if (window == nullptr)
                return answer;
            return a_help_page(answer, *window, data, "about", help_about_text());
        });
    about.declares_data = [](io::DataSink &sink) { write_help_data(OperatorData(sink), std::string(), std::string()); };
    add_operator(about);

    operators::Operator usage = a_call(
        "help_usage",
        "the lines this front end takes on the command line. Its data names the page it showed, the text it put there"
        " and that text's length",
        {},
        [](const Params &, OperatorData data, const EditData &, const session::View &view, const session::EditStack &) {
            AnswerWith<session::View> answer = a_view_write(view, std::string());
            MainWindow *window = window_or_nothing("help_usage", answer);
            if (window == nullptr)
                return answer;
            return a_help_page(answer, *window, data, "usage", help_usage_text());
        });
    usage.declares_data = [](io::DataSink &sink) { write_help_data(OperatorData(sink), std::string(), std::string()); };
    add_operator(usage);
}

}
}
