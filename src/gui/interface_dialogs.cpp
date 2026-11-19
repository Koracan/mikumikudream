#include "gui/interface_dialogs.h"

#include "gui/file_dialogs.h"
#include "gui/interface_support.h"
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

namespace {

using operators::add_operator;
using operators::Answer;
using operators::AnswerData;
using operators::DataType;
using operators::Params;

//   The answers a comma-separated list names, in the order it names them: an empty piece names no answer at all.
std::vector<std::string> the_answers_in(const std::string &declared) {
    std::vector<std::string> options;
    std::size_t start = 0;
    while (start <= declared.size()) {
        const std::size_t comma = declared.find(',', start);
        const std::string one = declared.substr(start, comma == std::string::npos ? std::string::npos : comma - start);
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

void register_the_dialog_calls() {
    add_operator(a_call_with_data(
        "ask_choice", "put a question to the person with the answers it takes and answer the one they chose",
        {
            {"question", true, "the question to put to the person", "", operators::ParamType::Text},
            {"options", true,
             "the answers this question takes, separated by commas (an empty list names no answer at"
             " all, and a question with no answer is refused)",
             "", operators::ParamType::Text},
        },
        AnswerData{"the question this call put and the answer the person chose",
                   {{"question", DataType::Text}, {"answer", DataType::Text}}},
        [](const Params &params, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = the_window_or_nothing("ask_choice", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            const std::string question = operators::param_text(params, "question");
            const std::vector<std::string> options = the_answers_in(operators::param_text(params, "options"));
            if (question.empty() || options.empty()) {
                answer.refuse("ask_choice: refusing: "
                              "a question with no answer of its own is refused; nothing was asked");
                answer.reading.text = answer.refusal;
                return answer;
            }
            if (QGuiApplication::platformName() == QString::fromUtf8("offscreen")) {
                answer.refuse(std::string("ask_choice: refusing: ") + kNoDisplay);
                answer.reading.text = answer.refusal;
                return answer;
            }
            ChoiceDialog *dialog = window->choice_dialog();
            if (dialog == nullptr || window->the_widget_named("mmdm_choice_dialog") == nullptr) {
                answer.refuse("ask_choice: refusing: this window's scene carries no question dialog, so nobody could be"
                              " asked; nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            window->note_a_dialog_opened(true);
            const std::string chosen = dialog->ask(question, options);
            window->note_a_dialog_opened(false);
            answer.reading.text =
                std::string("{\"question\":") + a_quoted(question) + ",\"answer\":" + a_quoted(chosen) + "}";
            return answer;
        }));

    add_operator(a_call_with_data(
        "ask_path",
        "ask the person for one path through the file dialog this build puts on the display, and answer the path they"
        " picked (an empty path when they cancelled, which is an answer and not a refusal: nothing was done)",
        {
            {"kind", true,
             "which kind of file dialog to ask for (this build declares the kinds listed here; the table of them also"
             " holds the filter each one starts on)",
             the_file_dialog_names(","), operators::ParamType::Text},
        },
        AnswerData{"the kind of dialog this call put and the path the person picked",
                   {{"kind", DataType::Text}, {"path", DataType::Text}}},
        [](const Params &params, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = the_window_or_nothing("ask_path", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            const std::string kind = operators::param_text(params, "kind");
            if (the_file_dialog_kind(kind) == nullptr) {
                answer.refuse("ask_path: refusing: '" + kind + "' is not a kind of file dialog this build declares (" +
                              the_file_dialog_names(", ") + "); nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            std::string why;
            const std::string path = window->the_path_asked_for(kind, &why);
            if (!why.empty()) {
                answer.refuse("ask_path: refusing: " + why);
                answer.reading.text = answer.refusal;
                return answer;
            }
            answer.reading.text = std::string("{\"kind\":") + a_quoted(kind) + ",\"path\":" + a_quoted(path) + "}";
            return answer;
        }));
}

}
}
