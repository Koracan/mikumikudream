#pragma once

#include "gui/entries.h"
#include "gpu_render/viewport_rhi.h"
#include "session/viewport_scene.h"

#include <QImage>
#include <QString>

#include <string>

namespace mmdm {
namespace gui {

struct ViewportArgs {
    std::string entry;
    bool refused = false;
    int exit_code = 0;
    std::string message;
    QString dump_path;
    QString shot_path;
    session::ViewportSceneRequest scene;
    RhiRequest request;
};

ViewportArgs viewport_args_from_entry(const Entry &entry, const EntryArgs &parsed);

int run_viewport_mode(const ViewportArgs &args, int argc, char **argv);

struct FramebufferShot {
    bool ok = false;
    QString line;
    QString failure;
};
FramebufferShot save_framebuffer_png(const QImage &image, const QString &path, const QString &flag);

}
}
