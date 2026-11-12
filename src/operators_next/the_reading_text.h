#pragma once

#include "core/merkle.h"
#include "session/app_state.h"
#include "session/row_model.h"

#include <cstddef>
#include <string>

namespace mmdm {
namespace operators {

//   What the state reading answers: the cells the three values decide, plus the save point the layer's own state
//   carries beside them (the value at which the document on disk stands, and what makes the answer dirty or not).
struct TheState {
    session::AppState value;
    Identity save_point;
};

//   What the evidence reading answers: the product one model's motion encodes to right now, named by this request.
struct TheEvidence {
    std::size_t model = 0;
    std::string model_identity;
    std::size_t bones = 0;
    bool product_ok = false;
    std::size_t product_bytes = 0;
    std::string product_sha256;
    std::size_t bone_keys = 0;
    std::size_t morph_keys = 0;
    std::size_t camera_keys = 0;
    std::string problem;
};

//   What the appearance reading answers: the version this session's picture is at, computed now from the three values
//   (the value, the view's picture key, and the notebook's pose watermark of that frame). Which batch the widget holds
//   and whether that batch is this version are the interface layer's own cells: this reading answers no batch.
struct TheAppearance {
    int frame = -1;
    std::string edit_identity;
    std::string view_key;
    std::string pose_sha256;
    bool physics_advanced = false;
};

//   What an export answers: the flight this run holds (the one in flight, or the one it ran last), folded into one
//   record by its worker and read here on every call. Nothing in it is a snapshot of the three values.
struct TheExportProgress {
    bool started = false;
    bool finished = false;
    bool ok = false;
    bool cancelled = false;
    long long frames = 0;
    long long frame_first = 0;
    long long frame_last = 0;
    long long frame_total = 0;
    bool per_frame = true;
    bool monotone = true;
    long long stages = 0;
    std::string stage;
    long long stage_step = 0;
    long long stage_steps = 0;
    long long cancel_frame = 0;
    std::string product_path;
    long long product_bytes = 0;
    std::string product_sha256;
    std::string scratch;
    std::string problem;

    //   A flight that has not finished may still be winding down after a cancel: this is the one place "is a bake
    //   running right now" is computed, and it is not the same question as "was it cancelled".
    bool running() const { return started && !finished; }
};

//   What a render device call answers: the device this run is asked to draw its frames with. The cell itself is the
//   front end's, so the answer is where the name goes and this layer keeps no copy of it.
struct TheRenderDevice {
    std::string device;
};

//   What the two digest readings answer: one scope of this session's bytes reduced to the 64 hex digits of its
//   sha256, and the frame the answer is about.
struct TheDigest {
    std::string scope;
    std::string value;
    int frame = -1;
};

//   What the timeline reading answers: the span the document's own cell carries and the end derived from the keys of
//   every motion and the camera track, beside where the camera track itself ends.
struct TheTimeline {
    int start_frame = 0;
    int end_frame = 0;
    int fps = 0;
    bool end_pinned = false;
    int pinned_end = 0;
    std::size_t camera_keys = 0;
    int camera_end = -1;
};

std::string the_state_text(const TheState &state);
std::string the_evidence_text(const TheEvidence &evidence);
std::string the_appearance_text(const TheAppearance &appearance);
std::string the_export_progress_text(const TheExportProgress &progress);
//   The one sentence a log line and a refusal both read: the cells of the answer in prose, said once.
std::string the_export_progress_line(const TheExportProgress &progress);
std::string the_render_device_text(const TheRenderDevice &device);
std::string the_digest_text(const TheDigest &digest);
std::string the_timeline_text(const TheTimeline &timeline);
//   What the row model answers: the panel's rows in the order it shows them, each with its identity, its level, its
//   parent, the frames it holds a key on, and (for a morph row) whether a weight on it changes the picture.
std::string the_rows_text(const session::RowModel &rows);

}
}
