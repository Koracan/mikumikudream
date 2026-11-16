#include "gui_next/palette.h"

#include "gui_next/selection_paint.h"

#include <QtGui/QGuiApplication>

namespace mmdm {
namespace gui {

QColor the_application_colour(QPalette::ColorRole role) { return QGuiApplication::palette().color(role); }

QColor the_selection_fill(bool the_main_row) {
    return selection_style(the_main_row ? SelectionPaint::Main : SelectionPaint::Member).fill;
}

QColor the_selection_text() { return selection_style(SelectionPaint::Member).text; }

QColor the_row_band_colour() { return the_application_colour(QPalette::Base).lighter(103); }

}
}
