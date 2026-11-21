#include "gpu_render/bone_overlay_layer.h"

#include "core/env.h"
#include "gpu_render/shader_source.h"
#include "gpu_render/wire_lines.h"

#include <cmath>
#include <cstdio>
#include <cstring>

namespace mmdm {
namespace gui {
namespace {

//   顶点流的一格：局部偏移 x / y（标记）或 (u, v)（线角），第三格是颜色槽。
constexpr int kCornerFloats = 3;
constexpr int kCornerStride = kCornerFloats * static_cast<int>(sizeof(float));
//   一份记录：起点、终点、线的法向、三族颜色。骨骼线的颜色走描边那一格。
constexpr int kRecordFloats = 16;
constexpr int kRecordStride = kRecordFloats * static_cast<int>(sizeof(float));
constexpr int kOriginCell = 0;
constexpr int kEndCell = 2;
constexpr int kNormalCell = 4;
constexpr int kStrokeCell = 6;
constexpr int kMiddleCell = 9;
constexpr int kSolidCell = 12;
//   一圈标记 32 段：与规格里那一张参照图同一个数。
constexpr int kMarkerCircleSegments = 32;
constexpr int kUniformBytes = 256;

const char *const kVertexShaderHlsl = R"Hlsl(
cbuffer Pixels : register(b0)
{
    row_major float4x4 pixels;
};

struct VSInput
{
    float3 corner : TEXCOORD0;
    float4 ends   : TEXCOORD1;
    float4 sides  : TEXCOORD2;
    float4 paint  : TEXCOORD3;
    float4 fill   : TEXCOORD4;
};

struct VSOutput
{
    float4 clip_pos : SV_Position;
    float3 color    : TEXCOORD0;
};

float3 colour(float slot, float3 stroke, float3 middle, float3 solid)
{
    if (slot > 2.5)
        return stroke;
    if (slot > 1.5)
        return solid;
    if (slot > 0.5)
        return middle;
    return stroke;
}

VSOutput main(VSInput input)
{
    VSOutput output;
    const float3 stroke = float3(input.sides.z, input.sides.w, input.paint.x);
    const float3 middle = float3(input.paint.y, input.paint.z, input.paint.w);
    const float3 solid = float3(input.fill.x, input.fill.y, input.fill.z);
    float2 at;
    if (input.corner.z > 2.5)
    {
        const float2 line_end = input.corner.y > 0.5 ? input.ends.zw : input.ends.xy;
        at = line_end + input.sides.xy * input.corner.x;
    }
    else
    {
        at = input.ends.xy + input.corner.xy;
    }
    output.clip_pos = mul(pixels, float4(at, 0.0, 1.0));
    output.color = colour(input.corner.z, stroke, middle, solid);
    return output;
}
)Hlsl";

const char *const kFragmentShaderHlsl = R"Hlsl(
struct PSInput
{
    float4 clip_pos : SV_Position;
    float3 color    : TEXCOORD0;
};

float4 main(PSInput input) : SV_Target0
{
    return float4(input.color, 1.0);
}
)Hlsl";

struct ScreenPoint {
    float x = 0.0f;
    float y = 0.0f;
};

bool project_to_screen(const Mat4 &view_projection, const QSize &pixels, const Vec3 &point, ScreenPoint *out) {
    const float *m = view_projection.m;
    const float clip_x = m[0] * point.x + m[1] * point.y + m[2] * point.z + m[3];
    const float clip_y = m[4] * point.x + m[5] * point.y + m[6] * point.z + m[7];
    const float clip_w = m[12] * point.x + m[13] * point.y + m[14] * point.z + m[15];
    if (!(clip_w > 0.0f))
        return false;
    out->x = (clip_x / clip_w * 0.5f + 0.5f) * static_cast<float>(pixels.width());
    out->y = (0.5f - clip_y / clip_w * 0.5f) * static_cast<float>(pixels.height());
    return true;
}

//   一个世界方向在那个点上落到屏幕上的方向：走投影的导数，于是不必在轴上去取第二个点。
bool screen_direction_of(const Mat4 &view_projection, const QSize &pixels, const Vec3 &point, const Vec3 &axis,
                         ScreenPoint *out) {
    const float *m = view_projection.m;
    float clip[4];
    for (int row = 0; row < 4; row++)
        clip[row] = m[row * 4 + 0] * point.x + m[row * 4 + 1] * point.y + m[row * 4 + 2] * point.z + m[row * 4 + 3];
    if (!(clip[3] > 0.0f))
        return false;
    float along[4];
    for (int row = 0; row < 4; row++)
        along[row] = m[row * 4 + 0] * axis.x + m[row * 4 + 1] * axis.y + m[row * 4 + 2] * axis.z;
    const float square = clip[3] * clip[3];
    const float ndc_x = (along[0] * clip[3] - clip[0] * along[3]) / square;
    const float ndc_y = (along[1] * clip[3] - clip[1] * along[3]) / square;
    out->x = ndc_x * 0.5f * static_cast<float>(pixels.width());
    out->y = -ndc_y * 0.5f * static_cast<float>(pixels.height());
    return true;
}

ScreenPoint on_circle(float radius, float turn) {
    return ScreenPoint{radius * std::cos(turn), radius * std::sin(turn)};
}

ScreenPoint square_corner(float half, int corner) {
    const float signs[4][2] = {{-1.0f, -1.0f}, {1.0f, -1.0f}, {1.0f, 1.0f}, {-1.0f, 1.0f}};
    return ScreenPoint{half * signs[corner][0], half * signs[corner][1]};
}

ScreenPoint diamond_corner(float radius, int corner) {
    return on_circle(radius, kPi * 0.25f + kPi * 0.5f * static_cast<float>(corner));
}

void push_corner(std::vector<float> &vertices, const ScreenPoint &point, float slot) {
    vertices.push_back(point.x);
    vertices.push_back(point.y);
    vertices.push_back(slot);
}

void push_triangle(std::vector<float> &vertices, const ScreenPoint &a, const ScreenPoint &b, const ScreenPoint &c,
                   float slot) {
    push_corner(vertices, a, slot);
    push_corner(vertices, b, slot);
    push_corner(vertices, c, slot);
}

//   一条有宽度的线段（一个四边形）：四个角是起点 / 终点各偏外法向，与绘制处那一条算式逐字相同。
void push_line_quad(std::vector<float> &vertices, const ScreenPoint &from, const ScreenPoint &to, float half_width,
                    float slot) {
    const float dx = to.x - from.x;
    const float dy = to.y - from.y;
    const float len = std::sqrt(dx * dx + dy * dy);
    if (!(len > 0.0f))
        return;
    const ScreenPoint normal{-dy / len * half_width, dx / len * half_width};
    const ScreenPoint head_left{from.x + normal.x, from.y + normal.y};
    const ScreenPoint head_right{from.x - normal.x, from.y - normal.y};
    const ScreenPoint tip_right{to.x - normal.x, to.y - normal.y};
    const ScreenPoint tip_left{to.x + normal.x, to.y + normal.y};
    push_triangle(vertices, head_left, head_right, tip_right, slot);
    push_triangle(vertices, head_left, tip_right, tip_left, slot);
}

void push_ring(std::vector<float> &vertices, float outer, float inner, float slot) {
    for (int at = 0; at < kMarkerCircleSegments; at++) {
        const float from = 2.0f * kPi * static_cast<float>(at) / static_cast<float>(kMarkerCircleSegments);
        const float to = 2.0f * kPi * static_cast<float>(at + 1) / static_cast<float>(kMarkerCircleSegments);
        const ScreenPoint outer_from = on_circle(outer, from);
        const ScreenPoint outer_to = on_circle(outer, to);
        const ScreenPoint inner_to = on_circle(inner, to);
        const ScreenPoint inner_from = on_circle(inner, from);
        push_triangle(vertices, outer_from, outer_to, inner_to, slot);
        push_triangle(vertices, outer_from, inner_to, inner_from, slot);
    }
}

void push_disc(std::vector<float> &vertices, float radius, float slot) {
    const ScreenPoint centre{0.0f, 0.0f};
    for (int at = 0; at < kMarkerCircleSegments; at++) {
        const float from = 2.0f * kPi * static_cast<float>(at) / static_cast<float>(kMarkerCircleSegments);
        const float to = 2.0f * kPi * static_cast<float>(at + 1) / static_cast<float>(kMarkerCircleSegments);
        push_triangle(vertices, centre, on_circle(radius, from), on_circle(radius, to), slot);
    }
}

void push_square_ring(std::vector<float> &vertices, float outer, float inner, float slot) {
    for (int at = 0; at < 4; at++) {
        const ScreenPoint outer_from = square_corner(outer, at);
        const ScreenPoint outer_to = square_corner(outer, (at + 1) % 4);
        const ScreenPoint inner_to = square_corner(inner, (at + 1) % 4);
        const ScreenPoint inner_from = square_corner(inner, at);
        push_triangle(vertices, outer_from, outer_to, inner_to, slot);
        push_triangle(vertices, outer_from, inner_to, inner_from, slot);
    }
}

void push_square_solid(std::vector<float> &vertices, float half, float slot) {
    const ScreenPoint a = square_corner(half, 0);
    const ScreenPoint b = square_corner(half, 1);
    const ScreenPoint c = square_corner(half, 2);
    const ScreenPoint d = square_corner(half, 3);
    push_triangle(vertices, a, b, c, slot);
    push_triangle(vertices, a, c, d, slot);
}

void push_diamond_ring(std::vector<float> &vertices, float outer, float inner, float slot) {
    for (int at = 0; at < 4; at++) {
        const ScreenPoint outer_from = diamond_corner(outer, at);
        const ScreenPoint outer_to = diamond_corner(outer, (at + 1) % 4);
        const ScreenPoint inner_to = diamond_corner(inner, (at + 1) % 4);
        const ScreenPoint inner_from = diamond_corner(inner, at);
        push_triangle(vertices, outer_from, outer_to, inner_to, slot);
        push_triangle(vertices, outer_from, inner_to, inner_from, slot);
    }
}

void push_diamond_solid(std::vector<float> &vertices, float radius, float slot) {
    const ScreenPoint a = diamond_corner(radius, 0);
    const ScreenPoint b = diamond_corner(radius, 1);
    const ScreenPoint c = diamond_corner(radius, 2);
    const ScreenPoint d = diamond_corner(radius, 3);
    push_triangle(vertices, a, b, c, slot);
    push_triangle(vertices, a, c, d, slot);
}

//   固定轴那一档的记号：两条 45 度的斜杠穿过圆心，伸到描边的内缘。
void push_cross(std::vector<float> &vertices, float reach, float half_width, float slot) {
    const float arm = reach * 0.70710678f;
    push_line_quad(vertices, ScreenPoint{-arm, -arm}, ScreenPoint{arm, arm}, half_width, slot);
    push_line_quad(vertices, ScreenPoint{arm, -arm}, ScreenPoint{-arm, arm}, half_width, slot);
}

//   骨线的那一块模板：六个角是 (u, v)（+1 是法向那一侧，v = 0 是起点、1 是终点）。
void push_bone_line(std::vector<float> &vertices) {
    const ScreenPoint corners[6] = {{1.0f, 0.0f}, {-1.0f, 0.0f}, {-1.0f, 1.0f},
                                    {1.0f, 0.0f}, {-1.0f, 1.0f}, {1.0f, 1.0f}};
    for (const ScreenPoint &corner : corners)
        push_corner(vertices, corner, 3.0f);
}

const float *stroke_colour_of(const mmdm::values::BoneOverlayBoneFacts &bone, bool selected) {
    if (bone.ik_link && !bone.ik_bone)
        return mmdm::values::kIkColour;
    return selected ? mmdm::values::kSelectedColour : mmdm::values::kPlainColour;
}

const float *line_colour_of(const mmdm::values::BoneOverlayBoneFacts &bone, bool selected) {
    if (selected)
        return mmdm::values::kSelectedLineColour;
    return (bone.ik_link && !bone.ik_bone) ? mmdm::values::kIkColour : mmdm::values::kPlainColour;
}

std::size_t push_record(std::vector<float> &records, const ScreenPoint &origin, const ScreenPoint &end,
                        const ScreenPoint &normal, const float *stroke, const float *middle, const float *solid) {
    const std::size_t index = records.size() / kRecordFloats;
    records.resize(records.size() + kRecordFloats, 0.0f);
    float *one = &records[index * kRecordFloats];
    one[kOriginCell + 0] = origin.x;
    one[kOriginCell + 1] = origin.y;
    one[kEndCell + 0] = end.x;
    one[kEndCell + 1] = end.y;
    one[kNormalCell + 0] = normal.x;
    one[kNormalCell + 1] = normal.y;
    if (stroke != nullptr)
        std::memcpy(one + kStrokeCell, stroke, 3 * sizeof(float));
    if (middle != nullptr)
        std::memcpy(one + kMiddleCell, middle, 3 * sizeof(float));
    if (solid != nullptr)
        std::memcpy(one + kSolidCell, solid, 3 * sizeof(float));
    return index;
}

void hash_bytes(std::uint64_t *hash, const void *data, std::size_t bytes) {
    const unsigned char *one = static_cast<const unsigned char *>(data);
    for (std::size_t at = 0; at < bytes; at++) {
        *hash ^= static_cast<std::uint64_t>(one[at]);
        *hash *= 1099511628211ull;
    }
}

template <typename T> void hash_one(std::uint64_t *hash, const T &value) { hash_bytes(hash, &value, sizeof(T)); }

void hash_point(std::uint64_t *hash, const Vec3 &value) {
    hash_one(hash, value.x);
    hash_one(hash, value.y);
    hash_one(hash, value.z);
}

} // namespace

