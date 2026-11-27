#include "gui/interface_support.h"

#include "gui/curve_section.h"
#include "gui/curve_calls.h"
#include "gui/interface_panels.h"
#include "gui/key_widgets.h"
#include "gui/keymap.h"
#include "gui/language.h"
#include "gui/scene_graph_backend.h"
#include "gui/window.h"

#include "core/editor_camera.h"
#include "core/text_builder.h"
#include "operators/answer.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/text_lists.h"
#include "session/view_write.h"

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
#include <iterator>
#include <optional>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

using operators::add_operator;
using operators::Answer;
using operators::AnswerWith;
using operators::OperatorData;
using operators::Params;

constexpr int kFirstLowerLetter = 'a';
constexpr int kFirstUpperLetter = 'A';
constexpr int kFirstDigit = '0';

//   The words a press of one key stands for: a plain key carries no text of its own, and a cell that holds the keyboard
//   reads these to know what was typed into it.
QString typed_text_of(int key, bool shift) {
    if (key >= Qt::Key_A && key <= Qt::Key_Z) {
        const int first = shift ? kFirstUpperLetter : kFirstLowerLetter;
        return QString(QChar(static_cast<char>(first + (key - Qt::Key_A))));
    }
    if (key >= Qt::Key_0 && key <= Qt::Key_9)
        return QString(QChar(static_cast<char>(kFirstDigit + (key - Qt::Key_0))));
    if (key == Qt::Key_Period)
        return QString::fromUtf8(".");
    if (key == Qt::Key_Minus)
        return QString::fromUtf8("-");
    if (key == Qt::Key_Comma)
        return QString::fromUtf8(",");
    return QString();
}

//   The pointer's own shape, under the name Qt's enum gives it: no picture of a window carries the pointer that would
//   be drawn over it.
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

//   One item of this window as the roster names it: its name, the class the C++ side really sees, whether it is on
//   screen and the pair it occupies. A popup (a menu) carries no item geometry, so its pair is zero.
struct WidgetCell {
    std::string name;
    std::string klass;
    bool visible = false;
    int x = 0;
    int y = 0;
    int width = 0;
    int height = 0;
};

WidgetCell a_widget_cell(const std::string &name, const QObject &item) {
    WidgetCell cell;
    cell.name = name;
    cell.klass = item.metaObject()->className();
    if (const QQuickItem *as_an_item = qobject_cast<const QQuickItem *>(&item)) {
        cell.visible = as_an_item->isVisible();
        //   The corner is the scene's, because a pointer call aims with window pixels: a pair without its corner is a
        //   size and not a place.
        const QPointF corner = as_an_item->mapToScene(QPointF(0.0, 0.0));
        cell.x = static_cast<int>(corner.x());
        cell.y = static_cast<int>(corner.y());
        cell.width = static_cast<int>(as_an_item->width());
        cell.height = static_cast<int>(as_an_item->height());
    } else if (const QWindow *as_a_window = qobject_cast<const QWindow *>(&item)) {
        cell.visible = as_a_window->isVisible();
        cell.width = as_a_window->width();
        cell.height = as_a_window->height();
    } else {
        cell.visible = item.property("visible").toBool();
    }
    return cell;
}

void write_widget_cell(OperatorData &data, const WidgetCell &cell) {
    data.begin_object();
    data.key("name").text(cell.name);
    data.key("class").text(cell.klass);
    data.key("visible").truth(cell.visible);
    data.key("x").integer(cell.x);
    data.key("y").integer(cell.y);
    data.key("width").integer(cell.width);
    data.key("height").integer(cell.height);
    data.end_object();
}

//   One row of the properties panel: which cell it is, the number it shows, the words beside it and (for a pose cell)
//   whether it can be typed into.
void write_a_cell_row(OperatorData &data, const PropertiesPanel::Cell &cell, bool with_enabled_bit) {
    data.begin_object();
    data.key("component").text(cell.component);
    data.key("value").number(cell.value);
    data.key("text").text(cell.text);
    if (with_enabled_bit)
        data.key("enabled").truth(cell.enabled);
    data.end_object();
}

