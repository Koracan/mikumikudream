// 票 14：视口渲染路径的实现（设计理由与上游证据见 viewport.h）。
#include "gui/viewport.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QPoint>
#include <QtGui/QColor>
#include <QtGui/QMouseEvent>
#include <QtGui/QWheelEvent>

#include <cstdio>
#include <cstdlib>
#include <cstring>

namespace mmdm {
namespace gui {
namespace {

// 运行时 HLSL。为什么是 HLSL 而不是 .qsb、以及三条前提的完整证据链见 viewport.h 的 ③。
//
// ★ 下面这张清单是**换 Qt 大版本时的核对清单**（tech lead 裁决 ③：出处写进代码，不只是票面）。
//   全部在 qtbase:src/gui/rhi/qrhid3d11.cpp：
//   1) 着色器是**运行期**编的：compileHlslShaderSource() 找 key = {HlslShader, 50, variant} 并调
//      D3DCompile(..., "vs_5_0"/"ps_5_0") ⇒ 手写 HLSL 可以，不需要 .qsb / qsb 工具链；
//   2) 顶点输入的**语义名写死是 TEXCOORD<location>**（同文件建 input layout 的那段，6.11.2 是 4878-4891），
//      与我们的 QRhiVertexInputAttribute（location 0/1）一一对应；
//   3) 资源绑定没有 native map 时按 1:1 映射（同文件 mapBinding()：没 map 就是 binding → bN）
//      ⇒ SRB 的 binding 0 就是这里的 register(b0)。
//   矩阵：本仓 Mat4 是行主序内存布局 + 列向量约定 ⇒ row_major + mul(viewproj, float4(p,1))，
//   上传 P*V（唯一一处 = 下面 Viewport::render() 里的 mat4_mul(projection, view)；写成 V*P 的症状是"画面只有背景色"）。
const char *const kVertexShaderHlsl = R"Hlsl(
cbuffer Camera : register(b0)
{
    row_major float4x4 viewproj;
};

struct VSInput
{
    float3 position : TEXCOORD0;
    float3 normal   : TEXCOORD1;
};

struct VSOutput
{
    float4 clip_pos     : SV_Position;
    float3 world_normal : TEXCOORD0;
};

VSOutput main(VSInput input)
{
    VSOutput output;
    output.clip_pos = mul(viewproj, float4(input.position, 1.0));
    output.world_normal = input.normal;
    return output;
}
)Hlsl";

const char *const kFragmentShaderHlsl = R"Hlsl(
struct PSInput
{
    float4 clip_pos     : SV_Position;
    float3 world_normal : TEXCOORD0;
};

float4 main(PSInput input) : SV_Target0
{
    float3 normal = normalize(input.world_normal);
    float3 light = normalize(float3(0.35, 0.80, -0.45));
    float lambert = abs(dot(normal, light));
    float3 base = float3(0.62, 0.66, 0.72);
    return float4(saturate(base * (0.28 + 0.85 * lambert)), 1.0);
}
)Hlsl";

// 手搓 QShader：stage 决定 D3DCompile 的目标 profile（vs_5_0/ps_5_0），
// key 的 50 = shader model 5.0（Qt 找的就是这两个键）。
QShader make_hlsl_shader(QShader::Stage stage, const char *source) {
    QShader shader;
    shader.setStage(stage);
    shader.setShader(QShaderKey(QShader::HlslShader, QShaderVersion(50)),
                     QShaderCode(QByteArray(source), QByteArrayLiteral("main")));
    return shader;
}

}  // namespace

Viewport::Viewport(QWidget *parent) : QRhiWidget(parent) {
    // 票面：默认 D3D11（QRhiWidget 在 Windows 上的默认也是它，这里显式写出来 —— 默认值不是契约）。
    setApi(QRhiWidget::Api::Direct3D11);
    request_.name = kDefaultRhiName;
    request_.api = QRhiWidget::Api::Direct3D11;
}

Viewport::~Viewport() {
    // QRhiWidget 的析构会先调用 releaseResources()（在我们的 RHI 还有效的时候），
    // 所以这里不需要再做别的；资源清理由 reset_resources() 负责。
}

// ★ 票 18：换一份要画的东西 = **标脏** ★
// 已经建过资源的控件会在下一帧 render() 里先重建顶点/索引缓冲（= 真的把它再上传一次），再画。
// update() 只是"请再来一帧"（真窗口下 WM_PAINT 不是必然来的，票 14 的渲染循环里也有这一步）。
void Viewport::set_scene(ViewportScene scene) {
    scene_ = std::move(scene);
    resources_dirty_ = true;
    update();
}

void Viewport::set_rhi_policy(const RhiRequest &request, bool enforce) {
    request_ = request;
    enforce_ = enforce;
    report_.enforced = enforce;
    // 请求的后端必须**在顶层窗口建自己的 RHI 之前**告诉 Qt（QRhiWidget 把它声明在控件树里，
    // 顶层窗口第一次 show/flush 时按它建 QBackingStoreRhiSupport）。所以本函数要在 show() 前调。
    setApi(request.api);
}

