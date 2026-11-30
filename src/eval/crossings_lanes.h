#pragma once

#include <cstddef>
#include <cstdint>
#include <vector>

namespace mmdm {

//   One bone's triangles, one array per corner component in the order the bone's tree keeps them. A leaf reads eight
//   triangles in one register, so every array carries eight trailing slots: the last leaf's load then reads nothing
//   outside the memory these arrays own.
struct CrossingsTriangles {
    std::vector<float> a_x, a_y, a_z;
    std::vector<float> b_x, b_y, b_z;
    std::vector<float> c_x, c_y, c_z;
    std::vector<float> n_x, n_y, n_z;
    std::uint32_t count = 0;

    bool empty() const { return count == 0; }
    std::size_t bytes() const { return 12 * a_x.size() * sizeof(float); }
};

//   What eight lanes of one leaf read against one point: the distance from the point to each triangle's plane, the
//   distance to its nearest point, and the side the offset to that nearest point stands on.
struct CrossingsLeafReading {
    float plane[8];
    float distance[8];
    float signed_distance[8];
};

//   The eight lanes of a leaf and the scalar lane are the same arithmetic written two ways, so a caller may compare them
//   lane for lane: eight triangles at a time on a machine that has AVX2, one at a time otherwise.
void read_leaf_lanes(const CrossingsTriangles &triangles, std::uint32_t start, std::uint32_t count, float px, float py,
                     float pz, CrossingsLeafReading *out);
void read_leaf_lanes_scalar(const CrossingsTriangles &triangles, std::uint32_t start, std::uint32_t count, float px,
                            float py, float pz, CrossingsLeafReading *out);
bool leaf_lanes_accelerated();

}
