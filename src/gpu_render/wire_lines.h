#pragma once

#include "core/math.h"

#include <rhi/qrhi.h>

#include <vector>

namespace mmdm {
namespace gui {

//   一条线（网格、坐标轴、相机图形的视锥与手柄都画成它）：每顶点六格，position.xyz 与 colour.rgb。
constexpr int kWireFloats = 6;
constexpr int kWireStride = kWireFloats * static_cast<int>(sizeof(float));
constexpr int kWireColourOffset = 3 * static_cast<int>(sizeof(float));

inline QShader make_hlsl_shader(QShader::Stage stage, const char *source) {
    QShader shader;
    shader.setStage(stage);
    shader.setShader(QShaderKey(QShader::HlslShader, QShaderVersion(50)),
                     QShaderCode(QByteArray(source), QByteArrayLiteral("main")));
    return shader;
}

namespace wire_source {

inline const char *const kVertexHlsl = R"Hlsl(
cbuffer Camera : register(b0)
{
    row_major float4x4 viewproj;
};

struct VSInput
{
    float3 position : TEXCOORD0;
    float3 color    : TEXCOORD1;
};

struct VSOutput
{
    float4 clip_pos : SV_Position;
    float3 color    : TEXCOORD0;
};

VSOutput main(VSInput input)
{
    VSOutput output;
    output.clip_pos = mul(viewproj, float4(input.position, 1.0));
    output.color = input.color;
    return output;
}
)Hlsl";

inline const char *const kFragmentHlsl = R"Hlsl(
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

} // namespace wire_source

inline QShader make_wire_shader(QShader::Stage stage) {
    return make_hlsl_shader(stage,
                            stage == QShader::VertexStage ? wire_source::kVertexHlsl : wire_source::kFragmentHlsl);
}

inline QRhiVertexInputLayout wire_layout() {
    QRhiVertexInputLayout layout;
    layout.setBindings({QRhiVertexInputBinding(kWireStride)});
    layout.setAttributes({
        QRhiVertexInputAttribute(0, 0, QRhiVertexInputAttribute::Float3, 0),
        QRhiVertexInputAttribute(0, 1, QRhiVertexInputAttribute::Float3, kWireColourOffset),
    });
    return layout;
}

inline void push_wire(const Vec3 &from, const Vec3 &to, const float colour[3], std::vector<float> *vertices) {
    const float ends[2][3] = {{from.x, from.y, from.z}, {to.x, to.y, to.z}};
    for (const auto &end : ends) {
        vertices->push_back(end[0]);
        vertices->push_back(end[1]);
        vertices->push_back(end[2]);
        vertices->push_back(colour[0]);
        vertices->push_back(colour[1]);
        vertices->push_back(colour[2]);
    }
}

} // namespace gui
} // namespace mmdm