void Viewport::reset_resources() {
    resources_ready_ = false;
    for (QRhiBuffer *buffer : vertex_buffers_) delete buffer;
    vertex_buffers_.clear();
    for (QRhiBuffer *buffer : index_buffers_) delete buffer;
    index_buffers_.clear();
    index_counts_.clear();
    delete uniform_buffer_;
    uniform_buffer_ = nullptr;
    delete shader_resources_;
    shader_resources_ = nullptr;
    delete pipeline_;
    pipeline_ = nullptr;
}

void Viewport::releaseResources() {
    reset_resources();
    report_.ok = false;
    report_.line.clear();
    report_.frames = 0;
    // 注意：**不**清 report_.fingerprint / uploads_ —— 那是"上传过什么"的**账本**（票 18）；
    // RHI 被释放（例如窗口重建）之后它仍然是发生过的事实。
    resources_dirty_ = true;
}

bool Viewport::build_resources(QRhiCommandBuffer *cb, std::string *failure) {
    QRhi *graphics = rhi();
    if (graphics == nullptr) {
        *failure = "[FAIL] viewport: 建资源时 rhi() 又变成 nullptr 了（RHI 生命周期比控件短？）";
        return false;
    }

    // ---- 上传缓冲区：**直接引用数据路径那两个 vector**（setData 读的就是它们，没有副本）----
    QRhiResourceUpdateBatch *batch = graphics->nextResourceUpdateBatch();
    for (const ViewportInstanceData &data : scene_.instances) {
        if (!data.vertices.empty()) {
            QRhiBuffer *vertex_buffer = graphics->newBuffer(
                QRhiBuffer::Immutable, QRhiBuffer::VertexBuffer,
                static_cast<quint32>(data.vertices.size() * sizeof(float)));
            if (!vertex_buffer->create()) {
                *failure = "[FAIL] viewport: 顶点缓冲建不出来（" +
                           std::to_string(data.vertices.size() * sizeof(float)) + " 字节，实例 " +
                           std::to_string(data.index) + "）";
                delete vertex_buffer;
                return false;
            }
            // 票 18：缓冲的字节数必须就是**这批**顶点字节数 —— 上传"半份几何"是缺陷，不许静默。
            if (static_cast<std::size_t>(vertex_buffer->size()) != data.vertices.size() * sizeof(float)) {
                *failure = "[FAIL] viewport: 实例 " + std::to_string(data.index) + " 的顶点缓冲大小 " +
                           std::to_string(vertex_buffer->size()) + " 与要上传的 " +
                           std::to_string(data.vertices.size() * sizeof(float)) + " 字节不一致";
                delete vertex_buffer;
                return false;
            }
            // ★ 上传的就是 ViewportInstanceData::vertices 本身（同一个 vector 的数据指针）。
            batch->uploadStaticBuffer(vertex_buffer, data.vertices.data());
            vertex_buffers_.push_back(vertex_buffer);
        } else {
            vertex_buffers_.push_back(nullptr);
        }
        if (!data.indices.empty()) {
            QRhiBuffer *index_buffer = graphics->newBuffer(
                QRhiBuffer::Immutable, QRhiBuffer::IndexBuffer,
                static_cast<quint32>(data.indices.size() * sizeof(std::uint32_t)));
            if (!index_buffer->create()) {
                *failure = "[FAIL] viewport: 索引缓冲建不出来（" +
                           std::to_string(data.indices.size() * sizeof(std::uint32_t)) + " 字节，实例 " +
                           std::to_string(data.index) + "）";
                delete index_buffer;
                return false;
            }
            if (static_cast<std::size_t>(index_buffer->size()) != data.indices.size() * sizeof(std::uint32_t)) {
                *failure = "[FAIL] viewport: 实例 " + std::to_string(data.index) + " 的索引缓冲大小 " +
                           std::to_string(index_buffer->size()) + " 与要上传的 " +
                           std::to_string(data.indices.size() * sizeof(std::uint32_t)) + " 字节不一致";
                delete index_buffer;
                return false;
            }
            batch->uploadStaticBuffer(index_buffer, data.indices.data());
            index_buffers_.push_back(index_buffer);
        } else {
            index_buffers_.push_back(nullptr);
        }
        index_counts_.push_back(static_cast<std::uint32_t>(data.indices.size()));
    }

    // ---- 相机 uniform：view * projection（行向量约定，见 viewport.h 的 ③）----
    // 大小必须是 256 的倍数（QRhi 对 UniformBuffer 的约束），内容只有 64 字节。
    uniform_buffer_ = graphics->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer, 256);
    if (!uniform_buffer_->create()) {
        *failure = "[FAIL] viewport: 相机 uniform 缓冲建不出来";
        return false;
    }
    shader_resources_ = graphics->newShaderResourceBindings();
    shader_resources_->setBindings({QRhiShaderResourceBinding::uniformBuffer(
        0, QRhiShaderResourceBinding::VertexStage, uniform_buffer_)});
    if (!shader_resources_->create()) {
        *failure = "[FAIL] viewport: shader resource bindings 建不出来";
        return false;
    }

    // ---- 顶点输入布局：与 kViewportVertexFormat（viewport_scene.h）逐字段对应 ----
    QRhiVertexInputLayout layout;
    layout.setBindings({QRhiVertexInputBinding(kViewportVertexStride)});
    layout.setAttributes({
        QRhiVertexInputAttribute(0, 0, QRhiVertexInputAttribute::Float3, 0),                 // position
        QRhiVertexInputAttribute(0, 1, QRhiVertexInputAttribute::Float3, 3 * sizeof(float)),  // normal
    });

    if (renderTarget() == nullptr) {
        *failure = "[FAIL] viewport: renderTarget() 是 nullptr（QRhiWidget 的自动 render target 没建起来）";
        return false;
    }
    pipeline_ = graphics->newGraphicsPipeline();
    pipeline_->setTopology(QRhiGraphicsPipeline::Triangles);
    pipeline_->setShaderStages(
        {QRhiShaderStage(QRhiShaderStage::Vertex,
                         make_hlsl_shader(QShader::VertexStage, kVertexShaderHlsl)),
         QRhiShaderStage(QRhiShaderStage::Fragment,
                         make_hlsl_shader(QShader::FragmentStage, kFragmentShaderHlsl))});
    pipeline_->setVertexInputLayout(layout);
    pipeline_->setShaderResourceBindings(shader_resources_);
    pipeline_->setRenderPassDescriptor(renderTarget()->renderPassDescriptor());
    pipeline_->setDepthTest(true);
    pipeline_->setDepthWrite(true);
    pipeline_->setDepthOp(QRhiGraphicsPipeline::Less);
    // 不剔除面：PMX 的绕向 + 我们的简单着色器不值得赌一个静默的黑模型（那正是"看起来不对"最难查的样子）。
    pipeline_->setCullMode(QRhiGraphicsPipeline::None);
    pipeline_->setSampleCount(renderTarget()->sampleCount());
    if (!pipeline_->create()) {
        *failure = "[FAIL] viewport: 图形管线建不出来（顶点/片元 HLSL 或输入布局被 D3DCompile 拒了）";
        return false;
    }

    cb->resourceUpdate(batch);
    resources_ready_ = true;

    // ★ 票 18：记账 —— 这一次**真的**把 scene_.instances[i].vertices/indices 交给了 uploadStaticBuffer。★
    // 指纹是在**此刻**按同一批字节算的（与 --viewport-dump 印的是同一个函数）；"上传的那批字节变了没有"
    // 这句话的字据就是这条记录的序列，不是"后来再算一遍 scene_ 的指纹"。
    UploadRecord record;
    record.fingerprint = viewport_scene_fingerprint(scene_);
    record.instances = scene_.instances.size();
    record.frame = scene_.frame;
    for (const ViewportInstanceData &data : scene_.instances) {
        record.vertex_bytes += data.vertices.size() * sizeof(float);
        record.index_bytes += data.indices.size() * sizeof(std::uint32_t);
    }
    uploads_.push_back(record);
    report_.uploads = uploads_.size();
    report_.fingerprint = record.fingerprint;
    resources_dirty_ = false;
    return true;
}

