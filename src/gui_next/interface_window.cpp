#include "gui_next/interface_support.h"

#include "gui_next/action_table.h"
#include "gui_next/key_widgets.h"
#include "gui_next/language.h"
#include "gui_next/window.h"

#include "core/app_paths.h"
#include "io/json_writer.h"
#include "operators_next/registry.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QDir>
#include <QtCore/QFileInfo>
#include <QtCore/QString>
#include <QtCore/qglobal.h>
#include <QtGui/QGuiApplication>
#include <QtGui/QKeyEvent>
#include <QtWidgets/QAbstractButton>
#include <QtWidgets/QApplication>
#include <QtWidgets/QFileDialog>
#include <QtWidgets/QMainWindow>
#include <QtWidgets/QMessageBox>
#include <QtWidgets/QWidget>

#include <cstdio>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

using operators::add_operator;
using operators::Answer;
using operators::AnswerWith;
using operators::Params;

bool a_key_code_of(const std::string &name, int *out) {
    if (name.size() == 1) {
        const char c = name[0];
        if (c >= 'a' && c <= 'z') {
            *out = Qt::Key_A + (c - 'a');
            return true;
        }
        if (c >= 'A' && c <= 'Z') {
            *out = Qt::Key_A + (c - 'A');
            return true;
        }
        if (c >= '0' && c <= '9') {
            *out = Qt::Key_0 + (c - '0');
            return true;
        }
    }
    static const std::pair<const char *, int> kTheNamedKeys[] = {
        {"delete", Qt::Key_Delete}, {"backspace", Qt::Key_Backspace}, {"return", Qt::Key_Return},
        {"enter", Qt::Key_Enter},   {"escape", Qt::Key_Escape},       {"space", Qt::Key_Space},
        {"tab", Qt::Key_Tab},       {"left", Qt::Key_Left},           {"right", Qt::Key_Right},
        {"up", Qt::Key_Up},         {"down", Qt::Key_Down},           {"home", Qt::Key_Home},
        {"end", Qt::Key_End},       {"pageup", Qt::Key_PageUp},       {"pagedown", Qt::Key_PageDown},
    };
    for (const auto &one : kTheNamedKeys) {
        if (name == one.first) {
            *out = one.second;
            return true;
        }
    }
    return false;
}

std::string the_known_keys_text() {
    return "a single letter, a digit, or one of delete, backspace, return, enter, escape, space, tab, left, right, up,"
           " down, home, end, pageup, pagedown";
}

QString the_typed_text_of(int key, bool shift) {
    if (key >= Qt::Key_A && key <= Qt::Key_Z) {
        const char letter = static_cast<char>('a' + (key - Qt::Key_A));
        return QString(QChar(shift ? static_cast<char>(letter - 'a' + 'A') : letter));
    }
    if (key >= Qt::Key_0 && key <= Qt::Key_9)
        return QString(QChar(static_cast<char>('0' + (key - Qt::Key_0))));
    return QString();
}

std::string the_menu_table_text(MainWindow &window) {
    std::string out = "{";
    bool first = true;
    for (const MenuTitle &one : the_menus()) {
        out +=
            (first ? "" : ",") + a_quoted(one.object_name) + ":" + an_integer(window.rows_in_the_menu(one.object_name));
        first = false;
    }
    return out + "}";
}

std::string the_widget_roster(MainWindow &window) {
    std::string out = "[";
    for (const KeyWidget &key : the_key_widgets()) {
        QWidget *widget = window.the_widget_named(key.name);
        if (widget == nullptr)
            continue;
        if (out.size() > 1)
            out += ",";
        out += a_widget_cell(*widget);
    }
    return out + "]";
}

