module;

#include <algorithm>
#include <bit>
#include <cmath>
#include <limits>
#include <immintrin.h>
#include <intrin.h>
#include <cstddef>
#include <cstdint>
#include <vector>

module mmdm.crossings;

import mmdm.types;
import mmdm.math;

#if defined(_M_X64) || defined(__x86_64__)
#define MMDM_CROSSINGS_LANES_INTEL 1
#if defined(_MSC_VER)
#endif
#else
#define MMDM_CROSSINGS_LANES_INTEL 0
#endif

namespace mmdm {

CrossingsNearestOnTriangle nearest_on_triangle(const Vec3 &p, const Vec3 &a, const Vec3 &b, const Vec3 &c) {
    const Vec3 ab = b - a, ac = c - a, ap = p - a;
    const float d1 = dot(ab, ap), d2 = dot(ac, ap);
    if (d1 <= 0.0f && d2 <= 0.0f)
        return CrossingsNearestOnTriangle{a, false};
    const Vec3 bp = p - b;
    const float d3 = dot(ab, bp), d4 = dot(ac, bp);
    if (d3 >= 0.0f && d4 <= d3)
        return CrossingsNearestOnTriangle{b, false};
    const float vc = d1 * d4 - d3 * d2;
    if (vc <= 0.0f && d1 >= 0.0f && d3 <= 0.0f)
        return CrossingsNearestOnTriangle{a + ab * (d1 / (d1 - d3)), false};
    const Vec3 cp = p - c;
    const float d5 = dot(ab, cp), d6 = dot(ac, cp);
    if (d6 >= 0.0f && d5 <= d6)
        return CrossingsNearestOnTriangle{c, false};
    const float vb = d5 * d2 - d1 * d6;
    if (vb <= 0.0f && d2 >= 0.0f && d6 <= 0.0f)
        return CrossingsNearestOnTriangle{a + ac * (d2 / (d2 - d6)), false};
    const float va = d3 * d6 - d5 * d4;
    if (va <= 0.0f && (d4 - d3) >= 0.0f && (d5 - d6) >= 0.0f) {
        const float w = (d4 - d3) / ((d4 - d3) + (d5 - d6));
        return CrossingsNearestOnTriangle{b + (c - b) * w, false};
    }
    const float denominator = 1.0f / (va + vb + vc);
    const float v = vb * denominator, w = vc * denominator;
    return CrossingsNearestOnTriangle{a + ab * v + ac * w, true};
}

#if MMDM_CROSSINGS_LANES_INTEL

namespace {

bool cpu_has_avx2() {
#if defined(_MSC_VER)
    int registers[4] = {0, 0, 0, 0};
    __cpuid(registers, 0);
    if (registers[0] < 7)
        return false;
    __cpuidex(registers, 7, 0);
    return (registers[1] & (1 << 5)) != 0;
#else
    return __builtin_cpu_supports("avx2");
#endif
}

#if defined(__clang__) || defined(__GNUC__)
#define MMDM_CROSSINGS_LANES_KERNEL __attribute__((target("avx2")))
#else
#define MMDM_CROSSINGS_LANES_KERNEL
#endif

//   The order of every sum below is the scalar lane's order, and the build turns contraction off: the two paths hand
//   back the same bits or one of them is wrong.
MMDM_CROSSINGS_LANES_KERNEL inline __m256 dot3(__m256 x0, __m256 y0, __m256 x1, __m256 y1, __m256 x2, __m256 y2) {
    return _mm256_add_ps(_mm256_add_ps(_mm256_mul_ps(x0, y0), _mm256_mul_ps(x1, y1)), _mm256_mul_ps(x2, y2));
}

MMDM_CROSSINGS_LANES_KERNEL void read_leaf_lanes_avx2(const CrossingsTriangles &triangles, std::uint32_t start,
                                                      std::uint32_t count, const CrossingsPoints &points,
                                                      std::uint8_t mask, CrossingsLeafNearest *out) {
    const __m256 ax = _mm256_loadu_ps(triangles.a_x.data() + start);
    const __m256 ay = _mm256_loadu_ps(triangles.a_y.data() + start);
    const __m256 az = _mm256_loadu_ps(triangles.a_z.data() + start);
    const __m256 bx = _mm256_loadu_ps(triangles.b_x.data() + start);
    const __m256 by = _mm256_loadu_ps(triangles.b_y.data() + start);
    const __m256 bz = _mm256_loadu_ps(triangles.b_z.data() + start);
    const __m256 cx = _mm256_loadu_ps(triangles.c_x.data() + start);
    const __m256 cy = _mm256_loadu_ps(triangles.c_y.data() + start);
    const __m256 cz = _mm256_loadu_ps(triangles.c_z.data() + start);
    const __m256 nx = _mm256_loadu_ps(triangles.n_x.data() + start);
    const __m256 ny = _mm256_loadu_ps(triangles.n_y.data() + start);
    const __m256 nz = _mm256_loadu_ps(triangles.n_z.data() + start);
    const __m256 zero = _mm256_setzero_ps();
    const __m256 one = _mm256_set1_ps(1.0f);
    //   The lanes past this leaf's count are the lane arrays' own zero padding, not triangles, and a lane whose
    //   arithmetic came out NaN is no nearest point either: both are held out of the smallest by standing at infinity.
    const __m256 far_away = _mm256_set1_ps(std::numeric_limits<float>::infinity());
    const __m256 within_count = _mm256_cmp_ps(_mm256_setr_ps(0.0f, 1.0f, 2.0f, 3.0f, 4.0f, 5.0f, 6.0f, 7.0f),
                                              _mm256_set1_ps(static_cast<float>(count)), _CMP_LT_OQ);

    const __m256 abx = _mm256_sub_ps(bx, ax), aby = _mm256_sub_ps(by, ay), abz = _mm256_sub_ps(bz, az);
    const __m256 acx = _mm256_sub_ps(cx, ax), acy = _mm256_sub_ps(cy, ay), acz = _mm256_sub_ps(cz, az);
    const __m256 bcx = _mm256_sub_ps(cx, bx), bcy = _mm256_sub_ps(cy, by), bcz = _mm256_sub_ps(cz, bz);

    for (std::uint8_t left = mask; left != 0; left &= static_cast<std::uint8_t>(left - 1)) {
        const std::size_t at = std::countr_zero(static_cast<unsigned>(left)) % kLanesAtOnce;
        const __m256 p_x = _mm256_set1_ps(points.x[at]);
        const __m256 p_y = _mm256_set1_ps(points.y[at]);
        const __m256 p_z = _mm256_set1_ps(points.z[at]);

        const __m256 apx = _mm256_sub_ps(p_x, ax), apy = _mm256_sub_ps(p_y, ay), apz = _mm256_sub_ps(p_z, az);
        const __m256 bpx = _mm256_sub_ps(p_x, bx), bpy = _mm256_sub_ps(p_y, by), bpz = _mm256_sub_ps(p_z, bz);
        const __m256 cpx = _mm256_sub_ps(p_x, cx), cpy = _mm256_sub_ps(p_y, cy), cpz = _mm256_sub_ps(p_z, cz);
        const __m256 d1 = dot3(abx, apx, aby, apy, abz, apz);
        const __m256 d2 = dot3(acx, apx, acy, apy, acz, apz);
        const __m256 d3 = dot3(abx, bpx, aby, bpy, abz, bpz);
        const __m256 d4 = dot3(acx, bpx, acy, bpy, acz, bpz);
        const __m256 d5 = dot3(abx, cpx, aby, cpy, abz, cpz);
        const __m256 d6 = dot3(acx, cpx, acy, cpy, acz, cpz);
        const __m256 vc = _mm256_sub_ps(_mm256_mul_ps(d1, d4), _mm256_mul_ps(d3, d2));
        const __m256 vb = _mm256_sub_ps(_mm256_mul_ps(d5, d2), _mm256_mul_ps(d1, d6));
        const __m256 va = _mm256_sub_ps(_mm256_mul_ps(d3, d6), _mm256_mul_ps(d5, d4));

        const __m256 at_a = _mm256_and_ps(_mm256_cmp_ps(d1, zero, _CMP_LE_OQ), _mm256_cmp_ps(d2, zero, _CMP_LE_OQ));
        const __m256 at_b = _mm256_and_ps(_mm256_cmp_ps(d3, zero, _CMP_GE_OQ), _mm256_cmp_ps(d4, d3, _CMP_LE_OQ));
        const __m256 on_ab =
            _mm256_and_ps(_mm256_and_ps(_mm256_cmp_ps(vc, zero, _CMP_LE_OQ), _mm256_cmp_ps(d1, zero, _CMP_GE_OQ)),
                          _mm256_cmp_ps(d3, zero, _CMP_LE_OQ));
        const __m256 at_c = _mm256_and_ps(_mm256_cmp_ps(d6, zero, _CMP_GE_OQ), _mm256_cmp_ps(d5, d6, _CMP_LE_OQ));
        const __m256 on_ac =
            _mm256_and_ps(_mm256_and_ps(_mm256_cmp_ps(vb, zero, _CMP_LE_OQ), _mm256_cmp_ps(d2, zero, _CMP_GE_OQ)),
                          _mm256_cmp_ps(d6, zero, _CMP_LE_OQ));
        const __m256 d43 = _mm256_sub_ps(d4, d3), d56 = _mm256_sub_ps(d5, d6);
        const __m256 on_bc =
            _mm256_and_ps(_mm256_and_ps(_mm256_cmp_ps(va, zero, _CMP_LE_OQ), _mm256_cmp_ps(d43, zero, _CMP_GE_OQ)),
                          _mm256_cmp_ps(d56, zero, _CMP_GE_OQ));

        const __m256 t_ab = _mm256_div_ps(d1, _mm256_sub_ps(d1, d3));
        const __m256 t_ac = _mm256_div_ps(d2, _mm256_sub_ps(d2, d6));
        const __m256 t_bc = _mm256_div_ps(d43, _mm256_add_ps(d43, d56));
        const __m256 den = _mm256_div_ps(one, _mm256_add_ps(_mm256_add_ps(va, vb), vc));
        const __m256 v = _mm256_mul_ps(vb, den), w = _mm256_mul_ps(vc, den);

        __m256 rx = _mm256_add_ps(_mm256_add_ps(ax, _mm256_mul_ps(abx, v)), _mm256_mul_ps(acx, w));
        __m256 ry = _mm256_add_ps(_mm256_add_ps(ay, _mm256_mul_ps(aby, v)), _mm256_mul_ps(acy, w));
        __m256 rz = _mm256_add_ps(_mm256_add_ps(az, _mm256_mul_ps(abz, v)), _mm256_mul_ps(acz, w));
        rx = _mm256_blendv_ps(rx, _mm256_add_ps(bx, _mm256_mul_ps(bcx, t_bc)), on_bc);
        ry = _mm256_blendv_ps(ry, _mm256_add_ps(by, _mm256_mul_ps(bcy, t_bc)), on_bc);
        rz = _mm256_blendv_ps(rz, _mm256_add_ps(bz, _mm256_mul_ps(bcz, t_bc)), on_bc);
        rx = _mm256_blendv_ps(rx, _mm256_add_ps(ax, _mm256_mul_ps(acx, t_ac)), on_ac);
        ry = _mm256_blendv_ps(ry, _mm256_add_ps(ay, _mm256_mul_ps(acy, t_ac)), on_ac);
        rz = _mm256_blendv_ps(rz, _mm256_add_ps(az, _mm256_mul_ps(acz, t_ac)), on_ac);
        rx = _mm256_blendv_ps(rx, cx, at_c);
        ry = _mm256_blendv_ps(ry, cy, at_c);
        rz = _mm256_blendv_ps(rz, cz, at_c);
        rx = _mm256_blendv_ps(rx, _mm256_add_ps(ax, _mm256_mul_ps(abx, t_ab)), on_ab);
        ry = _mm256_blendv_ps(ry, _mm256_add_ps(ay, _mm256_mul_ps(aby, t_ab)), on_ab);
        rz = _mm256_blendv_ps(rz, _mm256_add_ps(az, _mm256_mul_ps(abz, t_ab)), on_ab);
        rx = _mm256_blendv_ps(rx, bx, at_b);
        ry = _mm256_blendv_ps(ry, by, at_b);
        rz = _mm256_blendv_ps(rz, bz, at_b);
        rx = _mm256_blendv_ps(rx, ax, at_a);
        ry = _mm256_blendv_ps(ry, ay, at_a);
        rz = _mm256_blendv_ps(rz, az, at_a);

        const __m256 ox = _mm256_sub_ps(p_x, rx), oy = _mm256_sub_ps(p_y, ry), oz = _mm256_sub_ps(p_z, rz);
        const __m256 squared = dot3(ox, ox, oy, oy, oz, oz);
        const __m256 side = dot3(ox, nx, oy, ny, oz, nz);
        const __m256 ordered = _mm256_cmp_ps(squared, squared, _CMP_ORD_Q);
        const __m256 usable = _mm256_blendv_ps(far_away, _mm256_sqrt_ps(squared), _mm256_and_ps(ordered, within_count));
        __m128 least = _mm_min_ps(_mm256_castps256_ps128(usable), _mm256_extractf128_ps(usable, 1));
        least = _mm_min_ps(least, _mm_movehl_ps(least, least));
        least = _mm_min_ps(least, _mm_shuffle_ps(least, least, 0x55));
        const float smallest = _mm_cvtss_f32(least);
        const __m256 same = _mm256_cmp_ps(usable, _mm256_set1_ps(smallest), _CMP_EQ_OQ);
        //   The lane that wins is the lowest of the lanes at the smallest, which is the lane a scan over the eight would
        //   keep; the side and the normal are that lane's own.
        const int first = std::countr_zero(static_cast<unsigned>(_mm256_movemask_ps(same)));
        const __m256i lane = _mm256_set1_epi32(first);
        const __m256 picked = _mm256_permutevar8x32_ps(side, lane);
        out[at].distance = smallest;
        out[at].side = _mm_cvtss_f32(_mm256_castps256_ps128(picked));
        out[at].row = start + static_cast<std::uint32_t>(first);
        out[at].nx = _mm_cvtss_f32(_mm256_castps256_ps128(_mm256_permutevar8x32_ps(nx, lane)));
        out[at].ny = _mm_cvtss_f32(_mm256_castps256_ps128(_mm256_permutevar8x32_ps(ny, lane)));
        out[at].nz = _mm_cvtss_f32(_mm256_castps256_ps128(_mm256_permutevar8x32_ps(nz, lane)));
    }
}

MMDM_CROSSINGS_LANES_KERNEL std::uint8_t points_that_can_improve_avx2(float lo_x, float lo_y, float lo_z, float hi_x,
                                                                      float hi_y, float hi_z,
                                                                      const CrossingsPoints &points,
                                                                      const float *best_squared, std::uint8_t mask) {
    const __m256 px = _mm256_loadu_ps(points.x);
    const __m256 py = _mm256_loadu_ps(points.y);
    const __m256 pz = _mm256_loadu_ps(points.z);
    const __m256 zero = _mm256_setzero_ps();
    const __m256 low_x = _mm256_set1_ps(lo_x), low_y = _mm256_set1_ps(lo_y), low_z = _mm256_set1_ps(lo_z);
    const __m256 high_x = _mm256_set1_ps(hi_x), high_y = _mm256_set1_ps(hi_y), high_z = _mm256_set1_ps(hi_z);
    const __m256 dx = _mm256_max_ps(_mm256_max_ps(_mm256_sub_ps(low_x, px), _mm256_sub_ps(px, high_x)), zero);
    const __m256 dy = _mm256_max_ps(_mm256_max_ps(_mm256_sub_ps(low_y, py), _mm256_sub_ps(py, high_y)), zero);
    const __m256 dz = _mm256_max_ps(_mm256_max_ps(_mm256_sub_ps(low_z, pz), _mm256_sub_ps(pz, high_z)), zero);
    const __m256 squared =
        _mm256_add_ps(_mm256_add_ps(_mm256_mul_ps(dx, dx), _mm256_mul_ps(dy, dy)), _mm256_mul_ps(dz, dz));
    const __m256 best = _mm256_loadu_ps(best_squared);
    const __m256 keep = _mm256_cmp_ps(squared, best, _CMP_NGE_UQ);
    return static_cast<std::uint8_t>(_mm256_movemask_ps(keep)) & mask;
}

}

#endif

void read_leaf_lanes_scalar(const CrossingsTriangles &triangles, std::uint32_t start, std::uint32_t count,
                            const CrossingsPoints &points, std::uint8_t mask, CrossingsLeafNearest *out) {
    for (std::size_t at = 0; at < kLanesAtOnce; at++) {
        if ((mask & (1u << at)) == 0)
            continue;
        const Vec3 p = vec3(points.x[at], points.y[at], points.z[at]);
        float least = std::numeric_limits<float>::infinity();
        float side = 0.0f;
        std::uint32_t chosen = 0;
        Vec3 facing{0.0f, 0.0f, 0.0f};
        for (std::uint32_t lane = 0; lane < count; lane++) {
            const std::size_t row = static_cast<std::size_t>(start) + lane;
            const Vec3 a = vec3(triangles.a_x[row], triangles.a_y[row], triangles.a_z[row]);
            const Vec3 b = vec3(triangles.b_x[row], triangles.b_y[row], triangles.b_z[row]);
            const Vec3 c = vec3(triangles.c_x[row], triangles.c_y[row], triangles.c_z[row]);
            const Vec3 normal = vec3(triangles.n_x[row], triangles.n_y[row], triangles.n_z[row]);
            const CrossingsNearestOnTriangle nearest = nearest_on_triangle(p, a, b, c);
            const Vec3 offset = p - nearest.point;
            const float distance = length(offset);
            if (distance < least) {
                least = distance;
                side = dot(offset, normal);
                facing = normal;
                chosen = static_cast<std::uint32_t>(row);
            }
        }
        out[at].distance = least;
        out[at].side = side;
        out[at].row = chosen;
        out[at].nx = facing.x;
        out[at].ny = facing.y;
        out[at].nz = facing.z;
    }
}

std::uint8_t points_that_can_improve_scalar(float lo_x, float lo_y, float lo_z, float hi_x, float hi_y, float hi_z,
                                            const CrossingsPoints &points, const float *best_squared,
                                            std::uint8_t mask) {
    std::uint8_t keep = 0;
    for (std::size_t at = 0; at < kLanesAtOnce; at++) {
        if ((mask & (1u << at)) == 0)
            continue;
        const float dx = std::max(std::max(lo_x - points.x[at], points.x[at] - hi_x), 0.0f);
        const float dy = std::max(std::max(lo_y - points.y[at], points.y[at] - hi_y), 0.0f);
        const float dz = std::max(std::max(lo_z - points.z[at], points.z[at] - hi_z), 0.0f);
        const float squared = dx * dx + dy * dy + dz * dz;
        //   The scalar tree prunes a point whose bound has reached its best, NaN included: the twin keeps a point exactly
        //   when that comparison fails.
        if (!(squared >= best_squared[at]))
            keep |= static_cast<std::uint8_t>(1u << at);
    }
    return keep;
}

bool leaf_lanes_accelerated() {
#if MMDM_CROSSINGS_LANES_INTEL && (defined(__clang__) || defined(__GNUC__))
    static const bool answer = cpu_has_avx2();
    return answer;
#else
    return false;
#endif
}

void read_leaf_lanes(const CrossingsTriangles &triangles, std::uint32_t start, std::uint32_t count,
                     const CrossingsPoints &points, std::uint8_t mask, CrossingsLeafNearest *out) {
#if MMDM_CROSSINGS_LANES_INTEL && (defined(__clang__) || defined(__GNUC__))
    if (leaf_lanes_accelerated()) {
        read_leaf_lanes_avx2(triangles, start, count, points, mask, out);
        return;
    }
#endif
    read_leaf_lanes_scalar(triangles, start, count, points, mask, out);
}

std::uint8_t points_that_can_improve(float lo_x, float lo_y, float lo_z, float hi_x, float hi_y, float hi_z,
                                     const CrossingsPoints &points, const float *best_squared, std::uint8_t mask) {
#if MMDM_CROSSINGS_LANES_INTEL && (defined(__clang__) || defined(__GNUC__))
    if (leaf_lanes_accelerated())
        return points_that_can_improve_avx2(lo_x, lo_y, lo_z, hi_x, hi_y, hi_z, points, best_squared, mask);
#endif
    return points_that_can_improve_scalar(lo_x, lo_y, lo_z, hi_x, hi_y, hi_z, points, best_squared, mask);
}

}
