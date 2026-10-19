#pragma once

#include "session/editor_camera.h"
#include "session/gizmo_session.h"
#include "gui/viewport_rhi.h"
#include "session/viewport_scene.h"

#include <functional>

#include <QtCore/QEvent>
#include <QRhiWidget>
#include <rhi/qrhi.h>

#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

class Viewport : public QRhiWidget {
public:
    explicit Viewport(QWidget *parent = nullptr);
    ~Viewport() override;

    void set_scene(ViewportScene scene);
    const ViewportScene &scene() const { return scene_; }

    void arm_beat_present() { beat_present_pending_ = true; }

    void set_rhi_policy(const RhiRequest &request, bool enforce);
    bool enforced() const { return enforce_; }
    const RhiRequest &rhi_request() const { return request_; }

    struct Report {
        bool attempted = false;
        bool ok = false;
        bool enforced = false;
        std::string line;
        std::string failure;
        std::string identity;
        int frames = 0;
        std::size_t uploads = 0;
    };
    const Report &report() const { return report_; }
    bool resources_ready() const { return resources_ready_; }

    struct UploadRecord {
        std::string identity;
        std::size_t vertex_bytes = 0;
        std::size_t index_bytes = 0;
        std::size_t instances = 0;
        int frame = 0;
    };
    const std::vector<UploadRecord> &uploads() const { return uploads_; }
    bool scene_dirty() const { return resources_dirty_; }

    void set_gizmo_session(GizmoSession *session) { gizmo_ = session; }
    GizmoSession *gizmo_session() const { return gizmo_; }

    struct GizmoEvents {
        bool has_session = false;
        int events = 0;
        int width = 0;
        int height = 0;
        int delivery_failures = 0;
        GizmoOpResult press;
        GizmoOpResult move;
        GizmoOpResult release;
    };
    const GizmoEvents &gizmo_events() const { return gizmo_events_; }

    enum class GizmoMouseDelivery { Direct, QtEvent };
    void set_gizmo_mouse_delivery(GizmoMouseDelivery mode) { gizmo_delivery_ = mode; }
    GizmoMouseDelivery gizmo_mouse_delivery() const { return gizmo_delivery_; }
    const std::string &delivery_failure() const { return delivery_failure_; }

    void set_pixels_moved_callback(std::function<void()> callback) { pixels_moved_ = std::move(callback); }

    void set_view_navigation_callback(std::function<bool(const ViewNavigationEvent &)> callback) {
        view_navigation_ = std::move(callback);
    }
    bool has_view_navigation() const { return static_cast<bool>(view_navigation_); }

    struct ViewNavigationEvents {
        bool has_callback = false;
        int attempted = 0;
        int events = 0;
        int handled = 0;
        int fell_through = 0;
        int delivery_failures = 0;
        std::string last_failure;
        std::string last_event;
        std::string last_gesture;
    };
    const ViewNavigationEvents &view_navigation_events() const { return view_nav_events_; }

    void deliver_view_mouse(const ViewNavigationEvent &input);

    std::vector<GizmoOpResult> run_gizmo_ops(const std::vector<GizmoOp> &ops);

    void deliver_gizmo_mouse(QEvent::Type type, float x, float y, bool pressed);

protected:
    void initialize(QRhiCommandBuffer *cb) override;
    void render(QRhiCommandBuffer *cb) override;
    void releaseResources() override;
    void resizeEvent(QResizeEvent *event) override;
    void mousePressEvent(QMouseEvent *event) override;
    void mouseMoveEvent(QMouseEvent *event) override;
    void mouseReleaseEvent(QMouseEvent *event) override;
    void wheelEvent(QWheelEvent *event) override;

private:
    void reset_resources();
    bool build_resources(QRhiCommandBuffer *cb, std::string *failure);
    bool deliver_view_navigation(const ViewNavigationEvent &input);
    void deliver_view_event(QEvent *event);

    ViewportScene scene_;
    RhiRequest request_;
    bool enforce_ = false;
    Report report_;
    bool resources_ready_ = false;
    bool resources_dirty_ = true;
    bool beat_present_pending_ = false;
    std::vector<UploadRecord> uploads_;
    std::vector<QRhiBuffer *> vertex_buffers_;
    std::vector<QRhiBuffer *> index_buffers_;
    std::vector<std::uint32_t> index_counts_;
    QRhiBuffer *uniform_buffer_ = nullptr;
    QRhiShaderResourceBindings *shader_resources_ = nullptr;
    QRhiGraphicsPipeline *pipeline_ = nullptr;

    GizmoSession *gizmo_ = nullptr;
    GizmoEvents gizmo_events_;
    GizmoMouseDelivery gizmo_delivery_ = GizmoMouseDelivery::Direct;
    std::string delivery_failure_;

    std::function<void()> pixels_moved_;
    std::function<bool(const ViewNavigationEvent &)> view_navigation_;
    ViewNavigationEvents view_nav_events_;
    bool nav_dragging_ = false;
    ViewPointerButton nav_button_ = ViewPointerButton::Other;
    bool nav_shift_ = false;
};

}
}
