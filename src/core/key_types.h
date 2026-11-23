#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <span>
#include <vector>

namespace mmdm {

struct Vec2 {
    float x = 0.0f, y = 0.0f;
};
struct Vec3 {
    float x = 0.0f, y = 0.0f, z = 0.0f;
};
struct Vec4 {
    float x = 0.0f, y = 0.0f, z = 0.0f, w = 0.0f;
};

using FrameIndex = std::int32_t;
using BoneIndex = int;

// VMD 把一条曲线的控制点压成 7 位，端点就是 127：求值、界面几何与写校验都按它读，工程文件仍按字节存 0..255。
constexpr int kCurveByteMaximum = 127;

// VMD 插值曲线每条 4 组 8 位量化参数；(20,20,107,107) 是 MMD 线性曲线。

struct InterpolationCurve {
    std::uint8_t x1 = 20, y1 = 20, x2 = 107, y2 = 107;
    bool linear() const { return x1 == 20 && y1 == 20 && x2 == 107 && y2 == 107; }
};

//   A run of bytes a key carries and nothing reads as a value: one written body behind a handle, so a copy of a key
//   copies a pointer and a count and allocates nothing, and the only allocation is the one that writes the run.
class RawRun {
  public:
    RawRun() = default;

    void assign(std::size_t count, std::uint8_t value) {
        blob_ = std::make_shared<const std::vector<std::uint8_t>>(count, value);
    }
    void assign(std::span<const std::uint8_t> run) {
        blob_ = run.empty() ? nullptr : std::make_shared<const std::vector<std::uint8_t>>(run.begin(), run.end());
    }
    void clear() { blob_.reset(); }

    bool empty() const { return size() == 0; }
    std::size_t size() const { return blob_ == nullptr ? 0 : blob_->size(); }
    std::span<const std::uint8_t> view() const { return std::span<const std::uint8_t>(data(), size()); }

  private:
    const std::uint8_t *data() const { return blob_ == nullptr ? nullptr : blob_->data(); }

    std::shared_ptr<const std::vector<std::uint8_t>> blob_;
};

struct BoneKeyframe {
    FrameIndex frame = 0;
    Vec3 translation;
    Vec4 rotation;
    InterpolationCurve ix, iy, iz, irotation;
    bool physics_simulation_enabled = true;

    int file_record = -1;
    RawRun raw_name_field;
    RawRun raw_interpolation;
};

struct MorphKeyframe {
    FrameIndex frame = 0;
    float weight = 0.0f;
    int file_record = -1;
    std::vector<std::uint8_t> raw_name_field;
};

struct CameraKeyframe {
    FrameIndex frame = 0;
    Vec3 look_at;
    Vec4 rotation{0.0f, 0.0f, 0.0f, 1.0f};
    float distance = 0.0f;
    int fov = 0;
    bool perspective = true;
    InterpolationCurve ix, iy, iz, irotation, idistance, ifov;
};

struct IkKeyframe {
    FrameIndex frame = 0;
    bool enabled = true;
};

// 控制器的值与骨键同义：一条键是「相对捕获位置 rest 的偏移」，活在 parent_bone 的空间里。
struct ControllerKeyframe {
    FrameIndex frame = 0;
    Vec3 position;
    Vec4 rotation{0.0f, 0.0f, 0.0f, 1.0f};
};

//   The canonical order of one track's records: frame ascending, and two records at one frame decided by the record
//   they came from (a key an edit wrote carries none and comes after the ones a file carried).
template <class Key> bool frame_key_order(const Key &a, const Key &b) { return a.frame < b.frame; }

template <class Key> bool canonical_key_order(const Key &a, const Key &b) {
    if (a.frame != b.frame)
        return a.frame < b.frame;
    const bool a_from_a_file = a.file_record >= 0;
    const bool b_from_a_file = b.file_record >= 0;
    if (a_from_a_file != b_from_a_file)
        return a_from_a_file;
    return a.file_record < b.file_record;
}

struct InstanceTransform {
    Vec3 translation;
    Vec4 rotation{0.0f, 0.0f, 0.0f, 1.0f};

    bool is_identity() const {
        return translation.x == 0.0f && translation.y == 0.0f && translation.z == 0.0f && rotation.x == 0.0f &&
               rotation.y == 0.0f && rotation.z == 0.0f && rotation.w == 1.0f;
    }
};

}
