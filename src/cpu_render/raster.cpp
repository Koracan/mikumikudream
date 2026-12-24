module;

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <vector>
#include <string>
#include "core/display_options.h"
#include <functional>

module mmdm.cpu_render;

import mmdm.types;
import mmdm.math;
import mmdm.text;

namespace mmdm {
namespace cpu_render {
namespace {

float cell(const Mat4 &m, int row, int col) { return m.m[row * 4 + col]; }

struct Vec4 {
    float x = 0.0f;
    float y = 0.0f;
    float z = 0.0f;
    float w = 0.0f;
};

Vec4 transform4(const Mat4 &m, float x, float y, float z) {
    Vec4 out;
    out.x = cell(m, 0, 0) * x + cell(m, 0, 1) * y + cell(m, 0, 2) * z + cell(m, 0, 3);
    out.y = cell(m, 1, 0) * x + cell(m, 1, 1) * y + cell(m, 1, 2) * z + cell(m, 1, 3);
    out.z = cell(m, 2, 0) * x + cell(m, 2, 1) * y + cell(m, 2, 2) * z + cell(m, 2, 3);
    out.w = cell(m, 3, 0) * x + cell(m, 3, 1) * y + cell(m, 3, 2) * z + cell(m, 3, 3);
    return out;
}

// 与窗口那一份着色器同一盏灯、同一对系数：这一版没有光照系统，两处必须一起动。
constexpr float kAmbient = 0.28f;
constexpr float kDiffuse = 0.85f;

// 素模的基色。素模不读材质段的任何字段：它回答的是形状与剪影，贴图、球面、toon 与剔除是 gpu 那一份的事。
constexpr float kGrey = 0.5f;

Vec3 light() {
    static const Vec3 direction = normalize(vec3(0.35f, 0.80f, -0.45f));
    return direction;
}

float clamped(float value) { return value < 0.0f ? 0.0f : (value > 1.0f ? 1.0f : value); }

std::uint8_t to_byte(float value) { return static_cast<std::uint8_t>(clamped(value) * 255.0f + 0.5f); }

struct Canvas {
    int width = 0;
    int height = 0;
    std::vector<std::uint8_t> rgba8;
    std::vector<float> depth;

    Canvas(int width, int height)
        : width(width), height(height), rgba8(static_cast<std::size_t>(width) * static_cast<std::size_t>(height) * 4),
          depth(static_cast<std::size_t>(width) * static_cast<std::size_t>(height), 1.0f) {
        for (std::size_t at = 0; at < depth.size(); at++) {
            std::uint8_t *pixel = rgba8.data() + at * 4;
            pixel[0] = kBackgroundRed;
            pixel[1] = kBackgroundGreen;
            pixel[2] = kBackgroundBlue;
            pixel[3] = 255;
        }
    }

    void put(int x, int y, float z, float red, float green, float blue) {
        if (x < 0 || y < 0 || x >= width || y >= height)
            return;
        if (!(z >= 0.0f) || z > 1.0f)
            return;
        const std::size_t at =
            static_cast<std::size_t>(y) * static_cast<std::size_t>(width) + static_cast<std::size_t>(x);
        if (z >= depth[at])
            return;
        depth[at] = z;
        write(at, red, green, blue);
    }

    // 不做深度遮挡的那一条线层：它照写自己的像素，也不动深度（后面的东西与它无关，它不与谁争前后）。
    void put_on_top(int x, int y, float red, float green, float blue) {
        if (x < 0 || y < 0 || x >= width || y >= height)
            return;
        write(static_cast<std::size_t>(y) * static_cast<std::size_t>(width) + static_cast<std::size_t>(x), red, green,
              blue);
    }

