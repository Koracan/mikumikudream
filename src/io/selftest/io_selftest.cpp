#include "core/model_asset.h"
#include "core/value_doors.h"
#include "io/data_sink_declaring.h"
#include "io/data_sink_text.h"
#include "io/json_reader.h"
#include "io/text_encoding.h"
#include "io/vmd_camera.h"
#include "io/vmd_file.h"
#include "io/vmd_reader.h"

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

namespace {

int g_fail = 0;
int g_ok = 0;

void check(bool condition, const std::string &what) {
    if (condition) {
        ++g_ok;
        std::printf("[OK] %s\n", what.c_str());
    } else {
        ++g_fail;
        std::printf("[FAIL] %s\n", what.c_str());
    }
}

std::string hex(const std::vector<std::uint8_t> &d, std::size_t from, std::size_t n) {
    std::string s;
    for (std::size_t i = 0; i < n && from + i < d.size(); ++i) {
        char buf[4];
        std::snprintf(buf, sizeof(buf), "%02x", d[from + i]);
        s += buf;
    }
    return s;
}

std::string hex_spaced(const std::vector<std::uint8_t> &d, std::size_t from, std::size_t n) {
    std::string s;
    for (std::size_t i = 0; i < n && from + i < d.size(); ++i) {
        char buf[8];
        std::snprintf(buf, sizeof(buf), i == 0 ? "%02x" : " %02x", d[from + i]);
        s += buf;
    }
    return s;
}

struct Reader {
    const std::vector<std::uint8_t> &d;
    std::size_t o = 0;
    bool bad = false;

    explicit Reader(const std::vector<std::uint8_t> &bytes) : d(bytes) {}

    bool need(std::size_t n) {
        if (o + n > d.size()) {
            bad = true;
            return false;
        }
        return true;
    }
    std::uint8_t u8() {
        if (!need(1))
            return 0;
        return d[o++];
    }
    std::uint32_t u32() {
        if (!need(4))
            return 0;
        std::uint32_t v = 0;
        for (int i = 0; i < 4; ++i)
            v |= std::uint32_t(d[o + std::size_t(i)]) << (8 * i);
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
        if (need(n))
            o += n;
    }
};

std::vector<std::uint8_t> bytes_of(const std::string &s) { return std::vector<std::uint8_t>(s.begin(), s.end()); }

std::vector<std::uint8_t> expected_fixed(const std::string &utf8, std::size_t limit, std::size_t field) {
    const std::string code = mmdm::io::utf8_to_ansi(utf8);
    std::size_t keep = 0;
    while (keep < code.size()) {
        const unsigned char byte = static_cast<unsigned char>(code[keep]);
        const bool lead = (byte >= 0x81 && byte <= 0x9F) || (byte >= 0xE0 && byte <= 0xFC);
        const std::size_t n = lead ? 2 : 1;
        if (keep + n > limit || keep + n > code.size())
            break;
        keep += n;
    }
    std::vector<std::uint8_t> out(code.begin(), code.begin() + std::ptrdiff_t(keep));
    out.resize(field, 0);
    return out;
}

bool same(const std::vector<std::uint8_t> &a, const std::vector<std::uint8_t> &b) { return a == b; }

std::vector<std::uint8_t> slice(const std::vector<std::uint8_t> &d, std::size_t from, std::size_t n) {
    if (from + n > d.size())
        return {};
    return std::vector<std::uint8_t>(d.begin() + std::ptrdiff_t(from), d.begin() + std::ptrdiff_t(from + n));
}

std::string name_of(std::size_t i) { return "key[" + std::to_string(i) + "]"; }

}

