#pragma once

#include "gui/viewport_rhi.h"
#include "gui/viewport_scene.h"

#include <QImage>
#include <QString>

#include <string>

namespace mmdm {
namespace gui {

constexpr const char *kDefaultInstancesSpec = "1:t=12,0,0";

enum class ViewportMode { None, Dump, Render, RhiProbe };

struct ViewportArgs {
    bool requested = false;         // 命令行里真的出现了它的三个模式开关之一
    bool help = false;              // --help 优先
    bool error = false;             // 解析失败（message + exit_code）
    int exit_code = 2;
    std::string message;
    ViewportMode mode = ViewportMode::None;
    QString dump_path;              // --viewport-dump <file.json>（渲染模式也可给：把同一份数据写出来）
    QString shot_path;              // --viewport-render --viewport-shot <png>
    ViewportSceneRequest scene;     // 数据参数
    RhiRequest request;             // 后端请求（--rhi / $MMDM_RHI_BACKEND / 默认 d3d11）
};

ViewportArgs parse_viewport_args(int argc, char **argv);

std::string viewport_usage_text();

int run_viewport_mode(const ViewportArgs &args, int argc, char **argv);

struct FramebufferShot {
    bool ok = false;
    QString line;        // 成功的一条 [OK]（path/size/bytes/sha256/colors/nonblank/platform）
    QString failure;     // 失败的点名
};
FramebufferShot save_framebuffer_png(const QImage &image, const QString &path, const QString &flag);

}  // namespace gui
}  // namespace mmdm
