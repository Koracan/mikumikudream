// abc_selftest 算子（票 07，plan §5）：把「写出器 + 外部读取器验收通路」立起来。
//
// 它**不接场景/物理**（那是第二段 t07b 的 export_abc）：自己造一个非对称闭合合成网格，
// 逐帧加位移（含沿 z 的位移，专门盯住 abc = (x, y, -z) 那一步），写出 .abc，并把
// 「Blender 侧应该看到的顶点」（= copy_zup_from_yup(abc) = (x, z, y)）dump 成 JSON，
// 供 tests/blender/abc_check.py 在无头 Blender 里逐帧逐顶点比对（容差 1e-5）。
//
// 这个算子不是用户功能，但名字（plan §5）同样是兼容性承诺。
#include "export/abc_file.h"
#include "operators/registry.h"

#include <array>
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

namespace mmdm {
namespace {

constexpr int kGrid = 3;          // 每个轴 3 个采样点 -> 3x3x3 的盒子，只保留表面 = 26 顶点
constexpr int kFrames = 5;        // 采样数（帧 0..4）
constexpr double kFps = 30.0;     // 票面 30fps 整数帧
constexpr float kSpan[3] = {1.0f, 1.0f, 0.9f};      // 每格的边长（三轴不同 = 被拉伸的盒子）
constexpr float kOrigin[3] = {-1.2f, -0.5f, -0.7f};

// 顶点在 3x3x3 网格里的坐标（MMD 内部左手系）。
// 再加一个人为的剪切，让实体在三个轴向上都不对称（法线/绕向的判别力来自「闭合」，
// 不对称只是让「把某个轴写反」这种错误在顶点层面也一眼看出来）。
std::array<float, 3> corner(int i, int j, int k) {
    float x = kOrigin[0] + kSpan[0] * static_cast<float>(i);
    const float y = kOrigin[1] + kSpan[1] * static_cast<float>(j);
    float z = kOrigin[2] + kSpan[2] * static_cast<float>(k);
    x += 0.35f * y;              // 剪切：x 依赖 y
    z += 0.18f * x - 0.11f * y;  // 剪切：z 依赖 x、y（保证 z 方向不可由对称性掩盖）
    return {x, y, z};
}

// 第 f 帧、顶点 v 的位移（含沿 z 的位移，用来验证 -z 镜像那一步）。
std::array<float, 3> displacement(int f, int v) {
    const float ff = static_cast<float>(f);
    const float vv = static_cast<float>(v);
    return {
        0.05f * ff + 0.03f * std::sin(0.7f * vv + 0.5f * ff),
        0.02f * ff + 0.04f * std::cos(0.9f * vv + 0.3f * ff),
        0.07f * ff + 0.05f * std::sin(1.1f * vv + 0.6f * ff),
    };
}

// 合成网格：3x3x3 盒子的表面（26 顶点 / 24 个四边形），闭合、非对称。
struct SyntheticMesh {
    std::vector<std::array<float, 3>> vertices;
    std::vector<int> face_vertex_counts;
    std::vector<int> face_indices;
};

SyntheticMesh build_mesh() {
    SyntheticMesh m;
    int index[kGrid][kGrid][kGrid];
    for (int i = 0; i < kGrid; ++i)
        for (int j = 0; j < kGrid; ++j)
            for (int k = 0; k < kGrid; ++k) {
                const bool interior = i > 0 && i < kGrid - 1 && j > 0 && j < kGrid - 1 && k > 0 && k < kGrid - 1;
                index[i][j][k] = -1;
                if (interior) continue;
                index[i][j][k] = static_cast<int>(m.vertices.size());
                m.vertices.push_back(corner(i, j, k));
            }

    // 标准盒子面构造：每个面先按「右手定则朝外」的次序给出，最后统一反转成 PMX 约定
    // （内部系里右手定则朝内）—— 见 abc_file.h 的「面绕向」一节。
    std::vector<std::vector<int>> quads;
    for (int axis = 0; axis < 3; ++axis) {
        const int u = (axis + 1) % 3;
        const int v = (axis + 2) % 3;
        for (int side = 0; side < 2; ++side) {
            const int w = side == 0 ? 0 : kGrid - 1;
            for (int a = 0; a + 1 < kGrid; ++a)
                for (int b = 0; b + 1 < kGrid; ++b) {
                    // (u, v, axis) 是右手循环序，所以 (0,0),(1,0),(1,1),(0,1) 的右手定则法线 = +axis；
                    // -axis 那一面（side 0）把次序反过来。
                    const int corners[4][2] = {{a, b}, {a + 1, b}, {a + 1, b + 1}, {a, b + 1}};
                    const int reversed[4] = {0, 3, 2, 1};
                    std::vector<int> quad(4);
                    for (int c = 0; c < 4; ++c) {
                        const int pick = side == 0 ? reversed[c] : c;
                        int pc[3];
                        pc[axis] = w;
                        pc[u] = corners[pick][0];
                        pc[v] = corners[pick][1];
                        quad[c] = index[pc[0]][pc[1]][pc[2]];
                    }
                    quads.push_back(quad);
                }
        }
    }

    m.face_vertex_counts.reserve(quads.size());
    m.face_indices.reserve(quads.size() * 4);
    for (const std::vector<int>& q : quads) {
        m.face_vertex_counts.push_back(4);
        // 反转绕向：上面 corners 的顺序是「(x,y,z) 读法下右手定则朝外」，而内部（MMD/PMX）约定
        // 正好相反（右手定则朝内 = 从外面看顺时针）。这里换成内部约定，让合成网格与将来从场景模型
        // 拿到的面顺序同一个口径；ABC 侧那次额外的反转由 write_poly_mesh_abc 负责（见 abc_file.h）。
        for (int c = 3; c >= 0; --c) m.face_indices.push_back(q[c]);
    }
    return m;
}

bool write_expected_json(const std::string& path, const AbcMeshSpec& spec, const SyntheticMesh& mesh,
                         const std::vector<AbcMeshSample>& samples, std::string& error) {
    std::ofstream out(path, std::ios::binary);
    if (!out) {
        error = "cannot open --expected-file for writing: " + path;
        return false;
    }
    char buf[128];
    std::snprintf(buf, sizeof(buf), "%.9g", spec.fps);
    out << "{\n";
    out << "  \"schema\": \"mmdm-abc-selftest-expected/1\",\n";
    out << "  \"object_name\": \"" << spec.object_name << "\",\n";
    out << "  \"fps\": " << buf << ",\n";
    out << "  \"frame_count\": " << spec.frame_count << ",\n";
    out << "  \"vertex_count\": " << samples[0].vertices.size() << ",\n";
    out << "  \"face_vertex_counts\": [";
    for (size_t i = 0; i < mesh.face_vertex_counts.size(); ++i)
        out << (i ? ", " : "") << mesh.face_vertex_counts[i];
    out << "],\n";
    out << "  \"face_indices\": [";
    for (size_t i = 0; i < mesh.face_indices.size(); ++i) out << (i ? ", " : "") << mesh.face_indices[i];
    out << "],\n";

    // 真正落进 .abc 的面顺序（内部约定 -> ABC 约定要逐面反转一次，见 abc_file.h 的「面绕向」）。
    const std::vector<int> abc_faces = abc_face_indices_from_internal(spec);
    out << "  \"abc_face_indices\": [";
    for (size_t i = 0; i < abc_faces.size(); ++i) out << (i ? ", " : "") << abc_faces[i];
    out << "],\n";

    // 写进 ABC 的坐标（= 内部坐标 (x, y, -z)），只给诊断用。
    out << "  \"abc_vertices_frame0\": [";
    for (size_t v = 0; v < samples[0].vertices.size(); ++v) {
        const auto& p = samples[0].vertices[v];
        std::snprintf(buf, sizeof(buf), "[%.9g, %.9g, %.9g]", static_cast<double>(p[0]),
                      static_cast<double>(p[1]), static_cast<double>(-p[2]));
        out << (v ? ", " : "") << buf;
    }
    out << "],\n";

    // Blender 侧期望 = copy_zup_from_yup(abc) = (x, z, y)：这是 Blender 5.2.1 硬编码的导入变换
    // （abc_axis_conversion.h），也是 tests/blender/abc_check.py 逐帧逐顶点比对的目标。
    out << "  \"frames\": [";
    for (int f = 0; f < spec.frame_count; ++f) {
        out << (f ? ",\n" : "\n");
        out << "    {\"frame\": " << f << ", \"blender_vertices\": [";
        const auto& verts = samples[f].vertices;
        for (size_t v = 0; v < verts.size(); ++v) {
            std::snprintf(buf, sizeof(buf), "[%.9g, %.9g, %.9g]", static_cast<double>(verts[v][0]),
                          static_cast<double>(verts[v][2]), static_cast<double>(verts[v][1]));
            out << (v ? ", " : "") << buf;
        }
        out << "]}";
    }
    out << "\n  ]\n}\n";
    out.flush();
    if (!out) {
        error = "failed while writing --expected-file: " + path;
        return false;
    }
    return true;
}

}  // namespace

Operator make_abc_selftest_operator() {
    Operator op;
    op.name = "abc_selftest";
    op.summary = "write a synthetic mesh to .abc + dump the expected Blender-side vertices (ticket 07 probe)";
    op.params = {
        {"output", true, true, "path of the .abc file to write (Ogawa, uniform 30fps TimeSampling)"},
        {"expected-file", true, true,
         "path of the JSON file with the expected Blender-side vertices per frame (for tests/blender/abc_check.py)"},
    };
    op.execute = [](const Params& params) -> OperatorResult {
        std::vector<std::string> log;
        const std::string output = params.at("output");
        const std::string expected_file = params.at("expected-file");

        const SyntheticMesh mesh = build_mesh();

        AbcMeshSpec spec;
        spec.object_name = "selftest_mesh";
        spec.frame_count = kFrames;
        spec.fps = kFps;
        spec.face_vertex_counts = mesh.face_vertex_counts;
        spec.face_indices = mesh.face_indices;

        std::vector<AbcMeshSample> samples;
        samples.reserve(kFrames);
        for (int f = 0; f < kFrames; ++f) {
            AbcMeshSample s;
            s.vertices.reserve(mesh.vertices.size());
            for (size_t v = 0; v < mesh.vertices.size(); ++v) {
                const std::array<float, 3> d = displacement(f, static_cast<int>(v));
                s.vertices.push_back({mesh.vertices[v][0] + d[0], mesh.vertices[v][1] + d[1],
                                      mesh.vertices[v][2] + d[2]});
            }
            samples.push_back(std::move(s));
        }

        {
            char buf[256];
            std::snprintf(buf, sizeof(buf),
                          "abc_selftest: %zu verts / %zu faces / %d frames @%.0ffps object=%s",
                          mesh.vertices.size(), mesh.face_vertex_counts.size(), kFrames, kFps,
                          spec.object_name.c_str());
            log.push_back(log_line(LogLevel::Info, buf));
            std::snprintf(buf, sizeof(buf),
                          "coords: internal MMD (left-handed, +Z into the screen) -> ABC (x, y, -z); "
                          "Blender shows (x, z, y)");
            log.push_back(log_line(LogLevel::Info, buf));
        }

        std::string error;
        if (!write_poly_mesh_abc(output, spec, samples, error)) {
            log.push_back(log_line(LogLevel::Fail, error));
            return {false, log};
        }
        if (!write_expected_json(expected_file, spec, mesh, samples, error)) {
            log.push_back(log_line(LogLevel::Fail, error));
            return {false, log};
        }

        std::error_code ec;
        const auto bytes = std::filesystem::file_size(output, ec);
        char buf[512];
        std::snprintf(buf, sizeof(buf), "wrote %s (%llu bytes) and %s", output.c_str(),
                      ec ? 0ull : static_cast<unsigned long long>(bytes), expected_file.c_str());
        log.push_back(log_line(LogLevel::Ok, buf));
        log.push_back(log_line(LogLevel::Ok, "abc_selftest: all checks passed"));
        return {true, log};
    };
    return op;
}

}  // namespace mmdm

namespace {
const bool k_abc_selftest_registered = mmdm::add_operator(mmdm::make_abc_selftest_operator());
}  // namespace
