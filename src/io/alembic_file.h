#pragma once

#include <array>
#include <string>
#include <vector>

namespace mmdm {

struct AbcMeshSample {
    std::vector<std::array<float, 3>> vertices;
};

struct AbcMeshSpec {
    std::string object_name = "mesh";
    int frame_count = 0;
    double fps = 30.0;
    std::vector<int> face_vertex_counts;
    std::vector<int> face_indices;
};

bool write_poly_mesh_abc(const std::string &path, const AbcMeshSpec &spec, const std::vector<AbcMeshSample> &samples,
                         std::string &error);

}
