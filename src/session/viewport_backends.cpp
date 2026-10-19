#include "session/viewport_backends.h"

namespace mmdm {
namespace gui {

const std::vector<std::string>& rhi_names() {
    static const std::vector<std::string> names = {"d3d11", "d3d12", "metal", "vulkan", "opengl",
                                                   "null"};
    return names;
}

}
}
