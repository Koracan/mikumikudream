#pragma once

#include "operators/answer.h"
#include "operators/picture.h"
#include "operators/reading_text.h"
#include "session/view.h"

#include <string>
#include <string_view>
#include <vector>

namespace mmdm {
namespace operators {

std::vector<std::string> preview_choices();
std::string render_device_parameter_help();
std::vector<std::string> render_device_choices();
std::vector<std::string> editor_camera_gesture_choices();
std::string key_row_parameter_help();
std::string row_selection_parameter_help();
std::vector<std::string> select_mode_choices();
std::vector<std::string> panel_choices();
std::vector<std::string> render_frame_device_choices();
std::string dump_bones_format_help();
std::vector<std::string> dump_bones_format_choices();
std::vector<std::string> viewport_key_choices();
std::vector<std::string> view_pointer_phase_choices();
std::vector<std::string> view_pointer_button_choices();

}
}