void Viewport::initialize(QRhiCommandBuffer *cb) {
    report_.attempted = true;
    report_.enforced = enforce_;
    report_.failure.clear();
    report_.line.clear();
    report_.ok = false;
    report_.fingerprint.clear();
    reset_resources();

    QRhi *graphics = rhi();
    if (graphics == nullptr) {
        // 这是**决定性**的一条：offscreen 平台插件没有 RhiBasedRendering 能力 ⇒ 顶层窗口根本没有 RHI
        // （Qt 的 QBackingStoreRhiSupport::create() 直接 return false），QRhiWidget 也就没有 rhi()。
        // 无头模式（--smoke-test 等）在这里不改变退出码，但**照样**记下来（谁都可以读 report()）。
        report_.failure =
            "[FAIL] viewport: rhi() == nullptr —— 一个 RHI 都没建起来（请求后端 '" + request_.name +
            "'，来源 " + request_.source +
            "）。可能的来源：平台插件没有 RhiBasedRendering 能力（offscreen 就是这种，"
            "所以票 14 的真渲染只能在真窗口下验）、顶层窗口已经用了别的合成后端、或设备创建失败。\n"
            "       " + rhi_environment_report();
        return;
    }

    // 判定①（环境变量的强制）与判定②（实际后端 + 设备）—— 与 --rhi-probe 共用同一份实现。
    std::string failure;
    const std::string env_error = rhi_environment_error(request_.api);
    const std::string device_error = validate_rhi(graphics, request_.api);
    if (!env_error.empty()) failure += env_error + "\n";
    if (!device_error.empty()) failure += device_error + "\n";
    if (!failure.empty()) {
        failure += "       " + rhi_environment_report();
        report_.failure = failure;
        return;   // **不建资源、不画一个像素**：不许在别的后端/软件光栅上假装成功
    }

    if (!build_resources(cb, &failure)) {
        report_.failure = failure + "\n       " + rhi_environment_report();
        return;
    }

    report_.ok = true;
    std::string line = "[OK] gui viewport: requested=" + request_.name + " " +
                       rhi_description(graphics) + " " + rhi_environment_report();
    line += " instances=" + std::to_string(scene_.instances.size());
    std::size_t vertices = 0;
    std::size_t triangles = 0;
    for (const ViewportInstanceData &data : scene_.instances) {
        vertices += data.vertex_count;
        triangles += data.triangle_count;
    }
    line += " vertices=" + std::to_string(vertices) + " triangles=" + std::to_string(triangles);
    line += " scene_fingerprint=" + scene_.fingerprint;
    report_.line = line;
}

