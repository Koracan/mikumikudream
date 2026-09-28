// generate_fixtures 算子（票 02，t02c）：一条命令生成整套样机 + 畸变样本 + manifest + README。
//
// 流程：写（io::write_pmx / io::write_vmd）→ 用 src/fixtures/probe.cpp 的**独立字节校验器**读回，
// 逐字段与 spec 比对 → 打印 [OK]/[FAIL]。畸变样本反过来断言「校验器必须报错」。
#include "fixtures/fixtures_operator.h"

#include "fixtures/fixture_specs.h"
#include "fixtures/probe.h"
#include "io/pmx_file.h"
#include "io/text_encoding.h"
#include "io/vmd_file.h"

#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

namespace mmdm {
namespace fixtures {
namespace {

bool write_bytes(const std::string& path, const std::vector<std::uint8_t>& bytes, std::string* err) {
    std::ofstream file(std::filesystem::path(io::utf8_to_wide(path)), std::ios::binary | std::ios::trunc);
    if (!file) {
        if (err != nullptr) *err = "cannot open for writing: " + path;
        return false;
    }
    if (!bytes.empty()) file.write(reinterpret_cast<const char*>(bytes.data()), std::streamsize(bytes.size()));
    file.close();
    if (!file) {
        if (err != nullptr) *err = "write failed: " + path;
        return false;
    }
    return true;
}

std::string path_join(const std::string& dir, const std::string& name) {
    if (dir.empty()) return name;
    const char last = dir[dir.size() - 1];
    const bool slash = last == char(47) || last == char(92);
    return slash ? dir + name : dir + "/" + name;
}

struct ManifestEntry {
    std::string logical_path;
    std::string kind;  // pmx / vmd
    std::string purpose;
    std::string serves;
    std::string counts_json;
    // VMD 的关键帧号（按轨列出）：票 03/06 要对相机轨与 IK 键做逐帧断言。
    std::string key_frames_json;
    // VMD 的**段记账**（plan §21.4 第 8 条）：本份实际含哪些段（由 tracks_of() 从内容推出，不手写）、
    // 声明要测哪一段、以及（**只在历史负例上**）已知的污染。生成器拿它们做纪律检查，用例再独立断言。
    // PMX 条目：下面这几个字段留默认值，manifest 里也不写它们（只对 VMD 写）。
    // vmd_kind = 本份声明的类（模型动作 / 相机动作）：**用例据它断言类的硬约束**，不靠文件名约定。
    VmdKind vmd_kind = VmdKind::kModelMotion;
    std::vector<VmdSegment> tracks;
    VmdSegment measures = VmdSegment::kNone;
    std::string pollution;
    // 需要让读侧知道的坑（例如某根骨的名字超过 VMD 的 15 字节上限，任何 VMD 都引用不到它）。
    std::vector<std::string> notes;
    std::string sha256;
};

// README 的「受影响的样机」清单：只登记**含非空相机段**的 VMD（plan §21.4 的现实受害者）。
struct AffectedRow {
    std::string path;
    std::string kind;       // 声明的类（model_motion / camera_motion）—— 违规与合法一眼可分
    std::string camera;     // 相机段本身，如 "3 帧 [0, 15, 30]"
    std::string blocked;    // 被相机段挡住的段（真实 MMD 读不到它）
    std::string pollution;  // 空 = 合法（相机动作：相机段之后没有任何段），非空 = 登记在案的已知违规
};

struct MalformedEntry {
    std::string file_name;
    std::string purpose;
    std::string expect;  // parse-error / semantic-problem
    std::string observed;
};

std::string quote(const std::string& text) { return std::string("\"") + text + "\""; }

std::string segments_json(const std::vector<VmdSegment>& tracks) {
    std::string out = "[";
    for (std::size_t i = 0; i < tracks.size(); ++i)
        out += (i == 0 ? "" : ", ") + quote(segment_name(tracks[i]));
    return out + "]";
}

std::string counts_json(const Counts& c) {
    return std::string("{\"vertices\": ") + std::to_string(c.vertices) + ", \"indices\": " + std::to_string(c.indices) +
           ", \"materials\": " + std::to_string(c.materials) + ", \"bones\": " + std::to_string(c.bones) +
           ", \"morphs\": " + std::to_string(c.morphs) + ", \"frames\": " + std::to_string(c.frames) +
           ", \"rigid_bodies\": " + std::to_string(c.rigid_bodies) + ", \"joints\": " + std::to_string(c.joints) +
           ", \"soft_bodies\": " + std::to_string(c.soft_bodies) + "}";
}

std::string vmd_counts_json(const io::VmdFile& v) {
    return std::string("{\"bone_keys\": ") + std::to_string(v.bone_keys.size()) + ", \"morph_keys\": " +
           std::to_string(v.morph_keys.size()) + ", \"camera_keys\": " + std::to_string(v.camera_keys.size()) +
           ", \"ik_keys\": " + std::to_string(v.ik_keys.size()) + "}";
}

std::string frame_list(const std::vector<std::uint32_t>& frames) {
    std::string out = "[";
    for (std::size_t i = 0; i < frames.size(); ++i) out += (i == 0 ? "" : ", ") + std::to_string(frames[i]);
    return out + "]";
}

std::string vmd_key_frames_json(const io::VmdFile& v) {
    std::vector<std::uint32_t> bone, morph, camera, ik;
    for (const io::VmdBoneKey& k : v.bone_keys) bone.push_back(k.frame);
    for (const io::VmdMorphKey& k : v.morph_keys) morph.push_back(k.frame);
    for (const io::VmdCameraKey& k : v.camera_keys) camera.push_back(k.frame);
    for (const io::VmdIkKey& k : v.ik_keys) ik.push_back(k.frame);
    return std::string("{\"bone\": ") + frame_list(bone) + ", \"morph\": " + frame_list(morph) +
           ", \"camera\": " + frame_list(camera) + ", \"ik\": " + frame_list(ik) + "}";
}

// 「被相机段挡住的段」：相机段之后**非空**的段 + 它们的帧号。plan §21.4 实测：真实 MMD 读不到
// 这些段 —— 这句话必须从**内容**自动推出来（README 的受影响清单靠它，不靠人抄）。
// 自阴影段本工具不写出（恒为 0 键），所以这里只可能列出 light / ik。
std::string blocked_by_camera_text(const io::VmdFile& vmd) {
    if (vmd.camera_keys.empty()) return "";
    std::string out;
    const auto append = [&out](const std::string& name, const std::vector<std::uint32_t>& frames) {
        if (!out.empty()) out += "；";
        out += name + " 段 " + frame_list(frames);
    };
    if (!vmd.light_keys.empty()) {
        std::vector<std::uint32_t> frames;
        for (const io::VmdLightKey& key : vmd.light_keys) frames.push_back(key.frame);
        append("light", frames);
    }
    if (!vmd.ik_keys.empty()) {
        std::vector<std::uint32_t> frames;
        for (const io::VmdIkKey& key : vmd.ik_keys) frames.push_back(key.frame);
        append("ik", frames);
    }
    return out.empty() ? "（相机段之后没有别的段）" : out;
}

std::string escape_json(const std::string& s) {
    const char quote_mark = char(34);
    const char backslash = char(92);
    std::string out;
    for (char c : s) {
        if (c == quote_mark) {
            out += backslash;
            out += quote_mark;
        } else if (c == backslash) {
            out += backslash;
            out += backslash;
        } else {
            out += c;
        }
    }
    return out;
}

// ------------------------------------------------- 畸变样本

struct MalformedFixture {
    MalformedEntry entry;
    std::vector<std::uint8_t> bytes;
};

std::vector<MalformedFixture> make_malformed() {
    std::vector<MalformedFixture> out;

    // 1) 在骨骼段中间截断。
    {
        const std::vector<Fixture> fixtures = make_fixtures();
        const io::PmxFile& source = fixtures[3].pmx;  // single-leg-ik：6 根骨骼，截在中间
        std::vector<std::uint8_t> bytes;
        io::PmxLayout layout;
        std::string err;
        if (io::write_pmx_bytes(source, bytes, &err, &layout)) {
            const std::size_t cut = layout.bones + 20;
            MalformedFixture f;
            f.entry.file_name = "truncated-bone.pmx";
            f.entry.purpose = "截断的 PMX：在骨骼段中间断掉，解析器必须报出「需要 N 字节但只剩 M」";
            f.entry.expect = "parse-error";
            f.bytes.assign(bytes.begin(), bytes.begin() + std::ptrdiff_t(cut < bytes.size() ? cut : bytes.size()));
            out.push_back(f);
        }
    }

    // 2) 刚体指向不存在的骨骼。
    {
        io::PmxFile model;
        model.model_name = "不正剛体参照";
        model.model_name_en = "bad-bone-ref";
        model.model_comment = "用途：畸形样机 —— 刚体指向不存在的骨骼，校验器必须报语义错误";
        model.setting.bone_index_size = 2;
        model.bones.push_back(io::PmxBone{});
        model.bones.back().name = "全ての親";
        model.bones.back().parent_index = -1;
        model.bones.back().tail_offset[1] = 0.2f;
        model.bones.push_back(io::PmxBone{});
        model.bones.back().name = "壊れた剛体の宿主";
        model.bones.back().parent_index = 0;
        model.bones.back().tail_offset[1] = 0.2f;
        model.vertices.push_back(io::PmxVertex{});
        model.vertices.push_back(io::PmxVertex{});
        model.vertices.push_back(io::PmxVertex{});
        model.vertices[0].skinning.bone_index[0] = 0;
        model.vertices[1].skinning.type = io::PmxSkinningType::BDef2;
        model.vertices[1].skinning.bone_index[0] = 0;
        model.vertices[1].skinning.bone_index[1] = 1;
        model.vertices[1].skinning.bone_weight[0] = 1.0f;
        model.vertices[2].skinning.bone_index[0] = 1;
        model.indices.insert(model.indices.end(), {0, 1, 2});
        io::PmxMaterial material;
        material.name = "材質";
        material.index_count = 3;
        model.materials.push_back(material);
        io::PmxFrame frame;
        frame.name = "Root";
        frame.special_flag = 1;
        frame.elements.push_back(io::PmxFrameElement{0, 0});
        model.frames.push_back(frame);
        io::PmxRigidBody body;
        body.name = "壊れた剛体";
        body.bone_index = 200;  // 越界：模型只有 2 根骨骼
        body.shape = io::PmxShape::Sphere;
        body.size[0] = 0.1f;
        body.mass = 1.0f;
        body.mode = io::PmxPhysicsMode::Dynamic;
        model.rigid_bodies.push_back(body);
        std::vector<std::uint8_t> bytes;
        std::string err;
        if (io::write_pmx_bytes(model, bytes, &err, nullptr)) {
            MalformedFixture f;
            f.entry.file_name = "bad-bone-ref.pmx";
            f.entry.purpose = "骨骼索引越界的 PMX：刚体指向不存在的骨骼，结构合法但语义非法";
            f.entry.expect = "semantic-problem";
            f.bytes = bytes;
            out.push_back(f);
        }
    }

    // 3) 头部声明的索引宽度与实际字段宽度不一致（写侧一旦硬编码宽度就会造出这种文件）。
    {
        const std::vector<Fixture> fixtures = make_fixtures();
        const io::PmxFile& source = fixtures[6].pmx;  // pmx21-soft-body：软体段里的 material_index
        std::vector<std::uint8_t> bytes;
        std::string err;
        if (io::write_pmx_bytes(source, bytes, &err, nullptr)) {
            // 头部布局：magic(4) version(4) info_count(1) encoding(1) additional_uv(1)
            //           vertex(1) texture(1) material(1) bone(1) morph(1) rigid(1)
            const std::size_t material_index_size_offset = 13;
            if (bytes.size() > material_index_size_offset) {
                MalformedFixture f;
                f.entry.file_name = "width-mismatch.pmx";
                f.entry.purpose = "头部声明与字段宽度不一致的 PMX：material_index_size 改成 4，"
                                  "而软体段的材质索引只有 1 字节";
                f.entry.expect = "parse-error";
                bytes[material_index_size_offset] = 4;
                f.bytes = bytes;
                out.push_back(f);
            }
        }
    }

    // 4) 票 02 修复前的缺陷形状（回归锁）：头部声明 material_index 1 字节、实际写 4 字节。
    {
        const std::vector<Fixture> fixtures = make_fixtures();
        const io::PmxFile& source = fixtures[6].pmx;
        std::vector<std::uint8_t> bytes;
        io::PmxLayout layout;
        std::string err;
        if (io::write_pmx_bytes(source, bytes, &err, &layout) && !source.soft_bodies.empty()) {
            // 软体段布局：count(4) + name(4 + 字节数) + name_en(4 + 字节数) + shape(1) → material_index
            const std::size_t name_len = 4 + io::utf8_to_utf16le(source.soft_bodies[0].name).size();
            const std::size_t name_en_len = 4 + io::utf8_to_utf16le(source.soft_bodies[0].name_en).size();
            const std::size_t offset = layout.soft_bodies + 4 + name_len + name_en_len + 1;
            if (offset + 1 < bytes.size()) {
                MalformedFixture f;
                f.entry.file_name = "old-soft-body-width-bug.pmx";
                f.entry.purpose = "票 02 修复前的缺陷形状：头部声明 material_index 1 字节、实际写了 4 字节（回归锁）";
                f.entry.expect = "parse-error";
                bytes.insert(bytes.begin() + std::ptrdiff_t(offset + 1), 3, 0);
                f.bytes = bytes;
                out.push_back(f);
            }
        }
    }

    // 5) VMD 声明的键数与实际字节不符。
    {
        io::VmdFile motion;
        motion.version = 2;
        motion.model_name = "bad-vmd-counts";
        for (int i = 0; i < 4; ++i) {
            io::VmdBoneKey key;
            key.bone_name = "center";
            key.frame = static_cast<std::uint32_t>(i * 10);
            motion.bone_keys.push_back(key);
        }
        std::vector<std::uint8_t> bytes;
        std::string err;
        if (io::write_vmd_bytes(motion, bytes, &err, nullptr)) {
            // 骨骼键数在签名(30) + 模型名(20) 之后：改成 10，而字节只够 4 键。
            const std::size_t count_offset = 50;
            if (bytes.size() >= count_offset + 4) {
                bytes[count_offset + 0] = 10;
                bytes[count_offset + 1] = 0;
                bytes[count_offset + 2] = 0;
                bytes[count_offset + 3] = 0;
            }
            MalformedFixture f;
            f.entry.file_name = "bad-vmd-counts.vmd";
            f.entry.purpose = "帧数与实际字节不符的 VMD：骨骼键数写成 10，实际只有 4 键的数据";
            f.entry.expect = "parse-error";
            f.bytes = bytes;
            out.push_back(f);
        }
    }
    return out;
}

// ------------------------------------------------- 校验

void verify_pmx_file(const std::string& real_path, const std::string& label, const io::PmxFile& spec,
                     const Counts& counts, OperatorResult* result) {
    std::vector<std::uint8_t> bytes;
    std::string err;
    if (!read_file_bytes(real_path, bytes, &err)) {
        result->log.push_back(log_line(LogLevel::Fail, label + ": " + err));
        result->ok = false;
        return;
    }
    io::PmxFile got;
    if (!parse_pmx(bytes, got, &err)) {
        result->log.push_back(log_line(LogLevel::Fail, label + ": independent byte parser rejected our output: " + err));
        result->ok = false;
        return;
    }
    std::vector<std::string> problems;
    compare_pmx(got, spec, problems);
    validate_pmx(got, problems);
    if (!problems.empty()) {
        for (std::size_t i = 0; i < problems.size() && i < 8; ++i)
            result->log.push_back(log_line(LogLevel::Fail, label + ": " + problems[i]));
        result->log.push_back(log_line(LogLevel::Fail, label + ": " + std::to_string(problems.size()) + " problems"));
        result->ok = false;
        return;
    }
    result->log.push_back(log_line(LogLevel::Ok, label + ": " + std::to_string(counts.vertices) + " vertices, " +
                                                  std::to_string(counts.bones) + " bones, " +
                                                  std::to_string(counts.rigid_bodies) + " rigid bodies, " +
                                                  std::to_string(counts.joints) + " joints, " +
                                                  std::to_string(counts.morphs) + " morphs, " +
                                                  std::to_string(counts.soft_bodies) + " soft bodies (field-by-field)"));
}

void verify_vmd_file(const std::string& real_path, const std::string& label, const io::VmdFile& spec,
                     OperatorResult* result) {
    std::vector<std::uint8_t> bytes;
    std::string err;
    if (!read_file_bytes(real_path, bytes, &err)) {
        result->log.push_back(log_line(LogLevel::Fail, label + ": " + err));
        result->ok = false;
        return;
    }
    io::VmdFile got;
    if (!parse_vmd(bytes, got, &err)) {
        result->log.push_back(log_line(LogLevel::Fail, label + ": independent byte parser rejected our output: " + err));
        result->ok = false;
        return;
    }
    std::vector<std::string> problems;
    compare_vmd(got, expected_vmd(spec), problems);
    validate_vmd(got, problems);
    if (!problems.empty()) {
        for (std::size_t i = 0; i < problems.size() && i < 8; ++i)
            result->log.push_back(log_line(LogLevel::Fail, label + ": " + problems[i]));
        result->log.push_back(log_line(LogLevel::Fail, label + ": " + std::to_string(problems.size()) + " problems"));
        result->ok = false;
        return;
    }
    result->log.push_back(log_line(LogLevel::Ok, label + ": " + std::to_string(spec.bone_keys.size()) + " bone keys, " +
                                                  std::to_string(spec.morph_keys.size()) + " morph keys, " +
                                                  std::to_string(spec.camera_keys.size()) + " camera keys, " +
                                                  std::to_string(spec.ik_keys.size()) +
                                                  " ik keys (field-by-field, real bezier curves)"));
}

// ------------------------------------------------- manifest / README

std::string manifest_json(const std::vector<ManifestEntry>& entries, const std::vector<MalformedEntry>& malformed) {
    std::string out;
    out += "{\n";
    out += "  \"generator\": \"generate_fixtures\",\n";
    out += "  \"note\": \"paths are logical (assets/fixtures/...); sha256 is over the exact file bytes\",\n";
    out += "  \"fixtures\": [\n";
    for (std::size_t i = 0; i < entries.size(); ++i) {
        const ManifestEntry& e = entries[i];
        out += "    {\n";
        out += "      \"path\": " + quote(escape_json(e.logical_path)) + ",\n";
        out += "      \"kind\": " + quote(e.kind) + ",\n";
        out += "      \"purpose\": " + quote(escape_json(e.purpose)) + ",\n";
        out += "      \"serves\": " + quote(e.serves) + ",\n";
        out += "      \"counts\": " + e.counts_json + ",\n";
        out += "      \"key_frames\": " + e.key_frames_json + ",\n";
        // 段的记账（plan §21.4 第 8 条 / 票 24 的更正）：只对 VMD 条目写；PMX 没有段的概念。
        if (e.kind == "vmd") {
            out += "      \"vmd_kind\": " + quote(vmd_kind_name(e.vmd_kind)) + ",\n";
            out += "      \"tracks\": " + segments_json(e.tracks) + ",\n";
            out += "      \"measures\": " + quote(segment_name(e.measures)) + ",\n";
            out += "      \"pollution\": " + quote(escape_json(e.pollution)) + ",\n";
        }
        out += "      \"notes\": [";
        for (std::size_t n = 0; n < e.notes.size(); ++n) out += (n == 0 ? "" : ", ") + quote(escape_json(e.notes[n]));
        out += "],\n";
        out += "      \"sha256\": " + quote(e.sha256) + "\n";
        out += std::string("    }") + (i + 1 == entries.size() ? "" : ",") + "\n";
    }
    out += "  ],\n";
    out += "  \"malformed\": [\n";
    for (std::size_t i = 0; i < malformed.size(); ++i) {
        const MalformedEntry& e = malformed[i];
        out += "    {\n";
        out += "      \"path\": " + quote(std::string(kLogicalPrefix) + "malformed/" + e.file_name) + ",\n";
        out += "      \"purpose\": " + quote(escape_json(e.purpose)) + ",\n";
        out += "      \"expected\": " + quote(e.expect) + ",\n";
        out += "      \"observed\": " + quote(escape_json(e.observed)) + "\n";
        out += std::string("    }") + (i + 1 == malformed.size() ? "" : ",") + "\n";
    }
    out += "  ]\n";
    out += "}\n";
    return out;
}

// README 的纪律一节（plan §21.4 第 8 条 + 票 24 的更正）。
//
// ★ 这段话把「本次更正」写进文档 ★：模型动作与相机动作在 MMD 里是**两个文件**；把相机段塞进模型动作
// 文件里**违反用法约定**，而 plan §21.4 的单变量实测（去掉相机段就翻结论）正是这一点的证据。
// 受影响的历史样机（含非空相机段的 VMD）由 affected 自动列出来 —— 不靠人手抄。
std::string discipline_md(const std::vector<ManifestEntry>& entries, const std::vector<AffectedRow>& affected) {
    std::string out;
    out += "## 纪律：模型动作与相机动作**分成两个文件**（plan §21.4 第 8 条 + 票 24 的更正）\n\n";
    out += "**这条纪律的来由（实测，不是推断）**：`ik-toggle-off.vmd`（模型动作里带 3 键相机段）在真实\n";
    out += "MikuMikuDance v9.32 里**照解 IK**，而 `ikoff-nocam.vmd`（只去掉那 3 键相机段，其余逐字节相同）\n";
    out += "**遵守了 IK-off** ⇒ 非空的相机段让它**后面的段没被读到**（骨键在相机段之前，所以照常生效）。\n\n";
    out += "正确解读**不是**「MMD 有个怪癖」，而是**样机生成器违反了 MMD 的用法约定**：\n";
    out += "**相机动作与模型动作本来就是两个文件，模型动作里根本不该有相机帧**（「模型动作加相机帧\n";
    out += "无论如何都不合理」）—— MMD 在相机段处不再往后读是**符合约定**的行为。\n\n";
    out += "⇒ **一个文件里混装多个待测通道，会让「没被读到」伪装成「语义不同」**。\n";
    out += "⇒ 样机按**待测通道**拆分，且**测某段时必须让它前面没有别的非必需段**：\n";
    out += "   * 模型动作（`vmd_kind=model_motion`）：有骨键/形态键，**不许**有相机/光照帧；\n";
    out += "   * 相机动作（`vmd_kind=camera_motion`）：只给相机打键，**不许**有骨/形态/IK 段\n";
    out += "     （合法样本：`camera-only.vmd`）。\n\n";
    out += "这条纪律是**可判定**的：每个 `Fixture` 显式声明自己的类（`vmd_kind`）与要测哪一段\n";
    out += "（`measures`），`tracks_of()` 从实际内容推出本份含哪些段；违反时 `generate_fixtures`\n";
    out += "**当场失败**。manifest 逐条记着 `vmd_kind` / `tracks` / `measures` / `pollution`，\n";
    out += "由 `tests/test_fixture_channel_discipline.py` 独立断言（含反证：给模型动作加相机键必须红）。\n\n";
    out += "### 含相机段的 VMD（清单）\n\n";
    out += "下表列出**所有**含非空相机段的 VMD：违规的（模型动作里带相机帧）与合法的（相机动作单独成一份）\n";
    out += "都在这里，一眼可分。违规的那些就是「模型动作里带相机帧」的混装，它们的字节被 manifest 与\n";
    out += "**已入库的真值 provenance** 钉着，重造会同时动 manifest 与 provenance ⇒ 本轮**登记而不重造**\n";
    out += "（要不要重造由 tech lead 定）。**新样机不再允许这么写**：生成器会当场失败。\n\n";
    out += "| 文件 | 类 | 相机段 | 被相机段挡住的段（真实 MMD 读不到） | 记账 |\n|---|---|---|---|---|\n";
    for (const AffectedRow& row : affected) {
        out += "| " + row.path + " | " + row.kind + " | " + row.camera + " | " + row.blocked + " | " +
               (row.pollution.empty()
                    ? std::string("**合法**（相机动作单独成文件：骨/形态/IK 段都为空，相机段之后也没有别的段）")
                    : "**已知违规**（历史负例，字节冻结）：" + row.pollution) +
               " |\n";
    }
    out += "\n**已知违规清单**（`pollution` 非空、登记在案、字节冻结）——\n";
    for (const ManifestEntry& e : entries) {
        if (e.kind != "vmd" || e.pollution.empty()) continue;
        out += "   * `" + e.logical_path + "`\n";
    }
    out += "\n";
    return out;
}

std::string readme_md(const std::vector<ManifestEntry>& entries, const std::vector<MalformedEntry>& malformed,
                      const std::vector<AffectedRow>& affected) {
    std::string out;
    out += "# 测试样机（自动生成，勿手改）\n\n";
    out += "由 mmdm generate_fixtures --output-dir assets/fixtures 生成：幂等、确定性\n";
    out += "（同一输入 → 逐位相同的字节）。每个 PMX 的用途也写在它的 comment 字段里；\n";
    out += "VMD 没有注释字段，所以用途只在这里和 manifest.json 里。\n\n";
    out += "样机都是自造的极小模型（顶点几十、骨骼 ≤ 12、刚体 ≤ 6），不含任何第三方 EULA 资产，\n";
    out += "因此可以进仓库（ADR-0005 的「模型资产不进仓库」说的是作者 EULA 的第三方资产）。\n\n";
    out += discipline_md(entries, affected);
    out += "## 全部样机\n\n";
    out += "| 文件 | 类型 | 用途 | 服务票 | 计数 | 关键帧（bone/morph/camera/ik） | 备注 |\n";
    out += "|---|---|---|---|---|---|---|\n";
    for (const ManifestEntry& e : entries) {
        std::string note_text;
        for (std::size_t n = 0; n < e.notes.size(); ++n) note_text += (n == 0 ? "" : "; ") + e.notes[n];
        // 类型列带上 VMD 的**类**：模型动作 / 相机动作一眼可见（纪律的声明面）。
        const std::string kind_text =
            e.kind == "vmd" ? std::string("vmd(") + vmd_kind_name(e.vmd_kind) + ")" : e.kind;
        out += "| " + e.logical_path + " | " + kind_text + " | " + e.purpose + " | " + e.serves + " | " +
               e.counts_json + " | " + e.key_frames_json + " | " + note_text + " |\n";
    }
    out += "\n## 畸变样本（触发解析失败与警告路径）\n\n| 文件 | 用途 | 校验器期望 | 实测 |\n|---|---|---|---|\n";
    for (const MalformedEntry& e : malformed) {
        out += "| " + std::string(kLogicalPrefix) + "malformed/" + e.file_name + " | " + e.purpose + " | " + e.expect +
               " | " + (e.observed.empty() ? std::string("-") : e.observed) + " |\n";
    }
    return out;
}

}  // namespace

Operator make_generate_fixtures_operator() {
    Operator op;
    op.name = "generate_fixtures";
    op.summary = "generate the whole set of tiny test fixtures (PMX/VMD) + malformed samples + manifest";
    op.params = {OperatorParam{"output-dir", true, true, "directory to write the fixtures into (created if missing)"}};
    op.execute = [](const Params& params) -> OperatorResult {
        OperatorResult result;
        const std::string output_dir = params.at("output-dir");
        const std::string malformed_dir = path_join(output_dir, "malformed");
        std::error_code ec;
        std::filesystem::create_directories(std::filesystem::path(io::utf8_to_wide(output_dir)), ec);
        std::filesystem::create_directories(std::filesystem::path(io::utf8_to_wide(malformed_dir)), ec);
        if (ec) {
            result.log.push_back(log_line(LogLevel::Fail, "cannot create output dir: " + output_dir));
            result.ok = false;
            return result;
        }
        result.log.push_back(log_line(LogLevel::Info, "output dir: " + output_dir));

        std::vector<ManifestEntry> entries;
        // README 的「已知违规」清单：登记每一份含非空相机段的 VMD（plan §21.4 / 票 24 的更正）。
        std::vector<AffectedRow> affected;

        // 写一份 VMD + 独立校验 + 段的记账与纪律检查。两条调用路径（has_pmx=false 的「只写动作」条目
        // 与普通条目）共用它，免得两边漂移。
        auto record_vmd = [&](const Fixture& fixture) {
            const std::string name = fixture.id + ".vmd";
            const std::string path = path_join(output_dir, name);
            std::string write_error;
            std::vector<std::string> warnings;
            if (!io::write_vmd(path, fixture.vmd, &write_error, &warnings)) {
                result.log.push_back(log_line(LogLevel::Fail, name + ": " + write_error));
                result.ok = false;
                return;
            }
            for (const std::string& warning : warnings)
                result.log.push_back(log_line(LogLevel::Warn, name + ": " + warning));

            // ---- 段的记账与纪律（plan §21.4 第 8 条 / 票 24 的更正）--------------------------------
            // tracks 从**实际内容**推出来（不手写），再与逐份的**声明**（vmd_kind / measures）对账：
            //   * 模型动作里带相机/光照帧、或相机动作里带骨/形态/IK 段 ⇒ 违反 MMD 的用法约定
            //     （相机动作与模型动作是两个文件）；
            //   * 声明要测某段、却在它前面写了非空非必需段 ⇒ MMD 会读不到它
            //     （于是「没被读到」伪装成「语义不同」）。
            // 两者都**当场失败** —— 除非这份样机登记过 known_pollution（只允许历史负例：它们的字节被
            // manifest 与已入库的真值 provenance 钉着，重造代价大）。那时只告警 + 记账。
            const std::vector<VmdSegment> tracks = tracks_of(fixture.vmd);
            std::vector<std::string> violations;
            const std::string class_problem = vmd_class_problem(fixture.vmd_kind, fixture.vmd);
            if (!class_problem.empty()) violations.push_back(class_problem);
            const std::string discipline_problem = channel_discipline_problem(fixture.measures, tracks);
            if (!discipline_problem.empty()) violations.push_back(discipline_problem);
            for (const std::string& violation : violations) {
                if (fixture.known_pollution.empty()) {
                    result.log.push_back(log_line(LogLevel::Fail, name + ": " + violation));
                    result.ok = false;
                } else {
                    result.log.push_back(log_line(LogLevel::Warn, name + ": " + violation +
                                                                     "（已记账的历史负例：" +
                                                                     fixture.known_pollution + "）"));
                }
            }

            std::vector<std::uint8_t> bytes;
            read_file_bytes(path, bytes, nullptr);
            entries.push_back(ManifestEntry{std::string(kLogicalPrefix) + name, "vmd", fixture.purpose,
                                            fixture.serves, vmd_counts_json(fixture.vmd),
                                            vmd_key_frames_json(fixture.vmd), fixture.vmd_kind, tracks,
                                            fixture.measures, fixture.known_pollution, fixture.notes,
                                            sha256_hex(bytes)});
            bool has_camera = false;
            for (VmdSegment segment : tracks)
                if (segment == VmdSegment::kCamera) has_camera = true;
            if (has_camera) {
                std::vector<std::uint32_t> frames;
                for (const io::VmdCameraKey& key : fixture.vmd.camera_keys) frames.push_back(key.frame);
                affected.push_back(AffectedRow{std::string(kLogicalPrefix) + name,
                                               vmd_kind_name(fixture.vmd_kind),
                                               std::to_string(frames.size()) + " 帧 " + frame_list(frames),
                                               blocked_by_camera_text(fixture.vmd), fixture.known_pollution});
            }
            verify_vmd_file(path, "fixtures/" + name, fixture.vmd, &result);
        };

        for (const Fixture& fixture : make_fixtures()) {
            std::string err;
            const std::string pmx_name = fixture.id + ".pmx";
            const std::string pmx_path = path_join(output_dir, pmx_name);
            // has_pmx=false 的条目只贡献一份动作（复用别的样机的 PMX，见 fixture_specs.h）：
            // 写出来的 VMD 必须与它有 PMX 时逐字节相同，否则「唯一差别是相机段 / IK 轨」就不成立。
            if (!fixture.has_pmx) {
                record_vmd(fixture);
                continue;
            }
            if (!io::write_pmx(pmx_path, fixture.pmx, &err, nullptr)) {
                result.log.push_back(log_line(LogLevel::Fail, pmx_name + ": " + err));
                result.ok = false;
            } else {
                std::vector<std::uint8_t> bytes;
                read_file_bytes(pmx_path, bytes, nullptr);
                entries.push_back(ManifestEntry{std::string(kLogicalPrefix) + pmx_name, "pmx", fixture.purpose,
                                                fixture.serves, counts_json(counts_of(fixture.pmx)), "{}",
                                                VmdKind::kModelMotion, {}, VmdSegment::kNone, std::string(),
                                                fixture.notes, sha256_hex(bytes)});
                verify_pmx_file(pmx_path, "fixtures/" + pmx_name, fixture.pmx, counts_of(fixture.pmx), &result);
            }

            if (fixture.has_second_pmx) {
                const std::string name = fixture.id + ".b.pmx";
                const std::string path = path_join(output_dir, name);
                if (!io::write_pmx(path, fixture.pmx_second, &err, nullptr)) {
                    result.log.push_back(log_line(LogLevel::Fail, name + ": " + err));
                    result.ok = false;
                } else {
                    std::vector<std::uint8_t> bytes;
                    read_file_bytes(path, bytes, nullptr);
                    entries.push_back(ManifestEntry{std::string(kLogicalPrefix) + name, "pmx", fixture.purpose,
                                                    fixture.serves, counts_json(counts_of(fixture.pmx_second)), "{}",
                                                    VmdKind::kModelMotion, {}, VmdSegment::kNone, std::string(),
                                                    fixture.notes, sha256_hex(bytes)});
                    verify_pmx_file(path, "fixtures/" + name, fixture.pmx_second, counts_of(fixture.pmx_second),
                                    &result);
                }
            }

            if (fixture.has_vmd) record_vmd(fixture);
        }

        // 畸变样本：写出来，然后断言校验器按预期报错（而不是崩）。
        std::vector<MalformedEntry> malformed_entries;
        for (const MalformedFixture& malformed : make_malformed()) {
            MalformedEntry entry = malformed.entry;
            const std::string path = path_join(malformed_dir, entry.file_name);
            std::string err;
            if (!write_bytes(path, malformed.bytes, &err)) {
                result.log.push_back(log_line(LogLevel::Fail, "malformed/" + entry.file_name + ": " + err));
                result.ok = false;
                malformed_entries.push_back(entry);
                continue;
            }
            const bool is_pmx = entry.file_name.size() > 4 &&
                                entry.file_name.compare(entry.file_name.size() - 4, 4, ".pmx") == 0;
            io::PmxFile pmx;
            io::VmdFile vmd;
            std::vector<std::string> problems;
            std::string parse_err;
            const bool parsed = is_pmx ? parse_pmx(malformed.bytes, pmx, &parse_err)
                                       : parse_vmd(malformed.bytes, vmd, &parse_err);
            bool rejected = false;
            if (entry.expect == "parse-error") {
                rejected = !parsed;
                entry.observed = rejected ? parse_err : std::string("parsed without error (unexpected)");
            } else if (parsed) {
                if (is_pmx) {
                    validate_pmx(pmx, problems);
                } else {
                    validate_vmd(vmd, problems);
                }
                rejected = !problems.empty();
                entry.observed = rejected ? problems[0] : std::string("no semantic problem reported");
            } else {
                entry.observed = "parse failed instead: " + parse_err;
            }
            if (rejected) {
                result.log.push_back(log_line(LogLevel::Ok, "malformed/" + entry.file_name + " rejected as expected: " +
                                                                 entry.observed));
            } else {
                result.log.push_back(log_line(LogLevel::Fail, "malformed/" + entry.file_name + " was NOT rejected: " +
                                                                 entry.observed));
                result.ok = false;
            }
            malformed_entries.push_back(entry);
        }

        const std::string manifest = manifest_json(entries, malformed_entries);
        const std::string readme = readme_md(entries, malformed_entries, affected);
        std::string err;
        const std::vector<std::uint8_t> manifest_bytes(manifest.begin(), manifest.end());
        const std::vector<std::uint8_t> readme_bytes(readme.begin(), readme.end());
        if (!write_bytes(path_join(output_dir, "manifest.json"), manifest_bytes, &err) ||
            !write_bytes(path_join(output_dir, "README.md"), readme_bytes, &err)) {
            result.log.push_back(log_line(LogLevel::Fail, "manifest/README: " + err));
            result.ok = false;
            return result;
        }
        result.log.push_back(log_line(LogLevel::Info, "manifest.json: " + std::to_string(entries.size()) +
                                                          " fixture files, " + std::to_string(malformed_entries.size()) +
                                                          " malformed samples"));
        result.log.push_back(result.ok ? log_line(LogLevel::Ok, "generate_fixtures")
                                       : log_line(LogLevel::Fail, "generate_fixtures: verification failed"));
        return result;
    };
    return op;
}

}  // namespace fixtures
}  // namespace mmdm

namespace {
const bool k_generate_fixtures_registered = mmdm::add_operator(mmdm::fixtures::make_generate_fixtures_operator());
}  // namespace
