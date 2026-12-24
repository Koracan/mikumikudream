#pragma once

import mmdm.types;
import mmdm.math;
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
    //   The room behind each triangle: the distance from its middle along its own inward side to the first triangle of
    //   the same bone that faces back, zero where the face is a sheet with no such wall within the cap.
    std::vector<float> wall;
    std::uint32_t count = 0;

    bool empty() const { return count == 0; }
    std::size_t bytes() const { return 13 * a_x.size() * sizeof(float); }
};

constexpr std::size_t kLanesAtOnce = 8;

//   Where a point meets a triangle: the point of it nearest to that point, and whether that point stands on the face
//   rather than on one of its edges or corners. A face covers the point it is nearest to; an edge or a corner only
//   stands beside it, and being beside a surface says nothing about being behind it.
struct CrossingsNearestOnTriangle {
    Vec3 point;
    bool over_the_face = false;
};
CrossingsNearestOnTriangle nearest_on_triangle(const Vec3 &p, const Vec3 &a, const Vec3 &b, const Vec3 &c);

//   Up to eight points read against one surface in one descent. The components are laid apart so a box is judged
//   against the whole window in one vector, each point against its own best; slots a caller leaves past count are never
//   read and never answered, so a caller fills only what it uses.
struct CrossingsPoints {
    float x[kLanesAtOnce] = {};
    float y[kLanesAtOnce] = {};
    float z[kLanesAtOnce] = {};
    std::size_t count = 0;
};

//   What one point reads off one leaf: the distance to the nearest point of the leaf's nearest triangle, the side that
//   offset stands on, and that triangle's own side - the direction its surface faces, which is the way out of it. A leaf
//   whose lanes all stand farther than the point's own best still answers its nearest, and the caller keeps it only when
//   it beats that best.
struct CrossingsLeafNearest {
    float distance;
    float side;
    float nx;
    float ny;
    float nz;
    //   The row of the triangle that answered, which is the row whose room stands behind this point.
    std::uint32_t row;
};

//   The eight lanes of one leaf against a window of points, and the window's own box test: one pass over the lane
//   arrays and one compare serve every point whose bit stands in mask. The scalar twin is the same arithmetic written
//   one point at a time, for a machine without AVX2.
void read_leaf_lanes(const CrossingsTriangles &triangles, std::uint32_t start, std::uint32_t count,
                     const CrossingsPoints &points, std::uint8_t mask, CrossingsLeafNearest *out);
void read_leaf_lanes_scalar(const CrossingsTriangles &triangles, std::uint32_t start, std::uint32_t count,
                            const CrossingsPoints &points, std::uint8_t mask, CrossingsLeafNearest *out);

//   The points of the window whose own squared distance to this box is still below their own squared best, kept from
//   the mask handed in: a point leaves a subtree only because it can no longer improve itself.
std::uint8_t points_that_can_improve(float lo_x, float lo_y, float lo_z, float hi_x, float hi_y, float hi_z,
                                     const CrossingsPoints &points, const float *best_squared, std::uint8_t mask);
std::uint8_t points_that_can_improve_scalar(float lo_x, float lo_y, float lo_z, float hi_x, float hi_y, float hi_z,
                                            const CrossingsPoints &points, const float *best_squared,
                                            std::uint8_t mask);

bool leaf_lanes_accelerated();

}