void Viewport::render(QRhiCommandBuffer *cb) {
    // 后端断言没过时**什么都不画**（否则就是"在别的后端上假装成功"）。
    if (!report_.ok || !resources_ready_) return;

    QRhi *graphics = rhi();
    if (graphics == nullptr || renderTarget() == nullptr || pipeline_ == nullptr) return;

    // ★ 票 18：要画的东西换过 ⇒ **先重传**，再画 ★（编辑之后"画面跟着动"的那一步就是它）
    if (resources_dirty_) {
        std::string failure;
        reset_resources();
        resources_ready_ = false;
        if (!build_resources(cb, &failure)) {
            report_.ok = false;              // 重传失败 = 这一次渲染没成：调用方按已有的口径判红
            report_.failure = failure + "\n       " + rhi_environment_report();
            return;
        }
    }

    // ★ 守卫 ★：要画的那批字节必须就是**最后一次上传**的那一批。谁换了 scene_ 又没走 set_scene()
    // （=> 没标脏、没重传），这里当场点名 —— 否则"画面上还是旧几何"看起来会像绿的。
    if (!uploads_.empty()) {
        const std::string current = viewport_scene_fingerprint(scene_);
        if (current != uploads_.back().fingerprint) {
            report_.violation = "[FAIL] viewport: 要画的字节（" + current +
                                "）不是最后一次上传的那一批（" + uploads_.back().fingerprint +
                                "）：有人换了场景却没让资源重传（set_scene() 才是那条路）。"
                                "这一次画出来的是**旧几何**。";
        }
    }

    // ★ 列向量约定（eval/math.h：平移在**最后列**，mat4_transform_point 就是 M*v）⇒ p_clip = (P*V)*p。
    const Mat4 view_projection = mat4_mul(scene_.matrices.projection, scene_.matrices.view);
    float uniform[16];
    std::memcpy(uniform, view_projection.m, sizeof(uniform));

    QRhiResourceUpdateBatch *batch = graphics->nextResourceUpdateBatch();
    batch->updateDynamicBuffer(uniform_buffer_, 0, sizeof(uniform), uniform);
    cb->resourceUpdate(batch);

    const QSize pixel_size = renderTarget()->pixelSize();
    cb->beginPass(renderTarget(), QColor::fromRgbF(0.09f, 0.10f, 0.12f, 1.0f), {1.0f, 0});
    cb->setViewport(QRhiViewport(0.0f, 0.0f, static_cast<float>(pixel_size.width()),
                                 static_cast<float>(pixel_size.height())));
    cb->setGraphicsPipeline(pipeline_);
    cb->setShaderResources(shader_resources_);
    for (std::size_t i = 0; i < vertex_buffers_.size(); i++) {
        if (vertex_buffers_[i] == nullptr || index_buffers_[i] == nullptr || index_counts_[i] == 0) {
            continue;
        }
        const QRhiCommandBuffer::VertexInput input(vertex_buffers_[i], 0);
        cb->setVertexInput(0, 1, &input, index_buffers_[i], 0, QRhiCommandBuffer::IndexUInt32);
        cb->drawIndexed(index_counts_[i]);
    }
    cb->endPass();

    report_.frames += 1;
    // 票 18：report_.fingerprint 现在由 build_resources() 在**上传那一刻**写（票 14 的同一个函数）。
    // 这里**不再**重算一遍 —— 重算会把"要画的那批字节与上传过的那批不一样"这件事抹平（上面的守卫）。
}

