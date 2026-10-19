#pragma once

#include "cpu_render/display_options.h"
#include "eval/math.h"

#include <cstddef>
#include <cstdint>
#include <functional>
#include <string>
#include <vector>

namespace mmdm {
namespace cpu_render {

// 借来的指针，调用期间有效。model_matrix 是行主序的十六个 float。
struct RenderInstanceView {
    const float *vertices = nullptr;
    std::size_t vertex_count = 0;
    const std::uint32_t *indices = nullptr;
    std::size_t index_count = 0;
    const float *model_matrix = nullptr;
};

struct RenderRequest {
    int width = 0;
    int height = 0;
    Mat4 view;
    Mat4 projection;
    std::vector<RenderInstanceView> instances;
    DisplayOptions display;
};

struct RenderImage {
    bool ok = false;
    std::string problem;
    int width = 0;
    int height = 0;
    std::vector<std::uint8_t> rgba8;
};

// 按值放进一张向量，所以只装可拷贝的东西。
struct Renderer {
    std::string name;
    std::string backend;
    std::string adapter;
    std::function<RenderImage(const RenderRequest &)> render;
};

}  // namespace cpu_render
}  // namespace mmdm