BoneOverlayLayer::~BoneOverlayLayer() { release(); }

void BoneOverlayLayer::release() {
    delete pipeline_;
    pipeline_ = nullptr;
    delete resources_;
    resources_ = nullptr;
    delete uniform_;
    uniform_ = nullptr;
    delete vertex_buffer_;
    vertex_buffer_ = nullptr;
    vertex_capacity_ = 0;
    delete record_buffer_;
    record_buffer_ = nullptr;
    record_capacity_ = 0;
    delete frustum_uniform_;
    frustum_uniform_ = nullptr;
    delete frustum_resources_;
    frustum_resources_ = nullptr;
    delete frustum_pipeline_;
    frustum_pipeline_ = nullptr;
    delete frustum_buffer_;
    frustum_buffer_ = nullptr;
    frustum_capacity_ = 0;
    frustum_vertices_ = 0;
    graphics_ = nullptr;
    target_ = nullptr;
    template_vertices_.clear();
    template_scale_ = 0.0f;
    identity_ = 0;
    holds_a_stream_ = false;
    draws_.clear();
    reading_ = BoneOverlayReading();
}

bool BoneOverlayLayer::prepared_for(QRhi *graphics, QRhiRenderTarget *target) const {
    return pipeline_ != nullptr && graphics_ == graphics && target_ == target;
}

