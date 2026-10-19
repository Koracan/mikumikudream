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

// 渲染到纹理核心：设备、渲染目标、一对像素、一批帧视图、一份显示选项进来，这一帧就画出去。
// 视口控件是它的第一个调用方。它不拥有调用方的渲染目标，只拥有自己建的管线、uniform 与几何 buffer。
struct RenderCoreInstance {
    // 交错顶点流，每顶点 cpu_render::kViewportVertexFloats 个 float。
    const float *vertices = nullptr;
    std::size_t vertex_floats = 0;
    const std::uint32_t *indices = nullptr;
    std::size_t index_count = 0;
    // 装配交过来的顶点已经是世界坐标，这一格随批次一起交过来，绘制时不再次施加。
    const Mat4 *model_matrix = nullptr;
    // 装配那一批里这一实例的号，只用于拒绝里的点名。
    std::size_t index = 0;
};

struct RenderCoreFrame {
    // 渲染目标那一对像素，即视口矩形。
    QSize pixels;
    // projection 乘 view，行主序，与着色器里 row_major mul(viewproj, p) 同一约定。
    Mat4 view_projection;
    std::vector<RenderCoreInstance> instances;
};

struct RenderCoreDisplay {
    // 清屏色由调用方给，核心不留第二份颜色字面量。
    QColor clear_colour;
};

class RenderCore {
public:
    // 这一次上传的账；身份不在这里，那是调用方自己那一批的事。
    struct Upload {
        std::size_t instances = 0;
        std::size_t vertex_bytes = 0;
        std::size_t index_bytes = 0;
    };

    RenderCore() = default;
    ~RenderCore();
    RenderCore(const RenderCore &) = delete;
    RenderCore &operator=(const RenderCore &) = delete;

    bool prepare(QRhi *graphics, QRhiRenderTarget *target, const RenderCoreDisplay &display,
                 std::string *failure);
    bool upload(QRhiCommandBuffer *cb, const RenderCoreFrame &frame, Upload *uploaded,
                std::string *failure);
    void draw(QRhiCommandBuffer *cb, const RenderCoreFrame &frame);
    void release();

    bool ready() const { return ready_; }
    QRhiGraphicsPipeline *pipeline() const { return pipeline_; }
    const RenderCoreDisplay &display() const { return display_; }

private:
    void drop_geometry();

    QRhi *graphics_ = nullptr;
    QRhiRenderTarget *target_ = nullptr;   // 借来的，不释放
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
