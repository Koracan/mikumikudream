#pragma once

import mmdm.types;
import mmdm.math;
#include <rhi/qrhi.h>

#include <vector>

namespace mmdm {
namespace gui {

//   一条线（网格、坐标轴、相机图形的视锥与手柄都画成它）：每顶点六格，position.xyz 与 colour.rgb。
constexpr int kWireFloats = 6;
constexpr int kWireStride = kWireFloats * static_cast<int>(sizeof(float));
constexpr int kWireColourOffset = 3 * static_cast<int>(sizeof(float));

namespace wire_source {

//   线的两个 stage 各一份烘好的包：一份源，SPIR-V 与 Direct3D 11 两个变体同在。
inline constexpr char kVertexResource[] = ":/shaders/wire.vert.qsb";
inline constexpr char kFragmentResource[] = ":/shaders/wire.frag.qsb";

} // namespace wire_source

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