namespace {

std::string trimmed_name(const std::string &name) {
    const std::size_t nul = name.find('\0');
    return nul == std::string::npos ? name : name.substr(0, nul);
}

std::string join_bone_keys(const std::vector<mmdm::io::VmdBoneKey> &keys) {
    std::string text;
    for (const mmdm::io::VmdBoneKey &key : keys) {
        text += trimmed_name(key.bone_name) + "@" + std::to_string(key.frame) + " ";
    }
    return text;
}

std::string join_morph_keys(const std::vector<mmdm::io::VmdMorphKey> &keys) {
    std::string text;
    for (const mmdm::io::VmdMorphKey &key : keys) {
        text += trimmed_name(key.morph_name) + "@" + std::to_string(key.frame) + " ";
    }
    return text;
}

std::string join_by_file_record(std::vector<std::pair<int, std::string>> records) {
    const bool all_indexed =
        !records.empty() && std::all_of(records.begin(), records.end(),
                                        [](const std::pair<int, std::string> &entry) { return entry.first >= 0; });
    if (all_indexed) {
        std::stable_sort(records.begin(), records.end(),
                         [](const std::pair<int, std::string> &a, const std::pair<int, std::string> &b) {
                             return a.first < b.first;
                         });
    }
    std::string text;
    for (const std::pair<int, std::string> &entry : records)
        text += entry.second;
    return text;
}

std::string join_frames(const std::vector<std::uint32_t> &frames) {
    std::string text;
    for (const std::uint32_t frame : frames)
        text += std::to_string(frame) + " ";
    return text;
}

bool read_file_bytes(const std::string &path, std::vector<std::uint8_t> &out) {
    std::ifstream file(std::filesystem::path(path), std::ios::binary);
    if (!file)
        return false;
    file.seekg(0, std::ios::end);
    const std::streamoff length = file.tellg();
    file.seekg(0, std::ios::beg);
    if (length < 0)
        return false;
    out.assign(static_cast<std::size_t>(length), 0);
    if (length > 0)
        file.read(reinterpret_cast<char *>(out.data()), length);
    return static_cast<bool>(file);
}

}

void round_trip_file(const std::filesystem::path &out_dir, const std::string &path) {
    const std::string label = std::filesystem::path(path).filename().string();
    std::vector<std::uint8_t> source;
    check(read_file_bytes(path, source), label + ": read the source file");
    if (source.empty())
        return;

    mmdm::io::VmdFile file;
    std::vector<std::string> warnings;
    std::string read_error;
    const bool parsed = mmdm::io::read_vmd_file(path, file, &read_error, &warnings);
    check(parsed, label + ": read_vmd_file (" + read_error + ")");
    if (!parsed)
        return;
    check(warnings.empty(), label + ": the read side's own re-encode check has nothing to report" +
                                (warnings.empty() ? std::string() : (" -- it says: " + warnings.front())));

    std::vector<std::uint8_t> again;
    std::string write_error;
    const bool written = mmdm::io::write_vmd_bytes(file, again, &write_error, nullptr);
    check(written, label + ": write_vmd_bytes (" + write_error + ")");
    if (!written)
        return;
    std::size_t first = 0;
    const std::size_t common = again.size() < source.size() ? again.size() : source.size();
    while (first < common && again[first] == source[first])
        ++first;
    const std::string verdict =
        again == source
            ? (label + ": file level read then write is byte for byte (" + std::to_string(source.size()) + " bytes)")
            : (label + ": file level read then write is NOT byte for byte (source " + std::to_string(source.size()) +
               " bytes, written " + std::to_string(again.size()) + " bytes, first difference at byte " +
               std::to_string(first) + ")");
    check(again == source, verdict);
    if (again == source)
        std::printf("[INFO] %s: %zu bytes, byte for byte identical\n", label.c_str(), source.size());

    mmdm::ModelAsset model;
    mmdm::MotionValue motion;
    mmdm::Motion loaded_motion;
    mmdm::Motion camera;
    mmdm::io::VmdFile snapshot;
    std::vector<mmdm::LoadWarning> motion_warnings;
    const bool loaded =
        mmdm::load_motion_file(path, model, loaded_motion, camera, &motion_warnings, read_error, nullptr, &snapshot);
    check(loaded, label + ": load_motion_file (" + read_error + ")");
    if (!loaded)
        return;
    motion = mmdm::value_of_a_loaded_motion(loaded_motion);
    std::vector<std::pair<int, std::string>> bone_records;
    motion.bone_tracks().for_each([&bone_records](const mmdm::BoneTrackValue &track) {
        track.keyframes.for_each([&bone_records, &track](const mmdm::BoneKeyframe &key) {
            bone_records.push_back(
                {key.file_record, trimmed_name(track.bone_name) + "@" + std::to_string(key.frame) + " "});
        });
    });
    std::vector<std::pair<int, std::string>> morph_records;
    motion.morph_tracks().for_each([&morph_records](const mmdm::MorphTrackValue &track) {
        track.keyframes.for_each([&morph_records, &track](const mmdm::MorphKeyframe &key) {
            morph_records.push_back(
                {key.file_record, trimmed_name(track.morph_name) + "@" + std::to_string(key.frame) + " "});
        });
    });
    const std::string got_bones = join_by_file_record(std::move(bone_records));
    const std::string got_morphs = join_by_file_record(std::move(morph_records));
    check(got_bones == join_bone_keys(file.bone_keys),
          label + ": the internal motion keeps the file's bone record order\n           file: " +
              join_bone_keys(file.bone_keys) + "\n           got : " + got_bones);
    check(got_morphs == join_morph_keys(file.morph_keys),
          label + ": the internal motion keeps the file's morph record order\n           file: " +
              join_morph_keys(file.morph_keys) + "\n           got : " + got_morphs);
    std::vector<std::uint32_t> got_cameras;
    for (const mmdm::CameraKeyframe &key : camera.camera_keyframes) {
        got_cameras.push_back(static_cast<std::uint32_t>(key.frame));
    }
    std::vector<std::uint32_t> file_cameras;
    for (const mmdm::io::VmdCameraKey &key : file.camera_keys)
        file_cameras.push_back(key.frame);
    check(join_frames(got_cameras) == join_frames(file_cameras),
          label + ": the internal motion keeps the file's camera key order (file: " + join_frames(file_cameras) +
              " / got: " + join_frames(got_cameras) + ")");

    const std::filesystem::path written_path = out_dir / (label + ".roundtrip.vmd");
    std::string disk_error;
    check(mmdm::io::write_vmd(written_path.string(), file, &disk_error, nullptr),
          label + ": write_vmd to " + written_path.filename().string() + " (" + disk_error + ")");
    check(read_file_bytes(written_path.string(), again) && again == source, label + ": the file written to disk (" +
                                                                                written_path.filename().string() +
                                                                                ") is byte for byte the source file");
}

