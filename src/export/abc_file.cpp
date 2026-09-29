// ABC 写出器实现（票 07）。真值来源与 API 配方：.scratch/cli-bake-pipeline/recon/abc-recon.md §2.2/§3.1。
//
// 参考实现只读：D:\Koracan\source\cpp\mikumikudream\.dsh\vendor\abc-recon\src\abc_write_min.cpp
// （最小可写通路径：Ogawa 后端 + root OPolyMesh + 均匀 TimeSampling + 逐帧 setPositions）。
#include "export/abc_file.h"

#include <cmath>
#include <cstdio>
#include <exception>
#include <vector>

#include <Alembic/Abc/All.h>
#include <Alembic/AbcCoreAbstract/TimeSampling.h>
#include <Alembic/AbcCoreOgawa/ReadWrite.h>
#include <Alembic/AbcGeom/All.h>

namespace mmdm {
namespace {

namespace Abc = Alembic::Abc;
namespace AbcA = Alembic::AbcCoreAbstract;
namespace AbcG = Alembic::AbcGeom;

// 内部（MMD 左手 Y-up）-> ABC。唯一的坐标变换，见头文件。
inline Abc::V3f mmd_to_abc(float x, float y, float z) { return Abc::V3f(x, y, -z); }

bool validate(const AbcMeshSpec& spec, const std::vector<AbcMeshSample>& samples, std::string& error) {
    if (spec.object_name.empty()) {
        error = "AbcMeshSpec::object_name is empty (the ABC object name must not be empty)";
        return false;
    }
    if (spec.frame_count <= 0) {
        error = "AbcMeshSpec::frame_count must be >= 1 (got " + std::to_string(spec.frame_count) + ")";
        return false;
    }
    if (!(spec.fps > 0.0) || !std::isfinite(spec.fps)) {
        error = "AbcMeshSpec::fps must be a positive finite number (got " + std::to_string(spec.fps) + ")";
        return false;
    }
    if (spec.face_vertex_counts.empty()) {
        error = "AbcMeshSpec has no faces (face_vertex_counts is empty): refusing to write an empty mesh";
        return false;
    }
    if (samples.size() != static_cast<size_t>(spec.frame_count)) {
        error = "sample count mismatch: AbcMeshSpec::frame_count = " + std::to_string(spec.frame_count) +
                " but only " + std::to_string(samples.size()) + " AbcMeshSample(s) were given";
        return false;
    }

    size_t index_sum = 0;
    for (size_t f = 0; f < spec.face_vertex_counts.size(); ++f) {
        const int n = spec.face_vertex_counts[f];
        if (n < 3) {
            error = "face " + std::to_string(f) + " has " + std::to_string(n) +
                    " vertices; Alembic faces need at least 3";
            return false;
        }
        index_sum += static_cast<size_t>(n);
    }
    if (index_sum != spec.face_indices.size()) {
        error = "face index count mismatch: sum(face_vertex_counts) = " + std::to_string(index_sum) +
                " but face_indices has " + std::to_string(spec.face_indices.size()) + " entries";
        return false;
    }

    const size_t vertex_count = samples[0].vertices.size();
    if (vertex_count == 0) {
        error = "frame 0 has no vertices: refusing to write an empty mesh";
        return false;
    }
    for (size_t f = 0; f < samples.size(); ++f) {
        if (samples[f].vertices.size() != vertex_count) {
            error = "topology mismatch: frame 0 has " + std::to_string(vertex_count) + " vertices but frame " +
                    std::to_string(f) + " has " + std::to_string(samples[f].vertices.size()) +
                    " (this writer only handles fixed topology)";
            return false;
        }
    }
    for (size_t i = 0; i < spec.face_indices.size(); ++i) {
        const int idx = spec.face_indices[i];
        if (idx < 0 || static_cast<size_t>(idx) >= vertex_count) {
            error = "face_indices[" + std::to_string(i) + "] = " + std::to_string(idx) +
                    " is out of range [0, " + std::to_string(vertex_count) + ")";
            return false;
        }
    }
    return true;
}

}  // namespace

std::vector<int> abc_face_indices_from_internal(const AbcMeshSpec& spec) {
    // **原样透传**（不做任何逐面反转）。理由见 abc_file.h 的「面绕向」一节：
    // 内部（MMD/PMX）的顶点顺序在 (x,y,z) 数值读法下右手定则朝外（那份第三方模型见证 原始字节实测 （比率数字按政策移除）
    // 与该面顶点法线同向）；写 ABC 时坐标要做 (x, y, -z)，那是个**镜像**，镜像把「朝外」翻成「朝内」，
    // 而 Alembic 的 faceIndices 约定正是「从外面看顺时针」（右手定则朝内）—— 同一串索引搬过去就已经对上。
    // t07a 曾在这里翻一次（对镜像重复计数），被真模型 A/B 抓出来：翻 => Blender 侧与资产法线同向只剩个零头；
    // 不翻 => 几乎全部同向（两边的面数与比率按政策移除，见 abc_file.h 的实测 A/B）。
    //
    // 保留这个函数是为了「写出器」与「期望 JSON 的 abc_face_indices」共用同一处口径，不让两处漂移。
    std::vector<int> out;
    out.reserve(spec.face_indices.size());
    size_t offset = 0;
    for (size_t f = 0; f < spec.face_vertex_counts.size(); ++f) {
        const int n = spec.face_vertex_counts[f];
        if (n <= 0) continue;  // 非法输入由 write_poly_mesh_abc 统一校验并报错
        for (int c = 0; c < n; ++c) out.push_back(spec.face_indices[offset + static_cast<size_t>(c)]);
        offset += static_cast<size_t>(n);
    }
    return out;
}

bool write_poly_mesh_abc(const std::string& path, const AbcMeshSpec& spec,
                         const std::vector<AbcMeshSample>& samples, std::string& error) {
    error.clear();
    if (path.empty()) {
        error = "output path is empty";
        return false;
    }
    if (!validate(spec, samples, error)) {
        error = "write_poly_mesh_abc(" + path + "): " + error;
        return false;
    }

    const size_t vertex_count = samples[0].vertices.size();
    const uint32_t frame_count = static_cast<uint32_t>(spec.frame_count);

    try {
        Abc::OArchive archive(Alembic::AbcCoreOgawa::WriteArchive(), path);

        // 均匀采样：第 i 个采样时间 = i / fps（票面 30fps 整数帧 -> 1/30）。
        // 用 TimeSampling(timePerCycle, startTime) 这个「一个 cycle 一个采样」的构造，
        // 绕开 recon §2.2 里 cyclic 采样的两个坑（参数顺序、采样时间必须落在一个 cycle 内）。
        const AbcA::TimeSampling ts(1.0 / spec.fps, 0.0);
        const uint32_t ts_index = archive.addTimeSampling(ts);

        Abc::OObject top = archive.getTop();
        AbcG::OPolyMesh mesh(top, spec.object_name);
        AbcG::OPolyMeshSchema& schema = mesh.getSchema();
        schema.setTimeSampling(ts_index);

        // 固定拓扑：faceIndices / faceCounts 每帧都写同样的内容（reader 侧因此走 for_topology_check 的缓存路径）。
        std::vector<Abc::int32_t> face_counts(spec.face_vertex_counts.begin(), spec.face_vertex_counts.end());

        // 面绕向见下面的 abc_face_indices_from_internal()：内部约定 -> ABC 约定要逐面反转一次。
        const std::vector<int> internal_order = abc_face_indices_from_internal(spec);
        std::vector<Abc::int32_t> face_indices(internal_order.begin(), internal_order.end());
        const Abc::Int32ArraySample face_counts_sample(&face_counts[0], face_counts.size());
        const Abc::Int32ArraySample face_indices_sample(&face_indices[0], face_indices.size());

        std::vector<Abc::V3f> positions(vertex_count);
        for (uint32_t f = 0; f < frame_count; ++f) {
            const AbcMeshSample& sample = samples[f];
            for (size_t v = 0; v < vertex_count; ++v) {
                positions[v] = mmd_to_abc(sample.vertices[v][0], sample.vertices[v][1], sample.vertices[v][2]);
            }
            AbcG::OPolyMeshSchema::Sample ps;
            ps.setPositions(Abc::P3fArraySample(&positions[0], positions.size()));
            ps.setFaceCounts(face_counts_sample);
            ps.setFaceIndices(face_indices_sample);
            schema.set(ps);
        }
    } catch (const std::exception& e) {
        std::remove(path.c_str());  // 不留半截归档
        error = "write_poly_mesh_abc(" + path + "): Alembic threw: " + e.what();
        return false;
    } catch (...) {
        std::remove(path.c_str());
        error = "write_poly_mesh_abc(" + path + "): Alembic threw an unknown exception";
        return false;
    }
    return true;
}

}  // namespace mmdm
