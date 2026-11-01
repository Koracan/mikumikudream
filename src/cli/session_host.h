#pragma once

#include <string>
#include <vector>

namespace mmdm {

//  一台没有窗口的前端装配的那块画布：借条上那一对像素就是它（后台宿主与临时会话是同一对）。
constexpr int kCanvasWidth = 1280;
constexpr int kCanvasHeight = 800;

int run_session_gesture(const std::vector<std::string> &args);

}
