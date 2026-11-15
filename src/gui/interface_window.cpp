#include "gui/interface_support.h"

#include "gui/action_table.h"
#include "gui/closable_dock.h"
#include "gui/file_dialogs.h"
#include "gui/key_widgets.h"
#include "gui/keymap.h"
#include "gui/language.h"
#include "gui/window.h"

#include "core/app_paths.h"
#include "io/json_writer.h"
#include "operators/registry.h"
#include "operators/values.h"
#include "session/view_write.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QFileInfo>
#include <QtCore/QString>
#include <QtCore/qglobal.h>
#include <QtGui/QAction>
#include <QtGui/QGuiApplication>
#include <QtGui/QImage>
#include <QtGui/QKeyEvent>
#include <QtGui/QKeySequence>
#include <QtGui/QPainter>
#include <QtGui/QPixmap>
#include <QtWidgets/QAbstractButton>
#include <QtWidgets/QApplication>
#include <QtWidgets/QDockWidget>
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
using operators::AnswerData;
using operators::AnswerWith;
using operators::DataType;
using operators::Params;

//   The viewport draws into its own render target, so a grab of the widget tree holds a hole where it stands: its own
//   pixels are read once and put where it lies, and that is the only way a shot of this window carries the picture.
QPixmap the_window_with_the_picture_in_it(MainWindow &window) {
    QPixmap shot = window.grab();
    Viewport *viewport = window.viewport();
    if (shot.isNull() || viewport == nullptr)
        return shot;
    QImage pixels = viewport->grabFramebuffer();
    if (pixels.isNull())
        return shot;
    //   那张图是设备像素画的，画布照自己那一份比例画（画布的逻辑坐标就是一格逻辑像素）：图上也写同一个比例，
    //   于是它正好落在控件占的那一格，一格对一格，既不缩也不放。
    pixels.setDevicePixelRatio(shot.devicePixelRatio());
    QPainter painter(&shot);
    painter.drawImage(viewport->mapTo(&window, QPoint(0, 0)), pixels);
    return shot;
}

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