bool BoneOverlayLayer::prepare(QRhi *graphics, QRhiRenderTarget *target, quint32 sample_count, std::string *failure) {
    release();
    graphics_ = graphics;
    target_ = target;
    uniform_ = graphics->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer, kUniformBytes);
    if (uniform_ == nullptr || !uniform_->create()) {
        *failure = "[FAIL] viewport: cannot create the uniform buffer of the bone overlay layer";
        release();
        return false;
    }
    resources_ = graphics->newShaderResourceBindings();
    resources_->setBindings(
        {QRhiShaderResourceBinding::uniformBuffer(0, QRhiShaderResourceBinding::VertexStage, uniform_)});
    if (!resources_->create()) {
        *failure = "[FAIL] viewport: cannot create the shader resource bindings of the bone overlay layer";
        release();
        return false;
    }
    //   一条顶点流（模板的角，或展开后的角）与一条每骨一份的记录：记录那一格按实例走，一次绘制读它一条。
    QRhiVertexInputLayout layout;
    layout.setBindings(
        {QRhiVertexInputBinding(static_cast<quint32>(kCornerStride)),
         QRhiVertexInputBinding(static_cast<quint32>(kRecordStride), QRhiVertexInputBinding::PerInstance)});
    layout.setAttributes({
        QRhiVertexInputAttribute(0, 0, QRhiVertexInputAttribute::Float3, 0),
        QRhiVertexInputAttribute(1, 1, QRhiVertexInputAttribute::Float4, 0),
        QRhiVertexInputAttribute(1, 2, QRhiVertexInputAttribute::Float4, 4 * static_cast<int>(sizeof(float))),
        QRhiVertexInputAttribute(1, 3, QRhiVertexInputAttribute::Float4, 8 * static_cast<int>(sizeof(float))),
        QRhiVertexInputAttribute(1, 4, QRhiVertexInputAttribute::Float4, 12 * static_cast<int>(sizeof(float))),
    });
    pipeline_ = graphics->newGraphicsPipeline();
    pipeline_->setTopology(QRhiGraphicsPipeline::Triangles);
    pipeline_->setShaderStages(
        {QRhiShaderStage(QRhiShaderStage::Vertex, make_hlsl_shader(QShader::VertexStage, kVertexShaderHlsl)),
         QRhiShaderStage(QRhiShaderStage::Fragment, make_hlsl_shader(QShader::FragmentStage, kFragmentShaderHlsl))});
    pipeline_->setVertexInputLayout(layout);
    pipeline_->setShaderResourceBindings(resources_);
    pipeline_->setRenderPassDescriptor(target->renderPassDescriptor());
    pipeline_->setDepthTest(false);
    pipeline_->setDepthWrite(false);
    pipeline_->setCullMode(QRhiGraphicsPipeline::None);
    pipeline_->setSampleCount(sample_count);
    if (!pipeline_->create()) {
        *failure = "[FAIL] viewport: cannot create the graphics pipeline of the bone overlay layer (D3DCompile"
                   " rejected its HLSL or its input layout)";
        release();
        return false;
    }
    //   视锥那一半自成一族：它是世界里的线段，过深度、写深度，相机矩阵走它自己的一份 uniform。
    frustum_uniform_ = graphics->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer, kUniformBytes);
    if (frustum_uniform_ == nullptr || !frustum_uniform_->create()) {
        *failure = "[FAIL] viewport: cannot create the camera-matrix buffer of the overlay layer's frustum";
        release();
        return false;
    }
    frustum_resources_ = graphics->newShaderResourceBindings();
    frustum_resources_->setBindings(
        {QRhiShaderResourceBinding::uniformBuffer(0, QRhiShaderResourceBinding::VertexStage, frustum_uniform_)});
    if (!frustum_resources_->create()) {
        *failure = "[FAIL] viewport: cannot create the shader resource bindings of the overlay layer's frustum";
        release();
        return false;
    }
    std::string wire_shader_failure;
    const QShader wire_vertex = load_shader(wire_source::kVertexResource, QShader::VertexStage, wire_shader_failure);
    if (!wire_vertex.isValid()) {
        *failure = wire_shader_failure;
        release();
        return false;
    }
    const QShader wire_fragment =
        load_shader(wire_source::kFragmentResource, QShader::FragmentStage, wire_shader_failure);
    if (!wire_fragment.isValid()) {
        *failure = wire_shader_failure;
        release();
        return false;
    }
    frustum_pipeline_ = graphics->newGraphicsPipeline();
    frustum_pipeline_->setTopology(QRhiGraphicsPipeline::Lines);
    frustum_pipeline_->setShaderStages({QRhiShaderStage(QRhiShaderStage::Vertex, wire_vertex),
                                        QRhiShaderStage(QRhiShaderStage::Fragment, wire_fragment)});
    frustum_pipeline_->setVertexInputLayout(wire_layout());
    frustum_pipeline_->setShaderResourceBindings(frustum_resources_);
    frustum_pipeline_->setRenderPassDescriptor(target->renderPassDescriptor());
    frustum_pipeline_->setDepthTest(true);
    frustum_pipeline_->setDepthWrite(true);
    frustum_pipeline_->setDepthOp(QRhiGraphicsPipeline::Less);
    frustum_pipeline_->setCullMode(QRhiGraphicsPipeline::None);
    frustum_pipeline_->setSampleCount(sample_count);
    if (!frustum_pipeline_->create()) {
        *failure = "[FAIL] viewport: cannot create the world-line pipeline of the overlay layer: the device"
                   " rejected wire.vert or wire.frag against the wire layout";
        release();
        return false;
    }
    return true;
}

