#include "gui/shell.h"

#include <QtCore/QStringList>
#include <QtGui/QAction>
#include <QtWidgets/QDockWidget>
#include <QtWidgets/QLabel>
#include <QtWidgets/QMenu>
#include <QtWidgets/QMenuBar>
#include <QtWidgets/QToolButton>

#include "gui/i18n.h"

namespace mmdm::gui {

QString menu_titles(const QMainWindow &window) {
    const QMenuBar *bar = window.menuBar();
    if (bar == nullptr)
        return QString();
    QStringList titles;
    for (QAction *action : bar->actions()) {
        if (action->menu() == nullptr)
            continue;
        QString title = action->text();
        title.remove(QLatin1Char('&'));
        titles << title;
    }
    return titles.join(QLatin1Char(','));
}

QString i18n_report(const QMainWindow &window, const QString &tag) {
    const i18n::Catalog &catalog = i18n::catalog();
    const auto flat = [](QString text) {
        text.replace(QLatin1Char('\n'), QLatin1Char('|'));
        text.replace(QLatin1Char('\r'), QLatin1Char('|'));
        return QLatin1Char('"') + text + QLatin1Char('"');
    };
    const auto child_label = [&window, &flat](const char *name) {
        const QLabel *label = window.findChild<QLabel *>(QString::fromUtf8(name));
        return flat(label != nullptr ? label->text() : QString::fromUtf8("-"));
    };
    const auto child_button = [&window, &flat](const char *name) {
        const QAbstractButton *button = window.findChild<QAbstractButton *>(QString::fromUtf8(name));
        return flat(button != nullptr ? button->text() : QString::fromUtf8("-"));
    };
    const auto child_tip = [&window, &flat](const char *name) {
        const QWidget *widget = window.findChild<QWidget *>(QString::fromUtf8(name));
        return flat(widget != nullptr ? widget->toolTip() : QString::fromUtf8("-"));
    };
    const auto child_visible = [&window, &flat](const char *name) {
        const QWidget *widget = window.findChild<QWidget *>(QString::fromUtf8(name));
        return flat(widget != nullptr && widget->isVisible() ? QString::fromUtf8("1") : QString::fromUtf8("0"));
    };
    const auto dock_visible = [&window](const char *name) {
        const QDockWidget *dock = window.findChild<QDockWidget *>(QString::fromUtf8(name));
        return dock != nullptr && dock->isVisible() ? QString::fromUtf8("1") : QString::fromUtf8("0");
    };
    const auto dock_title = [&window](const char *name) {
        const QDockWidget *dock = window.findChild<QDockWidget *>(QString::fromUtf8(name));
        return dock != nullptr ? dock->windowTitle() : QString::fromUtf8("-");
    };
    QStringList action_labels;
    for (const session::AppAction &spec : session::app_actions()) {
        const QAction *action = window.findChild<QAction *>(QString::fromUtf8(spec.name));
        action_labels << (action != nullptr ? action->text() : QString::fromUtf8("-"));
    }
    const QString docks = flat(
        QStringList{dock_title("mmdm_dock_structure"), dock_title("mmdm_dock_properties"), dock_title("mmdm_dock_help")}
            .join(QLatin1Char('|')));
    const QTreeWidget *tree = window.findChild<QTreeWidget *>(QString::fromUtf8("mmdm_structure_tree"));
    const QString structure_kind = flat(
        tree != nullptr && tree->topLevelItemCount() > 0 ? tree->topLevelItem(0)->text(1) : QString::fromUtf8("-"));
    const QString panels =
        QStringList{
            QStringLiteral("properties_state=") + child_label("mmdm_properties_state"),
            QStringLiteral("properties_pose=") + child_label("mmdm_prop_pose_line"),
            QStringLiteral("time_view_range=") + child_label("mmdm_time_view_range"),
            QStringLiteral("time_view_time=") + child_label("mmdm_time_view_time"),
            QStringLiteral("time_view_data=") + child_label("mmdm_time_view_data"),
            QStringLiteral("time_view_play=") + child_button("mmdm_time_view_play"),
            QStringLiteral("time_view_play_tip=") + child_tip("mmdm_time_view_play"),
            QStringLiteral("time_view_frame_tip=") + child_tip("mmdm_time_view_frame"),
            QStringLiteral("time_view_filter=") + child_button("mmdm_time_view_filter"),
            QStringLiteral("structure_kind=") + structure_kind,
            QStringLiteral("progress_tip=") + child_tip("mmdm_progress"),
            QStringLiteral("progress_cancel=") + child_button("mmdm_progress_cancel"),
            QStringLiteral("progress_cancel_tip=") + child_tip("mmdm_progress_cancel"),
            QStringLiteral("progress_cancel_visible=") + child_visible("mmdm_progress_cancel"),
            QStringLiteral("console_dock=") + dock_title("mmdm_dock_console"),
            QStringLiteral("console_visible=") + dock_visible("mmdm_dock_console"),
        }
            .join(QLatin1Char(' '));
    const QString head =
        QString::fromUtf8(
            "[I18N] %1: language=%2 requested=%3 locale=%4 fallback=%5 catalog=%6 entries=%7 skipped=%8 notice=%9")
            .arg(tag, QString::fromUtf8(i18n::language_code(i18n::language())),
                 QString::fromStdString(i18n::language_request()), QString::fromStdString(i18n::system_locale()),
                 flat(QString::fromStdString(i18n::language_fallback())),
                 QString::fromUtf8(catalog.loaded ? "loaded" : "missing"),
                 QString::number(static_cast<qulonglong>(catalog.entries)),
                 QString::number(static_cast<qulonglong>(catalog.skipped)),
                 flat(QString::fromStdString(i18n::catalog_notice())));
    const QString titles =
        QString::fromUtf8("[I18N] %1 titles: window_title=%2 menu_titles=%3 docks=%4 "
                          "status_label=%5 action_labels=%6 panels=%7")
            .arg(tag, flat(window.windowTitle()), flat(menu_titles(window)), docks,
                 child_button("mmdm_statusbar_language"), flat(action_labels.join(QLatin1Char('|'))), panels);
    return QStringList{head, titles}.join(QLatin1Char('\n'));
}

}
