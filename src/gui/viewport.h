// 票 14：视口的**渲染路径** —— QRhiWidget + D3D11 后端断言。
//
// 三条纪律：
//
// ① **几何是数据路径给的那一份**：本类不碰求值/蒙皮，只把 ViewportScene::instances[i].vertices /
//    ::indices 这**两个 vector 本身**交给 QRhiBuffer::setData（没有第二份拷贝），
//    并在上传之后调**同一个** viewport_scene_fingerprint() 再算一次指纹 ——
//    它与 --viewport-dump 印出来的必须逐字相同（这就是"两条路打的是同一份数据"的字据）。
//
// ② **后端断言**：initialize() 里跑 viewport_rhi.h 的判定①（环境变量）与判定②（实际后端 + 设备）。
//    任何一个不通过：**不建任何资源、不画一个像素**、把点名文本放进 report().failure，
//    由调用方变成非零退出码（票面：不是 D3D11 就报错退出；不许静默退回软件光栅）。
//    enforce=false 的无头模式（--smoke-test / --screenshot / --python）不改变退出码，但失败**照样记**
//    （谁都可以读 report()），绝不假装画过了。
//
// ③ **着色器是运行时 HLSL**：钉死的 Qt 只装了 qtbase（没有 qsb / Qt6ShaderTools 这个模块），
//    所以拿不到 .qsb。这不是障碍：D3D11 后端本来就是**运行时**用 D3DCompile 编 HLSL
//    （qtbase:src/gui/rhi/qrhid3d11.cpp  compileHlslShaderSource()：key = {HlslShader, 50, variant}
//    → D3DCompile(..., "vs_5_0"/"ps_5_0")）。我们把 HLSL 直接塞进 QShader（公开 API：
//    QShader::setStage/setShader(QShaderKey, QShaderCode)）。两条上游约定必须照做：
//      * 顶点输入的**语义名固定是 TEXCOORD<location>**（qrhid3d11.cpp:4878-4891 的 input layout），
//        所以 HLSL 里申明 float3 position : TEXCOORD0; float3 normal : TEXCOORD1;；
//      * 资源绑定没有 native map 时按 1:1 映射（同文件 mapBinding()：没 map 就是 binding → bN），
//        所以 SRB 的 binding 0 就是 HLSL 的 register(b0)。
//    矩阵：本仓的 Mat4 是**行主序内存布局 + 列向量约定**（eval/math.h：平移在**最后一列**，
//    mat4_transform_point 就是 M*v），所以 cbuffer 里声明 row_major float4x4 viewproj
//    （row_major 让 HLSL 的内存布局与我们的行主序一致 —— 默认的 column_major 会把矩阵转置着读），
//    用 mul(viewproj, float4(p,1))（HLSL 的 mul(矩阵, 向量) 把向量当**列**向量），
//    上传的是 P*V（列向量约定下 p_clip = P*(V*p)；视口是**唯一**一处 P*V）。
//
//    ★ 上面三条（运行期 D3DCompile / 语义名 TEXCOORD<location> / 无 native map 时 bN 映射）是
//    **换 Qt 大版本时的核对清单**，不是背景说明：出处 = qrhid3d11.cpp 的 compileHlslShaderSource()、
//    建 input layout 的那段（6.11.2 的 4878-4891）、mapBinding()。同一张清单也抄在 viewport.cpp 的
//    着色器注释里（改着色器的人第一眼就能看到）。
//    顶点已经是**场景世界**坐标（蒙皮矩阵含实例变换，见 eval/skeleton_evaluator.h），
//    因此每次 draw 只需要一个 view*projection，不需要 per-instance 矩阵 —— 两个实例各自摆位
//    体现在**它们自己的顶点值**里（--viewport-dump 里能直接看出来）。
#pragma once

