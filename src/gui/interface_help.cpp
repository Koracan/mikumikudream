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

//   The pages this window shows, by the name an answer's cell carries: the reading, the refusal that lists them and the
//   page a face puts up are this one table.
struct HelpPage {
    const char *name;
    std::string (*text)();
};

const HelpPage kTheHelpPages[] = {
    {"about", &help_about_text},
    {"usage", &help_usage_text},
};

//   The two help pages land the same way: the text this window shows and the panel it stands in are one write, so the
//   call hands back the view the write door builds and the publish that follows opens the panel it names.
operators::AnswerWith<session::View> a_help_page(operators::AnswerWith<session::View> answer, MainWindow &window,
                                                 OperatorData data, const std::string &kind, const std::string &text) {
    answer.view() = window.show_help(text);
    write_help_data(data, kind, text);
    return answer;
}

}

bool a_help_page_text(const std::string &page, std::string *text) {
    if (text == nullptr)
        return false;
    for (const HelpPage &one : kTheHelpPages) {
        if (page != one.name)
            continue;
        *text = one.text();
        return true;
    }
    return false;
}

std::string help_page_names_text(const std::string &separator) {
    TextBuilder names;
    for (const HelpPage &one : kTheHelpPages) {
        if (names.value().size() != 0)
            names.literal(separator);
        names.literal(one.name);
    }
    return names.take();
}

void register_help_calls() {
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
