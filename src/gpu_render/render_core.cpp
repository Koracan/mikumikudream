#include "gpu_render/render_core.h"
#include "core/env.h"

#include "gpu_render/viewport_rhi.h"

#include <cmath>
#include <cstdlib>
#include <cstring>

namespace mmdm {
namespace gui {
namespace {

//   静置顶点流是三组（position.xyz / normal.xyz / uv.xy），蒙皮属性那一条是另外五组（骨下标、权重、
//   种类与形态那一段的四个数、SDEF 的三组）。两族各自一条顶点缓冲，这个布局读的是两边的每一格：
//   cpu_render/vertex_format.h 改了格数，这里与着色器要一起改。
constexpr int kPositionComponents = 3;
constexpr int kNormalComponents = 3;
constexpr int kUvComponents = 2;
constexpr int kPositionOffset = 0;
constexpr int kNormalOffset = kPositionComponents * static_cast<int>(sizeof(float));
constexpr int kUvOffset = (kPositionComponents + kNormalComponents) * static_cast<int>(sizeof(float));
static_assert(kPositionComponents + kNormalComponents + kUvComponents == cpu_render::kViewportVertexFloats,
              "the interleaved stream is position, normal and uv and this layout reads all three of them;"
              " change cpu_render/vertex_format.h and this layout together");
constexpr int kSkinBonesOffset = cpu_render::kSkinAttributeBonesCell * static_cast<int>(sizeof(float));
constexpr int kSkinWeightsOffset = cpu_render::kSkinAttributeWeightsCell * static_cast<int>(sizeof(float));
constexpr int kSkinShapeOffset = cpu_render::kSkinAttributeKindCell * static_cast<int>(sizeof(float));
constexpr int kSkinSdefCenterOffset = cpu_render::kSkinAttributeSdefCenterCell * static_cast<int>(sizeof(float));
constexpr int kSkinSdefOffset0Offset = cpu_render::kSkinAttributeSdefOffset0Cell * static_cast<int>(sizeof(float));
constexpr int kSkinSdefOffset1Offset = cpu_render::kSkinAttributeSdefOffset1Cell * static_cast<int>(sizeof(float));
static_assert(cpu_render::kSkinAttributeWeightCountCell == cpu_render::kSkinAttributeKindCell + 1 &&
                  cpu_render::kSkinAttributeMorphStartCell == cpu_render::kSkinAttributeKindCell + 2 &&
                  cpu_render::kSkinAttributeMorphCountCell == cpu_render::kSkinAttributeKindCell + 3,
              "the shader reads the kind, the weight count and the two shape cells as one float4; the four cells"
              " have to be next to each other for that to be one attribute");

// 线自己的一组六格（position.xyz / colour.rgb）：模型顶点流没有颜色，线的颜色只属于线。
constexpr int kWireFloats = 6;
constexpr int kWireStride = kWireFloats * static_cast<int>(sizeof(float));
constexpr int kWireColourOffset = 3 * static_cast<int>(sizeof(float));

//   每段材质的 uniform：漫反射四格（rgb 是材质色、a 是不透明度）+ 阈值与标记两格 + 标记色三格 +
//   环境色三格 + 高光三格与其幂一格 + toon 取样轴两格 + 球面两格（模式与 y 符号），一条 256 字节的边界里放
//   两段（常量缓冲视图的偏移要对齐到这个数）。
constexpr quint32 kMaterialUniformBytes = 128;
constexpr quint32 kMaterialUniformStride = 256;
static_assert(kMaterialUniformStride % kMaterialUniformBytes == 0,
              "the uniform buffer of the material segments is cut into whole strides");

//   相机那一格两个阶段都要：顶点着色器要 viewproj，片元着色器要 eye（高光的那一支"表面指向相机"）。
QRhiShaderResourceBinding::StageFlags camera_stages() {
    return QRhiShaderResourceBinding::VertexStage | QRhiShaderResourceBinding::FragmentStage;
}

//   哪一边算正面是真资产上量出来的结论，不是从左手法与屏幕 y 的翻转推出来的：同一条管线固定成不剔除画一张
//   miku 的第 0 帧，再分别用 CCW 与 CW 剔除各画一张（702x643，逐像素每通道差 2 以内不算不同），CW 那张与
//   不剔除那张只差 7 个像素（0.0016%），CCW 那张差 32726 个（7.25%；留下的是远侧表面，也就是模型内壁）。
//   这一处翻过来，两个视角的取舍整体对调。
constexpr QRhiGraphicsPipeline::FrontFace kFrontFace = QRhiGraphicsPipeline::CW;

//   蒙皮在顶点着色器里：输入是静置位置 / 法线 / uv（一次性上传）与每顶点的那条蒙皮属性，每拍只进一条
//   骨矩阵流（每骨一行，最后一行是单位矩阵）与每个形态一格的权重。形态的顶点偏移表常驻设备，于是
//   被形态驱动的帧也不会把每拍上传拖回顶点数级。
//
//   算式与 cpu_render/skinning.cpp 是同一份：形态先叠在位置上（法线不吃形态）、四骨混合的加法顺序
//   从第 0 格起依次累加、SDEF 走四元数 slerp 而不是按 BDEF2 近似。片的着色器与原来那条逐字相同，
//   两条路只差顶点阶段，像素因此才可比。
const char *const kVertexShaderHlsl = R"Hlsl(
cbuffer Camera : register(b0)
{
    row_major float4x4 viewproj;
    row_major float4x4 view;
    //   xyz = 相机在世界空间里的位置（高光要的那一支"表面指向相机"用它）
    float4 eye;
    float4 spare;
};

//   骨矩阵流：每骨一行，第 boneStreamFacts.x 行是单位矩阵（它替"没有骨"那一档，与 CPU 那一侧同一行）。
//   长度就是 RenderCore 里那个 kSkinBoneLimit：改一处要改两处。
cbuffer BoneStream : register(b5)
{
    row_major float4x4 bones[256];
};

//   形态权重：第 m 个形态在第 m/4 行的第 m%4 格。
cbuffer MorphWeights : register(b6)
{
    float4 morph_weights[256];
};

//   形态的顶点偏移表：每一段是 (形态号, 偏移 xyz)，一段接一段。
StructuredBuffer<float4> morph_hits : register(t7);

struct VSInput
{
    float3 position : TEXCOORD0;
    float3 normal   : TEXCOORD1;
    float2 uv       : TEXCOORD2;
    float4 bone     : TEXCOORD3;
    float4 weight   : TEXCOORD4;
    //   x = 蒙皮种类（0 BDEF1 / 1 BDEF2 / 2 BDEF4 / 3 SDEF），y = 有几条骨权重，
    //   z = 这个顶点的形态偏移表从哪一段起，w = 那一段有几条。
    float4 shape    : TEXCOORD5;
    float3 sdef_c   : TEXCOORD6;
    float3 sdef_r0  : TEXCOORD7;
    float3 sdef_r1  : TEXCOORD8;
};

struct VSOutput
{
    float4 clip_pos       : SV_Position;
    float3 world_normal   : TEXCOORD0;
    float2 uv             : TEXCOORD1;
    float3 world_position : TEXCOORD2;
    float3 view_normal    : TEXCOORD3;
};

//   eval/math.h 那几个四元数运算的同一份算式：矩阵转四元数（按迹分四支）、单位化、slerp、绕四元数转。
float4 quat_from_matrix(row_major float4x4 m)
{
    const float trace = m[0][0] + m[1][1] + m[2][2];
    float4 q;
    if (trace > 0.0)
    {
        const float s = sqrt(trace + 1.0) * 2.0;
        q = float4((m[2][1] - m[1][2]) / s, (m[0][2] - m[2][0]) / s, (m[1][0] - m[0][1]) / s, 0.25 * s);
    }
    else if (m[0][0] > m[1][1] && m[0][0] > m[2][2])
    {
        const float s = sqrt(1.0 + m[0][0] - m[1][1] - m[2][2]) * 2.0;
        q = float4(0.25 * s, (m[0][1] + m[1][0]) / s, (m[0][2] + m[2][0]) / s, (m[2][1] - m[1][2]) / s);
    }
    else if (m[1][1] > m[2][2])
    {
        const float s = sqrt(1.0 + m[1][1] - m[0][0] - m[2][2]) * 2.0;
        q = float4((m[0][1] + m[1][0]) / s, 0.25 * s, (m[1][2] + m[2][1]) / s, (m[0][2] - m[2][0]) / s);
    }
    else
    {
        const float s = sqrt(1.0 + m[2][2] - m[0][0] - m[1][1]) * 2.0;
        q = float4((m[0][2] + m[2][0]) / s, (m[1][2] + m[2][1]) / s, 0.25 * s, (m[1][0] - m[0][1]) / s);
    }
    const float length_of = sqrt(q.x * q.x + q.y * q.y + q.z * q.z + q.w * q.w);
    if (length_of <= 0.0)
        return float4(0.0, 0.0, 0.0, 1.0);
    return q / length_of;
}

float4 quat_slerp_between(float4 a, float4 b, float t)
{
    float cos_theta = a.x * b.x + a.y * b.y + a.z * b.z + a.w * b.w;
    if (cos_theta < 0.0)
    {
        cos_theta = -cos_theta;
        b = -b;
    }
    if (cos_theta > 0.9995)
    {
        const float4 mixed = float4(a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t, a.z + (b.z - a.z) * t,
                                    a.w + (b.w - a.w) * t);
        const float length_of = sqrt(mixed.x * mixed.x + mixed.y * mixed.y + mixed.z * mixed.z + mixed.w * mixed.w);
        return length_of <= 0.0 ? float4(0.0, 0.0, 0.0, 1.0) : mixed / length_of;
    }
    const float theta = acos(cos_theta);
    const float sin_theta = sin(theta);
    const float wa = sin((1.0 - t) * theta) / sin_theta;
    const float wb = sin(t * theta) / sin_theta;
    return float4(a.x * wa + b.x * wb, a.y * wa + b.y * wb, a.z * wa + b.z * wb, a.w * wa + b.w * wb);
}

float3 quat_rotate_by(float4 q, float3 v)
{
    const float3 u = q.xyz;
    const float3 t = cross(u, v) + v * q.w;
    return v + cross(u, t) * 2.0;
}

//   一个顶点的形态：偏移按它自己那一段依次叠加上去，权重是 0 的那一段不参与（与 CPU 那一侧同一个次序）。
float3 shape_the_position(float3 rest, float4 shape)
{
    float3 position = rest;
    [loop]
    for (int k = 0; k < (int)shape.w; k++)
    {
        const float4 hit = morph_hits[(int)shape.z + k];
        const int key = (int)hit.x;
        const float weight = morph_weights[key >> 2][key & 3];
        position = position + hit.yzw * weight;
    }
    return position;
}

VSOutput main(VSInput input)
{
    VSOutput output;
    const float3 position = shape_the_position(input.position, input.shape);
    const int kind = (int)input.shape.x;
    const int weights = (int)input.shape.y;

    float3 skinned_position = position;
    float3 skinned_normal = input.normal;
    if (kind == 3 && weights >= 2)
    {
        //   SDEF：中心与两个偏移随权重摊平，旋转取两条骨的四元数 slerp，位移按各骨的权重加。
        const float w0 = input.weight.x;
        const float w1 = 1.0 - w0;
        const row_major float4x4 m0 = bones[(int)input.bone.x];
        const row_major float4x4 m1 = bones[(int)input.bone.y];
        const float3 rw = input.sdef_r0 * w0 + input.sdef_r1 * w1;
        const float3 r0 = input.sdef_c + input.sdef_r0 - rw;
        const float3 r1 = input.sdef_c + input.sdef_r1 - rw;
        const float3 cr0 = (input.sdef_c + r0) * 0.5;
        const float3 cr1 = (input.sdef_c + r1) * 0.5;
        const float4 rotation = quat_slerp_between(quat_from_matrix(m0), quat_from_matrix(m1), 1.0 - w0);
        skinned_position = quat_rotate_by(rotation, position - input.sdef_c) + mul(m0, float4(cr0, 1.0)).xyz * w0 +
                           mul(m1, float4(cr1, 1.0)).xyz * w1;
        skinned_normal = normalize(quat_rotate_by(rotation, input.normal));
    }
    else if ((kind == 0 || kind == 3) && weights < 2)
    {
        //   SDEF 只有一条骨权重时与 BDEF1 同一支（CPU 那一侧也是从这个 case 穿过去的）。
        if (weights == 1)
        {
            const row_major float4x4 m0 = bones[(int)input.bone.x];
            skinned_position = mul(m0, float4(position, 1.0)).xyz;
            skinned_normal = normalize(mul(m0, float4(input.normal, 0.0)).xyz);
        }
    }
    else if (kind == 2)
    {
        float3 position_sum = float3(0.0, 0.0, 0.0);
        float3 normal_sum = float3(0.0, 0.0, 0.0);
        float weight_sum = 0.0;
        [unroll]
        for (int k = 0; k < 4; k++)
        {
            if (k >= weights)
                continue;
            const row_major float4x4 m = bones[(int)input.bone[k]];
            position_sum = position_sum + mul(m, float4(position, 1.0)).xyz * input.weight[k];
            normal_sum = normal_sum + mul(m, float4(input.normal, 0.0)).xyz * input.weight[k];
            weight_sum += input.weight[k];
        }
        if (weight_sum > 0.0)
        {
            skinned_position = position_sum;
            skinned_normal = normalize(normal_sum);
        }
    }
    else if (kind == 0 || kind == 1)
    {
        //   BDEF1 带两条骨（资产里那一种）与 BDEF2 是同一份两骨混合：权重从第 0 格起算，另一条取 1 - w0。
        const float w0 = input.weight.x;
        const row_major float4x4 m0 = bones[(int)input.bone.x];
        const row_major float4x4 m1 = weights >= 2 ? bones[(int)input.bone.y] : m0;
        const float3 p0 = mul(m0, float4(position, 1.0)).xyz;
        const float3 p1 = mul(m1, float4(position, 1.0)).xyz;
        const float3 n0 = mul(m0, float4(input.normal, 0.0)).xyz;
        const float3 n1 = mul(m1, float4(input.normal, 0.0)).xyz;
        skinned_position = p0 * w0 + p1 * (1.0 - w0);
        skinned_normal = normalize(n0 * w0 + n1 * (1.0 - w0));
    }

    output.clip_pos = mul(viewproj, float4(skinned_position, 1.0));
    output.world_normal = skinned_normal;
    output.uv = input.uv;
    //   蒙出来的位置已经是世界坐标，这一格随顶点一起交出去。
    output.world_position = skinned_position;
    //   法线跟着相机那一格走：视空间的法线是球面 uv 的取样依据，而 w = 0 就是"只取旋转部分、不平移"。
    output.view_normal = mul(view, float4(skinned_normal, 0.0)).xyz;
    return output;
}
)Hlsl";

const char *const kFragmentShaderHlsl = R"Hlsl(
cbuffer Camera : register(b0)
{
    row_major float4x4 viewproj;
    row_major float4x4 view;
    float4 eye;
    float4 spare;
};

cbuffer Material : register(b1)
{
    float4 diffuse;
    //   x = alpha test 的阈值，y = 1 表示这一格贴图是"解不开"的替代品
    float4 alpha_and_marker;
    //   替代品的那个颜色（1x1 贴图上的字节与这里取的是同一份常量）
    float4 marker_rgb;
    //   不乘材质色的那一项环境色
    float4 ambient;
    //   高光色，w 是它的幂（材质的那个高光强度）
    float4 specular;
    //   toon 取样轴：x = 钉住的那个坐标（另外三格空着）
    float4 toon_axis;
    //   球面：x = 这一段的球面模式（0 关 / 1 乘算 / 2 加算），y = 球面 uv 的 y 符号
    float4 sphere;
};

Texture2D    diffuse_texture : register(t2);
SamplerState diffuse_sampler : register(s2);
Texture2D    toon_texture    : register(t3);
SamplerState toon_sampler    : register(s3);
Texture2D    sphere_texture  : register(t4);
SamplerState sphere_sampler  : register(s4);

struct PSInput
{
    float4 clip_pos       : SV_Position;
    float3 world_normal   : TEXCOORD0;
    float2 uv             : TEXCOORD1;
    float3 world_position : TEXCOORD2;
    float3 view_normal    : TEXCOORD3;
};

float4 main(PSInput input) : SV_Target0
{
    float3 normal = normalize(input.world_normal);
    float3 view_normal = normalize(input.view_normal);
    float3 light = normalize(float3(0.35, 0.80, -0.45));
    float4 texel = diffuse_texture.Sample(diffuse_sampler, input.uv);
    //   alpha test 比的是贴图自己的 alpha：材质不透明度不参与这一比，它留给混合。
    if (texel.a < alpha_and_marker.x)
        discard;
    //   能解开的贴图：基色是材质色乘贴图色。解不开的那一格：基色直接是标记色，不乘材质色。
    float3 base = alpha_and_marker.y > 0.5 ? marker_rgb.rgb : diffuse.rgb * texel.rgb;
    //   球面：视空间法线的 xy 映到 uv（它贴着屏幕、不跟着模型转，依据就是这一格）。乘算与加算只碰 RGB：
    //   球面自己的 alpha 既不进 alpha test，也不进最终 alpha。
    if (sphere.x > 0.5)
    {
        float2 sphere_uv = float2(0.5 + 0.5 * view_normal.x, 0.5 + 0.5 * sphere.y * view_normal.y);
        float3 tint = sphere_texture.Sample(sphere_sampler, sphere_uv).rgb;
        base = sphere.x < 1.5 ? base * tint : base + tint;
    }
    //   toon：0.5 - 0.5·N·L 走一个坐标、另一个钉在 0.5，采到的那一格就是这一档的明暗。
    float2 toon_uv = float2(toon_axis.x, 0.5 - 0.5 * dot(normal, light));
    float3 ramp = toon_texture.Sample(toon_sampler, toon_uv).rgb;
    //   高光：Blinn-Phong，幂就是材质的那个数；幂不大于 0 的材质没有高光。
    float3 to_camera = normalize(eye.xyz - input.world_position);
    float3 half_vector = normalize(light + to_camera);
    float highlight = specular.w > 0.0 ? pow(saturate(dot(normal, half_vector)), specular.w) : 0.0;
    //   环境色按一个份额抬亮基色：它乘的是一个标量，不是往每个通道上加一份白（PMX 里几乎所有材质的
    //   环境色都是 0.5，直接加会把整张画面冲成白）。
    float3 lit = base * (ramp + ambient.rgb * ambient.w) + specular.rgb * highlight;
    //   最终 alpha = 贴图 alpha × 材质不透明度：它就是这一格输出的 alpha，混合那一档拿它当权重。
    return float4(saturate(lit), texel.a * diffuse.a);
}
)Hlsl";

QShader make_hlsl_shader(QShader::Stage stage, const char *source) {
    QShader shader;
    shader.setStage(stage);
    shader.setShader(QShaderKey(QShader::HlslShader, QShaderVersion(50)),
                     QShaderCode(QByteArray(source), QByteArrayLiteral("main")));
    return shader;
}

constexpr int kCameraUniformBytes = 256;

// 手柄那一层的顶点数上限：三个轴向手柄各一段线加一个端点方块、加上一个视图环，一百多个顶点就够。
constexpr std::size_t kMaxScreenWireVertices = 8192;

const char *const kWireVertexShaderHlsl = R"Hlsl(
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

const char *const kWireFragmentShaderHlsl = R"Hlsl(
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

QRhiVertexInputLayout wire_layout() {
    QRhiVertexInputLayout layout;
    layout.setBindings({QRhiVertexInputBinding(kWireStride)});
    layout.setAttributes({
        QRhiVertexInputAttribute(0, 0, QRhiVertexInputAttribute::Float3, 0),
        QRhiVertexInputAttribute(0, 1, QRhiVertexInputAttribute::Float3, kWireColourOffset),
    });
    return layout;
}

std::vector<float> wire_stream(const std::vector<RenderCoreWire> &wires) {
    std::vector<float> vertices;
    vertices.reserve(wires.size() * 2 * kWireFloats);
    for (const RenderCoreWire &wire : wires) {
        const float ends[2][3] = {{wire.from.x, wire.from.y, wire.from.z}, {wire.to.x, wire.to.y, wire.to.z}};
        for (const auto &end : ends) {
            vertices.push_back(end[0]);
            vertices.push_back(end[1]);
            vertices.push_back(end[2]);
            vertices.push_back(wire.colour[0]);
            vertices.push_back(wire.colour[1]);
            vertices.push_back(wire.colour[2]);
        }
    }
    return vertices;
}

//   骨骼叠加层：一族屏幕空间三角形，顶点是设备像素里的位置与颜色。三层标记与那两条锥线都走这一族——
//   1 逻辑 px 的线在 dpr = 2 时是 2 设备 px，线列表说不出一个宽度来。
constexpr int kMarkerCircleSegments = 32;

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

//   一个世界方向在那个点上落到屏幕上的方向：走投影的导数，于是不必在轴上去取第二个点，也就不会因为
//   那个点落到相机后面而中断。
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

void push_triangle(std::vector<float> &triangles, const ScreenPoint &a, const ScreenPoint &b, const ScreenPoint &c,
                   const float *colour) {
    const ScreenPoint corners[3] = {a, b, c};
    for (const ScreenPoint &corner : corners) {
        triangles.push_back(corner.x);
        triangles.push_back(corner.y);
        triangles.push_back(0.0f);
        triangles.push_back(colour[0]);
        triangles.push_back(colour[1]);
        triangles.push_back(colour[2]);
    }
}

ScreenPoint on_circle(const ScreenPoint &centre, float radius, float turn) {
    return ScreenPoint{centre.x + radius * std::cos(turn), centre.y + radius * std::sin(turn)};
}

//   圆的那一圈：外半径与内半径之间的一圈四边形（每段两个三角形）。
void push_circle_ring(std::vector<float> &triangles, const ScreenPoint &centre, float outer, float inner,
                      const float *colour) {
    for (int at = 0; at < kMarkerCircleSegments; at++) {
        const float from = 2.0f * kPi * static_cast<float>(at) / static_cast<float>(kMarkerCircleSegments);
        const float to = 2.0f * kPi * static_cast<float>(at + 1) / static_cast<float>(kMarkerCircleSegments);
        const ScreenPoint outer_from = on_circle(centre, outer, from);
        const ScreenPoint outer_to = on_circle(centre, outer, to);
        const ScreenPoint inner_to = on_circle(centre, inner, to);
        const ScreenPoint inner_from = on_circle(centre, inner, from);
        push_triangle(triangles, outer_from, outer_to, inner_to, colour);
        push_triangle(triangles, outer_from, inner_to, inner_from, colour);
    }
}

void push_circle_disc(std::vector<float> &triangles, const ScreenPoint &centre, float radius, const float *colour) {
    for (int at = 0; at < kMarkerCircleSegments; at++) {
        const float from = 2.0f * kPi * static_cast<float>(at) / static_cast<float>(kMarkerCircleSegments);
        const float to = 2.0f * kPi * static_cast<float>(at + 1) / static_cast<float>(kMarkerCircleSegments);
        push_triangle(triangles, centre, on_circle(centre, radius, from), on_circle(centre, radius, to), colour);
    }
}

ScreenPoint square_corner(const ScreenPoint &centre, float half, int corner) {
    //   屏幕坐标 y 向下：四个角按顺序绕一圈就够了（这一族不剔除背面）。
    const float signs[4][2] = {{-1.0f, -1.0f}, {1.0f, -1.0f}, {1.0f, 1.0f}, {-1.0f, 1.0f}};
    return ScreenPoint{centre.x + half * signs[corner][0], centre.y + half * signs[corner][1]};
}

void push_square_ring(std::vector<float> &triangles, const ScreenPoint &centre, float outer, float inner,
                      const float *colour) {
    for (int at = 0; at < 4; at++) {
        const ScreenPoint outer_from = square_corner(centre, outer, at);
        const ScreenPoint outer_to = square_corner(centre, outer, (at + 1) % 4);
        const ScreenPoint inner_to = square_corner(centre, inner, (at + 1) % 4);
        const ScreenPoint inner_from = square_corner(centre, inner, at);
        push_triangle(triangles, outer_from, outer_to, inner_to, colour);
        push_triangle(triangles, outer_from, inner_to, inner_from, colour);
    }
}

//   控制器那一档：转了 45 度的方块（四角落在半径 on_circle 的那个圆上，与另外两档同一个外半径）。
ScreenPoint diamond_corner(const ScreenPoint &centre, float radius, int corner) {
    return on_circle(centre, radius, kPi * 0.25f + kPi * 0.5f * static_cast<float>(corner));
}

void push_diamond_ring(std::vector<float> &triangles, const ScreenPoint &centre, float outer, float inner,
                       const float *colour) {
    for (int at = 0; at < 4; at++) {
        const ScreenPoint outer_from = diamond_corner(centre, outer, at);
        const ScreenPoint outer_to = diamond_corner(centre, outer, (at + 1) % 4);
        const ScreenPoint inner_to = diamond_corner(centre, inner, (at + 1) % 4);
        const ScreenPoint inner_from = diamond_corner(centre, inner, at);
        push_triangle(triangles, outer_from, outer_to, inner_to, colour);
        push_triangle(triangles, outer_from, inner_to, inner_from, colour);
    }
}

void push_diamond_solid(std::vector<float> &triangles, const ScreenPoint &centre, float half, const float *colour) {
    const ScreenPoint a = diamond_corner(centre, half, 0);
    const ScreenPoint b = diamond_corner(centre, half, 1);
    const ScreenPoint c = diamond_corner(centre, half, 2);
    const ScreenPoint d = diamond_corner(centre, half, 3);
    push_triangle(triangles, a, b, c, colour);
    push_triangle(triangles, a, c, d, colour);
}

void push_square_solid(std::vector<float> &triangles, const ScreenPoint &centre, float half, const float *colour) {
    const ScreenPoint a = square_corner(centre, half, 0);
    const ScreenPoint b = square_corner(centre, half, 1);
    const ScreenPoint c = square_corner(centre, half, 2);
    const ScreenPoint d = square_corner(centre, half, 3);
    push_triangle(triangles, a, b, c, colour);
    push_triangle(triangles, a, c, d, colour);
}

//   一条有宽度的线段（一个四边形）：线列表画不出宽度，线的宽度就只能是这两条边之间的距离。
void push_line_quad(std::vector<float> &triangles, const ScreenPoint &from, const ScreenPoint &to, float half_width,
                    const float *colour) {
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
    push_triangle(triangles, head_left, head_right, tip_right, colour);
    push_triangle(triangles, head_left, tip_right, tip_left, colour);
}

//   固定轴那一档的记号：两条 45 度的斜杠穿过圆心，伸到描边的内缘；两端是方角，各宽半个叉宽。中心那块
//   实心不再画：这个叉就是"这根骨只绕自己写下的那一根轴转"的样子。
void push_cross(std::vector<float> &triangles, const ScreenPoint &centre, float reach, float half_width,
                const float *colour) {
    const float arm = reach * 0.70710678f;
    push_line_quad(triangles, ScreenPoint{centre.x - arm, centre.y - arm}, ScreenPoint{centre.x + arm, centre.y + arm},
                   half_width, colour);
    push_line_quad(triangles, ScreenPoint{centre.x + arm, centre.y - arm}, ScreenPoint{centre.x - arm, centre.y + arm},
                   half_width, colour);
}

//   两根线：在父标记中心分开 ±外半径，在子标记中心收成一个尖。两端都被那两个标记盖住。
void push_cone(std::vector<float> &triangles, const ScreenPoint &head, const ScreenPoint &tip, float mouth_half,
               float half_width, const float *colour) {
    const float dx = tip.x - head.x;
    const float dy = tip.y - head.y;
    const float len = std::sqrt(dx * dx + dy * dy);
    if (!(len > 0.0f))
        return;
    const ScreenPoint perpendicular{-dy / len * mouth_half, dx / len * mouth_half};
    const ScreenPoint left{head.x - perpendicular.x, head.y - perpendicular.y};
    const ScreenPoint right{head.x + perpendicular.x, head.y + perpendicular.y};
    push_line_quad(triangles, left, tip, half_width, colour);
    push_line_quad(triangles, right, tip, half_width, colour);
}

const float *stroke_colour_of(const BoneOverlayBoneFacts &bone, bool selected) {
    if (bone.ik_link && !bone.ik_bone)
        return kIkColour;
    return selected ? kSelectedColour : kPlainColour;
}

const float *line_colour_of(const BoneOverlayBoneFacts &bone, bool selected) {
    if (selected)
        return kSelectedLineColour;
    return (bone.ik_link && !bone.ik_bone) ? kIkColour : kPlainColour;
}

//   这一帧的整条叠加层：先锥、后标记（没有深度测试，后面画的盖住前面画的）。
std::vector<float> bone_overlay_triangles(const BoneOverlayFacts &facts, const QSize &pixels, float scale,
                                          const Mat4 &view_projection) {
    std::vector<float> triangles;
    if (!facts.refusal.empty() || facts.bones.empty() || !(scale > 0.0f))
        return triangles;
    std::vector<char> is_selected(facts.bones.size(), 0);
    for (const int chosen : facts.selected) {
        for (std::size_t at = 0; at < facts.bones.size(); at++) {
            if (facts.bones[at].bone == chosen)
                is_selected[at] = 1;
        }
    }
    const float outer = kOuterRadiusLogicalPixels * scale;
    const float stroke_inner = (kOuterRadiusLogicalPixels - kStrokeLogicalPixels) * scale;
    const float gap_inner = (kOuterRadiusLogicalPixels - kStrokeLogicalPixels - kGapLogicalPixels) * scale;
    const float solid_half = kSolidDiameterLogicalPixels * 0.5f * scale;
    const float cross_half = kCrossStrokeLogicalPixels * 0.5f * scale;
    const float cross_reach = kCrossReachLogicalPixels * scale;
    const float line_half = kBoneLineWidthLogicalPixels * 0.5f * scale;
    const float tip_length = kConeTipLengthLogicalPixels * scale;

    for (std::size_t at = 0; at < facts.bones.size(); at++) {
        const BoneOverlayBoneFacts &bone = facts.bones[at];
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
        push_cone(triangles, head, tip, outer, line_half, line_colour_of(bone, is_selected[at] != 0));
    }

    //   控制器自成那一档：形状由 session/bone_overlay.h 的 kControllerMarkerShape 说，与拾取读的是同一处。
    for (const BoneOverlayControllerFacts &controller : facts.controllers) {
        ScreenPoint head;
        if (!project_to_screen(view_projection, pixels, controller.position, &head))
            continue;
        const bool selected = facts.selected_controller == controller.name;
        const float *stroke = selected ? kSelectedColour : kPlainColour;
        const float *solid = selected ? kSelectedColour : kPlainColour;
        push_diamond_ring(triangles, head, outer, stroke_inner, stroke);
        push_diamond_ring(triangles, head, stroke_inner, gap_inner, kPlainColour);
        push_diamond_solid(triangles, head, solid_half, solid);
    }

    for (std::size_t at = 0; at < facts.bones.size(); at++) {
        const BoneOverlayBoneFacts &bone = facts.bones[at];
        ScreenPoint head;
        if (!project_to_screen(view_projection, pixels, bone.head, &head))
            continue;
        const bool selected = is_selected[at] != 0;
        const float *stroke = stroke_colour_of(bone, selected);
        const float *solid = selected ? kSelectedColour : kPlainColour;
        const BoneMarkerShape shape = marker_shape_of(bone.movable);
        if (shape == BoneMarkerShape::Square) {
            push_square_ring(triangles, head, outer, stroke_inner, stroke);
            if (bone.ik_bone)
                push_square_ring(triangles, head, stroke_inner, gap_inner, kIkColour);
            if (bone.fixed_axis)
                push_cross(triangles, head, cross_reach, cross_half, solid);
            else
                push_square_solid(triangles, head, solid_half, solid);
        } else {
            push_circle_ring(triangles, head, outer, stroke_inner, stroke);
            if (bone.ik_bone)
                push_circle_ring(triangles, head, stroke_inner, gap_inner, kIkColour);
            if (bone.fixed_axis)
                push_cross(triangles, head, cross_reach, cross_half, solid);
            else
                push_circle_disc(triangles, head, solid_half, solid);
        }
    }
    return triangles;
}

std::size_t segment_count_of(const RenderCoreInstance &instance) {
    return instance.materials == nullptr ? 0 : instance.material_count;
}

//   Direct3D11 那一格的后端名（产品已有的判断报的就是它）。
constexpr const char *kDirect3D11BackendName = "D3D11";

//   后端名由产品已有的判断给（rhi_backend_name），这里不另开一个开关。
//   这一条注入只为反证：让那一格报出别的名字，好证明"不是 Direct3D11 就退回每拍新建"这条前提在起作用
//   （默认空 = 不注入，报的就是这台设备自己的名字）。
std::string the_backend_name(QRhi *graphics) {
    const char *forced = mmdm::environment("MMDM_VIEWPORT_BACKEND_NAME");
    if (forced != nullptr && *forced != 0)
        return forced;
    return rhi_backend_name(graphics);
}

} // namespace

