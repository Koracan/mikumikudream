#include "gui/interface_support.h"

#include "gui/interface_panels.h"
#include "gui/key_widgets.h"
#include "gui/keymap.h"
#include "gui/language.h"
#include "gui/window.h"

#include "io/json_writer.h"
#include "operators/answer.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "session/view_write.h"

#include <QtCore/QFileInfo>
#include <QtCore/QMetaEnum>
#include <QtCore/QPointF>
#include <QtCore/QRectF>
#include <QtCore/QString>
#include <QtGui/QCursor>
#include <QtGui/QGuiApplication>
#include <QtGui/QHoverEvent>
#include <QtGui/QImage>
#include <QtGui/QKeyEvent>
#include <QtGui/QMouseEvent>
#include <QtGui/QWheelEvent>
#include <QtQuick/QQuickItem>
#include <QtQuick/QQuickWindow>

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <optional>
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

//   The words a press of one key stands for: a plain key carries no text of its own, and a cell that holds the keyboard
//   reads these to know what was typed into it.
QString typed_text_of(int key, bool shift) {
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

//   The pointer's own shape, under the name Qt's enum gives it: the reading a script compares against, since no picture
//   of a window carries the pointer that would be drawn over it.
std::string cursor_shape_text(const QCursor &cursor) {
    const QMetaEnum shapes = QMetaEnum::fromType<Qt::CursorShape>();
    const char *name = shapes.valueToKey(static_cast<int>(cursor.shape()));
    return name != nullptr ? std::string(name) : std::string();
}

//   The pixel a window pointer call names, spelled as the two numbers a reader sees beside the window: x first, then
//   y. Anything else is no pixel, and the call says so instead of pressing at the origin.
bool a_window_point(const std::string &text, QPointF *point) {
    const std::size_t comma = text.find(',');
    if (comma == std::string::npos)
        return false;
    const std::string x = text.substr(0, comma);
    const std::string y = text.substr(comma + 1);
    char *end = nullptr;
    const double px = std::strtod(x.c_str(), &end);
    if (end == x.c_str() || *end != '\0')
        return false;
    const double py = std::strtod(y.c_str(), &end);
    if (end == y.c_str() || *end != '\0')
        return false;
    *point = QPointF(px, py);
    return true;
}

//   The item a window pixel stands on, found the way the scene finds it: the topmost visible child that holds the point,
//   down to the deepest one, so a press answers the control a hand would have hit and not the pane it hangs in.
const QQuickItem *deepest_item_at(const QQuickItem &item, const QPointF &point) {
    const QList<QQuickItem *> children = item.childItems();
    for (auto child = children.crbegin(); child != children.crend(); ++child) {
        const QQuickItem *one = *child;
        if (!one->isVisible() || !one->isEnabled() || one->opacity() <= 0.0 || one->width() <= 0.0 ||
            one->height() <= 0.0)
            continue;
        const QPointF inside = one->mapFromItem(&item, point);
        if (one->clip() && !QRectF(0.0, 0.0, one->width(), one->height()).contains(inside))
            continue;
        if (!one->contains(inside))
            continue;
        return deepest_item_at(*one, inside);
    }
    return &item;
}

//   The name a press on an item is answered with: the item's own, or the nearest one up the tree that carries one. The
//   text a field draws its number with is an item of the field and has no name of its own, so the answer is the field.
std::string name_of(const QQuickItem *item) {
    for (const QQuickItem *one = item; one != nullptr; one = one->parentItem()) {
        if (!one->objectName().isEmpty())
            return one->objectName().toStdString();
    }
    return std::string();
}

//   One row of the properties panel as the reading spells it: which cell it is, the number it shows, the words beside
//   it and (for a pose cell) whether it can be typed into.
std::string a_cell_row(const PropertiesPanel::Cell &cell, bool with_the_enabled_bit) {
    std::string row = std::string("{\"component\":") + a_quoted(cell.component) +
                      ",\"value\":" + json::number(cell.value) + ",\"text\":" + a_quoted(cell.text);
    if (with_the_enabled_bit)
        row += ",\"enabled\":" + std::string(cell.enabled ? "true" : "false");
    return row + "}";
}

//   The properties panel's own cells: which of its four pages it shows, the seven pose rows with the one bit that says
//   whether a row can be typed into, the two lines it prints, the camera's numbers, and the sentence the last field call
//   refused with. Every one of them is read off the panel as it stands.
std::string panel_cells(const PropertiesPanel &panel) {
    const PropertiesPanel::LiveFields live = panel.live_fields();
    std::string values;
    for (const PropertiesPanel::Cell &cell : live.values)
        values += (values.empty() ? "" : ",") + a_cell_row(cell, true);
    std::string camera_values;
    for (const PropertiesPanel::Cell &cell : live.camera_values)
        camera_values += (camera_values.empty() ? "" : ",") + a_cell_row(cell, false);
    return std::string("{\"visible\":{\"bone\":") + (live.visible.bone ? "true" : "false") +
           ",\"transform\":" + (live.visible.transform ? "true" : "false") +
           ",\"morph\":" + (live.visible.morph ? "true" : "false") +
           ",\"camera\":" + (live.visible.camera ? "true" : "false") +
           "},\"rows\":" + an_integer(static_cast<long long>(live.values.size())) + ",\"values\":[" + values +
           "],\"pose_line\":" + a_quoted(live.pose_line) + ",\"morph\":{\"name\":" + a_quoted(live.morph) +
           ",\"weight\":" + json::number(live.morph_weight) +
           ",\"enabled\":" + (live.morph_enabled ? "true" : "false") + ",\"text\":" + a_quoted(live.morph_text) +
           "},\"camera\":{\"line\":" + a_quoted(live.camera_line) +
           ",\"perspective\":" + (live.camera_perspective ? "true" : "false") + ",\"values\":[" + camera_values +
           "]},\"problem\":" + a_quoted(live.problem) + "}";
}

//   The time view's own cells: the frames it spans, the rows it shows, and the three window-private cells it is scrolled
//   and zoomed by. The filter is the name of the one it shows by, which is the same name a call of this layer takes.
std::string time_view_cells(const TimeView &view) {
    const TimeView::Display display = view.display();
    return std::string("{\"frame\":") + an_integer(view.frame()) +
           ",\"start_frame\":" + an_integer(view.start_frame()) + ",\"end_frame\":" + an_integer(view.end_frame()) +
           ",\"rows\":" + an_integer(static_cast<long long>(view.drawn_count())) +
           ",\"filter\":" + a_quoted(row_filter_name(display.filter)) +
           ",\"zoom\":" + an_integer(display.px_per_frame) + ",\"scroll_frame\":" + an_integer(display.scroll_frame) +
           ",\"scroll_row\":" + an_integer(display.scroll_row) + ",\"line_x\":" + an_integer(view.line_x()) + "}";
}

//   The console panel's own cells: the text it has appended and how many lines its own input let through. The count is
//   the panel's door and not the operator's, so a line that only reached the operator is in the text and not in it.
std::string console_cells(const ConsolePanel &panel) {
    return std::string("{\"output\":") + a_quoted(panel.output_text()) + ",\"lines\":" + an_integer(panel.lines()) +
           "}";
}

//   The roster: every key item this window carries right now, as its own cell. The class is the one the item really is
//   (a QML type's own C++ name), and an item that is not in the scene is not on the roster at all.
std::string widget_roster(MainWindow &window) {
    std::string out = "[";
    for (const KeyWidget &key : key_widgets()) {
        QObject *item = window.widget_named(key.name);
        if (item == nullptr)
            continue;
        out += (out.size() > 1 ? "," : "");
        out += a_widget_cell(key.name, *item);
    }
    return out + "]";
}

//   The menu table as one object: how many entries each menu holds, separators included, which is the count a reader of
//   the window's own menus sees.
std::string menu_table_text(MainWindow &window) {
    std::string out = "{";
    for (const MenuTitle &one : menus())
        out += (out.size() > 1 ? "," : "") + a_quoted(one.object_name) + ":" +
               an_integer(window.rows_in_the_menu(one.object_name));
    return out + "}";
}

//   The menu this window builds, row by row: the stable name, the menu it stands in, the operator or the script it lands
//   on, the words it shows in the language this run speaks, and the combination the one key table gives it.
std::string menu_rows_text(MainWindow &window) {
    std::string out = "[";
    for (const MenuAction &row : menu_actions()) {
        const MenuRow *shown = window.row(row.name);
        out += (out.size() > 1 ? "," : "");
        out += std::string("{\"name\":") + a_quoted(row.name) + ",\"menu\":" + a_quoted(row.menu) +
               ",\"landing\":" + a_quoted(row.landing == Landing::Call ? "call" : "script") +
               ",\"command\":" + a_quoted(row.command) +
               ",\"label\":" + a_quoted(an_action_label(row.name).toStdString()) +
               ",\"shortcut\":" + a_quoted(shown != nullptr ? shown->shortcut_text : std::string()) + "}";
    }
    return out + "]";
}

//   What this window can do: the key items it carries, the languages it speaks, the calls this build registers and the
//   menu it builds. It is the window's own table read once, so a reader can judge that every row names a call this build
//   really answers.
std::string capability_text(MainWindow &window) {
    std::string widgets = "[";
    bool first = true;
    for (const KeyWidget &key : key_widgets()) {
        widgets += first ? "" : ",";
        first = false;
        widgets += std::string("{\"name\":") + a_quoted(key.name) + ",\"what\":" + a_quoted(key.what) +
                   ",\"present\":" + (window.widget_named(key.name) != nullptr ? "true" : "false") + "}";
    }
    widgets += "]";
    std::string languages;
    for (const std::string &one : supported_languages())
        languages += (languages.empty() ? "" : ",") + a_quoted(one);
    std::string calls;
    for (const std::string &one : operators::Registry::instance().names())
        calls += (calls.empty() ? "" : ",") + a_quoted(one);
    return std::string("{\"widgets\":") + widgets + ",\"languages\":[" + languages +
           "],\"operators\":" + an_integer(static_cast<long long>(operators::Registry::instance().names().size())) +
           ",\"calls\":[" + calls + "],\"menu\":" + menu_rows_text(window) + "}";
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
            MainWindow *window = window_or_nothing("screenshot", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            const std::string path = operators::param_text(params, "path");
            if (path.empty()) {
                answer.refuse("screenshot: refusing: the path is empty; nothing was written");
                answer.reading.text = answer.refusal;
                return answer;
            }
            QQuickWindow *the_window = window->window();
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
            MainWindow *window = window_or_nothing("close_window", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            QQuickWindow *the_window = window->window();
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
             MainWindow::dock_names_text(","), operators::ParamType::Text},
        },
        AnswerData{"which dock was closed, how it was closed and the panel cells on both sides of it",
                   {{"dock", DataType::Text},
                    {"panel", DataType::Text},
                    {"how", DataType::Text},
                    {"was_visible", DataType::Boolean},
                    {"closes_before", DataType::Integer},
                    {"closes_after", DataType::Integer},
                    {"visible", DataType::Boolean},
                    {"before", DataType::Object, false, panel_cell_declaration()},
                    {"after", DataType::Object, false, panel_cell_declaration()}}},
        [](const Params &params, const EditData &, const session::View &view, const session::EditStack &) {
            //   The write face this row declares is the view's, as it was before the click and is again after it: the
            //   cell that really moves is written by the switch_panel call the close waits for, and this answer hands
            //   the view back untouched.
            AnswerWith<session::View> answer = a_view_write(view, std::string());
            MainWindow *window = window_or_nothing("dock_close", answer);
            if (window == nullptr)
                return answer;
            const std::string name = operators::param_text(params, "dock");
            if (name != "structure" && name != "properties" && name != "help" && name != "console") {
                answer.refuse("dock_close: refusing: this window carries no dock named '" + name + "' (" +
                              MainWindow::dock_names_text(", ") + "); nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            const session::AppPanel cell = window->cell_of_a_dock(name);
            const bool was_visible = window->pane_is_shown(cell);
            const long long closes_before = window->closes_of(cell);
            window->close_the_panel(QString::fromStdString(name));
            const long long closes_after = window->closes_of(cell);
            answer.reading.text =
                std::string("{\"dock\":") + a_quoted(name) + ",\"panel\":" + a_quoted(session::app_panel_name(cell)) +
                ",\"how\":\"button\",\"was_visible\":" + (was_visible ? "true" : "false") +
                ",\"closes_before\":" + an_integer(closes_before) + ",\"closes_after\":" + an_integer(closes_after) +
                ",\"visible\":" + (window->pane_is_shown(cell) ? "true" : "false") +
                ",\"before\":" + panel_switches_text(view.panels()) +
                ",\"after\":" + panel_switches_text(window->session().view().panels()) + "}";
            return answer;
        }));

    //   This window, read now. The two geometry cells are the viewport item's own canvas and the time view item's
    //   height, because the items that draw are the ones that know how big they are; the title is the cell the publish
    //   wrote, because a title this window worked out twice would be two sources of one fact.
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
            MainWindow *window = window_or_nothing("window", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            const QQuickWindow *the_scene = window->window();
            std::string refusal;
            const ViewportSite canvas = canvas_of_the_window(&refusal);
            answer.reading.text =
                std::string("{\"name\":") + a_quoted(MainWindow::kTheWindowName) +
                ",\"title\":" + a_quoted(window->title_text().toStdString()) +
                ",\"visible\":" + (the_scene != nullptr && the_scene->isVisible() ? "true" : "false") +
                ",\"width\":" + an_integer(the_scene != nullptr ? the_scene->width() : 0) +
                ",\"height\":" + an_integer(the_scene != nullptr ? the_scene->height() : 0) +
                ",\"focus\":" + a_quoted(window->focus_name()) + ",\"has_window\":" +
                (QGuiApplication::platformName() != QString::fromUtf8("offscreen") ? "true" : "false") +
                ",\"platform\":" + a_quoted(QGuiApplication::platformName().toStdString()) +
                ",\"viewport_width\":" + an_integer(canvas.width) +
                ",\"viewport_height\":" + an_integer(canvas.height) +
                ",\"time_view_height\":" + an_integer(window->pane_pixels(session::AppPanel::Timeline)) +
                ",\"menus\":" + menu_table_text(*window) +
                ",\"rows\":" + an_integer(static_cast<long long>(window->rows().size())) + "}";
            return answer;
        }));

    //   The panels read here are the ones the window published, not a second reading of the session: every cell of this
    //   answer is off the panels as they stand, which the publish is what keeps equal to the session.
    add_operator(a_call_with_data(
        "widgets",
        "what the widgets of this window hold right now: the properties panel's four pages and every row with whether"
        " it can be typed into, the two lines it prints, its camera's numbers and the sentence its last field call"
        " refused with, the time view's frame, zoom, scroll and row filter, the console panel's output and how many"
        " lines it let through, and the roster of the key widgets the window carries. It reads no picture and walks no"
        " beat",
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
                    {"console", DataType::Object, false, {{"output", DataType::Text}, {"lines", DataType::Integer}}},
                    {"roster",
                     DataType::List,
                     false,
                     {{"name", DataType::Text},
                      {"class", DataType::Text},
                      {"visible", DataType::Boolean},
                      {"x", DataType::Integer},
                      {"y", DataType::Integer},
                      {"width", DataType::Integer},
                      {"height", DataType::Integer}}}}},
        [](const Params &, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("widgets", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            const std::string panel =
                window->properties() != nullptr ? panel_cells(*window->properties()) : std::string("null");
            const std::string time_view =
                window->time_view() != nullptr ? time_view_cells(*window->time_view()) : std::string("null");
            const std::string console =
                window->console() != nullptr ? console_cells(*window->console()) : std::string("null");
            answer.reading.text = std::string("{\"refreshes\":") + an_integer(window->refreshes()) +
                                  ",\"properties\":" + panel + ",\"time_view\":" + time_view +
                                  ",\"console\":" + console + ",\"roster\":" + widget_roster(*window) + "}";
            answer.log.assign(1, log_line(LogLevel::Ok,
                                          "widgets: what the panels of this window hold right now (the properties"
                                          " panel's pages and rows, the time view's frame, zoom and filter, the"
                                          " console panel's output and line count, and the key widget roster); this is"
                                          " a reading: not one accounting line was written, no picture was taken and"
                                          " no beat was walked"));
            return answer;
        }));

    //   The one name the old front end's scripts call after a write: it forces a publish and the publish says only what
    //   moved. A window that already holds the session is told nothing at all, and the count is the same count the
    //   widgets reading answers with.
    add_operator(
        a_call_with_data("refresh_widgets", "force one publish of this window and answer how many it has made", {},
                         AnswerData{"how many times this window has caught up with the session, and its status line",
                                    {{"refreshes", DataType::Integer}, {"status", DataType::Text}}},
                         [](const Params &, const EditData &, const session::View &, const session::EditStack &) {
                             Answer answer;
                             MainWindow *window = window_or_nothing("refresh_widgets", answer);
                             if (window == nullptr)
                                 return answer;
                             window->catch_up();
                             answer.reading.shape = operators::AnswerShape::Text;
                             answer.reading.text = std::string("{\"refreshes\":") + an_integer(window->refreshes()) +
                                                   ",\"status\":" + a_quoted(window->status_text()) + "}";
                             return answer;
                         }));

    add_operator(
        a_call_with_data("window_focus", "put the keyboard into one widget of this window",
                         {
                             {"widget", true,
                              "the name of the widget the keyboard goes to (the refusal of an unknown name lists the"
                              " names this window can hand it to right now)",
                              "", operators::ParamType::Text},
                         },
                         AnswerData{"the widget the keyboard went into", {{"focus", DataType::Text}}},
                         [](const Params &params, const EditData &, const session::View &, const session::EditStack &) {
                             Answer answer;
                             MainWindow *window = window_or_nothing("window_focus", answer);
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
                             answer.reading.text = std::string("{\"focus\":") + a_quoted(window->focus_name()) + "}";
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
            MainWindow *window = window_or_nothing("capability_table", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            answer.reading.text = capability_text(*window);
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
            MainWindow *window = window_or_nothing("window_key", answer);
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
            QQuickWindow *the_window = window->window();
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
            const std::string focus_before = window->focus_name();
            const std::string command_before = window->last_answer_command();
            //   The press goes to the window, not to the item that holds the keyboard: the window's own delivery (the
            //   focused item first, then up the item chain) is the one a real key takes, so a call is a stand-in for a
            //   press and never a side road around it.
            QKeyEvent press(QEvent::KeyPress, key, modifiers, typed_text_of(key, shift));
            QCoreApplication::sendEvent(the_window, &press);
            //   The two cells below read the window's one key table, not what this press happened to do: a combination
            //   the table names is bound whether or not the item that holds the keyboard took the press for itself.
            const KeyRow *row = find_a_key_row(key, ctrl, shift, alt);
            answer.reading.text =
                std::string("{\"key\":") + a_quoted(name) + ",\"focus_before\":" + a_quoted(focus_before) +
                ",\"focus_after\":" + a_quoted(window->focus_name()) +
                ",\"bound\":" + (row != nullptr ? "true" : "false") +
                ",\"lands_on\":" + a_quoted(row != nullptr ? landing_name(*row) : "") + ",\"landed\":" +
                a_quoted(command_before == window->last_answer_command() ? std::string()
                                                                         : window->last_answer_command()) +
                ",\"accepted\":" + (press.isAccepted() ? "true" : "false") + "}";
            return answer;
        }));

    //   The one door a script has to the item tree this window carries: the event is built at a window pixel and handed
    //   to the window, whose own delivery finds the item a hand's press would find. No system input is sent and the
    //   desktop pointer does not move, so an unattended run can press a control without touching the machine.
    add_operator(a_call_with_data(
        "window_pointer",
        "send one real mouse event at one pixel of this window, into the item tree it carries: a press, a move, a"
        " release or a turn of the wheel; no system input is sent and the desktop pointer does not move",
        {
            {"at", true, "the pixel the pointer is at, in window coordinates: two numbers, x then y, in logical pixels",
             "", operators::ParamType::Text},
            {"phase", true,
             "which phase of the pointer this is: a wheel phase turns the wheel at that pixel by 'notches' and"
             " carries no button",
             "press,move,release,wheel", operators::ParamType::Text},
            {"notches", false, "how many notches the wheel turns, positive away from the person (the wheel phase)", "",
             operators::ParamType::Integer},
            {"button", false, "which button this event is about (a move with no button held carries none)",
             "left,middle,right", operators::ParamType::Text},
            {"held", false, "on = that button stays down during a move", "", operators::ParamType::Switch},
            {"ctrl", false, "on = the control key is held with this event", "", operators::ParamType::Switch},
            {"shift", false, "on = the shift key is held with this event", "", operators::ParamType::Switch},
            {"alt", false, "on = the alt key is held with this event", "", operators::ParamType::Switch},
        },
        AnswerData{"the pointer event this window's item tree received: the item it landed on, the pixel it stood on"
                   " in both spellings, where the keyboard stands after it, and the shape the pointer carries there",
                   {{"item", DataType::Text},
                    {"x", DataType::Number},
                    {"y", DataType::Number},
                    {"device_x", DataType::Integer},
                    {"device_y", DataType::Integer},
                    {"focus", DataType::Text},
                    {"cursor",
                     DataType::Text,
                     false,
                     {},
                     "the shape the pointer takes under this pixel, named as Qt names it (IBeamCursor over a field that"
                     " holds the keyboard, SizeHorCursor over a number to drag)"}}},
        [](const Params &params, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("window_pointer", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            QQuickWindow *the_scene = window->window();
            if (the_scene == nullptr) {
                answer.refuse("window_pointer: refusing: this run has no window on a display to hand the pointer to;"
                              " nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            const std::string spelling = operators::param_text(params, "at");
            QPointF at;
            if (!a_window_point(spelling, &at)) {
                answer.refuse("window_pointer: refusing: '" + spelling +
                              "' is not a pixel of this window (a pixel is two numbers, x then y, separated by a"
                              " comma); nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            const std::string phase = operators::param_text(params, "phase");
            Qt::MouseButton button = Qt::LeftButton;
            const std::string named = operators::param_text(params, "button");
            if (named == "middle")
                button = Qt::MiddleButton;
            else if (named == "right")
                button = Qt::RightButton;
            else if (!named.empty() && named != "left") {
                answer.refuse("window_pointer: refusing: '" + named +
                              "' is not a button of a mouse (left, middle, right); nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            QEvent::Type type = QEvent::MouseMove;
            Qt::MouseButton the_button = Qt::NoButton;
            Qt::MouseButtons held = Qt::NoButton;
            int notches = 1;
            if (phase == "press") {
                type = QEvent::MouseButtonPress;
                the_button = button;
                held = button;
            } else if (phase == "release") {
                type = QEvent::MouseButtonRelease;
                the_button = button;
            } else if (phase == "move") {
                if (operators::param_text(params, "held") == "on")
                    held = button;
            } else if (phase == "wheel") {
                type = QEvent::Wheel;
                if (operators::param_named(params, "notches")) {
                    const std::string problem = operators::param_integer(params, "window_pointer", "notches", &notches);
                    if (!problem.empty()) {
                        answer.refuse(problem + "; nothing was done");
                        answer.reading.text = answer.refusal;
                        return answer;
                    }
                }
            } else {
                answer.refuse("window_pointer: refusing: '" + phase +
                              "' is not a phase of a pointer (press, move, release, wheel); nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            Qt::KeyboardModifiers modifiers;
            if (operators::param_text(params, "ctrl") == "on")
                modifiers |= Qt::ControlModifier;
            if (operators::param_text(params, "shift") == "on")
                modifiers |= Qt::ShiftModifier;
            if (operators::param_text(params, "alt") == "on")
                modifiers |= Qt::AltModifier;
            const QPointF global(the_scene->mapToGlobal(at.toPoint()));
            //   The wheel carries no button and its own delta, so it is an event of its own kind: one notch is the one
            //   step a wheel's own angle delta names, which is the step the grid counts its rows in.
            QWheelEvent turning(at, global, QPoint(), QPoint(0, notches * 120), held, modifiers, Qt::NoScrollPhase,
                                false);
            std::optional<QMouseEvent> pressed;
            if (type != QEvent::Wheel)
                pressed.emplace(type, at, global, the_button, held, modifiers);
            QEvent *event = type == QEvent::Wheel ? static_cast<QEvent *>(&turning) : static_cast<QEvent *>(&*pressed);
            //   A phase is answered with the item that took it, which is the one holding the pointer after a press, the
            //   one that held it before a release, and (a move with no button down and a wheel, whose events the scene
            //   gives to no one) the item the pixel stands on.
            const QQuickItem *grabbed_before = the_scene->mouseGrabberItem();
            QCoreApplication::sendEvent(the_scene, event);
            const QQuickItem *grabbed_after = the_scene->mouseGrabberItem();
            const QQuickItem *landed = type == QEvent::MouseButtonPress ? grabbed_after : grabbed_before;
            if (landed == nullptr && (type == QEvent::MouseMove || type == QEvent::Wheel)) {
                const QQuickItem *content = the_scene->contentItem();
                if (content != nullptr && content->contains(at))
                    landed = deepest_item_at(*content, at);
            }
            const std::string item = landed != nullptr ? name_of(landed) : std::string();
            const qreal ratio = the_scene->devicePixelRatio();
            //   The scene takes the pointer's shape from the item under it, and it takes it on a hover: a move with no
            //   button held is the event that carries one, so this call hands the scene the hover a hand would, at the
            //   same pixel, and reads the shape the window then carries.
            if (type == QEvent::MouseMove && held == Qt::NoButton) {
                QHoverEvent hover(QEvent::HoverMove, at, global, at, modifiers);
                QCoreApplication::sendEvent(the_scene, &hover);
            }
            answer.reading.text = std::string("{\"item\":") + (item.empty() ? std::string("null") : a_quoted(item)) +
                                  ",\"x\":" + json::number(at.x()) + ",\"y\":" + json::number(at.y()) +
                                  ",\"device_x\":" + an_integer(static_cast<long long>(std::llround(at.x() * ratio))) +
                                  ",\"device_y\":" + an_integer(static_cast<long long>(std::llround(at.y() * ratio))) +
                                  ",\"focus\":" + a_quoted(window->focus_name()) +
                                  ",\"cursor\":" + a_quoted(cursor_shape_text(the_scene->cursor())) + "}";
            return answer;
        }));
}

}
}
