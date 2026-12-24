module;

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>
#include "io/vmd_file.h"
#include <cstddef>
#include <string>

module mmdm.bake;

import mmdm.types;
import mmdm.math;

namespace mmdm {
namespace {

float axis_value(const Vec3 &value, int axis) {
    switch (axis) {
    case 0:
        return value.x;
    case 1:
        return value.y;
    default:
        return value.z;
    }
}

std::uint8_t quantize_unit(float value) {
    const long long highest = kCurveByteMaximum;
    if (!(value > 0.0f))
        return 0;
    if (value >= 1.0f)
        return static_cast<std::uint8_t>(highest);
    const long long rounded = std::lround(static_cast<double>(value) * static_cast<double>(highest));
    return static_cast<std::uint8_t>(rounded < 0 ? 0 : (rounded > highest ? highest : rounded));
}

io::VmdBezier curve_from_tangents(float t0, float t1) {
    const float y1 = std::fmax(0.0f, std::fmin(1.0f, t0 / 3.0f));
    const float y2 = std::fmax(0.0f, std::fmin(1.0f, 1.0f - t1 / 3.0f));
    io::VmdBezier curve;
    curve.x1 = 42;
    curve.x2 = 85;
    curve.y1 = quantize_unit(y1);
    curve.y2 = quantize_unit(y2);
    return curve;
}

float slope_at(const std::vector<float> &values, const std::vector<BakedKey> &keys, std::size_t i) {
    const std::size_t n = values.size();
    if (n < 2)
        return 0.0f;
    if (i == 0 || i + 1 >= n) {
        const std::size_t at = i == 0 ? 0 : n - 2;
        const float span = static_cast<float>(keys[at + 1].frame - keys[at].frame);
        return span > 0.0f ? (values[at + 1] - values[at]) / span : 0.0f;
    }
    const float back_span = static_cast<float>(keys[i].frame - keys[i - 1].frame);
    const float fwd_span = static_cast<float>(keys[i + 1].frame - keys[i].frame);
    const float back = back_span > 0.0f ? (values[i] - values[i - 1]) / back_span : 0.0f;
    const float fwd = fwd_span > 0.0f ? (values[i + 1] - values[i]) / fwd_span : 0.0f;
    return 0.5f * (back + fwd);
}

float quat_angle_between(const Quat &a, const Quat &b) {
    const float dot = a.x * b.x + a.y * b.y + a.z * b.z + a.w * b.w;
    const float sign = dot < 0.0f ? -1.0f : 1.0f;
    const float dx = a.x - sign * b.x;
    const float dy = a.y - sign * b.y;
    const float dz = a.z - sign * b.z;
    const float dw = a.w - sign * b.w;
    const float distance = std::sqrt(dx * dx + dy * dy + dz * dz + dw * dw);
    return 4.0f * std::asin(std::fmin(1.0f, 0.5f * distance));
}

}

void derive_dense_curves(std::vector<BakedKey> &keys) {
    const std::size_t n = keys.size();
    if (n == 0)
        return;
    if (n == 1) {
        for (int channel = 0; channel < 4; channel++)
            keys[0].curve[channel] = io::VmdBezier{};
        return;
    }
    for (int axis = 0; axis < 3; axis++) {
        std::vector<float> values(n);
        for (std::size_t i = 0; i < n; i++)
            values[i] = axis_value(keys[i].pos, axis);
        for (std::size_t i = 0; i + 1 < n; i++) {
            const float span = static_cast<float>(keys[i + 1].frame - keys[i].frame);
            const float delta = values[i + 1] - values[i];
            float t0 = 1.0f;
            float t1 = 1.0f;
            if (span > 0.0f && std::fabs(delta) > 1.0e-9f) {
                t0 = slope_at(values, keys, i) * span / delta;
                t1 = slope_at(values, keys, i + 1) * span / delta;
            }
            keys[i].curve[axis] = curve_from_tangents(t0, t1);
        }
        keys[n - 1].curve[axis] = keys[n - 2].curve[axis];
    }
    std::vector<float> angles(n - 1);
    for (std::size_t i = 0; i + 1 < n; i++)
        angles[i] = quat_angle_between(keys[i].rot, keys[i + 1].rot);
    for (std::size_t i = 0; i + 1 < n; i++) {
        const float span = static_cast<float>(keys[i + 1].frame - keys[i].frame);
        const float delta = angles[i];
        float t = 1.0f;
        if (span > 0.0f && delta > 1.0e-6f) {
            float slope = delta / span;
            if (n >= 3) {
                if (i == 0) {
                    slope = (angles[1] - angles[0]) / static_cast<float>(keys[2].frame - keys[1].frame);
                } else if (i + 1 >= angles.size()) {
                    slope = (angles[i] - angles[i - 1]) / static_cast<float>(keys[i + 1].frame - keys[i].frame);
                } else {
                    const float back =
                        (angles[i] - angles[i - 1]) / static_cast<float>(keys[i + 1].frame - keys[i].frame);
                    const float fwd =
                        (angles[i + 1] - angles[i]) / static_cast<float>(keys[i + 2].frame - keys[i + 1].frame);
                    slope = 0.5f * (back + fwd);
                }
            }
            t = slope * span / delta;
        }
        keys[i].curve[3] = curve_from_tangents(t, t);
    }
    keys[n - 1].curve[3] = keys[n - 2].curve[3];
}

void fill_bone_key(io::VmdBoneKey &key, const std::string &name, const BakedKey &source) {
    key.bone_name = name;
    key.frame = static_cast<std::uint32_t>(source.frame);
    key.position[0] = source.pos.x;
    key.position[1] = source.pos.y;
    key.position[2] = source.pos.z;
    key.rotation[0] = source.rot.x;
    key.rotation[1] = source.rot.y;
    key.rotation[2] = source.rot.z;
    key.rotation[3] = source.rot.w;
    for (int channel = 0; channel < 4; channel++)
        key.curve[channel] = source.curve[channel];
}

}
