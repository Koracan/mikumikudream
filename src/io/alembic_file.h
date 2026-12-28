#pragma once

#include <array>
#include <string>
#include <vector>

namespace mmdm {

struct AbcChunkSpec {
    int material_index = 0;
    //   Local vertex -> model vertex index.
    std::vector<int> vertex_indices;
    std::vector<int> face_vertex_counts;
    std::vector<int> face_indices;
    //   Texture coordinates per local vertex in MMD orientation; the writer flips V for Blender.
    std::vector<std::array<float, 2>> texcoords;
};

struct AbcMeshSpec {
    int frame_count = 0;
    double fps = 30.0;
    std::vector<AbcChunkSpec> chunks;
};

struct AbcMeshSample {
    std::vector<std::array<float, 3>> vertices;
};

struct AbcMaterialSpec {
    int material_index = 0;
    std::array<float, 3> ambient{};
    std::array<float, 3> diffuse{};
    float alpha = 1.0f;
    std::array<float, 3> specular{};
    float specular_power = 0.0f;
    std::string texture;
};

std::string abc_xform_name(int material_index);
std::string abc_mesh_name(int material_index);
std::string abc_faceset_name(int material_index);
std::string abc_material_name(int material_index);

std::string abc_mtl_text(const std::vector<AbcMaterialSpec> &materials);

bool write_poly_mesh_abc(const std::string &path, const AbcMeshSpec &spec, const std::vector<AbcMeshSample> &samples,
                         std::string &error);

}
