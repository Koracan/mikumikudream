#include "gui_next/interface_support.h"

#include "gui_next/window.h"

#include "operators/answer.h"
#include "operators/operator.h"
#include "session/view_write.h"

#include <QtCore/QFileInfo>
#include <QtCore/QString>
#include <QtGui/QGuiApplication>
#include <QtGui/QImage>
#include <QtGui/QKeyEvent>
#include <QtQuick/QQuickItem>
#include <QtQuick/QQuickWindow>

#include <cctype>
#include <cstdio>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

using operators::add_operator;
using operators::Answer;
using operators::AnswerData;
using operators::AnswerWith;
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

struct NamedKey {
    const char *name;
    int key;
};

//   The names a key is spelled by besides one letter or one digit: a refusal lists them all, so this is the one place a
//   name and a key code are the same fact here. The sign and the point are named too, because the cells of the
//   properties panel hold decimal numbers and a keyboard driven from outside cannot type one of them without these two.
const NamedKey kNamedKeys[] = {
    {"backspace", Qt::Key_Backspace}, {"comma", Qt::Key_Comma},       {"delete", Qt::Key_Delete},
    {"down", Qt::Key_Down},           {"end", Qt::Key_End},           {"enter", Qt::Key_Enter},
    {"escape", Qt::Key_Escape},       {"home", Qt::Key_Home},         {"left", Qt::Key_Left},
    {"minus", Qt::Key_Minus},         {"pagedown", Qt::Key_PageDown}, {"pageup", Qt::Key_PageUp},
    {"period", Qt::Key_Period},       {"return", Qt::Key_Return},     {"right", Qt::Key_Right},
    {"space", Qt::Key_Space},         {"tab", Qt::Key_Tab},           {"up", Qt::Key_Up},
};

int key_of_name(const std::string &name) {
    if (name.size() == 1) {
        const char lower = static_cast<char>(std::tolower(static_cast<unsigned char>(name[0])));
        if (lower >= 'a' && lower <= 'z')
            return Qt::Key_A + (lower - 'a');
        if (lower >= '0' && lower <= '9')
            return Qt::Key_0 + (lower - '0');
    }
    for (const NamedKey &row : kNamedKeys) {
        if (name == row.name)
            return row.key;
    }
    return 0;
}

bool key_named(const std::string &name, int *key) {
    const int named = key_of_name(name);
    if (named == 0)
        return false;
    if (key != nullptr)
        *key = named;
    return true;
}

std::string key_names_text() {
    std::string names = "a single letter, a digit, or one of ";
    bool first = true;
    for (const NamedKey &row : kNamedKeys) {
        names += (first ? "" : ", ") + std::string(row.name);
        first = false;
    }
    return names;
}