bool BoneOverlayLayer::ensure_vertex_buffer(std::size_t floats) {
    if (vertex_buffer_ != nullptr && vertex_capacity_ >= floats)
        return true;
    delete vertex_buffer_;
    vertex_buffer_ = nullptr;
    vertex_capacity_ = 0;
    if (graphics_ == nullptr || floats == 0)
        return false;
    QRhiBuffer *fresh = graphics_->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::VertexBuffer,
                                             static_cast<quint32>(floats * sizeof(float)));
    if (fresh == nullptr || !fresh->create()) {
        delete fresh;
        return false;
    }
    vertex_buffer_ = fresh;
    vertex_capacity_ = floats;
    return true;
}

bool BoneOverlayLayer::ensure_record_buffer(std::size_t records) {
    if (record_buffer_ != nullptr && record_capacity_ >= records)
        return true;
    delete record_buffer_;
    record_buffer_ = nullptr;
    record_capacity_ = 0;
    if (graphics_ == nullptr || records == 0)
        return false;
    QRhiBuffer *fresh = graphics_->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::VertexBuffer,
                                             static_cast<quint32>(records * kRecordStride));
    if (fresh == nullptr || !fresh->create()) {
        delete fresh;
        return false;
    }
    record_buffer_ = fresh;
    record_capacity_ = records;
    return true;
}

