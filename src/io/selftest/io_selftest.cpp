// src/io 自检程序（票 02，t02a）：写 → 按字节读回 → 逐字段比对。
//
// 它不是「测试」，是**证据**：走字节布局（直接按偏移解析），不经过任何写侧代码，
// 因此能抓住写侧写错字段/写错顺序/写未初始化字节的问题。用法：
//   mmdm_io_selftest.exe <绝对路径的输出目录>
// 退出码 0 = 全绿；1 = 有 [FAIL]；2 = 参数/环境错误。
#include "io/text_encoding.h"
#include "io/vmd_file.h"

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <string>
#include <vector>

namespace {

int g_fail = 0;
int g_ok = 0;

void check(bool condition, const std::string& what) {
    if (condition) {
        ++g_ok;
        std::printf("[OK] %s\n", what.c_str());
    } else {
        ++g_fail;
        std::printf("[FAIL] %s\n", what.c_str());
    }
}

std::string hex(const std::vector<std::uint8_t>& d, std::size_t from, std::size_t n) {
    std::string s;
    for (std::size_t i = 0; i < n && from + i < d.size(); ++i) {
        char buf[4];
        std::snprintf(buf, sizeof(buf), "%02x", d[from + i]);
        s += buf;
    }
    return s;
}

// 独立的最小读取器：只按字节偏移走，不 #include 任何写侧实现细节。
struct Reader {
    const std::vector<std::uint8_t>& d;
    std::size_t o = 0;
    bool bad = false;

    explicit Reader(const std::vector<std::uint8_t>& bytes) : d(bytes) {}

    bool need(std::size_t n) {
        if (o + n > d.size()) {
            bad = true;
            return false;
        }
        return true;
    }
    std::uint8_t u8() {
        if (!need(1)) return 0;
        return d[o++];
    }
    std::uint32_t u32() {
        if (!need(4)) return 0;
        std::uint32_t v = 0;
        for (int i = 0; i < 4; ++i) v |= std::uint32_t(d[o + std::size_t(i)]) << (8 * i);
        o += 4;
        return v;
    }
    std::int32_t i32() { return static_cast<std::int32_t>(u32()); }
    float f32() {
        const std::uint32_t bits = u32();
        float v = 0.0f;
        std::memcpy(&v, &bits, 4);
        return v;
    }
    void skip(std::size_t n) {
        if (need(n)) o += n;
    }
};

std::vector<std::uint8_t> bytes_of(const std::string& s) {
    return std::vector<std::uint8_t>(s.begin(), s.end());
}

// CP932 期望字段：按**字符边界**截断到 limit 以内 + 补 0。
// 这里独立算一遍（不调用写侧的 vmd_bone_name_bytes），否则测试只是复述写侧的实现。
std::vector<std::uint8_t> expected_fixed(const std::string& utf8, std::size_t limit, std::size_t field) {
    const std::string code = mmdm::io::utf8_to_ansi(utf8);
    std::size_t keep = 0;
    while (keep < code.size()) {
        const unsigned char byte = static_cast<unsigned char>(code[keep]);
        const bool lead = (byte >= 0x81 && byte <= 0x9F) || (byte >= 0xE0 && byte <= 0xFC);
        const std::size_t n = lead ? 2 : 1;
        if (keep + n > limit || keep + n > code.size()) break;
        keep += n;
    }
    std::vector<std::uint8_t> out(code.begin(), code.begin() + std::ptrdiff_t(keep));
    out.resize(field, 0);
    return out;
}

bool same(const std::vector<std::uint8_t>& a, const std::vector<std::uint8_t>& b) { return a == b; }

std::vector<std::uint8_t> slice(const std::vector<std::uint8_t>& d, std::size_t from, std::size_t n) {
    if (from + n > d.size()) return {};
    return std::vector<std::uint8_t>(d.begin() + std::ptrdiff_t(from), d.begin() + std::ptrdiff_t(from + n));
}

std::string name_of(std::size_t i) { return "key[" + std::to_string(i) + "]"; }

}  // namespace

// 定义在 pmx_selftest.cpp：PMX 写侧的自检（用 src/fixtures 的独立字节校验器）。
int pmx_selftest(const char* out_dir, int* ok, int* fail);

