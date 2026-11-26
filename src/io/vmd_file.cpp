#include "io/vmd_file.h"

#include "core/path_text.h"
#include "core/text_builder.h"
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

namespace {

const char kSignature[kVmdSignatureSize] = "Vocaloid Motion Data 0002";

void put_signature(ByteSink &out, int version) {
    if (version != 2) {
        out.bytes(kSignature, kVmdSignatureSize);
        return;
    }
    out.bytes(kSignature, kVmdSignatureSize);
}

void put_bone_interpolation(ByteSink &out, const VmdBezier curve[4]) {
    const std::array<std::uint8_t, kVmdBoneInterpolationSize> block = canonical_bone_interpolation_block(curve);
    for (std::size_t i = 0; i < block.size(); ++i)
        out.u8(block[i]);
}

// 真实 MMD v9.32 的线性相机曲线字节是 14 6b 14 6b，按 (x1,x2,y1,y2) 读；顺序写反会得到 14 14 6b 6b，MMD 读到的曲线就不是线性。

void put_camera_interpolation(ByteSink &out, const VmdBezier curve[6]) {
    for (int i = 0; i < 6; ++i) {
        out.u8(curve[i].x1);
        out.u8(curve[i].x2);
        out.u8(curve[i].y1);
        out.u8(curve[i].y2);
    }
}

void note_truncation(std::vector<std::string> *warnings, const char *field, const std::string &name, std::size_t limit,
                     std::size_t bytes) {
    if (warnings == nullptr || bytes <= limit)
        return;
    const std::size_t kept = cp932_prefix_bytes(utf8_to_ansi(name), limit);
    char buf[320];
    std::snprintf(buf, sizeof(buf),
                  "%s: name is %zu CP932 bytes (> the %zu byte field), kept %zu bytes up to a character "
                  "boundary and dropped %zu bytes%s: %s",
                  field, bytes, limit, kept, bytes - kept,
                  kept < limit ? " (the next CP932 character is 2 bytes and did not fit)" : "", name.c_str());
    warnings->push_back(buf);
}

}

std::vector<std::uint8_t> canonical_fixed_text_field(const std::string &utf8, std::size_t limit,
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
        for (int c = 0; c < 16; ++c)
            out[static_cast<std::size_t>(r * 16 + c)] = rows[r][c];
    return out;
}

std::string vmd_bone_name_bytes(const std::string &utf8_name) {
    const std::string code = utf8_to_ansi(utf8_name);
    if (code.size() <= kVmdNameFieldSize)
        return code;
    return code.substr(0, cp932_prefix_bytes(code, kVmdNameFieldSize));
}