bool BoneOverlayLayer::ensure_frustum_buffer(std::size_t floats) {
    if (frustum_buffer_ != nullptr && frustum_capacity_ >= floats)
        return true;
    delete frustum_buffer_;
    frustum_buffer_ = nullptr;
    frustum_capacity_ = 0;
    if (graphics_ == nullptr || floats == 0)
        return false;
    QRhiBuffer *fresh = graphics_->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::VertexBuffer,
                                             static_cast<quint32>(floats * sizeof(float)));
    if (fresh == nullptr || !fresh->create()) {
        delete fresh;
        return false;
    }
    frustum_buffer_ = fresh;
    frustum_capacity_ = floats;
    return true;
}

bool BoneOverlayLayer::build_template(float scale) {
    template_vertices_.clear();
    template_scale_ = scale;
    const float outer = mmdm::values::kOuterRadiusLogicalPixels * scale;
    const float stroke_inner = (mmdm::values::kOuterRadiusLogicalPixels - mmdm::values::kStrokeLogicalPixels) * scale;
    const float gap_inner = (mmdm::values::kOuterRadiusLogicalPixels - mmdm::values::kStrokeLogicalPixels -
                             mmdm::values::kGapLogicalPixels) *
                            scale;
    const float solid_half = mmdm::values::kSolidDiameterLogicalPixels * 0.5f * scale;
    const float cross_half = mmdm::values::kCrossStrokeLogicalPixels * 0.5f * scale;
    const float cross_reach = mmdm::values::kCrossReachLogicalPixels * scale;
    for (int piece = 0; piece < kPieceCount; piece++) {
        PieceRange &range = pieces_[piece];
        range.first = static_cast<std::int32_t>(template_vertices_.size() / kCornerFloats);
        switch (piece) {
        case kCircleStroke:
            push_ring(template_vertices_, outer, stroke_inner, 0.0f);
            break;
        case kCircleFill:
            push_ring(template_vertices_, stroke_inner, gap_inner, 1.0f);
            break;
        case kCircleSolid:
            push_disc(template_vertices_, solid_half, 2.0f);
            break;
        case kSquareStroke:
            push_square_ring(template_vertices_, outer, stroke_inner, 0.0f);
            break;
        case kSquareFill:
            push_square_ring(template_vertices_, stroke_inner, gap_inner, 1.0f);
            break;
        case kSquareSolid:
            push_square_solid(template_vertices_, solid_half, 2.0f);
            break;
        case kCross:
            push_cross(template_vertices_, cross_reach, cross_half, 2.0f);
            break;
        case kDiamondStroke:
            push_diamond_ring(template_vertices_, outer, stroke_inner, 0.0f);
            break;
        case kDiamondFill:
            push_diamond_ring(template_vertices_, stroke_inner, gap_inner, 1.0f);
            break;
        case kDiamondSolid:
            push_diamond_solid(template_vertices_, solid_half, 2.0f);
            break;
        case kBoneLine:
            push_bone_line(template_vertices_);
            break;
        case kCameraGaze:
            //   注视点那个圆点：半径就是标记的外半径（同一处声明），于是画多大与点多大是同一个数。
            push_disc(template_vertices_, mmdm::values::kOuterRadiusLogicalPixels * scale, 2.0f);
            break;
        case kPieceCount:
            break;
        }
        range.count = static_cast<std::int32_t>(template_vertices_.size() / kCornerFloats) - range.first;
    }
    return !template_vertices_.empty();
}