//   The words a press of one key stands for: a plain key carries no text of its own, and a cell that holds the keyboard
//   reads these to know what was typed into it.
QString the_typed_text_of(int key, bool shift) {
    if (key >= Qt::Key_A && key <= Qt::Key_Z) {
        const char letter = static_cast<char>('a' + (key - Qt::Key_A));
        return QString(QChar(shift ? static_cast<char>(letter - 'a' + 'A') : letter));
    }
    if (key >= Qt::Key_0 && key <= Qt::Key_9)
        return QString(QChar(static_cast<char>('0' + (key - Qt::Key_0))));
    if (key == Qt::Key_Period)
        return QString::fromUtf8(".");
    if (key == Qt::Key_Minus)
        return QString::fromUtf8("-");
    if (key == Qt::Key_Comma)
        return QString::fromUtf8(",");
    return QString();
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

    //   The table's own words for this row are the old front end's, character for character: the declaration is what
    //   a script reads, and the sentence a person reads has no business differing between the two windows. The
    //   implementation is this window's: the close it presses waits for the scope it was asked in.
    add_operator(a_call_with_data(
        "dock_close",
        "close one dock the way its title bar's close button does, and answer the panel cells before and after it",
        {
            {"dock", true,
             "which dock to close by its title bar (one name per dock: the structure view, the properties, the help"
             " text and the console)",
             MainWindow::the_dock_names_text(","), operators::ParamType::Text},
        },
        AnswerData{"which dock was closed, how it was closed and the panel cells on both sides of it",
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
            //   The write face this row declares is the view's, as it was before the click and is again after it: the
            //   cell that really moves is written by the switch_panel call the close waits for, and this answer hands
            //   the view back untouched.
            AnswerWith<session::View> answer = a_view_write(view, std::string());
            MainWindow *window = the_window_or_nothing("dock_close", answer);
            if (window == nullptr)
                return answer;
            const std::string name = operators::param_text(params, "dock");
            if (name != "structure" && name != "properties" && name != "help" && name != "console") {
                answer.refuse("dock_close: refusing: this window carries no dock named '" + name + "' (" +
                              MainWindow::the_dock_names_text(", ") + "); nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            const session::AppPanel cell = window->the_cell_of_a_dock(name);
            const bool was_visible = window->the_pane_is_shown(cell);
            const long long closes_before = window->the_closes_of(cell);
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

    add_operator(a_call_with_data(
        "window_focus", "put the keyboard into one widget of this window",
        {
            {"widget", true,
             "the name of the widget the keyboard goes to (the refusal of an unknown name lists the"
             " names this window can hand it to right now)",
             "", operators::ParamType::Text},
        },
        AnswerData{"the widget the keyboard went into", {{"focus", DataType::Text}}},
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

    //   One press handed to the item that holds the keyboard, and the answer says where it went and whether that item
    //   took it. This call names no meaning of its own: which combination does what is the window's key entry, and it
    //   answers no row of that table yet, so both cells that would name one are empty.
    add_operator(a_call_with_data(
        "window_key", "press one key with the modifiers held and answer the widget it landed on",
        {
            {"key", true,
             "which key to press, by name (a single letter, or one of the named keys the refusal"
             " lists)",
             "", operators::ParamType::Text},
            {"ctrl", false, "on = the control key is held down with this press", "", operators::ParamType::Switch},
            {"shift", false, "on = the shift key is held down with this press", "", operators::ParamType::Switch},
            {"alt", false, "on = the alt key is held down with this press", "", operators::ParamType::Switch},
        },
        AnswerData{"the key this call pressed, the focus it found and left, and what the press landed on",
                   {{"key", DataType::Text},
                    {"focus_before", DataType::Text},
                    {"focus_after", DataType::Text},
                    {"bound", DataType::Boolean, false, {}, "whether the shortcut table binds this key at all"},
                    {"lands_on", DataType::Text},
                    {"landed", DataType::Text, false, {}, "the call the press ran, empty when it ran none"},
                    {"accepted", DataType::Boolean}}},
        [](const Params &params, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = the_window_or_nothing("window_key", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            const std::string name = operators::param_text(params, "key");
            int key = 0;
            if (!key_named(name, &key)) {
                answer.refuse("window_key: refusing: '" + name +
                              "' is not a key this call can press"
                              " (" +
                              key_names_text() + "); nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            QQuickWindow *the_window = window->the_window();
            if (the_window == nullptr) {
                answer.refuse("window_key: refusing: this run has no window on a display to hand the key to;"
                              " nothing was done");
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
            QObject *receiver = the_window->activeFocusItem();
            if (receiver == nullptr)
                receiver = the_window;
            QKeyEvent press(QEvent::KeyPress, key, modifiers, the_typed_text_of(key, shift));
            QCoreApplication::sendEvent(receiver, &press);
            answer.reading.text =
                std::string("{\"key\":") + a_quoted(name) + ",\"focus_before\":" + a_quoted(focus_before) +
                ",\"focus_after\":" + a_quoted(window->the_focus_name()) + ",\"bound\":false,\"lands_on\":\"\"" +
                ",\"landed\":" +
                a_quoted(command_before == window->the_last_answer_command() ? std::string()
                                                                             : window->the_last_answer_command()) +
                ",\"accepted\":" + (press.isAccepted() ? "true" : "false") + "}";
            return answer;
        }));
}

}
}