#include "gui/editor_camera.h"   // ★ 票 10：视图导航（"看的方式"）——鼠标真值表的唯一解释处
#include "gui/gizmo_session.h"   // 票 16：选择/操作器会话（控件只把鼠标像素喂给它）
#include "gui/viewport_rhi.h"
#include "gui/viewport_scene.h"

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

    // 要画的东西 = 数据路径装配好的那份（**上传的就是它**）。请在 show() 之前给。
    //
    // ★ 票 18：它现在还能**换**（编辑之后重新装配的那一份）★ —— 换过之后控件会把资源标脏，
    // 下一帧 render() 先重建顶点/索引缓冲（= 真的把它再上传一次），再画。
    // 于是"拖完之后画面不重求值/不重传"（票 14 只上传一次 matrices）这条缺口被补上：
    // 每一次**真的**上传都留在 uploads() 里（按**上传那一刻**的同一批字节算 sha256）。
    void set_scene(ViewportScene scene);
    const ViewportScene &scene() const { return scene_; }

    // 后端策略。enforce=true 时失败要由调用方变成**非零退出码**（真窗口那条路）。
    void set_rhi_policy(const RhiRequest &request, bool enforce);
    bool enforced() const { return enforce_; }
    const RhiRequest &rhi_request() const { return request_; }

    struct Report {
        bool attempted = false;         // initialize() 被调用过（= 真的走到了 RHI）
        bool ok = false;                // 后端断言 + 资源创建都成了
        bool enforced = false;          // 这一次是否 arm（失败要不要影响退出码）
        std::string line;               // 成功的一行（backend=/adapter=/env.*/fingerprint=…）
        std::string failure;            // 失败的逐条点名（可能多行）；空 = 没失败
        std::string fingerprint;        // **最后一次上传**那一批字节的指纹（上传时按同一批 vector 算）
        int frames = 0;                 // render() 真的跑了几帧
        std::size_t uploads = 0;        // 真的建过几次资源（每一次 = 一次上传；票 18 的"重传"看它）
        std::string violation;          // 非空 = 上传的那批字节与"要画的那份"不是同一批（缺陷，调用方判红）
    };
    const Report &report() const { return report_; }
    bool resources_ready() const { return resources_ready_; }

    // ★ 票 18：上传**账本** —— 每一次真的建资源（= 把 scene_.instances[i].vertices / ::indices
    // 交给 uploadStaticBuffer）留一条。指纹是在**上传那一刻**按同一批字节算的（票 14 的同一份函数），
    // 不是"后来再算一遍" —— 所以"上传的字节变了没有"这件事有它自己的字据。
    struct UploadRecord {
        std::string fingerprint;
        std::size_t vertex_bytes = 0;
        std::size_t index_bytes = 0;
        std::size_t instances = 0;
        int frame = 0;
    };
    const std::vector<UploadRecord> &uploads() const { return uploads_; }
    // 资源现在是脏的吗（= 下一帧会重传）。真窗口那条路用它判断"该等下一次上传了"。
    bool scene_dirty() const { return resources_dirty_; }

    // ---- 票 16：选择与操作器（控件这一侧**只**把鼠标像素喂给会话）----
    //
    // 控件**没有**任何拾取/拖拽数学：mousePressEvent -> GizmoSession::press(x, y)，
    // mouseMoveEvent -> ::move，mouseReleaseEvent -> ::release。会话的另一半是无头的
    // （--gizmo-dump），两条路喂的是同一组像素、跑的是同一个函数。
    //
    // 记账（没做成的那一条，见 docs/build/qt-gui.md §15.8）：**"鼠标抓住了哪个手柄"没有做屏幕
    // 空间的手柄命中测试** —— 手柄由 UI/脚本点名（set_gizmo_session 之后用 session 的
    // set_drag_spec）。所以本票证到的是"手柄 -> 变换"这一段，不是"点到手柄"那一段。
    void set_gizmo_session(GizmoSession *session) { gizmo_ = session; }
    GizmoSession *gizmo_session() const { return gizmo_; }

    // 控件这一路的字据：喂进去的每一个鼠标事件都留下它自己的那一份结果（探针原样读回）。
    // width/height 是**控件自己的**像素尺寸（Qt 布局给的），不是请求里写的那两个数。
    struct GizmoEvents {
        bool has_session = false;
        int events = 0;
        int width = 0;
        int height = 0;
        int delivery_failures = 0;   // 票 18：QtEvent 投递没进 handler 的次数（必须为 0）
        GizmoOpResult press;
        GizmoOpResult move;
        GizmoOpResult release;
    };
    const GizmoEvents &gizmo_events() const { return gizmo_events_; }

    // ---- ★ 票 18：鼠标事件的投递方式 ★ ----
    //
    //   Direct  —— 直接调本类那三个 virtual override（票 16 的 --gizmo-probe 走的；offscreen 下
    //              非自发事件不会被投递，理由见 deliver_gizmo_mouse 的注释）；
    //   QtEvent —— 交给 Qt 自己投递（QApplication::sendEvent -> notify -> QWidget::event -> override）。
    //              真窗口那条路用它：于是"按下 -> 拖动 -> 释放"真的走"Qt 把事件送到控件"这一条链。
    //              投递没进 handler 时**不静默退回** Direct：记进 gizmo_events().delivery_failures
    //              并把点名留在 delivery_failure() 里（调用方判红）。
    enum class GizmoMouseDelivery { Direct, QtEvent };
    // ★ 票 10：这个开关是"鼠标事件怎么交给本控件"的**唯一**一份口径 —— 选择/操作器（票 16/18）与
    //   视图导航（本票）都按它走（都走"同一个控件、同一个 override"，没有第二条投递路）。
    void set_gizmo_mouse_delivery(GizmoMouseDelivery mode) { gizmo_delivery_ = mode; }
    GizmoMouseDelivery gizmo_mouse_delivery() const { return gizmo_delivery_; }
    const std::string &delivery_failure() const { return delivery_failure_; }

    // ---- ★★ 票 10：视图导航（编辑器相机；"看的方式"）★★ ----
    //
    // 控件在这里**只做两件事**：
    //   ① 把 Qt 的鼠标/滚轮事件翻译成 editor_camera.h 的 ViewNavigationEvent（**真值表不在这里** ——
    //      "哪个键是什么手势"只有 view_navigation_gesture() 一份）；
    //   ② 把事件交给回调。回调返回 false（**不是导航**：左键 / 右键 / 未知键）⇒ 这个事件照旧走下面
    //      那三条老入口（票 16 的 press/move/release 一个字没动）。
    //
    // 为什么回调返回 bool：**左键仍然是选中 / 操作器**这条是票 10 的判据之一 —— 控件必须知道
    // "这一次事件被导航吃了吗"，否则它会把左键也当成导航（反证 B 打的就是这一格）。
    void set_view_navigation_callback(std::function<bool(const ViewNavigationEvent &)> callback) {
        view_navigation_ = std::move(callback);
    }
    bool has_view_navigation() const { return static_cast<bool>(view_navigation_); }

    // 控件侧的字据：探针读回（"这一段真的走通了没有" —— 交给回调的次数 / 导航吃掉的次数 /
    // 掉回拾取那条路的次数 / 投递失败的次数）。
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

    // 把一次**合成的**鼠标 / 滚轮事件交给本控件自己的那几个 Handler（探针用它）。
    // 与 deliver_gizmo_mouse() 同一个形状与同一个投递口径（Direct / QtEvent）。
    void deliver_view_mouse(const ViewNavigationEvent &input);

    // 用**真的** QMouseEvent 跑一串脚本 op（--gizmo-probe 的无头 GUI 路径）：
    // 每个事件都由 deliver_gizmo_mouse() 交给下面那三个**同一批**处理函数（QWidget 的 virtual
    // override）—— 也就是"GUI 路径"本身，不是一条绕开控件的旁路。
    //（为什么不是 QApplication::sendEvent：见 deliver_gizmo_mouse 的注释 —— 实测 offscreen 下
    // 非自发的 MouseMove / MouseButtonRelease 不会被投递。）
    std::vector<GizmoOpResult> run_gizmo_ops(const std::vector<GizmoOp> &ops);

    // 把一次合成的鼠标事件交给本控件自己的鼠标处理函数（run_gizmo_ops 与探针用它）。
    // 参数是**控件局部像素**（左上角原点、y 向下），与真 QMouseEvent 的 position() 同一套。
    void deliver_gizmo_mouse(QEvent::Type type, float x, float y, bool pressed);

