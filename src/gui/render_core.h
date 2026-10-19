#pragma once

#include "cpu_render/vertex_format.h"
#include "eval/math.h"

#include <QtCore/QSize>
#include <QtGui/QColor>
#include <rhi/qrhi.h>

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   「渲染到纹理」核心（票 05）：给一个图形设备、一个渲染目标、一对像素、一批帧视图与一份显示
//   选项，它就画出这一帧。视口控件是它的**第一个**调用方（票 06 的 gpu 渲染器是第二个，吃同一个
//   东西、画同一份）。
//
//   画法只有这一处：着色器字面量、顶点布局、管线、相机 uniform、清屏那一步都住在这里，调用方
//   手里没有第二份可以漂走的副本 —— "窗口里画的"与"渲染一帧画的"因此在构造上不可能变成两套。
//
//   它**不拥有**调用方的渲染目标：prepare() 把那一份借进来（此后画的就是它），释放由调用方。
//   它**拥有**自己建的那些 QRhi 资源：管线、uniform、着色器绑定，以及每一批几何的顶点 / 索引
//   buffer（upload() 交一批就取代上一批，release() 全放掉）。

//   一个实例在这一帧里的那份输入：装配交过来的那一批，逐实例。
struct RenderCoreInstance {
    //   一条交错顶点流：每顶点 cpu_render::kViewportVertexFloats 个 float（九格，见 vertex_format.h）。
    const float *vertices = nullptr;
    std::size_t vertex_floats = 0;
    const std::uint32_t *indices = nullptr;
    std::size_t index_count = 0;
    //   这一实例摆在哪。装配交过来的顶点**已经是世界坐标**（摆放已经烘进顶点流），所以画的时候
    //   不重复施加它；它随这一批一起交过来，是让"这一批摆在哪"在帧视图里自报，而不是去别处查。
    const Mat4 *model_matrix = nullptr;
    //   装配那一批里这一实例的号（点名用：建不出 buffer 时那句拒绝要说得清是哪一个）。
    std::size_t index = 0;
};

//   一次要画的那一帧：一对像素 + 相机 + 这一批帧视图。
struct RenderCoreFrame {
    //   渲染目标那一对像素（视口矩形）。控件交的就是 renderTarget()->pixelSize()。
    QSize pixels;
    //   相机那一份 4x4：projection × view 已经乘好（行主序，与着色器里 row_major mul(viewproj, p)
    //   同一约定），它就是要进 cbuffer 的那一格。
    Mat4 view_projection;
    std::vector<RenderCoreInstance> instances;
};

//   一份显示选项。本票只有清屏色这一格（网格 / 坐标轴 / 手柄的开关随票 06 的显示声明进来）。
struct RenderCoreDisplay {
    //   这一帧的清屏色由**调用方**给：核心不留第二份颜色字面量。把窗口背景改成中灰 63,63,63
    //   是票 06 的事，那一票改的是调用方交进来的这一格。
    QColor clear_colour;
};

class RenderCore {
public:
    //   一次 upload 的账（"这一批上去了几个实例、多少字节"）。
    //   **身份**不在这里：那是调用方自己那一批的事（视口把装配交进来的那一格记进 UploadRecord）。
    struct Upload {
        std::size_t instances = 0;
        std::size_t vertex_bytes = 0;
        std::size_t index_bytes = 0;
    };

    RenderCore() = default;
    ~RenderCore();
    RenderCore(const RenderCore &) = delete;
    RenderCore &operator=(const RenderCore &) = delete;

    //   ① 把这个设备上那份画法建起来：uniform / 着色器绑定 / 顶点布局 / 管线。渲染目标是借来的。
    bool prepare(QRhi *graphics, QRhiRenderTarget *target, const RenderCoreDisplay &display,
                 std::string *failure);
    //   ② 把这一批帧视图的几何传上去（建 buffer + uploadStaticBuffer，一次 resourceUpdate 交出去）。
    //   交成功就取代上一批；uploaded 非空时填这一批的账。
    bool upload(QRhiCommandBuffer *cb, const RenderCoreFrame &frame, Upload *uploaded,
                std::string *failure);
    //   ③ 画这一帧：相机 uniform、清屏、视口、管线，逐实例一次 drawIndexed。prepare + upload 都成了
    //   之后它一定会画完（失败在它们那两步里已经点名）。
    void draw(QRhiCommandBuffer *cb, const RenderCoreFrame &frame);
    //   ④ 全放掉（控件 releaseResources 那条路，以及"这一批变了要重建"那条路）。
    void release();

    bool ready() const { return ready_; }
    QRhiGraphicsPipeline *pipeline() const { return pipeline_; }
    const RenderCoreDisplay &display() const { return display_; }

private:
    void drop_geometry();

    QRhi *graphics_ = nullptr;
    QRhiRenderTarget *target_ = nullptr;   //   借来的：核心不拥有也不释放它
    RenderCoreDisplay display_;
    QRhiBuffer *uniform_buffer_ = nullptr;
    QRhiShaderResourceBindings *shader_resources_ = nullptr;
    QRhiGraphicsPipeline *pipeline_ = nullptr;
    std::vector<QRhiBuffer *> vertex_buffers_;
    std::vector<QRhiBuffer *> index_buffers_;
    std::vector<std::uint32_t> index_counts_;
    bool ready_ = false;
};

}  // namespace gui
}  // namespace mmdm