std::uint64_t BoneOverlayLayer::identity_of(const mmdm::values::BoneOverlayFacts &facts, const QSize &pixels,
                                            float scale, const Mat4 &view_projection) const {
    std::uint64_t hash = 1469598103934665603ull;
    const int width = pixels.width();
    const int height = pixels.height();
    hash_one(&hash, width);
    hash_one(&hash, height);
    hash_one(&hash, scale);
    hash_bytes(&hash, view_projection.m, sizeof(view_projection.m));
    hash_bytes(&hash, facts.refusal.data(), facts.refusal.size());
    hash_one(&hash, facts.main);
    hash_one(&hash, facts.bones.size());
    for (const mmdm::values::BoneOverlayBoneFacts &bone : facts.bones) {
        hash_one(&hash, bone.bone);
        hash_point(&hash, bone.head);
        hash_point(&hash, bone.child_head);
        hash_point(&hash, bone.axis);
        hash_one(&hash, bone.has_child);
        hash_one(&hash, bone.fixed_axis);
        hash_one(&hash, bone.movable);
        hash_one(&hash, bone.ik_bone);
        hash_one(&hash, bone.ik_link);
    }
    hash_one(&hash, facts.selected.size());
    for (const int chosen : facts.selected)
        hash_one(&hash, chosen);
    hash_bytes(&hash, facts.selected_controller.data(), facts.selected_controller.size());
    hash_one(&hash, facts.controllers.size());
    for (const mmdm::values::BoneOverlayControllerFacts &controller : facts.controllers) {
        hash_bytes(&hash, controller.name.data(), controller.name.size());
        hash_point(&hash, controller.position);
    }
    hash_one(&hash, facts.gaze.drawn);
    hash_one(&hash, facts.gaze.selected);
    hash_point(&hash, facts.gaze.look_at);
    hash_one(&hash, facts.frustum.size());
    for (const cpu_render::LineSegment &segment : facts.frustum) {
        hash_point(&hash, segment.from);
        hash_point(&hash, segment.to);
        hash_bytes(&hash, segment.colour, sizeof(segment.colour));
    }
    return hash;
}

