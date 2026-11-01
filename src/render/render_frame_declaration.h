#pragma once

#include "operators/registry.h"

#include <string>
#include <vector>

namespace mmdm {
namespace render {

std::vector<OperatorParam> render_frame_params();

extern const char *const kRenderFrameSummary;

struct FrameImageOutcome;
std::string render_frame_answer_line(const FrameImageOutcome &outcome);

} // namespace render
} // namespace mmdm
