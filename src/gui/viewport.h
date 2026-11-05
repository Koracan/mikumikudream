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

    //  一条真实的指针输入从这条控件出去：窗口拿它开一次算子调用（the_pointer_call_of 说走哪一条），
    //  那一次调用自己落到会话上，回来只把控件那几格写一遍（note_the_*）。
    void set_pointer_callback(std::function<void(const session::ViewNavigationEvent &)> callback) {
        pointer_arrived_ = std::move(callback);
    }
    //  空格是一条模态拖拽的确认，它不在键位表里（它在树与表格上是通用键），所以这条控件自己把它交出去。
    void set_key_callback(std::function<void(const std::string &key)> callback) { key_arrived_ = std::move(callback); }

    struct ViewNavigationEvents {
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

    //  一次输入的那一步落在会话上之后，把控件自己那几格交回来：控件只记自己的账（它手里没有一个会话）。
    void note_the_pointer_position(float x, float y);
    void note_the_gizmo_step(session::ViewPointerPhase phase, float x, float y, const session::GizmoOpResult &result);
    void note_the_modal_drag_begins(bool started, bool rotate, char axis, const session::GizmoOpResult &result);
    void note_the_modal_drag_ends(const session::GizmoOpResult &result);
    void note_the_view_navigation(const session::ViewNavigationEvent &event, bool handled);
    void note_the_view_drag(bool started, const session::ViewNavigationEvent &event);

    //  键位表那一行读到的那几格：这一下点的是哪一件事、换成了哪一根轴、有没有结束一条拖拽。
    struct GestureKeyAnswer {
        std::string axis;
        bool drag_ended = false;
    };
    void note_the_gesture_key(const std::string &axis, bool drag_ended);
    const GestureKeyAnswer &the_gesture_key_answer() const { return gesture_key_answer_; }

    bool a_drag_is_under_way() const;
    bool a_view_drag_is_under_way() const { return nav_dragging_; }
    //  一条导航拖拽的手势由按下那一刻决定：按钮与 shift 在整条拖拽里不变。
    session::ViewPointerButton the_view_drag_button() const { return nav_button_; }
    bool the_view_drag_shift() const { return nav_shift_; }
    bool a_modal_drag_is_under_way() const { return modal_dragging_; }
    bool the_modal_rotate() const { return modal_rotate_; }
    //  指针上一次停在哪个像素（键盘起一条模态拖拽时的那一格）。
    void the_last_pointer(float *x, float *y) const;

    //  探针（自带一份会话的那条入口）驱动控件自己那条鼠标路：它合成事件、控件做那一步。
    void deliver_gizmo_mouse(QEvent::Type type, float x, float y, bool pressed, bool ctrl = false);
    std::vector<session::GizmoOpResult> run_gizmo_ops(const std::vector<session::GizmoOp> &ops);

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
    void reset_resources();
    //   这一行说的是"控件手里那一批"：它每收下一批就重写一次，不然它答的是第一帧那一刻的那一批。
    void note_the_report_line();
    bool build_resources(QRhiCommandBuffer *cb, std::string *failure);
    bool upload_the_scene(QRhiCommandBuffer *cb, std::string *failure);
    RenderCoreFrame render_core_frame();
    std::vector<RenderCoreWire> handle_wires(float to_device_pixels);
    void report_gizmo_outcome(const session::GizmoOpResult &result);
    //  这一下指针落在这块控件自己的哪一对像素上：拾取与拖拽按次拿它，控件不把它交给任何人保管。
    ViewportSite the_site() const;

    //  探针那一路（它带着自己的一份会话）：手把事件交出去的那一条是口，下面这几条是控件的。
    void the_gizmo_probe_pressed(QMouseEvent *event);
    void the_gizmo_probe_moved(QMouseEvent *event);
    void the_gizmo_probe_released(QMouseEvent *event);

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
    bool modal_dragging_ = false;
    bool modal_rotate_ = false;
    char modal_axis_ = 0;
    float last_px_ = 0.0f;
    float last_py_ = 0.0f;
    GestureKeyAnswer gesture_key_answer_;

    std::function<void()> pixels_moved_;
    std::function<void(const session::ViewNavigationEvent &)> pointer_arrived_;
    std::function<void(const std::string &key)> key_arrived_;
    //  探针正开着它交进来的那一下：控件做那一步（产品那条路不开这一格 —— 它把事件交给口，口再做）。
    bool the_gizmo_probe_is_delivering_ = false;
    ViewNavigationEvents view_nav_events_;
    bool nav_dragging_ = false;
    session::ViewPointerButton nav_button_ = session::ViewPointerButton::Other;
    bool nav_shift_ = false;
};

}
}
