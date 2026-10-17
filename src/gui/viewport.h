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

    //   常驻那一拍把这一批交给窗口：它触发的**下一次**真的画（render）记进 viewport_beat_present。
    //   画出去是后面那个事件循环回合里的事，所以那一格要在它真的发生的地方读（见 render）。
    void arm_beat_present() { beat_present_pending_ = true; }

    void set_rhi_policy(const RhiRequest &request, bool enforce);
    bool enforced() const { return enforce_; }
    const RhiRequest &rhi_request() const { return request_; }

    struct Report {
        bool attempted = false;         // initialize() 被调用过（= 真的走到了 RHI）
        bool ok = false;                // 后端断言 + 资源创建都成了
        bool enforced = false;          // 这一次是否 arm（失败要不要影响退出码）
        std::string line;               // 成功的一行（backend=/adapter=/env.*/scene_identity=…）
        std::string failure;            // 失败的逐条点名（可能多行）；空 = 没失败
        //   **身份**（不是内容摘要）：**最后一次上传**的那一批是哪一批（装配交过来的那一格，
        //   它自己一个字节都不算）。
        std::string identity;
        int frames = 0;                 // render() 真的跑了几帧
        std::size_t uploads = 0;        // 真的建过几次资源：每一次 = 一次上传
    };
    const Report &report() const { return report_; }
    bool resources_ready() const { return resources_ready_; }

    struct UploadRecord {
        //   这一批的**身份**（= 装配交进来的那一格）：上传这一步一个字节都不喂给 sha256。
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
        int delivery_failures = 0;   // QtEvent 投递没进 handler 的次数（必须为 0）
        GizmoOpResult press;
        GizmoOpResult move;
        GizmoOpResult release;
    };
    const GizmoEvents &gizmo_events() const { return gizmo_events_; }

    enum class GizmoMouseDelivery { Direct, QtEvent };
    void set_gizmo_mouse_delivery(GizmoMouseDelivery mode) { gizmo_delivery_ = mode; }
    GizmoMouseDelivery gizmo_mouse_delivery() const { return gizmo_delivery_; }
    const std::string &delivery_failure() const { return delivery_failure_; }

    //   控件自己那一对像素变了（用户拖窗口、任何布局重排都走这里）。装配的相机是拿**那一刻**那一对
    //   像素算出来的，所以窗口必须知道它变了：控件手上那一批的宽高比若停在旧的那一对上，同一份会话
    //   状态就会因为"布局是这一刻之前还是之后生效的"画出两种画面。
    void set_pixels_moved_callback(std::function<void()> callback) { pixels_moved_ = std::move(callback); }

    void set_view_navigation_callback(std::function<bool(const ViewNavigationEvent &)> callback) {
        view_navigation_ = std::move(callback);
    }
    bool has_view_navigation() const { return static_cast<bool>(view_navigation_); }

    struct ViewNavigationEvents {
        bool has_callback = false;
        int attempted = 0;           // 控件考虑过的鼠标 / 滚轮事件
        int events = 0;              // **真的**交给回调的（探针按它判"这一次事件走通了没有"）
        int handled = 0;             // 导航吃了的（中键 / Shift+中键 / 滚轮 / 中键松开）
        int fell_through = 0;        // 掉回拾取/操作器那条老路的（左键；或谁也不吃的键）
        int delivery_failures = 0;   // QtEvent 投递没进 handler 的次数（必须为 0）
        std::string last_failure;
        std::string last_event;      // "press:middle:shift" 那种人读形态
        std::string last_gesture;    // "orbit" / "pan" / "zoom" / "select" / "none"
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
    bool beat_present_pending_ = false;   // 常驻那一拍交下来的那一批还没画出去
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
    bool nav_shift_ = false;   // 那一次拖拽**按下时**有没有按 Shift（一次拖拽只有一个手势）
};

}  // namespace gui
}  // namespace mmdm

