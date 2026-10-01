#pragma once

#include <array>
#include <cstdint>
#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace io {

// 实际控制点 = (x/127, y/127)：x 与 y 用同一把尺子，**y 不反转**
// （所以默认曲线 (20,20,107,107) 就是恒等/直线）。实测判定与证据见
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

constexpr std::size_t kVmdModelNameFieldSize = 20;
constexpr std::size_t kVmdNameFieldSize = 15;
constexpr std::size_t kVmdBoneInterpolationSize = 64;

struct VmdBoneKey {
    std::string bone_name;                      // CP932，固定 15 字节，按字节截断
    std::uint32_t frame = 0;                    // 整数帧
    float position[3] = {0.0f, 0.0f, 0.0f};
    float rotation[4] = {0.0f, 0.0f, 0.0f, 1.0f};  // 四元数 (x, y, z, w)
    VmdBezier curve[4];                         // 真实曲线，绝不是常量默认块

    // 非空时长度必须分别正好是 kVmdNameFieldSize / kVmdBoneInterpolationSize，写侧**原样写出**、不重新编码。
    std::vector<std::uint8_t> raw_name_field;
    std::vector<std::uint8_t> raw_interpolation;
};

struct VmdMorphKey {
    std::string morph_name;   // CP932，固定 15 字节
    std::uint32_t frame = 0;
    float weight = 0.0f;
    std::vector<std::uint8_t> raw_name_field;
};

struct VmdCameraKey {
    std::uint32_t frame = 0;
    float distance = 0.0f;
    float position[3] = {0.0f, 0.0f, 0.0f};
    float rotation[3] = {0.0f, 0.0f, 0.0f};  // 欧拉角（弧度）
    VmdBezier curve[6];                      // X, Y, Z, 旋转, 距离, 视野角
    std::int32_t fov_degrees = 30;
    std::uint8_t projection = 0;
};

struct VmdLightKey {
    std::uint32_t frame = 0;
    float color[3] = {0.0f, 0.0f, 0.0f};
    float position[3] = {0.0f, 0.0f, 0.0f};
};

struct VmdIkEnable {
    std::string bone_name;      // CP932，固定 15 字节 + 5 字节 0（IK 名字段共 20 字节）
    bool enabled = false;
};

struct VmdSelfShadowKey {
    std::uint32_t frame = 0;
    std::uint8_t mode = 0;       // MMD 的「影」模式字节（真实产物是 1）
    float distance = 0.0f;
};

struct VmdIkKey {
    std::uint32_t frame = 0;
    bool visible = true;        // 模型显示/隐藏
    std::vector<VmdIkEnable> ik_enables;
};

struct VmdFile {
    int version = 2;            // 只支持 2（"Vocaloid Motion Data 0002"）
    std::string model_name;     // CP932，固定 20 字节
    std::vector<std::uint8_t> raw_model_name_field;
    std::vector<VmdBoneKey> bone_keys;
    std::vector<VmdMorphKey> morph_keys;
    std::vector<VmdCameraKey> camera_keys;
    std::vector<VmdLightKey> light_keys;
    std::vector<VmdSelfShadowKey> self_shadow_keys;
    std::vector<VmdIkKey> ik_keys;
};

bool write_vmd_bytes(const VmdFile& motion, std::vector<std::uint8_t>& out, std::string* err = nullptr,
                     std::vector<std::string>* warnings = nullptr);

bool write_vmd(const std::string& path, const VmdFile& motion, std::string* err = nullptr,
               std::vector<std::string>* warnings = nullptr);

std::string vmd_bone_name_bytes(const std::string& utf8_name);


std::vector<std::uint8_t> canonical_fixed_text_field(const std::string& utf8, std::size_t limit, std::size_t field_size);

// （4 个通道的滑动副本 + 固定 0）。原块与它不同时，那条记录才需要 raw_interpolation。
std::array<std::uint8_t, kVmdBoneInterpolationSize> canonical_bone_interpolation_block(const VmdBezier curve[4]);

// （CONTEXT.md）。这条承诺只能在**文件级**兑现：read_vmd_file 读进来 → write_vmd 写出去。
// 会给出两个长度与首差偏移（「未加修改即写出」是验证出来的，不是假设出来的）。已知不能逐字节的情形见
bool parse_vmd_bytes(const std::uint8_t* data, std::size_t size, VmdFile& out, std::string* err = nullptr,
                     std::vector<std::string>* warnings = nullptr);
bool read_vmd_file(const std::string& path, VmdFile& out, std::string* err = nullptr,
                   std::vector<std::string>* warnings = nullptr);

}  // namespace io
}  // namespace mmdm