protected:
    void initialize(QRhiCommandBuffer *cb) override;
    void render(QRhiCommandBuffer *cb) override;
    void releaseResources() override;
    // 票 16：鼠标 -> 会话（**没有**第二条算法：这三个函数里只有一行"喂像素"）
    // ★ 票 10：这四个函数在喂像素**之前**先问一次"这一次事件是不是视图导航"（中键 / Shift+中键 / 滚轮）
    //   —— 是导航就**不**进拾取/操作器那条路（左键不是导航，照旧走）。★
    void mousePressEvent(QMouseEvent *event) override;
    void mouseMoveEvent(QMouseEvent *event) override;
    void mouseReleaseEvent(QMouseEvent *event) override;
    void wheelEvent(QWheelEvent *event) override;

private:
    void reset_resources();
    bool build_resources(QRhiCommandBuffer *cb, std::string *failure);
    // ★ 票 10：把一次事件交给导航回调（**唯一**一处；四个 Handler 都调它）。
    // 返回 true = 导航吃了它（这一个事件**不**再走拾取/操作器）。
    bool deliver_view_navigation(const ViewNavigationEvent &input);
    // 同一个投递口径（Direct = 直接调 override；QtEvent = 交给 Qt 自己投递）—— 与 deliver_gizmo_mouse 同形。
    void deliver_view_event(QEvent *event);

    ViewportScene scene_;
    RhiRequest request_;
    bool enforce_ = false;
    Report report_;
    bool resources_ready_ = false;
    // 票 18：资源脏标记（set_scene 之后为真 ⇒ 下一次 render 先重传）+ 上传账本。
    bool resources_dirty_ = true;
    std::vector<UploadRecord> uploads_;
    std::vector<QRhiBuffer *> vertex_buffers_;
    std::vector<QRhiBuffer *> index_buffers_;
    std::vector<std::uint32_t> index_counts_;
    QRhiBuffer *uniform_buffer_ = nullptr;
    QRhiShaderResourceBindings *shader_resources_ = nullptr;
    QRhiGraphicsPipeline *pipeline_ = nullptr;

    // 票 16：会话（**不拥有**；调用方保证活到窗口关闭）与它留下的字据。
    GizmoSession *gizmo_ = nullptr;
    GizmoEvents gizmo_events_;
    // 票 18：投递方式与"最近一次投递失败"的点名。
    GizmoMouseDelivery gizmo_delivery_ = GizmoMouseDelivery::Direct;
    std::string delivery_failure_;

    // ★ 票 10：视图导航（回调 + 字据 + "现在这一次拖拽是哪个键按下的"）★
    //   * 手势名由 editor_camera.h 算；这里只记"按下的是哪一个键"（= 拖拽中 move 要报的键）；
    //   * 导航的像素**不**吃 $MMDM_GIZMO_WIDGET_CORRUPT 那个注入（它是票 16 的"喂给会话的像素"
    //     那个注入；导航的位移是相邻两次事件的**差**，一个常数偏移本来也会自己抵消 —— 不借它）。
    std::function<bool(const ViewNavigationEvent &)> view_navigation_;
    ViewNavigationEvents view_nav_events_;
    bool nav_dragging_ = false;
    ViewPointerButton nav_button_ = ViewPointerButton::Other;
    bool nav_shift_ = false;   // 那一次拖拽**按下时**有没有按 Shift（一次拖拽只有一个手势）
};

}  // namespace gui
}  // namespace mmdm

