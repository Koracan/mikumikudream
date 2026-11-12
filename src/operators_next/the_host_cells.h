#pragma once

#include "core/merkle.h"
#include "session/app_picture.h"
#include "session/gizmo_gesture.h"

#include <string>

namespace mmdm {
namespace operators {

//   The last verdict: the status of the last call and the one sentence that goes with it.
struct TheVerdict {
    std::string status;
    std::string message;
};

//   How this run runs: whether it has a window, and whether that window can draw.
struct TheRunMode {
    bool has_a_window = false;
    bool real_window = false;
};

//   Where the document was last saved: the identity of the edit data at that moment.
struct TheSavePoint {
    Identity identity;
};

//   The version a picture is: the value, the view, and what the pose of that frame was then. Every cell is one a
//   reader can compute out of the three values and the derived store, so "is this picture the session's version" is a
//   comparison and never second bookkeeping.
struct ThePictureVersion {
    Identity view;
    Identity edit;
    std::string pose;
    bool physics_advanced = false;

    bool the_same_version(const ThePictureVersion &other) const;
};

//   The picture in hand: the batch the last assembly handed over and the version it was assembled for.
struct ThePicture {
    session::AppViewport view;
    ThePictureVersion version;
};

//   The export jobs this host runs: the one in flight and the one it ran last.
struct TheExportTable {};

//   The host's cells an implementation reaches. It is the environment and not a parameter: the layers above the
//   operator layer are not protected by purity, so a reading takes the host's facts from here and its signature stays
//   the five parameters its answer is a function of.
struct TheHostCells {
    session::GizmoGesture gesture;
    TheExportTable exports;
    std::string render_device;
    TheSavePoint save_point;
    long long session_generation = 0;
    ThePicture picture;
    TheRunMode run_mode;
    TheVerdict the_verdict;
    std::string project_path;
};

//   The one instance the host installed: a call that reaches here before any host installed one reads empty cells.
const TheHostCells &the_host_cells();
//   The host installs the cells it owns and gets the one it replaced back, so a host that goes away puts that one
//   back instead of leaving a pointer to itself behind.
const TheHostCells *install_the_host_cells(const TheHostCells *cells);

}
}
