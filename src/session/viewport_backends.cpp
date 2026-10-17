#include "session/viewport_backends.h"

namespace mmdm {
namespace gui {

//   这一版接受的渲染后端名（小写：判定那一侧先把给出来的名字折成小写再比）。
//   加一个后端 = 这一行 + 界面层那份映射（gui/viewport_rhi.cpp 的 rhi_api_for_name）各加一条；
//   判据（tests/test_88_viewport_entries.py）读的就是这一行，帮助里那一列由它渲染。
const std::vector<std::string>& rhi_names() {
    static const std::vector<std::string> names = {"d3d11", "d3d12", "metal", "vulkan", "opengl",
                                                   "null"};
    return names;
}

}  // namespace gui
}  // namespace mmdm