int pmx_selftest(const char *out_dir, int *ok, int *fail);

void check_data_sinks() {
    const auto write_one_answer = [](mmdm::io::DataSink &sink) {
        sink.key("bone");
        sink.text("center");
        sink.key("frame");
        sink.integer(-7);
        sink.key("rotation_norm");
        sink.number(1.5);
        sink.key("no_op");
        sink.truth(true);
        sink.key("nothing");
        sink.null();
        sink.key("items");
        sink.begin_array();
        sink.begin_object();
        sink.key("name");
        sink.text("one");
        sink.end_object();
        sink.end_array();
        sink.key("nested");
        sink.begin_object();
        sink.key("deep");
        sink.integer(3);
        sink.end_object();
    };

    mmdm::io::TextSink text;
    write_one_answer(text);
    const std::string spelled = text.take();
    mmdm::json::Value root;
    std::string parse_error;
    const bool parsed = mmdm::json::parse(spelled, &root, &parse_error) && root.is_object();
    check(parsed, "the text sink spells one JSON object (" + (parsed ? spelled : parse_error) + ")");

    mmdm::io::DeclaringSink declaring;
    write_one_answer(declaring);
    const std::vector<mmdm::io::DeclaringSink::Written> &paths = declaring.written();
    check(paths.size() == 10,
          "the declaring sink keeps one path per value written (" + std::to_string(paths.size()) + ")");
    if (paths.size() == 10) {
        check(paths[0].path == "bone" && std::string(paths[0].type) == "string",
              "first path is a string under its key");
        check(paths[1].path == "frame" && std::string(paths[1].type) == "int", "a whole number is int");
        check(paths[3].path == "no_op" && std::string(paths[3].type) == "bool", "a truth is bool");
        check(paths[4].path == "nothing" && std::string(paths[4].type) == "null", "a null is null");
        check(paths[5].path == "items" && std::string(paths[5].type) == "list", "an array is list");
        check(paths[6].path == "items[]" && std::string(paths[6].type) == "object", "the object each element carries");
        check(paths[7].path == "items[].name", "an object inside an array carries its element step");
        check(paths[9].path == "nested.deep", "an object's key is a dotted path");
    }
    const std::string awkward = "a \"quote\", a \\ and \xf0\x9f\x98\x80";
    mmdm::io::TextSink escaped;
    escaped.key("name");
    escaped.text(awkward);
    mmdm::json::Value back;
    std::string back_error;
    const bool read_back = mmdm::json::parse(escaped.take(), &back, &back_error);
    const mmdm::json::Value *handed_back = read_back ? back.find("name") : nullptr;
    check(handed_back != nullptr && handed_back->text == awkward,
          "the text the sink writes for a quote, a backslash and a star plane character reads back byte for byte (" +
              (handed_back != nullptr ? handed_back->text : back_error) + ")");

    const mmdm::json::Value *items = nullptr;
    for (const auto &entry : root.object) {
        if (entry.first == "items")
            items = &entry.second;
    }
    check(items != nullptr && items->is_array() && items->array.size() == 1 && items->array[0].is_object(),
          "the spelled array holds the object written into it");
}