QRhiGraphicsPipeline *RenderCore::model_pipeline(bool culling_disabled, bool translucent) const {
    return model_pipelines_.cells[culling_disabled ? 1 : 0][translucent ? 1 : 0];
}

RenderCore::~RenderCore() { release(); }

void RenderCore::drop_geometry() {
    delete world_wire_buffer_;
    world_wire_buffer_ = nullptr;
    world_wire_vertices_ = 0;
    for (QRhiShaderResourceBindings *resources : material_resources_)
        delete resources;
    material_resources_.clear();
    delete material_buffer_;
    material_buffer_ = nullptr;
    for (InstanceBuffers &resident : skinned_) {
        delete resident.vertices;
        delete resident.attributes;
        delete resident.morph_hits;
        delete resident.bone_matrices;
        delete resident.morph_weights;
    }
    skinned_.clear();
    for (QRhiBuffer *buffer : index_buffers_)
        delete buffer;
    index_buffers_.clear();
    index_counts_.clear();
    //   身份跟着缓冲一起放下：缓冲没了，"同一份"这件事也就无从说起了。
    asset_geometry_ids_.clear();
    world_line_identity_ = 0;
}

void RenderCore::release() {
    drop_geometry();
    delete uniform_buffer_;
    uniform_buffer_ = nullptr;
    delete shader_resources_;
    shader_resources_ = nullptr;
    delete placeholder_material_buffer_;
    placeholder_material_buffer_ = nullptr;
    delete placeholder_material_resources_;
    placeholder_material_resources_ = nullptr;
    for (auto &row : model_pipelines_.cells) {
        for (QRhiGraphicsPipeline *&pipeline : row)
            delete pipeline;
        for (QRhiGraphicsPipeline *&pipeline : row)
            pipeline = nullptr;
    }
    delete pixel_uniform_buffer_;
    pixel_uniform_buffer_ = nullptr;
    delete pixel_shader_resources_;
    pixel_shader_resources_ = nullptr;
    delete world_wire_pipeline_;
    world_wire_pipeline_ = nullptr;
    delete screen_wire_pipeline_;
    screen_wire_pipeline_ = nullptr;
    delete screen_triangle_pipeline_;
    screen_triangle_pipeline_ = nullptr;
    delete screen_wire_buffer_;
    screen_wire_buffer_ = nullptr;
    delete screen_triangle_buffer_;
    screen_triangle_buffer_ = nullptr;
    screen_triangle_capacity_ = 0;
    //   贴图与采样器是这台设备的资源：核心放下它们之前，逐段的着色资源（引用它们的那一批）已经在上一步删掉了。
    textures_.release();
    graphics_ = nullptr;
    target_ = nullptr;
    display_ = RenderCoreDisplay();
    ready_ = false;
}

