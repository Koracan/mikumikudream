#pragma once

#include <QtGui/QColor>
#include <QtGui/QPalette>

namespace mmdm {
namespace gui {

//   The colours this window paints with are the palette the platform handed this run, read at the role the old tree
//   read it at: one object, one source. The selection pair is the one colour that never came from a role, so
//   selection_paint.h stays its only home.
QColor the_application_colour(QPalette::ColorRole role);
QColor the_selection_fill(bool the_main_row);
QColor the_selection_text();

}
}
