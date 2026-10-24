#pragma once

#include "cpu_render/display_options.h"
#include "cpu_render/material_segment.h"
#include "eval/math.h"

#include <cstddef>
#include <cstdint>
#include <functional>
#include <string>
#include <vector>

namespace mmdm {
namespace cpu_render {

//   两个渲染器的名字（闭集）：会话那一格、render_frame 的参数表与渲染器表都读这里。
constexpr const char *kCpuRendererName = "cpu";
constexpr const char *kGpuRendererName = "gpu";

// 世界坐标的一条线段。网格、坐标轴与骨骼叠加层的线段都装在它里面。
struct OverlaySegment {
    Vec3 from;
    Vec3 to;
    float colour[3];
};

// 借来的指针，调用期间有效。顶点已经是场景世界坐标（装配那一步把实例变换做过了）。
struct RenderInstanceView {
    const float *vertices = nullptr;
    std::size_t vertex_count = 0;
    const std::uint32_t *indices = nullptr;
    std::size_t index_count = 0;
    // 这个实例的材质段：gpu 按段逐段画，cpu 一个字段都不读（它按中性灰画）。
    const MaterialSegment *materials = nullptr;
    std::size_t material_count = 0;
    // 这个实例的贴图表与贴图的解析根，原样带过去。
    const char *const *textures = nullptr;
    std::size_t texture_count = 0;
    const char *model_path = nullptr;
};

struct RenderRequest {
    int width = 0;
    int height = 0;
    Mat4 view;
    Mat4 projection;
    //   相机在世界空间里的位置（高光那一项要的那一支"表面指向相机"由它算）；两个渲染器里只有 gpu 读它。
    Vec3 eye;
    std::vector<RenderInstanceView> instances;
    DisplayOptions display;
    //   骨骼叠加层那一条线（世界坐标、不做深度遮挡）：装配已经按开关给过它，两个渲染器照着画。
    std::vector<OverlaySegment> bones;
    //   那一条线自己的上限（生成它的那一处按它拒绝）：读数把它与顶点数一起报出去。
    std::size_t bones_budget = 0;
};

struct RenderImage {
    bool ok = false;
    std::string problem;
    int width = 0;
    int height = 0;
    std::vector<std::uint8_t> rgba8;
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
    //   空 = 此刻兑现得了；非空 = 一句具名理由。空函数 = 只由"这一版有没有它"回答（cpu 就是这样）。
    std::function<std::string()> why_it_cannot_draw_now;
};

} // namespace cpu_render
} // namespace mmdm