bool RenderCore::prepare(QRhi *graphics, QRhiRenderTarget *target, const RenderCoreDisplay &display,
                         std::string *failure) {
    if (graphics == nullptr) {
        *failure = "[FAIL] viewport: the render core was given no graphics device (rhi() == nullptr)";
        return false;
    }
    if (target == nullptr) {
        *failure = "[FAIL] viewport: the render core was given no render target (there is nothing to render into)";
        return false;
    }
    delete uniform_buffer_;
    uniform_buffer_ = nullptr;
    delete shader_resources_;
    shader_resources_ = nullptr;
    delete placeholder_material_buffer_;
    placeholder_material_buffer_ = nullptr;
    delete placeholder_material_resources_;
    placeholder_material_resources_ = nullptr;
    for (auto &row : model_pipelines_.cells) {
        for (QRhiGraphicsPipeline *&pipeline : row)
            delete pipeline;
        for (QRhiGraphicsPipeline *&pipeline : row)
            pipeline = nullptr;
    }
    delete pixel_uniform_buffer_;
    pixel_uniform_buffer_ = nullptr;
    delete pixel_shader_resources_;
    pixel_shader_resources_ = nullptr;
    delete world_wire_pipeline_;
    world_wire_pipeline_ = nullptr;
    delete screen_wire_pipeline_;
    screen_wire_pipeline_ = nullptr;
    delete screen_triangle_pipeline_;
    screen_triangle_pipeline_ = nullptr;
    delete screen_wire_buffer_;
    screen_wire_buffer_ = nullptr;
    delete screen_triangle_buffer_;
    screen_triangle_buffer_ = nullptr;
    screen_triangle_capacity_ = 0;
    //   逐段材质的着色资源与它们那一份缓冲跟的是管线那一套布局：新管线建的是另一份布局，旧的这一族
    //   不能再拿去画（几何缓冲不在这里，它们按身份留到下一张图）。
    for (QRhiShaderResourceBindings *resources : material_resources_)
        delete resources;
    material_resources_.clear();
    delete material_buffer_;
    material_buffer_ = nullptr;
    ready_ = false;
    graphics_ = graphics;
    target_ = target;
    display_ = display;

    //   贴图表先建：下面两种着色资源都要绑一格"漫反射贴图"，建管线时还需要其中一张标记在那儿。
    if (!textures_.prepare(graphics, failure))
        return false;

    uniform_buffer_ = graphics->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer, kCameraUniformBytes);
    if (!uniform_buffer_->create()) {
        *failure = "[FAIL] viewport: cannot create the camera uniform buffer";
        return false;
    }
    shader_resources_ = graphics->newShaderResourceBindings();
    shader_resources_->setBindings(
        {QRhiShaderResourceBinding::uniformBuffer(0, QRhiShaderResourceBinding::VertexStage, uniform_buffer_)});
    if (!shader_resources_->create()) {
        *failure = "[FAIL] viewport: cannot create the shader resource bindings";
        return false;
    }

    //   建管线时还不知道这一帧有几段材质，但着色资源的布局必须是一份"相机 + 一段材质 + 一条骨矩阵流 +
    //   一条形态权重 + 一条形态偏移表"的样子：这一份占位只给布局看，从不拿来画（内容从未上传），
    //   绘制时用的是每段自己那一份。
    placeholder_material_buffer_ =
        graphics->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer, kMaterialUniformStride);
    if (!placeholder_material_buffer_->create()) {
        *failure = "[FAIL] viewport: cannot create the placeholder material uniform buffer";
        return false;
    }
    placeholder_bone_buffer_ = graphics->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer,
                                                   static_cast<quint32>(kSkinBoneLimit * sizeof(Mat4)));
    if (placeholder_bone_buffer_ == nullptr || !placeholder_bone_buffer_->create()) {
        *failure = "[FAIL] viewport: cannot create the placeholder bone matrix buffer";
        return false;
    }
    placeholder_morph_weight_buffer_ = graphics->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer,
                                                           static_cast<quint32>(kSkinMorphRows * sizeof(float) * 4));
    if (placeholder_morph_weight_buffer_ == nullptr || !placeholder_morph_weight_buffer_->create()) {
        *failure = "[FAIL] viewport: cannot create the placeholder morph weight buffer";
        return false;
    }
    placeholder_morph_hit_buffer_ =
        graphics->newBuffer(QRhiBuffer::Immutable, QRhiBuffer::StorageBuffer,
                            static_cast<quint32>(cpu_render::kMorphHitFloats * sizeof(float) * 4));
    if (placeholder_morph_hit_buffer_ == nullptr || !placeholder_morph_hit_buffer_->create()) {
        *failure = "[FAIL] viewport: cannot create the placeholder morph offset buffer";
        return false;
    }
    //   相机那一格两个阶段都要：顶点着色器要 viewproj，片元着色器要 eye。
    placeholder_material_resources_ = graphics->newShaderResourceBindings();
    placeholder_material_resources_->setBindings(
        {QRhiShaderResourceBinding::uniformBuffer(0, camera_stages(), uniform_buffer_),
         QRhiShaderResourceBinding::uniformBuffer(1, QRhiShaderResourceBinding::FragmentStage,
                                                  placeholder_material_buffer_, 0, kMaterialUniformStride),
         QRhiShaderResourceBinding::sampledTexture(2, QRhiShaderResourceBinding::FragmentStage, textures_.white(),
                                                   textures_.sampler()),
         QRhiShaderResourceBinding::sampledTexture(3, QRhiShaderResourceBinding::FragmentStage,
                                                   textures_.generated_ramp(), textures_.ramp_sampler()),
         //   没有球面图的材质绑的是 1x1 白：布局里这一格必须在，模式为 0 时着色器不采它。
         QRhiShaderResourceBinding::sampledTexture(4, QRhiShaderResourceBinding::FragmentStage, textures_.white(),
                                                   textures_.sampler()),
         //   顶点阶段那三格：这一拍的骨矩阵流、这一拍的形态权重、常驻的形态偏移表。
         QRhiShaderResourceBinding::uniformBuffer(5, QRhiShaderResourceBinding::VertexStage, placeholder_bone_buffer_),
         QRhiShaderResourceBinding::uniformBuffer(6, QRhiShaderResourceBinding::VertexStage,
                                                  placeholder_morph_weight_buffer_),
         QRhiShaderResourceBinding::bufferLoad(7, QRhiShaderResourceBinding::VertexStage,
                                               placeholder_morph_hit_buffer_)});
    if (!placeholder_material_resources_->create()) {
        *failure = "[FAIL] viewport: cannot create the shader resource bindings of the material uniform";
        return false;
    }

    //   两条顶点缓冲：静置顶点流（位置 / 法线 / uv）与每顶点的那条蒙皮属性（骨下标、权重、种类与形态那一段、
    //   SDEF 三组）。蒙皮的算式在顶点着色器里，于是这一批每拍要换的只有骨矩阵与形态权重两条 uniform。
    QRhiVertexInputLayout layout;
    layout.setBindings({QRhiVertexInputBinding(cpu_render::kViewportVertexStride),
                        QRhiVertexInputBinding(cpu_render::kSkinAttributeStride)});
    layout.setAttributes({
        QRhiVertexInputAttribute(0, 0, QRhiVertexInputAttribute::Float3, kPositionOffset),
        QRhiVertexInputAttribute(0, 1, QRhiVertexInputAttribute::Float3, kNormalOffset),
        QRhiVertexInputAttribute(0, 2, QRhiVertexInputAttribute::Float2, kUvOffset),
        QRhiVertexInputAttribute(1, 3, QRhiVertexInputAttribute::Float4, kSkinBonesOffset),
        QRhiVertexInputAttribute(1, 4, QRhiVertexInputAttribute::Float4, kSkinWeightsOffset),
        QRhiVertexInputAttribute(1, 5, QRhiVertexInputAttribute::Float4, kSkinShapeOffset),
        QRhiVertexInputAttribute(1, 6, QRhiVertexInputAttribute::Float3, kSkinSdefCenterOffset),
        QRhiVertexInputAttribute(1, 7, QRhiVertexInputAttribute::Float3, kSkinSdefOffset0Offset),
        QRhiVertexInputAttribute(1, 8, QRhiVertexInputAttribute::Float3, kSkinSdefOffset1Offset),
    });

    //   四格：(剔除 / 不剔除) × (不透明 / 半透明)。四格共用同一份 srb 布局与同一份着色器，只差剔除与
    //   "深度写开不开、混合开不开"。半透明那一格深度测试仍是 Less，但深度写关、混合开——混合式是标准的
    //   src-alpha / one-minus-src-alpha，于是着色器输出的 alpha（贴图 alpha × 材质不透明度）就是它的权重。
    const auto make_model_pipeline = [&](QRhiGraphicsPipeline::CullMode cull, bool translucent) {
        QRhiGraphicsPipeline *pipeline = graphics->newGraphicsPipeline();
        pipeline->setTopology(QRhiGraphicsPipeline::Triangles);
        pipeline->setShaderStages(
            {QRhiShaderStage(QRhiShaderStage::Vertex, make_hlsl_shader(QShader::VertexStage, kVertexShaderHlsl)),
             QRhiShaderStage(QRhiShaderStage::Fragment,
                             make_hlsl_shader(QShader::FragmentStage, kFragmentShaderHlsl))});
        pipeline->setVertexInputLayout(layout);
        pipeline->setShaderResourceBindings(placeholder_material_resources_);
        pipeline->setRenderPassDescriptor(target_->renderPassDescriptor());
        pipeline->setDepthTest(true);
        pipeline->setDepthWrite(!translucent);
        pipeline->setDepthOp(QRhiGraphicsPipeline::Less);
        if (translucent) {
            QRhiGraphicsPipeline::TargetBlend blend;
            blend.enable = true;
            blend.srcColor = QRhiGraphicsPipeline::SrcAlpha;
            blend.dstColor = QRhiGraphicsPipeline::OneMinusSrcAlpha;
            blend.srcAlpha = QRhiGraphicsPipeline::SrcAlpha;
            blend.dstAlpha = QRhiGraphicsPipeline::OneMinusSrcAlpha;
            pipeline->setTargetBlends({blend});
        }
        pipeline->setCullMode(cull);
        pipeline->setFrontFace(kFrontFace);
        pipeline->setSampleCount(target_->sampleCount());
        if (!pipeline->create()) {
            delete pipeline;
            return static_cast<QRhiGraphicsPipeline *>(nullptr);
        }
        return pipeline;
    };
    for (auto &row : model_pipelines_.cells)
        for (QRhiGraphicsPipeline *&pipeline : row)
            pipeline = nullptr;
    model_pipelines_.cells[0][0] = make_model_pipeline(QRhiGraphicsPipeline::Back, false);
    model_pipelines_.cells[0][1] = make_model_pipeline(QRhiGraphicsPipeline::Back, true);
    model_pipelines_.cells[1][0] = make_model_pipeline(QRhiGraphicsPipeline::None, false);
    model_pipelines_.cells[1][1] = make_model_pipeline(QRhiGraphicsPipeline::None, true);
    if (model_pipelines_.cells[0][0] == nullptr || model_pipelines_.cells[0][1] == nullptr ||
        model_pipelines_.cells[1][0] == nullptr || model_pipelines_.cells[1][1] == nullptr) {
        *failure = "[FAIL] viewport: cannot create the graphics pipeline (D3DCompile rejected the vertex/fragment HLSL "
                   "or the input layout)";
        return false;
    }

    pixel_uniform_buffer_ = graphics->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer, kCameraUniformBytes);
    if (!pixel_uniform_buffer_->create()) {
        *failure = "[FAIL] viewport: cannot create the pixel uniform buffer of the handle layer";
        return false;
    }
    pixel_shader_resources_ = graphics->newShaderResourceBindings();
    pixel_shader_resources_->setBindings(
        {QRhiShaderResourceBinding::uniformBuffer(0, QRhiShaderResourceBinding::VertexStage, pixel_uniform_buffer_)});
    if (!pixel_shader_resources_->create()) {
        *failure = "[FAIL] viewport: cannot create the shader resource bindings of the handle layer";
        return false;
    }

    const auto make_wire_pipeline = [&](QRhiShaderResourceBindings *resources, bool depth_test) {
        QRhiGraphicsPipeline *pipeline = graphics->newGraphicsPipeline();
        pipeline->setTopology(QRhiGraphicsPipeline::Lines);
        pipeline->setShaderStages(
            {QRhiShaderStage(QRhiShaderStage::Vertex, make_hlsl_shader(QShader::VertexStage, kWireVertexShaderHlsl)),
             QRhiShaderStage(QRhiShaderStage::Fragment,
                             make_hlsl_shader(QShader::FragmentStage, kWireFragmentShaderHlsl))});
        pipeline->setVertexInputLayout(wire_layout());
        pipeline->setShaderResourceBindings(resources);
        pipeline->setRenderPassDescriptor(target_->renderPassDescriptor());
        pipeline->setDepthTest(depth_test);
        pipeline->setDepthWrite(depth_test);
        pipeline->setDepthOp(QRhiGraphicsPipeline::Less);
        pipeline->setCullMode(QRhiGraphicsPipeline::None);
        pipeline->setSampleCount(target_->sampleCount());
        if (!pipeline->create()) {
            delete pipeline;
            return static_cast<QRhiGraphicsPipeline *>(nullptr);
        }
        return pipeline;
    };
    //   叠加层的三角形：同一份像素 uniform 与同一族着色器，只换拓扑；深度测试与深度写都关，不剔除。
    const auto make_triangle_pipeline = [&](QRhiShaderResourceBindings *resources) {
        QRhiGraphicsPipeline *pipeline = graphics->newGraphicsPipeline();
        pipeline->setTopology(QRhiGraphicsPipeline::Triangles);
        pipeline->setShaderStages(
            {QRhiShaderStage(QRhiShaderStage::Vertex, make_hlsl_shader(QShader::VertexStage, kWireVertexShaderHlsl)),
             QRhiShaderStage(QRhiShaderStage::Fragment,
                             make_hlsl_shader(QShader::FragmentStage, kWireFragmentShaderHlsl))});
        pipeline->setVertexInputLayout(wire_layout());
        pipeline->setShaderResourceBindings(resources);
        pipeline->setRenderPassDescriptor(target_->renderPassDescriptor());
        pipeline->setDepthTest(false);
        pipeline->setDepthWrite(false);
        pipeline->setCullMode(QRhiGraphicsPipeline::None);
        pipeline->setSampleCount(target_->sampleCount());
        if (!pipeline->create()) {
            delete pipeline;
            return static_cast<QRhiGraphicsPipeline *>(nullptr);
        }
        return pipeline;
    };
    world_wire_pipeline_ = make_wire_pipeline(shader_resources_, true);
    screen_wire_pipeline_ = make_wire_pipeline(pixel_shader_resources_, false);
    screen_triangle_pipeline_ = make_triangle_pipeline(pixel_shader_resources_);
    if (world_wire_pipeline_ == nullptr || screen_wire_pipeline_ == nullptr || screen_triangle_pipeline_ == nullptr) {
        *failure = "[FAIL] viewport: cannot create the line and triangle pipelines of the overlays (D3DCompile "
                   "rejected the wire HLSL or the wire layout)";
        return false;
    }
    screen_wire_buffer_ = graphics->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::VertexBuffer,
                                              static_cast<quint32>(kMaxScreenWireVertices * kWireStride));
    if (!screen_wire_buffer_->create()) {
        *failure = "[FAIL] viewport: cannot create the vertex buffer of the handle layer";
        return false;
    }
    ready_ = true;
    return true;
}

