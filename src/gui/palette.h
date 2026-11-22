#pragma once

#include <QtGui/QColor>
#include <QtGui/QPalette>

namespace mmdm {
namespace gui {

//   The colours this window paints with are the palette the platform handed this run, read at the role the old tree
//   read it at: one object, one source. The selection pair is the one colour that never came from a role, so
//   selection_paint.h stays its only home.
QColor application_colour(QPalette::ColorRole role);
QColor application_colour(QPalette::ColorGroup group, QPalette::ColorRole role);
QColor selection_fill(bool main_row);
QColor selection_text();

//   The band a timeline draws every other row in. The role the old grid read it at was AlternateBase; this window's
//   dark palette derives that role from the accent, so it is a saturated blue and not the half step above the canvas
//   the row bands are for. The band is therefore the canvas one step up, and the step is one the eye is meant to catch:
//   on a canvas this dark a hundredth of it is a single unit of 255, which reads as the canvas itself.
QColor row_band_colour();

//   What a checked control is painted with. The fill is the palette's Accent role: that is the role the platform's own
//   style fills a checked control from, and it is not Highlight, so the two cannot stand in for one another. The ink on
//   top is not a role at all: the style answers it with a constant of its own, black under a dark scheme and white under
//   a light one, and it is handed out here by that same rule so that no QML file carries a colour of its own.
struct CheckPaint {
    QColor fill;
    QColor text;
};

CheckPaint check_paint();

//   The border a sentence about a failure is drawn with. No palette role means 'this went wrong', so the colour is a
//   constant here rather than a QML file's own; the border of an informational sentence is the palette's Mid role, and
//   the two cannot be the same one.
QColor toast_failure_border();

}
}
