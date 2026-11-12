#pragma once

#include "core/merkle.h"
#include "session/app_state.h"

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
std::string the_digest_text(const TheDigest &digest);
std::string the_timeline_text(const TheTimeline &timeline);

}
}
