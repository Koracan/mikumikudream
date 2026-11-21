#include "gui/interface_dialogs.h"

#include "gui/file_dialogs.h"
#include "gui/interface_support.h"
#include "gui/language.h"
#include "gui/window.h"

#include "operators/operator.h"

#include <QtCore/QEventLoop>
#include <QtGui/QGuiApplication>

#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {

ChoiceDialog::ChoiceDialog(QObject *parent) : QObject(parent) {}

QStringList ChoiceDialog::options_q() const {
    QStringList out;
    for (const std::string &one : options_)
        out << QString::fromStdString(one);
    return out;
}

std::string ChoiceDialog::ask(const std::string &question, const std::vector<std::string> &options) {
    question_ = question;
    options_ = options;
    chosen_ = -1;
    up_ = true;
    emit changed();
    //   The answer arrives as a click of the scene's dialog, so the wait is the one nested loop a modal question is:
    //   the window keeps drawing, and the call that asked comes back with the answer.
    QEventLoop loop;
    const QMetaObject::Connection done = QObject::connect(this, &ChoiceDialog::answered, &loop, &QEventLoop::quit);
    loop.exec();
    QObject::disconnect(done);
    up_ = false;
    emit changed();
    if (chosen_ < 0 || static_cast<std::size_t>(chosen_) >= options_.size())
        return std::string();
    return options_[static_cast<std::size_t>(chosen_)];
}

void ChoiceDialog::choose(int index) {
    if (!up_)
        return;
    chosen_ = index;
    emit answered();
}

void ChoiceDialog::dismiss() {
    if (!up_)
        return;
    chosen_ = -1;
    emit answered();
}

NumberDialog::NumberDialog(QObject *parent) : QObject(parent) {}

QString NumberDialog::accept_label() const { return mmdm::gui::tr("dialog.number_accept"); }

QString NumberDialog::dismiss_label() const { return mmdm::gui::tr("dialog.number_dismiss"); }

std::string NumberDialog::ask(const std::string &question, const std::string &value) {
    question_ = question;
    value_ = value;
    answer_.clear();
    up_ = true;
    emit changed();
    QEventLoop loop;
    const QMetaObject::Connection done = QObject::connect(this, &NumberDialog::answered, &loop, &QEventLoop::quit);
    loop.exec();
    QObject::disconnect(done);
    up_ = false;
    emit changed();
    return answer_;
}

void NumberDialog::accept(const QString &text) {
    if (!up_)
        return;
    answer_ = text.trimmed().toStdString();
    emit answered();
}

void NumberDialog::dismiss() {
    if (!up_)
        return;
    answer_.clear();
    emit answered();
}

namespace {

using operators::add_operator;
using operators::Answer;
using operators::OperatorData;
using operators::Params;

//   What a question and its answer are: the question put to the person, and the answer they chose.
void write_choice_data(OperatorData data, const std::string &question, const std::string &answer) {
    data.key("question").text(question);
    data.key("answer").text(answer);
}

//   What a path dialog was asked for and the path it came back with: an empty path is the person cancelling, written as
//   the empty string it is.
void write_path_data(OperatorData data, const std::string &kind, const std::string &path) {
    data.key("kind").text(kind);
    data.key("path").text(path);
}

//   The answers a comma-separated list names, in the order it names them: an empty piece names no answer at all.
std::vector<std::string> answers_in(std::string_view declared) {
    std::vector<std::string> options;
    std::size_t start = 0;
    while (start <= declared.size()) {
        const std::size_t comma = declared.find(',', start);
        const std::string one{declared.substr(start, comma == std::string::npos ? std::string::npos : comma - start)};
        if (!one.empty())
            options.push_back(one);
        if (comma == std::string::npos)
            break;
        start = comma + 1;
    }
    return options;
}

const char *const kNoDisplay =
    "this run has no display to put a dialog on (the platform is offscreen), so there is nobody to ask; nothing was"
    " done";

}

void register_dialog_calls() {
    operators::Operator choice = a_call(
        "ask_choice",
        "put a question to the person with the answers it takes and answer the one they chose: its data names the"
        " question it put and the answer it came back with (an empty answer is the person dismissing the question,"
        " which is an answer and not a refusal)",
        {
            {"question", true, "the question to put to the person", "", operators::ParamType::Text},
            {"options", true,
             "the answers this question takes, separated by commas (an empty list names no answer at"
             " all, and a question with no answer is refused)",
             "", operators::ParamType::Text},
        },
        [](const Params &params, OperatorData data, const EditData &, const session::View &,
           const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("ask_choice", answer);
            if (window == nullptr)
                return answer;
            const std::string question{operators::param_text(params, "question")};
            const std::vector<std::string> options = answers_in(operators::param_text(params, "options"));
            if (question.empty() || options.empty()) {
                answer.refuse("ask_choice: refusing: "
                              "a question with no answer of its own is refused; nothing was asked");
                return answer;
            }
            if (QGuiApplication::platformName() == QString::fromUtf8("offscreen")) {
                answer.refuse(std::string("ask_choice: refusing: ") + kNoDisplay);
                return answer;
            }
            ChoiceDialog *dialog = window->choice_dialog();
            if (dialog == nullptr || window->widget_named("mmdm_choice_dialog") == nullptr) {
                answer.refuse("ask_choice: refusing: this window's scene carries no question dialog, so nobody could be"
                              " asked; nothing was done");
                return answer;
            }
            window->note_a_dialog_opened(true);
            const std::string chosen = dialog->ask(question, options);
            window->note_a_dialog_opened(false);
            write_choice_data(data, question, chosen);
            return answer;
        });
    choice.declares_data = [](io::DataSink &sink) {
        write_choice_data(OperatorData(sink), std::string(), std::string());
    };
    add_operator(choice);

    operators::Operator path_asked = a_call(
        "ask_path",
        "ask the person for one path through the file dialog this build puts on the display, and answer the path they"
        " picked: its data names the kind of dialog it put and the path it came back with (an empty path when they"
        " cancelled, which is an answer and not a refusal: nothing was done)",
        {
            {"kind", true,
             "which kind of file dialog to ask for (this build declares the kinds listed here; the table of them also"
             " holds the filter each one starts on)",
             file_dialog_names(","), operators::ParamType::Text},
        },
        [](const Params &params, OperatorData data, const EditData &, const session::View &,
           const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("ask_path", answer);
            if (window == nullptr)
                return answer;
            const std::string kind{operators::param_text(params, "kind")};
            if (file_dialog_kind(kind) == nullptr) {
                answer.refuse("ask_path: refusing: '" + kind + "' is not a kind of file dialog this build declares (" +
                              file_dialog_names(", ") + "); nothing was done");
                return answer;
            }
            std::string why;
            const std::string path = window->path_asked_for(kind, &why);
            if (!why.empty()) {
                answer.refuse("ask_path: refusing: " + why);
                return answer;
            }
            write_path_data(data, kind, path);
            return answer;
        });
    path_asked.declares_data = [](io::DataSink &sink) {
        write_path_data(OperatorData(sink), std::string(), std::string());
    };
    add_operator(path_asked);
}

}
}