bool RenderCore::upload(QRhiCommandBuffer *cb, const RenderCoreFrame &frame, Upload *uploaded, std::string *failure,
                        std::vector<std::string> *log) {
    if (!ready_ || graphics_ == nullptr) {
        *failure = "[FAIL] viewport: the render core was asked to upload a batch before its pipeline was built";
        return false;
    }
    if (cb == nullptr) {
        *failure = "[FAIL] viewport: the render core was asked to upload a batch outside a command buffer";
        return false;
    }
    //   每一族按身份分别决定重建什么：身份没变就留着上一拍那一份缓冲（不重建、不重传）。
    //   实例的个数变了，缓冲与身份就配不上了，对不上就整批重来。
    if (skinned_.size() != frame.instances.size())
        drop_geometry();
    skinned_.resize(frame.instances.size());
    index_buffers_.resize(frame.instances.size(), nullptr);
    index_counts_.resize(frame.instances.size(), 0);
    asset_geometry_ids_.resize(frame.instances.size(), 0);

    QRhiResourceUpdateBatch *batch = graphics_->nextResourceUpdateBatch();
    Upload tally;
    //   凭什么跳过：这一格记的是**这一拍真的没做的事**的理由（没有东西可放进去的那一份）。
    std::vector<std::string> skipped;
    //   这一条前提写在代码旁边：可覆写的缓冲（容量不变就复用）只在 Direct3D11 那一格成立，
    //   别的后端退回每拍新建。后端名是产品已有的判断给的那一格，这里不另开一个开关。
    const bool the_updatable_buffer_holds = the_backend_name(graphics_) == kDirect3D11BackendName;
    //   这一拍每一份实例的资产几何身份（材质段那一族拿它当自己的身份）。
    std::vector<std::size_t> current_asset_geometry_ids;
    current_asset_geometry_ids.reserve(frame.instances.size());
    //   这一拍有没有新建过一份"每拍那一半"的缓冲：逐段的着色资源指向它，于是那些资源得跟着重建。
    bool a_beat_buffer_was_created = false;
    for (std::size_t at = 0; at < frame.instances.size(); at++) {
        const RenderCoreInstance &instance = frame.instances[at];
        InstanceBuffers &resident = skinned_[at];
        const std::string name = "instance " + std::to_string(instance.index);
        const std::size_t vertex_bytes = instance.vertex_floats * sizeof(float);
        const std::size_t attribute_bytes = instance.attribute_floats * sizeof(float);
        tally.vertex_bytes += vertex_bytes;
        tally.index_bytes += instance.index_count * sizeof(std::uint32_t);
        tally.instances += 1;
        current_asset_geometry_ids.push_back(instance.asset_geometry_id);
        //   不变的那一半（静置顶点流与每顶点的蒙皮属性）：按资产几何的身份命中。身份没变 = 这几条字节
        //   已经在设备上，于是这一拍一个字节也不传 —— 换帧、换姿态都不动它。
        const bool the_still_hits =
            instance.asset_geometry_id != 0 && resident.asset_geometry_id == instance.asset_geometry_id &&
            resident.vertex_bytes == vertex_bytes && resident.attribute_bytes == attribute_bytes;
        if (the_still_hits) {
            skipped.push_back(name + ": the still mesh hit (the asset geometry #" +
                              std::to_string(instance.asset_geometry_id) +
                              " is the same one: the rest vertex stream and its skin attributes are already on"
                              " the device)");
        } else if (instance.vertices != nullptr && instance.vertex_floats > 0) {
            const auto a_static_buffer = [&](QRhiBuffer **slot, const void *bytes, std::size_t count,
                                             const std::string &what) {
                delete *slot;
                *slot = nullptr;
                QRhiBuffer *fresh =
                    graphics_->newBuffer(QRhiBuffer::Immutable, QRhiBuffer::VertexBuffer, static_cast<quint32>(count));
                if (fresh == nullptr || !fresh->create()) {
                    delete fresh;
                    *failure = "[FAIL] viewport: cannot create the " + what + " (" + std::to_string(count) +
                               " bytes, " + name + ")";
                    return false;
                }
                batch->uploadStaticBuffer(fresh, bytes);
                *slot = fresh;
                return true;
            };
            const std::string creation =
                "the " + std::string(instance.asset_geometry_id != resident.asset_geometry_id ? "asset geometry changed"
                                                                                              : "buffer size changed");
            if (!a_static_buffer(&resident.vertices, instance.vertices, vertex_bytes, "vertex buffer"))
                return false;
            tally.facts.created_vertex_buffers += 1;
            tally.facts.uploaded_vertex_bytes += vertex_bytes;
            resident.vertex_bytes = vertex_bytes;
            resident.asset_geometry_id = instance.asset_geometry_id;
            if (instance.skin_attributes != nullptr && attribute_bytes > 0) {
                if (!a_static_buffer(&resident.attributes, instance.skin_attributes, attribute_bytes,
                                     "skin attribute buffer"))
                    return false;
                tally.facts.created_skin_attribute_buffers += 1;
                tally.facts.uploaded_skin_attribute_bytes += attribute_bytes;
                resident.attribute_bytes = attribute_bytes;
            }
            if (instance.morph_hits != nullptr && instance.morph_hit_count > 0) {
                const std::size_t hit_bytes =
                    instance.morph_hit_count * static_cast<std::size_t>(cpu_render::kMorphHitFloats) * sizeof(float);
                delete resident.morph_hits;
                resident.morph_hits = nullptr;
                QRhiBuffer *fresh = graphics_->newBuffer(QRhiBuffer::Immutable, QRhiBuffer::StorageBuffer,
                                                         static_cast<quint32>(hit_bytes));
                if (fresh == nullptr || !fresh->create()) {
                    delete fresh;
                    *failure = "[FAIL] viewport: cannot create the morph offset buffer (" + std::to_string(hit_bytes) +
                               " bytes, " + name + ")";
                    return false;
                }
                batch->uploadStaticBuffer(fresh, instance.morph_hits);
                resident.morph_hits = fresh;
                resident.morph_hit_count = instance.morph_hit_count;
                tally.facts.created_skin_attribute_buffers += 1;
                tally.facts.uploaded_skin_attribute_bytes += hit_bytes;
            }
            skipped.push_back(name + ": the still mesh was transferred (" + creation +
                              "): the rest vertex stream and its skin attributes go up once per asset");
        } else {
            delete resident.vertices;
            resident.vertices = nullptr;
            delete resident.attributes;
            resident.attributes = nullptr;
            delete resident.morph_hits;
            resident.morph_hits = nullptr;
            resident.asset_geometry_id = 0;
            resident.vertex_bytes = 0;
            resident.attribute_bytes = 0;
            resident.morph_hit_count = 0;
            skipped.push_back(name + " carries no still mesh");
        }

        //   每拍变的那一半（骨矩阵流与形态权重）：按版本号命中。版本没变 = 这一份骨矩阵流已经在设备上。
        const std::string version =
            instance.bone_stream_version == nullptr ? std::string() : instance.bone_stream_version;
        if (instance.bone_count + 1 > kSkinBoneLimit) {
            *failure = "[FAIL] viewport: " + name + " carries " + std::to_string(instance.bone_count) +
                       " bone(s) and the bone matrix stream of one skeleton holds " +
                       std::to_string(kSkinBoneLimit - 1) + ": refuse to draw it with a stream that would be cut short";
            return false;
        }
        if (instance.morph_weight_count > kSkinMorphLimit) {
            *failure = "[FAIL] viewport: " + name + " carries " + std::to_string(instance.morph_weight_count) +
                       " morph weight(s) and the morph weight stream holds " + std::to_string(kSkinMorphLimit) +
                       ": refuse to draw it with a stream that would be cut short";
            return false;
        }
        const std::size_t bone_bytes = (instance.bone_count + 1) * sizeof(Mat4);
        const std::size_t weight_rows = (instance.morph_weight_count + 3) / 4;
        const std::size_t weight_bytes = weight_rows * 4 * sizeof(float);
        if (resident.bone_matrices != nullptr && resident.morph_weights != nullptr &&
            version == resident.bone_stream_version) {
            skipped.push_back(name + ": the bone matrix stream hit (the version '" + version +
                              "' did not change: the bone matrices and the morph weights are already on the device)");
        } else {
            if (resident.bone_matrices == nullptr || !the_updatable_buffer_holds) {
                delete resident.bone_matrices;
                resident.bone_matrices = nullptr;
                delete resident.morph_weights;
                resident.morph_weights = nullptr;
            }
            if (resident.bone_matrices == nullptr) {
                resident.bone_matrices = graphics_->newBuffer(
                    the_updatable_buffer_holds ? QRhiBuffer::Dynamic : QRhiBuffer::Immutable, QRhiBuffer::UniformBuffer,
                    static_cast<quint32>(kSkinBoneLimit * sizeof(Mat4)));
                if (resident.bone_matrices == nullptr || !resident.bone_matrices->create()) {
                    *failure = "[FAIL] viewport: cannot create the bone matrix buffer (" +
                               std::to_string(kSkinBoneLimit * sizeof(Mat4)) + " bytes, " + name + ")";
                    return false;
                }
                tally.facts.created_bone_matrix_buffers += 1;
                a_beat_buffer_was_created = true;
            }
            if (resident.morph_weights == nullptr) {
                resident.morph_weights = graphics_->newBuffer(
                    the_updatable_buffer_holds ? QRhiBuffer::Dynamic : QRhiBuffer::Immutable, QRhiBuffer::UniformBuffer,
                    static_cast<quint32>(kSkinMorphRows * 4 * sizeof(float)));
                if (resident.morph_weights == nullptr || !resident.morph_weights->create()) {
                    *failure = "[FAIL] viewport: cannot create the morph weight buffer (" +
                               std::to_string(kSkinMorphRows * 4 * sizeof(float)) + " bytes, " + name + ")";
                    return false;
                }
                tally.facts.created_bone_matrix_buffers += 1;
                a_beat_buffer_was_created = true;
            }
            //   只传这一具骨架真的有的那几行：骨数加最后那一行单位矩阵（形态权重同理，只传用到的那几行）。
            if (instance.bone_matrices != nullptr && bone_bytes > 0) {
                if (the_updatable_buffer_holds)
                    batch->updateDynamicBuffer(resident.bone_matrices, 0, bone_bytes, instance.bone_matrices);
                else
                    batch->uploadStaticBuffer(resident.bone_matrices, 0, static_cast<quint32>(bone_bytes),
                                              instance.bone_matrices);
                tally.bone_matrix_bytes += bone_bytes;
                tally.facts.uploaded_bone_matrix_bytes += bone_bytes;
            }
            if (instance.morph_weights != nullptr && weight_bytes > 0) {
                if (the_updatable_buffer_holds)
                    batch->updateDynamicBuffer(resident.morph_weights, 0, weight_bytes, instance.morph_weights);
                else
                    batch->uploadStaticBuffer(resident.morph_weights, 0, static_cast<quint32>(weight_bytes),
                                              instance.morph_weights);
                tally.morph_weight_bytes += weight_bytes;
                tally.facts.uploaded_morph_weight_bytes += weight_bytes;
            }
            resident.bone_stream_version = version;
            skipped.push_back(name + ": the bone matrix stream was transferred (the version became '" + version +
                              "'): " + std::to_string(bone_bytes) + " byte(s) of bone matrices and " +
                              std::to_string(weight_bytes) + " byte(s) of morph weights");
        }
        //   索引流：身份（这一份实例的资产几何）没变就命中 —— 不重建、不重传。
        const std::size_t index_bytes = instance.index_count * sizeof(std::uint32_t);
        const bool the_index_hits = instance.asset_geometry_id != 0 && index_buffers_[at] != nullptr &&
                                    asset_geometry_ids_[at] == instance.asset_geometry_id &&
                                    static_cast<std::size_t>(index_buffers_[at]->size()) == index_bytes;

        if (instance.indices != nullptr && instance.index_count > 0) {
            if (the_index_hits) {
                skipped.push_back("instance " + std::to_string(instance.index) +
                                  ": the index stream hit (the asset"
                                  " geometry #" +
                                  std::to_string(instance.asset_geometry_id) + " is the same one)");
            } else {
                delete index_buffers_[at];
                index_buffers_[at] = nullptr;
                QRhiBuffer *fresh = graphics_->newBuffer(QRhiBuffer::Immutable, QRhiBuffer::IndexBuffer,
                                                         static_cast<quint32>(index_bytes));
                if (!fresh->create()) {
                    *failure = "[FAIL] viewport: cannot create the index buffer (" + std::to_string(index_bytes) +
                               " bytes, instance " + std::to_string(instance.index) + ")";
                    delete fresh;
                    return false;
                }
                if (static_cast<std::size_t>(fresh->size()) != index_bytes) {
                    *failure = "[FAIL] viewport: instance " + std::to_string(instance.index) +
                               " has index buffer size " + std::to_string(fresh->size()) +
                               " which does not match the " + std::to_string(index_bytes) +
                               " bytes about to be uploaded";
                    delete fresh;
                    return false;
                }
                batch->uploadStaticBuffer(fresh, instance.indices);
                index_buffers_[at] = fresh;
                tally.facts.created_index_buffers += 1;
                tally.facts.uploaded_index_bytes += index_bytes;
            }
        } else {
            delete index_buffers_[at];
            index_buffers_[at] = nullptr;
            skipped.push_back("instance " + std::to_string(instance.index) + " carries no index stream");
        }
        index_counts_[at] = static_cast<std::uint32_t>(instance.index_count);
    }

    std::size_t segments = 0;
    for (const RenderCoreInstance &instance : frame.instances)
        segments += segment_count_of(instance);
    //   材质段那一族：身份（每一份实例的资产几何）没变就留着上一拍那一份 uniform 缓冲与逐段的着色资源。
    //   逐段的着色资源里还接着这一份实例的骨矩阵流与形态权重，那两条缓冲新建过就一并重建。
    const bool the_materials_hit = material_buffer_ != nullptr && material_resources_.size() == segments &&
                                   asset_geometry_ids_ == current_asset_geometry_ids && !a_beat_buffer_was_created;
    if (!the_materials_hit) {
        for (QRhiShaderResourceBindings *resources : material_resources_)
            delete resources;
        material_resources_.clear();
        delete material_buffer_;
        material_buffer_ = nullptr;
    }
    if (segments == 0)
        skipped.push_back("this batch carries no material segment");
    if (segments > 0 && !the_materials_hit) {
        const std::size_t bytes = segments * kMaterialUniformStride;
        material_buffer_ =
            graphics_->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer, static_cast<quint32>(bytes));
        if (!material_buffer_->create()) {
            *failure = "[FAIL] viewport: cannot create the material uniform buffer (" + std::to_string(bytes) +
                       " bytes for " + std::to_string(segments) + " material segment(s))";
            delete material_buffer_;
            material_buffer_ = nullptr;
            return false;
        }
        tally.facts.created_material_buffers += 1;
        std::size_t at = 0;
        std::size_t built_in_toons = 0;
        std::size_t subtexture_materials = 0;
        std::vector<std::string> said;
        for (std::size_t instance_at = 0; instance_at < frame.instances.size(); instance_at++) {
            const RenderCoreInstance &instance = frame.instances[instance_at];
            const std::string model_path =
                instance.model_path == nullptr ? std::string() : std::string(instance.model_path);
            for (std::size_t slot = 0; slot < segment_count_of(instance); slot++, at++) {
                const cpu_render::MaterialSegment &material = instance.materials[slot];
                const quint32 offset = static_cast<quint32>(at * kMaterialUniformStride);
                float uniform[kMaterialUniformBytes / sizeof(float)] = {};
                for (int cell = 0; cell < 4; cell++)
                    uniform[cell] = material.diffuse[cell];
                uniform[4] = kAlphaTestThreshold;
                uniform[8] = kMarkerRgba[0] / 255.0f;
                uniform[9] = kMarkerRgba[1] / 255.0f;
                uniform[10] = kMarkerRgba[2] / 255.0f;
                for (int channel = 0; channel < 3; channel++) {
                    uniform[12 + channel] = material.ambient[channel];
                    uniform[16 + channel] = material.specular[channel];
                }
                uniform[15] = kAmbientShare;
                uniform[19] = material.specular_power;
                uniform[20] = kToonRampPinnedCoordinate;
                //   toon 那一格占 20..23（四个 float），球面从 24 起：x = 模式，y = y 符号。
                uniform[24] = 0.0f;
                uniform[25] = kSphereUvYSign;
                //   这张材质挂的那一格贴图：没挂 = 1x1 白，挂了解不开 = 1x1 品红 + 一句点名理由。
                const auto declared_of = [&instance](int slot_index) {
                    return slot_index >= 0 && static_cast<std::size_t>(slot_index) < instance.texture_count &&
                                   instance.textures != nullptr
                               ? std::string(instance.textures[slot_index])
                               : std::string();
                };
                const std::string declared = declared_of(material.diffuse_texture);
                const TextureTable::Lookup texture = textures_.acquire(batch, model_path, declared, failure);
                if (texture.texture == nullptr)
                    return false;
                uniform[5] = texture.marker ? 1.0f : 0.0f;
                //   球面：乘算与加算各有一格，取样点由视空间法线定。subtexture 那一格各家实现的算式互相矛盾
                //   （没有出处），这一版按无球面画，并在这一帧末尾按份数报一句。挂了球面图却解不开的也按无球面
                //   画，并留一行点名理由：深色材质乘上品红标记会把它压成一团近黑，"这一块坏了"就不再可见。
                QRhiTexture *sphere = nullptr;
                if (material.sphere_texture >= 0 && (material.sphere_mode == cpu_render::kSphereModeMultiply ||
                                                     material.sphere_mode == cpu_render::kSphereModeAdd)) {
                    if (const std::string sphere_declared = declared_of(material.sphere_texture);
                        !sphere_declared.empty()) {
                        const TextureTable::Lookup map = textures_.acquire(batch, model_path, sphere_declared, failure);
                        if (map.texture == nullptr)
                            return false;
                        if (map.problem.empty()) {
                            sphere = map.texture;
                            uniform[24] = material.sphere_mode == cpu_render::kSphereModeAdd ? 2.0f : 1.0f;
                        } else if (log != nullptr) {
                            const std::string line = "[WARN] render: material '" + material.name + "' sphere map '" +
                                                     sphere_declared + "' cannot be decoded: " + map.problem +
                                                     "; this material is drawn without a sphere map";
                            bool repeated = false;
                            for (const std::string &kept : said)
                                repeated = repeated || kept == line;
                            if (!repeated) {
                                said.push_back(line);
                                log->push_back(line);
                            }
                        }
                    }
                }
                if (material.sphere_mode == cpu_render::kSphereModeSubTexture)
                    subtexture_materials++;
                batch->updateDynamicBuffer(material_buffer_, offset, kMaterialUniformBytes, uniform);
                if (!texture.problem.empty() && log != nullptr) {
                    const std::string line = "[WARN] render: material '" + material.name + "' texture '" + declared +
                                             "' cannot be decoded: " + texture.problem +
                                             "; this material is drawn magenta";
                    bool repeated = false;
                    for (const std::string &kept : said)
                        repeated = repeated || kept == line;
                    if (!repeated) {
                        said.push_back(line);
                        log->push_back(line);
                    }
                }
                //   toon：内建编号（那一格是 0..9 的数、盘上没有文件）与完全没挂的那一格都用程序生成的渐变，
                //   挂了文件就用那张文件，解不开时退回渐变并留一行点名理由。缺资产的那种按这一帧的份数报。
                QRhiTexture *ramp = textures_.generated_ramp();
                if (material.toon_is_shared) {
                    built_in_toons++;
                } else if (const std::string toon_declared = declared_of(material.toon_texture);
                           !toon_declared.empty()) {
                    const TextureTable::Lookup toon = textures_.acquire(batch, model_path, toon_declared, failure);
                    if (toon.texture == nullptr)
                        return false;
                    if (toon.problem.empty()) {
                        ramp = toon.texture;
                    } else if (log != nullptr) {
                        const std::string line = "[WARN] render: material '" + material.name + "' toon ramp '" +
                                                 toon_declared + "' cannot be decoded: " + toon.problem +
                                                 "; this material is drawn with the generated ramp";
                        bool repeated = false;
                        for (const std::string &kept : said)
                            repeated = repeated || kept == line;
                        if (!repeated) {
                            said.push_back(line);
                            log->push_back(line);
                        }
                    }
                }
                const InstanceBuffers &resident = skinned_[instance_at];
                QRhiShaderResourceBindings *resources = graphics_->newShaderResourceBindings();
                resources->setBindings(
                    {QRhiShaderResourceBinding::uniformBuffer(0, camera_stages(), uniform_buffer_),
                     QRhiShaderResourceBinding::uniformBuffer(1, QRhiShaderResourceBinding::FragmentStage,
                                                              material_buffer_, offset, kMaterialUniformStride),
                     QRhiShaderResourceBinding::sampledTexture(2, QRhiShaderResourceBinding::FragmentStage,
                                                               texture.texture, textures_.sampler()),
                     QRhiShaderResourceBinding::sampledTexture(3, QRhiShaderResourceBinding::FragmentStage, ramp,
                                                               textures_.ramp_sampler()),
                     QRhiShaderResourceBinding::sampledTexture(4, QRhiShaderResourceBinding::FragmentStage,
                                                               sphere == nullptr ? textures_.white() : sphere,
                                                               textures_.sampler()),
                     //   顶点阶段那三格：这一份实例这一拍的骨矩阵流与形态权重，加上随资产常驻的形态偏移表。
                     QRhiShaderResourceBinding::uniformBuffer(5, QRhiShaderResourceBinding::VertexStage,
                                                              resident.bone_matrices),
                     QRhiShaderResourceBinding::uniformBuffer(6, QRhiShaderResourceBinding::VertexStage,
                                                              resident.morph_weights),
                     QRhiShaderResourceBinding::bufferLoad(
                         7, QRhiShaderResourceBinding::VertexStage,
                         resident.morph_hits != nullptr ? resident.morph_hits : placeholder_morph_hit_buffer_)});
                if (!resources->create()) {
                    *failure = "[FAIL] viewport: cannot create the shader resource bindings of material segment " +
                               std::to_string(at) + " (instance " + std::to_string(instance.index) + ", material " +
                               std::to_string(slot) + ")";
                    delete resources;
                    return false;
                }
                material_resources_.push_back(resources);
            }
        }
        //   共享 toon 的那一格是内建编号，资产里没有对应的文件：这一帧有几个材质落到那条渐变上说一句，
        //   一句就够（同一个材质重复出现时不重复报），条数是这一帧的材质个数。
        if (built_in_toons > 0 && log != nullptr) {
            log->push_back("[WARN] render: " + std::to_string(built_in_toons) +
                           " material(s) name a built-in toon ramp (a number, not a file in the asset); this frame"
                           " draws them with the generated ramp");
        }
        //   subtexture 那一格：各家实现的算式互相矛盾（没有出处），这一版按无球面画，这一帧有几个材质声明了它
        //   说一句，条数是这一帧的材质个数。
        if (subtexture_materials > 0 && log != nullptr) {
            log->push_back("[WARN] render: " + std::to_string(subtexture_materials) +
                           " material(s) declare the subtexture sphere mode, whose arithmetic differs between"
                           " implementations; this frame draws them without a sphere map");
        }
    }
    if (the_materials_hit)
        skipped.push_back("the material segments hit (the asset geometry did not change)");
    asset_geometry_ids_ = current_asset_geometry_ids;

    const std::vector<float> wires = wire_stream(frame.in_the_world);
    //   世界线那一族：显示声明（网格与坐标轴那两个开关）没变就留着上一拍那一份。
    const bool the_world_lines_hit = world_wire_buffer_ != nullptr && world_line_identity_ == frame.world_line_identity;
    if (!wires.empty() && !the_world_lines_hit) {
        delete world_wire_buffer_;
        world_wire_buffer_ = nullptr;
        const std::size_t bytes = wires.size() * sizeof(float);
        world_wire_buffer_ =
            graphics_->newBuffer(QRhiBuffer::Immutable, QRhiBuffer::VertexBuffer, static_cast<quint32>(bytes));
        if (!world_wire_buffer_->create()) {
            *failure = "[FAIL] viewport: cannot create the vertex buffer of the grid and the axes (" +
                       std::to_string(bytes) + " bytes)";
            delete world_wire_buffer_;
            world_wire_buffer_ = nullptr;
            return false;
        }
        batch->uploadStaticBuffer(world_wire_buffer_, wires.data());
        world_wire_vertices_ = static_cast<std::uint32_t>(wires.size() / kWireFloats);
        tally.facts.created_world_line_buffers += 1;
    } else if (!wires.empty()) {
        skipped.push_back("the world lines hit (the display declaration did not change)");
    } else {
        delete world_wire_buffer_;
        world_wire_buffer_ = nullptr;
        world_wire_vertices_ = 0;
        skipped.push_back("this batch carries no world line");
    }
    world_line_identity_ = frame.world_line_identity;
    if (skipped.empty()) {
        tally.facts.skipped = "nothing was skipped";
    } else {
        std::string joined;
        for (const std::string &reason : skipped) {
            if (!joined.empty())
                joined += "; ";
            joined += reason;
        }
        tally.facts.skipped = joined;
    }
    cb->resourceUpdate(batch);
    if (uploaded != nullptr)
        *uploaded = tally;
    return true;
}

