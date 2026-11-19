#pragma once

#include <QtGui/QColor>
#include <QtGui/QPalette>

namespace mmdm {
namespace gui {

//   The colours this window paints with are the palette the platform handed this run, read at the role the old tree
//   read it at: one object, one source. The selection pair is the one colour that never came from a role, so
//   selection_paint.h stays its only home.
QColor the_application_colour(QPalette::ColorRole role);
QColor the_application_colour(QPalette::ColorGroup group, QPalette::ColorRole role);
QColor the_selection_fill(bool the_main_row);
QColor the_selection_text();

//  一个被选中的键画成什么。角色里同样没有这个颜色，selection_paint.h 是它唯一的家。
QColor the_selected_key_fill();

//   The band a timeline draws every other row in. The role the old grid read it at was AlternateBase; this window's
//   dark palette derives that role from the accent, so it is a saturated blue and not the half step above the canvas
//   the row bands are for. The band is therefore the canvas one step up, and the step is one the eye is meant to catch:
//   on a canvas this dark a hundredth of it is a single unit of 255, which reads as the canvas itself.
QColor the_row_band_colour();

//   What a checked control is painted with. The fill is the palette's Accent role: that is the role the platform's own
//   style fills a checked control from, and it is not Highlight, so the two cannot stand in for one another. The ink on
//   top is not a role at all: the style answers it with a constant of its own, black under a dark scheme and white under
//   a light one, and it is handed out here by that same rule so that no QML file carries a colour of its own.
struct CheckPaint {
    QColor fill;
    QColor text;
};

CheckPaint the_check_paint();

}
}
