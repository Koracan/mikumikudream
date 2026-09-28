// VMD（Vocaloid Motion Data 0002）的**文件级**模型 + 写侧（票 02）。
//
// 分层契约（plan §2）：这里只描述 VMD 字节流里的字段，**不是**内部动作模型。
// 「VMD 是交换格式，不是内部格式」（ADR-0004）：它的表达能力只有 8 位量化插值曲线、
// 15 字节 CP932 骨名、整数帧，低于内部数据 —— 所以本文件的结构体只用于进出文件。
//
// 字节布局来源：MMDBridge 的 MikuMikuFormats/Vmd.h（CC0，只读参考）+ 真实 MMD 产物
// .dsh/ground/tok.vmd（2028 个骨骼键，用于实证 64 字节插值块布局）。详见 src/io/README.md。
//
// 确定性：write_vmd 绝不写时间戳/随机数/未初始化字节；同一输入 → 逐位相同的输出。
#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace io {

// VMD 一条插值曲线的四个控制点字节（MMD 的 8 位量化曲线）。x/y 都在 0..127，
// 实际控制点 = (x/127, y/127)：x 与 y 用同一把尺子，**y 不反转**
// （所以默认曲线 (20,20,107,107) 就是恒等/直线）。实测判定与证据见
// tests/test_io_vmd_curve_semantics.py 与 src/io/README.md「字节值的语义」一节。
struct VmdBezier {
    std::uint8_t x1 = 20;
    std::uint8_t y1 = 20;
    std::uint8_t x2 = 107;
    std::uint8_t y2 = 107;
};

// 骨骼键的四条曲线通道（位置 X/Y/Z + 旋转），顺序即 VMD 里的 X, Y, Z, R。
enum VmdBoneChannel { kVmdChannelX = 0, kVmdChannelY = 1, kVmdChannelZ = 2, kVmdChannelRotation = 3 };

// 相机键的六条曲线通道。
enum VmdCameraChannel {
    kVmdCameraX = 0,
    kVmdCameraY = 1,
    kVmdCameraZ = 2,
    kVmdCameraRotation = 3,
    kVmdCameraDistance = 4,
    kVmdCameraFov = 5,
};

struct VmdBoneKey {
    std::string bone_name;                      // CP932，固定 15 字节，按字节截断
    std::uint32_t frame = 0;                    // 整数帧
    float position[3] = {0.0f, 0.0f, 0.0f};
    float rotation[4] = {0.0f, 0.0f, 0.0f, 1.0f};  // 四元数 (x, y, z, w)
    VmdBezier curve[4];                         // 真实曲线，绝不是常量默认块
};

struct VmdMorphKey {
    std::string morph_name;   // CP932，固定 15 字节
    std::uint32_t frame = 0;
    float weight = 0.0f;
};

struct VmdCameraKey {
    std::uint32_t frame = 0;
    float distance = 0.0f;
    float position[3] = {0.0f, 0.0f, 0.0f};
    float rotation[3] = {0.0f, 0.0f, 0.0f};  // 欧拉角（弧度）
    VmdBezier curve[6];                      // X, Y, Z, 旋转, 距离, 视野角
    std::int32_t fov_degrees = 30;
    // 0 = パース有り（透视，MMD 默认），1 = 平行投影。MMDBridge 的 Vmd.h 命名为 isPerspective。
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

struct VmdIkKey {
    std::uint32_t frame = 0;
    bool visible = true;        // 模型显示/隐藏
    std::vector<VmdIkEnable> ik_enables;
};

struct VmdFile {
    int version = 2;            // 只支持 2（"Vocaloid Motion Data 0002"）
    std::string model_name;     // CP932，固定 20 字节
    std::vector<VmdBoneKey> bone_keys;
    std::vector<VmdMorphKey> morph_keys;
    std::vector<VmdCameraKey> camera_keys;
    std::vector<VmdLightKey> light_keys;
    std::vector<VmdIkKey> ik_keys;
};

// 写出到内存。err 非空时写失败原因；warnings 收集「不致命但要知道」的信息
// （目前只有：骨名超过 15 字节被按字节截断 —— 票 06 烘焙时要看这个）。
bool write_vmd_bytes(const VmdFile& motion, std::vector<std::uint8_t>& out, std::string* err = nullptr,
                     std::vector<std::string>* warnings = nullptr);

// 写出到文件（二进制、不换行转换、逐位确定）。
bool write_vmd(const std::string& path, const VmdFile& motion, std::string* err = nullptr,
               std::vector<std::string>* warnings = nullptr);

// 定长骨名/形态名的 CP932 编码（截断到 15 字节）。校验器与生成器用它算期望字节。
std::string vmd_bone_name_bytes(const std::string& utf8_name);

}  // namespace io
}  // namespace mmdm