bool RenderCore::ensure_screen_triangles(std::size_t vertices) {
    if (screen_triangle_buffer_ != nullptr && screen_triangle_capacity_ >= vertices)
        return true;
    delete screen_triangle_buffer_;
    screen_triangle_buffer_ = nullptr;
    screen_triangle_capacity_ = 0;
    if (graphics_ == nullptr || vertices == 0)
        return false;
    const std::size_t bytes = vertices * kWireStride;
    QRhiBuffer *fresh =
        graphics_->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::VertexBuffer, static_cast<quint32>(bytes));
    if (fresh == nullptr || !fresh->create()) {
        delete fresh;
        return false;
    }
    screen_triangle_buffer_ = fresh;
    screen_triangle_capacity_ = vertices;
    return true;
}

void RenderCore::draw(QRhiCommandBuffer *cb, const RenderCoreFrame &frame) {
    if (!ready_ || cb == nullptr || model_pipelines_.cells[0][0] == nullptr ||
        model_pipelines_.cells[0][1] == nullptr || model_pipelines_.cells[1][0] == nullptr ||
        model_pipelines_.cells[1][1] == nullptr)
        return;

    //   相机那一格：viewproj 在前（世界那几条线的着色器只读它），后面是 view 自己与 eye 的位置。
    float uniform[kCameraUniformBytes / sizeof(float)] = {};
    std::memcpy(uniform, frame.view_projection.m, 16 * sizeof(float));
    std::memcpy(uniform + 16, frame.view.m, 16 * sizeof(float));
    uniform[32] = frame.eye.x;
    uniform[33] = frame.eye.y;
    uniform[34] = frame.eye.z;

    // 手柄那一层在像素坐标系里画：x 向右、y 向下，两格像素变成 NDC 的 -1..1。
    float pixels[16] = {1.0f, 0.0f, 0.0f, 0.0f, 0.0f, 1.0f, 0.0f, 0.0f, 0.0f, 0.0f, 1.0f, 0.0f, 0.0f, 0.0f, 0.0f, 1.0f};
    const float width = static_cast<float>(frame.pixels.width());
    const float height = static_cast<float>(frame.pixels.height());
    if (width > 0.0f && height > 0.0f) {
        pixels[0] = 2.0f / width;
        pixels[3] = -1.0f;
        pixels[5] = -2.0f / height;
        pixels[7] = 1.0f;
        pixels[11] = 0.5f;
    }
    std::vector<float> handles = wire_stream(frame.on_the_screen);
    if (handles.size() / kWireFloats > kMaxScreenWireVertices) {
        handles.clear();
    }
    //   骨骼叠加层每一帧现生成：屏幕空间的东西随相机走，而位置是这一帧的视口与投影才说得出的。
    const std::vector<float> overlay =
        bone_overlay_triangles(frame.bone_overlay, frame.pixels, frame.bone_overlay_scale, frame.view_projection);
    std::uint32_t overlay_vertices = 0;
    if (!overlay.empty() && ensure_screen_triangles(overlay.size() / kWireFloats))
        overlay_vertices = static_cast<std::uint32_t>(overlay.size() / kWireFloats);

    QRhiResourceUpdateBatch *batch = graphics_->nextResourceUpdateBatch();
    batch->updateDynamicBuffer(uniform_buffer_, 0, sizeof(uniform), uniform);
    if (pixel_uniform_buffer_ != nullptr)
        batch->updateDynamicBuffer(pixel_uniform_buffer_, 0, sizeof(pixels), pixels);
    if (screen_wire_buffer_ != nullptr && !handles.empty())
        batch->updateDynamicBuffer(screen_wire_buffer_, 0, handles.size() * sizeof(float), handles.data());
    if (screen_triangle_buffer_ != nullptr && overlay_vertices > 0)
        batch->updateDynamicBuffer(screen_triangle_buffer_, 0, static_cast<quint32>(overlay.size() * sizeof(float)),
                                   overlay.data());
    cb->resourceUpdate(batch);

    cb->beginPass(target_, display_.clear_colour, {1.0f, 0});
    cb->setViewport(
        QRhiViewport(0.0f, 0.0f, static_cast<float>(frame.pixels.width()), static_cast<float>(frame.pixels.height())));
    //   逐段挑管线：剔除看这一段自己的禁用剔除开关，混合看它的不透明度（小于 1 才走混合且不写深度）。
    //   选中的那一条只在换段时才重新绑定；段与段之间不排序，画的顺序就是资产里材质的顺序。
    QRhiGraphicsPipeline *bound = nullptr;
    std::size_t segment = 0;
    for (std::size_t i = 0; i < skinned_.size() && i < frame.instances.size(); i++) {
        const RenderCoreInstance &instance = frame.instances[i];
        const std::size_t segments = segment_count_of(instance);
        const InstanceBuffers &resident = skinned_[i];
        if (resident.vertices == nullptr || resident.attributes == nullptr || resident.bone_matrices == nullptr ||
            resident.morph_weights == nullptr || index_buffers_[i] == nullptr || index_counts_[i] == 0) {
            segment += segments;
            continue;
        }
        //   两条顶点缓冲：静置网格与每顶点的那条蒙皮属性；那两半每拍变的东西在着色资源里。
        const QRhiCommandBuffer::VertexInput inputs[2] = {QRhiCommandBuffer::VertexInput(resident.vertices, 0),
                                                          QRhiCommandBuffer::VertexInput(resident.attributes, 0)};
        for (std::size_t slot = 0; slot < segments && segment + slot < material_resources_.size(); slot++) {
            const cpu_render::MaterialSegment &material = instance.materials[slot];
            if (material.index_count == 0)
                continue;
            const bool translucent = material.diffuse[3] < 1.0f;
            QRhiGraphicsPipeline *wanted = model_pipeline(material.culling_disabled, translucent);
            if (wanted != bound) {
                cb->setGraphicsPipeline(wanted);
                bound = wanted;
            }
            cb->setShaderResources(material_resources_[segment + slot]);
            cb->setVertexInput(0, 2, inputs, index_buffers_[i], material.index_offset * sizeof(quint32),
                               QRhiCommandBuffer::IndexUInt32);
            cb->drawIndexed(material.index_count);
        }
        segment += segments;
    }
    if (world_wire_pipeline_ != nullptr && world_wire_buffer_ != nullptr && world_wire_vertices_ > 0) {
        cb->setGraphicsPipeline(world_wire_pipeline_);
        cb->setShaderResources(shader_resources_);
        const QRhiCommandBuffer::VertexInput input(world_wire_buffer_, 0);
        cb->setVertexInput(0, 1, &input);
        cb->draw(world_wire_vertices_);
    }
    if (screen_triangle_pipeline_ != nullptr && screen_triangle_buffer_ != nullptr && overlay_vertices > 0) {
        cb->setGraphicsPipeline(screen_triangle_pipeline_);
        cb->setShaderResources(pixel_shader_resources_);
        const QRhiCommandBuffer::VertexInput input(screen_triangle_buffer_, 0);
        cb->setVertexInput(0, 1, &input);
        cb->draw(overlay_vertices);
    }
    if (screen_wire_pipeline_ != nullptr && screen_wire_buffer_ != nullptr && !handles.empty()) {
        cb->setGraphicsPipeline(screen_wire_pipeline_);
        cb->setShaderResources(pixel_shader_resources_);
        const QRhiCommandBuffer::VertexInput input(screen_wire_buffer_, 0);
        cb->setVertexInput(0, 1, &input);
        cb->draw(static_cast<quint32>(handles.size() / kWireFloats));
    }
    cb->endPass();
}

} // namespace gui
} // namespace mmdm