std::string the_capability_text(MainWindow &window) {
    std::string out = "[";
    bool first = true;
    for (const KeyWidget &key : the_key_widgets()) {
        QWidget *widget = window.the_widget_named(key.name);
        out += first ? "" : ",";
        first = false;
        out += std::string("{\"name\":") + a_quoted(key.name) + ",\"what\":" + a_quoted(key.what) +
               ",\"present\":" + (widget != nullptr ? "true" : "false") + "}";
    }
    out += "]";
    std::string languages;
    for (const std::string &one : supported_languages())
        languages += (languages.empty() ? "" : ",") + a_quoted(one);
    return std::string("{\"widgets\":") + out + ",\"languages\":[" + languages +
           "],\"operators\":" + an_integer(static_cast<long long>(operators::Registry::instance().names().size())) +
           ",\"calls\":[" +
           [] {
               std::string names;
               for (const std::string &one : operators::Registry::instance().names())
                   names += (names.empty() ? "" : ",") + a_quoted(one);
               return names;
           }() +
           "]}";
}

std::string the_help_about_text() {
    std::string text = "MikuMikuDream mmdm_gui_next\n";
    text += std::string("  Qt: build ") + QT_VERSION_STR + " / runtime " + qVersion() + "\n";
    text += "  platform: " + QGuiApplication::platformName().toStdString() + "\n";
    text += "  this front end: the interface layer's shadow tree; it holds the three values and asks the operator door"
            " for every write\n";
    return text;
}

std::string the_help_usage_text() {
    std::string text = "mmdm_gui_next (MikuMikuDream) - the interface layer's shadow front end\n\n";
    text += "  --api-json     the operator table, the exit codes and the schema string, as JSON\n";
    text += "  --self-test    one plain window, measured\n";
    text += "  --smoke-test   the whole window tree, every key widget checked by name\n";
    text += "  --version      this program's version\n";
    text += "  --help         this text\n\n";
    text += "A call of the interface layer is answered by the same door the readings come from: pass its name and its"
            " parameters, and the answer says what it read or what it wrote.\n";
    return text;
}

}