//   The properties panel's own cells: which of its four pages it shows, the seven pose rows with the one bit that says
//   whether a row can be typed into, the two lines it prints, the camera's numbers, the IK switch cell the selection is
//   the goal of with the frames that carry its chain's record, and the sentence the last field call refused with.
void write_properties_panel(OperatorData &data, const PropertiesPanel::LiveFields &live) {
    data.key("visible").begin_object();
    data.key("bone").truth(live.visible.bone);
    data.key("transform").truth(live.visible.transform);
    data.key("morph").truth(live.visible.morph);
    data.key("camera").truth(live.visible.camera);
    data.end_object();
    data.key("rows").integer(static_cast<long long>(live.values.size()));
    data.key("values").begin_array();
    for (const PropertiesPanel::Cell &cell : live.values)
        write_a_cell_row(data, cell, true);
    data.end_array();
    data.key("pose_line").text(live.pose_line);
    data.key("morph").begin_object();
    data.key("name").text(live.morph);
    data.key("weight").number(live.morph_weight);
    data.key("enabled").truth(live.morph_enabled);
    data.key("text").text(live.morph_text);
    data.end_object();
    data.key("camera").begin_object();
    data.key("line").text(live.camera_line);
    data.key("perspective").truth(live.camera_perspective);
    data.key("values").begin_array();
    for (const PropertiesPanel::Cell &cell : live.camera_values)
        write_a_cell_row(data, cell, false);
    data.end_array();
    data.end_object();
    data.key("ik_switch").begin_object();
    data.key("shown").truth(live.ik_shown);
    data.key("chain").text(live.ik_chain);
    data.key("bone").text(live.ik_bone);
    data.key("driven").truth(live.ik_driven);
    data.key("frame").integer(static_cast<long long>(live.ik_frame));
    data.key("state").text(live.ik_state);
    data.key("frames").begin_array();
    for (const auto frame : live.ik_frames)
        data.integer(static_cast<long long>(frame));
    data.end_array();
    data.key("records").text(live.ik_records);
    data.end_object();
    data.key("external_parent").begin_object();
    data.key("shown").truth(live.external_parent_shown);
    data.key("node").text(live.external_parent_node);
    data.key("model").text(live.external_parent_model_identity);
    data.key("frame").integer(static_cast<long long>(live.external_parent_frame));
    data.key("state").text(live.external_parent_state);
    data.key("text").text(live.external_parent_text);
    data.key("frames").begin_array();
    for (const auto frame : live.external_parent_frames)
        data.integer(static_cast<long long>(frame));
    data.end_array();
    data.key("records").text(live.external_parent_records);
    data.key("models").begin_array();
    for (const TargetCandidate &model : live.external_parent_models) {
        data.begin_object();
        data.key("model").text(model.model);
        data.key("label").text(model.label);
        data.end_object();
    }
    data.end_array();
    data.key("bones").begin_array();
    for (const std::string &bone : live.external_parent_bones)
        data.text(bone);
    data.end_array();
    data.key("model_chosen").text(live.external_parent_model);
    data.key("bone_chosen").text(live.external_parent_bone);
    data.end_object();
    data.key("problem").text(live.problem);
}

PropertiesPanel::LiveFields live_fields_with_a_row() {
    PropertiesPanel::LiveFields live;
    live.values.push_back(PropertiesPanel::Cell{});
    live.camera_values.push_back(PropertiesPanel::Cell{});
    return live;
}

//   One cell of the properties panel as the window draws it: the component it belongs to and the box it stands on. The
//   panel's own reading says what a cell holds; this says where a hand has to go to reach it.
struct CellBox {
    std::string component;
    bool visible = false;
    int x = 0;
    int y = 0;
    int width = 0;
    int height = 0;
};

//   Where the properties panel stands and how far it is scrolled: its viewport, the content inside it, the bar that
//   scrolls it and the cells that content carries. A wheel or a press is aimed with these pixels, so they are read off
//   the items the scene built and never worked out a second time here.
struct PropertiesScroll {
    int x = 0;
    int y = 0;
    int width = 0;
    int height = 0;
    int content_y = 0;
    int content_height = 0;
    bool bar_visible = false;
    int bar_x = 0;
    int bar_y = 0;
    int bar_width = 0;
    int bar_height = 0;
    double bar_size = 0.0;
    double bar_position = 0.0;
    std::vector<CellBox> cells;
};

CellBox a_cell_box(const std::string &component, const QQuickItem &item) {
    CellBox box;
    box.component = component;
    box.visible = item.isVisible();
    const QPointF corner = item.mapToScene(QPointF(0.0, 0.0));
    box.x = static_cast<int>(corner.x());
    box.y = static_cast<int>(corner.y());
    box.width = static_cast<int>(item.width());
    box.height = static_cast<int>(item.height());
    return box;
}

PropertiesScroll properties_scroll_of(const MainWindow &window) {
    PropertiesScroll scroll;
    QQuickItem *body = qobject_cast<QQuickItem *>(window.widget_named(PropertiesPanel::body_object_name()));
    if (body == nullptr)
        return scroll;
    polish_a_tree(body);
    polish_the_chain_above(body);
    const QPointF corner = body->mapToScene(QPointF(0.0, 0.0));
    scroll.x = static_cast<int>(corner.x());
    scroll.y = static_cast<int>(corner.y());
    scroll.width = static_cast<int>(body->width());
    scroll.height = static_cast<int>(body->height());
    if (QQuickItem *content = body->property("contentItem").value<QQuickItem *>()) {
        scroll.content_y = static_cast<int>(std::lround(content->property("contentY").toDouble()));
        scroll.content_height = static_cast<int>(std::lround(content->property("contentHeight").toDouble()));
    }
    const QQuickItem *bar = qobject_cast<QQuickItem *>(window.widget_named(PropertiesPanel::scroll_bar_name()));
    if (bar != nullptr) {
        scroll.bar_visible = bar->isVisible();
        const QPointF bar_corner = bar->mapToScene(QPointF(0.0, 0.0));
        scroll.bar_x = static_cast<int>(bar_corner.x());
        scroll.bar_y = static_cast<int>(bar_corner.y());
        scroll.bar_width = static_cast<int>(bar->width());
        scroll.bar_height = static_cast<int>(bar->height());
        scroll.bar_size = bar->property("size").toDouble();
        scroll.bar_position = bar->property("position").toDouble();
    }
    for (const std::string &component : PropertiesPanel::components()) {
        const QQuickItem *cell =
            qobject_cast<QQuickItem *>(window.widget_named(PropertiesPanel::field_object_name(component)));
        if (cell != nullptr)
            scroll.cells.push_back(a_cell_box(component, *cell));
    }
    return scroll;
}

