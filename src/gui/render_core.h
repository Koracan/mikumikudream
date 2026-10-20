#pragma once

#include "cpu_render/material_segment.h"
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
    // 交错顶点流，每顶点 cpu_render::kViewportVertexFloats 个 float；模型管线只声明位置与法线两组。
    const float *vertices = nullptr;
    std::size_t vertex_floats = 0;
    const std::uint32_t *indices = nullptr;
    std::size_t index_count = 0;
    // 一次绘制一段；颜色来自这一段自己的 diffuse。
    const cpu_render::MaterialSegment *materials = nullptr;
    std::size_t material_count = 0;
    // 这个实例的贴图表与贴图的解析根（借来的，画这一帧期间有效）。
    const char *const *textures = nullptr;
    std::size_t texture_count = 0;
    const char *model_path = nullptr;
    // 装配交过来的顶点已经是世界坐标，这一格随批次一起交过来，绘制时不再次施加。
    const Mat4 *model_matrix = nullptr;
    // 装配那一批里这一实例的号，只用于拒绝里的点名。
    std::size_t index = 0;
};

// 一帧里的一条线段。世界坐标的那一份过深度（会被模型挡住），像素坐标的那一份画在最上层。
struct RenderCoreWire {
    Vec3 from;
    Vec3 to;
    float colour[3] = {1.0f, 1.0f, 1.0f};
};

struct RenderCoreFrame {
    // 渲染目标那一对像素，即视口矩形。
    QSize pixels;
    // projection 乘 view，行主序，与着色器里 row_major mul(viewproj, p) 同一约定。
    Mat4 view_projection;
    std::vector<RenderCoreInstance> instances;
    // 实例那一格借出去的贴图表指向这里：帧活多久，这些指针表就活多久。
    std::vector<std::vector<const char *>> texture_tables;
    // 世界坐标的线：网格与坐标轴。
    std::vector<RenderCoreWire> in_the_world;
    // 像素坐标的线（左上角原点、y 向下）：手柄，不写也不看深度。
    std::vector<RenderCoreWire> on_the_screen;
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

    bool prepare(QRhi *graphics, QRhiRenderTarget *target, const RenderCoreDisplay &display, std::string *failure);
    bool upload(QRhiCommandBuffer *cb, const RenderCoreFrame &frame, Upload *uploaded, std::string *failure);
    void draw(QRhiCommandBuffer *cb, const RenderCoreFrame &frame);
    void release();

    bool ready() const { return ready_; }
    QRhiGraphicsPipeline *pipeline() const { return pipeline_; }
    const RenderCoreDisplay &display() const { return display_; }

  private:
    void drop_geometry();

    QRhi *graphics_ = nullptr;
    QRhiRenderTarget *target_ = nullptr; // 借来的，不释放
    RenderCoreDisplay display_;
    QRhiBuffer *uniform_buffer_ = nullptr;
    QRhiShaderResourceBindings *shader_resources_ = nullptr;
    // 模型管线的着色资源布局要一份"有一段材质"的样子，建管线时还不知道这一帧有几段：这一份占位。
    QRhiBuffer *placeholder_material_buffer_ = nullptr;
    QRhiShaderResourceBindings *placeholder_material_resources_ = nullptr;
    // 一帧的每段材质 uniform 与逐段的着色资源（绘制时只切换这一族）。
    QRhiBuffer *material_buffer_ = nullptr;
    std::vector<QRhiShaderResourceBindings *> material_resources_;
    //   两条模型管线只差剔除这一格；绘制时按段的声明挑一条。
    QRhiGraphicsPipeline *pipeline_ = nullptr;
    QRhiGraphicsPipeline *pipeline_cull_none_ = nullptr;
    // 世界的那些线（网格与坐标轴）读上面那一份相机；手柄那一份读像素矩阵，于是两处各有一份 uniform。
    QRhiBuffer *pixel_uniform_buffer_ = nullptr;
    QRhiShaderResourceBindings *pixel_shader_resources_ = nullptr;
    QRhiGraphicsPipeline *world_wire_pipeline_ = nullptr;
    QRhiGraphicsPipeline *screen_wire_pipeline_ = nullptr;
    QRhiBuffer *world_wire_buffer_ = nullptr;
    std::uint32_t world_wire_vertices_ = 0;
    QRhiBuffer *screen_wire_buffer_ = nullptr;
    std::vector<QRhiBuffer *> vertex_buffers_;
    std::vector<QRhiBuffer *> index_buffers_;
    std::vector<std::uint32_t> index_counts_;
    bool ready_ = false;
};

} // namespace gui
} // namespace mmdm
