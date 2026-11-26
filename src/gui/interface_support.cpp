#include "gui/interface_support.h"

#include "gui/viewport.h"
#include "gui/window.h"

#include "core/text_builder.h"

#include <QtCore/QSizeF>
#include <QtQuick/QQuickItem>
#include <QtQuick/QQuickWindow>

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

operators::AnswerWith<session::View> a_view_write(const session::View &view) {
    operators::AnswerWith<session::View> answer;
    answer.view() = view;
    return answer;
}

operators::AnswerWith<session::View> a_view_write(const session::View &view, const std::string &) {
    return a_view_write(view);
}

operators::AnswerWith<session::View> a_view_refusal(const session::View &view, const std::string &why) {
    operators::AnswerWith<session::View> answer;
    answer.view() = view;
    answer.refuse(why);
    return answer;
}

void polish_a_tree(QQuickItem *item) {
    for (QQuickItem *child : item->childItems())
        polish_a_tree(child);
    item->polish();
    item->ensurePolished();
}

void polish_the_chain_above(QQuickItem *item) {
    for (QQuickItem *one = item; one != nullptr; one = one->parentItem()) {
        one->polish();
        one->ensurePolished();
    }
}

MainWindow *window_or_nothing(const std::string &name, operators::AnswerCommon &answer) {
    MainWindow *window = window_of_this_run();
    if (window == nullptr) {
        answer.refuse(TextBuilder().literal(name).literal(
            ": this run has no window, so there is no widget tree to read; nothing was done"));
        return nullptr;
    }
    return window;
}

ViewportSite canvas_of_window(std::string *refusal) {
    MainWindow *window = window_of_this_run();
    const Viewport *viewport = window != nullptr ? window->viewport() : nullptr;
    if (viewport == nullptr) {
        *refusal = "this run has no viewport, so a pointer stands on no pixels";
        return ViewportSite();
    }
    //   The item answers the pair, not the window: it is the one thing that knows which pixels a pointer's own
    //   coordinates are in, and a second answer in the window would be a second source of one fact.
    const QSize canvas = viewport->canvas();
    ViewportSite site;
    site.width = canvas.width();
    site.height = canvas.height();
    if (!site.known())
        *refusal = TextBuilder()
                       .literal("this window's viewport carries no pixel pair yet (")
                       .integer(site.width)
                       .literal("x")
                       .integer(site.height)
                       .literal(")")
                       .take();
    return site;
}

void write_panel_switches(operators::OperatorData &data, const session::AppViewFlags &panels) {
    for (const session::AppPanel panel : session::app_panels()) {
        const bool *cell = session::panel_cell(&panels, panel);
        data.key(session::app_panel_name(panel)).truth(cell != nullptr && *cell);
    }
}

void write_output(operators::OperatorData &data, const ManifestEntry &file) {
    data.begin_object();
    data.key("role").text(file.role);
    data.key("path").text(file.path);
    data.key("bytes").integer(file.bytes);
    data.key("sha256").text(file.sha256);
    data.end_object();
}

void write_outputs(operators::OperatorData &data, const std::vector<ManifestEntry> &files) {
    data.key("outputs").begin_array();
    for (const ManifestEntry &file : files)
        write_output(data, file);
    data.end_array();
}

void write_picture_file_data(operators::OperatorData &data, const ManifestEntry &file, long long width,
                             long long height) {
    data.key("width").integer(width);
    data.key("height").integer(height);
    write_outputs(data, std::vector<ManifestEntry>{file});
}

}
}
