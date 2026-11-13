#pragma once

#include "session_next/view.h"

#include <string>

namespace mmdm {
namespace cli {

//   The pair of pixels a front end with no window draws at: a session this front end births carries it in the view,
//   because the canvas is a cell of the view and a picture is drawn at the size the view it was asked for carries. It
//   is therefore part of what a picture is, and two canvases are two pictures.
constexpr int kCanvasWidth = 1280;
constexpr int kCanvasHeight = 800;

//   The view a session of this front end is born with: nothing selected, nothing in hand, export as the preview, and
//   this front end's canvas in the gesture's own cell.
session::View the_birth_view();

}
}