// ---- 票 16：鼠标 -> 会话 ----
//
// 这个文件在"选择与操作器"里的**全部**职责就是下面这三个函数：把 Qt 给的像素转成 float 喂给会话，
// 再把会话留下的那份结果存进 gizmo_events_（探针读回）。**一行拾取/拖拽数学都没有** ——
// 那种"GUI 里另有一条算法"的情形在本仓是缺陷（票面第 3 条），而且有会失败的路钉着它：
// --gizmo-probe 会把控件这一路算出来的 transform 指纹与无头那一路的逐位比较。
namespace {

// 测试注入（票 16 的头号验收要有一条会失败的路）：$MMDM_GIZMO_WIDGET_CORRUPT=off-by-one-pixel
// 让**控件这一路**喂进去的像素偏一个像素 —— 于是"无头 == GUI 逐位相同"当场红
//（证明那条对账真的在看像素级的东西，而不是只比了个名字）。**只有**控件这一路受影响：
// 无头孪生读的是命令行给的像素，正好用来对照。
bool widget_pixel_corrupt() {
    const char *text = std::getenv("MMDM_GIZMO_WIDGET_CORRUPT");
    if (text == nullptr || *text == '\0') return false;
    return std::strcmp(text, "off-by-one-pixel") == 0;
}

}  // namespace

// 票 16：把一次**合成的**鼠标事件交给本控件自己的鼠标处理函数（--gizmo-probe 的 GUI 路径）。
//
// 为什么不是 QApplication::sendEvent：**实测**（offscreen，本机 Qt 6.11.2）非自发的 MouseMove /
// MouseButtonRelease 不会被投递到控件 —— 探针里 sendEvent 之后 mouseMoveEvent / mouseReleaseEvent
// 一次都没进（自发事件只有真窗口 + 窗口系统那条路才有）。所以这里直接调用**同一批**处理函数
//（它们就是 QWidget 那三个 virtual 的 override，真窗口里由 Qt 调用的也正是它们）。
// 探针因此无头可跑，而"喂进去的那条链"与真鼠标一字不差。
void Viewport::deliver_gizmo_mouse(QEvent::Type type, float x, float y, bool pressed) {
    const QPointF local(static_cast<double>(x), static_cast<double>(y));
    const QPointF global(mapToGlobal(local.toPoint()));
    const Qt::MouseButton button = (type == QEvent::MouseMove) ? Qt::NoButton : Qt::LeftButton;
    const Qt::MouseButtons buttons = pressed ? Qt::LeftButton : Qt::NoButton;
    QMouseEvent event(type, local, global, button, buttons, Qt::NoModifier);
    if (gizmo_delivery_ == GizmoMouseDelivery::QtEvent) {
        // ★ 票 18：真窗口那条路 —— 交给 Qt 自己投递（sendEvent -> QApplication::notify -> QWidget::event
        //   -> 本类的 virtual override）。投递**没进 handler** 时不许静默退回直接调用：
        //   那把"Qt 真的把事件送到控件"这条链悄悄换成了另一条，"真窗口里按下"就成了空话。
        const int before = gizmo_events_.events;
        QCoreApplication::sendEvent(this, &event);
        if (gizmo_events_.events == before) {
            gizmo_events_.delivery_failures += 1;
            delivery_failure_ =
                std::string("[FAIL] viewport: Qt 没有把合成的鼠标事件投递给控件（type=") +
                std::to_string(static_cast<int>(type)) + "，像素 (" + std::to_string(x) + ", " +
                std::to_string(y) + ")）：控件留下的字据里事件计数一个都没涨。"
                "这条路要么换平台插件、要么走 GizmoMouseDelivery::Direct（--gizmo-probe 那条）。"
                "不静默退回：投递方式是被调用方点名的。";
        }
        return;
    }
    switch (type) {
        case QEvent::MouseButtonPress: mousePressEvent(&event); break;
        case QEvent::MouseMove: mouseMoveEvent(&event); break;
        case QEvent::MouseButtonRelease: mouseReleaseEvent(&event); break;
        default: break;
    }
}

// ★★ 票 10：视图导航那一段（控件侧的全部职责）★★
//
// "哪个键是什么手势"**不在这里** —— 它是 gui/editor_camera.h 的 view_navigation_gesture()
// （唯一解释处）。这里只有一张 Qt -> 我们的按钮**映射表**与一个投递口径。
namespace {

ViewPointerButton view_button_of(Qt::MouseButton button) {
    switch (button) {
        case Qt::LeftButton: return ViewPointerButton::Left;
        case Qt::MiddleButton: return ViewPointerButton::Middle;
        case Qt::RightButton: return ViewPointerButton::Right;
        default: return ViewPointerButton::Other;
    }
}

Qt::MouseButton qt_button_of(ViewPointerButton button) {
    switch (button) {
        case ViewPointerButton::Left: return Qt::LeftButton;
        case ViewPointerButton::Middle: return Qt::MiddleButton;
        case ViewPointerButton::Right: return Qt::RightButton;
        case ViewPointerButton::Other: break;
    }
    return Qt::NoButton;
}

}  // namespace