std::string the_keymap_text() {
    std::string rows;
    for (const KeyRow &row : the_keymap()) {
        const char *landing = row.landing == KeyLanding::MenuRow
                                  ? "menu_row"
                                  : (row.landing == KeyLanding::ViewportKey ? "viewport_key" : "call");
        rows += (rows.empty() ? "" : ",") + std::string("{\"combination\":") + a_quoted(key_combination_text(row)) +
                ",\"key\":" + a_quoted(row.key) + ",\"ctrl\":" + (row.ctrl ? "true" : "false") +
                ",\"shift\":" + (row.shift ? "true" : "false") + ",\"alt\":" + (row.alt ? "true" : "false") +
                ",\"landing\":" + a_quoted(landing) + ",\"lands_on\":" + a_quoted(the_landing_name(row)) +
                ",\"what\":" + a_quoted(row.what) + "}";
    }
    return "[" + rows + "]";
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

//   Which panels this window shows, as the boolean cells of one JSON object: the reading answers the view's own cells,
//   so a script parses them instead of reading prose.
std::string the_panel_switches_text(const session::AppViewFlags &panels) {
    std::string cells;
    for (const session::AppPanel panel : session::the_app_panels()) {
        const bool *cell = session::the_panel_cell(&panels, panel);
        cells += (cells.empty() ? "" : ",") + json::quote(session::app_panel_name(panel)) + ":" +
                 (cell != nullptr && *cell ? "true" : "false");
    }
    return "{" + cells + "}";
}

//   The cells one panel-switches object holds: the same six the reading above writes, declared once so the three
//   answers that carry them (the switches themselves, and the cells either side of a dock close) can not drift apart.
const std::vector<operators::DataField> &the_panel_cell_declaration() {
    static const std::vector<operators::DataField> cells{
        {"viewport", DataType::Boolean},   {"timeline", DataType::Boolean}, {"structure", DataType::Boolean},
        {"properties", DataType::Boolean}, {"console", DataType::Boolean},  {"help", DataType::Boolean}};
    return cells;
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

std::string a_cell_row(const PropertiesPanel::Cell &cell, bool with_the_enabled_bit) {
    std::string row = std::string("{") + json::quote("component") + ":" + a_quoted(cell.component) + "," +
                      json::quote("value") + ":" + json::number(cell.value) + "," + json::quote("text") + ":" +
                      a_quoted(cell.text);
    if (with_the_enabled_bit)
        row += "," + json::quote("enabled") + ":" + (cell.enabled ? "true" : "false");
    return row + "}";
}

//   The panel's own cells: which of the four pages it shows, the seven pose rows with the one bit that says whether a
//   row can be typed into, the two lines it prints, the camera's numbers, and the sentence the last field call refused
//   with. Every one of them is read off the widgets as they stand, so the reading answers what the panel holds and not
//   what the session holds.
std::string the_panel_cells(const PropertiesPanel &panel) {
    const PropertiesPanel::LiveFields live = panel.live_fields();
    std::string values;
    for (const PropertiesPanel::Cell &cell : live.values)
        values += (values.empty() ? "" : ",") + a_cell_row(cell, true);
    std::string camera_values;
    for (const PropertiesPanel::Cell &cell : live.camera_values)
        camera_values += (camera_values.empty() ? "" : ",") + a_cell_row(cell, false);
    return std::string("{") + json::quote("visible") + ":{" + json::quote("bone") + ":" +
           (live.visible.bone ? "true" : "false") + "," + json::quote("transform") + ":" +
           (live.visible.transform ? "true" : "false") + "," + json::quote("morph") + ":" +
           (live.visible.morph ? "true" : "false") + "," + json::quote("camera") + ":" +
           (live.visible.camera ? "true" : "false") + "}," + json::quote("rows") + ":" +
           an_integer(static_cast<long long>(live.values.size())) + "," + json::quote("values") + ":[" + values + "]," +
           json::quote("pose_line") + ":" + a_quoted(live.pose_line) + "," + json::quote("morph") + ":{" +
           json::quote("name") + ":" + a_quoted(live.morph) + "," + json::quote("weight") + ":" +
           json::number(live.morph_weight) + "," + json::quote("enabled") + ":" +
           (live.morph_enabled ? "true" : "false") + "," + json::quote("text") + ":" + a_quoted(live.morph_text) +
           "}," + json::quote("camera") + ":{" + json::quote("line") + ":" + a_quoted(live.camera_line) + "," +
           json::quote("perspective") + ":" + (live.camera_perspective ? "true" : "false") + "," +
           json::quote("values") + ":[" + camera_values + "]}," + json::quote("problem") + ":" +
           a_quoted(live.problem) + "}";
}

//   The time view's own cells: the frames it spans, the rows it shows, and the three window-private cells it is scrolled
//   and zoomed by. The filter is the name of the one it shows by, which is the same name a call of this layer takes.
std::string the_time_view_cells(const TimeView &view) {
    const TimeView::Display display = view.display();
    return std::string("{") + json::quote("frame") + ":" + an_integer(view.frame()) + "," + json::quote("start_frame") +
           ":" + an_integer(view.start_frame()) + "," + json::quote("end_frame") + ":" + an_integer(view.end_frame()) +
           "," + json::quote("rows") + ":" + an_integer(static_cast<long long>(view.rows().size())) + "," +
           json::quote("filter") + ":" + a_quoted(row_filter_name(display.filter)) + "," + json::quote("zoom") + ":" +
           an_integer(display.px_per_frame) + "," + json::quote("scroll_frame") + ":" +
           an_integer(display.scroll_frame) + "," + json::quote("scroll_row") + ":" + an_integer(display.scroll_row) +
           "," + json::quote("line_x") + ":" + an_integer(view.line_x()) + "}";
}

//   The menu this window builds, row by row: the stable name, the menu it stands in, the operator or the script it
//   lands on, and the text it shows in the language this run speaks. It is the window's own table, read once, so the
//   package's acceptance can judge that every row names a call this build really answers.
std::string the_menu_rows_text(MainWindow &window) {
    std::string out = "[";
    for (const MenuAction &row : the_menu_actions()) {
        const QAction *action = window.the_row_action(row.name);
        out += (out.size() > 1 ? "," : "");
        out += std::string("{\"name\":") + a_quoted(row.name) + ",\"menu\":" + a_quoted(row.menu) +
               ",\"landing\":" + a_quoted(row.landing == Landing::Call ? "call" : "script") +
               ",\"command\":" + a_quoted(row.command) +
               ",\"label\":" + a_quoted(an_action_label(row.name).toStdString()) + ",\"shortcut\":" +
               a_quoted(action != nullptr ? action->shortcut().toString(QKeySequence::PortableText).toStdString()
                                          : std::string()) +
               "}";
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
           "],\"menu\":" + the_menu_rows_text(window) + "}";
}

std::string the_help_about_text() {
    std::string text = "MikuMikuDream mmdm_gui\n";
    text += std::string("  Qt: build ") + QT_VERSION_STR + " / runtime " + qVersion() + "\n";
    text += "  platform: " + QGuiApplication::platformName().toStdString() + "\n";
    text += "  this front end: the interface layer; it holds the three values and asks the operator door"
            " for every write\n";
    return text;
}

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

}

void register_the_window_calls() {

    //   The three readings this layer answered before the window existed: the display switches, the panel switches and
    //   the play switch. They read the view's own cells, so they are still three readings and not a second copy of it,
    //   and each switch is its own true-or-false cell of the answer, so a script parses them instead of reading prose.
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
            answer.reading.text = std::string("{") + json::quote("gizmo") + ":" + (display.gizmo ? "true" : "false") +
                                  "," + json::quote("grid") + ":" + (display.grid ? "true" : "false") + "," +
                                  json::quote("axes") + ":" + (display.axes ? "true" : "false") + "," +
                                  json::quote("overlay") + ":" + (view.overlay() ? "true" : "false") + "}";
            return answer;
        }));

    add_operator(a_call_with_data(
        "panel_switches", "which of the panels this window shows", {},
        AnswerData{"one true-or-false cell per panel this window can show", the_panel_cell_declaration()},
        [](const Params &, const EditData &, const session::View &view, const session::EditStack &) {
            Answer answer;
            answer.reading.shape = operators::AnswerShape::Switches;
            answer.reading.text = the_panel_switches_text(view.panels());
            return answer;
        }));

    add_operator(a_call_with_data(
        "playback", "how the playback stands: whether it runs, the frame it stands on and the speed it runs at", {},
        AnswerData{"whether the playback runs and which frame it stands on",
                   {{"playing", DataType::Boolean}, {"frame", DataType::Integer}}},
        [](const Params &, const EditData &edit, const session::View &view, const session::EditStack &) {
            Answer answer;
            answer.reading.shape = operators::AnswerShape::Switches;
            answer.reading.text = std::string("{") + json::quote("playing") + ":" +
                                  (view.playing() ? "true" : "false") + "," + json::quote("frame") + ":" +
                                  an_integer(operators::the_display_frame(edit, view)) + "}";
            return answer;
        }));

    const char *const kNoDialog =
        "this run has no display to put a dialog on (the platform is offscreen), so there is nobody to ask; nothing was"
        " done";

    add_operator(a_visible_call_with_data(
        "window", {},
        "this window, read now: its title, whether it is shown, its size, what holds the focus, the menu it carries"
        " and how many rows the session stands on",
        AnswerData{
            "this window's own cells: what it is called, whether it is shown, how big it is, what holds the focus,"
            " the menu it carries and how many rows the session stands on",
            {{"name", DataType::Text},
             {"title", DataType::Text},
             {"visible", DataType::Boolean},
             {"width", DataType::Integer},
             {"height", DataType::Integer},
             {"focus", DataType::Text},
             {"has_window", DataType::Boolean},
             {"platform", DataType::Text},
             {"viewport_width", DataType::Integer},
             {"viewport_height", DataType::Integer},
             {"time_view_height", DataType::Integer},
             {"menus",
              DataType::Object,
              false,
              {{"mmdm_menu_file", DataType::Integer},
               {"mmdm_menu_edit", DataType::Integer},
               {"mmdm_menu_view", DataType::Integer},
               {"mmdm_menu_help", DataType::Integer}}},
             {"rows", DataType::Integer}}},
        [](const Params &, const EditData &, const session::View &, const session::EditStack &) {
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
                ",\"focus\":" + a_quoted(window->the_focus_name()) + ",\"has_window\":" +
                (QGuiApplication::platformName() != QString::fromUtf8("offscreen") ? "true" : "false") +
                ",\"platform\":" + a_quoted(QGuiApplication::platformName().toStdString()) +
                ",\"viewport_width\":" + an_integer(window->the_viewport_site().width) +
                ",\"viewport_height\":" + an_integer(window->the_viewport_site().height) + ",\"time_view_height\":" +
                an_integer(window->time_view() != nullptr ? window->time_view()->height() : 0) +
                ",\"menus\":" + the_menu_table_text(*window) +
                ",\"rows\":" + an_integer(static_cast<long long>(window->the_rows().size())) + "}";
            return answer;
        }));

    add_operator(a_call_with_data(
        "widgets",
        "what the widgets of this window hold right now: the properties panel's four pages and every row with whether"
        " it can be typed into, the two lines it prints, its camera's numbers and the sentence its last field call"
        " refused with, the time view's frame, zoom, scroll and row filter, and the roster of the key widgets the window"
        " carries. It reads no picture and walks no beat",
        {},
        AnswerData{"what each widget of this window holds right now, read off those widgets",
                   {{"refreshes", DataType::Integer},
                    {"properties",
                     DataType::Object,
                     false,
                     {{"visible",
                       DataType::Object,
                       false,
                       {{"bone", DataType::Boolean},
                        {"transform", DataType::Boolean},
                        {"morph", DataType::Boolean},
                        {"camera", DataType::Boolean}}},
                      {"rows", DataType::Integer},
                      {"values",
                       DataType::List,
                       false,
                       {{"component", DataType::Text},
                        {"value", DataType::Number},
                        {"text", DataType::Text},
                        {"enabled", DataType::Boolean}}},
                      {"pose_line", DataType::Text},
                      {"morph",
                       DataType::Object,
                       false,
                       {{"name", DataType::Text},
                        {"weight", DataType::Number},
                        {"text", DataType::Text},
                        {"enabled", DataType::Boolean}}},
                      {"camera",
                       DataType::Object,
                       false,
                       {{"line", DataType::Text},
                        {"perspective", DataType::Boolean},
                        {"values",
                         DataType::List,
                         false,
                         {{"component", DataType::Text}, {"value", DataType::Number}, {"text", DataType::Text}}}}},
                      {"problem", DataType::Text}}},
                    {"time_view",
                     DataType::Object,
                     false,
                     {{"frame", DataType::Integer},
                      {"start_frame", DataType::Integer},
                      {"end_frame", DataType::Integer},
                      {"rows", DataType::Integer},
                      {"filter", DataType::Text},
                      {"zoom", DataType::Integer},
                      {"scroll_frame", DataType::Integer},
                      {"scroll_row", DataType::Integer},
                      {"line_x", DataType::Integer}}},
                    {"roster",
                     DataType::List,
                     false,
                     {{"name", DataType::Text},
                      {"class", DataType::Text},
                      {"visible", DataType::Boolean},
                      {"width", DataType::Integer},
                      {"height", DataType::Integer}}}}},
        [](const Params &, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = the_window_or_nothing("widgets", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            const std::string panel =
                window->properties() != nullptr ? the_panel_cells(*window->properties()) : std::string("null");
            const std::string time_view =
                window->time_view() != nullptr ? the_time_view_cells(*window->time_view()) : std::string("null");
            answer.reading.text = std::string("{") + json::quote("refreshes") + ":" + an_integer(window->refreshes()) +
                                  "," + json::quote("properties") + ":" + panel + "," + json::quote("time_view") + ":" +
                                  time_view + "," + json::quote("roster") + ":" + the_widget_roster(*window) + "}";
            answer.log.assign(1, log_line(LogLevel::Ok,
                                          "widgets: what the panels of this window hold right now (the properties"
                                          " panel's pages and rows, the time view's frame, zoom and filter, and the"
                                          " key widget roster); this is a reading: not one accounting line was"
                                          " written, no picture was taken and no beat was walked"));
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
            const KeyRow *row = find_a_key_row(key, ctrl, shift, alt);
            answer.reading.text =
                std::string("{\"key\":") + a_quoted(name) + ",\"focus_before\":" + a_quoted(focus_before) +
                ",\"focus_after\":" + a_quoted(window->the_focus_name()) +
                ",\"bound\":" + (row != nullptr ? "true" : "false") +
                ",\"lands_on\":" + a_quoted(row != nullptr ? the_landing_name(*row) : "") + ",\"landed\":" +
                a_quoted(command_before == window->the_last_answer_command() ? std::string()
                                                                             : window->the_last_answer_command()) +
                ",\"accepted\":" + (press.isAccepted() ? "true" : "false") + "}";
            return answer;
        }));

    add_operator(a_call_with_data(
        "trigger_action", "trigger one row of this window's menu by its stable name, the way a click does",
        {
            {"action", true,
             "the stable name of the action to trigger (or of a panel switch); the refusal of an"
             " unknown name lists every name this window knows",
             "", operators::ParamType::Text},
        },
        AnswerData{"the menu row this call triggered, the call it ran and what that call answered",
                   {{"action", DataType::Text}, {"command", DataType::Text}, {"landed", DataType::Text}}},
        [](const Params &params, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = the_window_or_nothing("trigger_action", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            const std::string name = operators::param_text(params, "action");
            if (find_a_menu_action(name) == nullptr) {
                std::string known;
                for (const MenuAction &row : the_menu_actions())
                    known += (known.empty() ? "" : ", ") + row.name;
                answer.refuse("trigger_action: refusing: '" + name + "' is not a name this window knows (" + known +
                              "); nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            std::string problem;
            const std::string landed = window->trigger(name, &problem);
            if (!problem.empty()) {
                answer.refuse(problem);
                answer.reading.text = answer.refusal;
                return answer;
            }
            answer.reading.text = std::string("{\"action\":") + a_quoted(name) +
                                  ",\"command\":" + a_quoted(window->the_last_answer_command()) +
                                  ",\"landed\":" + a_quoted(landed) + "}";
            return answer;
        }));

    add_operator(a_call_with_data(
        "refresh_widgets", "re-read every widget of this window from the session and answer how many it refreshed", {},
        AnswerData{"how many times this window has caught up with the session, and its status line",
                   {{"refreshes", DataType::Integer}, {"status", DataType::Text}}},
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
            const QPixmap shot = the_window_with_the_picture_in_it(*window);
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

    add_operator(a_call_with_data(
        "help_about", "what this build is: the versions it was built with and the front end this window is", {},
        AnswerData{"what this build is, as the text this window showed",
                   {{"help", DataType::Text}, {"bytes", DataType::Integer}, {"payload", DataType::Text}}},
        [](const Params &, const EditData &, const session::View &view, const session::EditStack &) {
            AnswerWith<session::View> answer = a_view_write(view, std::string());
            MainWindow *window = the_window_or_nothing("help_about", answer);
            if (window == nullptr)
                return answer;
            const std::string text = the_help_about_text();
            answer.view() = window->show_the_help(text);
            answer.reading.text = std::string("{\"help\":\"about\",\"bytes\":") +
                                  an_integer(static_cast<long long>(text.size())) + ",\"payload\":" + a_quoted(text) +
                                  "}";
            return answer;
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
            const std::string text = the_help_usage_text();
            answer.view() = window->show_the_help(text);
            answer.reading.text = std::string("{\"help\":\"usage\",\"bytes\":") +
                                  an_integer(static_cast<long long>(text.size())) + ",\"payload\":" + a_quoted(text) +
                                  "}";
            return answer;
        }));

    //   The title bar's close button, pressed by a script: the click sends the close event a hand's click sends, so the
    //   dock's own close path runs. That path cannot write the View here: a call that is running lands the view it hands
    //   back when it returns and would replace a write made inside it, so this call writes the cell the dock stands for
    //   itself, through the same cell door the View menu row's switch_panel call writes.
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
            AnswerWith<session::View> answer = a_view_write(view, std::string());
            MainWindow *window = the_window_or_nothing("dock_close", answer);
            if (window == nullptr)
                return answer;
            const std::string name = operators::param_text(params, "dock");
            QDockWidget *dock = window->the_dock_named(name);
            if (dock == nullptr) {
                answer.refuse("dock_close: refusing: this window carries no dock named '" + name + "' (" +
                              MainWindow::the_dock_names_text(", ") + "); nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            const bool was_visible = dock->isVisible();
            const long long closes_before = ClosableDock::the_closes_of(dock);
            //   A dock with no title bar of its own takes the close itself, which is the event the button sends.
            QAbstractButton *button =
                dock->findChild<QAbstractButton *>(QString::fromUtf8("qt_dockwidget_closebutton"));
            if (button != nullptr)
                button->click();
            else
                dock->close();
            const session::AppPanel cell = window->the_cell_of_a_dock(name);
            session::AppViewFlags panels = view.panels();
            if (bool *flag = session::the_panel_cell(&panels, cell); flag != nullptr)
                *flag = false;
            answer.view() = session::write_the_panels(view, panels);
            answer.reading.text = std::string("{\"dock\":") + a_quoted(name) +
                                  ",\"panel\":" + a_quoted(session::app_panel_name(cell)) +
                                  ",\"how\":" + a_quoted(button != nullptr ? "button" : "close") +
                                  ",\"was_visible\":" + (was_visible ? "true" : "false") +
                                  ",\"closes_before\":" + an_integer(closes_before) +
                                  ",\"closes_after\":" + an_integer(ClosableDock::the_closes_of(dock)) +
                                  ",\"visible\":" + (dock->isVisible() ? "true" : "false") +
                                  ",\"before\":" + the_panel_switches_text(view.panels()) +
                                  ",\"after\":" + the_panel_switches_text(panels) + "}";
            return answer;
        }));

    add_operator(a_call_with_data(
        "capability_table",
        "what this window can do: the widgets it carries, the languages it speaks, the operators it registers and the menu it builds",
        {},
        AnswerData{"what this window can do: its widgets, its languages, the operator names it registers and the menu"
                   " it builds",
                   {{"widgets",
                     DataType::List,
                     false,
                     {{"name", DataType::Text}, {"what", DataType::Text}, {"present", DataType::Boolean}}},
                    {"languages", DataType::List, false, {}, "the language code of each language this build has"},
                    {"operators", DataType::Integer},
                    {"calls", DataType::List, false, {}, "the name of every operator this build registers"},
                    {"menu",
                     DataType::List,
                     false,
                     {{"name", DataType::Text},
                      {"menu", DataType::Text},
                      {"landing", DataType::Text},
                      {"command", DataType::Text},
                      {"label", DataType::Text},
                      {"shortcut", DataType::Text}}}}},
        [](const Params &, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = the_window_or_nothing("capability_table", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            answer.reading.text = the_capability_text(*window);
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
            window->close();
            answer.reading.text = std::string("{\"closed\":") + (window->isVisible() ? "false" : "true") + "}";
            return answer;
        }));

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

    add_operator(a_call("keymap", "which key this window sends where: the shortcut table it answers to", {},
                        [](const Params &, const EditData &, const session::View &, const session::EditStack &) {
                            Answer answer;
                            MainWindow *window = the_window_or_nothing("keymap", answer);
                            if (window == nullptr)
                                return answer;
                            answer.reading.shape = operators::AnswerShape::Text;
                            answer.reading.text = the_keymap_text();
                            return answer;
                        }));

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
            window->note_a_dialog_opened(true);
            box.exec();
            window->note_a_dialog_opened(false);
            const QString chosen = box.clickedButton() != nullptr ? box.clickedButton()->text() : QString();
            answer.reading.text = std::string("{\"question\":") + a_quoted(question) +
                                  ",\"answer\":" + a_quoted(chosen.toStdString()) + "}";
            return answer;
        }));

    add_operator(a_call_with_data(
        "ask_path",
        "ask the person for one path through the file dialog this build puts on the display, and answer the path they"
        " picked",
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
            if (path.empty()) {
                answer.refuse("ask_path: refusing: " + why);
                answer.reading.text = answer.refusal;
                return answer;
            }
            answer.reading.text = std::string("{\"kind\":") + a_quoted(kind) + ",\"path\":" + a_quoted(path) + "}";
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
            answer.reading.text = std::string("{\"panel\":") + a_quoted(name) + ",\"before\":" + an_integer(before) +
                                  ",\"after\":" + an_integer(window->the_pane_pixels(panel)) +
                                  ",\"minimum\":" + an_integer(extent.minimum) +
                                  ",\"maximum\":" + an_integer(extent.maximum) + "}";
            return answer;
        }));
}

}
}
