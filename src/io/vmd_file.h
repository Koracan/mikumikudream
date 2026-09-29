// VMD（Vocaloid Motion Data 0002）的**文件级**模型 + 写侧（票 02）。
//
// 分层契约（plan §2）：这里只描述 VMD 字节流里的字段，**不是**内部动作模型。
// 「VMD 是交换格式，不是内部格式」（ADR-0004）：它的表达能力只有 8 位量化插值曲线、
// 15 字节 CP932 骨名、整数帧，低于内部数据 —— 所以本文件的结构体只用于进出文件。
//
// 字节布局来源：MMDBridge 的 MikuMikuFormats/Vmd.h（CC0，只读参考）+ 真实 MMD 产物
// （已移除的本机第三方见证现场）（（数字按政策移除） 个骨骼键，用于实证 （体积数字按政策移除）插值块布局）。详见 src/io/README.md。
//
// 确定性：write_vmd 绝不写时间戳/随机数/未初始化字节；同一输入 → 逐位相同的输出。
#pragma once

#include <array>
#include <cstdint>
#include <cstddef>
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

// 定长字段的字节数（票 25 的「原字节」通道按这些长度校验）。
constexpr std::size_t kVmdModelNameFieldSize = 20;
constexpr std::size_t kVmdNameFieldSize = 15;
constexpr std::size_t kVmdBoneInterpolationSize = 64;

struct VmdBoneKey {
    std::string bone_name;                      // CP932，固定 15 字节，按字节截断
    std::uint32_t frame = 0;                    // 整数帧
    float position[3] = {0.0f, 0.0f, 0.0f};
    float rotation[4] = {0.0f, 0.0f, 0.0f, 1.0f};  // 四元数 (x, y, z, w)
    VmdBezier curve[4];                         // 真实曲线，绝不是常量默认块

    // ---- 票 25：语义字段装不下的**原字节**（两个都是「空 = 不需要」，与旧行为逐字节相同）----
    // 为什么需要它：真实 MMD 产物里
    //   ① 定长名字段可能不是合法 CP932（那份第三方动作见证 的 （数量按政策移除）里有 （数量按政策移除））—— 解码成 UTF-8 再编码**回不去**
    //      原字节；
    //   ② 64 字节插值块里只有 16 个字节是曲线参数，其余 48 个是滑动副本 + 固定 0，真实产物在 6 个松弛
    //      位置上带非零字节（那份第三方动作见证 （比率数字按政策移除），首差 byte （数字按政策移除））—— 规范块重建不出它们。
    // 所以这两处只能原样带着（「未识别字段原样保留」，CONTEXT.md 的无损兼容）。
    // 非空时长度必须分别正好是 kVmdNameFieldSize / kVmdBoneInterpolationSize，写侧**原样写出**、不重新编码。
    std::vector<std::uint8_t> raw_name_field;
    std::vector<std::uint8_t> raw_interpolation;
};

struct VmdMorphKey {
    std::string morph_name;   // CP932，固定 15 字节
    std::uint32_t frame = 0;
    float weight = 0.0f;
    // 票 25：与骨键同理（形态段也是扁平交错的：那份第三方动作见证 （数量按政策移除） / （数量按政策移除））。
    std::vector<std::uint8_t> raw_name_field;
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

// 自阴影键（VMD 的 自阴影 段）：帧 4 + 模式 1 + 距离 4 = 9 字节。
//
// 为什么要有它（票 23）：「无损兼容」承诺「未识别字段原样保留」——真实 MMD 产物里这两段很常见
// （.dsh/ground/collect2/cam-authored.vmd 就有 1 条灯光 + 1 条自阴影），而写侧原来硬写 0 条，
// 于是「载入后未加修改即写出」在这些文件上少了 37 字节。默认为空 = 写 0 条，与旧行为逐字节相同。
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
    // 票 25：20 字节模型名字段的原字节（空 = 由 model_name 重新编码就够）。真实产物里 NUL 之后可能有
    // 残串（那份第三方烘焙见证 的 byte 46 = 0x05），它不属于模型名，只能原样带着。
    std::vector<std::uint8_t> raw_model_name_field;
    std::vector<VmdBoneKey> bone_keys;
    std::vector<VmdMorphKey> morph_keys;
    std::vector<VmdCameraKey> camera_keys;
    std::vector<VmdLightKey> light_keys;
    std::vector<VmdSelfShadowKey> self_shadow_keys;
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

// ---- 票 25：规范字节的**唯一**实现（写侧与「要不要带原字节」的判断共用，不另写一份）----

// 定长文本字段的规范字节 = 写侧 put_fixed_text 会写出的那 field_size 个字节
// （CP932 + 按字符边界截断到 limit + 补 0）。原字节与它不同时，那条记录才需要 raw_*_field。
std::vector<std::uint8_t> canonical_fixed_text_field(const std::string& utf8, std::size_t limit, std::size_t field_size);

// 骨键 64 字节插值块的规范字节 = 写侧 put_bone_interpolation 会写出的那 64 个字节
// （4 个通道的滑动副本 + 固定 0）。原块与它不同时，那条记录才需要 raw_interpolation。
std::array<std::uint8_t, kVmdBoneInterpolationSize> canonical_bone_interpolation_block(const VmdBezier curve[4]);

// ---- 文件级读入（票 23）：写侧的读半边 ----
//
// 把整份 VMD 读进文件级模型，**保持文件里的出现顺序**（不排序、不按轨道重新分组、不丢段）。
// 为什么需要它：内部动作模型（core/scene.h 的 Motion）装不下灯光段、自阴影段、模型名字段里 NUL 之后的
// 残串、表示枠每一条的 visible 字节 —— 而「无损兼容」承诺的是「载入后未加修改即写出」逐字节可复现
// （CONTEXT.md）。这条承诺只能在**文件级**兑现：read_vmd_file 读进来 → write_vmd 写出去。
//
// warnings 里会带上一条**自检**结论：把刚读到的结构重新编码，与输入逐字节比对；不一致时那条 warning
// 会给出两个长度与首差偏移（「未加修改即写出」是验证出来的，不是假设出来的）。已知不能逐字节的情形见
// vmd_file.cpp 的说明（64 字节骨插值块里只有 16 个字节被建模、非法 CP932 名字、非 0/1 的 visible 字节）。
//
// err 非空时是给人读的一句话：那不是一份能读的 VMD（签名/长度/段计数与文件大小对不上）。
bool parse_vmd_bytes(const std::uint8_t* data, std::size_t size, VmdFile& out, std::string* err = nullptr,
                     std::vector<std::string>* warnings = nullptr);
bool read_vmd_file(const std::string& path, VmdFile& out, std::string* err = nullptr,
                   std::vector<std::string>* warnings = nullptr);

}  // namespace io
}  // namespace mmdm
