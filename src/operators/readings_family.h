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

struct FrameStepReport {
    FrameIndex frame = 0;
    void write(OperatorData data) const;
};

}
}
