#pragma once

#include "session/app_session.h"
#include "session/timeline.h"

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//  --pointer 的一格：探针扮的是那台机器，把一次按下 / 拖动 / 松开交给视口控件。
struct ThePointerRequest {
    std::string text;
    mmdm::session::ViewPointerPhase phase = mmdm::session::ViewPointerPhase::Press;
    mmdm::session::ViewPointerButton button = mmdm::session::ViewPointerButton::Left;
    float x = 0.0f;
    float y = 0.0f;
    bool shift = false;
    bool ctrl = false;
};

struct WindowScriptRequest {
    bool profile_given = false;
    std::string profile;
    bool script_given = false;
    std::string script_path;
    std::string script_source;
    mmdm::session::TimelineRequest session_request;
    mmdm::session::SessionFiles files;
    bool frame_given = false;
    int frame_hint = 0;
    std::vector<ThePointerRequest> pointers;
};

bool window_script_request_from(const std::vector<std::string> &argv, WindowScriptRequest *request,
                                std::string *message);

int runPythonCommand(const std::vector<std::string> &args, int argc, char **argv);

}
}
