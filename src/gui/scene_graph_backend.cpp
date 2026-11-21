#include "gui/scene_graph_backend.h"

namespace mmdm {
namespace gui {

QSGRendererInterface::GraphicsApi scene_graph_api_of(RhiBackend backend) {
    switch (backend) {
    case RhiBackend::Direct3D11:
        return QSGRendererInterface::Direct3D11;
    case RhiBackend::Direct3D12:
        return QSGRendererInterface::Direct3D12;
    case RhiBackend::Metal:
        return QSGRendererInterface::Metal;
    case RhiBackend::Vulkan:
        return QSGRendererInterface::Vulkan;
    case RhiBackend::OpenGL:
        return QSGRendererInterface::OpenGL;
    case RhiBackend::Null:
        return QSGRendererInterface::Null;
    }
    return QSGRendererInterface::Unknown;
}

//   名字与 QRhi::backendName() 同一份词汇：窗口这一格与离屏那一行的 backend= 读起来是一件事。
std::string scene_graph_api_name(QSGRendererInterface::GraphicsApi api) {
    switch (api) {
    case QSGRendererInterface::Direct3D11:
        return "D3D11";
    case QSGRendererInterface::Direct3D12:
        return "D3D12";
    case QSGRendererInterface::Metal:
        return "Metal";
    case QSGRendererInterface::Vulkan:
        return "Vulkan";
    case QSGRendererInterface::OpenGL:
        return "OpenGL";
    case QSGRendererInterface::Null:
        return "Null";
    case QSGRendererInterface::Software:
        return "software";
    case QSGRendererInterface::Unknown:
        return "unknown";
    default:
        return "unknown";
    }
}

} // namespace gui
} // namespace mmdm