void register_the_window_calls() {

    //   The three readings this layer answered before the window existed: the display switches, the panel switches and
    //   the play switch. They read the view's own cells, so they are still three readings and not a second copy of it.
    add_operator(a_call("display_switches", {},
                        [](const Params &, const EditData &, const session::View &view, const session::EditStack &) {
                            const cpu_render::DisplayOptions &display = view.display();
                            Answer answer = a_reading(std::string("gizmo=") + (display.gizmo ? "on" : "off") +
                                                      " grid=" + (display.grid ? "on" : "off") +
                                                      " axes=" + (display.axes ? "on" : "off") +
                                                      " overlay=" + (view.overlay() ? "on" : "off"));
                            answer.reading.shape = operators::AnswerShape::Switches;
                            return answer;
                        }));

    add_operator(a_call("panel_switches", {},
                        [](const Params &, const EditData &, const session::View &view, const session::EditStack &) {
                            Answer answer = a_reading(session::the_view_flags_text(view.panels()));
                            answer.reading.shape = operators::AnswerShape::Switches;
                            return answer;
                        }));

    add_operator(a_call("playback", {},
                        [](const Params &, const EditData &, const session::View &view, const session::EditStack &) {
                            Answer answer = a_reading(std::string("playing=") + (view.playing() ? "on" : "off"));
                            answer.reading.shape = operators::AnswerShape::Switches;
                            return answer;
                        }));

    const char *const kNoDialog =
        "this run has no display to put a dialog on (the platform is offscreen), so there is nobody to ask; nothing was"
        " done";

    add_operator(a_visible_call(
        "window", {}, [](const Params &, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = the_window_or_nothing("window", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            answer.reading.text =
                std::string("{\"name\":") + a_quoted(window->objectName().toStdString()) +
                ",\"title\":" + a_quoted(window->windowTitle().toStdString()) +
                ",\"visible\":" + (window->isVisible() ? "true" : "false") +
                ",\"width\":" + an_integer(window->width()) + ",\"height\":" + an_integer(window->height()) +
                ",\"focus\":" + a_quoted(window->the_focus_name()) + ",\"menus\":" + the_menu_table_text(*window) +
                ",\"rows\":" + an_integer(static_cast<long long>(window->the_rows().size())) + "}";
            return answer;
        }));

    add_operator(
        a_call("widgets", {}, [](const Params &, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = the_window_or_nothing("widgets", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            answer.reading.text = the_widget_roster(*window);
            return answer;
        }));

    add_operator(a_call("window_focus",
                        {
                            {"widget", true,
                             "the name of the widget the keyboard goes to (the refusal of an unknown name lists the"
                             " names this window can hand it to right now)",
                             "", operators::ParamType::Text},
                        },
                        [](const Params &params, const EditData &, const session::View &, const session::EditStack &) {
                            Answer answer;
                            MainWindow *window = the_window_or_nothing("window_focus", answer);
                            if (window == nullptr)
                                return answer;
                            answer.reading.shape = operators::AnswerShape::Text;
                            const std::string name = operators::param_text(params, "widget");
                            std::string problem;
                            if (!window->set_the_focus_to(name, &problem)) {
                                answer.refuse("window_focus: refusing: " + problem + "; nothing was done");
                                answer.reading.text = answer.refusal;
                                return answer;
                            }
                            answer.reading.text = std::string("{\"focus\":") + a_quoted(window->the_focus_name()) + "}";
                            return answer;
                        }));

    add_operator(a_call(
        "window_key",
        {
            {"key", true,
             "which key to press, by name (a single letter, or one of the named keys the refusal"
             " lists)",
             "", operators::ParamType::Text},
            {"ctrl", false, "on = the control key is held down with this press", "", operators::ParamType::Switch},
            {"shift", false, "on = the shift key is held down with this press", "", operators::ParamType::Switch},
            {"alt", false, "on = the alt key is held down with this press", "", operators::ParamType::Switch},
        },
        [](const Params &params, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = the_window_or_nothing("window_key", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            const std::string name = operators::param_text(params, "key");
            int key = 0;
            if (!a_key_code_of(name, &key)) {
                answer.refuse("window_key: refusing: '" + name +
                              "' is not a key this call can press"
                              " (" +
                              the_known_keys_text() + "); nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            const bool ctrl = operators::param_text(params, "ctrl") == "on";
            const bool shift = operators::param_text(params, "shift") == "on";
            const bool alt = operators::param_text(params, "alt") == "on";
            Qt::KeyboardModifiers modifiers;
            if (ctrl)
                modifiers |= Qt::ControlModifier;
            if (shift)
                modifiers |= Qt::ShiftModifier;
            if (alt)
                modifiers |= Qt::AltModifier;
            const std::string focus_before = window->the_focus_name();
            const std::string command_before = window->the_last_answer_command();
            QWidget *receiver = QApplication::focusWidget();
            if (receiver == nullptr)
                receiver = window;
            QKeyEvent press(QEvent::KeyPress, key, modifiers, the_typed_text_of(key, shift));
            QCoreApplication::sendEvent(receiver, &press);
            const MainWindow::KeyRow *row = window->find_a_key_row(key, ctrl, shift, alt);
            answer.reading.text =
                std::string("{\"key\":") + a_quoted(name) + ",\"focus_before\":" + a_quoted(focus_before) +
                ",\"focus_after\":" + a_quoted(window->the_focus_name()) +
                ",\"bound\":" + (row != nullptr ? "true" : "false") +
                ",\"action\":" + a_quoted(row != nullptr ? row->action : "") + ",\"landed\":" +
                a_quoted(command_before == window->the_last_answer_command() ? std::string()
                                                                             : window->the_last_answer_command()) +
                ",\"accepted\":" + (press.isAccepted() ? "true" : "false") + "}";
            return answer;
        }));

    add_operator(a_call("trigger_action",
                        {
                            {"action", true,
                             "the stable name of the action to trigger (or of a panel switch); the refusal of an"
                             " unknown name lists every name this window knows",
                             "", operators::ParamType::Text},
                        },
                        [](const Params &params, const EditData &, const session::View &, const session::EditStack &) {
                            Answer answer;
                            MainWindow *window = the_window_or_nothing("trigger_action", answer);
                            if (window == nullptr)
                                return answer;
                            answer.reading.shape = operators::AnswerShape::Text;
                            const std::string name = operators::param_text(params, "action");
                            if (find_a_menu_action(name) == nullptr && name != the_console_toggle_name()) {
                                std::string known;
                                for (const MenuAction &row : the_menu_actions())
                                    known += (known.empty() ? "" : ", ") + row.name;
                                known += std::string(", ") + the_console_toggle_name();
                                answer.refuse("trigger_action: refusing: '" + name +
                                              "' is not a name this window knows (" + known + "); nothing was done");
                                answer.reading.text = answer.refusal;
                                return answer;
                            }
                            const std::string landed = window->trigger(name);
                            answer.reading.text = std::string("{\"action\":") + a_quoted(name) +
                                                  ",\"command\":" + a_quoted(window->the_last_answer_command()) +
                                                  ",\"landed\":" + a_quoted(landed) + "}";
                            return answer;
                        }));

    add_operator(a_call("refresh_widgets", {},
                        [](const Params &, const EditData &, const session::View &, const session::EditStack &) {
                            Answer answer;
                            MainWindow *window = the_window_or_nothing("refresh_widgets", answer);
                            if (window == nullptr)
                                return answer;
                            window->catch_up();
                            answer.reading.shape = operators::AnswerShape::Text;
                            answer.reading.text = std::string("{\"refreshes\":") + an_integer(window->refreshes()) +
                                                  ",\"status\":" + a_quoted(window->the_status_text()) + "}";
                            return answer;
                        }));

    add_operator(a_visible_call(
        "screenshot",
        {
            {"path", true, "where to write the PNG of the whole window", "", operators::ParamType::Text},
        },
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
            const QPixmap shot = window->grab();
            if (!shot.save(QString::fromStdString(path), "PNG")) {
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

    add_operator(a_visible_call(
        "set_language",
        {
            {"language", true, "which language to put this window into (the values cell lists the ones this build has)",
             "en,zh", operators::ParamType::Text},
        },
        [](const Params &params, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = the_window_or_nothing("set_language", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            const std::string code = operators::param_text(params, "language");
            Language language = Language::English;
            if (!a_language_is_named(code, &language)) {
                std::string names;
                for (const std::string &one : supported_languages())
                    names += (names.empty() ? "" : ", ") + one;
                answer.refuse("set_language: refusing: '" + code + "' is not a language this build has (" + names +
                              "); nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            choose_the_language(language);
            window->retranslate();
            answer.reading.text = std::string("{\"language\":") + a_quoted(language_code(the_language())) +
                                  ",\"menus\":" + a_quoted(window->the_menu_titles()) + "}";
            return answer;
        }));

    add_operator(a_call("help_about", {},
                        [](const Params &, const EditData &, const session::View &, const session::EditStack &) {
                            Answer answer;
                            MainWindow *window = the_window_or_nothing("help_about", answer);
                            if (window == nullptr)
                                return answer;
                            answer.reading.shape = operators::AnswerShape::Text;
                            const std::string text = the_help_about_text();
                            window->show_the_help(text);
                            answer.reading.text = std::string("{\"help\":\"about\",\"bytes\":") +
                                                  an_integer(static_cast<long long>(text.size())) +
                                                  ",\"payload\":" + a_quoted(text) + "}";
                            return answer;
                        }));

    add_operator(a_call("help_usage", {},
                        [](const Params &, const EditData &, const session::View &, const session::EditStack &) {
                            Answer answer;
                            MainWindow *window = the_window_or_nothing("help_usage", answer);
                            if (window == nullptr)
                                return answer;
                            answer.reading.shape = operators::AnswerShape::Text;
                            const std::string text = the_help_usage_text();
                            window->show_the_help(text);
                            answer.reading.text = std::string("{\"help\":\"usage\",\"bytes\":") +
                                                  an_integer(static_cast<long long>(text.size())) +
                                                  ",\"payload\":" + a_quoted(text) + "}";
                            return answer;
                        }));

    add_operator(a_call("capability_table", {},
                        [](const Params &, const EditData &, const session::View &, const session::EditStack &) {
                            Answer answer;
                            MainWindow *window = the_window_or_nothing("capability_table", answer);
                            if (window == nullptr)
                                return answer;
                            answer.reading.shape = operators::AnswerShape::Text;
                            answer.reading.text = the_capability_text(*window);
                            return answer;
                        }));

    add_operator(a_call(
        "close_window", {}, [](const Params &, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = the_window_or_nothing("close_window", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            window->close();
            answer.reading.text = std::string("{\"closed\":") + (window->isVisible() ? "false" : "true") + "}";
            return answer;
        }));

    add_operator(a_call("console",
                        {
                            {"code", true, "the Python to run, unchanged (the console panel keeps the namespace)", "",
                             operators::ParamType::Text},
                        },
                        [](const Params &params, const EditData &, const session::View &, const session::EditStack &) {
                            Answer answer;
                            MainWindow *window = the_window_or_nothing("console", answer);
                            if (window == nullptr)
                                return answer;
                            answer.reading.shape = operators::AnswerShape::Text;
                            const std::string code = operators::param_text(params, "code");
                            const std::string said =
                                "this front end carries no Python host: the embedded interpreter is the command-line"
                                " ticket's port, and a second binding here would be a second host; nothing was run";
                            if (ConsolePanel *panel = window->console(); panel != nullptr) {
                                panel->append(QString::fromUtf8((">>> " + code).c_str()));
                                panel->append(QString::fromStdString("[REFUSED] " + said));
                            }
                            answer.refuse("console: refusing: " + said);
                            answer.reading.text = answer.refusal;
                            return answer;
                        }));

    add_operator(
        a_call("keymap", {}, [](const Params &, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = the_window_or_nothing("keymap", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            std::string rows;
            for (const MainWindow::KeyRow &row : window->the_key_table()) {
                rows += (rows.empty() ? "" : ",") + std::string("{\"combination\":") + a_quoted(row.combination) +
                        ",\"action\":" + a_quoted(row.action) + "}";
            }
            answer.reading.text = "[" + rows + "]";
            return answer;
        }));

    add_operator(
        a_call("ask_choice",
               {
                   {"question", true, "the question to put to the person", "", operators::ParamType::Text},
                   {"options", true,
                    "the answers this question takes, separated by commas (an empty list names no answer at"
                    " all, and a question with no answer is refused)",
                    "", operators::ParamType::Text},
               },
               [kNoDialog](const Params &params, const EditData &, const session::View &, const session::EditStack &) {
                   Answer answer;
                   MainWindow *window = the_window_or_nothing("ask_choice", answer);
                   if (window == nullptr)
                       return answer;
                   answer.reading.shape = operators::AnswerShape::Text;
                   const std::string question = operators::param_text(params, "question");
                   std::vector<std::string> options;
                   const std::string declared = operators::param_text(params, "options");
                   std::size_t start = 0;
                   while (start <= declared.size()) {
                       const std::size_t comma = declared.find(',', start);
                       const std::string one =
                           declared.substr(start, comma == std::string::npos ? std::string::npos : comma - start);
                       if (!one.empty())
                           options.push_back(one);
                       if (comma == std::string::npos)
                           break;
                       start = comma + 1;
                   }
                   if (question.empty() || options.empty()) {
                       answer.refuse("ask_choice: refusing: "
                                     "a question with no answer of its own is refused; nothing was asked");
                       answer.reading.text = answer.refusal;
                       return answer;
                   }
                   if (QGuiApplication::platformName() == QString::fromUtf8("offscreen")) {
                       answer.refuse(std::string("ask_choice: refusing: ") + kNoDialog);
                       answer.reading.text = answer.refusal;
                       return answer;
                   }
                   QStringList labels;
                   for (const std::string &one : options)
                       labels << QString::fromStdString(one);
                   QMessageBox box(window);
                   box.setWindowTitle(QString::fromStdString(question));
                   box.setText(QString::fromStdString(question));
                   for (int index = 0; index < labels.size(); ++index)
                       box.addButton(labels.at(index), static_cast<QMessageBox::ButtonRole>(index));
                   box.exec();
                   const QString chosen = box.clickedButton() != nullptr ? box.clickedButton()->text() : QString();
                   answer.reading.text = std::string("{\"question\":") + a_quoted(question) +
                                         ",\"answer\":" + a_quoted(chosen.toStdString()) + "}";
                   return answer;
               }));

    add_operator(
        a_call("ask_path",
               {
                   {"kind", true, "which kind of file dialog to ask for (this build declares the kinds listed here)",
                    "open-model,open-motion,open-project,save-project,export-baked-vmd", operators::ParamType::Text},
               },
               [kNoDialog](const Params &params, const EditData &, const session::View &, const session::EditStack &) {
                   Answer answer;
                   MainWindow *window = the_window_or_nothing("ask_path", answer);
                   if (window == nullptr)
                       return answer;
                   answer.reading.shape = operators::AnswerShape::Text;
                   const std::string kind = operators::param_text(params, "kind");
                   static const std::pair<const char *, const char *> kTheKinds[] = {
                       {"open-model", "*.pmx"},    {"open-motion", "*.vmd"},      {"open-project", "*.mmdm"},
                       {"save-project", "*.mmdm"}, {"export-baked-vmd", "*.vmd"},
                   };
                   const char *filter = nullptr;
                   for (const auto &one : kTheKinds) {
                       if (kind == one.first)
                           filter = one.second;
                   }
                   if (filter == nullptr) {
                       std::string kinds;
                       for (const auto &one : kTheKinds)
                           kinds += (kinds.empty() ? "" : ", ") + std::string(one.first);
                       answer.refuse("ask_path: refusing: '" + kind +
                                     "' is not a kind of file dialog this"
                                     " build declares (" +
                                     kinds + "); nothing was done");
                       answer.reading.text = answer.refusal;
                       return answer;
                   }
                   if (QGuiApplication::platformName() == QString::fromUtf8("offscreen")) {
                       answer.refuse(std::string("ask_path: refusing: ") + kNoDialog);
                       answer.reading.text = answer.refusal;
                       return answer;
                   }
                   const bool saving = kind == "save-project" || kind == "export-baked-vmd";
                   const QString chosen = saving ? QFileDialog::getSaveFileName(window, QString::fromStdString(kind),
                                                                                QString(), QString::fromUtf8(filter))
                                                 : QFileDialog::getOpenFileName(window, QString::fromStdString(kind),
                                                                                QString(), QString::fromUtf8(filter));
                   answer.reading.text =
                       std::string("{\"kind\":") + a_quoted(kind) + ",\"path\":" + a_quoted(chosen.toStdString()) + "}";
                   return answer;
               }));

    add_operator(a_call("divider",
                        {
                            {"panel", true, "which panel gets the pixels (the values cell lists the four)",
                             "viewport,timeline,panels,console", operators::ParamType::Text},
                            {"pixels", true,
                             "how many pixels that panel gets: a whole number inside what it can take (the answer"
                             " reports the range it used)",
                             "", operators::ParamType::Integer},
                        },
                        [](const Params &params, const EditData &, const session::View &, const session::EditStack &) {
                            Answer answer;
                            MainWindow *window = the_window_or_nothing("divider", answer);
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
                            int pixels = 0;
                            const std::string bad = operators::param_integer(params, "divider", "pixels", &pixels);
                            if (!bad.empty()) {
                                answer.refuse(bad + "; nothing was done");
                                answer.reading.text = answer.refusal;
                                return answer;
                            }
                            const MainWindow::PaneExtent extent = window->the_pane_extent(panel);
                            const int before = window->the_pane_pixels(panel);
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
                            answer.reading.text = std::string("{\"panel\":") + a_quoted(name) +
                                                  ",\"before\":" + an_integer(before) +
                                                  ",\"after\":" + an_integer(window->the_pane_pixels(panel)) +
                                                  ",\"minimum\":" + an_integer(extent.minimum) +
                                                  ",\"maximum\":" + an_integer(extent.maximum) + "}";
                            return answer;
                        }));
}

}
}
