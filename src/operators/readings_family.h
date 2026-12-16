#pragma once

#include "core/merkle.h"
#include "operators/answer.h"
#include "operators/world.h"
#include "session/session_state.h"

#include <string>
#include <vector>

namespace mmdm {
namespace operators {

std::string digest_scope_help();
std::vector<std::string> digest_scope_names();
std::vector<std::string> digest_preview_values();

struct StateReport {
    session::SessionStateCells cells;
    Identity save_point;
    void write(OperatorData data) const;
};

struct FrameMoveReport {
    FrameIndex frame = 0;
    FrameIndex start_frame = 0;
    FrameIndex max_key_frame = 0;
    bool moved = false;
    WorldRead read;
    WorldAccount account;
    void write(OperatorData data) const;
};

struct FrameStepReport {
    FrameIndex from_frame = 0;
    long long asked_frame = 0;
    bool clamped = false;
    FrameMoveReport move;
    void write(OperatorData data) const;
};

struct StartFrameReport {
    FrameIndex start_frame = 0;
    FrameIndex frame = 0;
    bool moved = false;
    void write(OperatorData data) const;
};

}
}