void write_properties_scroll(OperatorData &data, const PropertiesScroll &scroll) {
    data.key("x").integer(scroll.x);
    data.key("y").integer(scroll.y);
    data.key("width").integer(scroll.width);
    data.key("height").integer(scroll.height);
    data.key("content_y").integer(scroll.content_y);
    data.key("content_height").integer(scroll.content_height);
    data.key("bar").begin_object();
    data.key("visible").truth(scroll.bar_visible);
    data.key("x").integer(scroll.bar_x);
    data.key("y").integer(scroll.bar_y);
    data.key("width").integer(scroll.bar_width);
    data.key("height").integer(scroll.bar_height);
    data.key("size").number(scroll.bar_size);
    data.key("position").number(scroll.bar_position);
    data.end_object();
    data.key("cells").begin_array();
    for (const CellBox &cell : scroll.cells) {
        data.begin_object();
        data.key("component").text(cell.component);
        data.key("visible").truth(cell.visible);
        data.key("x").integer(cell.x);
        data.key("y").integer(cell.y);
        data.key("width").integer(cell.width);
        data.key("height").integer(cell.height);
        data.end_object();
    }
    data.end_array();
}

//   The time view's own cells: the frames it spans, the rows it shows, and the three window-private cells it is scrolled
//   and zoomed by.
struct TimeViewCells {
    long long frame = 0;
    long long start_frame = 0;
    long long end_frame = 0;
    long long rows = 0;
    std::string filter;
    long long zoom = 0;
    long long scroll_frame = 0;
    long long scroll_row = 0;
    long long line_x = 0;
};

void write_time_view_cells(OperatorData &data, const TimeViewCells &cells) {
    data.key("frame").integer(cells.frame);
    data.key("start_frame").integer(cells.start_frame);
    data.key("end_frame").integer(cells.end_frame);
    data.key("rows").integer(cells.rows);
    data.key("filter").text(cells.filter);
    data.key("zoom").integer(cells.zoom);
    data.key("scroll_frame").integer(cells.scroll_frame);
    data.key("scroll_row").integer(cells.scroll_row);
    data.key("line_x").integer(cells.line_x);
}

TimeViewCells time_view_cells_of(const TimeView &view) {
    const TimeView::Display display = view.display();
    TimeViewCells cells;
    cells.frame = view.frame();
    cells.start_frame = view.start_frame();
    cells.end_frame = view.end_frame();
    cells.rows = static_cast<long long>(view.drawn_count());
    cells.filter = row_filter_name(display.filter);
    cells.zoom = display.px_per_frame;
    cells.scroll_frame = display.scroll_frame;
    cells.scroll_row = display.scroll_row;
    cells.line_x = view.line_x();
    return cells;
}

//   The console panel's own cells: the text it has appended and how many lines its own input let through. The count is
//   the panel's door and not the operator's, so a line that only reached the operator is in the text and not in it.
struct ConsoleCells {
    std::string output;
    long long lines = 0;
};

void write_console_cells(OperatorData &data, const ConsoleCells &cells) {
    data.key("output").text(cells.output);
    data.key("lines").integer(cells.lines);
}

//   One key item this window carries, and whether this window has it at all.
struct KeyWidgetFacts {
    std::string name;
    std::string what;
    bool present = false;
};

void write_key_widgets(OperatorData &data, const std::vector<KeyWidgetFacts> &widgets) {
    data.begin_array();
    for (const KeyWidgetFacts &one : widgets) {
        data.begin_object();
        data.key("name").text(one.name);
        data.key("what").text(one.what);
        data.key("present").truth(one.present);
        data.end_object();
    }
    data.end_array();
}

//   What this window can do: the key items it carries, the languages it speaks and the calls this build registers. It
//   is the window's own tree read once.
void write_capability_data(OperatorData &data, const std::vector<KeyWidgetFacts> &widgets,
                           const std::vector<std::string> &languages, const std::vector<std::string> &calls) {
    data.key("widgets");
    write_key_widgets(data, widgets);
    data.key("languages").begin_array();
    for (const std::string &one : languages)
        data.text(one);
    data.end_array();
    data.key("operators").integer(static_cast<long long>(calls.size()));
    data.key("calls").begin_array();
    for (const std::string &one : calls)
        data.text(one);
    data.end_array();
}

//   This window, read now: what it is called, whether it is shown, how big it is, what holds the focus and what it
//   draws with.
struct WindowFacts {
    std::string name;
    std::string title;
    bool visible = false;
    long long width = 0;
    long long height = 0;
    std::string focus;
    bool has_window = false;
    std::string platform;
    std::string backend;
    long long viewport_width = 0;
    long long viewport_height = 0;
    long long time_view_height = 0;
};

