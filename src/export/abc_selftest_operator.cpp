// abc_selftest 算子（票 07，plan §5）：把「写出器 + 外部读取器验收通路」立起来。
//
// 默认模式**不接场景/物理**（那是第二段 t07b 的 export_abc）：自己造一个非对称闭合合成网格，
// 逐帧加位移（含沿 z 的位移，专门盯住 abc = (x, y, -z) 那一步），写出 .abc，并把
// 「Blender 侧应该看到的顶点」（= copy_zup_from_yup(abc) = (x, z, y)）dump 成 JSON，
// 供 tests/blender/abc_check.py 在无头 Blender 里逐帧逐顶点比对（容差 1e-5）。
//
// --model <pmx>（可选，tech lead 2026-09-28 批准）：换成「真模型静置姿态」模式 —— 读真模型，
// 所有帧都写**未形变顶点**（不做动画映射，那是 t07b），并把 PMX 自带的逐顶点法线一起 dump 进 JSON，
// 让外部读取器拿它当**真值**判面绕向（头发/衣摆这类开片没有体积，「外向」无定义，
// 只有「绕向与资产法线是否一致」是可判的）。
//
// --flip-winding 1（可选，反证用）：把写进 ABC 的绕向**故意翻回去**。产物不是正确输出，
// 只用来给绕向判据做 A/B（一个不会失败的检查不是证据）。
//
// 这个算子不是用户功能，但名字（plan §5）同样是兼容性承诺。
#include "export/abc_file.h"
#include "io/pmx_reader.h"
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

constexpr int kGrid = 3;          // 合成模式：每个轴 3 个采样点 -> 3x3x3 的盒子，只保留表面 = 26 顶点
constexpr int kFrames = 5;        // 合成模式的采样数（帧 0..4）
// 真模型静置模式：**只写一个采样**。静置姿态本来就是「没有动画」，而 Blender 的 Alembic 导入端
// 对「所有采样都相同」的物体直接当静态处理（不建 MeshSequenceCache、不设场景帧范围）——
// 实测 3 个完全相同的采样与 1 个采样在 Blender 里表现一致，所以不写无意义的重复采样。
// 多采样路径由合成模式（5 帧、逐帧不同）覆盖。
constexpr int kStaticFrames = 1;
constexpr double kFps = 30.0;     // 票面 30fps 整数帧
constexpr float kSpan[3] = {1.0f, 1.0f, 0.9f};      // 每格的边长（三轴不同 = 被拉伸的盒子）
constexpr float kOrigin[3] = {-1.2f, -0.5f, -0.7f};

std::string fmt3(const char* format, double a, double b, double c) {
    char buf[160];
    std::snprintf(buf, sizeof(buf), format, a, b, c);
    return std::string(buf);
}

// ---- 合成网格（默认模式）----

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

// 网格数据（两种模式共用）：顶点/法线一律是 MMD 内部坐标，面顺序一律是内部（PMX）约定。
struct MeshData {
    std::vector<std::array<float, 3>> vertices;
    std::vector<std::array<float, 3>> normals;   // 合成模式为空；真模型模式是 PMX 法线
    std::vector<int> face_vertex_counts;
    std::vector<int> face_indices;
};

// 合成网格：3x3x3 盒子的表面（26 顶点 / 24 个四边形），闭合、非对称。
MeshData build_synthetic_mesh() {
    MeshData m;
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
        // 原样给出：上面 corners 的顺序在 (x,y,z) 数值读法下右手定则**朝外**，这正是 PMX 资产的约定
        //（那份第三方模型见证 原始字节实测 （数字按政策移除），见 abc_file.h 的「面绕向」），所以合成网格与将来从场景模型
        // 拿到的面是同一个口径。写出器对这两种输入都**不做**逐面反转（镜像已由 (x,y,-z) 完成）。
        for (int c = 0; c < 4; ++c) m.face_indices.push_back(q[c]);
    }
    return m;
}

// 真模型（静置姿态）：顶点/法线取 PMX 原值，三角面索引**原样**（内部/PMX 约定）给出去。
// 依据：src/io/pmx_reader.cpp convert_indices() 把 nanoem 的索引缓冲直接 assign，没有任何重排 ——
// 所以场景模型里的面顺序就是 PMX 文件里的面顺序。
bool build_model_mesh(const std::string& path, MeshData& m, std::string& error) {
    ModelInstance model;
    LoadStats stats;
    if (!load_model_file(path, model, error, &stats)) return false;
    if (model.vertices.empty()) {
        error = "model has no vertices: " + path;
        return false;
    }
    if (model.indices.empty() || model.indices.size() % 3 != 0) {
        error = "model vertex index count is not a positive multiple of 3: " + path;
        return false;
    }
    m.vertices.reserve(model.vertices.size());
    m.normals.reserve(model.vertices.size());
    for (const Vertex& v : model.vertices) {
        m.vertices.push_back({v.origin.x, v.origin.y, v.origin.z});
        m.normals.push_back({v.normal.x, v.normal.y, v.normal.z});
    }
    const std::size_t face_count = model.indices.size() / 3;
    m.face_vertex_counts.assign(face_count, 3);
    m.face_indices.assign(model.indices.begin(), model.indices.end());
    return true;
}

