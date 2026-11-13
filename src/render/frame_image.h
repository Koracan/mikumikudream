#pragma once

#include "cpu_render/renderer.h"
#include "operators_next/viewport_scene.h"

#include <string>
#include <vector>

namespace mmdm {
namespace render {

// 参数表那一格报的闭集与缺省那个名字只有这一处。
extern const char *const kRenderDeviceNames;
extern const char *const kDefaultRenderDevice;

struct FrameImageRequest {
    const session::ViewportScene *scene = nullptr;
    int width = 0;
    int height = 0;
    //   画什么：缺省是显示声明那一份（三项全 on）。两条路各自决定它：无头那一路读三个钉子，
    //   会话那一路读会话那一格。
    cpu_render::DisplayOptions display;
    std::string device;
    std::string path;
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
    //   这一版为这些图建过几次设备 / 目标 / 管线，以及资产几何真的传上设备过几张（整台宿主的一生）。
    cpu_render::RenderFacts facts;
    //   渲染器交回来的那几行（这一帧里画不出来的贴图，每材质一行）；答案把它们原样推给调用方。
    std::vector<std::string> log;
};

FrameImageOutcome render_a_frame(const FrameImageRequest &request);

} // namespace render
} // namespace mmdm