void write_window_data(OperatorData &data, const WindowFacts &facts) {
    data.key("name").text(facts.name);
    data.key("title").text(facts.title);
    data.key("visible").truth(facts.visible);
    data.key("width").integer(facts.width);
    data.key("height").integer(facts.height);
    data.key("focus").text(facts.focus);
    data.key("has_window").truth(facts.has_window);
    data.key("platform").text(facts.platform);
    data.key("backend").text(facts.backend);
    data.key("viewport_width").integer(facts.viewport_width);
    data.key("viewport_height").integer(facts.viewport_height);
    data.key("time_view_height").integer(facts.time_view_height);
}

//   One dock's close: which dock, which panel it is, how it was closed, the panel cells on both sides of it and the
//   counters of the close.
struct DockCloseFacts {
    std::string dock;
    std::string panel;
    bool was_visible = false;
    long long closes_before = 0;
    long long closes_after = 0;
    bool visible = false;
    session::AppViewFlags before;
    session::AppViewFlags after;
};

void write_dock_close_data(OperatorData &data, const DockCloseFacts &facts) {
    data.key("dock").text(facts.dock);
    data.key("panel").text(facts.panel);
    data.key("how").text("button");
    data.key("was_visible").truth(facts.was_visible);
    data.key("closes_before").integer(facts.closes_before);
    data.key("closes_after").integer(facts.closes_after);
    data.key("visible").truth(facts.visible);
    data.key("before").begin_object();
    write_panel_switches(data, facts.before);
    data.end_object();
    data.key("after").begin_object();
    write_panel_switches(data, facts.after);
    data.end_object();
}

//   One key pressed into the window: the press, the focus it found and left, the row of the key table it is bound by,
//   the call it landed on and whether the item that holds the keyboard took it.
struct KeyPressFacts {
    std::string key;
    std::string focus_before;
    std::string focus_after;
    bool bound = false;
    std::string lands_on;
    std::string landed;
    bool accepted = false;
};

void write_key_press_data(OperatorData &data, const KeyPressFacts &facts) {
    data.key("key").text(facts.key);
    data.key("focus_before").text(facts.focus_before);
    data.key("focus_after").text(facts.focus_after);
    data.key("bound").truth(facts.bound);
    data.key("lands_on").text(facts.lands_on);
    data.key("landed").text(facts.landed);
    data.key("accepted").truth(facts.accepted);
}

//   The four phases a pointer of this window can be in, as the declaration's value list spells them.
std::string phase_values(std::string_view separator) {
    TextBuilder values;
    operators::write_joined(values, kViewPointerPhaseNames, std::size(kViewPointerPhaseNames), separator);
    return values.take();
}

Qt::MouseButton a_mouse_button(ViewPointerButton button) {
    if (button == ViewPointerButton::Middle)
        return Qt::MiddleButton;
    if (button == ViewPointerButton::Right)
        return Qt::RightButton;
    return Qt::LeftButton;
}

//   One pointer event handed to the item tree: the item it landed on, the pixel it stood on in both spellings, where
//   the keyboard stands after it, and the shape the pointer carries there.
struct WindowPointerFacts {
    bool on_an_item = false;
    std::string item;
    double x = 0.0;
    double y = 0.0;
    long long device_x = 0;
    long long device_y = 0;
    std::string focus;
    std::string cursor;
};

void write_window_pointer_data(OperatorData &data, const WindowPointerFacts &facts) {
    data.key("item");
    if (facts.on_an_item)
        data.text(facts.item);
    else
        data.null();
    data.key("x").number(facts.x);
    data.key("y").number(facts.y);
    data.key("device_x").integer(facts.device_x);
    data.key("device_y").integer(facts.device_y);
    data.key("focus").text(facts.focus);
    data.key("cursor").text(facts.cursor);
}

}

