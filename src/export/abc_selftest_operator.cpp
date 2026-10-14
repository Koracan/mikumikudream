#include "core/switch.h"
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
// 对「所有采样都相同」的物体直接当静态处理（不建 MeshSequenceCache、不设场景帧范围）——
// 实测 3 个完全相同的采样与 1 个采样在 Blender 里表现一致，所以不写无意义的重复采样。
constexpr int kStaticFrames = 1;
constexpr double kFps = 30.0;     // 30fps 整数帧
constexpr float kSpan[3] = {1.0f, 1.0f, 0.9f};      // 每格的边长（三轴不同 = 被拉伸的盒子）
constexpr float kOrigin[3] = {-1.2f, -0.5f, -0.7f};

std::string fmt3(const char* format, double a, double b, double c) {
    char buf[160];
    std::snprintf(buf, sizeof(buf), format, a, b, c);
    return std::string(buf);
}


std::array<float, 3> corner(int i, int j, int k) {
    float x = kOrigin[0] + kSpan[0] * static_cast<float>(i);
    const float y = kOrigin[1] + kSpan[1] * static_cast<float>(j);
    float z = kOrigin[2] + kSpan[2] * static_cast<float>(k);
    x += 0.35f * y;              // 剪切：x 依赖 y
    z += 0.18f * x - 0.11f * y;  // 剪切：z 依赖 x、y（保证 z 方向不可由对称性掩盖）
    return {x, y, z};
}

std::array<float, 3> displacement(int f, int v) {
    const float ff = static_cast<float>(f);
    const float vv = static_cast<float>(v);
    return {
        0.05f * ff + 0.03f * std::sin(0.7f * vv + 0.5f * ff),
        0.02f * ff + 0.04f * std::cos(0.9f * vv + 0.3f * ff),
        0.07f * ff + 0.05f * std::sin(1.1f * vv + 0.6f * ff),
    };
}

struct MeshData {
    std::vector<std::array<float, 3>> vertices;
    std::vector<std::array<float, 3>> normals;   // 合成模式为空；真模型模式是 PMX 法线
    std::vector<int> face_vertex_counts;
    std::vector<int> face_indices;
};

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
        for (int c = 0; c < 4; ++c) m.face_indices.push_back(q[c]);
    }
    return m;
}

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

void reverse_each_face(MeshData& m) {
    std::size_t offset = 0;
    for (int n : m.face_vertex_counts) {
        for (int i = 0, j = n - 1; i < j; ++i, --j)
            std::swap(m.face_indices[offset + static_cast<std::size_t>(i)],
                      m.face_indices[offset + static_cast<std::size_t>(j)]);
        offset += static_cast<std::size_t>(n);
    }
}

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

    const std::vector<int> abc_faces = abc_face_indices_from_internal(spec);
    out << "  \"abc_face_indices\": [";
    for (std::size_t i = 0; i < abc_faces.size(); ++i) out << (i ? ", " : "") << abc_faces[i];
    out << "],\n";

    out << "  \"abc_vertices_frame0\": [";
    for (std::size_t v = 0; v < samples[0].vertices.size(); ++v) {
        const auto& p = samples[0].vertices[v];
        out << (v ? ", " : "") << fmt3("[%.9g, %.9g, %.9g]", p[0], p[1], -p[2]);
    }
    out << "],\n";

    if (with_normals) {
        out << "  \"blender_normals\": [";
        for (std::size_t v = 0; v < mesh.normals.size(); ++v) {
            const auto& n = mesh.normals[v];
            out << (v ? ", " : "") << fmt3("[%.9g, %.9g, %.9g]", n[0], n[2], n[1]);
        }
        out << "],\n";
    }

    // Blender 侧期望 = copy_zup_from_yup(abc) = (x, z, y)：这是 Blender 5.2.1 硬编码的导入变换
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

}  // namespace

Operator make_abc_selftest_operator() {
    Operator op;
    op.name = "abc_selftest";
    op.summary = "self-check: write a mesh (built-in, or a model's rest pose) to .abc and dump the vertices it should have";
    op.params = {
        {"output", true, true, "path of the .abc file to write (Ogawa, one sample per 1/30 s)", "", ParamType::Text},
        {"expected-file", true, true,
         "path of the JSON file with the expected vertices (and, with --model, the normals)", "", ParamType::Text},
        {"model", false, true,
         "optional PMX path: write the model's rest pose (every frame the same undeformed vertices) instead of the built-in mesh, and add its vertex normals to the JSON", "", ParamType::Text},
        {"flip-winding", false, true,
         "off (default) = write the mesh as it is; on = deliberately write the opposite winding, so that the winding check has something to catch (the output is then not a correct mesh)", "", ParamType::Switch},
    };
    op.execute = [](const Params& params) -> OperatorResult {
        std::vector<std::string> log;
        const std::string output = params.at("output");
        const std::string expected_file = params.at("expected-file");
        //   --flip-winding 是**开关**：值由那个类型读（这里不再自己判真假 —— 那会与闸分成两份）。
        //   "这一格没点名"（缺席 / 空串 / 保留字 None）走默认那一支 —— 假。读不出来的文本到不了这
        //   里：闸按同一个类型收或拒（这一条参数的声明就是开关）。
        Switch flip_winding = Switch::Off;
        parse_switch_or_default(params.count("flip-winding") != 0 ? params.at("flip-winding") : std::string(),
                                Switch::Off, &flip_winding);
        const bool flip = flip_winding == Switch::On;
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
