#pragma once

#include <array>
#include <cstdint>
#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace io {

// VMD 曲线读法：每组 4 字节按 (x1,x2,y1,y2)，线性块是 14 6b 14 6b；实际控制点 = (x/127,y/127)，y 不反转。

struct VmdBezier {
    std::uint8_t x1 = 20;
    std::uint8_t y1 = 20;
    std::uint8_t x2 = 107;
    std::uint8_t y2 = 107;
};

enum VmdBoneChannel { kVmdChannelX = 0, kVmdChannelY = 1, kVmdChannelZ = 2, kVmdChannelRotation = 3 };

enum VmdCameraChannel {
    kVmdCameraX = 0,
    kVmdCameraY = 1,
    kVmdCameraZ = 2,
    kVmdCameraRotation = 3,
    kVmdCameraDistance = 4,
    kVmdCameraFov = 5,
};

constexpr std::size_t kVmdSignatureSize = 30;
constexpr std::size_t kVmdModelNameFieldSize = 20;
constexpr std::size_t kVmdNameFieldSize = 15;
constexpr std::size_t kVmdIkNameFieldSize = 20;
constexpr std::size_t kVmdBoneInterpolationSize = 64;

struct VmdBoneKey {
    std::string bone_name;
    std::uint32_t frame = 0;
    float position[3] = {0.0f, 0.0f, 0.0f};
    float rotation[4] = {0.0f, 0.0f, 0.0f, 1.0f};
    VmdBezier curve[4];

    std::vector<std::uint8_t> raw_name_field;
    std::vector<std::uint8_t> raw_interpolation;
};

struct VmdMorphKey {
    std::string morph_name;
    std::uint32_t frame = 0;
    float weight = 0.0f;
    std::vector<std::uint8_t> raw_name_field;
};

struct VmdCameraKey {
    std::uint32_t frame = 0;
    float distance = 0.0f;
    float position[3] = {0.0f, 0.0f, 0.0f};
    float rotation[3] = {0.0f, 0.0f, 0.0f};
    VmdBezier curve[6];
    std::int32_t fov_degrees = 30;
    std::uint8_t projection = 0;
};

struct VmdLightKey {
    std::uint32_t frame = 0;
    float color[3] = {0.0f, 0.0f, 0.0f};
    float position[3] = {0.0f, 0.0f, 0.0f};
};

struct VmdIkEnable {
    std::string bone_name;
    bool enabled = false;
};

struct VmdSelfShadowKey {
    std::uint32_t frame = 0;
    std::uint8_t mode = 0;
    float distance = 0.0f;
};

struct VmdIkKey {
    std::uint32_t frame = 0;
    bool visible = true;
    std::vector<VmdIkEnable> ik_enables;
};

struct VmdFile {
    int version = 2;
    std::string model_name;
    std::vector<VmdBoneKey> bone_keys;
    std::vector<VmdMorphKey> morph_keys;
    std::vector<VmdCameraKey> camera_keys;
    std::vector<VmdLightKey> light_keys;
    std::vector<VmdSelfShadowKey> self_shadow_keys;
    std::vector<VmdIkKey> ik_keys;
};

bool write_vmd_bytes(const VmdFile &motion, std::vector<std::uint8_t> &out, std::string *err = nullptr,
                     std::vector<std::string> *warnings = nullptr);

bool write_vmd(const std::string &path, const VmdFile &motion, std::string *err = nullptr,
               std::vector<std::string> *warnings = nullptr);

std::string vmd_bone_name_bytes(const std::string &utf8_name);

std::vector<std::uint8_t> canonical_fixed_text_field(const std::string &utf8, std::size_t limit,
                                                     std::size_t field_size);

std::array<std::uint8_t, kVmdBoneInterpolationSize> canonical_bone_interpolation_block(const VmdBezier curve[4]);

bool parse_vmd_bytes(const std::uint8_t *data, std::size_t size, VmdFile &out, std::string *err = nullptr,
                     std::vector<std::string> *warnings = nullptr);
bool read_vmd_file(const std::string &path, VmdFile &out, std::string *err = nullptr,
                   std::vector<std::string> *warnings = nullptr);

}
}