bool write_vmd_bytes(const VmdFile &motion, std::vector<std::uint8_t> &out, std::string *err,
                     std::vector<std::string> *warnings) {
    auto fail = [&](const std::string &message) {
        if (err != nullptr)
            *err = message;
        return false;
    };
    if (motion.version != 2)
        return fail("VMD version must be 2 (\"Vocaloid Motion Data 0002\")");

    ByteSink sink;
    put_signature(sink, motion.version);
    {
        const std::string model_code = utf8_to_ansi(motion.model_name);
        note_truncation(warnings, "model name", motion.model_name, kVmdModelNameFieldSize, model_code.size());
        put_fixed_text(sink, motion.model_name, kVmdModelNameFieldSize, kVmdModelNameFieldSize);
    }

    sink.i32(static_cast<std::int32_t>(motion.bone_keys.size()));
    for (const VmdBoneKey &key : motion.bone_keys) {
        const std::string name = utf8_to_ansi(key.bone_name);
        note_truncation(warnings, "bone name", key.bone_name, kVmdNameFieldSize, name.size());
        if (key.raw_name_field.size() == kVmdNameFieldSize) {
            sink.bytes(key.raw_name_field.data(), kVmdNameFieldSize);
        } else {
            put_fixed_text(sink, key.bone_name, kVmdNameFieldSize, kVmdNameFieldSize);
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
    for (const VmdMorphKey &key : motion.morph_keys) {
        const std::string name = utf8_to_ansi(key.morph_name);
        note_truncation(warnings, "morph name", key.morph_name, kVmdNameFieldSize, name.size());
        if (key.raw_name_field.size() == kVmdNameFieldSize) {
            sink.bytes(key.raw_name_field.data(), kVmdNameFieldSize);
        } else {
            put_fixed_text(sink, key.morph_name, kVmdNameFieldSize, kVmdNameFieldSize);
        }
        sink.u32(key.frame);
        sink.f32(key.weight);
    }

    sink.i32(static_cast<std::int32_t>(motion.camera_keys.size()));
    for (const VmdCameraKey &key : motion.camera_keys) {
        sink.u32(key.frame);
        sink.f32(key.distance);
        sink.vec3(key.position);
        sink.vec3(key.rotation);
        put_camera_interpolation(sink, key.curve);
        sink.i32(key.fov_degrees);
        sink.u8(key.projection);
    }

    sink.i32(static_cast<std::int32_t>(motion.light_keys.size()));
    for (const VmdLightKey &key : motion.light_keys) {
        sink.u32(key.frame);
        sink.vec3(key.color);
        sink.vec3(key.position);
    }

    sink.i32(static_cast<std::int32_t>(motion.self_shadow_keys.size()));
    for (const VmdSelfShadowKey &key : motion.self_shadow_keys) {
        sink.u32(key.frame);
        sink.u8(key.mode);
        sink.f32(key.distance);
    }

    sink.i32(static_cast<std::int32_t>(motion.ik_keys.size()));
    for (const VmdIkKey &key : motion.ik_keys) {
        sink.u32(key.frame);
        sink.u8(key.visible ? 1 : 0);
        sink.i32(static_cast<std::int32_t>(key.ik_enables.size()));
        for (const VmdIkEnable &entry : key.ik_enables) {
            const std::string name = utf8_to_ansi(entry.bone_name);
            note_truncation(warnings, "ik name", entry.bone_name, kVmdIkNameFieldSize, name.size());
            put_fixed_text(sink, entry.bone_name, kVmdIkNameFieldSize, kVmdIkNameFieldSize);
            sink.u8(entry.enabled ? 1 : 0);
        }
    }

    out.assign(sink.data().begin(), sink.data().end());
    return true;
}

bool write_vmd(const std::string &path, const VmdFile &motion, std::string *err, std::vector<std::string> *warnings) {
    std::vector<std::uint8_t> bytes;
    if (!write_vmd_bytes(motion, bytes, err, warnings))
        return false;
    std::ofstream file(from_utf8(path), std::ios::binary | std::ios::trunc);
    if (!file) {
        if (err != nullptr)
            *err = TextBuilder().literal("cannot open for writing: ").literal(path).take();
        return false;
    }
    if (!bytes.empty())
        file.write(reinterpret_cast<const char *>(bytes.data()), std::streamsize(bytes.size()));
    file.close();
    if (!file) {
        if (err != nullptr)
            *err = TextBuilder().literal("write failed: ").literal(path).take();
        return false;
    }
    return true;
}

namespace {

std::string read_fixed_text(const std::uint8_t *data, std::size_t size) {
    return ansi_to_utf8(std::string(reinterpret_cast<const char *>(data), size));
}

void keep_raw_fixed_name(const std::uint8_t *field, std::size_t size, std::size_t limit, const std::string &utf8_name,
                         std::vector<std::uint8_t> &raw) {
    const std::vector<std::uint8_t> canonical = canonical_fixed_text_field(utf8_name, limit, size);
    if (canonical.size() == size && std::memcmp(canonical.data(), field, size) == 0)
        return;
    raw.assign(field, field + size);
}

constexpr std::size_t kBoneKeyStride = 111;
constexpr std::size_t kMorphKeyStride = 23;
constexpr std::size_t kCameraKeyStride = 61;
constexpr std::size_t kLightKeyStride = 28;
constexpr std::size_t kSelfShadowKeyStride = 9;
constexpr std::size_t kIkRecordStride = 9;
constexpr std::size_t kIkEnableStride = 21;

struct VmdCursor {
    const std::uint8_t *data = nullptr;
    std::size_t size = 0;
    std::size_t offset = 0;
    std::string error;

    bool need(std::size_t n, const char *what) {
        if (offset + n <= size)
            return true;
        if (error.empty()) {
            error = TextBuilder()
                        .literal("the file ends inside ")
                        .literal(what)
                        .literal(" (offset ")
                        .integer(static_cast<long long>(offset))
                        .literal(", ")
                        .integer(static_cast<long long>(n))
                        .literal(" bytes needed, ")
                        .integer(static_cast<long long>(size - offset))
                        .literal(" left)")
                        .take();
        }
        return false;
    }
    std::uint8_t u8() {
        if (!need(1, "a byte"))
            return 0;
        return data[offset++];
    }
    std::uint32_t u32() {
        if (!need(4, "a 32 bit field"))
            return 0;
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
    void vec3(float *out) {
        for (int i = 0; i < 3; ++i)
            out[i] = f32();
    }
    void vec4(float *out) {
        for (int i = 0; i < 4; ++i)
            out[i] = f32();
    }
    std::string fixed(std::size_t n) {
        if (!need(n, "a fixed size text field"))
            return std::string();
        const std::string text = read_fixed_text(data + offset, n);
        offset += n;
        return text;
    }
    bool fits(std::size_t stride, const char *what, std::int32_t declared) {
        if (declared < 0) {
            if (error.empty())
                error = TextBuilder().literal("the declared ").literal(what).literal(" count is negative").take();
            return false;
        }
        const std::size_t n = static_cast<std::size_t>(declared);
        if (n != 0 && stride > (size - offset) / n) {
            if (error.empty()) {
                error = TextBuilder()
                            .literal("the declared ")
                            .integer(static_cast<long long>(declared))
                            .literal(" ")
                            .literal(what)
                            .literal(" records (")
                            .integer(static_cast<long long>(n * stride))
                            .literal(" bytes) do not fit in the ")
                            .integer(static_cast<long long>(size - offset))
                            .literal(" bytes left")
                            .take();
            }
            return false;
        }
        return true;
    }
    bool count(std::size_t stride, const char *what, std::int32_t &out_count) {
        out_count = i32();
        return fits(stride, what, out_count);
    }
};

void read_bone_interpolation(const std::uint8_t *block, VmdBezier curve[4]) {
    for (int ch = 0; ch < 4; ++ch) {
        const std::uint8_t *values = block + static_cast<std::size_t>(ch) * 16;
        curve[ch].x1 = values[0];
        curve[ch].y1 = values[4];
        curve[ch].x2 = values[8];
        curve[ch].y2 = values[12];
    }
}

void read_camera_interpolation(const std::uint8_t *block, VmdBezier curve[6]) {
    for (int ch = 0; ch < 6; ++ch) {
        const std::uint8_t *values = block + static_cast<std::size_t>(ch) * 4;
        curve[ch].x1 = values[0];
        curve[ch].x2 = values[1];
        curve[ch].y1 = values[2];
        curve[ch].y2 = values[3];
    }
}

}

bool parse_vmd_bytes(const std::uint8_t *data, std::size_t size, VmdFile &out, std::string *err,
                     std::vector<std::string> *warnings) {
    const auto fail = [err](const std::string &message) {
        if (err != nullptr)
            *err = message;
        return false;
    };
    out = VmdFile();
    if (data == nullptr || size < kVmdSignatureSize + kVmdModelNameFieldSize) {
        return fail(TextBuilder()
                        .literal("file is shorter than a VMD header (")
                        .integer(static_cast<long long>(size))
                        .literal(" bytes, need ")
                        .integer(static_cast<long long>(kVmdSignatureSize + kVmdModelNameFieldSize))
                        .literal(")")
                        .take());
    }
    if (std::memcmp(data, "Vocaloid Motion Data", 20) != 0) {
        return fail("not a VMD file: the 30 byte signature is not 'Vocaloid Motion Data ...'");
    }
    out.version = data[24] == '1' ? 1 : 2;

    VmdCursor c;
    c.data = data;
    c.size = size;
    c.offset = kVmdSignatureSize;
    if (!c.need(kVmdModelNameFieldSize, "the model name field"))
        return fail(c.error);
    out.model_name = c.fixed(kVmdModelNameFieldSize);
    if (!c.error.empty())
        return fail(c.error);

    std::int32_t count = 0;
    const auto section_failed = [&]() { return !c.error.empty(); };

    if (!c.count(kBoneKeyStride, "bone keyframe", count))
        return fail(c.error);
    out.bone_keys.reserve(static_cast<std::size_t>(count));
    for (std::int32_t i = 0; i < count && !section_failed(); ++i) {
        VmdBoneKey key;
        const std::uint8_t *record = c.data + c.offset;
        key.bone_name = c.fixed(kVmdNameFieldSize);
        keep_raw_fixed_name(record, kVmdNameFieldSize, kVmdNameFieldSize, key.bone_name, key.raw_name_field);
        key.frame = c.u32();
        c.vec3(key.position);
        c.vec4(key.rotation);
        if (!c.need(kVmdBoneInterpolationSize, "a bone interpolation block"))
            break;
        const std::uint8_t *block = c.data + c.offset;
        read_bone_interpolation(block, key.curve);
        const std::array<std::uint8_t, kVmdBoneInterpolationSize> canonical =
            canonical_bone_interpolation_block(key.curve);
        if (std::memcmp(canonical.data(), block, canonical.size()) != 0) {
            key.raw_interpolation.assign(block, block + canonical.size());
        }
        c.offset += kVmdBoneInterpolationSize;
        out.bone_keys.push_back(key);
    }
    if (section_failed())
        return fail(c.error);

    if (!c.count(kMorphKeyStride, "morph keyframe", count))
        return fail(c.error);
    out.morph_keys.reserve(static_cast<std::size_t>(count));
    for (std::int32_t i = 0; i < count && !section_failed(); ++i) {
        VmdMorphKey key;
        const std::uint8_t *record = c.data + c.offset;
        key.morph_name = c.fixed(kVmdNameFieldSize);
        keep_raw_fixed_name(record, kVmdNameFieldSize, kVmdNameFieldSize, key.morph_name, key.raw_name_field);
        key.frame = c.u32();
        key.weight = c.f32();
        out.morph_keys.push_back(key);
    }
    if (section_failed())
        return fail(c.error);

    if (!c.count(kCameraKeyStride, "camera keyframe", count))
        return fail(c.error);
    out.camera_keys.reserve(static_cast<std::size_t>(count));
    for (std::int32_t i = 0; i < count && !section_failed(); ++i) {
        VmdCameraKey key;
        key.frame = c.u32();
        key.distance = c.f32();
        c.vec3(key.position);
        c.vec3(key.rotation);
        if (!c.need(24, "a camera interpolation block"))
            break;
        read_camera_interpolation(c.data + c.offset, key.curve);
        c.offset += 24;
        key.fov_degrees = c.i32();
        key.projection = c.u8();
        out.camera_keys.push_back(key);
    }
    if (section_failed())
        return fail(c.error);

    if (!c.count(kLightKeyStride, "light keyframe", count))
        return fail(c.error);
    out.light_keys.reserve(static_cast<std::size_t>(count));
    for (std::int32_t i = 0; i < count && !section_failed(); ++i) {
        VmdLightKey key;
        key.frame = c.u32();
        c.vec3(key.color);
        c.vec3(key.position);
        out.light_keys.push_back(key);
    }
    if (section_failed())
        return fail(c.error);

    if (!c.count(kSelfShadowKeyStride, "self shadow keyframe", count))
        return fail(c.error);
    out.self_shadow_keys.reserve(static_cast<std::size_t>(count));
    for (std::int32_t i = 0; i < count && !section_failed(); ++i) {
        VmdSelfShadowKey key;
        key.frame = c.u32();
        key.mode = c.u8();
        key.distance = c.f32();
        out.self_shadow_keys.push_back(key);
    }
    if (section_failed())
        return fail(c.error);

    if (!c.count(kIkRecordStride, "ik keyframe", count))
        return fail(c.error);
    out.ik_keys.reserve(static_cast<std::size_t>(count));
    for (std::int32_t i = 0; i < count && !section_failed(); ++i) {
        VmdIkKey key;
        key.frame = c.u32();
        key.visible = c.u8() != 0;
        const std::int32_t enables = c.i32();
        if (enables < 0) {
            if (c.error.empty())
                c.error = "the declared ik enable count is negative";
            break;
        }
        if (!c.fits(kIkEnableStride, "ik enable", enables))
            break;
        key.ik_enables.reserve(static_cast<std::size_t>(enables));
        for (std::int32_t k = 0; k < enables && !section_failed(); ++k) {
            VmdIkEnable entry;
            entry.bone_name = c.fixed(kVmdIkNameFieldSize);
            entry.enabled = c.u8() != 0;
            key.ik_enables.push_back(entry);
        }
        out.ik_keys.push_back(key);
    }
    if (section_failed())
        return fail(c.error);

    if (c.offset != size) {
        return fail(TextBuilder()
                        .literal("trailing bytes: parsed ")
                        .integer(static_cast<long long>(c.offset))
                        .literal(" of ")
                        .integer(static_cast<long long>(size))
                        .literal(" bytes: the declared section counts do not add up to the file size (the rest "
                                 "would be silently dropped), so we refuse the file")
                        .take());
    }

    if (warnings != nullptr) {
        std::vector<std::uint8_t> again;
        std::string write_error;
        std::vector<std::string> write_warnings;
        if (!write_vmd_bytes(out, again, &write_error, &write_warnings)) {
            warnings->push_back(TextBuilder()
                                    .literal("cannot re-encode this file (")
                                    .literal(write_error)
                                    .literal("): 'load then write' is not a byte for byte copy of it (VMD version ")
                                    .integer(static_cast<long long>(out.version))
                                    .literal(" is not the one this writer produces)")
                                    .take());
        } else if (again.size() != size || std::memcmp(again.data(), data, size) != 0) {
            std::size_t at = 0;
            const std::size_t common = again.size() < size ? again.size() : size;
            while (at < common && again[at] == data[at])
                ++at;
            warnings->push_back(
                TextBuilder()
                    .literal("re-encoding this file gives ")
                    .integer(static_cast<long long>(again.size()))
                    .literal(" bytes against the source file's ")
                    .integer(static_cast<long long>(size))
                    .literal(" and the first difference is at byte ")
                    .integer(static_cast<long long>(at))
                    .literal(": 'load then write' is NOT byte for byte here. The 64 byte bone interpolation block, "
                             "the fixed name fields and the model name field are carried verbatim (ticket 25), so "
                             "what is left is: the VMD version (0001 is not the one this writer produces) and a non "
                             "0/1 visible/enabled byte in the model section, which the internal representation keeps "
                             "as a bool and can therefore only write back as 0/1")
                    .take());
        }
    }
    return true;
}

bool read_vmd_file(const std::string &path, VmdFile &out, std::string *err, std::vector<std::string> *warnings) {
    std::ifstream file(from_utf8(path), std::ios::binary);
    if (!file) {
        if (err != nullptr)
            *err = TextBuilder().literal("cannot open for reading: ").literal(path).take();
        return false;
    }
    file.seekg(0, std::ios::end);
    const std::streamoff length = file.tellg();
    file.seekg(0, std::ios::beg);
    if (length < 0) {
        if (err != nullptr)
            *err = TextBuilder().literal("cannot measure the size of ").literal(path).take();
        return false;
    }
    std::vector<std::uint8_t> bytes(static_cast<std::size_t>(length));
    if (length > 0)
        file.read(reinterpret_cast<char *>(bytes.data()), length);
    if (!file) {
        if (err != nullptr)
            *err = TextBuilder().literal("read failed: ").literal(path).take();
        return false;
    }
    return parse_vmd_bytes(bytes.data(), bytes.size(), out, err, warnings);
}

}
}