//   The three calls this window owes its own scene: the shot of it, the end of it, and one panel's close button pressed
//   by a script. The rest of this surface (the window reading, the widgets roster, the keyboard, the menu rows) arrives
//   with the ticket that answers for it; these three are here because a walk of this window cannot take a picture of
//   itself, end itself, or prove where a close lands without them.
void register_window_calls() {
    add_operator(a_visible_call_with_data(
        "screenshot",
        {
            {"path", true, "where to write the PNG of the whole window", "", operators::ParamType::Text},
        },
        "grab the whole window and write it as a PNG: the answer names the size, the colours and the byte count of"
        " what it wrote",
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_picture_file_data(data, ManifestEntry{"window_screenshot", std::string(), std::string(), 0}, 0, 0);
        },
        [](const Params &params, OperatorData data, const EditData &, const session::View &,
           const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("screenshot", answer);
            if (window == nullptr)
                return answer;
            const std::string path{operators::param_text(params, "path")};
            if (path.empty()) {
                answer.refuse("screenshot: refusing: the path is empty; nothing was written");
                return answer;
            }
            QQuickWindow *quick_window = window->window();
            if (quick_window == nullptr) {
                answer.refuse("screenshot: refusing: this run has no window on a display; nothing was written");
                return answer;
            }
            //   The scene draws into its own render target, so the grab is asked of the window itself: what comes back
            //   is the whole window at the device pixels this display gives it, the picture and the controls together.
            const QImage shot = quick_window->grabWindow();
            if (shot.isNull() || !shot.save(QString::fromStdString(path), "PNG")) {
                answer.refuse(TextBuilder()
                                  .literal("screenshot: refusing: '")
                                  .literal(path)
                                  .literal("' cannot be written as a PNG; nothing was written"));
                return answer;
            }
            ManifestEntry file;
            std::string why;
            if (!make_entry("window_screenshot", path, &file, &why)) {
                answer.refuse(TextBuilder()
                                  .literal("screenshot: refusing: the PNG on disk cannot be read back (")
                                  .literal(path)
                                  .literal(": ")
                                  .literal(why)
                                  .literal("); nothing was read"));
                return answer;
            }
            write_picture_file_data(data, file, shot.width(), shot.height());
            return answer;
        }));

    //   The declaration is what a script reads, and the sentence a person reads has no business differing between the
    //   two windows. The implementation is this window's: the close it presses waits for the scope it was asked in.
    add_operator(a_call_with_data(
        "dock_close",
        "close one dock the way its title bar's close button does, and answer the panel cells before and after it",
        {
            {"dock", true,
             "which dock to close by its title bar (one name per dock: the structure view, the properties, the help"
             " text and the console)",
             MainWindow::dock_names_text(","), operators::ParamType::Text},
        },
        [](io::DataSink &sink) {
            OperatorData data(sink);
            DockCloseFacts facts;
            write_dock_close_data(data, facts);
        },
        [](const Params &params, OperatorData data, const EditData &, const session::View &view,
           const session::EditStack &) {
            //   The write face this row declares is the view's: the cell that really moves is written by the
            //   switch_panel call the close waits for, and this answer hands the view back untouched.
            AnswerWith<session::View> answer = a_view_write(view);
            MainWindow *window = window_or_nothing("dock_close", answer);
            if (window == nullptr)
                return answer;
            const std::string name{operators::param_text(params, "dock")};
            session::AppPanel cell = session::AppPanel::Console;
            if (!MainWindow::dock_named(name, &cell)) {
                answer.refuse(TextBuilder()
                                  .literal("dock_close: refusing: this window carries no dock named '")
                                  .literal(name)
                                  .literal("' (")
                                  .literal(MainWindow::dock_names_text(", "))
                                  .literal("); nothing was done"));
                return answer;
            }
            DockCloseFacts facts;
            facts.dock = name;
            facts.panel = session::app_panel_name(cell);
            facts.was_visible = window->pane_is_shown(cell);
            facts.closes_before = window->closes_of(cell);
            window->close_panel(QString::fromStdString(name));
            facts.closes_after = window->closes_of(cell);
            facts.visible = window->pane_is_shown(cell);
            facts.before = view.panels();
            facts.after = window->session().view().panels();
            write_dock_close_data(data, facts);
            return answer;
        }));

    //   This window, read now. The two geometry cells are the viewport item's own canvas and the time view item's
    //   height, because the items that draw are the ones that know how big they are; the title is the cell the publish
    //   wrote, because a title this window worked out twice would be two sources of one fact.
    add_operator(a_visible_call_with_data(
        "window", {},
        "this window, read now: its title, whether it is shown, its size, what holds the focus and what it draws with",
        [](io::DataSink &sink) {
            OperatorData data(sink);
            WindowFacts facts;
            facts.name = MainWindow::kTheWindowName;
            write_window_data(data, facts);
        },
        [](const Params &, OperatorData data, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("window", answer);
            if (window == nullptr)
                return answer;
            const QQuickWindow *scene = window->window();
            std::string refusal;
            const ViewportSite canvas = canvas_of_window(&refusal);
            WindowFacts facts;
            facts.name = MainWindow::kTheWindowName;
            facts.title = window->title_text().toStdString();
            facts.visible = scene != nullptr && scene->isVisible();
            facts.width = scene != nullptr ? scene->width() : 0;
            facts.height = scene != nullptr ? scene->height() : 0;
            facts.focus = window->focus_name();
            facts.has_window = QGuiApplication::platformName() != QString::fromUtf8("offscreen");
            facts.platform = QGuiApplication::platformName().toStdString();
            //   The api the scene graph really uses, not the one this run asked for: the two are the same one or the
            //   pin did not take, and that has to be readable.
            facts.backend = scene != nullptr ? scene_graph_api_name(QQuickWindow::graphicsApi()) : "none";
            facts.viewport_width = canvas.width;
            facts.viewport_height = canvas.height;
            facts.time_view_height = window->pane_pixels(session::AppPanel::Timeline);
            write_window_data(data, facts);
            return answer;
        }));

    //   The panels read here are the ones the window published, not a second reading of the session: every cell of this
    //   answer is off the panels as they stand, which the publish is what keeps equal to the session.
    add_operator(a_call_with_data(
        "widgets",
        "what the widgets of this window hold right now: the properties panel's four pages and every row with whether"
        " it can be typed into, the two lines it prints, its camera's numbers and the sentence its last field call"
        " refused with, the external parent cell with the two lists its dropdowns stand on, where that panel stands and"
        " how far it is scrolled (its viewport, its content, the bar and every cell's box), the curve of the main"
        " selected key (its channels, its four numbers, where its page, plot and"
        " cells stand in the window, its handles and its cursor point), the time view's frame, zoom, scroll and row"
        " filter, the console panel's output and how many lines it let through, and the roster of the key widgets the"
        " window carries. It reads no picture and walks no beat",
        {},
        [](io::DataSink &sink) {
            OperatorData data(sink);
            data.key("refreshes").integer(0);
            data.key("main_key_row").text(std::string());
            data.key("main_key_frame").integer(0);
            data.key("properties").begin_object();
            write_properties_panel(data, live_fields_with_a_row());
            data.end_object();
            data.key("properties_scroll").begin_object();
            write_properties_scroll(data, PropertiesScroll{});
            data.end_object();
            CurveSection sample;
            CurveReading reading;
            reading.visible = true;
            reading.subject = CurveSubject::Bone;
            reading.channels = 1;
            reading.curves[0].name = "translation_x";
            sample.show_reading(reading);
            CurveGeometry geometry;
            geometry.channels.push_back(CurveBox{});
            geometry.cells.push_back(CurveCellBox{"curve_x1", CurveBox{}});
            data.key("curve").begin_object();
            write_curve_data(data, sample, geometry);
            data.end_object();
            data.key("time_view").begin_object();
            write_time_view_cells(data, TimeViewCells{});
            data.end_object();
            data.key("console").begin_object();
            write_console_cells(data, ConsoleCells{});
            data.end_object();
            data.key("roster").begin_array();
            write_widget_cell(data, WidgetCell{});
            data.end_array();
        },
        [](const Params &, OperatorData data, const EditData &, const session::View &view, const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("widgets", answer);
            if (window == nullptr)
                return answer;
            data.key("refreshes").integer(window->refreshes());
            const session::SelectedKey main_key = view.selection().keys.main();
            data.key("main_key_row").text(main_key.row.text());
            data.key("main_key_frame").integer(main_key.frame);
            data.key("properties");
            if (window->properties() != nullptr) {
                data.begin_object();
                write_properties_panel(data, window->properties()->live_fields());
                data.end_object();
            } else {
                data.null();
            }
            data.key("properties_scroll").begin_object();
            write_properties_scroll(data, properties_scroll_of(*window));
            data.end_object();
            data.key("time_view");
            if (window->time_view() != nullptr) {
                data.begin_object();
                write_time_view_cells(data, time_view_cells_of(*window->time_view()));
                data.end_object();
            } else {
                data.null();
            }
            data.key("console");
            if (window->console() != nullptr) {
                ConsoleCells cells;
                cells.output = window->console()->output_text();
                cells.lines = window->console()->lines();
                data.begin_object();
                write_console_cells(data, cells);
                data.end_object();
            } else {
                data.null();
            }
            data.key("curve").begin_object();
            if (window->curve() != nullptr) {
                write_curve_data(data, *window->curve(), curve_geometry_of(*window, *window->curve()));
            } else {
                const CurveSection none;
                write_curve_data(data, none, CurveGeometry{});
            }
            data.end_object();
            data.key("roster").begin_array();
            for (const KeyWidget &key : key_widgets()) {
                QObject *item = window->widget_named(key.name);
                if (item == nullptr)
                    continue;
                write_widget_cell(data, a_widget_cell(key.name, *item));
            }
            data.end_array();
            return answer;
        }));

    //   The one name the old front end's scripts call after a write: it forces a publish and the publish says only what
    //   moved. A window that already holds the session is told nothing at all, and the count is the same count the
    //   widgets reading answers with.
    add_operator(a_visible_call_with_data(
        "refresh_widgets", {}, "force one publish of this window and answer how many it has made",
        [](io::DataSink &sink) {
            OperatorData data(sink);
            data.key("refreshes").integer(0);
            data.key("status").text(std::string());
        },
        [](const Params &, OperatorData data, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("refresh_widgets", answer);
            if (window == nullptr)
                return answer;
            window->catch_up();
            data.key("refreshes").integer(window->refreshes());
            data.key("status").text(window->status_text());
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
        [](io::DataSink &sink) {
            OperatorData data(sink);
            data.key("focus").text(std::string());
        },
        [](const Params &params, OperatorData data, const EditData &, const session::View &,
           const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("window_focus", answer);
            if (window == nullptr)
                return answer;
            const std::string name{operators::param_text(params, "widget")};
            std::string problem;
            if (!window->set_focus_to(name, &problem)) {
                answer.refuse(
                    TextBuilder().literal("window_focus: refusing: ").literal(problem).literal("; nothing was done"));
                return answer;
            }
            data.key("focus").text(window->focus_name());
            return answer;
        }));

    add_operator(a_call_with_data(
        "capability_table",
        "what this window can do: the widgets it carries, the languages it speaks and the operators it registers", {},
        [](io::DataSink &sink) {
            OperatorData data(sink);
            std::vector<KeyWidgetFacts> widgets(1);
            write_capability_data(data, widgets, supported_languages(), operators::Registry::instance().names());
        },
        [](const Params &, OperatorData data, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("capability_table", answer);
            if (window == nullptr)
                return answer;
            std::vector<KeyWidgetFacts> widgets;
            for (const KeyWidget &key : key_widgets()) {
                KeyWidgetFacts one;
                one.name = key.name;
                one.what = key.what;
                one.present = window->widget_named(key.name) != nullptr;
                widgets.push_back(std::move(one));
            }
            write_capability_data(data, widgets, supported_languages(), operators::Registry::instance().names());
            return answer;
        }));

    //   One press handed to the item that holds the keyboard, and the answer says where it went and whether that item
    //   took it. This call names no meaning of its own: which combination does what is the window's key entry, and it
    //   answers no row of that table yet, so both cells that would name one are empty.
    add_operator(a_visible_call_with_data(
        "window_key",
        {
            {"key", true,
             "which key to press, by name (a single letter, or one of the named keys the refusal"
             " lists)",
             "", operators::ParamType::Text},
            {"ctrl", false, "true = the control key is held down with this press", "true,false",
             operators::ParamType::Switch},
            {"shift", false, "true = the shift key is held down with this press", "true,false",
             operators::ParamType::Switch},
            {"alt", false, "true = the alt key is held down with this press", "true,false",
             operators::ParamType::Switch},
        },
        "press one key with the modifiers held and answer the widget it landed on",
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_key_press_data(data, KeyPressFacts{});
        },
        [](const Params &params, OperatorData data, const EditData &, const session::View &,
           const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("window_key", answer);
            if (window == nullptr)
                return answer;
            const std::string name{operators::param_text(params, "key")};
            int key = 0;
            if (!key_named(name, &key)) {
                answer.refuse(TextBuilder()
                                  .literal("window_key: refusing: '")
                                  .literal(name)
                                  .literal("' is not a key this call can press (")
                                  .literal(key_names_text())
                                  .literal("); nothing was done"));
                return answer;
            }
            QQuickWindow *quick_window = window->window();
            if (quick_window == nullptr) {
                answer.refuse("window_key: refusing: this run has no window on a display to hand the key to;"
                              " nothing was done");
                return answer;
            }
            const bool ctrl = operators::param_switch(params, "ctrl");
            const bool shift = operators::param_switch(params, "shift");
            const bool alt = operators::param_switch(params, "alt");
            Qt::KeyboardModifiers modifiers;
            if (ctrl)
                modifiers |= Qt::ControlModifier;
            if (shift)
                modifiers |= Qt::ShiftModifier;
            if (alt)
                modifiers |= Qt::AltModifier;
            KeyPressFacts facts;
            facts.key = name;
            facts.focus_before = window->focus_name();
            const std::string command_before = window->last_answer_command();
            //   The press goes to the window, not to the item that holds the keyboard: the window's own delivery (the
            //   focused item first, then up the item chain) is the one a real key takes, so a call is a stand-in for a
            //   press and never a side road around it.
            QKeyEvent press(QEvent::KeyPress, key, modifiers, typed_text_of(key, shift));
            QCoreApplication::sendEvent(quick_window, &press);
            //   The two cells below read the window's one key table, not what this press happened to do: a combination
            //   the table names is bound whether or not the item that holds the keyboard took the press for itself.
            const KeyRow *row = find_a_key_row(key, ctrl, shift, alt);
            facts.focus_after = window->focus_name();
            facts.bound = row != nullptr;
            facts.lands_on = row != nullptr ? landing_name(*row) : std::string();
            facts.landed =
                command_before == window->last_answer_command() ? std::string() : window->last_answer_command();
            facts.accepted = press.isAccepted();
            write_key_press_data(data, facts);
            return answer;
        }));

    //   The one door a script has to the item tree this window carries: the event is built at a window pixel and handed
    //   to the window, whose own delivery finds the item a hand's press would find. No system input is sent and the
    //   desktop pointer does not move, so an unattended run can press a control without touching the machine.
    add_operator(a_visible_call_with_data(
        "window_pointer",
        {
            {"at", true, "the pixel the pointer is at, in window coordinates: two numbers, x then y, in logical pixels",
             "", operators::ParamType::Text},
            {"phase", true,
             "which phase of the pointer this is: a wheel phase turns the wheel at that pixel by 'notches' and"
             " carries no button",
             phase_values(","), operators::ParamType::Text},
            {"notches", false, "how many notches the wheel turns, positive away from the person (the wheel phase)", "",
             operators::ParamType::Integer},
            {"button", false, "which button this event is about (a move with no button held carries none)",
             pointer_button_values(","), operators::ParamType::Text},
            {"held", false, "true = that button stays down during a move", "true,false", operators::ParamType::Switch},
            {"ctrl", false, "true = the control key is held with this event", "true,false",
             operators::ParamType::Switch},
            {"shift", false, "true = the shift key is held with this event", "true,false",
             operators::ParamType::Switch},
            {"alt", false, "true = the alt key is held with this event", "true,false", operators::ParamType::Switch},
        },
        "send one real mouse event at one pixel of this window, into the item tree it carries: a press, a move, a"
        " release or a turn of the wheel; no system input is sent and the desktop pointer does not move",
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_window_pointer_data(data, WindowPointerFacts{});
        },
        [](const Params &params, OperatorData data, const EditData &, const session::View &,
           const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("window_pointer", answer);
            if (window == nullptr)
                return answer;
            QQuickWindow *scene = window->window();
            if (scene == nullptr) {
                answer.refuse("window_pointer: refusing: this run has no window on a display to hand the pointer to;"
                              " nothing was done");
                return answer;
            }
            const std::string spelling{operators::param_text(params, "at")};
            QPointF at;
            if (!a_window_point(spelling, &at)) {
                answer.refuse(TextBuilder()
                                  .literal("window_pointer: refusing: '")
                                  .literal(spelling)
                                  .literal("' is not a pixel of this window (a pixel is two numbers, x then y,"
                                           " separated by a comma); nothing was done"));
                return answer;
            }
            const std::string_view spelled_button{operators::param_text(params, "button")};
            ViewPointerButton named = ViewPointerButton::Left;
            if (!spelled_button.empty() && !view_pointer_button_from(spelled_button, &named)) {
                answer.refuse(TextBuilder()
                                  .literal("window_pointer: refusing: '")
                                  .literal(spelled_button)
                                  .literal("' is not a button of a mouse (")
                                  .literal(pointer_button_values(", "))
                                  .literal("); nothing was done"));
                return answer;
            }
            const Qt::MouseButton button = a_mouse_button(named);
            const std::string_view spelled_phase{operators::param_text(params, "phase")};
            ViewPointerPhase phase = ViewPointerPhase::Press;
            if (!view_pointer_phase_from(spelled_phase, &phase)) {
                answer.refuse(TextBuilder()
                                  .literal("window_pointer: refusing: '")
                                  .literal(spelled_phase)
                                  .literal("' is not a phase of a pointer (")
                                  .literal(phase_values(", "))
                                  .literal("); nothing was done"));
                return answer;
            }
            QEvent::Type type = QEvent::MouseMove;
            Qt::MouseButton event_button = Qt::NoButton;
            Qt::MouseButtons held = Qt::NoButton;
            int notches = 1;
            if (phase == ViewPointerPhase::Press) {
                type = QEvent::MouseButtonPress;
                event_button = button;
                held = button;
            } else if (phase == ViewPointerPhase::Release) {
                type = QEvent::MouseButtonRelease;
                event_button = button;
            } else if (phase == ViewPointerPhase::Move) {
                if (operators::param_switch(params, "held"))
                    held = button;
            } else if (phase == ViewPointerPhase::Wheel) {
                type = QEvent::Wheel;
                if (operators::param_named(params, "notches"))
                    notches = static_cast<int>(operators::param_integer(params, "notches"));
            }
            Qt::KeyboardModifiers modifiers;
            if (operators::param_switch(params, "ctrl"))
                modifiers |= Qt::ControlModifier;
            if (operators::param_switch(params, "shift"))
                modifiers |= Qt::ShiftModifier;
            if (operators::param_switch(params, "alt"))
                modifiers |= Qt::AltModifier;
            const QPointF global(scene->mapToGlobal(at.toPoint()));
            //   The wheel carries no button and its own delta, so it is an event of its own kind: one notch is the one
            //   step a wheel's own angle delta names, which is the step the grid counts its rows in.
            QWheelEvent turning(at, global, QPoint(), QPoint(0, notches * 120), held, modifiers, Qt::NoScrollPhase,
                                false);
            std::optional<QMouseEvent> pressed;
            if (type != QEvent::Wheel)
                pressed.emplace(type, at, global, event_button, held, modifiers);
            QEvent *event = type == QEvent::Wheel ? static_cast<QEvent *>(&turning) : static_cast<QEvent *>(&*pressed);
            //   A phase is answered with the item that took it, which is the one holding the pointer after a press, the
            //   one that held it before a release, and (a move with no button down and a wheel, whose events the scene
            //   gives to no one) the item the pixel stands on.
            const QQuickItem *grabbed_before = scene->mouseGrabberItem();
            QCoreApplication::sendEvent(scene, event);
            const QQuickItem *grabbed_after = scene->mouseGrabberItem();
            const QQuickItem *landed = type == QEvent::MouseButtonPress ? grabbed_after : grabbed_before;
            if (landed == nullptr && (type == QEvent::MouseMove || type == QEvent::Wheel)) {
                const QQuickItem *content = scene->contentItem();
                if (content != nullptr && content->contains(at))
                    landed = deepest_item_at(*content, at);
            }
            const qreal ratio = scene->devicePixelRatio();
            //   The scene takes the pointer's shape from the item under it, and it takes it on a hover: a move with no
            //   button held is the event that carries one, so this call hands the scene the hover a hand would, at the
            //   same pixel, and reads the shape the window then carries.
            if (type == QEvent::MouseMove && held == Qt::NoButton) {
                QHoverEvent hover(QEvent::HoverMove, at, global, at, modifiers);
                QCoreApplication::sendEvent(scene, &hover);
            }
            WindowPointerFacts facts;
            facts.on_an_item = landed != nullptr;
            if (landed != nullptr)
                facts.item = name_of(landed);
            facts.x = at.x();
            facts.y = at.y();
            facts.device_x = static_cast<long long>(std::llround(at.x() * ratio));
            facts.device_y = static_cast<long long>(std::llround(at.y() * ratio));
            facts.focus = window->focus_name();
            facts.cursor = cursor_shape_text(scene->cursor());
            write_window_pointer_data(data, facts);
            return answer;
        }));
}

}
}
