import mmdm.types;
import mmdm.text;

#include "io/alembic_file.h"

#include <algorithm>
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

constexpr float kMetersPerMmdUnit = 0.08f;

inline Abc::V3f mmd_to_abc(float x, float y, float z) {
    return Abc::V3f(x * kMetersPerMmdUnit, y * kMetersPerMmdUnit, -z * kMetersPerMmdUnit);
}

bool validate_chunk(const AbcChunkSpec &chunk, std::size_t vertex_count, const std::vector<AbcChunkSpec> &chunks,
                    std::size_t chunk_index, std::string &error) {
    const auto say = [&error](const char *head, long long value, const char *tail) {
        error = head;
        error.append(std::to_string(value));
        error.append(tail);
    };
    if (chunk.material_index < 0) {
        say("AbcChunkSpec[", chunk_index, "].material_index must be >= 0");
        return false;
    }
    for (std::size_t other = 0; other < chunk_index; ++other) {
        if (chunks[other].material_index == chunk.material_index) {
            say("AbcChunkSpec[", chunk_index, "] repeats a material index another chunk already writes");
            return false;
        }
    }
    if (chunk.vertex_indices.empty()) {
        error = "AbcChunkSpec has no vertices";
        return false;
    }
    if (chunk.face_vertex_counts.empty()) {
        error = "AbcChunkSpec has no faces (face_vertex_counts is empty): refusing to write an empty mesh";
        return false;
    }
    if (chunk.texcoords.size() != chunk.vertex_indices.size()) {
        error = "AbcChunkSpec texcoord count does not match its vertex count";
        return false;
    }
    for (std::size_t v = 0; v < chunk.vertex_indices.size(); ++v) {
        const int index = chunk.vertex_indices[v];
        if (index < 0 || static_cast<std::size_t>(index) >= vertex_count) {
            error = "AbcChunkSpec vertex_indices[";
            error.append(std::to_string(v));
            error.append("] = ");
            error.append(std::to_string(index));
            error.append(" is out of range [0, ");
            error.append(std::to_string(vertex_count));
            error.append(")");
            return false;
        }
    }
    std::size_t index_sum = 0;
    for (std::size_t f = 0; f < chunk.face_vertex_counts.size(); ++f) {
        const int n = chunk.face_vertex_counts[f];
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
    if (index_sum != chunk.face_indices.size()) {
        error = "face index count mismatch: sum(face_vertex_counts) = ";
        error.append(std::to_string(index_sum));
        error.append(" but face_indices has ");
        error.append(std::to_string(chunk.face_indices.size()));
        error.append(" entries");
        return false;
    }
    for (std::size_t i = 0; i < chunk.face_indices.size(); ++i) {
        const int idx = chunk.face_indices[i];
        if (idx < 0 || static_cast<std::size_t>(idx) >= chunk.vertex_indices.size()) {
            error = "face_indices[";
            error.append(std::to_string(i));
            error.append("] = ");
            error.append(std::to_string(idx));
            error.append(" is out of range [0, ");
            error.append(std::to_string(chunk.vertex_indices.size()));
            error.append(")");
            return false;
        }
    }
    return true;
}

bool validate(const AbcMeshSpec &spec, const std::vector<AbcMeshSample> &samples, std::string &error) {
    if (spec.frame_count <= 0) {
        error = "AbcMeshSpec::frame_count must be >= 1 (got ";
        error.append(std::to_string(spec.frame_count));
        error.append(")");
        return false;
    }
    if (!(spec.fps > 0.0) || !std::isfinite(spec.fps)) {
        error = "AbcMeshSpec::fps must be a positive finite number";
        return false;
    }
    if (spec.chunks.empty()) {
        error = "AbcMeshSpec has no chunks: refusing to write an empty model";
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
    for (std::size_t c = 0; c < spec.chunks.size(); ++c) {
        if (!validate_chunk(spec.chunks[c], vertex_count, spec.chunks, c, error))
            return false;
    }
    return true;
}

}

std::string abc_xform_name(int material_index) {
    return TextBuilder().literal("xform_0_material_").integer(material_index).take();
}

std::string abc_mesh_name(int material_index) {
    return TextBuilder().literal("mesh_0_material_").integer(material_index).take();
}

std::string abc_faceset_name(int material_index) {
    return TextBuilder().literal("Material_").integer(material_index).take();
}

std::string abc_material_name(int material_index) {
    return TextBuilder().literal("material_0_").integer(material_index).take();
}

std::string abc_mtl_text(const std::vector<AbcMaterialSpec> &materials) {
    TextBuilder out;
    out.literal("# mode 0\n");
    for (const AbcMaterialSpec &material : materials) {
        out.literal("newmtl ").literal(abc_material_name(material.material_index)).literal("\n");
        out.literal("Ka ");
        for (int i = 0; i < 3; ++i) {
            if (i != 0)
                out.literal(" ");
            out.number(static_cast<double>(material.ambient[static_cast<std::size_t>(i)]));
        }
        out.literal("\n");
        float diffuse[3];
        float specular[3];
        for (int i = 0; i < 3; ++i) {
            diffuse[i] = material.diffuse[static_cast<std::size_t>(i)];
            specular[i] = material.specular[static_cast<std::size_t>(i)];
        }
        if (diffuse[0] < 0.0f || diffuse[1] < 0.0f || diffuse[2] < 0.0f) {
            diffuse[0] = 1.0f;
            diffuse[1] = 1.0f;
            diffuse[2] = 1.0f;
        }
        if (specular[0] < 0.0f || specular[1] < 0.0f || specular[2] < 0.0f) {
            specular[0] = 0.0f;
            specular[1] = 0.0f;
            specular[2] = 0.0f;
        }
        out.literal("Kd ");
        for (int i = 0; i < 3; ++i) {
            if (i != 0)
                out.literal(" ");
            out.number(static_cast<double>(diffuse[i]));
        }
        out.literal("\n");
        out.literal("Ks ");
        for (int i = 0; i < 3; ++i) {
            if (i != 0)
                out.literal(" ");
            out.number(static_cast<double>(specular[i]));
        }
        out.literal("\n");
        if (material.alpha < 1.0f) {
            out.literal("d ").number(static_cast<double>(material.alpha)).literal("\n");
        }
        out.literal("Ns ").number(static_cast<double>(material.specular_power)).literal("\n");
        out.literal("lum 1\n");
        if (!material.texture.empty()) {
            out.literal("map_Kd ").literal(material.texture).literal("\n");
            if (material.alpha < 1.0f) {
                out.literal("map_d ").literal(material.texture).literal("\n");
            }
        }
    }
    return out.take();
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
    const std::uint32_t frame_count = static_cast<std::uint32_t>(spec.frame_count);
    try {
        Abc::OArchive archive(Alembic::AbcCoreOgawa::WriteArchive(), path);
        const AbcA::TimeSampling ts(1.0 / spec.fps, 0.0);
        const std::uint32_t ts_index = archive.addTimeSampling(ts);
        Abc::OObject top = archive.getTop();
        std::vector<Abc::V3f> positions;
        for (const AbcChunkSpec &chunk : spec.chunks) {
            AbcG::OXform xform(top, abc_xform_name(chunk.material_index));
            AbcG::OPolyMesh mesh(xform, abc_mesh_name(chunk.material_index));
            AbcG::OPolyMeshSchema &schema = mesh.getSchema();
            schema.setTimeSampling(ts_index);
            std::vector<Abc::int32_t> face_counts(chunk.face_vertex_counts.begin(), chunk.face_vertex_counts.end());
            std::vector<Abc::int32_t> face_indices(chunk.face_indices.begin(), chunk.face_indices.end());
            const Abc::Int32ArraySample face_counts_sample(face_counts.data(), face_counts.size());
            const Abc::Int32ArraySample face_indices_sample(face_indices.data(), face_indices.size());
            std::vector<Abc::V2f> uv_values;
            uv_values.reserve(chunk.face_indices.size());
            for (int local_index : chunk.face_indices) {
                const std::array<float, 2> &uv = chunk.texcoords[static_cast<std::size_t>(local_index)];
                uv_values.emplace_back(uv[0], 1.0f - uv[1]);
            }
            const AbcG::OV2fGeomParam::Sample uv_sample(Abc::V2fArraySample(uv_values.data(), uv_values.size()),
                                                        AbcG::kFacevaryingScope);
            AbcG::OFaceSet &face_set = schema.createFaceSet(abc_faceset_name(chunk.material_index));
            std::vector<Abc::int32_t> all_faces(face_counts.size());
            for (std::size_t f = 0; f < all_faces.size(); ++f)
                all_faces[f] = static_cast<Abc::int32_t>(f);
            AbcG::OFaceSetSchema::Sample face_set_sample;
            face_set_sample.setFaces(Abc::Int32ArraySample(all_faces.data(), all_faces.size()));
            face_set.getSchema().set(face_set_sample);
            positions.resize(chunk.vertex_indices.size());
            for (std::uint32_t f = 0; f < frame_count; ++f) {
                const AbcMeshSample &sample = samples[f];
                for (std::size_t v = 0; v < chunk.vertex_indices.size(); ++v) {
                    const std::array<float, 3> &position =
                        sample.vertices[static_cast<std::size_t>(chunk.vertex_indices[v])];
                    positions[v] = mmd_to_abc(position[0], position[1], position[2]);
                }
                AbcG::OPolyMeshSchema::Sample ps;
                ps.setPositions(Abc::P3fArraySample(positions.data(), positions.size()));
                ps.setFaceCounts(face_counts_sample);
                ps.setFaceIndices(face_indices_sample);
                ps.setUVs(uv_sample);
                schema.set(ps);
            }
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
