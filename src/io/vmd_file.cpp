#include "io/vmd_file.h"

#include "io/byte_sink.h"
#include "io/text_encoding.h"

#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

namespace mmdm {
namespace io {

constexpr std::size_t kSignatureSize = 30;
constexpr std::size_t kModelNameSize = 20;
constexpr std::size_t kBoneNameSize = 15;
constexpr std::size_t kIkNameFieldSize = 20;  // 15 字节名字 + 5 字节 0（与 MMD 对齐）
constexpr std::size_t kIkNameLimit = 15;

namespace {

const char kSignature[kSignatureSize] = "Vocaloid Motion Data 0002";

void put_signature(ByteSink& out, int version) {
    if (version != 2) {
        // 只支持 0002；调用方已经拒绝别的版本，这里只是兜底。
        out.bytes(kSignature, kSignatureSize);
        return;
    }
    out.bytes(kSignature, kSignatureSize);  // 25 字节字符串 + 5 字节 0（数组已初始化）
}

// 骨骼键的 64 字节插值块。
//
// 它**不是**「4 条曲线 × (x1,y1,x2,y2) 顺序排列」这么直觉的布局：MMD 只写了 16 个「主」值，
// 其余是滑动重复的副本，还有几个位置固定是 0（见 src/io/README.md「VMD 插值块」一节）。
// 下面 4 行与
//   - mmd_tools core/vmd/exporter.py::__getVMDBoneInterpolation（与 MMD 往返的社区事实标准）
//   - 真实 MMD 产物 （已移除的本机第三方见证现场） 的默认块（（数字按政策移除） 个键逐字节比对）
// 完全一致；默认曲线（各通道 20,20,107,107）能逐字节复现真实产物的块。
void put_bone_interpolation(ByteSink& out, const VmdBezier curve[4]) {
    // 票 25：布局的**唯一**实现搬到公开的 canonical_bone_interpolation_block（读侧要用它判断
    // 「这条记录的原块是不是规范块」），这里只负责写出去。
    const std::array<std::uint8_t, kVmdBoneInterpolationSize> block = canonical_bone_interpolation_block(curve);
    for (std::size_t i = 0; i < block.size(); ++i) out.u8(block[i]);
}

// 相机键的 24 字节插值：6 条曲线，每条连续 4 字节，**组内字节序是 (x1, x2, y1, y2)**。
// 曲线顺序 X, Y, Z, 旋转, 距离, 视野角（组序见 vmd_file.h 的 VmdCameraChannel）。
//
// 为什么不是直觉的 (x1, y1, x2, y2)：两条独立权威都这么说（票 24）——
//   * mmd_tools 的导出侧（core/vmd/exporter.py::__exportCameraAnimation）把语义元组
//     ((x1,y1),(x2,y2)) 打成 `ix[0][0], ix[1][0], ix[0][1], ix[1][1]` = (x1, x2, y1, y2)；
//     它的导入侧（core/vmd/importer.py:716）按 `interp[idx:idx+4:2] + interp[idx+1:idx+4:2]`
//     取字节 0,2,1,3 解回 (x1, y1, x2, y2) —— 两条路径互为逆；
//   * 真实 MMD v9.32 的默认（线性）相机曲线在文件里是 `14 6b 14 6b`，只有按 (x1,x2,y1,y2) 读
//     才是 (x1,y1,x2,y2) = (20,20,107,107)（另一种读法会解出 S 形，与「默认是线性」矛盾）。
//     产物：.dsh/ground/collect2/cam-authored.vmd（sha256 63d71f84…，5 键 × 6 组全是这 4 字节）。
// 写反（旧的 (x1,y1,x2,y2)）会让默认块变成 `14 14 6b 6b`，MMD 读到的曲线就不是线性。
// 锚点：tests/test_24_camera_interp_byte_order.py（黄金字节）与 src/io/selftest/io_selftest.cpp。
// 注意：骨骼键的 64 字节滑窗块是另一套布局（见下面 put_bone_interpolation），不受此影响。
void put_camera_interpolation(ByteSink& out, const VmdBezier curve[6]) {
    for (int i = 0; i < 6; ++i) {
        out.u8(curve[i].x1);
        out.u8(curve[i].x2);
        out.u8(curve[i].y1);
        out.u8(curve[i].y2);
    }
}

void note_truncation(std::vector<std::string>* warnings, const char* field, const std::string& name,
                     std::size_t limit, std::size_t bytes) {
    if (warnings == nullptr || bytes <= limit) return;
    const std::size_t kept = cp932_prefix_bytes(utf8_to_ansi(name), limit);
    char buf[320];
    std::snprintf(buf, sizeof(buf),
                  "%s: name is %zu CP932 bytes (> the %zu byte field), kept %zu bytes up to a character "
                  "boundary and dropped %zu bytes%s: %s",
                  field, bytes, limit, kept, bytes - kept,
                  kept < limit ? " (the next CP932 character is 2 bytes and did not fit)" : "", name.c_str());
    warnings->push_back(buf);
}

}  // namespace

std::vector<std::uint8_t> canonical_fixed_text_field(const std::string& utf8, std::size_t limit,
                                                     std::size_t field_size) {
    ByteSink sink;
    put_fixed_text(sink, utf8, limit, field_size);
    return std::vector<std::uint8_t>(sink.data().begin(), sink.data().end());
}

std::array<std::uint8_t, kVmdBoneInterpolationSize> canonical_bone_interpolation_block(const VmdBezier curve[4]) {
    const std::uint8_t xx1 = curve[0].x1, yx1 = curve[1].x1, zx1 = curve[2].x1, rx1 = curve[3].x1;
    const std::uint8_t xy1 = curve[0].y1, yy1 = curve[1].y1, zy1 = curve[2].y1, ry1 = curve[3].y1;
    const std::uint8_t xx2 = curve[0].x2, yx2 = curve[1].x2, zx2 = curve[2].x2, rx2 = curve[3].x2;
    const std::uint8_t xy2 = curve[0].y2, yy2 = curve[1].y2, zy2 = curve[2].y2, ry2 = curve[3].y2;

    const std::uint8_t rows[4][16] = {
        {xx1, yx1, 0, 0, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2},
        {yx1, zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0},
        {zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0},
        {rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0, 0},
    };
    std::array<std::uint8_t, kVmdBoneInterpolationSize> out{};
    for (int r = 0; r < 4; ++r)
        for (int c = 0; c < 16; ++c) out[static_cast<std::size_t>(r * 16 + c)] = rows[r][c];
    return out;
}

std::string vmd_bone_name_bytes(const std::string& utf8_name) {
    const std::string code = utf8_to_ansi(utf8_name);
    if (code.size() <= kBoneNameSize) return code;
    // 不能 resize(15)：CP932 汉字是 2 字节，切一半会产生**非法 CP932** 字节。
    return code.substr(0, cp932_prefix_bytes(code, kBoneNameSize));
}

bool write_vmd_bytes(const VmdFile& motion, std::vector<std::uint8_t>& out, std::string* err,
                     std::vector<std::string>* warnings) {
    auto fail = [&](const std::string& message) {
        if (err != nullptr) *err = message;
        return false;
    };
    if (motion.version != 2) return fail("VMD version must be 2 (\"Vocaloid Motion Data 0002\")");

    ByteSink sink;
    put_signature(sink, motion.version);
    {
        const std::string model_code = utf8_to_ansi(motion.model_name);
        note_truncation(warnings, "model name", motion.model_name, kModelNameSize, model_code.size());
        // 票 25：原字节优先 —— 真实产物里 NUL 之后的残串语义上不属于模型名（那份第三方烘焙见证 的模型名字段上
        // 就有这样一条；偏移与字节值按政策移除），重建不出来，只能原样写出。
        if (motion.raw_model_name_field.size() == kModelNameSize) {
            sink.bytes(motion.raw_model_name_field.data(), kModelNameSize);
        } else {
            put_fixed_text(sink, motion.model_name, kModelNameSize, kModelNameSize);
        }
    }

    sink.i32(static_cast<std::int32_t>(motion.bone_keys.size()));
    for (const VmdBoneKey& key : motion.bone_keys) {
        const std::string name = utf8_to_ansi(key.bone_name);
        note_truncation(warnings, "bone name", key.bone_name, kBoneNameSize, name.size());
        // 票 25：名字段 / 64 字节插值块都是「原字节优先」（见 vmd_file.h 的说明）。
        if (key.raw_name_field.size() == kBoneNameSize) {
            sink.bytes(key.raw_name_field.data(), kBoneNameSize);
        } else {
            put_fixed_text(sink, key.bone_name, kBoneNameSize, kBoneNameSize);
        }
        sink.u32(key.frame);
        sink.vec3(key.position);
        sink.vec4(key.rotation);
        if (key.raw_interpolation.size() == kVmdBoneInterpolationSize) {
            sink.bytes(key.raw_interpolation.data(), kVmdBoneInterpolationSize);
        } else {
            put_bone_interpolation(sink, key.curve);
        }
    }

    sink.i32(static_cast<std::int32_t>(motion.morph_keys.size()));
    for (const VmdMorphKey& key : motion.morph_keys) {
        const std::string name = utf8_to_ansi(key.morph_name);
        note_truncation(warnings, "morph name", key.morph_name, kBoneNameSize, name.size());
        if (key.raw_name_field.size() == kBoneNameSize) {
            sink.bytes(key.raw_name_field.data(), kBoneNameSize);
        } else {
            put_fixed_text(sink, key.morph_name, kBoneNameSize, kBoneNameSize);
        }
        sink.u32(key.frame);
        sink.f32(key.weight);
    }

    sink.i32(static_cast<std::int32_t>(motion.camera_keys.size()));
    for (const VmdCameraKey& key : motion.camera_keys) {
        sink.u32(key.frame);
        sink.f32(key.distance);
        sink.vec3(key.position);
        sink.vec3(key.rotation);
        put_camera_interpolation(sink, key.curve);
        sink.i32(key.fov_degrees);
        sink.u8(key.projection);
    }

    sink.i32(static_cast<std::int32_t>(motion.light_keys.size()));
    for (const VmdLightKey& key : motion.light_keys) {
        sink.u32(key.frame);
        sink.vec3(key.color);
        sink.vec3(key.position);
    }

    // 自阴影段：帧 4 + 模式 1 + 距离 4。默认为空 ⇒ 写 0 条（与票 23 之前的字节完全相同），
    // 非空时逐条写回 —— 「未识别字段原样保留」需要在文件级往返里兑现（见 vmd_file.h 的 read_vmd_file）。
    sink.i32(static_cast<std::int32_t>(motion.self_shadow_keys.size()));
    for (const VmdSelfShadowKey& key : motion.self_shadow_keys) {
        sink.u32(key.frame);
        sink.u8(key.mode);
        sink.f32(key.distance);
    }

    sink.i32(static_cast<std::int32_t>(motion.ik_keys.size()));
    for (const VmdIkKey& key : motion.ik_keys) {
        sink.u32(key.frame);
        sink.u8(key.visible ? 1 : 0);
        sink.i32(static_cast<std::int32_t>(key.ik_enables.size()));
        for (const VmdIkEnable& entry : key.ik_enables) {
            const std::string name = utf8_to_ansi(entry.bone_name);
            note_truncation(warnings, "ik name", entry.bone_name, kIkNameLimit, name.size());
            put_fixed_text(sink, entry.bone_name, kIkNameLimit, kIkNameFieldSize);
            sink.u8(entry.enabled ? 1 : 0);
        }
    }

    out.assign(sink.data().begin(), sink.data().end());
    return true;
}

bool write_vmd(const std::string& path, const VmdFile& motion, std::string* err,
               std::vector<std::string>* warnings) {
    std::vector<std::uint8_t> bytes;
    if (!write_vmd_bytes(motion, bytes, err, warnings)) return false;
    // 路径按 UTF-8 解释再转宽字符：Windows 上非 ASCII 路径不能走窄字符构造。
    std::ofstream file(std::filesystem::path(utf8_to_wide(path)), std::ios::binary | std::ios::trunc);
    if (!file) {
        if (err != nullptr) *err = "cannot open for writing: " + path;
        return false;
    }
    // 逐位写出：不经过任何文本/换行转换。
    if (!bytes.empty()) file.write(reinterpret_cast<const char*>(bytes.data()), std::streamsize(bytes.size()));
    file.close();
    if (!file) {
        if (err != nullptr) *err = "write failed: " + path;
        return false;
    }
    return true;
}

// ---- 文件级读入（票 23）：字节 → io::VmdFile，**保持文件里的出现顺序** ----
//
// 为什么需要它（而不是只用 load_motion_file）：内部动作模型（core/scene.h 的 Motion）装不下 VMD 的
// 灯光段、自阴影段、模型名字段里 NUL 之后的残串、表示枠每一条的 visible 字节 —— 而「无损兼容」
// （CONTEXT.md）承诺的是「载入后未加修改即写出」逐字节可复现 +「未识别字段原样保留」。
// 这条承诺只能在**文件级**兑现：read_vmd_file → write_vmd。写侧仍然只有一份实现（本文件的
// write_vmd_bytes），这里补的是它的读半边。
//
// 顺序：本函数**不排序、不按轨道重新分组**（缺陷来自 nanoem 的全局非稳定 qsort，
// third_party/nanoem/vendor/nanoem/nanoem.c:5322/5354/5384/5412/5444/5476 —— 它按帧号混排全部轨道）。
// 每个段内的记录按**文件里的字节顺序**进 vector；同一段里出现两次的记录也各自保留（不去重）。
//
// 已知的不逐字节情形（都在下一条自检里如实报出来，不假装成功）。票 25 把清单**缩短**成两条 ——
// 前两条（64 字节插值块的非规范字节、非法 CP932 的定长名字段）现在是**原样带着**的
// （VmdBoneKey::raw_interpolation / raw_name_field、VmdFile::raw_model_name_field）：真实产物
// 那份第三方动作见证 的 （数量按政策移除）骨记录里有 （数量按政策移除）块非规范、（数量按政策移除）名字非法，不带它们就「整文件读→写 cmp」不了，
// 而那是票 25 的头号验收。剩下的两条：
//   * visible / enabled 字节不是 0/1（表示枠段：内部表示只有 bool，写出去只能是 0/1）；
//   * VMD 0001（写侧只产 0002）。
namespace {

// 定长文本字段：**整段**（连 NUL 与 NUL 之后的残串）解码成 UTF-8。
// 真实产物的模型名字段就长这样：.dsh/ground/collect2/cam-authored.vmd 的 20 字节 =
// "カメラ・照明" + 0x00 + "on Data"；写侧的 put_fixed_text 是它的逆（UTF-8 → CP932 再补 0）。
std::string read_fixed_text(const std::uint8_t* data, std::size_t size) {
    return ansi_to_utf8(std::string(reinterpret_cast<const char*>(data), size));
}

// 票 25：定长名字段的**原字节**要不要留着。判据 = 「解码成 UTF-8 再按规范编码，能不能回到原字节」：
// 能回到（绝大多数文件）就不留（空 = 与旧行为逐字节相同），回不到（非法 CP932：那份第三方动作见证 （数量按政策移除））就留原字节。
// 「内存代价」因此只落在真正需要的记录上：那份第三方动作见证 （数量按政策移除）骨键里 （数量按政策移除）（名字）+ （数量按政策移除）（插值块）。
void keep_raw_fixed_name(const std::uint8_t* field, std::size_t size, std::size_t limit,
                         const std::string& utf8_name, std::vector<std::uint8_t>& raw) {
    const std::vector<std::uint8_t> canonical = canonical_fixed_text_field(utf8_name, limit, size);
    if (canonical.size() == size && std::memcmp(canonical.data(), field, size) == 0) return;
    raw.assign(field, field + size);
}

constexpr std::size_t kBoneKeyStride = 111;        // 15 名字 + 4 帧 + 12 平移 + 16 旋转 + 64 插值
constexpr std::size_t kBoneInterpolationSize = 64;
constexpr std::size_t kMorphKeyStride = 23;        // 15 名字 + 4 帧 + 4 权重
constexpr std::size_t kCameraKeyStride = 61;       // 4 帧 + 4 距离 + 12 位置 + 12 旋转 + 24 插值 + 4 视野角 + 1 投影
constexpr std::size_t kLightKeyStride = 28;        // 4 帧 + 12 颜色 + 12 位置
constexpr std::size_t kSelfShadowKeyStride = 9;    // 4 帧 + 1 模式 + 4 距离
constexpr std::size_t kIkRecordStride = 9;         // 4 帧 + 1 visible + 4 计数（后面才是逐条 20+1）
constexpr std::size_t kIkEnableStride = 21;        // 20 名字 + 1 开/关

// 字节游标：**每个字段都先问「真的还在文件里吗」**（nanoem 对畸形数据没有失败保护，见 ADR-0002 修订）。
struct VmdCursor {
    const std::uint8_t* data = nullptr;
    std::size_t size = 0;
    std::size_t offset = 0;
    std::string error;

