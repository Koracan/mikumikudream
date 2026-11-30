#include "eval/crossings_lanes.h"

#include "core/math.h"

#include <cmath>

#if defined(_M_X64) || defined(__x86_64__)
#define MMDM_CROSSINGS_LANES_INTEL 1
#include <immintrin.h>
#if defined(_MSC_VER)
#include <intrin.h>
#endif
#else
#define MMDM_CROSSINGS_LANES_INTEL 0
#endif

namespace mmdm {

namespace {

Vec3 closest_on_triangle(const Vec3 &p, const Vec3 &a, const Vec3 &b, const Vec3 &c) {
    const Vec3 ab = b - a, ac = c - a, ap = p - a;
    const float d1 = dot(ab, ap), d2 = dot(ac, ap);
    if (d1 <= 0.0f && d2 <= 0.0f)
        return a;
    const Vec3 bp = p - b;
    const float d3 = dot(ab, bp), d4 = dot(ac, bp);
    if (d3 >= 0.0f && d4 <= d3)
        return b;
    const float vc = d1 * d4 - d3 * d2;
    if (vc <= 0.0f && d1 >= 0.0f && d3 <= 0.0f)
        return a + ab * (d1 / (d1 - d3));
    const Vec3 cp = p - c;
    const float d5 = dot(ab, cp), d6 = dot(ac, cp);
    if (d6 >= 0.0f && d5 <= d6)
        return c;
    const float vb = d5 * d2 - d1 * d6;
    if (vb <= 0.0f && d2 >= 0.0f && d6 <= 0.0f)
        return a + ac * (d2 / (d2 - d6));
    const float va = d3 * d6 - d5 * d4;
    if (va <= 0.0f && (d4 - d3) >= 0.0f && (d5 - d6) >= 0.0f) {
        const float w = (d4 - d3) / ((d4 - d3) + (d5 - d6));
        return b + (c - b) * w;
    }
    const float denominator = 1.0f / (va + vb + vc);
    const float v = vb * denominator, w = vc * denominator;
    return a + ab * v + ac * w;
}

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
                                                      std::uint32_t count, float px, float py, float pz,
                                                      CrossingsLeafReading *out) {
    (void)count;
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
    const __m256 p_x = _mm256_set1_ps(px), p_y = _mm256_set1_ps(py), p_z = _mm256_set1_ps(pz);
    const __m256 zero = _mm256_setzero_ps();
    const __m256 sign = _mm256_set1_ps(-0.0f);

    const __m256 apx = _mm256_sub_ps(p_x, ax), apy = _mm256_sub_ps(p_y, ay), apz = _mm256_sub_ps(p_z, az);
    _mm256_storeu_ps(out->plane, _mm256_andnot_ps(sign, dot3(apx, nx, apy, ny, apz, nz)));

    const __m256 abx = _mm256_sub_ps(bx, ax), aby = _mm256_sub_ps(by, ay), abz = _mm256_sub_ps(bz, az);
    const __m256 acx = _mm256_sub_ps(cx, ax), acy = _mm256_sub_ps(cy, ay), acz = _mm256_sub_ps(cz, az);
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

    const __m256 one = _mm256_set1_ps(1.0f);
    const __m256 t_ab = _mm256_div_ps(d1, _mm256_sub_ps(d1, d3));
    const __m256 t_ac = _mm256_div_ps(d2, _mm256_sub_ps(d2, d6));
    const __m256 t_bc = _mm256_div_ps(d43, _mm256_add_ps(d43, d56));
    const __m256 den = _mm256_div_ps(one, _mm256_add_ps(_mm256_add_ps(va, vb), vc));
    const __m256 v = _mm256_mul_ps(vb, den), w = _mm256_mul_ps(vc, den);

    __m256 rx = _mm256_add_ps(_mm256_add_ps(ax, _mm256_mul_ps(abx, v)), _mm256_mul_ps(acx, w));
    __m256 ry = _mm256_add_ps(_mm256_add_ps(ay, _mm256_mul_ps(aby, v)), _mm256_mul_ps(acy, w));
    __m256 rz = _mm256_add_ps(_mm256_add_ps(az, _mm256_mul_ps(abz, v)), _mm256_mul_ps(acz, w));
    rx = _mm256_blendv_ps(rx, _mm256_add_ps(bx, _mm256_mul_ps(_mm256_sub_ps(cx, bx), t_bc)), on_bc);
    ry = _mm256_blendv_ps(ry, _mm256_add_ps(by, _mm256_mul_ps(_mm256_sub_ps(cy, by), t_bc)), on_bc);
    rz = _mm256_blendv_ps(rz, _mm256_add_ps(bz, _mm256_mul_ps(_mm256_sub_ps(cz, bz), t_bc)), on_bc);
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
    _mm256_storeu_ps(out->distance, _mm256_sqrt_ps(squared));
    _mm256_storeu_ps(out->signed_distance, dot3(ox, nx, oy, ny, oz, nz));
}

}

#endif

void read_leaf_lanes_scalar(const CrossingsTriangles &triangles, std::uint32_t start, std::uint32_t count, float px,
                            float py, float pz, CrossingsLeafReading *out) {
    const Vec3 p = vec3(px, py, pz);
    for (std::uint32_t lane = 0; lane < count; lane++) {
        const std::size_t at = static_cast<std::size_t>(start) + lane;
        const Vec3 a = vec3(triangles.a_x[at], triangles.a_y[at], triangles.a_z[at]);
        const Vec3 b = vec3(triangles.b_x[at], triangles.b_y[at], triangles.b_z[at]);
        const Vec3 c = vec3(triangles.c_x[at], triangles.c_y[at], triangles.c_z[at]);
        const Vec3 normal = vec3(triangles.n_x[at], triangles.n_y[at], triangles.n_z[at]);
        out->plane[lane] = std::fabs(dot(p - a, normal));
        const Vec3 offset = p - closest_on_triangle(p, a, b, c);
        out->distance[lane] = length(offset);
        out->signed_distance[lane] = dot(offset, normal);
    }
}

bool leaf_lanes_accelerated() {
#if MMDM_CROSSINGS_LANES_INTEL && (defined(__clang__) || defined(__GNUC__))
    static const bool answer = cpu_has_avx2();
    return answer;
#else
    return false;
#endif
}

void read_leaf_lanes(const CrossingsTriangles &triangles, std::uint32_t start, std::uint32_t count, float px, float py,
                     float pz, CrossingsLeafReading *out) {
#if MMDM_CROSSINGS_LANES_INTEL && (defined(__clang__) || defined(__GNUC__))
    if (leaf_lanes_accelerated()) {
        read_leaf_lanes_avx2(triangles, start, count, px, py, pz, out);
        return;
    }
#endif
    read_leaf_lanes_scalar(triangles, start, count, px, py, pz, out);
}

}
