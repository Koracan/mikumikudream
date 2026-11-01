#pragma once

#include <string>
#include <vector>

namespace mmdm {

//  这一段脚本跑在这一个进程里自己那份会话上：没有窗口、不起宿主、不发布端口、不占数据根上那个后台宿主的名额。
int run_a_script_in_a_temporary_session(const std::vector<std::string> &args);

}