void BoneOverlayLayer::build_stream(const mmdm::values::BoneOverlayFacts &facts, const QSize &pixels, float scale,
                                    const Mat4 &view_projection, Stream *stream) const {
    stream->vertices.clear();
    stream->records.clear();
    stream->draws.clear();
    stream->frustum.clear();
    if (!facts.refusal.empty() || (facts.bones.empty() && !facts.gaze.drawn && facts.frustum.empty()) ||
        !(scale > 0.0f) || template_scale_ != scale)
        return;
    std::vector<char> is_selected(facts.bones.size(), 0);
    for (const int chosen : facts.selected) {
        for (std::size_t at = 0; at < facts.bones.size(); at++) {
            if (facts.bones[at].bone == chosen)
                is_selected[at] = 1;
        }
    }
    const float line_half = mmdm::values::kBoneLineWidthLogicalPixels * 0.5f * scale;
    const float mouth_half = mmdm::values::kOuterRadiusLogicalPixels * scale;
    const float tip_length = mmdm::values::kConeTipLengthLogicalPixels * scale;
    const auto add_draw = [&](int piece, std::size_t record, const float *colour) {
        OverlayDraw draw;
        draw.count = pieces_[piece].count;
        draw.first = pieces_[piece].first;
        draw.record = static_cast<std::int32_t>(record);
        stream->draws.push_back(draw);
    };

    //   先锥（每根骨两条有宽度的线），后标记：没有深度测试，后面画的盖住前面画的。
    for (std::size_t at = 0; at < facts.bones.size(); at++) {
        const mmdm::values::BoneOverlayBoneFacts &bone = facts.bones[at];
        ScreenPoint head;
        if (!project_to_screen(view_projection, pixels, bone.head, &head))
            continue;
        ScreenPoint tip;
        if (bone.has_child) {
            if (!project_to_screen(view_projection, pixels, bone.child_head, &tip))
                continue;
            if (std::fabs(tip.x - head.x) + std::fabs(tip.y - head.y) < 0.5f)
                continue;
        } else {
            ScreenPoint direction;
            if (!screen_direction_of(view_projection, pixels, bone.head, bone.axis, &direction))
                continue;
            const float len = std::sqrt(direction.x * direction.x + direction.y * direction.y);
            if (!(len > 1e-4f))
                continue;
            tip = ScreenPoint{head.x + direction.x / len * tip_length, head.y + direction.y / len * tip_length};
        }
        const float *colour = line_colour_of(bone, is_selected[at] != 0);
        const float dx = tip.x - head.x;
        const float dy = tip.y - head.y;
        const float len = std::sqrt(dx * dx + dy * dy);
        if (!(len > 0.0f))
            continue;
        const ScreenPoint perpendicular{-dy / len * mouth_half, dx / len * mouth_half};
        const ScreenPoint left{head.x - perpendicular.x, head.y - perpendicular.y};
        const ScreenPoint right{head.x + perpendicular.x, head.y + perpendicular.y};
        for (int which = 0; which < 2; which++) {
            const ScreenPoint from = which == 0 ? left : right;
            const float side_x = tip.x - from.x;
            const float side_y = tip.y - from.y;
            const float side = std::sqrt(side_x * side_x + side_y * side_y);
            if (!(side > 0.0f))
                continue;
            const ScreenPoint normal{-side_y / side * line_half, side_x / side * line_half};
            const std::size_t record = push_record(stream->records, from, tip, normal, colour, nullptr, nullptr);
            add_draw(kBoneLine, record, colour);
        }
    }

    //   控制器自成那一档：菱形。形状由 session/bone_overlay.h 的 mmdm::values::kControllerMarkerShape 说。
    for (const mmdm::values::BoneOverlayControllerFacts &controller : facts.controllers) {
        ScreenPoint head;
        if (!project_to_screen(view_projection, pixels, controller.position, &head))
            continue;
        const bool selected = facts.selected_controller == controller.name;
        const float *stroke = selected ? mmdm::values::kSelectedColour : mmdm::values::kPlainColour;
        const std::size_t record = push_record(stream->records, head, ScreenPoint{0.0f, 0.0f}, ScreenPoint{0.0f, 0.0f},
                                               stroke, mmdm::values::kPlainColour, stroke);
        add_draw(kDiamondStroke, record, stroke);
        add_draw(kDiamondFill, record, mmdm::values::kPlainColour);
        add_draw(kDiamondSolid, record, stroke);
    }

    for (std::size_t at = 0; at < facts.bones.size(); at++) {
        const mmdm::values::BoneOverlayBoneFacts &bone = facts.bones[at];
        ScreenPoint head;
        if (!project_to_screen(view_projection, pixels, bone.head, &head))
            continue;
        const bool selected = is_selected[at] != 0;
        const float *stroke = stroke_colour_of(bone, selected);
        const float *solid = selected ? mmdm::values::kSelectedColour : mmdm::values::kPlainColour;
        const std::size_t record = push_record(stream->records, head, ScreenPoint{0.0f, 0.0f}, ScreenPoint{0.0f, 0.0f},
                                               stroke, mmdm::values::kIkColour, solid);
        const bool square = mmdm::values::marker_shape_of(bone.movable) == mmdm::values::BoneMarkerShape::Square;
        add_draw(square ? kSquareStroke : kCircleStroke, record, stroke);
        if (bone.ik_bone)
            add_draw(square ? kSquareFill : kCircleFill, record, mmdm::values::kIkColour);
        if (bone.fixed_axis)
            add_draw(kCross, record, solid);
        else
            add_draw(square ? kSquareSolid : kCircleSolid, record, solid);
    }

    //   视锥那一半：世界里的线段，展开成线顶点（每段两个顶点）。它在 draw 里比标记先画、并且过深度。
    for (const cpu_render::LineSegment &segment : facts.frustum)
        push_wire(segment.from, segment.to, segment.colour, &stream->frustum);

    //   注视点那个圆点最后画：它是这一层里最上面的一件，于是像素落在圆点里时点中的就是相机。
    if (facts.gaze.drawn) {
        ScreenPoint at;
        if (project_to_screen(view_projection, pixels, facts.gaze.look_at, &at)) {
            const float *gaze_colour =
                facts.gaze.selected ? mmdm::values::kCameraSelectedColour : mmdm::values::kCameraPlainColour;
            const std::size_t record = push_record(stream->records, at, ScreenPoint{0.0f, 0.0f},
                                                   ScreenPoint{0.0f, 0.0f}, gaze_colour, nullptr, gaze_colour);
            add_draw(kCameraGaze, record, gaze_colour);
        }
    }
}