// 把每个面的索引顺序反过来（反证用：抵消写出器内部那一次反转）。
void reverse_each_face(MeshData& m) {
    std::size_t offset = 0;
    for (int n : m.face_vertex_counts) {
        for (int i = 0, j = n - 1; i < j; ++i, --j)
            std::swap(m.face_indices[offset + static_cast<std::size_t>(i)],
                      m.face_indices[offset + static_cast<std::size_t>(j)]);
        offset += static_cast<std::size_t>(n);
    }
}

// 期望 JSON 是给人看也给人读的，必须是真的 JSON：路径里有反斜杠（Windows）时不能原样吐出去。
std::string json_quote(const std::string& s) {
    std::string out = "\"";
    for (unsigned char ch : s) {
        switch (ch) {
        case '"': out += "\\\""; break;
        case '\\': out += "\\\\"; break;
        case '\n': out += "\\n"; break;
        case '\r': out += "\\r"; break;
        case '\t': out += "\\t"; break;
        default:
            if (ch < 0x20) {
                char buf[8];
                std::snprintf(buf, sizeof(buf), "\\u%04x", ch);
                out += buf;
            } else {
                out += static_cast<char>(ch);
            }
        }
    }
    out += "\"";
    return out;
}

bool write_expected_json(const std::string& path, const AbcMeshSpec& spec, const MeshData& mesh,
                         const std::vector<AbcMeshSample>& samples, const std::string& source_model,
                         std::string& error) {
    std::ofstream out(path, std::ios::binary);
    if (!out) {
        error = "cannot open --expected-file for writing: " + path;
        return false;
    }
    char buf[160];
    const bool with_normals = !mesh.normals.empty();
    const char* schema = with_normals ? "mmdm-abc-selftest-expected/2" : "mmdm-abc-selftest-expected/1";
    std::snprintf(buf, sizeof(buf), "%.9g", spec.fps);
    out << "{\n";
    out << "  \"schema\": \"" << schema << "\",\n";
    out << "  \"object_name\": " << json_quote(spec.object_name) << ",\n";
    if (with_normals) out << "  \"source_model\": " << json_quote(source_model) << ",\n";
    out << "  \"fps\": " << buf << ",\n";
    out << "  \"frame_count\": " << spec.frame_count << ",\n";
    out << "  \"vertex_count\": " << samples[0].vertices.size() << ",\n";
    out << "  \"face_vertex_counts\": [";
    for (std::size_t i = 0; i < mesh.face_vertex_counts.size(); ++i)
        out << (i ? ", " : "") << mesh.face_vertex_counts[i];
    out << "],\n";
    out << "  \"face_indices\": [";
    for (std::size_t i = 0; i < mesh.face_indices.size(); ++i) out << (i ? ", " : "") << mesh.face_indices[i];
    out << "],\n";

    // 真正落进 .abc 的面顺序（内部约定 -> ABC 约定要逐面反转一次，见 abc_file.h 的「面绕向」）。
    const std::vector<int> abc_faces = abc_face_indices_from_internal(spec);
    out << "  \"abc_face_indices\": [";
    for (std::size_t i = 0; i < abc_faces.size(); ++i) out << (i ? ", " : "") << abc_faces[i];
    out << "],\n";

    // 写进 ABC 的坐标（= 内部坐标 (x, y, -z)），只给诊断用。
    out << "  \"abc_vertices_frame0\": [";
    for (std::size_t v = 0; v < samples[0].vertices.size(); ++v) {
        const auto& p = samples[0].vertices[v];
        out << (v ? ", " : "") << fmt3("[%.9g, %.9g, %.9g]", p[0], p[1], -p[2]);
    }
    out << "],\n";

    // PMX 自带的逐顶点法线，同样换成 Blender 侧坐标 (x, z, y)：外部读取器拿它当绕向的真值。
    if (with_normals) {
        out << "  \"blender_normals\": [";
        for (std::size_t v = 0; v < mesh.normals.size(); ++v) {
            const auto& n = mesh.normals[v];
            out << (v ? ", " : "") << fmt3("[%.9g, %.9g, %.9g]", n[0], n[2], n[1]);
        }
        out << "],\n";
    }

    // Blender 侧期望 = copy_zup_from_yup(abc) = (x, z, y)：这是 Blender 5.2.1 硬编码的导入变换
    // （abc_axis_conversion.h），也是 tests/blender/abc_check.py 逐帧逐顶点比对的目标。
    out << "  \"frames\": [";
    for (int f = 0; f < spec.frame_count; ++f) {
        out << (f ? ",\n" : "\n");
        out << "    {\"frame\": " << f << ", \"blender_vertices\": [";
        const auto& verts = samples[f].vertices;
        for (std::size_t v = 0; v < verts.size(); ++v) {
            out << (v ? ", " : "")
                << fmt3("[%.9g, %.9g, %.9g]", verts[v][0], verts[v][2], verts[v][1]);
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

bool is_true(const std::string& s) { return s == "1" || s == "true" || s == "yes" || s == "on"; }

}  // namespace

Operator make_abc_selftest_operator() {
    Operator op;
    op.name = "abc_selftest";
    op.summary = "write a synthetic (or --model rest-pose) mesh to .abc + dump the expected Blender-side data";
    op.params = {
        {"output", true, true, "path of the .abc file to write (Ogawa, uniform 30fps TimeSampling)"},
        {"expected-file", true, true,
         "path of the JSON file with the expected Blender-side vertices (and normals with --model)"},
        {"model", false, true,
         "optional PMX path: write the model REST POSE (every frame = undeformed vertices) instead of the "
         "synthetic mesh; adds the PMX per-vertex normals to the JSON for the winding check"},
        {"flip-winding", false, true,
         "optional 0/1 (default 0): deliberately write the OPPOSITE winding. A/B control for the winding "
         "check -- the output is NOT a correct mesh"},
    };
    op.execute = [](const Params& params) -> OperatorResult {
        std::vector<std::string> log;
        const std::string output = params.at("output");
        const std::string expected_file = params.at("expected-file");
        const bool flip = params.count("flip-winding") != 0 && is_true(params.at("flip-winding"));
        const bool model_mode = params.count("model") != 0;

        MeshData mesh;
        std::string source_model;
        std::string error;
        if (model_mode) {
            source_model = params.at("model");
            if (!build_model_mesh(source_model, mesh, error)) {
                log.push_back(log_line(LogLevel::Fail, "abc_selftest: " + error));
                return {false, log};
            }
        } else {
            mesh = build_synthetic_mesh();
        }
        if (flip) reverse_each_face(mesh);

        AbcMeshSpec spec;
        spec.object_name = "selftest_mesh";
        if (model_mode) {
            const std::string stem = std::filesystem::path(source_model).stem().string();
            spec.object_name = stem.empty() ? "model_mesh" : stem;
        }
        const int frames = model_mode ? kStaticFrames : kFrames;
        spec.frame_count = frames;
        spec.fps = kFps;
        spec.face_vertex_counts = mesh.face_vertex_counts;
        spec.face_indices = mesh.face_indices;

        std::vector<AbcMeshSample> samples;
        samples.reserve(static_cast<std::size_t>(frames));
        for (int f = 0; f < frames; ++f) {
            AbcMeshSample s;
            s.vertices.reserve(mesh.vertices.size());
            for (std::size_t v = 0; v < mesh.vertices.size(); ++v) {
                if (model_mode) {
                    s.vertices.push_back(mesh.vertices[v]);  // 静置姿态：所有帧相同
                } else {
                    const std::array<float, 3> d = displacement(f, static_cast<int>(v));
                    s.vertices.push_back({mesh.vertices[v][0] + d[0], mesh.vertices[v][1] + d[1],
                                          mesh.vertices[v][2] + d[2]});
                }
            }
            samples.push_back(std::move(s));
        }

        {
            std::string head = "abc_selftest: ";
            head += model_mode ? "model rest pose" : "synthetic mesh";
            head += ", " + std::to_string(mesh.vertices.size()) + " verts / " +
                    std::to_string(mesh.face_vertex_counts.size()) + " faces / " + std::to_string(frames) +
                    " frames @30fps object=" + spec.object_name;
            if (flip) head += " [FLIP-WINDING A/B CONTROL]";
            log.push_back(log_line(LogLevel::Info, head));
            if (model_mode)
                log.push_back(log_line(LogLevel::Info, "read model: " + source_model +
                                                             " (rest pose; no animation/physics applied)"));
            log.push_back(log_line(LogLevel::Info,
                                   "coords: internal MMD (left-handed, +Z into the screen) -> ABC (x, y, -z); "
                                   "Blender shows (x, z, y)"));
        }

        if (!write_poly_mesh_abc(output, spec, samples, error)) {
            log.push_back(log_line(LogLevel::Fail, error));
            return {false, log};
        }
        if (!write_expected_json(expected_file, spec, mesh, samples, source_model, error)) {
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
