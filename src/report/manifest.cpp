#include "report/manifest.h"

#include "core/file_ops.h"
#include "io/json_writer.h"
#include "report/json_reader.h"
#include "core/sha256.h"
#include "report/digest.h"

#include <cerrno>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <system_error>

namespace mmdm {
namespace {

using json::Value;

constexpr std::size_t kHashChunk = 1u << 20;

void set_err(std::string *err, const std::string &message) {
    if (err != nullptr)
        *err = message;
}

std::filesystem::path fs_path(const std::string &path) { return std::filesystem::u8path(path); }

std::string leaf_key(const std::string &dotted) {
    const std::size_t dot = dotted.rfind('.');
    return dot == std::string::npos ? dotted : dotted.substr(dot + 1);
}

bool fail_missing(const std::string &manifest_path, const std::string &dotted, std::string *err) {
    set_err(err, "manifest '" + manifest_path + "' is missing required field '" + dotted + "'");
    return false;
}

bool fail_type(const std::string &manifest_path, const std::string &dotted, const char *expected, std::string *err) {
    set_err(err, "manifest '" + manifest_path + "' field '" + dotted + "' must be " + expected);
    return false;
}

bool take_string(const Value &object, const std::string &dotted, const std::string &manifest_path, bool required,
                 std::string *out, std::string *err) {
    const Value *value = object.find(leaf_key(dotted));
    if (value == nullptr)
        return required ? fail_missing(manifest_path, dotted, err) : true;
    if (!value->is_string())
        return fail_type(manifest_path, dotted, "a string", err);
    if (out != nullptr)
        *out = value->text;
    return true;
}

bool take_int(const Value &object, const std::string &dotted, const std::string &manifest_path, bool required,
              long long *out, std::string *err) {
    const Value *value = object.find(leaf_key(dotted));
    if (value == nullptr)
        return required ? fail_missing(manifest_path, dotted, err) : true;
    if (!value->is_number() || !value->integral)
        return fail_type(manifest_path, dotted, "an integer", err);
    if (out != nullptr)
        *out = value->integer;
    return true;
}

bool take_double(const Value &object, const std::string &dotted, const std::string &manifest_path, bool required,
                 double *out, std::string *err) {
    const Value *value = object.find(leaf_key(dotted));
    if (value == nullptr)
        return required ? fail_missing(manifest_path, dotted, err) : true;
    if (!value->is_number())
        return fail_type(manifest_path, dotted, "a number", err);
    if (out != nullptr)
        *out = value->number;
    return true;
}

bool take_object(const Value &object, const std::string &dotted, const std::string &manifest_path, bool required,
                 const Value **out, std::string *err) {
    const Value *value = object.find(leaf_key(dotted));
    if (value == nullptr)
        return required ? fail_missing(manifest_path, dotted, err) : true;
    if (!value->is_object())
        return fail_type(manifest_path, dotted, "an object", err);
    if (out != nullptr)
        *out = value;
    return true;
}

bool take_array(const Value &object, const std::string &dotted, const std::string &manifest_path, bool required,
                const Value **out, std::string *err) {
    const Value *value = object.find(leaf_key(dotted));
    if (value == nullptr)
        return required ? fail_missing(manifest_path, dotted, err) : true;
    if (!value->is_array())
        return fail_type(manifest_path, dotted, "an array", err);
    if (out != nullptr)
        *out = value;
    return true;
}

bool read_entry(const Value &value, const std::string &manifest_path, const std::string &where, ManifestEntry *out,
                std::string *err) {
    if (!value.is_object()) {
        set_err(err, "manifest '" + manifest_path + "' " + where + " must be an object");
        return false;
    }
    if (!take_string(value, where + ".role", manifest_path, true, &out->role, err))
        return false;
    if (!take_string(value, where + ".path", manifest_path, true, &out->path, err))
        return false;
    if (!take_string(value, where + ".sha256", manifest_path, true, &out->sha256, err))
        return false;
    if (!take_int(value, where + ".bytes", manifest_path, true, &out->bytes, err))
        return false;
    if (out->role.empty()) {
        set_err(err, "manifest '" + manifest_path + "' " + where + ".role must not be empty");
        return false;
    }
    if (out->path.empty()) {
        set_err(err, "manifest '" + manifest_path + "' " + where + ".path must not be empty");
        return false;
    }
    if (!is_sha256_hex(out->sha256)) {
        set_err(err, "manifest '" + manifest_path + "' " + where + ".sha256 is not a 64-char lowercase hex digest: '" +
                         out->sha256 + "'");
        return false;
    }
    if (out->bytes < 0) {
        set_err(err, "manifest '" + manifest_path + "' " + where + ".bytes must not be negative");
        return false;
    }
    return true;
}

bool read_operator(const Value &value, const std::string &manifest_path, const std::string &where,
                   ManifestOperator *out, std::string *err) {
    if (!value.is_object()) {
        set_err(err, "manifest '" + manifest_path + "' " + where + " must be an object");
        return false;
    }
    if (!take_string(value, where + ".name", manifest_path, true, &out->name, err))
        return false;
    const Value *params = nullptr;
    if (!take_object(value, where + ".params", manifest_path, true, &params, err))
        return false;
    for (const auto &kv : params->object) {
        if (!kv.second.is_string()) {
            set_err(err, "manifest '" + manifest_path + "' " + where + ".params." + kv.first + " must be a string");
            return false;
        }
        out->params[kv.first] = kv.second.text;
    }
    return true;
}

bool read_joint_box_family(const Value &value, const std::string &where, const std::string &manifest_path,
                           ManifestJointBoxFamily *out, std::string *err) {
    if (!value.is_object()) {
        set_err(err, "manifest '" + manifest_path + "' " + where + " must be an object");
        return false;
    }
    long long judged = 0;
    long long violating = 0;
    long long axis = 0;
    if (!take_int(value, where + ".judged", manifest_path, true, &judged, err))
        return false;
    if (!take_int(value, where + ".violating", manifest_path, true, &violating, err))
        return false;
    if (!take_double(value, where + ".worst_excess", manifest_path, true, &out->worst_excess, err))
        return false;
    if (!take_string(value, where + ".worst_joint", manifest_path, true, &out->worst_joint, err))
        return false;
    if (!take_int(value, where + ".worst_axis", manifest_path, true, &axis, err))
        return false;
    out->judged = static_cast<int>(judged);
    out->violating = static_cast<int>(violating);
    out->worst_axis = static_cast<int>(axis);
    if (out->judged < 0 || out->violating < 0 || out->violating > out->judged) {
        set_err(err, "manifest '" + manifest_path + "' " + where + ".violating must be within 0..judged");
        return false;
    }
    if (out->worst_axis < -1 || out->worst_axis > 2) {
        set_err(err, "manifest '" + manifest_path + "' " + where + ".worst_axis must be -1..2");
        return false;
    }
    return true;
}

bool read_joint_box_snapshot(const Value &value, const std::string &where, const std::string &manifest_path,
                             ManifestJointBoxSnapshot *out, std::string *err) {
    if (!value.is_object()) {
        set_err(err, "manifest '" + manifest_path + "' " + where + " must be an object");
        return false;
    }
    if (!take_int(value, where + ".frame", manifest_path, true, &out->frame, err))
        return false;
    const Value *translation = nullptr;
    const Value *angular = nullptr;
    if (!take_object(value, where + ".translation", manifest_path, true, &translation, err))
        return false;
    if (!take_object(value, where + ".angular", manifest_path, true, &angular, err))
        return false;
    if (!read_joint_box_family(*translation, where + ".translation", manifest_path, &out->translation, err)) {
        return false;
    }
    if (!read_joint_box_family(*angular, where + ".angular", manifest_path, &out->angular, err))
        return false;
    if (out->frame < 0) {
        set_err(err, "manifest '" + manifest_path + "' " + where + ".frame must not be negative");
        return false;
    }
    return true;
}

bool validate_entries(const std::vector<ManifestEntry> &entries, const std::string &field, std::string *err) {
    for (std::size_t i = 0; i < entries.size(); ++i) {
        const ManifestEntry &entry = entries[i];
        const std::string where = field + "[" + std::to_string(i) + "]";
        if (entry.role.empty()) {
            set_err(err, where + ".role must not be empty");
            return false;
        }
        if (forward_slashes(entry.path).empty()) {
            set_err(err, where + ".path must not be empty");
            return false;
        }
        if (!is_sha256_hex(entry.sha256)) {
            set_err(err, where + ".sha256 is not a 64-char lowercase hex digest: '" + entry.sha256 + "'");
            return false;
        }
        if (entry.bytes < 0) {
            set_err(err, where + ".bytes must not be negative");
            return false;
        }
    }
    return true;
}

bool validate_for_write(const Manifest &manifest, std::string *err) {
    if (manifest.schema != kManifestSchema) {
        set_err(err, "manifest schema must be '" + std::string(kManifestSchema) + "', got '" + manifest.schema + "'");
        return false;
    }
    if (!(manifest.timeline.fps > 0.0) || !std::isfinite(manifest.timeline.fps)) {
        set_err(err, "timeline.fps must be a positive finite number");
        return false;
    }
    if (manifest.timeline.frames != manifest.timeline.end - manifest.timeline.start + 1) {
        set_err(err, "timeline.frames (" + std::to_string(manifest.timeline.frames) + ") != end - start + 1 (" +
                         std::to_string(manifest.timeline.end - manifest.timeline.start + 1) + ")");
        return false;
    }
    if (manifest.physics.profile_name.empty()) {
        set_err(err, "physics.profile_name must not be empty (plan section 6.1 requirement 3)");
        return false;
    }
    if (manifest.physics.profile_version < 1) {
        set_err(err, "physics.profile_version must be >= 1");
        return false;
    }
    if (!is_sha256_hex(manifest.physics.profile_sha256)) {
        set_err(err, "physics.profile_sha256 is not a 64-char lowercase hex digest: '" +
                         manifest.physics.profile_sha256 + "'");
        return false;
    }
    if (manifest.physics.substeps < 1) {
        set_err(err, "physics.substeps must be >= 1");
        return false;
    }
    for (double component : manifest.physics.gravity) {
        if (!std::isfinite(component)) {
            set_err(err, "physics.gravity must be finite");
            return false;
        }
    }
    if (manifest.physics_inputs.recorded) {
        const ManifestPhysicsInputs &inputs = manifest.physics_inputs;
        if (inputs.profile_name.empty()) {
            set_err(err, "physics_inputs.profile_name must not be empty");
            return false;
        }
        if (!is_sha256_hex(inputs.profile_sha256)) {
            set_err(err, "physics_inputs.profile_sha256 is not a 64-char lowercase hex digest: '" +
                             inputs.profile_sha256 + "'");
            return false;
        }
        if (inputs.substeps < 1 || inputs.profile_version < 1 || inputs.start_frame < 0 ||
            inputs.preroll_blend_steps < 0 || inputs.preroll_hold_steps < 0) {
            set_err(err, "physics_inputs carries an out-of-range value");
            return false;
        }
    }
    if (manifest.settling.recorded) {
        const ManifestSettling &settling = manifest.settling;
        if (settling.blend_steps < 0 || settling.hold_steps < 0 || settling.steps < 0 || settling.dynamic_bodies < 0) {
            set_err(err, "settling carries a negative value");
            return false;
        }
    }
    if (manifest.feasibility.recorded) {
        const ManifestJointBoxSnapshot *snapshots[2] = {&manifest.feasibility.preroll_end,
                                                        &manifest.feasibility.start_frame};
        for (const ManifestJointBoxSnapshot *snapshot : snapshots) {
            const ManifestJointBoxFamily *families[2] = {&snapshot->translation, &snapshot->angular};
            for (const ManifestJointBoxFamily *family : families) {
                if (family->judged < 0 || family->violating < 0 || family->violating > family->judged ||
                    family->worst_axis < -1 || family->worst_axis > 2) {
                    set_err(err, "start_pose_feasibility carries an inconsistent joint box family");
                    return false;
                }
            }
            if (snapshot->frame < 0) {
                set_err(err, "start_pose_feasibility carries a negative frame");
                return false;
            }
        }
    }
    if (!validate_entries(manifest.inputs, "inputs", err))
        return false;
    if (!validate_entries(manifest.outputs, "outputs", err))
        return false;
    return true;
}

std::string joint_box_family_json(const ManifestJointBoxFamily &family) {
    return "{\"judged\":" + json::integer(family.judged) + ",\"violating\":" + json::integer(family.violating) +
           ",\"worst_excess\":" + json::number(family.worst_excess) +
           ",\"worst_joint\":" + json::quote(family.worst_joint) +
           ",\"worst_axis\":" + json::integer(family.worst_axis) + "}";
}

std::string joint_box_snapshot_json(const ManifestJointBoxSnapshot &snapshot) {
    return "{\"frame\":" + json::integer(snapshot.frame) +
           ",\"translation\":" + joint_box_family_json(snapshot.translation) +
           ",\"angular\":" + joint_box_family_json(snapshot.angular) + "}";
}

std::string physics_inputs_json(const ManifestPhysicsInputs &inputs) {
    return "{\"profile_name\":" + json::quote(inputs.profile_name) +
           ",\"profile_version\":" + json::integer(inputs.profile_version) +
           ",\"profile_sha256\":" + json::quote(inputs.profile_sha256) +
           ",\"profile_origin\":" + json::quote(inputs.profile_origin) +
           ",\"profile_source\":" + json::quote(inputs.profile_source) +
           ",\"substeps\":" + json::integer(inputs.substeps) +
           ",\"substeps_source\":" + json::quote(inputs.substeps_source) + ",\"gravity\":[" +
           json::number(inputs.gravity[0]) + "," + json::number(inputs.gravity[1]) + "," +
           json::number(inputs.gravity[2]) + "]" + ",\"gravity_source\":" + json::quote(inputs.gravity_source) +
           ",\"start_frame\":" + json::integer(inputs.start_frame) +
           ",\"start_frame_source\":" + json::quote(inputs.start_frame_source) +
           ",\"preroll_blend_steps\":" + json::integer(inputs.preroll_blend_steps) +
           ",\"preroll_hold_steps\":" + json::integer(inputs.preroll_hold_steps) +
           ",\"preroll_source\":" + json::quote(inputs.preroll_source) + "}";
}

std::string settling_json(const ManifestSettling &settling) {
    return "{\"blend_steps\":" + json::integer(settling.blend_steps) +
           ",\"hold_steps\":" + json::integer(settling.hold_steps) + ",\"steps\":" + json::integer(settling.steps) +
           ",\"dynamic_bodies\":" + json::integer(settling.dynamic_bodies) +
           ",\"max_linear_velocity\":" + json::number(settling.max_linear_velocity) +
           ",\"max_angular_velocity\":" + json::number(settling.max_angular_velocity) +
           ",\"max_step_displacement\":" + json::number(settling.max_step_displacement) + "}";
}

std::string feasibility_json(const ManifestStartPoseFeasibility &feasibility) {
    return "{\"tolerance\":0,\"preroll_end\":" + joint_box_snapshot_json(feasibility.preroll_end) +
           ",\"start_frame\":" + joint_box_snapshot_json(feasibility.start_frame) + "}";
}

std::string entry_json(const ManifestEntry &entry) {
    return "{\"role\":" + json::quote(entry.role) + ",\"path\":" + json::quote(forward_slashes(entry.path)) +
           ",\"sha256\":" + json::quote(entry.sha256) + ",\"bytes\":" + json::integer(entry.bytes) + "}";
}

std::string operator_json(const ManifestOperator &op) {
    std::string params = "{";
    bool first = true;
    for (const auto &kv : op.params) {
        if (!first)
            params += ",";
        first = false;
        params += json::quote(kv.first) + ":" + json::quote(kv.second);
    }
    params += "}";
    return "{\"name\":" + json::quote(op.name) + ",\"params\":" + params + "}";
}

template <typename T, typename Fn> std::string list_json(const std::vector<T> &items, Fn fn) {
    std::string out = "[";
    for (std::size_t i = 0; i < items.size(); ++i) {
        if (i != 0)
            out += ",";
        out += fn(items[i]);
    }
    out += "]";
    return out;
}

}

std::string forward_slashes(const std::string &path) {
    std::string out = path;
    for (char &c : out) {
        if (c == '\\')
            c = '/';
    }
    return out;
}

bool is_sha256_hex(const std::string &value) {
    if (value.size() != 64)
        return false;
    for (char c : value) {
        const bool digit = c >= '0' && c <= '9';
        const bool lower = c >= 'a' && c <= 'f';
        if (!digit && !lower)
            return false;
    }
    return true;
}

std::string errno_detail() {
    const int code = errno;
    if (code == 0)
        return "the system left no error code";
    return std::string(std::strerror(code)) + " (errno " + std::to_string(code) + ")";
}

std::string sha256_file(const std::string &path, std::string *err) {
    std::ifstream in(fs_path(path), std::ios::binary);
    if (!in) {
        set_err(err, "cannot open '" + path + "' for hashing: " + errno_detail());
        return {};
    }
    Sha256 hash;
    std::vector<char> buffer(kHashChunk);
    while (in) {
        in.read(buffer.data(), static_cast<std::streamsize>(buffer.size()));
        const std::streamsize got = in.gcount();
        if (got > 0)
            hash.update(buffer.data(), static_cast<std::size_t>(got));
    }
    if (!in.eof()) {
        set_err(err, "failed while reading '" + path + "'");
        return {};
    }
    return hash.hex_digest();
}

std::string profile_source_sha256(const PhysicsProfile &profile, std::string *err) {
    if (profile.origin != PhysicsProfile::Origin::BuiltinDefault && !profile.source_path.empty()) {
        return sha256_file(profile.source_path, err);
    }
    return sha256_of_text(builtin_profile_canonical_text(profile));
}

bool file_bytes(const std::string &path, long long *out_bytes, std::string *err) {
    std::error_code ec;
    const std::filesystem::path fs = fs_path(path);
    const std::uintmax_t size = std::filesystem::file_size(fs, ec);
    if (ec) {
        const std::string detail = ec.message();
        std::error_code probe;
        const bool exists = std::filesystem::exists(fs, probe);
        const bool directory = exists && std::filesystem::is_directory(fs, probe);
        if (!exists) {
            set_err(err, "file not found: " + path);
        } else if (directory) {
            set_err(err, "not a regular file: " + path);
        } else {
            set_err(err, "cannot stat '" + path + "': " + detail);
        }
        return false;
    }
    if (out_bytes != nullptr)
        *out_bytes = static_cast<long long>(size);
    return true;
}

bool make_entry(const std::string &role, const std::string &path, ManifestEntry *out, std::string *err) {
    if (out == nullptr) {
        set_err(err, "make_entry: null output");
        return false;
    }
    if (role.empty()) {
        set_err(err, "make_entry: role must not be empty");
        return false;
    }
    const std::string normalized = forward_slashes(path);
    if (normalized.empty()) {
        set_err(err, "make_entry: path must not be empty");
        return false;
    }
    std::string hash_error;
    const std::string digest = sha256_file(normalized, &hash_error);
    if (digest.empty()) {
        set_err(err, "cannot hash '" + normalized + "': " + hash_error);
        return false;
    }
    long long bytes = 0;
    if (!file_bytes(normalized, &bytes, &hash_error)) {
        set_err(err, "cannot stat '" + normalized + "': " + hash_error);
        return false;
    }
    out->role = role;
    out->path = normalized;
    out->sha256 = digest;
    out->bytes = bytes;
    return true;
}

std::string manifest_json(const Manifest &manifest, bool stamp) {
    std::string out;
    out.reserve(1024);
    out += "{\"schema\":" + json::quote(manifest.schema);
    out += ",\"tool\":{\"name\":" + json::quote(manifest.tool.name) +
           ",\"version\":" + json::quote(manifest.tool.version) +
           ",\"build_kind\":" + json::quote(manifest.tool.build_kind) + "}";
    out += ",\"bullet\":{\"version\":" + json::quote(manifest.bullet.version) +
           ",\"bt_bullet_version\":" + json::integer(manifest.bullet.bt_bullet_version) + "}";
    out += ",\"conventions\":{\"coordinate_system\":" + json::quote(manifest.conventions.coordinate_system) +
           ",\"handedness\":" + json::quote(manifest.conventions.handedness) +
           ",\"up_axis\":" + json::quote(manifest.conventions.up_axis) +
           ",\"unit\":" + json::quote(manifest.conventions.unit) +
           ",\"fps\":" + json::number(manifest.conventions.fps) + "}";
    out += ",\"timeline\":{\"fps\":" + json::number(manifest.timeline.fps) +
           ",\"start\":" + json::integer(manifest.timeline.start) + ",\"end\":" + json::integer(manifest.timeline.end) +
           ",\"frames\":" + json::integer(manifest.timeline.frames) + "}";
    out += ",\"physics\":{\"profile_name\":" + json::quote(manifest.physics.profile_name) +
           ",\"profile_version\":" + json::integer(manifest.physics.profile_version) +
           ",\"profile_sha256\":" + json::quote(manifest.physics.profile_sha256) +
           ",\"substeps\":" + json::integer(manifest.physics.substeps) + ",\"gravity\":[" +
           json::number(manifest.physics.gravity[0]) + "," + json::number(manifest.physics.gravity[1]) + "," +
           json::number(manifest.physics.gravity[2]) + "]";
    if (manifest.physics.has_start_frame) {
        out += ",\"start_frame\":" + json::integer(manifest.physics.start_frame);
    }
    out += "}";
    if (manifest.physics_inputs.recorded) {
        out += ",\"physics_inputs\":" + physics_inputs_json(manifest.physics_inputs);
    }
    if (manifest.settling.recorded) {
        out += ",\"settling\":" + settling_json(manifest.settling);
    }
    if (manifest.feasibility.recorded) {
        out += ",\"start_pose_feasibility\":" + feasibility_json(manifest.feasibility);
    }
    out += ",\"inputs\":" + list_json(manifest.inputs, entry_json);
    out += ",\"outputs\":" + list_json(manifest.outputs, entry_json);
    out += ",\"operators\":" + list_json(manifest.operators, operator_json);
    if (stamp) {
        out += ",\"generated_at_utc\":" + json::quote(manifest.generated_at_utc);
    }
    out += "}\n";
    return out;
}

bool write_manifest(const std::string &path, const Manifest &manifest, bool stamp, std::string *err) {
    if (!validate_for_write(manifest, err))
        return false;
    const std::string text = manifest_json(manifest, stamp);
    const std::string staging = path + "." + unique_suffix("staging");
    {
        std::ofstream out(fs_path(staging), std::ios::binary | std::ios::trunc);
        if (!out) {
            set_err(err, "cannot open the staging file '" + staging + "' for writing (the target '" + path +
                             "' is untouched): " + errno_detail());
            return false;
        }
        out.write(text.data(), static_cast<std::streamsize>(text.size()));
        out.flush();
        if (!out) {
            set_err(err,
                    "failed while writing the staging file '" + staging + "' (the target '" + path + "' is untouched)");
            std::error_code ignored;
            std::filesystem::remove(fs_path(staging), ignored);
            return false;
        }
    }
    std::error_code rename_error;
    std::filesystem::rename(fs_path(staging), fs_path(path), rename_error);
    if (rename_error) {
        set_err(err,
                "cannot install '" + path + "': renaming '" + staging + "' failed: " + system_error_text(rename_error));
        std::error_code ignored;
        std::filesystem::remove(fs_path(staging), ignored);
        return false;
    }
    return true;
}

bool read_manifest(const std::string &path, Manifest *out, std::string *err) {
    if (out == nullptr) {
        set_err(err, "read_manifest: null output");
        return false;
    }
    std::ifstream in(fs_path(path), std::ios::binary);
    if (!in) {
        set_err(err, "cannot open manifest '" + path + "' for reading");
        return false;
    }
    std::string text((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());

    Value root;
    std::string parse_error;
    if (!json::parse(text, &root, &parse_error)) {
        set_err(err, "manifest '" + path + "' is not valid JSON: " + parse_error);
        return false;
    }
    if (!root.is_object()) {
        set_err(err, "manifest '" + path + "' must be a JSON object");
        return false;
    }

    Manifest manifest;
    std::string schema;
    if (!take_string(root, "schema", path, true, &schema, err))
        return false;
    if (schema != kManifestSchema) {
        set_err(err, "manifest '" + path + "' has unsupported schema '" + schema + "': expected '" +
                         std::string(kManifestSchema) + "'");
        return false;
    }
    manifest.schema = schema;

    const Value *tool = nullptr;
    if (!take_object(root, "tool", path, true, &tool, err))
        return false;
    if (!take_string(*tool, "tool.name", path, true, &manifest.tool.name, err))
        return false;
    if (!take_string(*tool, "tool.version", path, true, &manifest.tool.version, err))
        return false;
    if (!take_string(*tool, "tool.build_kind", path, true, &manifest.tool.build_kind, err))
        return false;

    const Value *bullet = nullptr;
    if (!take_object(root, "bullet", path, true, &bullet, err))
        return false;
    if (!take_string(*bullet, "bullet.version", path, true, &manifest.bullet.version, err))
        return false;
    long long bt_version = 0;
    if (!take_int(*bullet, "bullet.bt_bullet_version", path, true, &bt_version, err))
        return false;
    manifest.bullet.bt_bullet_version = static_cast<int>(bt_version);

    const Value *conventions = nullptr;
    if (!take_object(root, "conventions", path, true, &conventions, err))
        return false;
    if (!take_string(*conventions, "conventions.coordinate_system", path, true, &manifest.conventions.coordinate_system,
                     err))
        return false;
    if (!take_string(*conventions, "conventions.handedness", path, true, &manifest.conventions.handedness, err))
        return false;
    if (!take_string(*conventions, "conventions.up_axis", path, true, &manifest.conventions.up_axis, err))
        return false;
    if (!take_string(*conventions, "conventions.unit", path, true, &manifest.conventions.unit, err))
        return false;
    if (!take_double(*conventions, "conventions.fps", path, true, &manifest.conventions.fps, err))
        return false;

    const Value *timeline = nullptr;
    if (!take_object(root, "timeline", path, true, &timeline, err))
        return false;
    if (!take_double(*timeline, "timeline.fps", path, true, &manifest.timeline.fps, err))
        return false;
    if (!take_int(*timeline, "timeline.start", path, true, &manifest.timeline.start, err))
        return false;
    if (!take_int(*timeline, "timeline.end", path, true, &manifest.timeline.end, err))
        return false;
    if (!take_int(*timeline, "timeline.frames", path, true, &manifest.timeline.frames, err))
        return false;
    if (manifest.timeline.frames != manifest.timeline.end - manifest.timeline.start + 1) {
        set_err(err, "manifest '" + path + "' timeline.frames (" + std::to_string(manifest.timeline.frames) +
                         ") != end - start + 1 (" +
                         std::to_string(manifest.timeline.end - manifest.timeline.start + 1) + ")");
        return false;
    }

    const Value *physics = nullptr;
    if (!take_object(root, "physics", path, true, &physics, err))
        return false;
    if (!take_string(*physics, "physics.profile_name", path, true, &manifest.physics.profile_name, err))
        return false;
    if (!take_int(*physics, "physics.profile_version", path, true, &manifest.physics.profile_version, err))
        return false;
    if (!take_string(*physics, "physics.profile_sha256", path, true, &manifest.physics.profile_sha256, err))
        return false;
    if (!is_sha256_hex(manifest.physics.profile_sha256)) {
        set_err(err, "manifest '" + path + "' physics.profile_sha256 is not a 64-char lowercase hex digest: '" +
                         manifest.physics.profile_sha256 + "'");
        return false;
    }
    long long substeps = 0;
    if (!take_int(*physics, "physics.substeps", path, true, &substeps, err))
        return false;
    manifest.physics.substeps = static_cast<int>(substeps);
    const Value *gravity = nullptr;
    if (!take_array(*physics, "physics.gravity", path, true, &gravity, err))
        return false;
    if (gravity->array.size() != 3) {
        set_err(err, "manifest '" + path + "' physics.gravity must have 3 numbers");
        return false;
    }
    for (std::size_t i = 0; i < 3; ++i) {
        if (!gravity->array[i].is_number()) {
            set_err(err, "manifest '" + path + "' physics.gravity[" + std::to_string(i) + "] must be a number");
            return false;
        }
        manifest.physics.gravity[i] = gravity->array[i].number;
    }
    if (const Value *start_frame = physics->find("start_frame"); start_frame != nullptr) {
        if (!start_frame->is_number()) {
            set_err(err, "manifest '" + path + "' physics.start_frame must be a number");
            return false;
        }
        manifest.physics.has_start_frame = true;
        manifest.physics.start_frame = start_frame->integer;
        if (manifest.physics.start_frame < 0) {
            set_err(err, "manifest '" + path + "' physics.start_frame must not be negative");
            return false;
        }
    }

    if (const Value *effective = root.find("physics_inputs"); effective != nullptr) {
        if (!effective->is_object()) {
            set_err(err, "manifest '" + path + "' field 'physics_inputs' must be an object");
            return false;
        }
        ManifestPhysicsInputs &out = manifest.physics_inputs;
        long long version = 0;
        long long substeps = 0;
        long long start_frame = 0;
        long long blend = 0;
        long long hold = 0;
        if (!take_string(*effective, "physics_inputs.profile_name", path, true, &out.profile_name, err))
            return false;
        if (!take_int(*effective, "physics_inputs.profile_version", path, true, &version, err))
            return false;
        if (!take_string(*effective, "physics_inputs.profile_sha256", path, true, &out.profile_sha256, err))
            return false;
        if (!take_string(*effective, "physics_inputs.profile_origin", path, true, &out.profile_origin, err))
            return false;
        if (!take_string(*effective, "physics_inputs.profile_source", path, true, &out.profile_source, err))
            return false;
        if (!take_int(*effective, "physics_inputs.substeps", path, true, &substeps, err))
            return false;
        if (!take_string(*effective, "physics_inputs.substeps_source", path, true, &out.substeps_source, err))
            return false;
        const Value *gravity = nullptr;
        if (!take_array(*effective, "physics_inputs.gravity", path, true, &gravity, err))
            return false;
        if (gravity->array.size() != 3) {
            set_err(err, "manifest '" + path + "' physics_inputs.gravity must have 3 numbers");
            return false;
        }
        for (std::size_t i = 0; i < 3; ++i) {
            if (!gravity->array[i].is_number()) {
                set_err(err,
                        "manifest '" + path + "' physics_inputs.gravity[" + std::to_string(i) + "] must be a number");
                return false;
            }
            out.gravity[i] = gravity->array[i].number;
        }
        if (!take_string(*effective, "physics_inputs.gravity_source", path, true, &out.gravity_source, err))
            return false;
        if (!take_int(*effective, "physics_inputs.start_frame", path, true, &start_frame, err))
            return false;
        if (!take_string(*effective, "physics_inputs.start_frame_source", path, true, &out.start_frame_source, err))
            return false;
        if (!take_int(*effective, "physics_inputs.preroll_blend_steps", path, true, &blend, err))
            return false;
        if (!take_int(*effective, "physics_inputs.preroll_hold_steps", path, true, &hold, err))
            return false;
        if (!take_string(*effective, "physics_inputs.preroll_source", path, true, &out.preroll_source, err))
            return false;
        if (!is_sha256_hex(out.profile_sha256)) {
            set_err(err, "manifest '" + path +
                             "' physics_inputs.profile_sha256 is not a 64-char lowercase hex "
                             "digest: '" +
                             out.profile_sha256 + "'");
            return false;
        }
        if (out.profile_name.empty()) {
            set_err(err, "manifest '" + path + "' physics_inputs.profile_name must not be empty");
            return false;
        }
        if (version < 1 || substeps < 1 || start_frame < 0 || blend < 0 || hold < 0) {
            set_err(err, "manifest '" + path + "' physics_inputs carries an out-of-range value (profile_version " +
                             std::to_string(version) + ", substeps " + std::to_string(substeps) + ", start_frame " +
                             std::to_string(start_frame) + ", preroll " + std::to_string(blend) + "+" +
                             std::to_string(hold) + ")");
            return false;
        }
        out.profile_version = version;
        out.substeps = static_cast<int>(substeps);
        out.start_frame = start_frame;
        out.preroll_blend_steps = static_cast<int>(blend);
        out.preroll_hold_steps = static_cast<int>(hold);
        out.recorded = true;
    }
    if (const Value *settling = root.find("settling"); settling != nullptr) {
        if (!settling->is_object()) {
            set_err(err, "manifest '" + path + "' field 'settling' must be an object");
            return false;
        }
        ManifestSettling &out = manifest.settling;
        long long blend = 0;
        long long hold = 0;
        long long steps = 0;
        long long bodies = 0;
        if (!take_int(*settling, "settling.blend_steps", path, true, &blend, err))
            return false;
        if (!take_int(*settling, "settling.hold_steps", path, true, &hold, err))
            return false;
        if (!take_int(*settling, "settling.steps", path, true, &steps, err))
            return false;
        if (!take_int(*settling, "settling.dynamic_bodies", path, true, &bodies, err))
            return false;
        if (!take_double(*settling, "settling.max_linear_velocity", path, true, &out.max_linear_velocity, err))
            return false;
        if (!take_double(*settling, "settling.max_angular_velocity", path, true, &out.max_angular_velocity, err))
            return false;
        if (!take_double(*settling, "settling.max_step_displacement", path, true, &out.max_step_displacement, err))
            return false;
        if (blend < 0 || hold < 0 || steps < 0 || bodies < 0) {
            set_err(err, "manifest '" + path + "' settling carries a negative value");
            return false;
        }
        out.blend_steps = static_cast<int>(blend);
        out.hold_steps = static_cast<int>(hold);
        out.steps = steps;
        out.dynamic_bodies = static_cast<int>(bodies);
        out.recorded = true;
    }
    if (const Value *feasibility = root.find("start_pose_feasibility"); feasibility != nullptr) {
        if (!feasibility->is_object()) {
            set_err(err, "manifest '" + path + "' field 'start_pose_feasibility' must be an object");
            return false;
        }
        const Value *preroll_end = nullptr;
        const Value *start_frame = nullptr;
        if (!take_double(*feasibility, "start_pose_feasibility.tolerance", path, true, nullptr, err))
            return false;
        if (!take_object(*feasibility, "start_pose_feasibility.preroll_end", path, true, &preroll_end, err))
            return false;
        if (!take_object(*feasibility, "start_pose_feasibility.start_frame", path, true, &start_frame, err))
            return false;
        if (!read_joint_box_snapshot(*preroll_end, "start_pose_feasibility.preroll_end", path,
                                     &manifest.feasibility.preroll_end, err)) {
            return false;
        }
        if (!read_joint_box_snapshot(*start_frame, "start_pose_feasibility.start_frame", path,
                                     &manifest.feasibility.start_frame, err)) {
            return false;
        }
        manifest.feasibility.recorded = true;
    }

    const Value *inputs = nullptr;
    if (!take_array(root, "inputs", path, true, &inputs, err))
        return false;
    for (std::size_t i = 0; i < inputs->array.size(); ++i) {
        ManifestEntry entry;
        if (!read_entry(inputs->array[i], path, "inputs[" + std::to_string(i) + "]", &entry, err))
            return false;
        manifest.inputs.push_back(entry);
    }
    const Value *outputs = nullptr;
    if (!take_array(root, "outputs", path, true, &outputs, err))
        return false;
    for (std::size_t i = 0; i < outputs->array.size(); ++i) {
        ManifestEntry entry;
        if (!read_entry(outputs->array[i], path, "outputs[" + std::to_string(i) + "]", &entry, err))
            return false;
        manifest.outputs.push_back(entry);
    }
    const Value *operators = nullptr;
    if (!take_array(root, "operators", path, true, &operators, err))
        return false;
    for (std::size_t i = 0; i < operators->array.size(); ++i) {
        ManifestOperator op;
        if (!read_operator(operators->array[i], path, "operators[" + std::to_string(i) + "]", &op, err))
            return false;
        manifest.operators.push_back(std::move(op));
    }

    if (!take_string(root, "generated_at_utc", path, false, &manifest.generated_at_utc, err))
        return false;

    *out = std::move(manifest);
    return true;
}

std::vector<std::string> manifest_path_candidates(const std::string &manifest_path, const std::string &entry_path) {
    std::vector<std::string> candidates;
    const std::filesystem::path entry = fs_path(forward_slashes(entry_path));
    if (entry.is_absolute()) {
        candidates.push_back(forward_slashes(entry_path));
        return candidates;
    }
    std::error_code ec;
    const std::filesystem::path parent = fs_path(manifest_path).parent_path();
    if (!parent.empty()) {
        candidates.push_back(forward_slashes((parent / entry).lexically_normal().u8string()));
    }
    const std::filesystem::path cwd = std::filesystem::current_path(ec);
    const std::string via_cwd = forward_slashes((cwd / entry).lexically_normal().u8string());
    if (candidates.empty() || via_cwd != candidates.back())
        candidates.push_back(via_cwd);
    return candidates;
}

std::string resolve_manifest_path(const std::string &manifest_path, const std::string &entry_path) {
    const std::vector<std::string> candidates = manifest_path_candidates(manifest_path, entry_path);
    std::error_code ec;
    for (const std::string &candidate : candidates) {
        if (std::filesystem::exists(fs_path(candidate), ec))
            return candidate;
    }
    return candidates.front();
}

bool verify_manifest(const std::string &path, std::vector<VerifyIssue> *issues, std::string *err) {
    Manifest manifest;
    if (!read_manifest(path, &manifest, err))
        return false;

    std::vector<VerifyIssue> found;
    std::size_t checked = 0;
    const auto check = [&](const char *group, const std::vector<ManifestEntry> &entries) {
        for (std::size_t i = 0; i < entries.size(); ++i) {
            const ManifestEntry &entry = entries[i];
            ++checked;
            VerifyIssue issue;
            issue.entry = std::string(group) + "[" + std::to_string(i) + "]";
            issue.role = entry.role;
            issue.path = entry.path;

            const std::string resolved = resolve_manifest_path(path, entry.path);
            std::string file_error;
            long long actual_bytes = 0;
            if (!file_bytes(resolved, &actual_bytes, &file_error)) {
                const std::vector<std::string> candidates = manifest_path_candidates(path, entry.path);
                std::string tried;
                if (candidates.size() > 1)
                    tried = " (also tried " + candidates[1] + ")";
                issue.message = file_error + tried + " (recorded " + std::to_string(entry.bytes) + " bytes, sha256 " +
                                entry.sha256 + ")";
                found.push_back(issue);
                continue;
            }
            std::string hash_error;
            const std::string actual_hash = sha256_file(resolved, &hash_error);
            if (actual_hash.empty()) {
                issue.message = hash_error;
                found.push_back(issue);
                continue;
            }
            if (actual_hash != entry.sha256) {
                issue.message = "sha256 mismatch: expected " + entry.sha256 + ", actual " + actual_hash;
                if (actual_bytes != entry.bytes) {
                    issue.message += " (bytes mismatch: expected " + std::to_string(entry.bytes) + ", actual " +
                                     std::to_string(actual_bytes) + ")";
                }
                found.push_back(issue);
                continue;
            }
            if (actual_bytes != entry.bytes) {
                issue.message = "bytes mismatch: expected " + std::to_string(entry.bytes) + ", actual " +
                                std::to_string(actual_bytes) + " (sha256 matches)";
                found.push_back(issue);
            }
        }
    };
    check("inputs", manifest.inputs);
    check("outputs", manifest.outputs);

    if (issues != nullptr)
        *issues = found;
    if (!found.empty()) {
        set_err(err, "manifest '" + path + "': " + std::to_string(found.size()) + " of " + std::to_string(checked) +
                         " entries failed verification");
        return false;
    }
    return true;
}

std::string utc_now_iso8601() {
    const std::time_t now = std::time(nullptr);
    std::tm utc{};
#ifdef _MSC_VER
    gmtime_s(&utc, &now);
#else
    gmtime_r(&now, &utc);
#endif
    char buffer[32];
    std::snprintf(buffer, sizeof(buffer), "%04d-%02d-%02dT%02d:%02d:%02dZ", utc.tm_year + 1900, utc.tm_mon + 1,
                  utc.tm_mday, utc.tm_hour, utc.tm_min, utc.tm_sec);
    return buffer;
}

}
