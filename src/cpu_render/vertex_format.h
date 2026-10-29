#pragma once

namespace mmdm {
namespace cpu_render {

constexpr int kViewportVertexFloats = 8;
constexpr int kViewportVertexStride = kViewportVertexFloats * 4;

//   一个顶点蒙皮之前的那条属性：四格骨下标、四格权重、一格蒙皮种类（与资产的骨类型同一个号）、
//   一格它有几条骨权重、两格形态偏移表里的那一段（起点与条数），以及 SDEF 的三格（中心与两个偏移）。
constexpr int kSkinAttributeFloats = 21;
//   一个顶点最多挂几条骨（与资产那一边的 kMaxVertexBoneWeights 是同一个数）。
constexpr int kMaxSkinBones = 4;
constexpr int kSkinAttributeStride = kSkinAttributeFloats * 4;
constexpr int kSkinAttributeBonesCell = 0;
constexpr int kSkinAttributeWeightsCell = 4;
constexpr int kSkinAttributeKindCell = 8;
constexpr int kSkinAttributeWeightCountCell = 9;
constexpr int kSkinAttributeMorphStartCell = 10;
constexpr int kSkinAttributeMorphCountCell = 11;
constexpr int kSkinAttributeSdefCenterCell = 12;
constexpr int kSkinAttributeSdefOffset0Cell = 15;
constexpr int kSkinAttributeSdefOffset1Cell = 18;

//   形态的顶点偏移表按顶点聚成一条：第 v 个顶点的那几段是那两格点名的一段，每一段四格
//   （形态号、偏移 xyz），先后就是资产声明它们的先后。
constexpr int kMorphHitFloats = 4;

extern const char *const kViewportVertexFormat;

}
}