bool Viewport::deliver_view_navigation(const ViewNavigationEvent &input) {
    view_nav_events_.has_callback = static_cast<bool>(view_navigation_);
    view_nav_events_.attempted += 1;
    view_nav_events_.last_event = std::string(view_pointer_phase_name(input.phase)) + ":" +
                                  view_pointer_button_name(input.button) +
                                  (input.shift ? std::string(":shift") : std::string());
    view_nav_events_.last_gesture = view_gesture_name(
        view_navigation_gesture(input.button, input.shift, input.phase));
    if (!view_navigation_) {
        // 没有接线（例如只建了视口却没给回调的路线）：**不猜**、也不吃掉事件 —— 老路照旧。
        view_nav_events_.fell_through += 1;
        return false;
    }
    view_nav_events_.events += 1;
    const bool handled = view_navigation_(input);
    if (handled) {
        view_nav_events_.handled += 1;
    } else {
        view_nav_events_.fell_through += 1;
    }
    return handled;
}

// 一次合成的鼠标 / 滚轮事件 -> 本控件那几个 Handler（与 deliver_gizmo_mouse 同一个投递口径）。
void Viewport::deliver_view_mouse(const ViewNavigationEvent &input) {
    const QPointF local(static_cast<double>(input.x), static_cast<double>(input.y));
    const QPointF global(mapToGlobal(local.toPoint()));
    const Qt::KeyboardModifiers modifiers = input.shift ? Qt::ShiftModifier : Qt::NoModifier;
    if (input.phase == ViewPointerPhase::Wheel) {
        // 一格 = 120 单位（Qt 的滚轮约定；--window-probe 的 view-mouse:wheel:<n> 按它换算）。
        QWheelEvent wheel(local, global, QPoint(0, 0), QPoint(0, 120 * input.steps), Qt::NoButton,
                          modifiers, Qt::NoScrollPhase, /*inverted=*/false);
        deliver_view_event(&wheel);
        return;
    }
    const QEvent::Type type = input.phase == ViewPointerPhase::Press
                                  ? QEvent::MouseButtonPress
                                  : (input.phase == ViewPointerPhase::Drag ? QEvent::MouseMove
                                                                          : QEvent::MouseButtonRelease);
    const Qt::MouseButton button = input.phase == ViewPointerPhase::Drag ? Qt::NoButton
                                                                        : qt_button_of(input.button);
    const Qt::MouseButtons buttons = input.phase == ViewPointerPhase::Release
                                         ? Qt::NoButton
                                         : qt_button_of(input.button);
    QMouseEvent event(type, local, global, button, buttons, modifiers);
    deliver_view_event(&event);
}

void Viewport::deliver_view_event(QEvent *event) {
    if (gizmo_delivery_ == GizmoMouseDelivery::QtEvent) {
        // 真窗口那条路：交给 Qt 自己投递（sendEvent -> QApplication::notify -> QWidget::event ->
        // 本类的 virtual override）。投递**没进 handler** 时**不静默退回**直接调用 —— 那把
        // "Qt 真的把事件送到控件"这条链悄悄换成了另一条（与 deliver_gizmo_mouse 同一条纪律）。
        const int before = view_nav_events_.attempted;
        QCoreApplication::sendEvent(this, event);
        if (view_nav_events_.attempted == before) {
            view_nav_events_.delivery_failures += 1;
            view_nav_events_.last_failure =
                std::string("[FAIL] viewport: Qt 没有把合成的鼠标/滚轮事件投递给控件（type=") +
                std::to_string(static_cast<int>(event->type())) + "）：控件留下的字据里事件计数一个都没涨。"
                "这条路要么换平台插件、要么走 GizmoMouseDelivery::Direct（--window-probe 的默认那条）。"
                "不静默退回：投递方式是被调用方点名的。";
        }
        return;
    }
    switch (event->type()) {
        case QEvent::MouseButtonPress: mousePressEvent(static_cast<QMouseEvent *>(event)); break;
        case QEvent::MouseMove: mouseMoveEvent(static_cast<QMouseEvent *>(event)); break;
        case QEvent::MouseButtonRelease: mouseReleaseEvent(static_cast<QMouseEvent *>(event)); break;
        case QEvent::Wheel: wheelEvent(static_cast<QWheelEvent *>(event)); break;
        default: break;
    }
}