void BoneOverlayLayer::record_beat(QRhiResourceUpdateBatch *batch, const mmdm::values::BoneOverlayFacts &facts,
                                   const QSize &pixels, float scale, const Mat4 &view_projection,
                                   const float *pixel_matrix) {
    if (pipeline_ == nullptr || frustum_pipeline_ == nullptr || graphics_ == nullptr || batch == nullptr ||
        pixel_matrix == nullptr)
        return;
    reading_.beats += 1;
    //   两半各读一份矩阵：标记的顶点是设备像素里的位置（像素到 NDC），视锥的顶点是世界坐标（相机矩阵）。
    batch->updateDynamicBuffer(uniform_, 0, 16 * sizeof(float), pixel_matrix);
    batch->updateDynamicBuffer(frustum_uniform_, 0, 16 * sizeof(float), view_projection.m);
    if (template_scale_ != scale) {
        build_template(scale);
        holds_a_stream_ = false;
    }
    const std::uint64_t identity = identity_of(facts, pixels, scale, view_projection);
    if (holds_a_stream_ && identity_ == identity)
        return;
    Stream stream;
    build_stream(facts, pixels, scale, view_projection, &stream);
    if (stream.draws.empty() && stream.frustum.empty()) {
        draws_.clear();
        frustum_vertices_ = 0;
        identity_ = identity;
        holds_a_stream_ = true;
        reading_.rebuilds += 1;
        return;
    }
    const std::vector<float> &vertices = template_vertices_;
    const bool markers_fit = stream.draws.empty() || (ensure_vertex_buffer(vertices.size()) &&
                                                      ensure_record_buffer(stream.records.size() / kRecordFloats));
    const bool frustum_fits = stream.frustum.empty() || ensure_frustum_buffer(stream.frustum.size());
    if (!markers_fit || !frustum_fits) {
        draws_.clear();
        frustum_vertices_ = 0;
        holds_a_stream_ = false;
        return;
    }
    if (!stream.draws.empty()) {
        batch->updateDynamicBuffer(vertex_buffer_, 0, static_cast<quint32>(vertices.size() * sizeof(float)),
                                   vertices.data());
        batch->updateDynamicBuffer(record_buffer_, 0, static_cast<quint32>(stream.records.size() * sizeof(float)),
                                   stream.records.data());
    }
    if (!stream.frustum.empty()) {
        batch->updateDynamicBuffer(frustum_buffer_, 0, static_cast<quint32>(stream.frustum.size() * sizeof(float)),
                                   stream.frustum.data());
        frustum_vertices_ = static_cast<std::uint32_t>(stream.frustum.size() / kWireFloats);
    } else {
        frustum_vertices_ = 0;
    }
    draws_ = stream.draws;
    identity_ = identity;
    holds_a_stream_ = true;
    reading_.rebuilds += 1;
    reading_.capacity_bytes = (vertex_buffer_ != nullptr ? vertex_capacity_ * sizeof(float) : 0) +
                              (record_buffer_ != nullptr ? record_capacity_ * kRecordStride : 0) +
                              (frustum_buffer_ != nullptr ? frustum_capacity_ * sizeof(float) : 0);
}

void BoneOverlayLayer::draw(QRhiCommandBuffer *cb) {
    if (cb == nullptr)
        return;
    //   视锥先画：世界里的线段，过深度，于是模型挡住它的地方就看不见它。
    if (frustum_pipeline_ != nullptr && frustum_buffer_ != nullptr && frustum_vertices_ > 0) {
        cb->setGraphicsPipeline(frustum_pipeline_);
        cb->setShaderResources(frustum_resources_);
        const QRhiCommandBuffer::VertexInput input(frustum_buffer_, 0);
        cb->setVertexInput(0, 1, &input);
        cb->draw(frustum_vertices_);
    }
    if (pipeline_ == nullptr || !holds_a_stream_ || draws_.empty() || vertex_buffer_ == nullptr ||
        record_buffer_ == nullptr)
        return;
    cb->setGraphicsPipeline(pipeline_);
    cb->setShaderResources(resources_);
    for (const OverlayDraw &draw : draws_) {
        const QRhiCommandBuffer::VertexInput inputs[2] = {
            QRhiCommandBuffer::VertexInput(vertex_buffer_, static_cast<quint32>(draw.first * kCornerStride)),
            QRhiCommandBuffer::VertexInput(record_buffer_, static_cast<quint32>(draw.record * kRecordStride))};
        cb->setVertexInput(0, 2, inputs, nullptr, 0);
        cb->draw(static_cast<quint32>(draw.count), 1, 0);
    }
}

} // namespace gui
} // namespace mmdm
