#include "gui/palette.h"

#include "gui/selection_paint.h"

#include <QtGui/QGuiApplication>
#include <QtGui/QStyleHints>

namespace mmdm {
namespace gui {

QColor application_colour(QPalette::ColorRole role) { return QGuiApplication::palette().color(role); }

QColor application_colour(QPalette::ColorGroup group, QPalette::ColorRole role) {
    return QGuiApplication::palette().color(group, role);
}

QColor selection_fill(bool the_main_row) {
    return selection_style(the_main_row ? SelectionPaint::Main : SelectionPaint::Member).fill;
}

QColor selection_text() { return selection_style(SelectionPaint::Member).text; }

QColor row_band_colour() { return application_colour(QPalette::Base).lighter(125); }

CheckPaint check_paint() {
    CheckPaint paint;
    paint.fill = application_colour(QPalette::Accent);
    const bool the_scheme_is_dark = QGuiApplication::styleHints()->colorScheme() == Qt::ColorScheme::Dark;
    paint.text = the_scheme_is_dark ? QColor(0x00, 0x00, 0x00) : QColor(0xFF, 0xFF, 0xFF);
    return paint;
}

}
}
