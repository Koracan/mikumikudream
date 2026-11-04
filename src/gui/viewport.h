#pragma once

#include "cpu_render/display_options.h"
#include "gui/keymap.h"
#include "session/app_session.h"
#include "session/editor_camera.h"
#include "session/gizmo_session.h"
#include "gpu_render/render_core.h"
#include "gpu_render/viewport_rhi.h"
#include "session/viewport_scene.h"

#include <functional>

#include <QtCore/QEvent>
#include <QtGui/QKeyEvent>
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

    void set_scene(session::ViewportScene scene);
    const session::ViewportScene &scene() const { return scene_; }

    //   显示声明那一份：三个开关是会话的行，控件只读，不自己留一份偏好。
    void set_display_options(const cpu_render::DisplayOptions &options);
    const cpu_render::DisplayOptions &display_options() const { return display_; }

    void arm_beat_present();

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
        //   顶点字节与索引字节仍是这一批带的**整条流**，不是真的传上去的那一段。
        std::size_t vertex_bytes = 0;
        std::size_t index_bytes = 0;
        std::size_t instances = 0;
        int frame = 0;
        //   这一拍新建了几个缓冲、传了多少字节、凭什么跳过。
        session::UploadFacts facts;
    };
    const std::vector<UploadRecord> &uploads() const { return uploads_; }
    //   骨骼叠加层那一族自己的账：画了几次、重建了几次、展开了几个顶点、两块动态缓冲多大。
    const BoneOverlayReading &overlay_reading() const { return core_.bone_overlay_reading(); }
    bool scene_dirty() const { return resources_dirty_; }

    void set_gizmo_session(session::GizmoSession *session);

    //   画出来的那两族手柄从会话来（选中骨头那条读数）：没有挂上拾取会话就一个手柄都不画，
    //   选择里做不到的那一族也不画。
    void set_handle_provider(std::function<session::GizmoHandleDrawing()> provider) {
        handle_provider_ = std::move(provider);
    }
    session::GizmoSession *gizmo_session() const { return gizmo_; }

    struct GizmoEvents {
        bool has_session = false;
        int events = 0;
        int width = 0;
        int height = 0;
        int delivery_failures = 0;
        session::GizmoOpResult press;
        session::GizmoOpResult move;
        session::GizmoOpResult release;
    };
    const GizmoEvents &gizmo_events() const { return gizmo_events_; }

    enum class GizmoMouseDelivery { Direct, QtEvent };
    void set_gizmo_mouse_delivery(GizmoMouseDelivery mode) { gizmo_delivery_ = mode; }
    GizmoMouseDelivery gizmo_mouse_delivery() const { return gizmo_delivery_; }
    const std::string &delivery_failure() const { return delivery_failure_; }

    void set_pixels_moved_callback(std::function<void()> callback) { pixels_moved_ = std::move(callback); }

    //   一条指针 / 键盘事件的结果交回窗口：状态栏、面板与重画都在窗口那一层（控件只跑状态机）。
    void set_confirm_callback(std::function<void()> callback) { confirm_ = std::move(callback); }
    void set_gizmo_outcome_callback(std::function<void(const session::GizmoOpResult &)> callback) {
        gizmo_outcome_ = std::move(callback);
    }

    void set_view_navigation_callback(std::function<bool(const session::ViewNavigationEvent &)> callback) {
        view_navigation_ = std::move(callback);
    }
    bool has_view_navigation() const { return static_cast<bool>(view_navigation_); }

    //  一条真实的指针 / 滚轮输入从这条控件出去：窗口拿它开一次算子调用，那一次调用再把这一下交回来
    //  （deliver_view_mouse / deliver_gizmo_mouse），于是手按的与探针驱动的是一串同样的调用。
    void set_pointer_callback(std::function<void(const session::ViewNavigationEvent &)> callback) {
        pointer_arrived_ = std::move(callback);
    }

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

    void deliver_view_mouse(const session::ViewNavigationEvent &input);

    std::vector<session::GizmoOpResult> run_gizmo_ops(const std::vector<session::GizmoOp> &ops);

    //  手势入口只有这一处：键位表里手势那几行（g / r、回车、Esc、三个换轴键）都落到它，它自己问会话
    //  "当前的手势目标是谁"（视口里选中的骨或控制器）。答案只报控件自己的那两格。
    struct GestureKeyAnswer {
        //  这一下之后这条手势沿着哪一根轴（空 = 视平面）。
        std::string axis;
        //  这一下把手上那条拖拽结束了。
        bool drag_ended = false;
    };
    GestureKeyAnswer the_gesture_key_arrived(GestureKey which, const std::string &axis_key);

    void deliver_gizmo_mouse(QEvent::Type type, float x, float y, bool pressed, bool ctrl = false);

  protected:
    void initialize(QRhiCommandBuffer *cb) override;
    void render(QRhiCommandBuffer *cb) override;
    void releaseResources() override;
    void resizeEvent(QResizeEvent *event) override;
    void mousePressEvent(QMouseEvent *event) override;
    void mouseMoveEvent(QMouseEvent *event) override;
    void mouseReleaseEvent(QMouseEvent *event) override;
    void wheelEvent(QWheelEvent *event) override;
    void keyPressEvent(QKeyEvent *event) override;

  private:
    void start_the_gesture(bool rotate);
    void reset_resources();
    //   这一行说的是"控件手里那一批"：它每收下一批就重写一次，不然它答的是第一帧那一刻的那一批。
    void note_the_report_line();
    bool build_resources(QRhiCommandBuffer *cb, std::string *failure);
    bool upload_the_scene(QRhiCommandBuffer *cb, std::string *failure);
    RenderCoreFrame render_core_frame();
    std::vector<RenderCoreWire> handle_wires(float to_device_pixels);
    bool deliver_view_navigation(const session::ViewNavigationEvent &input);
    void deliver_view_event(QEvent *event);
    void start_modal_gizmo(bool rotate);
    void confirm_modal_gizmo();
    void cancel_modal_gizmo();
    void report_gizmo_outcome(const session::GizmoOpResult &result);
    //  这一下指针落在这块控件自己的哪一对像素上：拾取与拖拽按次拿它，控件不把它交给任何人保管。
    ViewportSite the_site() const;

    //  一次输入的两半：手按的那一半把它交给窗口（hand_the_pointer_over），口交回来的那一半在这里落下
    //  （the_pointer_pressed / the_pointer_moved / the_pointer_released / the_wheel_turned）。
    void hand_the_pointer_over(const session::ViewNavigationEvent &input);
    bool a_drag_is_under_way() const;
    void the_pointer_pressed(QMouseEvent *event);
    void the_pointer_moved(QMouseEvent *event);
    void the_pointer_released(QMouseEvent *event);
    void the_wheel_turned(QWheelEvent *event);

    session::ViewportScene scene_;
    cpu_render::DisplayOptions display_;
    RhiRequest request_;
    bool enforce_ = false;
    Report report_;
    bool resources_ready_ = false;
    bool resources_dirty_ = true;
    bool beat_present_pending_ = false;
    long long beat_present_epoch_ = -1;
    std::vector<UploadRecord> uploads_;
    RenderCore core_; // 画法与这一批几何的 buffer 都在它手里，控件不持有第二份

    session::GizmoSession *gizmo_ = nullptr;
    std::function<session::GizmoHandleDrawing()> handle_provider_;
    GizmoEvents gizmo_events_;
    GizmoMouseDelivery gizmo_delivery_ = GizmoMouseDelivery::Direct;
    std::string delivery_failure_;
    std::function<void(const session::GizmoOpResult &)> gizmo_outcome_;
    //   回车确认：视口收下这个键（与 G / R / Esc 同一处），落笔那一条动作归窗口 —— 视口自己没有会话。
    std::function<void()> confirm_;
    bool modal_dragging_ = false;
    bool modal_rotate_ = false;
    char modal_axis_ = 0;
    float last_px_ = 0.0f;
    float last_py_ = 0.0f;

    std::function<void()> pixels_moved_;
    std::function<void(const session::ViewNavigationEvent &)> pointer_arrived_;
    //  这一下是口交回来的那一下（deliver_view_mouse / deliver_gizmo_mouse 开着它）：控件做那一次调用的事，
    //  不再把它交出去一次 —— 否则每一次真实的按下都会在那一次调用里再开一条。
    bool the_call_is_delivering_ = false;
    std::function<bool(const session::ViewNavigationEvent &)> view_navigation_;
    ViewNavigationEvents view_nav_events_;
    bool nav_dragging_ = false;
    session::ViewPointerButton nav_button_ = session::ViewPointerButton::Other;
    bool nav_shift_ = false;
};

}
}
