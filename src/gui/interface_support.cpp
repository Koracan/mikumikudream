#include "gui/interface_support.h"

#include "gui/viewport.h"
#include "gui/window.h"

#include "io/json_writer.h"

#include <QtCore/QPointF>
#include <QtCore/QSizeF>
#include <QtGui/QGuiApplication>
#include <QtQuick/QQuickItem>
#include <QtQuick/QQuickWindow>

#include <string>

namespace mmdm {
namespace gui {

operators::Answer a_reading(const std::string &text) {
    operators::Answer answer;
    answer.reading.shape = operators::AnswerShape::Text;
    answer.reading.text = text;
    return answer;
}

operators::Answer a_refusal(const std::string &why) {
    operators::Answer answer;
    answer.reading.shape = operators::AnswerShape::Text;
    answer.refuse(why);
    answer.reading.text = answer.refusal;
    return answer;
}

operators::AnswerWith<session::View> a_view_write(const session::View &view, const std::string &text) {
    operators::AnswerWith<session::View> answer;
    answer.view() = view;
    answer.reading.shape = operators::AnswerShape::Text;
    answer.reading.text = text;
    return answer;
}

operators::AnswerWith<session::View> a_view_refusal(const session::View &view, const std::string &why) {
    operators::AnswerWith<session::View> answer;
    answer.view() = view;
    answer.reading.shape = operators::AnswerShape::Text;
    answer.refuse(why);
    answer.reading.text = answer.refusal;
    return answer;
}

operators::AnswerWith<EditData, session::View> a_both_write(const EditData &edit, const session::View &view,
                                                            const std::string &text) {
    operators::AnswerWith<EditData, session::View> answer;
    answer.edit() = edit;
    answer.view() = view;
    answer.reading.shape = operators::AnswerShape::Text;
    answer.reading.text = text;
    return answer;
}

operators::AnswerWith<EditData, session::View> a_both_refusal(const EditData &edit, const session::View &view,
                                                              const std::string &why) {
    operators::AnswerWith<EditData, session::View> answer;
    answer.edit() = edit;
    answer.view() = view;
    answer.reading.shape = operators::AnswerShape::Text;
    answer.refuse(why);
    answer.reading.text = answer.refusal;
    return answer;
}

MainWindow *the_window_or_nothing(const std::string &name, operators::AnswerCommon &answer) {
    MainWindow *window = the_window_of_this_run();
    if (window == nullptr) {
        answer.reading.shape = operators::AnswerShape::Text;
        answer.refuse(name + ": this run has no window, so there is no widget tree to read; nothing was done");
        answer.reading.text = answer.refusal;
        return nullptr;
    }
    return window;
}

std::string reading_value_cell(const std::string &text, const char *name) {
    const std::string key = std::string("\"") + name + "\":";
    const std::size_t at = text.find(key);
    if (at == std::string::npos)
        return "null";
    std::size_t from = at + key.size();
    int depth = 0;
    for (std::size_t index = from; index < text.size(); ++index) {
        const char c = text[index];
        if (c == '{' || c == '[')
            ++depth;
        else if (c == '}' || c == ']') {
            if (depth == 0)
                return text.substr(from, index - from);
            --depth;
        } else if (c == ',' && depth == 0) {
            return text.substr(from, index - from);
        }
    }
    return text.substr(from);
}

ViewportSite the_canvas_of_the_window(std::string *refusal) {
    MainWindow *window = the_window_of_this_run();
    const Viewport *viewport = window != nullptr ? window->viewport() : nullptr;
    if (viewport == nullptr) {
        *refusal = "this run has no viewport, so a pointer stands on no pixels";
        return ViewportSite();
    }
    //   The item answers the pair, not the window: it is the one thing that knows which pixels a pointer's own
    //   coordinates are in, and a second answer in the window would be a second source of one fact.
    const QSize canvas = viewport->the_canvas();
    ViewportSite site;
    site.width = canvas.width();
    site.height = canvas.height();
    if (!site.known())
        *refusal = "this window's viewport carries no pixel pair yet (" + std::to_string(site.width) + "x" +
                   std::to_string(site.height) + ")";
    return site;
}

//   One item of the window as a roster cell: its name, the class the C++ side really sees, whether it is on screen,
//   and the pair it occupies. A popup (a menu) carries no item geometry, so its pair is zero.
std::string a_widget_cell(const std::string &name, const QObject &item) {
    bool visible = false;
    int x = 0;
    int y = 0;
    int width = 0;
    int height = 0;
    if (const QQuickItem *as_an_item = qobject_cast<const QQuickItem *>(&item)) {
        visible = as_an_item->isVisible();
        //   The corner is the scene's, because a pointer call aims with window pixels: a pair without its corner is a
        //   size and not a place.
        const QPointF corner = as_an_item->mapToScene(QPointF(0.0, 0.0));
        x = static_cast<int>(corner.x());
        y = static_cast<int>(corner.y());
        width = static_cast<int>(as_an_item->width());
        height = static_cast<int>(as_an_item->height());
    } else if (const QWindow *as_a_window = qobject_cast<const QWindow *>(&item)) {
        visible = as_a_window->isVisible();
        width = as_a_window->width();
        height = as_a_window->height();
    } else {
        visible = item.property("visible").toBool();
    }
    return std::string("{\"name\":") + json::quote(name) + ",\"class\":" + json::quote(item.metaObject()->className()) +
           ",\"visible\":" + (visible ? "true" : "false") + ",\"x\":" + std::to_string(x) +
           ",\"y\":" + std::to_string(y) + ",\"width\":" + std::to_string(width) +
           ",\"height\":" + std::to_string(height) + "}";
}

std::string a_widget_cell(const QObject &item) { return a_widget_cell(item.objectName().toStdString(), item); }

std::string a_quoted(const std::string &text) { return json::quote(text); }

std::string an_integer(long long value) { return std::to_string(value); }

}
}
