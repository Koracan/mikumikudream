#pragma once

#include "core/math.h"
#include "session/bone_overlay.h"

#include <QtCore/QSize>
#include <rhi/qrhi.h>

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   这一层每拍自己数的账：画了几次、把这一拍重建了几次、它手上那两块动态顶点缓冲各有多大（字节）。
//   读者是上传账那三格与 render_frame 那一行的三格。
struct BoneOverlayReading {
    std::size_t beats = 0;
    std::size_t rebuilds = 0;
    std::size_t capacity_bytes = 0;
};

//   叠加层：两半，画法不同但只在这一处画。骨标记那一半是一块模板（圆环 / 方块 / 菱形 / 叉 / 一段线角）加每骨
//   一份记录，由 GPU 把模板贴到每份记录上；场景相机那只视锥是另一条管线（世界里的线段、过深度）。输入没变就
//   一次也不重建。
class BoneOverlayLayer {
  public:
    BoneOverlayLayer() = default;
    ~BoneOverlayLayer();
    BoneOverlayLayer(const BoneOverlayLayer &) = delete;
    BoneOverlayLayer &operator=(const BoneOverlayLayer &) = delete;

    //   一台设备与一个渲染目标那一份：管线、uniform 与缓冲。换设备或换目标就整套重来。
    bool prepare(QRhi *graphics, QRhiRenderTarget *target, quint32 sample_count, std::string *failure);
    void release();
    bool prepared_for(QRhi *graphics, QRhiRenderTarget *target) const;

    //   这一拍的两份矩阵先记下：记录摆在哪由 view_projection 说（NDC y 向上），视锥那条管线的 uniform 读
    //   clip_view_projection（这块设备的 NDC），标记读 pixel_matrix。输入变了才重建。更新都记进 batch。
    void record_beat(QRhiResourceUpdateBatch *batch, const mmdm::values::BoneOverlayFacts &facts, const QSize &pixels,
                     float scale, const Mat4 &view_projection, const Mat4 &clip_view_projection,
                     const Mat4 &pixel_matrix);
    void draw(QRhiCommandBuffer *cb);

    const BoneOverlayReading &reading() const { return reading_; }

  private:
    //   模板的每一块：它在顶点流里的起点与顶点数。块内的顶点是局部偏移（标记）或 (u, v)（线角）。
    enum OverlayPiece {
        kCircleStroke = 0,
        kCircleFill,
        kCircleSolid,
        kSquareStroke,
        kSquareFill,
        kSquareSolid,
        kCross,
        kDiamondStroke,
        kDiamondFill,
        kDiamondSolid,
        kBoneLine,
        kCameraGaze,
        kPieceCount
    };
    struct PieceRange {
        std::int32_t first = 0;
        std::int32_t count = 0;
    };
    struct OverlayDraw {
        std::int32_t first = 0;
        std::int32_t count = 0;
        std::int32_t record = 0;
    };
    //   一次重建的产物：顶点流（模板或展开后的顶点）、每骨（或每次绘制）一份的记录表、绘制次序，
    //   以及视锥那条管线要的那一串世界线顶点。
    struct Stream {
        std::vector<float> vertices;
        std::vector<float> records;
        std::vector<OverlayDraw> draws;
        std::vector<float> frustum;
    };

    bool build_template(float scale);
    void build_stream(const mmdm::values::BoneOverlayFacts &facts, const QSize &pixels, float scale,
                      const Mat4 &view_projection, Stream *stream) const;
    std::uint64_t identity_of(const mmdm::values::BoneOverlayFacts &facts, const QSize &pixels, float scale,
                              const Mat4 &view_projection) const;
    bool ensure_vertex_buffer(std::size_t floats);
    bool ensure_record_buffer(std::size_t records);
    bool ensure_frustum_buffer(std::size_t floats);
    bool upload(std::string *failure);

    QRhi *graphics_ = nullptr;
    QRhiRenderTarget *target_ = nullptr;
    QRhiBuffer *uniform_ = nullptr;
    QRhiShaderResourceBindings *resources_ = nullptr;
    QRhiGraphicsPipeline *pipeline_ = nullptr;
    QRhiBuffer *vertex_buffer_ = nullptr;
    std::size_t vertex_capacity_ = 0;
    QRhiBuffer *record_buffer_ = nullptr;
    std::size_t record_capacity_ = 0;
    //   视锥那一半：它自己的一条管线（过深度）、一份相机矩阵与一块顶点缓冲。
    QRhiBuffer *frustum_uniform_ = nullptr;
    QRhiShaderResourceBindings *frustum_resources_ = nullptr;
    QRhiGraphicsPipeline *frustum_pipeline_ = nullptr;
    QRhiBuffer *frustum_buffer_ = nullptr;
    std::size_t frustum_capacity_ = 0;
    std::uint32_t frustum_vertices_ = 0;
    //   模板那一份：随 scale 变，变了才重建。
    std::vector<float> template_vertices_;
    PieceRange pieces_[kPieceCount];
    float template_scale_ = 0.0f;
    //   这一拍真的拿在手上的那一份，以及它是按哪一份输入展开的。
    std::uint64_t identity_ = 0;
    bool holds_a_stream_ = false;
    std::vector<OverlayDraw> draws_;
    BoneOverlayReading reading_;
};

} // namespace gui
} // namespace mmdm