void Viewport::mousePressEvent(QMouseEvent *event) {
    const QPointF position = event->position();
    // ★ 票 10：先问"这一次按下是不是视图导航"（中键 = orbit / Shift+中键 = pan）。
    //   是 ⇒ 这一个事件到此为止（**不**进拾取/操作器）；不是（左键/右键）⇒ 照旧走下面那条老路。★
    ViewNavigationEvent input;
    input.phase = ViewPointerPhase::Press;
    input.button = view_button_of(event->button());
    input.shift = (event->modifiers() & Qt::ShiftModifier) != 0;
    input.x = static_cast<float>(position.x());
    input.y = static_cast<float>(position.y());
    if (deliver_view_navigation(input)) {
        nav_dragging_ = view_gesture_is_navigation(
            view_navigation_gesture(input.button, input.shift, ViewPointerPhase::Press));
        nav_button_ = input.button;
        nav_shift_ = input.shift;   // 拖拽期间的手势由**按下那一刻**决定（见 mouseMoveEvent 的注）
        event->accept();
        return;
    }
    if (gizmo_ == nullptr) {
        QRhiWidget::mousePressEvent(event);
        return;
    }
    const float offset = widget_pixel_corrupt() ? 1.0f : 0.0f;   // 测试注入（默认 0）
    gizmo_events_.has_session = true;
    gizmo_events_.width = width();
    gizmo_events_.height = height();
    // ★ 票 18：会话处在"抓取模式"时，按下走的是 press_grab()（先按选中的骨做**屏幕空间手柄命中**，
    //   抓住了才开始拖）★ —— 于是真窗口里"鼠标真的抓住了红箭头"这句话由控件这一条路自己完成。
    const float px = static_cast<float>(position.x()) + offset;
    const float py = static_cast<float>(position.y()) + offset;
    gizmo_events_.press = gizmo_->grab_armed() ? gizmo_->press_grab(px, py) : gizmo_->press(px, py);
    gizmo_events_.events += 1;
    event->accept();
}

void Viewport::mouseMoveEvent(QMouseEvent *event) {
    // ★ 票 10：中键（或 Shift+中键）按着的时候，move 是**导航拖拽**（orbit / pan）——它不进拾取那条路。
    //   修饰键按**这一次事件**自己的状态解释（拖拽中途按下/松开 Shift = 从 orbit 换成 pan —— 与真值表一致）。
    if (nav_dragging_) {
        const QPointF nav_position = event->position();
        ViewNavigationEvent input;
        input.phase = ViewPointerPhase::Drag;
        input.button = nav_button_;
        // ★ 一次拖拽**只有一个手势**：拖拽中沿用它**按下那一刻**的修饰键（拖到一半按/松 Shift
        //   不换手势）—— 于是"Shift+中键拖 = pan"这句话在整段拖拽里都成立。★
        input.shift = nav_shift_;
        input.x = static_cast<float>(nav_position.x());
        input.y = static_cast<float>(nav_position.y());
        deliver_view_navigation(input);
        event->accept();
        return;
    }
    if (gizmo_ == nullptr) {
        QRhiWidget::mouseMoveEvent(event);
        return;
    }
    // 只在拖拽中喂给会话（悬停时的 move 不是编辑动作，会话也会拒）。
    if (gizmo_->dragging()) {
        const QPointF position = event->position();
        gizmo_events_.has_session = true;
        gizmo_events_.width = width();
        gizmo_events_.height = height();
        const float offset = widget_pixel_corrupt() ? 1.0f : 0.0f;   // 测试注入（默认 0）
        gizmo_events_.move = gizmo_->move(static_cast<float>(position.x()) + offset,
                                          static_cast<float>(position.y()) + offset);
        gizmo_events_.events += 1;
    }
    event->accept();
}

void Viewport::mouseReleaseEvent(QMouseEvent *event) {
    // ★ 票 10：中键松开 = 那一次导航拖拽的收尾（照样交给回调：它要在结论里说"这一次拖拽结束了"，
    //   并且**不**把它交给拾取那条路）。左键松开走下面那条老路。★
    if (nav_dragging_ && view_button_of(event->button()) == nav_button_) {
        ViewNavigationEvent input;
        input.phase = ViewPointerPhase::Release;
        input.button = nav_button_;
        input.shift = nav_shift_;   // 与 press / drag 同一个手势（见 mouseMoveEvent 的注）
        const QPointF nav_position = event->position();
        input.x = static_cast<float>(nav_position.x());
        input.y = static_cast<float>(nav_position.y());
        deliver_view_navigation(input);
        nav_dragging_ = false;
        event->accept();
        return;
    }
    if (gizmo_ == nullptr) {
        QRhiWidget::mouseReleaseEvent(event);
        return;
    }
    if (gizmo_->dragging()) {
        gizmo_events_.has_session = true;
        gizmo_events_.width = width();
        gizmo_events_.height = height();
        gizmo_events_.release = gizmo_->release();
        gizmo_events_.events += 1;
    }
    event->accept();
}

// ★ 票 10：滚轮 = 推拉（zoom）。一格 = 120 单位（Qt 的约定）；横向滚 / 零滚动**不是**导航。
// 正 = 上滚 = 推近（distance 变小）—— 符号由 editor_camera.cpp 的 editor_camera_zoom() 定，这里只报格数。
void Viewport::wheelEvent(QWheelEvent *event) {
    const int steps = event->angleDelta().y() / 120;
    if (steps == 0) {
        QRhiWidget::wheelEvent(event);
        return;
    }
    const QPointF nav_position = event->position();
    ViewNavigationEvent input;
    input.phase = ViewPointerPhase::Wheel;
    input.button = ViewPointerButton::Other;
    input.shift = (event->modifiers() & Qt::ShiftModifier) != 0;
    input.x = static_cast<float>(nav_position.x());
    input.y = static_cast<float>(nav_position.y());
    input.steps = steps;
    if (deliver_view_navigation(input)) {
        event->accept();
        return;
    }
    QRhiWidget::wheelEvent(event);
}

