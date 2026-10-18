#pragma once

namespace mmdm {
namespace cpu_render {

//   交错顶点格式：position.xyz normal.xyz color.rgb = 九个 float32，stride 36 字节。
//   这是它的**唯一**声明：装配（会话的视图装配）、窗口那一跑，以及公开读数都读这一份。
//   那句格式文本本身就是这一格的版本（换格式就得换它），读数照它自报。
constexpr int kViewportVertexFloats = 9;
constexpr int kViewportVertexStride = kViewportVertexFloats * 4;

//   公开读数（视口 dump 的 vertex_format）自报的就是这一串。
extern const char *const kViewportVertexFormat;

}  // namespace cpu_render
}  // namespace mmdm
