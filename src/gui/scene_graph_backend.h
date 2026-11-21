#pragma once

#include "gpu_render/viewport_rhi.h"

#include <QtQuick/QSGRendererInterface>

#include <string>

namespace mmdm {
namespace gui {

//   Qt's own default for the scene graph is OpenGL on Linux, and the shader packs carry SPIR-V and Direct3D 11 only,
//   so the window's backend is named by this program instead of followed. Both directions live here: the api to pin
//   before the first window exists, and the name that api reports back.
QSGRendererInterface::GraphicsApi scene_graph_api_of(RhiBackend backend);
std::string scene_graph_api_name(QSGRendererInterface::GraphicsApi api);

} // namespace gui
} // namespace mmdm