std::vector<GizmoOpResult> Viewport::run_gizmo_ops(const std::vector<GizmoOp> &ops) {
    std::vector<GizmoOpResult> out;
    if (gizmo_ == nullptr) return out;
    for (std::size_t i = 0; i < ops.size(); i++) {
        const GizmoOp &op = ops[i];
        const int index = static_cast<int>(i);
        if (op.kind == GizmoOp::Kind::SelectBone) {
            // 直接点名一根骨：它不是鼠标动作（无头脚本用），走会话自己的那条路。
            gizmo_->disarm_drag();
            out.push_back(gizmo_->run_op(op, index));
            continue;
        }
        if (op.kind == GizmoOp::Kind::Pick || op.kind == GizmoOp::Kind::Hit) {
            gizmo_->disarm_drag();
            gizmo_->disarm_grab();   // 纯拾取/命中：不备手柄
            if (op.kind == GizmoOp::Kind::Hit) {
                // 票 18：屏幕空间命中是**会话级**的查询（没有"鼠标事件"这一步）——
                // 控件这一路要的是"按下 -> 抓住手柄 -> 拖动"，那是 Grab（见下）。
                out.push_back(gizmo_->run_op(op, index));
                continue;
            }
            deliver_gizmo_mouse(QEvent::MouseButtonPress, op.px, op.py, true);
            GizmoOpResult result = gizmo_events_.press;
            result.index = index;
            result.kind = "pick";
            result.px = op.px;
            result.py = op.py;
            out.push_back(result);
            continue;
        }
        GizmoDragSpec spec;
        spec.handle = op.handle;
        spec.space = op.space;
        spec.constraint = op.constraint;
        spec.snap = op.snap;
        const bool grab = (op.kind == GizmoOp::Kind::Grab);
        if (grab) {
            // ★ 票 18：抓取 —— 手柄**不由脚本点名**（spec.handle 是占位），由控件这一路的
            //   press_grab() 在屏幕空间里决定（这正是本票补上的那一段）。
            gizmo_->set_grab_spec(spec, op.mode);
        } else {
            gizmo_->disarm_grab();
            gizmo_->set_drag_spec(spec);
        }
        deliver_gizmo_mouse(QEvent::MouseButtonPress, op.x0, op.y0, true);
        const GizmoOpResult press = gizmo_events_.press;
        if (!press.ok) {
            gizmo_->disarm_drag();
            gizmo_->disarm_grab();
            GizmoOpResult failed = press;
            failed.index = index;
            failed.kind = grab ? "grab" : "drag";
            failed.px = op.x0;
            failed.py = op.y0;
            out.push_back(failed);
            continue;
        }
        // 拖拽中的 move：**按键是按下的**（buttons = LeftButton）—— 真实鼠标拖拽就是这样，
        // 而且 Qt 自己分发时看得见这一点（票 18 实测：真窗口下按下的 move 才被投递到控件）。
        deliver_gizmo_mouse(QEvent::MouseMove, op.x1, op.y1, true);
        const GizmoOpResult moved = gizmo_events_.move;
        if (!moved.ok) {
            gizmo_->disarm_drag();
            gizmo_->disarm_grab();
            GizmoOpResult failed = press;
            failed.ok = false;
            failed.error = moved.error;
            failed.index = index;
            failed.kind = grab ? "grab" : "drag";
            out.push_back(failed);
            continue;
        }
        deliver_gizmo_mouse(QEvent::MouseButtonRelease, op.x1, op.y1, false);
        gizmo_->disarm_drag();
        gizmo_->disarm_grab();
        GizmoOpResult combined = combine_drag_results(press, gizmo_events_.release, index);
        combined.kind = grab ? "grab" : "drag";
        combined.px = op.x0;
        combined.py = op.y0;
        combined.px2 = op.x1;
        combined.py2 = op.y1;
        // 票 18：抓取这条路上"没抓住手柄"= 这一步失败（脚本要的就是"真的抓住了"）。
        if (grab && !combined.handle_hit.hit) {
            combined.ok = false;
            combined.error = press.error.empty()
                                 ? ("[FAIL] viewport grab: 像素 (" + std::to_string(op.x0) + ", " +
                                    std::to_string(op.y0) + ") 没抓住任何手柄（脚本要的是\"按下 -> 抓住手柄\"）")
                                 : press.error;
        }
        out.push_back(combined);
    }
    return out;
}

}  // namespace gui
}  // namespace mmdm
