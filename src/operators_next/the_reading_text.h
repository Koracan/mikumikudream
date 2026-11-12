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

//   What the appearance reading answers: the picture in hand, the frame and the camera it was assembled for, and
//   whether it is the version this session is at.
struct TheAppearance {
    bool attempted = false;
    bool ok = false;
    int frame = 0;
    int width = 0;
    int height = 0;
    float aspect = 0.0f;
    std::size_t vertices = 0;
    std::size_t indices = 0;
    std::string identity;
    std::string batch_sha256;
    std::string camera_matrix_sha256;
    bool is_the_session_version = false;
    std::string problem;
};

std::string the_state_text(const TheState &state);
std::string the_evidence_text(const TheEvidence &evidence);
std::string the_appearance_text(const TheAppearance &appearance);

}
}
