#include "io/vmd_file.h"

#include "io/byte_sink.h"
#include "io/text_encoding.h"

#include <cstdio>
#include <filesystem>
#include <fstream>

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
//   - 真实 MMD 产物 .dsh/ground/tok.vmd 的默认块（2028 个键逐字节比对）
// 完全一致；默认曲线（各通道 20,20,107,107）能逐字节复现真实产物的块。
void put_bone_interpolation(ByteSink& out, const VmdBezier curve[4]) {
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
    for (int r = 0; r < 4; ++r)
        for (int c = 0; c < 16; ++c) out.u8(rows[r][c]);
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
        put_fixed_text(sink, motion.model_name, kModelNameSize, kModelNameSize);
    }

    sink.i32(static_cast<std::int32_t>(motion.bone_keys.size()));
    for (const VmdBoneKey& key : motion.bone_keys) {
        const std::string name = utf8_to_ansi(key.bone_name);
        note_truncation(warnings, "bone name", key.bone_name, kBoneNameSize, name.size());
        put_fixed_text(sink, key.bone_name, kBoneNameSize, kBoneNameSize);
        sink.u32(key.frame);
        sink.vec3(key.position);
        sink.vec4(key.rotation);
        put_bone_interpolation(sink, key.curve);
    }

    sink.i32(static_cast<std::int32_t>(motion.morph_keys.size()));
    for (const VmdMorphKey& key : motion.morph_keys) {
        const std::string name = utf8_to_ansi(key.morph_name);
        note_truncation(warnings, "morph name", key.morph_name, kBoneNameSize, name.size());
        put_fixed_text(sink, key.morph_name, kBoneNameSize, kBoneNameSize);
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

    // 自阴影数据：本工具不产生，写 0 条（字段仍然存在）。
    sink.i32(0);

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

}  // namespace io
}  // namespace mmdm