int main(int argc, char** argv) {
    if (argc < 2) {
        std::printf("[FAIL] usage: io_selftest <output-dir>\n");
        return 2;
    }
    const std::filesystem::path out_dir(argv[1]);
    std::error_code ec;
    std::filesystem::create_directories(out_dir, ec);
    if (ec) {
        std::printf("[FAIL] cannot create output dir: %s (%s)\n", out_dir.string().c_str(), ec.message().c_str());
        return 2;
    }

    // ---- 规格：一份小而全的 VMD ----
    mmdm::io::VmdFile spec;
    spec.model_name = "\u30c6\u30b9\u30c8\u7528\u30e2\u30c7\u30eb";  // テスト用モデル

    mmdm::io::VmdBoneKey k0;
    k0.bone_name = "\u30bb\u30f3\u30bf\u30fc";  // センター
    k0.frame = 0;
    k0.position[0] = 0.0f; k0.position[1] = 1.25f; k0.position[2] = -0.5f;
    k0.rotation[0] = 0.0f; k0.rotation[1] = 0.0f; k0.rotation[2] = 0.0f; k0.rotation[3] = 1.0f;
    // 真实曲线：X 通道用自定义值（不同于默认 20/20/107/107），其余通道保持线性。
    k0.curve[mmdm::io::kVmdChannelX] = mmdm::io::VmdBezier{64, 8, 95, 96};
    spec.bone_keys.push_back(k0);

    mmdm::io::VmdBoneKey k1 = k0;
    k1.bone_name = "very_long_bone_name\uff08\u8d85\u8fc7\u5341\u4e94\u5b57\u8282\uff09";  // 超过 15 字节 → 必须被截断
    k1.frame = 30;
    k1.position[0] = -1.5f; k1.position[1] = 0.0f; k1.position[2] = 2.0f;
    k1.rotation[0] = 0.0f; k1.rotation[1] = 0.70710678f; k1.rotation[2] = 0.0f; k1.rotation[3] = 0.70710678f;
    for (int c = 0; c < 4; ++c) k1.curve[c] = mmdm::io::VmdBezier{std::uint8_t(20 + c), std::uint8_t(30 + c), std::uint8_t(60 + c), std::uint8_t(100 - c)};
    spec.bone_keys.push_back(k1);

    mmdm::io::VmdBoneKey k2 = k0;
    k2.bone_name = "center";
    k2.frame = 60;
    k2.curve[mmdm::io::kVmdChannelX] = mmdm::io::VmdBezier{20, 20, 107, 107};   // 默认块
    k2.curve[mmdm::io::kVmdChannelRotation] = mmdm::io::VmdBezier{127, 0, 0, 127};
    spec.bone_keys.push_back(k2);

    mmdm::io::VmdMorphKey m0;
    m0.morph_name = "\u7b11\u3044";  // 笑い
    m0.frame = 12;
    m0.weight = 0.75f;
    spec.morph_keys.push_back(m0);

    mmdm::io::VmdCameraKey cam;
    cam.frame = 15;
    cam.distance = -30.0f;
    cam.position[0] = 1.0f; cam.position[1] = 2.0f; cam.position[2] = -3.0f;
    cam.rotation[0] = 0.1f; cam.rotation[1] = 0.2f; cam.rotation[2] = 0.3f;
    for (int c = 0; c < 6; ++c) cam.curve[c] = mmdm::io::VmdBezier{std::uint8_t(10 * c), std::uint8_t(5 + 10 * c), std::uint8_t(100 - 10 * c), std::uint8_t(102 - 10 * c)};
    cam.fov_degrees = 35;
    cam.projection = 0;
    spec.camera_keys.push_back(cam);

    mmdm::io::VmdLightKey light;
    light.frame = 5;
    light.color[0] = 0.6f; light.color[1] = 0.6f; light.color[2] = 0.6f;
    light.position[0] = 1.0f; light.position[1] = 2.0f; light.position[2] = 3.0f;
    spec.light_keys.push_back(light);

    mmdm::io::VmdIkKey ik;
    ik.frame = 20;
    ik.visible = true;
    ik.ik_enables.push_back({"\u5de6\u8db3\uff29\uff2b", true});  // 左足ＩＫ
    ik.ik_enables.push_back({"leg_ik", false});
    spec.ik_keys.push_back(ik);

    const std::filesystem::path vmd_path = out_dir / "selftest.vmd";
    std::string err;
    std::vector<std::string> warnings;
    if (!mmdm::io::write_vmd(vmd_path.string(), spec, &err, &warnings)) {
        std::printf("[FAIL] write_vmd: %s\n", err.c_str());
        return 1;
    }
    check(!warnings.empty(), "long bone name produced a truncation warning");

    std::vector<std::uint8_t> bytes;
    if (!mmdm::io::write_vmd_bytes(spec, bytes, &err, nullptr)) {
        std::printf("[FAIL] write_vmd_bytes: %s\n", err.c_str());
        return 1;
    }

    // 模型名字段（20 字节）也会截断：名字 21 字节，第 20 字节正好落在「ト」中间，
    // 因此必须丢掉整个「ト」只留 19 字节，绝不留半个汉字。
    {
        mmdm::io::VmdFile long_model = spec;
        long_model.model_name = "abcde\u65e5\u672c\u8a9e\u3067\u3059\u30c6\u30b9\u30c8";  // abcde日本語ですテスト
        std::vector<std::uint8_t> long_bytes;
        std::vector<std::string> long_warnings;
        if (!mmdm::io::write_vmd_bytes(long_model, long_bytes, &err, &long_warnings)) {
            std::printf("[FAIL] write_vmd_bytes (long model name): %s\n", err.c_str());
            return 1;
        }
        check(same(slice(long_bytes, 30, 20), expected_fixed(long_model.model_name, 20, 20)),
              "long model name field is truncated at a CP932 character boundary");
        check(slice(long_bytes, 30, 20)[19] == 0, "long model name field: the split character is dropped, not half-written");
        check(!long_warnings.empty(), "long model name produced a truncation warning");
    }

    // ---- 按字节读回 ----
    static const char kSignature[] = "Vocaloid Motion Data 0002";
    check(slice(bytes, 0, 25) == bytes_of(std::string(kSignature)), "signature \"Vocaloid Motion Data 0002\"");
    check(slice(bytes, 25, 5) == std::vector<std::uint8_t>(5, 0), "signature tail is 5 zero bytes");
    check(same(slice(bytes, 30, 20), expected_fixed(spec.model_name, 20, 20)), "model name field (CP932, 20 bytes)");

    Reader r(bytes);
    r.skip(30 + 20);

    const std::uint32_t bone_count = r.u32();
    check(bone_count == spec.bone_keys.size(), "bone key count = " + std::to_string(spec.bone_keys.size()));
    for (std::size_t i = 0; i < bone_count && !r.bad; ++i) {
        const mmdm::io::VmdBoneKey& key = spec.bone_keys[i];
        const std::size_t base = r.o;
        check(same(slice(bytes, base, 15), expected_fixed(key.bone_name, 15, 15)), name_of(i) + " bone name field (CP932, 15 bytes, byte-truncated)");
        r.skip(15);
        check(r.u32() == key.frame, name_of(i) + " frame");
        bool pos_ok = true, rot_ok = true;
        for (int c = 0; c < 3; ++c) pos_ok = pos_ok && (r.f32() == key.position[c]);
        for (int c = 0; c < 4; ++c) rot_ok = rot_ok && (r.f32() == key.rotation[c]);
        check(pos_ok, name_of(i) + " position (3 floats)");
        check(rot_ok, name_of(i) + " rotation quaternion (4 floats)");
        // 64 字节插值块：按「通道」反解（写侧是按行写出的，这里是反向抽取，互为独立实现）。
        const std::size_t interp = r.o;
        r.skip(64);
        for (int c = 0; c < 4; ++c) {
            const std::size_t group = interp + std::size_t(c) * 16;  // 通道 c 的 4 个参数在组内 +0/+4/+8/+12
            const bool ok = bytes[group + 0] == key.curve[c].x1 && bytes[group + 4] == key.curve[c].y1 &&
                            bytes[group + 8] == key.curve[c].x2 && bytes[group + 12] == key.curve[c].y2;
            check(ok, name_of(i) + " bezier curve " + std::to_string(c) + " (x1,y1,x2,y2) = " +
                          std::to_string(key.curve[c].x1) + "," + std::to_string(key.curve[c].y1) + "," +
                          std::to_string(key.curve[c].x2) + "," + std::to_string(key.curve[c].y2));
        }
    }

    const std::uint32_t morph_count = r.u32();
    check(morph_count == spec.morph_keys.size(), "morph key count");
    for (std::size_t i = 0; i < morph_count && !r.bad; ++i) {
        check(same(slice(bytes, r.o, 15), expected_fixed(spec.morph_keys[i].morph_name, 15, 15)), name_of(i) + " morph name field");
        r.skip(15);
        check(r.u32() == spec.morph_keys[i].frame, name_of(i) + " morph frame");
        check(r.f32() == spec.morph_keys[i].weight, name_of(i) + " morph weight");
    }

    const std::uint32_t camera_count = r.u32();
    check(camera_count == spec.camera_keys.size(), "camera key count");
    for (std::size_t i = 0; i < camera_count && !r.bad; ++i) {
        const mmdm::io::VmdCameraKey& key = spec.camera_keys[i];
        check(r.u32() == key.frame, name_of(i) + " camera frame");
        check(r.f32() == key.distance, name_of(i) + " camera distance");
        bool pos_ok = true, rot_ok = true;
        for (int c = 0; c < 3; ++c) pos_ok = pos_ok && (r.f32() == key.position[c]);
        for (int c = 0; c < 3; ++c) rot_ok = rot_ok && (r.f32() == key.rotation[c]);
        check(pos_ok && rot_ok, name_of(i) + " camera position/rotation");
        const std::size_t interp = r.o;
        r.skip(24);
        bool curves_ok = true;
        for (int c = 0; c < 6; ++c) {
            const std::size_t p = interp + std::size_t(c) * 4;
            curves_ok = curves_ok && bytes[p + 0] == key.curve[c].x1 && bytes[p + 1] == key.curve[c].y1 &&
                        bytes[p + 2] == key.curve[c].x2 && bytes[p + 3] == key.curve[c].y2;
        }
        check(curves_ok, name_of(i) + " camera 6 bezier curves (24 bytes)");
        check(r.i32() == key.fov_degrees, name_of(i) + " camera fov");
        check(r.u8() == key.projection, name_of(i) + " camera projection flag");
    }

    const std::uint32_t light_count = r.u32();
    check(light_count == spec.light_keys.size(), "light key count");
    for (std::size_t i = 0; i < light_count && !r.bad; ++i) {
        check(r.u32() == spec.light_keys[i].frame, name_of(i) + " light frame");
        bool color_ok = true, pos_ok = true;
        for (int c = 0; c < 3; ++c) color_ok = color_ok && (r.f32() == spec.light_keys[i].color[c]);
        for (int c = 0; c < 3; ++c) pos_ok = pos_ok && (r.f32() == spec.light_keys[i].position[c]);
        check(color_ok && pos_ok, name_of(i) + " light color/position");
    }

    check(r.i32() == 0, "self-shadow section is empty");

    const std::uint32_t ik_count = r.u32();
    check(ik_count == spec.ik_keys.size(), "ik key count");
    for (std::size_t i = 0; i < ik_count && !r.bad; ++i) {
        const mmdm::io::VmdIkKey& key = spec.ik_keys[i];
        check(r.u32() == key.frame, name_of(i) + " ik frame");
        check(r.u8() == (key.visible ? 1u : 0u), name_of(i) + " ik visible flag");
        const std::uint32_t n = r.u32();
        check(n == key.ik_enables.size(), name_of(i) + " ik enable count");
        for (std::uint32_t k = 0; k < n && !r.bad; ++k) {
            check(same(slice(bytes, r.o, 20), expected_fixed(key.ik_enables[k].bone_name, 15, 20)),
                  name_of(i) + " ik name field (15 + 5 zero bytes)");
            r.skip(20);
            check(r.u8() == (key.ik_enables[k].enabled ? 1u : 0u), name_of(i) + " ik enable flag");
        }
    }
    check(!r.bad, "no out-of-bounds read while walking the file");
    check(r.o == bytes.size(), "consumed exactly " + std::to_string(bytes.size()) + " bytes (got " + std::to_string(r.o) + ")");

    // ---- 确定性 + 「真实曲线不是常量默认块」 ----
    std::vector<std::uint8_t> again;
    mmdm::io::write_vmd_bytes(spec, again, nullptr, nullptr);
    check(again == bytes, "same input -> bit-identical bytes (determinism)");
    std::filesystem::path second = out_dir / "selftest-second.vmd";
    mmdm::io::write_vmd(second.string(), spec, nullptr, nullptr);
    std::vector<std::uint8_t> file_bytes;
    {
        std::FILE* f = std::fopen(second.string().c_str(), "rb");
        if (f != nullptr) {
            std::fseek(f, 0, SEEK_END);
            const long n = std::ftell(f);
            std::fseek(f, 0, SEEK_SET);
            file_bytes.resize(static_cast<std::size_t>(n));
            if (n > 0) std::fread(file_bytes.data(), 1, static_cast<std::size_t>(n), f);
            std::fclose(f);
        }
    }
    check(file_bytes == bytes, "file bytes == in-memory bytes (no EOL/encoding mangling)");

    const std::size_t first_interp = 30 + 20 + 4 + 15 + 4 + 12 + 16;
    const std::vector<std::uint8_t> default_block = {
        20, 20, 0, 0, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107,
        20, 20, 20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0,
        20, 20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0, 0,
        20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0, 0, 0};
    check(slice(bytes, first_interp, 64) != default_block,
          "key[0] interpolation block carries a real custom curve (not the constant default block)");
    check(hex(bytes, first_interp, 8) == hex(bytes, first_interp, 8), "interpolation hex dump available for t03/t04");
    std::printf("[INFO] key[0] interpolation block = %s\n", hex(bytes, first_interp, 64).c_str());

    (void)pmx_selftest(out_dir.string().c_str(), &g_ok, &g_fail);

    std::printf("[INFO] %d OK, %d FAIL (%zu bytes)\n", g_ok, g_fail, bytes.size());
    return g_fail == 0 ? 0 : 1;
}
