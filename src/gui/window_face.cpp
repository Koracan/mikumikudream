#include "gui/window.h"

#include "gui/interface_help.h"
#include "gui/key_widgets.h"
#include "gui/keymap.h"
#include "gui/language.h"
#include "gui/scene_graph_backend.h"

#include "core/text_builder.h"
#include "io/data_sink_text.h"
#include "operators/answer.h"
#include "operators/operator.h"
#include "operators/param.h"
#include "operators/table.h"

#include <QtCore/QStringList>
#include <QtCore/QVariantMap>
#include <QtQuick/QQuickWindow>

#include <string>

namespace mmdm {
namespace gui {
namespace {

//   One pane of this window by the name its calls give it: the one table of panel names, so a name a script sends is
//   the name both roads know.
bool a_pane_of_this_window(const QString &name, session::AppPanel *out) {
    return session::app_panel_from_name(name.toStdString(), out);
}

}

QString MainWindow::focusWidget(const QString &name) {
    std::string problem;
    if (set_focus_to(name.toStdString(), &problem))
        return QString();
    return QString::fromStdString(problem.empty() ? TextBuilder()
                                                        .literal("'")
                                                        .literal(name.toStdString())
                                                        .literal("' is not an item of this window the keyboard can"
                                                                 " go to; nothing was done")
                                                        .take()
                                                  : problem);
}

QString MainWindow::focusName() const { return QString::fromStdString(focus_name()); }

int MainWindow::panePixels(const QString &panel) const {
    session::AppPanel cell = session::AppPanel::Viewport;
    return a_pane_of_this_window(panel, &cell) ? pane_pixels(cell) : 0;
}

QVariantMap MainWindow::paneExtent(const QString &panel) const {
    session::AppPanel cell = session::AppPanel::Viewport;
    if (!a_pane_of_this_window(panel, &cell))
        return QVariantMap();
    const PaneExtent extent = pane_extent(cell);
    QVariantMap facts;
    facts.insert(QStringLiteral("minimum"), extent.minimum);
    facts.insert(QStringLiteral("maximum"), extent.maximum);
    return facts;
}

QString MainWindow::putPaneAt(const QString &panel, int pixels) {
    session::AppPanel cell = session::AppPanel::Viewport;
    if (!a_pane_of_this_window(panel, &cell))
        return QString::fromStdString(TextBuilder()
                                          .literal("'")
                                          .literal(panel.toStdString())
                                          .literal("' is not a panel of this window; nothing was done")
                                          .take());
    const PaneExtent extent = pane_extent(cell);
    const int before = pane_pixels(cell);
    if (put_pane_at(cell, pixels))
        return QString();
    return QString::fromStdString(TextBuilder()
                                      .integer(pixels)
                                      .literal(" pixels is outside what the panel '")
                                      .literal(panel.toStdString())
                                      .literal("' can take right now (")
                                      .integer(extent.minimum)
                                      .literal("..")
                                      .integer(extent.maximum)
                                      .literal("; it holds ")
                                      .integer(before)
                                      .literal("); nothing was done")
                                      .take());
}

//   The language is one cell of the projection: a real code moves that cell and a code this build does not speak leaves
//   the window as it stands. The publish is the caller's, as it is for every call.
QString MainWindow::setLanguage(const QString &code) {
    Language chosen = Language::English;
    if (!a_language_is_named(code.toStdString(), &chosen))
        return QString::fromStdString(TextBuilder()
                                          .literal("'")
                                          .literal(code.toStdString())
                                          .literal("' is not a language this window speaks (")
                                          .literal(languages().join(QStringLiteral(", ")).toStdString())
                                          .literal("); nothing was done")
                                          .take());
    choose_language(chosen);
    return QString();
}

QStringList MainWindow::languages() const {
    QStringList names;
    for (const std::string &one : supported_languages())
        names.push_back(QString::fromStdString(one));
    return names;
}

QString MainWindow::languageCode() const { return QString::fromUtf8(language_code(language())); }

//   The page's text goes into the cell this window owns, and the panel it stands in is switched on by the call that owns
//   that switch: the two are one picture, and the publish that shows it is the caller's, as it is for every call.
QString MainWindow::showHelpPage(const QString &page) {
    std::string text;
    if (!a_help_page_text(page.toStdString(), &text))
        return QString::fromStdString(TextBuilder()
                                          .literal("'")
                                          .literal(page.toStdString())
                                          .literal("' is not a page this window has (")
                                          .literal(help_page_names_text(", "))
                                          .literal("); nothing was done")
                                          .take());
    (void)show_help(text);
    const std::string panel = "help";
    operators::Params params;
    operators::put_param(params, "switch_panel", operators::kPanel, panel);
    operators::put_param(params, "switch_panel", operators::kOn, true);
    operators::OperatorResult answer;
    call("switch_panel", params, answer);
    return QString();
}

QStringList MainWindow::widgetNames() const {
    QStringList names;
    for (const KeyWidget &one : key_widgets()) {
        if (widget_named(one.name) != nullptr)
            names.push_back(QString::fromUtf8(one.name));
    }
    return names;
}

QString MainWindow::graphicsApiName() const {
    return window() != nullptr ? QString::fromStdString(scene_graph_api_name(QQuickWindow::graphicsApi()))
                               : QStringLiteral("none");
}

QString MainWindow::keymapJson() const {
    io::TextSink sink;
    write_keymap_data(operators::OperatorData(sink), window());
    return QString::fromStdString(sink.take());
}

}
}
