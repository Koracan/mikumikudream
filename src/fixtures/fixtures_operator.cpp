#include "fixtures/fixtures_operator.h"

#include "core/app_paths.h"
#include "fixtures/dsl/spec_write.h"
#include "fixtures/fixture_specs.h"
#include "fixtures/probe.h"
#include "io/pmx_file.h"
#include "io/text_encoding.h"
#include "io/vmd_file.h"
#include "mmd/names.h"

#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

namespace mmdm {
namespace fixtures {
namespace {

bool write_bytes(const std::string &path, const std::vector<std::uint8_t> &bytes, std::string *err) {
    std::ofstream file(std::filesystem::path(io::utf8_to_wide(path)), std::ios::binary | std::ios::trunc);
    if (!file) {
        if (err != nullptr)
            *err = "cannot open for writing: " + path;
        return false;
    }
    if (!bytes.empty())
        file.write(reinterpret_cast<const char *>(bytes.data()), std::streamsize(bytes.size()));
    file.close();
    if (!file) {
        if (err != nullptr)
            *err = "write failed: " + path;
        return false;
    }
    return true;
}

std::string path_join(const std::string &dir, const std::string &name) {
    if (dir.empty())
        return name;
    const char last = dir[dir.size() - 1];
    const bool slash = last == char(47) || last == char(92);
    return slash ? dir + name : dir + "/" + name;
}

struct ManifestEntry {
    std::string logical_path;
    std::string kind;
    std::string serves;
    std::string counts_json;
    std::string key_frames_json;
    VmdKind vmd_kind = VmdKind::kModelMotion;
    std::vector<VmdSegment> tracks;
    VmdSegment measures = VmdSegment::kNone;
    std::string pollution;
    std::string sha256;
};

struct MalformedEntry {
    std::string file_name;
    std::string expect;
    std::string observed;
};

std::string quote(const std::string &text) { return std::string("\"") + text + "\""; }

std::string segments_json(const std::vector<VmdSegment> &tracks) {
    std::string out = "[";
    for (std::size_t i = 0; i < tracks.size(); ++i)
        out += (i == 0 ? "" : ", ") + quote(segment_name(tracks[i]));
    return out + "]";
}

std::string counts_json(const Counts &c) {
    return std::string("{\"vertices\": ") + std::to_string(c.vertices) + ", \"indices\": " + std::to_string(c.indices) +
           ", \"materials\": " + std::to_string(c.materials) + ", \"bones\": " + std::to_string(c.bones) +
           ", \"morphs\": " + std::to_string(c.morphs) + ", \"frames\": " + std::to_string(c.frames) +
           ", \"rigid_bodies\": " + std::to_string(c.rigid_bodies) + ", \"joints\": " + std::to_string(c.joints) +
           ", \"soft_bodies\": " + std::to_string(c.soft_bodies) + "}";
}

std::string vmd_counts_json(const io::VmdFile &v) {
    return std::string("{\"bone_keys\": ") + std::to_string(v.bone_keys.size()) +
           ", \"morph_keys\": " + std::to_string(v.morph_keys.size()) +
           ", \"camera_keys\": " + std::to_string(v.camera_keys.size()) +
           ", \"ik_keys\": " + std::to_string(v.ik_keys.size()) + "}";
}

std::string frame_list(const std::vector<std::uint32_t> &frames) {
    std::string out = "[";
    for (std::size_t i = 0; i < frames.size(); ++i)
        out += (i == 0 ? "" : ", ") + std::to_string(frames[i]);
    return out + "]";
}

std::string vmd_key_frames_json(const io::VmdFile &v) {
    std::vector<std::uint32_t> bone, morph, camera, ik;
    for (const io::VmdBoneKey &k : v.bone_keys)
        bone.push_back(k.frame);
    for (const io::VmdMorphKey &k : v.morph_keys)
        morph.push_back(k.frame);
    for (const io::VmdCameraKey &k : v.camera_keys)
        camera.push_back(k.frame);
    for (const io::VmdIkKey &k : v.ik_keys)
        ik.push_back(k.frame);
    return std::string("{\"bone\": ") + frame_list(bone) + ", \"morph\": " + frame_list(morph) +
           ", \"camera\": " + frame_list(camera) + ", \"ik\": " + frame_list(ik) + "}";
}

std::string escape_json(const std::string &s) {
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

struct MalformedFixture {
    MalformedEntry entry;
    std::vector<std::uint8_t> bytes;
};

std::vector<MalformedFixture> make_malformed() {
    std::vector<MalformedFixture> out;

    {
        const std::vector<Fixture> fixtures = make_fixtures();
        const io::PmxFile &source = fixtures[3].pmx;
        std::vector<std::uint8_t> bytes;
        io::PmxLayout layout;
        std::string err;
        if (io::write_pmx_bytes(source, bytes, &err, &layout)) {
            const std::size_t cut = layout.bones + 20;
            MalformedFixture f;
            f.entry.file_name = "truncated-bone.pmx";
            f.entry.expect = "parse-error";
            f.bytes.assign(bytes.begin(), bytes.begin() + std::ptrdiff_t(cut < bytes.size() ? cut : bytes.size()));
            out.push_back(f);
        }
    }

    {
        io::PmxFile model;
        model.model_name = mmd::names::kSampleModelBadBoneRef;
        model.model_name_en = "bad-bone-ref";
        model.setting.bone_index_size = 2;
        model.bones.push_back(io::PmxBone{});
        model.bones.back().name = mmd::names::kMmdBoneAllParent;
        model.bones.back().parent_index = -1;
        model.bones.back().tail_offset[1] = 0.2f;
        model.bones.push_back(io::PmxBone{});
        model.bones.back().name = mmd::names::kSampleBoneBrokenRigidBodyHost;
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
        material.name = mmd::names::kSampleMaterialBare;
        material.index_count = 3;
        model.materials.push_back(material);
        io::PmxFrame frame;
        frame.name = "Root";
        frame.special_flag = 1;
        frame.elements.push_back(io::PmxFrameElement{0, 0});
        model.frames.push_back(frame);
        io::PmxRigidBody body;
        body.name = mmd::names::kSampleRigidBodyBroken;
        body.bone_index = 200;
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
            f.entry.expect = "semantic-problem";
            f.bytes = bytes;
            out.push_back(f);
        }
    }

    {
        const std::vector<Fixture> fixtures = make_fixtures();
        const io::PmxFile &source = fixtures[6].pmx;
        std::vector<std::uint8_t> bytes;
        std::string err;
        if (io::write_pmx_bytes(source, bytes, &err, nullptr)) {
            const std::size_t material_index_size_offset = 13;
            if (bytes.size() > material_index_size_offset) {
                MalformedFixture f;
                f.entry.file_name = "width-mismatch.pmx";
                f.entry.expect = "parse-error";
                bytes[material_index_size_offset] = 4;
                f.bytes = bytes;
                out.push_back(f);
            }
        }
    }

    {
        const std::vector<Fixture> fixtures = make_fixtures();
        const io::PmxFile &source = fixtures[6].pmx;
        std::vector<std::uint8_t> bytes;
        io::PmxLayout layout;
        std::string err;
        if (io::write_pmx_bytes(source, bytes, &err, &layout) && !source.soft_bodies.empty()) {
            const std::size_t name_len = 4 + io::utf8_to_utf16le(source.soft_bodies[0].name).size();
            const std::size_t name_en_len = 4 + io::utf8_to_utf16le(source.soft_bodies[0].name_en).size();
            const std::size_t offset = layout.soft_bodies + 4 + name_len + name_en_len + 1;
            if (offset + 1 < bytes.size()) {
                MalformedFixture f;
                f.entry.file_name = "old-soft-body-width-bug.pmx";
                f.entry.expect = "parse-error";
                bytes.insert(bytes.begin() + std::ptrdiff_t(offset + 1), 3, 0);
                f.bytes = bytes;
                out.push_back(f);
            }
        }
    }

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
            const std::size_t count_offset = 50;
            if (bytes.size() >= count_offset + 4) {
                bytes[count_offset + 0] = 10;
                bytes[count_offset + 1] = 0;
                bytes[count_offset + 2] = 0;
                bytes[count_offset + 3] = 0;
            }
            MalformedFixture f;
            f.entry.file_name = "bad-vmd-counts.vmd";
            f.entry.expect = "parse-error";
            f.bytes = bytes;
            out.push_back(f);
        }
    }
    return out;
}

void verify_pmx_file(const std::string &real_path, const std::string &label, const io::PmxFile &spec,
                     const Counts &counts, OperatorResult *result) {
    std::vector<std::uint8_t> bytes;
    std::string err;
    if (!read_file_bytes(real_path, bytes, &err)) {
        result->log.push_back(log_line(LogLevel::Fail, label + ": " + err));
        result->ok = false;
        return;
    }
    io::PmxFile got;
    if (!parse_pmx(bytes, got, &err)) {
        result->log.push_back(
            log_line(LogLevel::Fail, label + ": independent byte parser rejected our output: " + err));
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
    result->log.push_back(log_line(
        LogLevel::Ok, label + ": " + std::to_string(counts.vertices) + " vertices, " + std::to_string(counts.bones) +
                          " bones, " + std::to_string(counts.rigid_bodies) + " rigid bodies, " +
                          std::to_string(counts.joints) + " joints, " + std::to_string(counts.morphs) + " morphs, " +
                          std::to_string(counts.soft_bodies) + " soft bodies (field-by-field)"));
}

void verify_vmd_file(const std::string &real_path, const std::string &label, const io::VmdFile &spec,
                     OperatorResult *result) {
    std::vector<std::uint8_t> bytes;
    std::string err;
    if (!read_file_bytes(real_path, bytes, &err)) {
        result->log.push_back(log_line(LogLevel::Fail, label + ": " + err));
        result->ok = false;
        return;
    }
    io::VmdFile got;
    if (!parse_vmd(bytes, got, &err)) {
        result->log.push_back(
            log_line(LogLevel::Fail, label + ": independent byte parser rejected our output: " + err));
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

struct FrozenAnchor {
    const char *logical_path;
    const char *sha256;
};

const FrozenAnchor kFrozenAnchors[] = {
    {"assets/fixtures/single-body-drop.vmd", "2b453164b15c39cdf274f1aec16fe5c0de7d3f45d1483bfe9f2a1d46c29387f2"},
    {"assets/fixtures/single-joint-pendulum.vmd", "2aa06659421b8070f52c62bfb29c9ce06808ccc2032a8cfc7ed3195b638c1f25"},
    {"assets/fixtures/chain-hang.vmd", "6293cb57cf4986381c93fff38ad415ca6dac2877e9dee3521b1429577cb370de"},
    {"assets/fixtures/single-leg-ik.vmd", "b8232d8c433840f145d43c23a76b4a98b285d212eb0ae7876d8eb110022a4ce7"},
    {"assets/fixtures/append-chain.vmd", "d7db00874751b8ae0cecdaa9b84d38667d10b4347fe084116ab13feb3561e7fc"},
    {"assets/fixtures/collision-pair.vmd", "f667e3675128d6918b14ffb0dd535ba68dc91c5a6f9aafc4412aa4df8d7c66c3"},
    {"assets/fixtures/pmx21-soft-body.vmd", "edfbb15d7b3636e02efadaaaab9e2f2c9267dcf1afabf29e4f62128bc60d5e7d"},
    {"assets/fixtures/ik-toggle-on.vmd", "ef6ca6894900d423e8610425ba199b57cd3df2edf1965d4976136c517f2cb90a"},
    {"assets/fixtures/ik-toggle-off.vmd", "1c531c5b612d98ebd193f1a3800d73408a62d9bd3642090c7e25d7337d957799"},
};

const FrozenAnchor *find_frozen_anchor(const std::string &logical_path) {
    for (const FrozenAnchor &anchor : kFrozenAnchors) {
        if (logical_path == anchor.logical_path)
            return &anchor;
    }
    return nullptr;
}

bool frozen_anchors_match(const std::vector<ManifestEntry> &entries, std::string *error) {
    std::vector<std::string> declared;
    const auto add = [](std::vector<std::string> &list, const std::string &item) {
        for (const std::string &existing : list)
            if (existing == item)
                return;
        list.push_back(item);
    };
    for (const ManifestEntry &entry : entries) {
        if (!entry.pollution.empty())
            add(declared, entry.logical_path);
    }
    std::vector<std::string> anchored;
    std::vector<std::string> missing;
    for (const FrozenAnchor &anchor : kFrozenAnchors) {
        add(anchored, anchor.logical_path);
        bool found = false;
        for (const std::string &path : declared)
            if (path == anchor.logical_path)
                found = true;
        if (!found)
            missing.push_back(anchor.logical_path);
    }
    std::vector<std::string> unanchored;
    for (const std::string &path : declared) {
        if (find_frozen_anchor(path) == nullptr)
            unanchored.push_back(path);
    }
    if (missing.empty() && unanchored.empty())
        return true;
    std::string message = "the pollution declarations do not match the frozen-anchor registry: ";
    if (!missing.empty()) {
        message += "anchored but no Fixture declares pollution: ";
        for (const std::string &path : missing)
            message += path + " ";
    }
    if (!unanchored.empty()) {
        message += "a Fixture declares pollution but the registry has no frozen value for it: ";
        for (const std::string &path : unanchored)
            message += path + " ";
    }
    if (error != nullptr)
        *error = message;
    return false;
}

std::string manifest_json(const std::vector<ManifestEntry> &entries, const std::vector<MalformedEntry> &malformed) {
    std::string out;
    out += "{\n";
    out += "  \"generator\": \"generate_fixtures\",\n";
    out += "  \"note\": \"paths are logical (assets/fixtures/...); sha256 is over the exact bytes THIS RUN "
           "produced. For entries whose pollution is non-empty (registered historical negatives) the committed "
           "file keeps the frozen bytes: pollution.frozen_sha256 is what is committed (pinned by "
           "assets/oracle/**/provenance.json), sha256 is what the current writer produces — the two differ "
           "for those entries since t24 fixed the camera interpolation in-group byte order, and those bytes are "
           "not regenerated\",\n";
    out += "  \"fixtures\": [\n";
    for (std::size_t i = 0; i < entries.size(); ++i) {
        const ManifestEntry &e = entries[i];
        out += "    {\n";
        out += "      \"path\": " + quote(escape_json(e.logical_path)) + ",\n";
        out += "      \"kind\": " + quote(e.kind) + ",\n";
        out += "      \"serves\": " + quote(e.serves) + ",\n";
        out += "      \"counts\": " + e.counts_json + ",\n";
        out += "      \"key_frames\": " + e.key_frames_json + ",\n";
        if (e.kind == "vmd") {
            out += "      \"vmd_kind\": " + quote(vmd_kind_name(e.vmd_kind)) + ",\n";
            out += "      \"tracks\": " + segments_json(e.tracks) + ",\n";
            out += "      \"measures\": " + quote(segment_name(e.measures)) + ",\n";
            if (e.pollution.empty()) {
                out += "      \"pollution\": \"\",\n";
            } else {
                const FrozenAnchor *anchor = find_frozen_anchor(e.logical_path);
                out += "      \"pollution\": {\n";
                out += "        \"note\": " + quote(escape_json(e.pollution)) + ",\n";
                out += "        \"frozen_sha256\": " +
                       quote(anchor != nullptr ? std::string(anchor->sha256) : std::string()) + "\n";
                out += "      },\n";
            }
        }
        out += "      \"sha256\": " + quote(e.sha256) + "\n";
        out += std::string("    }") + (i + 1 == entries.size() ? "" : ",") + "\n";
    }
    out += "  ],\n";
    out += "  \"malformed\": [\n";
    for (std::size_t i = 0; i < malformed.size(); ++i) {
        const MalformedEntry &e = malformed[i];
        out += "    {\n";
        out += "      \"path\": " + quote(std::string(kLogicalPrefix) + "malformed/" + e.file_name) + ",\n";
        out += "      \"expected\": " + quote(e.expect) + ",\n";
        out += "      \"observed\": " + quote(escape_json(e.observed)) + "\n";
        out += std::string("    }") + (i + 1 == malformed.size() ? "" : ",") + "\n";
    }
    out += "  ]\n";
    out += "}\n";
    return out;
}

bool read_text(const std::string &path, std::string *text, std::string *err) {
    std::ifstream file(std::filesystem::path(io::utf8_to_wide(path)), std::ios::binary);
    if (!file) {
        if (err != nullptr)
            *err = "cannot open " + path;
        return false;
    }
    text->assign(std::istreambuf_iterator<char>(file), std::istreambuf_iterator<char>());
    return true;
}

// README.md 是产物，它的散文住在 assets/fixtures/README.template.md（src/ 之外）：构建把模板拷到 exe
// 旁边，生成器只往两处空位里缝表格。模板缺失时点名失败，而不是写一份没有散文的 README。
bool readme_md(const std::vector<ManifestEntry> &entries, const std::vector<MalformedEntry> &malformed,
               std::string *out, std::string *error) {
    const std::string template_path = path_join(executable_dir(), path_join("fixtures", "README.template.md"));
    std::string text;
    std::string read_error;
    if (!read_text(template_path, &text, &read_error)) {
        if (error != nullptr)
            *error = read_error + " (the build copies assets/fixtures/README.template.md to <exe dir>/fixtures/)";
        return false;
    }
    std::string fixture_rows;
    for (const ManifestEntry &e : entries) {
        const std::string kind_text = e.kind == "vmd" ? std::string("vmd(") + vmd_kind_name(e.vmd_kind) + ")" : e.kind;
        fixture_rows += "| " + e.logical_path + " | " + kind_text + " | " + e.serves + " | " + e.counts_json + " | " +
                        e.key_frames_json + " |\n";
    }
    std::string malformed_rows;
    for (const MalformedEntry &e : malformed) {
        malformed_rows += "| " + std::string(kLogicalPrefix) + "malformed/" + e.file_name + " | " + e.expect + " | " +
                          (e.observed.empty() ? std::string("-") : e.observed) + " |\n";
    }
    const std::string fixtures_slot = "{{FIXTURES}}\n";
    const std::string malformed_slot = "{{MALFORMED}}\n";
    const std::size_t fixtures_at = text.find(fixtures_slot);
    const std::size_t malformed_at = text.find(malformed_slot);
    if (fixtures_at == std::string::npos || malformed_at == std::string::npos) {
        if (error != nullptr)
            *error = template_path + " carries no {{FIXTURES}} / {{MALFORMED}} slot";
        return false;
    }
    text.replace(malformed_at, malformed_slot.size(), malformed_rows);
    text.replace(fixtures_at, fixtures_slot.size(), fixture_rows);
    *out = text;
    return true;
}

}

Operator make_generate_fixtures_operator() {
    Operator op{"generate_fixtures", {kWayExecute, false, false, OperatorVisibility::Visible, false}};
    op.summary = "write sample models and motions from a spec directory, or the recipe set (plus a few "
                 "deliberately broken files and a manifest)";
    op.params = {OperatorParam{"output-dir", true, "directory to write the samples into (created if it does not exist)",
                               "", ParamType::Text},
                 OperatorParam{"spec-dir", false,
                               "directory of .spec files: write <id>.pmx and <id>.vmd for each one instead of the "
                               "recipe set",
                               "", ParamType::Text}};
    op.execute = [](const Params &params) -> OperatorResult {
        OperatorResult result;
        const std::string output_dir = params.at("output-dir");
        if (const auto spec_dir = params.find("spec-dir"); spec_dir != params.end()) {
            dsl::generate_from_spec_dir(spec_dir->second, output_dir, result);
            return result;
        }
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

        auto record_vmd = [&](const Fixture &fixture) {
            const std::string name = fixture.id + ".vmd";
            const std::string path = path_join(output_dir, name);
            std::string write_error;
            std::vector<std::string> warnings;
            if (!io::write_vmd(path, fixture.vmd, &write_error, &warnings)) {
                result.log.push_back(log_line(LogLevel::Fail, name + ": " + write_error));
                result.ok = false;
                return;
            }
            for (const std::string &warning : warnings)
                result.log.push_back(log_line(LogLevel::Warn, name + ": " + warning));

            const std::vector<VmdSegment> tracks = tracks_of(fixture.vmd);
            std::vector<std::string> violations;
            const std::string class_problem = vmd_class_problem(fixture.vmd_kind, fixture.vmd);
            if (!class_problem.empty())
                violations.push_back(class_problem);
            const std::string discipline_problem = channel_discipline_problem(fixture.measures, tracks);
            if (!discipline_problem.empty())
                violations.push_back(discipline_problem);
            for (const std::string &violation : violations) {
                if (fixture.known_pollution.empty()) {
                    result.log.push_back(log_line(LogLevel::Fail, name + ": " + violation));
                    result.ok = false;
                } else {
                    result.log.push_back(log_line(
                        LogLevel::Warn, name + ": " + violation +
                                            " (registered historical violation: " + fixture.known_pollution + ")"));
                }
            }

            std::vector<std::uint8_t> bytes;
            read_file_bytes(path, bytes, nullptr);
            const std::string fresh_sha256 = sha256_hex(bytes);
            const FrozenAnchor *anchor = find_frozen_anchor(std::string(kLogicalPrefix) + name);
            if (anchor != nullptr && anchor->sha256 != fresh_sha256) {
                result.log.push_back(
                    log_line(LogLevel::Warn,
                             name +
                                 ": the bytes generated this time differ from the frozen value "
                                 "(registered " +
                                 anchor->sha256 + ", this time " + fresh_sha256 +
                                 ") -- a registered historical violation is anchored by value and never regenerated"));
            }
            entries.push_back(ManifestEntry{std::string(kLogicalPrefix) + name, "vmd", fixture.serves,
                                            vmd_counts_json(fixture.vmd), vmd_key_frames_json(fixture.vmd),
                                            fixture.vmd_kind, tracks, fixture.measures, fixture.known_pollution,
                                            fresh_sha256});
            verify_vmd_file(path, "fixtures/" + name, fixture.vmd, &result);
        };

        for (const Fixture &fixture : make_fixtures()) {
            std::string err;
            const std::string pmx_name = fixture.id + ".pmx";
            const std::string pmx_path = path_join(output_dir, pmx_name);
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
                entries.push_back(ManifestEntry{std::string(kLogicalPrefix) + pmx_name,
                                                "pmx",
                                                fixture.serves,
                                                counts_json(counts_of(fixture.pmx)),
                                                "{}",
                                                VmdKind::kModelMotion,
                                                {},
                                                VmdSegment::kNone,
                                                std::string(),
                                                sha256_hex(bytes)});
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
                    entries.push_back(ManifestEntry{std::string(kLogicalPrefix) + name,
                                                    "pmx",
                                                    fixture.serves,
                                                    counts_json(counts_of(fixture.pmx_second)),
                                                    "{}",
                                                    VmdKind::kModelMotion,
                                                    {},
                                                    VmdSegment::kNone,
                                                    std::string(),
                                                    sha256_hex(bytes)});
                    verify_pmx_file(path, "fixtures/" + name, fixture.pmx_second, counts_of(fixture.pmx_second),
                                    &result);
                }
            }

            if (fixture.has_vmd)
                record_vmd(fixture);
        }

        std::vector<MalformedEntry> malformed_entries;
        for (const MalformedFixture &malformed : make_malformed()) {
            MalformedEntry entry = malformed.entry;
            const std::string path = path_join(malformed_dir, entry.file_name);
            std::string err;
            if (!write_bytes(path, malformed.bytes, &err)) {
                result.log.push_back(log_line(LogLevel::Fail, "malformed/" + entry.file_name + ": " + err));
                result.ok = false;
                malformed_entries.push_back(entry);
                continue;
            }
            const bool is_pmx =
                entry.file_name.size() > 4 && entry.file_name.compare(entry.file_name.size() - 4, 4, ".pmx") == 0;
            io::PmxFile pmx;
            io::VmdFile vmd;
            std::vector<std::string> problems;
            std::string parse_err;
            const bool parsed =
                is_pmx ? parse_pmx(malformed.bytes, pmx, &parse_err) : parse_vmd(malformed.bytes, vmd, &parse_err);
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
                result.log.push_back(log_line(LogLevel::Ok, "malformed/" + entry.file_name +
                                                                " rejected as expected: " + entry.observed));
            } else {
                result.log.push_back(
                    log_line(LogLevel::Fail, "malformed/" + entry.file_name + " was NOT rejected: " + entry.observed));
                result.ok = false;
            }
            malformed_entries.push_back(entry);
        }

        {
            std::string frozen_error;
            if (!frozen_anchors_match(entries, &frozen_error)) {
                result.log.push_back(log_line(LogLevel::Fail, "frozen-anchor registry: " + frozen_error));
                result.ok = false;
                return result;
            }
        }
        const std::string manifest = manifest_json(entries, malformed_entries);
        std::string readme;
        std::string readme_error;
        if (!readme_md(entries, malformed_entries, &readme, &readme_error)) {
            result.log.push_back(log_line(LogLevel::Fail, "README template: " + readme_error));
            result.ok = false;
            return result;
        }
        std::string err;
        const std::vector<std::uint8_t> manifest_bytes(manifest.begin(), manifest.end());
        const std::vector<std::uint8_t> readme_bytes(readme.begin(), readme.end());
        if (!write_bytes(path_join(output_dir, "manifest.json"), manifest_bytes, &err) ||
            !write_bytes(path_join(output_dir, "README.md"), readme_bytes, &err)) {
            result.log.push_back(log_line(LogLevel::Fail, "manifest/README: " + err));
            result.ok = false;
            return result;
        }
        result.log.push_back(
            log_line(LogLevel::Info, "manifest.json: " + std::to_string(entries.size()) + " fixture files, " +
                                         std::to_string(malformed_entries.size()) + " malformed samples"));
        result.log.push_back(result.ok ? log_line(LogLevel::Ok, "generate_fixtures")
                                       : log_line(LogLevel::Fail, "generate_fixtures: verification failed"));
        return result;
    };
    return op;
}

}
}