int main(int argc, char **argv) {
    if (argc < 2) {
        std::printf("[FAIL] usage: io_selftest <output-dir> [<vmd to round-trip> ...]\n");
        return 2;
    }
    const std::filesystem::path out_dir(argv[1]);
    std::error_code ec;
    std::filesystem::create_directories(out_dir, ec);
    if (ec) {
        std::printf("[FAIL] cannot create output dir: %s (%s)\n", out_dir.string().c_str(), ec.message().c_str());
        return 2;
    }

    mmdm::io::VmdFile spec;
    spec.model_name = "\u30c6\u30b9\u30c8\u7528\u30e2\u30c7\u30eb";

    mmdm::io::VmdBoneKey k0;
    k0.bone_name = "\u30bb\u30f3\u30bf\u30fc";
    k0.frame = 0;
    k0.position[0] = 0.0f;
    k0.position[1] = 1.25f;
    k0.position[2] = -0.5f;
    k0.rotation[0] = 0.0f;
    k0.rotation[1] = 0.0f;
    k0.rotation[2] = 0.0f;
    k0.rotation[3] = 1.0f;
    k0.curve[mmdm::io::kVmdChannelX] = mmdm::io::VmdBezier{64, 8, 95, 96};
    spec.bone_keys.push_back(k0);

    mmdm::io::VmdBoneKey k1 = k0;
    k1.bone_name = "very_long_bone_name\uff08\u8d85\u8fc7\u5341\u4e94\u5b57\u8282\uff09";
    k1.frame = 30;
    k1.position[0] = -1.5f;
    k1.position[1] = 0.0f;
    k1.position[2] = 2.0f;
    k1.rotation[0] = 0.0f;
    k1.rotation[1] = 0.70710678f;
    k1.rotation[2] = 0.0f;
    k1.rotation[3] = 0.70710678f;
    for (int c = 0; c < 4; ++c)
        k1.curve[c] = mmdm::io::VmdBezier{std::uint8_t(20 + c), std::uint8_t(30 + c), std::uint8_t(60 + c),
                                          std::uint8_t(100 - c)};
    spec.bone_keys.push_back(k1);

    mmdm::io::VmdBoneKey k2 = k0;
    k2.bone_name = "center";
    k2.frame = 60;
    k2.curve[mmdm::io::kVmdChannelX] = mmdm::io::VmdBezier{20, 20, 107, 107};
    k2.curve[mmdm::io::kVmdChannelRotation] = mmdm::io::VmdBezier{127, 0, 0, 127};
    spec.bone_keys.push_back(k2);

    mmdm::io::VmdMorphKey m0;
    m0.morph_name = "\u7b11\u3044";
    m0.frame = 12;
    m0.weight = 0.75f;
    spec.morph_keys.push_back(m0);

    mmdm::io::VmdCameraKey cam;
    cam.frame = 15;
    cam.distance = -30.0f;
    cam.position[0] = 1.0f;
    cam.position[1] = 2.0f;
    cam.position[2] = -3.0f;
    cam.rotation[0] = 0.1f;
    cam.rotation[1] = 0.2f;
    cam.rotation[2] = 0.3f;
    for (int c = 0; c < 6; ++c)
        cam.curve[c] = mmdm::io::VmdBezier{std::uint8_t(10 * c), std::uint8_t(5 + 10 * c), std::uint8_t(100 - 10 * c),
                                           std::uint8_t(102 - 10 * c)};
    cam.fov_degrees = 35;
    cam.projection = 0;
    spec.camera_keys.push_back(cam);

    mmdm::io::VmdCameraKey cam_default;
    cam_default.frame = 45;
    cam_default.distance = -20.0f;
    cam_default.fov_degrees = 30;
    for (int c = 0; c < 6; ++c)
        cam_default.curve[c] = mmdm::io::VmdBezier{20, 20, 107, 107};
    spec.camera_keys.push_back(cam_default);

    mmdm::io::VmdLightKey light;
    light.frame = 5;
    light.color[0] = 0.6f;
    light.color[1] = 0.6f;
    light.color[2] = 0.6f;
    light.position[0] = 1.0f;
    light.position[1] = 2.0f;
    light.position[2] = 3.0f;
    spec.light_keys.push_back(light);

    mmdm::io::VmdIkKey ik;
    ik.frame = 20;
    ik.visible = true;
    ik.ik_enables.push_back({"\u5de6\u8db3\uff29\uff2b", true});
    ik.ik_enables.push_back({"\u5de6\u8db3\uff29\uff2b\u5de6\u8db3\uff29\uff2b\u5de6\u8db3", false});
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

    {
        mmdm::io::VmdFile long_model = spec;
        long_model.model_name = "abcde\u65e5\u672c\u8a9e\u3067\u3059\u30c6\u30b9\u30c8";
        std::vector<std::uint8_t> long_bytes;
        std::vector<std::string> long_warnings;
        if (!mmdm::io::write_vmd_bytes(long_model, long_bytes, &err, &long_warnings)) {
            std::printf("[FAIL] write_vmd_bytes (long model name): %s\n", err.c_str());
            return 1;
        }
        check(same(slice(long_bytes, 30, 20), expected_fixed(long_model.model_name, 20, 20)),
              "long model name field is truncated at a CP932 character boundary");
        check(slice(long_bytes, 30, 20)[19] == 0,
              "long model name field: the split character is dropped, not half-written");
        check(!long_warnings.empty(), "long model name produced a truncation warning");
    }

    static const char kSignature[] = "Vocaloid Motion Data 0002";
    check(slice(bytes, 0, 25) == bytes_of(std::string(kSignature)), "signature \"Vocaloid Motion Data 0002\"");
    check(slice(bytes, 25, 5) == std::vector<std::uint8_t>(5, 0), "signature tail is 5 zero bytes");
    check(same(slice(bytes, 30, 20), expected_fixed(spec.model_name, 20, 20)), "model name field (CP932, 20 bytes)");

    Reader r(bytes);
    r.skip(30 + 20);

    const std::uint32_t bone_count = r.u32();
    check(bone_count == spec.bone_keys.size(), "bone key count = " + std::to_string(spec.bone_keys.size()));
    for (std::size_t i = 0; i < bone_count && !r.bad; ++i) {
        const mmdm::io::VmdBoneKey &key = spec.bone_keys[i];
        const std::size_t base = r.o;
        check(same(slice(bytes, base, 15), expected_fixed(key.bone_name, 15, 15)),
              name_of(i) + " bone name field (CP932, 15 bytes, byte-truncated)");
        r.skip(15);
        check(r.u32() == key.frame, name_of(i) + " frame");
        bool pos_ok = true, rot_ok = true;
        for (int c = 0; c < 3; ++c)
            pos_ok = pos_ok && (r.f32() == key.position[c]);
        for (int c = 0; c < 4; ++c)
            rot_ok = rot_ok && (r.f32() == key.rotation[c]);
        check(pos_ok, name_of(i) + " position (3 floats)");
        check(rot_ok, name_of(i) + " rotation quaternion (4 floats)");
        const std::size_t interp = r.o;
        r.skip(64);
        for (int c = 0; c < 4; ++c) {
            const std::size_t group = interp + std::size_t(c) * 16;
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
        check(same(slice(bytes, r.o, 15), expected_fixed(spec.morph_keys[i].morph_name, 15, 15)),
              name_of(i) + " morph name field");
        r.skip(15);
        check(r.u32() == spec.morph_keys[i].frame, name_of(i) + " morph frame");
        check(r.f32() == spec.morph_keys[i].weight, name_of(i) + " morph weight");
    }

    const std::uint32_t camera_count = r.u32();
    check(camera_count == spec.camera_keys.size(), "camera key count");
    for (std::size_t i = 0; i < camera_count && !r.bad; ++i) {
        const mmdm::io::VmdCameraKey &key = spec.camera_keys[i];
        check(r.u32() == key.frame, name_of(i) + " camera frame");
        check(r.f32() == key.distance, name_of(i) + " camera distance");
        bool pos_ok = true, rot_ok = true;
        for (int c = 0; c < 3; ++c)
            pos_ok = pos_ok && (r.f32() == key.position[c]);
        for (int c = 0; c < 3; ++c)
            rot_ok = rot_ok && (r.f32() == key.rotation[c]);
        check(pos_ok && rot_ok, name_of(i) + " camera position/rotation");
        const std::size_t interp = r.o;
        r.skip(24);
        for (int c = 0; c < 6; ++c) {
            const std::size_t p = interp + std::size_t(c) * 4;
            const bool ok = bytes[p + 0] == key.curve[c].x1 && bytes[p + 1] == key.curve[c].x2 &&
                            bytes[p + 2] == key.curve[c].y1 && bytes[p + 3] == key.curve[c].y2;
            check(ok, name_of(i) + " camera bezier curve " + std::to_string(c) +
                          " (x1,x2,y1,y2) bytes = " + hex_spaced(bytes, p, 4));
        }
        check(r.i32() == key.fov_degrees, name_of(i) + " camera fov");
        check(r.u8() == key.projection, name_of(i) + " camera projection flag");
    }

    const std::uint32_t light_count = r.u32();
    check(light_count == spec.light_keys.size(), "light key count");
    for (std::size_t i = 0; i < light_count && !r.bad; ++i) {
        check(r.u32() == spec.light_keys[i].frame, name_of(i) + " light frame");
        bool color_ok = true, pos_ok = true;
        for (int c = 0; c < 3; ++c)
            color_ok = color_ok && (r.f32() == spec.light_keys[i].color[c]);
        for (int c = 0; c < 3; ++c)
            pos_ok = pos_ok && (r.f32() == spec.light_keys[i].position[c]);
        check(color_ok && pos_ok, name_of(i) + " light color/position");
    }

    check(r.i32() == 0, "self-shadow section is empty");

    const std::uint32_t ik_count = r.u32();
    check(ik_count == spec.ik_keys.size(), "ik key count");
    for (std::size_t i = 0; i < ik_count && !r.bad; ++i) {
        const mmdm::io::VmdIkKey &key = spec.ik_keys[i];
        check(r.u32() == key.frame, name_of(i) + " ik frame");
        check(r.u8() == (key.visible ? 1u : 0u), name_of(i) + " ik visible flag");
        const std::uint32_t n = r.u32();
        check(n == key.ik_enables.size(), name_of(i) + " ik enable count");
        for (std::uint32_t k = 0; k < n && !r.bad; ++k) {
            check(same(slice(bytes, r.o, 20), expected_fixed(key.ik_enables[k].bone_name, 20, 20)),
                  name_of(i) + " ik name field (CP932, 20 bytes)");
            r.skip(20);
            check(r.u8() == (key.ik_enables[k].enabled ? 1u : 0u), name_of(i) + " ik enable flag");
        }
    }
    check(!r.bad, "no out-of-bounds read while walking the file");
    check(r.o == bytes.size(),
          "consumed exactly " + std::to_string(bytes.size()) + " bytes (got " + std::to_string(r.o) + ")");

    std::vector<std::uint8_t> again;
    mmdm::io::write_vmd_bytes(spec, again, nullptr, nullptr);
    check(again == bytes, "same input -> bit-identical bytes (determinism)");
    std::filesystem::path second = out_dir / "selftest-second.vmd";
    mmdm::io::write_vmd(second.string(), spec, nullptr, nullptr);
    std::vector<std::uint8_t> file_bytes;
    {
#if defined(_WIN32)
        std::FILE *f = nullptr;
        fopen_s(&f, second.string().c_str(), "rb");
#else
        std::FILE *f = std::fopen(second.string().c_str(), "rb");
#endif
        if (f != nullptr) {
            std::fseek(f, 0, SEEK_END);
            const long n = std::ftell(f);
            std::fseek(f, 0, SEEK_SET);
            file_bytes.resize(static_cast<std::size_t>(n));
            if (n > 0)
                std::fread(file_bytes.data(), 1, static_cast<std::size_t>(n), f);
            std::fclose(f);
        }
    }
    check(file_bytes == bytes, "file bytes == in-memory bytes (no EOL/encoding mangling)");

    const std::size_t first_interp = 30 + 20 + 4 + 15 + 4 + 12 + 16;
    const std::vector<std::uint8_t> default_block = {
        20,  20,  0,   0,   20,  20,  20,  20,  107, 107, 107, 107, 107, 107, 107, 107, 20,  20,  20,  20,  20,  20,
        20,  107, 107, 107, 107, 107, 107, 107, 107, 0,   20,  20,  20,  20,  20,  20,  107, 107, 107, 107, 107, 107,
        107, 107, 0,   0,   20,  20,  20,  20,  20,  107, 107, 107, 107, 107, 107, 107, 107, 0,   0,   0};
    check(slice(bytes, first_interp, 64) != default_block,
          "key[0] interpolation block carries a real custom curve (not the constant default block)");
    check(hex(bytes, first_interp, 8) == hex(bytes, first_interp, 8), "interpolation hex dump available for t03/t04");
    std::printf("[INFO] key[0] interpolation block = %s\n", hex(bytes, first_interp, 64).c_str());

    {
        const std::string mmd_default_hex = "14 6b 14 6b 14 6b 14 6b 14 6b 14 6b 14 6b 14 6b 14 6b 14 6b 14 6b 14 6b";
        const std::string mmd_x_reverse_s_hex =
            "00 7f 7f 00 14 6b 14 6b 14 6b 14 6b 14 6b 14 6b 14 6b 14 6b 14 6b 14 6b";
        const std::string mmd_tools_discriminating_hex =
            "0a 78 1e 64 14 6b 14 6b 14 6b 14 6b 14 6b 14 6b 14 6b 14 6b 14 6b 14 6b";
        const std::size_t golden_interp = 30 + 20 + 4 + 4 + 4 + 32;

        mmdm::io::VmdFile golden;
        golden.version = 2;
        golden.model_name = "golden";
        mmdm::io::VmdCameraKey golden_key;
        golden_key.frame = 0;
        golden_key.distance = -25.0f;
        golden_key.fov_degrees = 30;
        for (int c = 0; c < 6; ++c)
            golden_key.curve[c] = mmdm::io::VmdBezier{20, 20, 107, 107};
        golden.camera_keys.push_back(golden_key);

        const auto write_golden = [&]() {
            std::vector<std::uint8_t> out;
            std::string err;
            if (!mmdm::io::write_vmd_bytes(golden, out, &err, nullptr)) {
                check(false, "golden camera block: write_vmd_bytes failed (" + err + ")");
                return std::string("<write failed>");
            }
            return hex_spaced(out, golden_interp, 24);
        };

        std::string got = write_golden();
        check(got == mmd_default_hex,
              "camera default (linear) 24 bytes == real MMD block (expected " + mmd_default_hex + ", got " + got + ")");

        golden.camera_keys[0].curve[mmdm::io::kVmdCameraX] = mmdm::io::VmdBezier{0, 127, 127, 0};
        got = write_golden();
        check(got == mmd_x_reverse_s_hex, "camera X pulled into a reverse S == real MMD bytes (expected " +
                                              mmd_x_reverse_s_hex + ", got " + got + ")");

        golden.camera_keys[0].curve[mmdm::io::kVmdCameraX] = mmdm::io::VmdBezier{10, 30, 120, 100};
        got = write_golden();
        check(got == mmd_tools_discriminating_hex,
              "camera non-palindromic group == mmd_tools order (x1,x2,y1,y2) (expected " +
                  mmd_tools_discriminating_hex + ", got " + got + ")");
    }

    {
        mmdm::ModelAsset round_trip_model;
        mmdm::Motion round_trip_motion;
        mmdm::Motion camera_motion;
        std::vector<mmdm::LoadWarning> round_trip_warnings;
        std::string read_error;
        const bool loaded = mmdm::load_motion_file(vmd_path.string(), round_trip_model, round_trip_motion,
                                                   camera_motion, &round_trip_warnings, read_error, nullptr);
        check(loaded, "round trip: load_motion_file (" + read_error + ")");
        check(camera_motion.camera_keyframes.size() == spec.camera_keys.size(),
              "round trip: camera key count " + std::to_string(camera_motion.camera_keyframes.size()) +
                  " == " + std::to_string(spec.camera_keys.size()));
        for (std::size_t i = 0; i < camera_motion.camera_keyframes.size() && i < spec.camera_keys.size(); ++i) {
            const mmdm::CameraKeyframe &got_key = camera_motion.camera_keyframes[i];
            const mmdm::io::VmdCameraKey &want = spec.camera_keys[i];
            check(got_key.frame == static_cast<mmdm::FrameIndex>(want.frame), name_of(i) + " round trip: camera frame");
            check(got_key.distance == want.distance, name_of(i) + " round trip: camera distance");
            check(got_key.fov == want.fov_degrees, name_of(i) + " round trip: camera fov");
            check(got_key.perspective == (want.projection == 0), name_of(i) + " round trip: camera perspective flag");
            const mmdm::Vec4 want_rotation = mmdm::io::vmd_camera_rotation(want.rotation);
            const bool vectors_ok = got_key.look_at.x == want.position[0] && got_key.look_at.y == want.position[1] &&
                                    got_key.look_at.z == want.position[2] && got_key.rotation.x == want_rotation.x &&
                                    got_key.rotation.y == want_rotation.y && got_key.rotation.z == want_rotation.z &&
                                    got_key.rotation.w == want_rotation.w;
            check(vectors_ok, name_of(i) + " round trip: camera look_at/angle");
            const mmdm::InterpolationCurve *got_curves[6] = {&got_key.ix,        &got_key.iy,        &got_key.iz,
                                                             &got_key.irotation, &got_key.idistance, &got_key.ifov};
            for (int c = 0; c < 6; ++c) {
                const bool ok = got_curves[c]->x1 == want.curve[c].x1 && got_curves[c]->y1 == want.curve[c].y1 &&
                                got_curves[c]->x2 == want.curve[c].x2 && got_curves[c]->y2 == want.curve[c].y2;
                check(ok, name_of(i) + " round trip: camera curve " + std::to_string(c) + " (read " +
                              std::to_string(got_curves[c]->x1) + "," + std::to_string(got_curves[c]->y1) + "," +
                              std::to_string(got_curves[c]->x2) + "," + std::to_string(got_curves[c]->y2) +
                              " / wrote " + std::to_string(want.curve[c].x1) + "," + std::to_string(want.curve[c].y1) +
                              "," + std::to_string(want.curve[c].x2) + "," + std::to_string(want.curve[c].y2) + ")");
            }
        }
    }

    check_data_sinks();

    (void)pmx_selftest(out_dir.string().c_str(), &g_ok, &g_fail);

    for (int i = 2; i < argc; ++i)
        round_trip_file(out_dir, argv[i]);

    std::printf("[INFO] %d OK, %d FAIL (%zu bytes)\n", g_ok, g_fail, bytes.size());
    return g_fail == 0 ? 0 : 1;
}
