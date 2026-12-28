#include "io/alembic_file.h"

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <exception>
#include <string>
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

inline Abc::V3f mmd_to_abc(float x, float y, float z) { return Abc::V3f(x, y, -z); }

bool validate(const AbcMeshSpec &spec, const std::vector<AbcMeshSample> &samples, std::string &error) {
    const auto say = [&error](const char *head, long long value, const char *tail) {
        error = head;
        error.append(std::to_string(value));
        error.append(tail);
    };
    if (spec.object_name.empty()) {
        error = "AbcMeshSpec::object_name is empty (the ABC object name must not be empty)";
        return false;
    }
    if (spec.frame_count <= 0) {
        say("AbcMeshSpec::frame_count must be >= 1 (got ", spec.frame_count, ")");
        return false;
    }
    if (!(spec.fps > 0.0) || !std::isfinite(spec.fps)) {
        error = "AbcMeshSpec::fps must be a positive finite number";
        return false;
    }
    if (spec.face_vertex_counts.empty()) {
        error = "AbcMeshSpec has no faces (face_vertex_counts is empty): refusing to write an empty mesh";
        return false;
    }
    if (samples.size() != static_cast<std::size_t>(spec.frame_count)) {
        error = "sample count mismatch: AbcMeshSpec::frame_count = ";
        error.append(std::to_string(spec.frame_count));
        error.append(" but only ");
        error.append(std::to_string(samples.size()));
        error.append(" AbcMeshSample(s) were given");
        return false;
    }
    std::size_t index_sum = 0;
    for (std::size_t f = 0; f < spec.face_vertex_counts.size(); ++f) {
        const int n = spec.face_vertex_counts[f];
        if (n < 3) {
            error = "face ";
            error.append(std::to_string(f));
            error.append(" has ");
            error.append(std::to_string(n));
            error.append(" vertices; Alembic faces need at least 3");
            return false;
        }
        index_sum += static_cast<std::size_t>(n);
    }
    if (index_sum != spec.face_indices.size()) {
        error = "face index count mismatch: sum(face_vertex_counts) = ";
        error.append(std::to_string(index_sum));
        error.append(" but face_indices has ");
        error.append(std::to_string(spec.face_indices.size()));
        error.append(" entries");
        return false;
    }
    const std::size_t vertex_count = samples[0].vertices.size();
    if (vertex_count == 0) {
        error = "frame 0 has no vertices: refusing to write an empty mesh";
        return false;
    }
    for (std::size_t f = 0; f < samples.size(); ++f) {
        if (samples[f].vertices.size() != vertex_count) {
            error = "topology mismatch: frame 0 has ";
            error.append(std::to_string(vertex_count));
            error.append(" vertices but frame ");
            error.append(std::to_string(f));
            error.append(" has ");
            error.append(std::to_string(samples[f].vertices.size()));
            error.append(" (this writer only handles fixed topology)");
            return false;
        }
    }
    for (std::size_t i = 0; i < spec.face_indices.size(); ++i) {
        const int idx = spec.face_indices[i];
        if (idx < 0 || static_cast<std::size_t>(idx) >= vertex_count) {
            error = "face_indices[";
            error.append(std::to_string(i));
            error.append("] = ");
            error.append(std::to_string(idx));
            error.append(" is out of range [0, ");
            error.append(std::to_string(vertex_count));
            error.append(")");
            return false;
        }
    }
    return true;
}

}

bool write_poly_mesh_abc(const std::string &path, const AbcMeshSpec &spec, const std::vector<AbcMeshSample> &samples,
                         std::string &error) {
    error.clear();
    if (path.empty()) {
        error = "output path is empty";
        return false;
    }
    if (!validate(spec, samples, error)) {
        const std::string detail = error;
        error = "write_poly_mesh_abc(";
        error.append(path);
        error.append("): ");
        error.append(detail);
        return false;
    }
    const std::size_t vertex_count = samples[0].vertices.size();
    const std::uint32_t frame_count = static_cast<std::uint32_t>(spec.frame_count);
    try {
        Abc::OArchive archive(Alembic::AbcCoreOgawa::WriteArchive(), path);
        const AbcA::TimeSampling ts(1.0 / spec.fps, 0.0);
        const std::uint32_t ts_index = archive.addTimeSampling(ts);
        Abc::OObject top = archive.getTop();
        AbcG::OPolyMesh mesh(top, spec.object_name);
        AbcG::OPolyMeshSchema &schema = mesh.getSchema();
        schema.setTimeSampling(ts_index);
        std::vector<Abc::int32_t> face_counts(spec.face_vertex_counts.begin(), spec.face_vertex_counts.end());
        std::vector<Abc::int32_t> face_indices(spec.face_indices.begin(), spec.face_indices.end());
        const Abc::Int32ArraySample face_counts_sample(face_counts.data(), face_counts.size());
        const Abc::Int32ArraySample face_indices_sample(face_indices.data(), face_indices.size());
        std::vector<Abc::V3f> positions(vertex_count);
        for (std::uint32_t f = 0; f < frame_count; ++f) {
            const AbcMeshSample &sample = samples[f];
            for (std::size_t v = 0; v < vertex_count; ++v)
                positions[v] = mmd_to_abc(sample.vertices[v][0], sample.vertices[v][1], sample.vertices[v][2]);
            AbcG::OPolyMeshSchema::Sample ps;
            ps.setPositions(Abc::P3fArraySample(positions.data(), positions.size()));
            ps.setFaceCounts(face_counts_sample);
            ps.setFaceIndices(face_indices_sample);
            schema.set(ps);
        }
    } catch (const std::exception &e) {
        std::remove(path.c_str());
        error = "write_poly_mesh_abc(";
        error.append(path);
        error.append("): Alembic threw: ");
        error.append(e.what());
        return false;
    } catch (...) {
        std::remove(path.c_str());
        error = "write_poly_mesh_abc(";
        error.append(path);
        error.append("): Alembic threw an unknown exception");
        return false;
    }
    return true;
}

}
