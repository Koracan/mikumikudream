#pragma once

#include "cpu_render/renderer.h"
#include "session/viewport_scene.h"

#include <string>

namespace mmdm {
namespace render {

// 参数表那一格报的闭集与缺省那个名字只有这一处。
extern const char *const kRenderDeviceNames;
extern const char *const kDefaultRenderDevice;

struct FrameImageRequest {
    const gui::ViewportScene *scene = nullptr;
    int width = 0;
    int height = 0;
    //   画什么：缺省是显示声明那一份（三项全 on），两条路各自决定它。
    cpu_render::DisplayOptions display;
    std::string device;
    std::string path;
    //   这一次怎么画：缺省 = cpu_render 那份声明自己的值。
    cpu_render::DisplayOptions display;
};

struct FrameImageOutcome {
    bool ok = false;
    // 表里没有那个渲染器：什么都没做。
    bool refused = false;
    std::string problem;
    std::string device;
    std::string renderer;
    std::string backend;
    std::string adapter;
    std::string path;
    long long bytes = 0;
    std::string sha256;
    int width = 0;
    int height = 0;
};

FrameImageOutcome render_a_frame(const FrameImageRequest &request);

}  // namespace render
}  // namespace mmdm
