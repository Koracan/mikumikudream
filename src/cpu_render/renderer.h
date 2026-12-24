#pragma once

import mmdm.types;
import mmdm.math;
#include "core/display_options.h"
#include "cpu_render/material_segment.h"
#include "cpu_render/skinning.h"

#include <cstddef>
#include <cstdint>
#include <functional>
#include <string>
#include <vector>

namespace mmdm {
namespace values {
struct BoneOverlayFacts;
}
namespace cpu_render {

//   两个渲染器的名字（闭集）：会话那一格、render_frame 的参数表与渲染器表都读这里。
constexpr const char *kCpuRendererName = "cpu";
constexpr const char *kGpuRendererName = "gpu";

struct LineSegment {
    Vec3 from;
    Vec3 to;
    float colour[3];
};

//   借来的指针，调用期间有效。装配交出的这一份实例有两半：不变的那一半（静置网格、蒙皮属性、形态偏移表、
//   索引流、材质段）与每拍变的那一半（骨矩阵流、形态权重、材质颜色）。蒙皮由渲染器自己做：顶点流是渲染器
//   算出来的，不是装配交下来的。
struct RenderInstanceView {
    //   静置顶点流（每顶点 kViewportVertexFloats 格：位置 / 法线 / uv）与每顶点的那条蒙皮属性。
    const float *vertices = nullptr;
    std::size_t vertex_count = 0;
    const float *skin_attributes = nullptr;
    //   形态的顶点偏移表（每一段 kMorphHitFloats 格：形态号、偏移 xyz）。
    const float *morph_hits = nullptr;
    std::size_t morph_hit_count = 0;
    //   这一拍变的那一半：每骨一行的骨矩阵流（最后一行是单位矩阵）与每个形态一格的权重。
    const Mat4 *bone_matrices = nullptr;
    std::size_t bone_count = 0;
    const float *morph_weights = nullptr;
    std::size_t morph_weight_count = 0;
    //   这一拍每个材质的颜色那几格（材质形态算出来的那一份），一个材质一格，与材质段一一对应。
    const MaterialValues *material_values = nullptr;
    std::size_t material_value_count = 0;
    //   这一拍那一半的版本号：它没变 = 这一份的骨矩阵流已经在设备上（核心按它决定传不传）。
    const char *bone_stream_version = nullptr;
    const std::uint32_t *indices = nullptr;
    std::size_t index_count = 0;
    //   这一份实例的资产几何身份：索引流与材质段住在它里面。身份没变就命中（不重建、不重传）；
    //   0 = 这一批没有资产几何身份，于是哪些字节都没得命中。
    std::size_t asset_geometry_id = 0;
    // 这个实例的材质段：gpu 按段逐段画，cpu 一个字段都不读（它按中性灰画）。
    const MaterialSegment *materials = nullptr;
    std::size_t material_count = 0;
    // 这个实例的贴图表与贴图的解析根，原样带过去。
    const char *const *textures = nullptr;
    std::size_t texture_count = 0;
    const char *model_path = nullptr;
};

//   一份实例那两半就是蒙皮的来源：两个渲染器从这里取同一份，于是"蒙成什么样"只有一处说得清。
inline SkinSource skin_source_of(const RenderInstanceView &instance) {
    SkinSource source;
    source.rest = instance.vertices;
    source.attributes = instance.skin_attributes;
    source.vertex_count = instance.vertex_count;
    source.morph_hits = instance.morph_hits;
    source.bone_matrices = instance.bone_matrices;
    source.bone_count = instance.bone_count;
    source.morph_weights = instance.morph_weights;
    source.morph_weight_count = instance.morph_weight_count;
    return source;
}

struct RenderRequest {
    int width = 0;
    int height = 0;
    Mat4 view;
    Mat4 projection;
    //   相机在世界空间里的位置（高光那一项要的那一支"表面指向相机"由它算）；两个渲染器里只有 gpu 读它。
    Vec3 eye;
    std::vector<RenderInstanceView> instances;
    DisplayOptions display;
    //   这一帧的骨骼叠加层事实（骨标记、控制器、相机图形）：装配交出来的那一份，gpu 按它画，cpu 一个字段都不读。
    //   空 = 这一帧没有那一层。它是借来的，调用期间有效。
    const mmdm::values::BoneOverlayFacts *bone_overlay = nullptr;
    //   这一次按部位染色：每一段材质画成它的组自己的颜色（cpu_render/part_colours.h 那唯一一份调色板），
    //   不采贴图、不打光。它是调用方的选择，不是显示声明的一格，所以窗口那一路每一位都明写 false。
    bool part_colours = false;
};

//   这一版为这些图建过几次东西：整台宿主的一生，不是这一张的。建不起设备的渲染器把它们留在 0 上
//   （它确实一个也没建），所以这一格不随渲染器换形状。
struct RenderFacts {
    std::size_t devices = 0;
    std::size_t targets = 0;
    std::size_t pipelines = 0;
    //   资产几何（索引流）真的传上设备的那几张：同一台设备同一份资产只该有这么一张。
    std::size_t static_geometry_uploads = 0;
    //   骨骼叠加层那一拍自己的三格：画了几次、重建了几次、两块动态缓冲多大。
    std::size_t bone_overlay_beats = 0;
    std::size_t bone_overlay_rebuilds = 0;
    std::size_t bone_overlay_capacity_bytes = 0;
};

struct RenderImage {
    bool ok = false;
    std::string problem;
    int width = 0;
    int height = 0;
    std::vector<std::uint8_t> rgba8;
    RenderFacts facts;
    //   这一张图的那一拍新建了几条每拍缓冲（骨矩阵流与形态权重）、传了多少骨矩阵字节：每拍重建还是复用由
    //   这两格读，不是后端名。
    std::size_t created_beat_buffers = 0;
    std::size_t uploaded_bone_matrix_bytes = 0;
    //   画这一帧时说不出口的那些事（一行一条，已成形如 [WARN] ... 的那一句）：调用方把它搬进答案里。
    std::vector<std::string> log;
    //   这一次是哪一块设备画的（空 = 这个渲染器建了设备才说得出来，由它自己的两格说）。
    std::string backend;
    std::string adapter;
};

// 按值放进一张向量，所以只装可拷贝的东西。
struct Renderer {
    std::string name;
    std::string backend;
    std::string adapter;
    std::function<RenderImage(const RenderRequest &)> render;
    //   这一个渲染器画不画得出按部位染色的那一份：cpu 只画中性灰，gpu 读那一份调色板。问这一格而不是问名字，
    //   "这一版有没有这个渲染器"与"它认不认这一格"于是各说各的。
    bool draws_part_colours = false;
    //   空 = 此刻兑现得了；非空 = 一句具名理由。空函数 = 只由"这一版有没有它"回答（cpu 就是这样）。
    std::function<std::string()> why_it_cannot_draw_now;
};

} // namespace cpu_render
} // namespace mmdm