    void write(std::size_t at, float red, float green, float blue) {
        std::uint8_t *pixel = rgba8.data() + at * 4;
        pixel[0] = to_byte(red);
        pixel[1] = to_byte(green);
        pixel[2] = to_byte(blue);
        pixel[3] = 255;
    }
};

struct ScreenVertex {
    float x = 0.0f;
    float y = 0.0f;
    float z = 0.0f;
    float inverse_w = 0.0f;
    Vec3 normal;
};

// 假 = 这个顶点在相机后面或近远平面之外，调用方丢掉整块三角面。
bool to_screen(const Mat4 &view, const Mat4 &projection, int width, int height, const Vec3 &world, const Vec3 &normal,
               ScreenVertex &out) {
    const Vec4 eye = transform4(view, world.x, world.y, world.z);
    const Vec4 clip = transform4(projection, eye.x, eye.y, eye.z);
    if (!(clip.w > 1e-6f))
        return false;
    const float inverse_w = 1.0f / clip.w;
    const float ndc_z = clip.z * inverse_w;
    if (!(ndc_z >= 0.0f) || ndc_z > 1.0f)
        return false;
    out.x = (clip.x * inverse_w * 0.5f + 0.5f) * static_cast<float>(width);
    out.y = (0.5f - clip.y * inverse_w * 0.5f) * static_cast<float>(height);
    out.z = ndc_z;
    out.inverse_w = inverse_w;
    out.normal = normal;
    return true;
}

float triangle_edge(const ScreenVertex &from, const ScreenVertex &to, float px, float py) {
    return (to.x - from.x) * (py - from.y) - (to.y - from.y) * (px - from.x);
}

void draw_triangle(Canvas &canvas, const ScreenVertex &a, const ScreenVertex &b, const ScreenVertex &c) {
    float area = (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x);
    if (!(std::fabs(area) > 1e-9f))
        return;
    ScreenVertex v0 = a;
    ScreenVertex v1 = b;
    ScreenVertex v2 = c;
    // 绕向摆正只是为了重心坐标非负，不是剔除。
    if (area < 0.0f) {
        v1 = c;
        v2 = b;
        area = -area;
    }
    const float min_x = std::fmin(std::fmin(v0.x, v1.x), v2.x);
    const float max_x = std::fmax(std::fmax(v0.x, v1.x), v2.x);
    const float min_y = std::fmin(std::fmin(v0.y, v1.y), v2.y);
    const float max_y = std::fmax(std::fmax(v0.y, v1.y), v2.y);
    const float right = static_cast<float>(canvas.width - 1);
    const float bottom = static_cast<float>(canvas.height - 1);
    if (max_x < 0.0f || max_y < 0.0f || min_x > right || min_y > bottom)
        return;
    const int x0 = static_cast<int>(std::floor(min_x < 0.0f ? 0.0f : min_x));
    const int x1 = static_cast<int>(std::ceil(max_x > right ? right : max_x));
    const int y0 = static_cast<int>(std::floor(min_y < 0.0f ? 0.0f : min_y));
    const int y1 = static_cast<int>(std::ceil(max_y > bottom ? bottom : max_y));
    const Vec3 lamp = light();
    for (int y = y0; y <= y1; y++) {
        const float py = static_cast<float>(y) + 0.5f;
        for (int x = x0; x <= x1; x++) {
            const float px = static_cast<float>(x) + 0.5f;
            const float w0 = triangle_edge(v1, v2, px, py) / area;
            const float w1 = triangle_edge(v2, v0, px, py) / area;
            const float w2 = triangle_edge(v0, v1, px, py) / area;
            if (w0 < -1e-6f || w1 < -1e-6f || w2 < -1e-6f)
                continue;
            const float z = w0 * v0.z + w1 * v1.z + w2 * v2.z;
            const float inverse_w = w0 * v0.inverse_w + w1 * v1.inverse_w + w2 * v2.inverse_w;
            if (!(inverse_w > 0.0f))
                continue;
            const float scale = 1.0f / inverse_w;
            const Vec3 normal =
                (v0.normal * (w0 * v0.inverse_w) + v1.normal * (w1 * v1.inverse_w) + v2.normal * (w2 * v2.inverse_w)) *
                scale;
            const float lambert = std::fabs(dot(normalize(normal), lamp));
            const float factor = kAmbient + kDiffuse * lambert;
            canvas.put(x, y, z, kGrey * factor, kGrey * factor, kGrey * factor);
        }
    }
}

struct ScreenSpan {
    float x0 = 0.0f;
    float y0 = 0.0f;
    float z0 = 0.0f;
    float x1 = 0.0f;
    float y1 = 0.0f;
    float z1 = 0.0f;
};

// Cohen-Sutherland：直接把越界那一头钉到边界上。按参数区间取样会把远处那头（投影到几十万像素之外）
// 的有效位丢掉，画出来是虚线。
bool clip_to_canvas(ScreenSpan &span, int width, int height) {
    const float right = static_cast<float>(width - 1);
    const float bottom = static_cast<float>(height - 1);
    const auto outcode = [&](float x, float y) {
        int code = 0;
        if (x < 0.0f)
            code |= 1;
        else if (x > right)
            code |= 2;
        if (y < 0.0f)
            code |= 4;
        else if (y > bottom)
            code |= 8;
        return code;
    };
    int code0 = outcode(span.x0, span.y0);
    int code1 = outcode(span.x1, span.y1);
    for (int guard = 0; guard < 24; guard++) {
        if ((code0 | code1) == 0)
            return true;
        if ((code0 & code1) != 0)
            return false;
        const bool first = code0 != 0;
        const int code = first ? code0 : code1;
        const float x0 = first ? span.x0 : span.x1;
        const float y0 = first ? span.y0 : span.y1;
        const float x1 = first ? span.x1 : span.x0;
        const float y1 = first ? span.y1 : span.y0;
        const float z0 = first ? span.z0 : span.z1;
        const float z1 = first ? span.z1 : span.z0;
        float at = 0.0f;
        float x = x0;
        float y = y0;
        if ((code & 8) != 0) {
            at = (bottom - y0) / (y1 - y0);
            y = bottom;
            x = x0 + (x1 - x0) * at;
        } else if ((code & 4) != 0) {
            at = (0.0f - y0) / (y1 - y0);
            y = 0.0f;
            x = x0 + (x1 - x0) * at;
        } else if ((code & 2) != 0) {
            at = (right - x0) / (x1 - x0);
            x = right;
            y = y0 + (y1 - y0) * at;
        } else {
            at = (0.0f - x0) / (x1 - x0);
            x = 0.0f;
            y = y0 + (y1 - y0) * at;
        }
        const float z = z0 + (z1 - z0) * at;
        if (first) {
            span.x0 = x;
            span.y0 = y;
            span.z0 = z;
            code0 = outcode(x, y);
        } else {
            span.x1 = x;
            span.y1 = y;
            span.z1 = z;
            code1 = outcode(x, y);
        }
    }
    return false;
}

void draw_segment(Canvas &canvas, const Mat4 &view, const Mat4 &projection, const LineSegment &segment,
                  bool depth_tested) {
    // 相机 z 就是透视投影的 w。裁在眼前极近处，剩下的交给深度：NDC z 在 [0,1] 之外的像素写不进来。
    constexpr float kInFrontOfTheEye = 1e-3f;
    Vec4 eye0 = transform4(view, segment.from.x, segment.from.y, segment.from.z);
    Vec4 eye1 = transform4(view, segment.to.x, segment.to.y, segment.to.z);
    const bool front0 = eye0.z > kInFrontOfTheEye;
    const bool front1 = eye1.z > kInFrontOfTheEye;
    if (!front0 && !front1)
        return;
    if (!front0) {
        const float t = (kInFrontOfTheEye - eye0.z) / (eye1.z - eye0.z);
        eye0.x += (eye1.x - eye0.x) * t;
        eye0.y += (eye1.y - eye0.y) * t;
        eye0.z = kInFrontOfTheEye;
    } else if (!front1) {
        const float t = (kInFrontOfTheEye - eye1.z) / (eye0.z - eye1.z);
        eye1.x += (eye0.x - eye1.x) * t;
        eye1.y += (eye0.y - eye1.y) * t;
        eye1.z = kInFrontOfTheEye;
    }
    const Vec4 clip0 = transform4(projection, eye0.x, eye0.y, eye0.z);
    const Vec4 clip1 = transform4(projection, eye1.x, eye1.y, eye1.z);
    if (!(clip0.w > 1e-6f) || !(clip1.w > 1e-6f))
        return;
    const float iw0 = 1.0f / clip0.w;
    const float iw1 = 1.0f / clip1.w;
    ScreenSpan span;
    span.x0 = (clip0.x * iw0 * 0.5f + 0.5f) * static_cast<float>(canvas.width);
    span.y0 = (0.5f - clip0.y * iw0 * 0.5f) * static_cast<float>(canvas.height);
    span.z0 = clip0.z * iw0;
    span.x1 = (clip1.x * iw1 * 0.5f + 0.5f) * static_cast<float>(canvas.width);
    span.y1 = (0.5f - clip1.y * iw1 * 0.5f) * static_cast<float>(canvas.height);
    span.z1 = clip1.z * iw1;
    if (!clip_to_canvas(span, canvas.width, canvas.height))
        return;
    const float dx = span.x1 - span.x0;
    const float dy = span.y1 - span.y0;
    const float dz = span.z1 - span.z0;
    const int steps = static_cast<int>(std::ceil(std::fmax(std::fabs(dx), std::fabs(dy)))) + 1;
    for (int step = 0; step <= steps; step++) {
        const float t = static_cast<float>(step) / static_cast<float>(steps);
        const int x = static_cast<int>(std::lround(span.x0 + dx * t));
        const int y = static_cast<int>(std::lround(span.y0 + dy * t));
        if (depth_tested)
            canvas.put(x, y, span.z0 + dz * t, segment.colour[0], segment.colour[1], segment.colour[2]);
        else
            canvas.put_on_top(x, y, segment.colour[0], segment.colour[1], segment.colour[2]);
    }
}

} // namespace

std::vector<LineSegment> overlay_segments(const DisplayOptions &display) {
    std::vector<LineSegment> segments;
    // 先坐标轴后网格：两根轴与网格 i = 0 那两条线重合，先画的留在画面上。
    if (display.axes) {
        const float span = static_cast<float>(kGridMajorExtent) * kGridMajorStep;
        segments.push_back(LineSegment{
            vec3(-span, 0.0f, 0.0f), vec3(span, 0.0f, 0.0f), {kAxisXColour[0], kAxisXColour[1], kAxisXColour[2]}});
        segments.push_back(LineSegment{
            vec3(0.0f, -span, 0.0f), vec3(0.0f, span, 0.0f), {kAxisYColour[0], kAxisYColour[1], kAxisYColour[2]}});
        segments.push_back(LineSegment{
            vec3(0.0f, 0.0f, -span), vec3(0.0f, 0.0f, span), {kAxisZColour[0], kAxisZColour[1], kAxisZColour[2]}});
    }
    if (display.grid) {
        const int minor_per_major = static_cast<int>(std::lround(kGridMajorStep / kGridMinorStep));
        const int steps = kGridMajorExtent * minor_per_major;
        const float span = static_cast<float>(steps) * kGridMinorStep;
        segments.reserve(segments.size() + static_cast<std::size_t>(steps) * 2 + 2);
        for (int i = -steps; i <= steps; i++) {
            const float offset = static_cast<float>(i) * kGridMinorStep;
            const float level = (i % minor_per_major) == 0 ? kGridMajorLevel : kGridMinorLevel;
            segments.push_back(LineSegment{vec3(-span, 0.0f, offset), vec3(span, 0.0f, offset), {level, level, level}});
            segments.push_back(LineSegment{vec3(offset, 0.0f, -span), vec3(offset, 0.0f, span), {level, level, level}});
        }
    }
    return segments;
}

std::size_t world_line_identity_of(const DisplayOptions &display) {
    std::uint64_t hash = 1469598103934665603ull;
    const unsigned char switches[2] = {static_cast<unsigned char>(display.grid ? 1 : 0),
                                       static_cast<unsigned char>(display.axes ? 1 : 0)};
    for (const unsigned char one : switches) {
        hash ^= static_cast<std::uint64_t>(one);
        hash *= 1099511628211ull;
    }
    return static_cast<std::size_t>(hash);
}

RenderImage raster_frame(const RenderRequest &request) {
    RenderImage image;
    if (request.width <= 0 || request.height <= 0) {
        image.problem = TextBuilder()
                            .literal("a picture needs two positive sides, and this run asked for ")
                            .integer(request.width)
                            .literal("x")
                            .integer(request.height)
                            .take();
        return image;
    }
    Canvas canvas(request.width, request.height);

    for (const RenderInstanceView &instance : request.instances) {
        if (instance.vertices == nullptr || instance.indices == nullptr || instance.vertex_count == 0)
            continue;
        //   蒙皮在这一侧做：装配交下来的只有静置网格与这一拍的骨矩阵流，蒙出来的世界坐标是这一条路自己的。
        std::vector<Vec3> positions;
        std::vector<Vec3> normals;
        skin_vertices(skin_source_of(instance), &positions, &normals);
        for (std::size_t at = 0; at + 2 < instance.index_count; at += 3) {
            ScreenVertex corners[3];
            bool on_screen = true;
            for (int corner = 0; corner < 3 && on_screen; corner++) {
                const std::uint32_t index = instance.indices[at + static_cast<std::size_t>(corner)];
                if (static_cast<std::size_t>(index) >= instance.vertex_count) {
                    on_screen = false;
                    break;
                }
                //   蒙出来的那两格已经是场景世界坐标，这里一格变换都不做。
                const Vec3 world = positions[index];
                const Vec3 normal = normalize(normals[index]);
                on_screen = to_screen(request.view, request.projection, request.width, request.height, world, normal,
                                      corners[corner]);
            }
            if (!on_screen)
                continue;
            draw_triangle(canvas, corners[0], corners[1], corners[2]);
        }
    }

    for (const LineSegment &segment : overlay_segments(request.display)) {
        draw_segment(canvas, request.view, request.projection, segment, true);
    }

    image.ok = true;
    image.width = request.width;
    image.height = request.height;
    image.rgba8 = std::move(canvas.rgba8);
    return image;
}

} // namespace cpu_render
} // namespace mmdm
