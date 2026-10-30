#pragma once

#include "eval/math.h"
#include "session/bone_overlay.h"

#include <QtCore/QSize>
#include <rhi/qrhi.h>

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   这一层每拍自己数的账：画了几次、把这一拍展开了几次、展开时 CPU 写了几个顶点、它手上那两块动态
//   顶点缓冲各有多大（字节）。读者是上传账那三格与 render_frame 那一行的四格。
struct BoneOverlayReading {
    std::size_t beats = 0;
    std::size_t rebuilds = 0;
    std::size_t expanded_vertices = 0;
    std::size_t capacity_bytes = 0;
};

//   骨骼叠加层：一块模板（圆环 / 方块 / 菱形 / 叉 / 一段线角）加每骨一份记录，绘制时由 GPU 把模板贴到
//   每份记录上。输入没变就一次也不重建；注入 $MMDM_OVERLAY_EXPAND_EVERY_DRAW 时退回每拍在 CPU 上把
//   模板展开成整条顶点流（同一条算术，所以两臂的画面逐字节相同）。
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

    //   这一拍：像素矩阵先记下；输入变了才重建（注入时每拍重建）。更新都记进 batch。
    void record_the_beat(QRhiResourceUpdateBatch *batch, const BoneOverlayFacts &facts, const QSize &pixels,
                         float scale, const Mat4 &view_projection, const float *pixel_matrix);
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
    //   一次重建的产物：顶点流（模板或展开后的顶点）、每骨（或每次绘制）一份的记录表、绘制次序。
    struct Stream {
        std::vector<float> vertices;
        std::vector<float> records;
        std::vector<OverlayDraw> draws;
        std::size_t expanded = 0;
    };

    bool build_the_template(float scale);
    void build_the_stream(const BoneOverlayFacts &facts, const QSize &pixels, float scale, const Mat4 &view_projection,
                          bool expand, Stream *stream) const;
    std::uint64_t the_identity_of(const BoneOverlayFacts &facts, const QSize &pixels, float scale,
                                  const Mat4 &view_projection) const;
    bool ensure_the_vertex_buffer(std::size_t floats);
    bool ensure_the_record_buffer(std::size_t records);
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
    //   模板那一份：随 scale 变，变了才重建。
    std::vector<float> template_vertices_;
    PieceRange pieces_[kPieceCount];
    float template_scale_ = 0.0f;
    //   这一拍真的拿在手上的那一份，以及它是按哪一份输入展开的。
    std::uint64_t identity_ = 0;
    bool holds_a_stream_ = false;
    bool holds_an_expanded_stream_ = false;
    std::vector<OverlayDraw> draws_;
    BoneOverlayReading reading_;
};

} // namespace gui
} // namespace mmdm