    bool need(std::size_t n, const char* what) {
        if (offset + n <= size) return true;
        if (error.empty()) {
            error = std::string("the file ends inside ") + what + " (offset " + std::to_string(offset) + ", " +
                    std::to_string(n) + " bytes needed, " + std::to_string(size - offset) + " left)";
        }
        return false;
    }
    std::uint8_t u8() {
        if (!need(1, "a byte")) return 0;
        return data[offset++];
    }
    std::uint32_t u32() {
        if (!need(4, "a 32 bit field")) return 0;
        std::uint32_t v = 0;
        for (int i = 0; i < 4; ++i) {
            v |= static_cast<std::uint32_t>(data[offset + static_cast<std::size_t>(i)]) << (8 * i);
        }
        offset += 4;
        return v;
    }
    std::int32_t i32() { return static_cast<std::int32_t>(u32()); }
    float f32() {
        const std::uint32_t bits = u32();
        float v = 0.0f;
        std::memcpy(&v, &bits, sizeof(v));
        return v;
    }
    void vec3(float* out) {
        for (int i = 0; i < 3; ++i) out[i] = f32();
    }
    void vec4(float* out) {
        for (int i = 0; i < 4; ++i) out[i] = f32();
    }
    std::string fixed(std::size_t n) {
        if (!need(n, "a fixed size text field")) return std::string();
        const std::string text = read_fixed_text(data + offset, n);
        offset += n;
        return text;
    }
    // 「那么多条真的放得下吗」。绝不为一份声称有一亿条键的文件分配内存，也绝不越界读。
    bool fits(std::size_t stride, const char* what, std::int32_t declared) {
        if (declared < 0) {
            if (error.empty()) error = std::string("the declared ") + what + " count is negative";
            return false;
        }
        const std::size_t n = static_cast<std::size_t>(declared);
        if (n != 0 && stride > (size - offset) / n) {
            if (error.empty()) {
                error = "the declared " + std::to_string(declared) + " " + what + " records (" +
                        std::to_string(n * stride) + " bytes) do not fit in the " + std::to_string(size - offset) +
                        " bytes left";
            }
            return false;
        }
        return true;
    }
    // 段头的计数（读 4 字节）+ 上面的放得下检查。
    bool count(std::size_t stride, const char* what, std::int32_t& out_count) {
        out_count = i32();
        return fits(stride, what, out_count);
    }
};

// 把一条骨键的 64 字节插值块按**真实布局**（通道 c 的 16c + {0,4,8,12}）解成 4 条曲线。
// 与写侧 put_bone_interpolation 互为逆（两个方向互相独立、且与真实产物 那份第三方动作见证 逐字节对齐）。
void read_bone_interpolation(const std::uint8_t* block, VmdBezier curve[4]) {
    for (int ch = 0; ch < 4; ++ch) {
        const std::uint8_t* values = block + static_cast<std::size_t>(ch) * 16;
        curve[ch].x1 = values[0];
        curve[ch].y1 = values[4];
        curve[ch].x2 = values[8];
        curve[ch].y2 = values[12];
    }
}

// 相机键的 24 字节块：6 组连续 4 字节，组内序 (x1, x2, y1, y2)（票 24）。
// 与写侧 put_camera_interpolation 互为逆。
void read_camera_interpolation(const std::uint8_t* block, VmdBezier curve[6]) {
    for (int ch = 0; ch < 6; ++ch) {
        const std::uint8_t* values = block + static_cast<std::size_t>(ch) * 4;
        curve[ch].x1 = values[0];
        curve[ch].x2 = values[1];
        curve[ch].y1 = values[2];
        curve[ch].y2 = values[3];
    }
}

}  // namespace

bool parse_vmd_bytes(const std::uint8_t* data, std::size_t size, VmdFile& out, std::string* err,
                     std::vector<std::string>* warnings) {
    const auto fail = [err](const std::string& message) {
        if (err != nullptr) *err = message;
        return false;
    };
    out = VmdFile();
    if (data == nullptr || size < kSignatureSize + kModelNameSize) {
        return fail("file is shorter than a VMD header (" + std::to_string(size) + " bytes, need " +
                    std::to_string(kSignatureSize + kModelNameSize) + ")");
    }
    if (std::memcmp(data, "Vocaloid Motion Data", 20) != 0) {
        return fail("not a VMD file: the 30 byte signature is not 'Vocaloid Motion Data ...'");
    }
    // 版本位：'2' = 0002（写侧唯一的版本），'1' = 旧版 0001（写侧会拒绝，自检会把这件事报出来）。
    out.version = data[24] == '1' ? 1 : 2;

    VmdCursor c;
    c.data = data;
    c.size = size;
    c.offset = kSignatureSize;
    if (!c.need(kModelNameSize, "the model name field")) return fail(c.error);   // 上面已按长度检查过，这里只是取指针
    const std::uint8_t* model_name_field = c.data + c.offset;
    out.model_name = c.fixed(kModelNameSize);
    if (!c.error.empty()) return fail(c.error);
    keep_raw_fixed_name(model_name_field, kModelNameSize, kModelNameSize, out.model_name, out.raw_model_name_field);

    std::int32_t count = 0;
    const auto section_failed = [&]() { return !c.error.empty(); };

    // ---- 骨 ----
    if (!c.count(kBoneKeyStride, "bone keyframe", count)) return fail(c.error);
    out.bone_keys.reserve(static_cast<std::size_t>(count));
    for (std::int32_t i = 0; i < count && !section_failed(); ++i) {
        VmdBoneKey key;
        const std::uint8_t* record = c.data + c.offset;
        key.bone_name = c.fixed(kBoneNameSize);
        keep_raw_fixed_name(record, kBoneNameSize, kBoneNameSize, key.bone_name, key.raw_name_field);
        key.frame = c.u32();
        c.vec3(key.position);
        c.vec4(key.rotation);
        if (!c.need(kBoneInterpolationSize, "a bone interpolation block")) break;
        const std::uint8_t* block = c.data + c.offset;
        read_bone_interpolation(block, key.curve);
        // 票 25：块里那 48 个「非参数」位置上有非规范字节时（真实产物有：那份第三方动作见证 （比率数字按政策移除））原块留着。
        const std::array<std::uint8_t, kBoneInterpolationSize> canonical = canonical_bone_interpolation_block(key.curve);
        if (std::memcmp(canonical.data(), block, canonical.size()) != 0) {
            key.raw_interpolation.assign(block, block + canonical.size());
        }
        c.offset += kBoneInterpolationSize;
        out.bone_keys.push_back(key);
    }
    if (section_failed()) return fail(c.error);

    // ---- 形态 ----
    if (!c.count(kMorphKeyStride, "morph keyframe", count)) return fail(c.error);
    out.morph_keys.reserve(static_cast<std::size_t>(count));
    for (std::int32_t i = 0; i < count && !section_failed(); ++i) {
        VmdMorphKey key;
        const std::uint8_t* record = c.data + c.offset;
        key.morph_name = c.fixed(kBoneNameSize);
        keep_raw_fixed_name(record, kBoneNameSize, kBoneNameSize, key.morph_name, key.raw_name_field);
        key.frame = c.u32();
        key.weight = c.f32();
        out.morph_keys.push_back(key);
    }
    if (section_failed()) return fail(c.error);

    // ---- 相机 ----
    if (!c.count(kCameraKeyStride, "camera keyframe", count)) return fail(c.error);
    out.camera_keys.reserve(static_cast<std::size_t>(count));
    for (std::int32_t i = 0; i < count && !section_failed(); ++i) {
        VmdCameraKey key;
        key.frame = c.u32();
        key.distance = c.f32();
        c.vec3(key.position);
        c.vec3(key.rotation);
        if (!c.need(24, "a camera interpolation block")) break;
        read_camera_interpolation(c.data + c.offset, key.curve);
        c.offset += 24;
        key.fov_degrees = c.i32();
        key.projection = c.u8();
        out.camera_keys.push_back(key);
    }
    if (section_failed()) return fail(c.error);

    // ---- 灯光（内部动作模型没有这一段：只在文件级往返里保留）----
    if (!c.count(kLightKeyStride, "light keyframe", count)) return fail(c.error);
    out.light_keys.reserve(static_cast<std::size_t>(count));
    for (std::int32_t i = 0; i < count && !section_failed(); ++i) {
        VmdLightKey key;
        key.frame = c.u32();
        c.vec3(key.color);
        c.vec3(key.position);
        out.light_keys.push_back(key);
    }
    if (section_failed()) return fail(c.error);

    // ---- 自阴影 ----
    if (!c.count(kSelfShadowKeyStride, "self shadow keyframe", count)) return fail(c.error);
    out.self_shadow_keys.reserve(static_cast<std::size_t>(count));
    for (std::int32_t i = 0; i < count && !section_failed(); ++i) {
        VmdSelfShadowKey key;
        key.frame = c.u32();
        key.mode = c.u8();
        key.distance = c.f32();
        out.self_shadow_keys.push_back(key);
    }
    if (section_failed()) return fail(c.error);

    // ---- 表示枠（IK 开关 + visible）----
    if (!c.count(kIkRecordStride, "ik keyframe", count)) return fail(c.error);
    out.ik_keys.reserve(static_cast<std::size_t>(count));
    for (std::int32_t i = 0; i < count && !section_failed(); ++i) {
        VmdIkKey key;
        key.frame = c.u32();
        key.visible = c.u8() != 0;
        const std::int32_t enables = c.i32();
        if (enables < 0) {
            if (c.error.empty()) c.error = "the declared ik enable count is negative";
            break;
        }
        if (!c.fits(kIkEnableStride, "ik enable", enables)) break;
        key.ik_enables.reserve(static_cast<std::size_t>(enables));
        for (std::int32_t k = 0; k < enables && !section_failed(); ++k) {
            VmdIkEnable entry;
            entry.bone_name = c.fixed(20);   // 15 字节名字 + 5 字节 0（字段共 20 字节）
            entry.enabled = c.u8() != 0;
            key.ik_enables.push_back(entry);
        }
        out.ik_keys.push_back(key);
    }
    if (section_failed()) return fail(c.error);

    if (c.offset != size) {
        return fail("trailing bytes: parsed " + std::to_string(c.offset) + " of " + std::to_string(size) +
                    " bytes: the declared section counts do not add up to the file size (the rest would be silently "
                    "dropped), so we refuse the file");
    }

    // ---- 自检：把刚读到的结构**重新编码**，与输入逐字节比对（与 collapse.baseline 同一条判据：
    //      「未加修改即写出」是**验证**出来的，不是假设出来的）。不一致就如实报出来，绝不假装成功。
    if (warnings != nullptr) {
        std::vector<std::uint8_t> again;
        std::string write_error;
        std::vector<std::string> write_warnings;
        if (!write_vmd_bytes(out, again, &write_error, &write_warnings)) {
            warnings->push_back("cannot re-encode this file (" + write_error + "): 'load then write' is not a byte "
                                "for byte copy of it (VMD version " + std::to_string(out.version) + " is not the one "
                                "this writer produces)");
        } else if (again.size() != size || std::memcmp(again.data(), data, size) != 0) {
            std::size_t at = 0;
            const std::size_t common = again.size() < size ? again.size() : size;
            while (at < common && again[at] == data[at]) ++at;
            warnings->push_back("re-encoding this file gives " + std::to_string(again.size()) + " bytes against the "
                                "source file's " + std::to_string(size) + " and the first difference is at byte " +
                                std::to_string(at) + ": 'load then write' is NOT byte for byte here. The 64 byte bone "
                                "interpolation block, the fixed name fields and the model name field are carried "
                                "verbatim (ticket 25), so what is left is: the VMD version (0001 is not the one this "
                                "writer produces) and a non 0/1 visible/enabled byte in the model section, which the "
                                "internal representation keeps as a bool and can therefore only write back as 0/1");
        }
    }
    return true;
}

bool read_vmd_file(const std::string& path, VmdFile& out, std::string* err, std::vector<std::string>* warnings) {
    std::ifstream file(std::filesystem::path(utf8_to_wide(path)), std::ios::binary);
    if (!file) {
        if (err != nullptr) *err = "cannot open for reading: " + path;
        return false;
    }
    file.seekg(0, std::ios::end);
    const std::streamoff length = file.tellg();
    file.seekg(0, std::ios::beg);
    if (length < 0) {
        if (err != nullptr) *err = "cannot measure the size of " + path;
        return false;
    }
    std::vector<std::uint8_t> bytes(static_cast<std::size_t>(length));
    if (length > 0) file.read(reinterpret_cast<char*>(bytes.data()), length);
    if (!file) {
        if (err != nullptr) *err = "read failed: " + path;
        return false;
    }
    return parse_vmd_bytes(bytes.data(), bytes.size(), out, err, warnings);
}

}  // namespace io
}  // namespace mmdm
