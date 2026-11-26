#include "report/manifest.h"

#include "core/file_ops.h"
#include "core/path_text.h"
#include "io/json_reader.h"
#include "io/text_builder.h"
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

std::filesystem::path fs_path(const std::string &path) { return from_utf8(path); }

std::string leaf_key(const std::string &dotted) {
    const std::size_t dot = dotted.rfind('.');
    return dot == std::string::npos ? dotted : dotted.substr(dot + 1);
}

bool fail_missing(const std::string &manifest_path, const std::string &dotted, std::string *err) {
    return io::refuse(err, io::TextBuilder()
                               .literal("manifest '")
                               .literal(manifest_path)
                               .literal("' is missing required field '")
                               .literal(dotted)
                               .literal("'"));
}

bool fail_type(const std::string &manifest_path, const std::string &dotted, const char *expected, std::string *err) {
    return io::refuse(err, io::TextBuilder()
                               .literal("manifest '")
                               .literal(manifest_path)
                               .literal("' field '")
                               .literal(dotted)
                               .literal("' must be ")
                               .literal(expected));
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
        return io::refuse(err, io::TextBuilder()
                                   .literal("manifest '")
                                   .literal(manifest_path)
                                   .literal("' ")
                                   .literal(where)
                                   .literal(" must be an object"));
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
        return io::refuse(err, io::TextBuilder()
                                   .literal("manifest '")
                                   .literal(manifest_path)
                                   .literal("' ")
                                   .literal(where)
                                   .literal(".role must not be empty"));
    }
    if (out->path.empty()) {
        return io::refuse(err, io::TextBuilder()
                                   .literal("manifest '")
                                   .literal(manifest_path)
                                   .literal("' ")
                                   .literal(where)
                                   .literal(".path must not be empty"));
    }
    if (!is_sha256_hex(out->sha256)) {
        return io::refuse(err, io::TextBuilder()
                                   .literal("manifest '")
                                   .literal(manifest_path)
                                   .literal("' ")
                                   .literal(where)
                                   .literal(".sha256 is not a 64-char lowercase hex digest: '")
                                   .literal(out->sha256)
                                   .literal("'"));
    }
    if (out->bytes < 0) {
        return io::refuse(err, io::TextBuilder()
                                   .literal("manifest '")
                                   .literal(manifest_path)
                                   .literal("' ")
                                   .literal(where)
                                   .literal(".bytes must not be negative"));
    }
    return true;
}

bool read_operator(const Value &value, const std::string &manifest_path, const std::string &where,
                   ManifestOperator *out, std::string *err) {
    if (!value.is_object()) {
        return io::refuse(err, io::TextBuilder()
                                   .literal("manifest '")
                                   .literal(manifest_path)
                                   .literal("' ")
                                   .literal(where)
                                   .literal(" must be an object"));
    }
    if (!take_string(value, where + ".name", manifest_path, true, &out->name, err))
        return false;
    const Value *params = nullptr;
    if (!take_object(value, where + ".params", manifest_path, true, &params, err))
        return false;
    for (const auto &kv : params->object) {
        if (!kv.second.is_string()) {
            return io::refuse(err, io::TextBuilder()
                                       .literal("manifest '")
                                       .literal(manifest_path)
                                       .literal("' ")
                                       .literal(where)
                                       .literal(".params.")
                                       .literal(kv.first)
                                       .literal(" must be a string"));
        }
        out->params[kv.first] = kv.second.text;
    }
    return true;
}

bool read_joint_box_family(const Value &value, const std::string &where, const std::string &manifest_path,
                           ManifestJointBoxFamily *out, std::string *err) {
    if (!value.is_object()) {
        return io::refuse(err, io::TextBuilder()
                                   .literal("manifest '")
                                   .literal(manifest_path)
                                   .literal("' ")
                                   .literal(where)
                                   .literal(" must be an object"));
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
        return io::refuse(err, io::TextBuilder()
                                   .literal("manifest '")
                                   .literal(manifest_path)
                                   .literal("' ")
                                   .literal(where)
                                   .literal(".violating must be within 0..judged"));
    }
    if (out->worst_axis < -1 || out->worst_axis > 2) {
        return io::refuse(err, io::TextBuilder()
                                   .literal("manifest '")
                                   .literal(manifest_path)
                                   .literal("' ")
                                   .literal(where)
                                   .literal(".worst_axis must be -1..2"));
    }
    return true;
}

bool read_joint_box_snapshot(const Value &value, const std::string &where, const std::string &manifest_path,
                             ManifestJointBoxSnapshot *out, std::string *err) {
    if (!value.is_object()) {
        return io::refuse(err, io::TextBuilder()
                                   .literal("manifest '")
                                   .literal(manifest_path)
                                   .literal("' ")
                                   .literal(where)
                                   .literal(" must be an object"));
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
        return io::refuse(err, io::TextBuilder()
                                   .literal("manifest '")
                                   .literal(manifest_path)
                                   .literal("' ")
                                   .literal(where)
                                   .literal(".frame must not be negative"));
    }
    return true;
}

std::string where_of(const std::string &field, std::size_t index) {
    return io::TextBuilder().literal(field).literal("[").integer(static_cast<long long>(index)).literal("]").take();
}

bool validate_entries(const std::vector<ManifestEntry> &entries, const std::string &field, std::string *err) {
    for (std::size_t i = 0; i < entries.size(); ++i) {
        const ManifestEntry &entry = entries[i];
        const std::string where = where_of(field, i);
        if (entry.role.empty())
            return io::refuse(err, io::TextBuilder().literal(where).literal(".role must not be empty"));
        if (forward_slashes(entry.path).empty())
            return io::refuse(err, io::TextBuilder().literal(where).literal(".path must not be empty"));
        if (!is_sha256_hex(entry.sha256)) {
            return io::refuse(err, io::TextBuilder()
                                       .literal(where)
                                       .literal(".sha256 is not a 64-char lowercase hex digest: '")
                                       .literal(entry.sha256)
                                       .literal("'"));
        }
        if (entry.bytes < 0)
            return io::refuse(err, io::TextBuilder().literal(where).literal(".bytes must not be negative"));
    }
    return true;
}

bool validate_for_write(const Manifest &manifest, std::string *err) {
    if (!(manifest.timeline.fps > 0.0) || !std::isfinite(manifest.timeline.fps))
        return io::refuse(err, io::TextBuilder().literal("timeline.fps must be a positive finite number"));
    if (manifest.timeline.frames != manifest.timeline.end - manifest.timeline.start + 1) {
        return io::refuse(err, io::TextBuilder()
                                   .literal("timeline.frames (")
                                   .integer(manifest.timeline.frames)
                                   .literal(") != end - start + 1 (")
                                   .integer(manifest.timeline.end - manifest.timeline.start + 1)
                                   .literal(")"));
    }
    if (manifest.physics.profile_name.empty()) {
        return io::refuse(
            err, io::TextBuilder().literal("physics.profile_name must not be empty (plan section 6.1 requirement 3)"));
    }
    if (!is_sha256_hex(manifest.physics.profile_sha256)) {
        return io::refuse(err, io::TextBuilder()
                                   .literal("physics.profile_sha256 is not a 64-char lowercase hex digest: '")
                                   .literal(manifest.physics.profile_sha256)
                                   .literal("'"));
    }
    if (manifest.physics.substeps < 1)
        return io::refuse(err, io::TextBuilder().literal("physics.substeps must be >= 1"));
    for (double component : manifest.physics.gravity) {
        if (!std::isfinite(component))
            return io::refuse(err, io::TextBuilder().literal("physics.gravity must be finite"));
    }
    if (manifest.physics_inputs.recorded) {
        const ManifestPhysicsInputs &inputs = manifest.physics_inputs;
        if (inputs.profile_name.empty())
            return io::refuse(err, io::TextBuilder().literal("physics_inputs.profile_name must not be empty"));
        if (!is_sha256_hex(inputs.profile_sha256)) {
            return io::refuse(err,
                              io::TextBuilder()
                                  .literal("physics_inputs.profile_sha256 is not a 64-char lowercase hex digest: '")
                                  .literal(inputs.profile_sha256)
                                  .literal("'"));
        }
        if (inputs.substeps < 1 || inputs.start_frame < 0 || inputs.preroll_blend_steps < 0 ||
            inputs.preroll_hold_steps < 0) {
            return io::refuse(err, io::TextBuilder().literal("physics_inputs carries an out-of-range value"));
        }
    }
    if (manifest.settling.recorded) {
        const ManifestSettling &settling = manifest.settling;
        if (settling.blend_steps < 0 || settling.hold_steps < 0 || settling.steps < 0 || settling.dynamic_bodies < 0)
            return io::refuse(err, io::TextBuilder().literal("settling carries a negative value"));
    }
    if (manifest.feasibility.recorded) {
        const ManifestJointBoxSnapshot *snapshots[2] = {&manifest.feasibility.preroll_end,
                                                        &manifest.feasibility.start_frame};
        for (const ManifestJointBoxSnapshot *snapshot : snapshots) {
            const ManifestJointBoxFamily *families[2] = {&snapshot->translation, &snapshot->angular};
            for (const ManifestJointBoxFamily *family : families) {
                if (family->judged < 0 || family->violating < 0 || family->violating > family->judged ||
                    family->worst_axis < -1 || family->worst_axis > 2) {
                    return io::refuse(err, io::TextBuilder().literal(
                                               "start_pose_feasibility carries an inconsistent joint box family"));
                }
            }
            if (snapshot->frame < 0)
                return io::refuse(err, io::TextBuilder().literal("start_pose_feasibility carries a negative frame"));
        }
    }
    if (!validate_entries(manifest.inputs, "inputs", err))
        return false;
    if (!validate_entries(manifest.outputs, "outputs", err))
        return false;
    return true;
}

void write_components(io::TextBuilder &out, const double (&components)[3]) {
    out.literal("[");
    for (std::size_t i = 0; i < 3; ++i) {
        if (i != 0)
            out.literal(",");
        out.number(components[i]);
    }
    out.literal("]");
}

void write_joint_box_family(io::TextBuilder &out, const ManifestJointBoxFamily &family) {
    out.literal("{\"judged\":").integer(family.judged);
    out.literal(",\"violating\":").integer(family.violating);
    out.literal(",\"worst_excess\":").number(family.worst_excess);
    out.literal(",\"worst_joint\":").text(family.worst_joint);
    out.literal(",\"worst_axis\":").integer(family.worst_axis);
    out.literal("}");
}

void write_joint_box_snapshot(io::TextBuilder &out, const ManifestJointBoxSnapshot &snapshot) {
    out.literal("{\"frame\":").integer(snapshot.frame);
    out.literal(",\"translation\":");
    write_joint_box_family(out, snapshot.translation);
    out.literal(",\"angular\":");
    write_joint_box_family(out, snapshot.angular);
    out.literal("}");
}

void write_physics_inputs(io::TextBuilder &out, const ManifestPhysicsInputs &inputs) {
    out.literal("{\"profile_name\":").text(inputs.profile_name);
    out.literal(",\"profile_sha256\":").text(inputs.profile_sha256);
    out.literal(",\"profile_origin\":").text(inputs.profile_origin);
    out.literal(",\"profile_source\":").text(inputs.profile_source);
    out.literal(",\"substeps\":").integer(inputs.substeps);
    out.literal(",\"substeps_source\":").text(inputs.substeps_source);
    out.literal(",\"gravity\":");
    write_components(out, inputs.gravity);
    out.literal(",\"gravity_source\":").text(inputs.gravity_source);
    out.literal(",\"start_frame\":").integer(inputs.start_frame);
    out.literal(",\"start_frame_source\":").text(inputs.start_frame_source);
    out.literal(",\"preroll_blend_steps\":").integer(inputs.preroll_blend_steps);
    out.literal(",\"preroll_hold_steps\":").integer(inputs.preroll_hold_steps);
    out.literal(",\"preroll_source\":").text(inputs.preroll_source);
    out.literal("}");
}

void write_settling(io::TextBuilder &out, const ManifestSettling &settling) {
    out.literal("{\"blend_steps\":").integer(settling.blend_steps);
    out.literal(",\"hold_steps\":").integer(settling.hold_steps);
    out.literal(",\"steps\":").integer(settling.steps);
    out.literal(",\"dynamic_bodies\":").integer(settling.dynamic_bodies);
    out.literal(",\"max_linear_velocity\":").number(settling.max_linear_velocity);
    out.literal(",\"max_angular_velocity\":").number(settling.max_angular_velocity);
    out.literal(",\"max_step_displacement\":").number(settling.max_step_displacement);
    out.literal("}");
}

void write_feasibility(io::TextBuilder &out, const ManifestStartPoseFeasibility &feasibility) {
    out.literal("{\"tolerance\":0,\"preroll_end\":");
    write_joint_box_snapshot(out, feasibility.preroll_end);
    out.literal(",\"start_frame\":");
    write_joint_box_snapshot(out, feasibility.start_frame);
    out.literal("}");
}

void write_entry(io::TextBuilder &out, const ManifestEntry &entry) {
    out.literal("{\"role\":").text(entry.role);
    out.literal(",\"path\":").text(forward_slashes(entry.path));
    out.literal(",\"sha256\":").text(entry.sha256);
    out.literal(",\"bytes\":").integer(entry.bytes);
    out.literal("}");
}

void write_operator(io::TextBuilder &out, const ManifestOperator &op) {
    out.literal("{\"name\":").text(op.name);
    out.literal(",\"params\":{");
    bool first = true;
    for (const auto &kv : op.params) {
        if (!first)
            out.literal(",");
        first = false;
        out.text(kv.first).literal(":").text(kv.second);
    }
    out.literal("}}");
}

template <typename T, typename Fn> void write_list(io::TextBuilder &out, const std::vector<T> &items, Fn fn) {
    out.literal("[");
    for (std::size_t i = 0; i < items.size(); ++i) {
        if (i != 0)
            out.literal(",");
        fn(out, items[i]);
    }
    out.literal("]");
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

void write_errno_detail(io::TextBuilder &out) {
    const int code = errno;
    if (code == 0) {
        out.literal("the system left no error code");
        return;
    }
    out.literal(errno_text(code)).literal(" (errno ").integer(code).literal(")");
}

std::string sha256_file(const std::string &path, std::string *err) {
    std::ifstream in(fs_path(path), std::ios::binary);
    if (!in) {
        io::TextBuilder why;
        why.literal("cannot open '").literal(path).literal("' for hashing: ");
        write_errno_detail(why);
        io::refuse(err, why);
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
        io::refuse(err, io::TextBuilder().literal("failed while reading '").literal(path).literal("'"));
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
            io::refuse(err, io::TextBuilder().literal("file not found: ").literal(path));
        } else if (directory) {
            io::refuse(err, io::TextBuilder().literal("not a regular file: ").literal(path));
        } else {
            io::refuse(err, io::TextBuilder().literal("cannot stat '").literal(path).literal("': ").literal(detail));
        }
        return false;
    }
    if (out_bytes != nullptr)
        *out_bytes = static_cast<long long>(size);
    return true;
}

bool make_entry(const std::string &role, const std::string &path, ManifestEntry *out, std::string *err) {
    if (out == nullptr)
        return io::refuse(err, io::TextBuilder().literal("make_entry: null output"));
    if (role.empty())
        return io::refuse(err, io::TextBuilder().literal("make_entry: role must not be empty"));
    const std::string normalized = forward_slashes(path);
    if (normalized.empty())
        return io::refuse(err, io::TextBuilder().literal("make_entry: path must not be empty"));
    std::string hash_error;
    const std::string digest = sha256_file(normalized, &hash_error);
    if (digest.empty()) {
        return io::refuse(
            err, io::TextBuilder().literal("cannot hash '").literal(normalized).literal("': ").literal(hash_error));
    }
    long long bytes = 0;
    if (!file_bytes(normalized, &bytes, &hash_error)) {
        return io::refuse(
            err, io::TextBuilder().literal("cannot stat '").literal(normalized).literal("': ").literal(hash_error));
    }
    out->role = role;
    out->path = normalized;
    out->sha256 = digest;
    out->bytes = bytes;
    return true;
}

std::string manifest_json(const Manifest &manifest, bool stamp) {
    io::TextBuilder out;
    out.literal("{\"tool\":{\"name\":").text(manifest.tool.name);
    out.literal(",\"version\":").text(manifest.tool.version);
    out.literal(",\"build_kind\":").text(manifest.tool.build_kind);
    out.literal("}");
    out.literal(",\"bullet\":{\"version\":").text(manifest.bullet.version);
    out.literal(",\"bt_bullet_version\":").integer(manifest.bullet.bt_bullet_version);
    out.literal("}");
    out.literal(",\"conventions\":{\"coordinate_system\":").text(manifest.conventions.coordinate_system);
    out.literal(",\"handedness\":").text(manifest.conventions.handedness);
    out.literal(",\"up_axis\":").text(manifest.conventions.up_axis);
    out.literal(",\"unit\":").text(manifest.conventions.unit);
    out.literal(",\"fps\":").number(manifest.conventions.fps);
    out.literal("}");
    out.literal(",\"timeline\":{\"fps\":").number(manifest.timeline.fps);
    out.literal(",\"start\":").integer(manifest.timeline.start);
    out.literal(",\"end\":").integer(manifest.timeline.end);
    out.literal(",\"frames\":").integer(manifest.timeline.frames);
    out.literal("}");
    out.literal(",\"physics\":{\"profile_name\":").text(manifest.physics.profile_name);
    out.literal(",\"profile_sha256\":").text(manifest.physics.profile_sha256);
    out.literal(",\"substeps\":").integer(manifest.physics.substeps);
    out.literal(",\"gravity\":");
    write_components(out, manifest.physics.gravity);
    if (manifest.physics.has_start_frame) {
        out.literal(",\"start_frame\":").integer(manifest.physics.start_frame);
    }
    out.literal("}");
    if (manifest.physics_inputs.recorded) {
        out.literal(",\"physics_inputs\":");
        write_physics_inputs(out, manifest.physics_inputs);
    }
    if (manifest.settling.recorded) {
        out.literal(",\"settling\":");
        write_settling(out, manifest.settling);
    }
    if (manifest.feasibility.recorded) {
        out.literal(",\"start_pose_feasibility\":");
        write_feasibility(out, manifest.feasibility);
    }
    out.literal(",\"inputs\":");
    write_list(out, manifest.inputs, write_entry);
    out.literal(",\"outputs\":");
    write_list(out, manifest.outputs, write_entry);
    out.literal(",\"operators\":");
    write_list(out, manifest.operators, write_operator);
    if (stamp) {
        out.literal(",\"generated_at_utc\":").text(manifest.generated_at_utc);
    }
    out.literal("}\n");
    return out.take();
}

bool write_manifest(const std::string &path, const Manifest &manifest, bool stamp, std::string *err) {
    if (!validate_for_write(manifest, err))
        return false;
    const std::string text = manifest_json(manifest, stamp);
    const std::string staging = path + "." + unique_suffix("staging");
    {
        std::ofstream out(fs_path(staging), std::ios::binary | std::ios::trunc);
        if (!out) {
            io::TextBuilder why;
            why.literal("cannot open the staging file '")
                .literal(staging)
                .literal("' for writing (the target '")
                .literal(path)
                .literal("' is untouched): ");
            write_errno_detail(why);
            io::refuse(err, why);
            return false;
        }
        out.write(text.data(), static_cast<std::streamsize>(text.size()));
        out.flush();
        if (!out) {
            io::refuse(err, io::TextBuilder()
                                .literal("failed while writing the staging file '")
                                .literal(staging)
                                .literal("' (the target '")
                                .literal(path)
                                .literal("' is untouched)"));
            std::error_code ignored;
            std::filesystem::remove(fs_path(staging), ignored);
            return false;
        }
    }
    std::error_code rename_error;
    std::filesystem::rename(fs_path(staging), fs_path(path), rename_error);
    if (rename_error) {
        io::refuse(err, io::TextBuilder()
                            .literal("cannot install '")
                            .literal(path)
                            .literal("': renaming '")
                            .literal(staging)
                            .literal("' failed: ")
                            .literal(system_error_text(rename_error)));
        std::error_code ignored;
        std::filesystem::remove(fs_path(staging), ignored);
        return false;
    }
    return true;
}

bool read_manifest(const std::string &path, Manifest *out, std::string *err) {
    if (out == nullptr)
        return io::refuse(err, io::TextBuilder().literal("read_manifest: null output"));
    std::ifstream in(fs_path(path), std::ios::binary);
    if (!in) {
        return io::refuse(err,
                          io::TextBuilder().literal("cannot open manifest '").literal(path).literal("' for reading"));
    }
    std::string text((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());

    Value root;
    std::string parse_error;
    if (!json::parse(text, &root, &parse_error)) {
        return io::refuse(err, io::TextBuilder()
                                   .literal("manifest '")
                                   .literal(path)
                                   .literal("' is not valid JSON: ")
                                   .literal(parse_error));
    }
    if (!root.is_object())
        return io::refuse(err,
                          io::TextBuilder().literal("manifest '").literal(path).literal("' must be a JSON object"));

    Manifest manifest;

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
        return io::refuse(err, io::TextBuilder()
                                   .literal("manifest '")
                                   .literal(path)
                                   .literal("' timeline.frames (")
                                   .integer(manifest.timeline.frames)
                                   .literal(") != end - start + 1 (")
                                   .integer(manifest.timeline.end - manifest.timeline.start + 1)
                                   .literal(")"));
    }

    const Value *physics = nullptr;
    if (!take_object(root, "physics", path, true, &physics, err))
        return false;
    if (!take_string(*physics, "physics.profile_name", path, true, &manifest.physics.profile_name, err))
        return false;
    if (!take_string(*physics, "physics.profile_sha256", path, true, &manifest.physics.profile_sha256, err))
        return false;
    if (!is_sha256_hex(manifest.physics.profile_sha256)) {
        return io::refuse(err, io::TextBuilder()
                                   .literal("manifest '")
                                   .literal(path)
                                   .literal("' physics.profile_sha256 is not a 64-char lowercase hex digest: '")
                                   .literal(manifest.physics.profile_sha256)
                                   .literal("'"));
    }
    long long substeps = 0;
    if (!take_int(*physics, "physics.substeps", path, true, &substeps, err))
        return false;
    manifest.physics.substeps = static_cast<int>(substeps);
    const Value *gravity = nullptr;
    if (!take_array(*physics, "physics.gravity", path, true, &gravity, err))
        return false;
    if (gravity->array.size() != 3) {
        return io::refuse(
            err,
            io::TextBuilder().literal("manifest '").literal(path).literal("' physics.gravity must have 3 numbers"));
    }
    for (std::size_t i = 0; i < 3; ++i) {
        if (!gravity->array[i].is_number()) {
            return io::refuse(err, io::TextBuilder()
                                       .literal("manifest '")
                                       .literal(path)
                                       .literal("' physics.gravity[")
                                       .integer(static_cast<long long>(i))
                                       .literal("] must be a number"));
        }
        manifest.physics.gravity[i] = gravity->array[i].number;
    }
    if (const Value *start_frame = physics->find("start_frame"); start_frame != nullptr) {
        if (!start_frame->is_number()) {
            return io::refuse(err, io::TextBuilder()
                                       .literal("manifest '")
                                       .literal(path)
                                       .literal("' physics.start_frame must be a number"));
        }
        manifest.physics.has_start_frame = true;
        manifest.physics.start_frame = start_frame->integer;
        if (manifest.physics.start_frame < 0) {
            return io::refuse(err, io::TextBuilder()
                                       .literal("manifest '")
                                       .literal(path)
                                       .literal("' physics.start_frame must not be negative"));
        }
    }

    if (const Value *effective = root.find("physics_inputs"); effective != nullptr) {
        if (!effective->is_object()) {
            return io::refuse(err, io::TextBuilder()
                                       .literal("manifest '")
                                       .literal(path)
                                       .literal("' field 'physics_inputs' must be an object"));
        }
        ManifestPhysicsInputs &out = manifest.physics_inputs;
        long long substeps = 0;
        long long start_frame = 0;
        long long blend = 0;
        long long hold = 0;
        if (!take_string(*effective, "physics_inputs.profile_name", path, true, &out.profile_name, err))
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
            return io::refuse(err, io::TextBuilder()
                                       .literal("manifest '")
                                       .literal(path)
                                       .literal("' physics_inputs.gravity must have 3 numbers"));
        }
        for (std::size_t i = 0; i < 3; ++i) {
            if (!gravity->array[i].is_number()) {
                return io::refuse(err, io::TextBuilder()
                                           .literal("manifest '")
                                           .literal(path)
                                           .literal("' physics_inputs.gravity[")
                                           .integer(static_cast<long long>(i))
                                           .literal("] must be a number"));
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
            return io::refuse(err, io::TextBuilder()
                                       .literal("manifest '")
                                       .literal(path)
                                       .literal("' physics_inputs.profile_sha256 is not a 64-char lowercase hex "
                                                "digest: '")
                                       .literal(out.profile_sha256)
                                       .literal("'"));
        }
        if (out.profile_name.empty()) {
            return io::refuse(err, io::TextBuilder()
                                       .literal("manifest '")
                                       .literal(path)
                                       .literal("' physics_inputs.profile_name must not be empty"));
        }
        if (substeps < 1 || start_frame < 0 || blend < 0 || hold < 0) {
            return io::refuse(err, io::TextBuilder()
                                       .literal("manifest '")
                                       .literal(path)
                                       .literal("' physics_inputs carries an out-of-range value (substeps ")
                                       .integer(substeps)
                                       .literal(", start_frame ")
                                       .integer(start_frame)
                                       .literal(", preroll ")
                                       .integer(blend)
                                       .literal("+")
                                       .integer(hold)
                                       .literal(")"));
        }
        out.substeps = static_cast<int>(substeps);
        out.start_frame = start_frame;
        out.preroll_blend_steps = static_cast<int>(blend);
        out.preroll_hold_steps = static_cast<int>(hold);
        out.recorded = true;
    }
    if (const Value *settling = root.find("settling"); settling != nullptr) {
        if (!settling->is_object()) {
            return io::refuse(
                err,
                io::TextBuilder().literal("manifest '").literal(path).literal("' field 'settling' must be an object"));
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
            return io::refuse(
                err,
                io::TextBuilder().literal("manifest '").literal(path).literal("' settling carries a negative value"));
        }
        out.blend_steps = static_cast<int>(blend);
        out.hold_steps = static_cast<int>(hold);
        out.steps = steps;
        out.dynamic_bodies = static_cast<int>(bodies);
        out.recorded = true;
    }
    if (const Value *feasibility = root.find("start_pose_feasibility"); feasibility != nullptr) {
        if (!feasibility->is_object()) {
            return io::refuse(err, io::TextBuilder()
                                       .literal("manifest '")
                                       .literal(path)
                                       .literal("' field 'start_pose_feasibility' must be an object"));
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
        if (!read_entry(inputs->array[i], path, where_of("inputs", i), &entry, err))
            return false;
        manifest.inputs.push_back(entry);
    }
    const Value *outputs = nullptr;
    if (!take_array(root, "outputs", path, true, &outputs, err))
        return false;
    for (std::size_t i = 0; i < outputs->array.size(); ++i) {
        ManifestEntry entry;
        if (!read_entry(outputs->array[i], path, where_of("outputs", i), &entry, err))
            return false;
        manifest.outputs.push_back(entry);
    }
    const Value *operators = nullptr;
    if (!take_array(root, "operators", path, true, &operators, err))
        return false;
    for (std::size_t i = 0; i < operators->array.size(); ++i) {
        ManifestOperator op;
        if (!read_operator(operators->array[i], path, where_of("operators", i), &op, err))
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
        candidates.push_back(forward_slashes(to_utf8((parent / entry).lexically_normal())));
    }
    const std::filesystem::path cwd = std::filesystem::current_path(ec);
    const std::string via_cwd = forward_slashes(to_utf8((cwd / entry).lexically_normal()));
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
            issue.entry = where_of(group, i);
            issue.role = entry.role;
            issue.path = entry.path;

            const std::string resolved = resolve_manifest_path(path, entry.path);
            std::string file_error;
            long long actual_bytes = 0;
            if (!file_bytes(resolved, &actual_bytes, &file_error)) {
                const std::vector<std::string> candidates = manifest_path_candidates(path, entry.path);
                io::TextBuilder message;
                message.literal(file_error);
                if (candidates.size() > 1)
                    message.literal(" (also tried ").literal(candidates[1]).literal(")");
                message.literal(" (recorded ")
                    .integer(entry.bytes)
                    .literal(" bytes, sha256 ")
                    .literal(entry.sha256)
                    .literal(")");
                issue.message = message.take();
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
                io::TextBuilder message;
                message.literal("sha256 mismatch: expected ")
                    .literal(entry.sha256)
                    .literal(", actual ")
                    .literal(actual_hash);
                if (actual_bytes != entry.bytes) {
                    message.literal(" (bytes mismatch: expected ")
                        .integer(entry.bytes)
                        .literal(", actual ")
                        .integer(actual_bytes)
                        .literal(")");
                }
                issue.message = message.take();
                found.push_back(issue);
                continue;
            }
            if (actual_bytes != entry.bytes) {
                issue.message = io::TextBuilder()
                                    .literal("bytes mismatch: expected ")
                                    .integer(entry.bytes)
                                    .literal(", actual ")
                                    .integer(actual_bytes)
                                    .literal(" (sha256 matches)")
                                    .take();
                found.push_back(issue);
            }
        }
    };
    check("inputs", manifest.inputs);
    check("outputs", manifest.outputs);

    if (issues != nullptr)
        *issues = found;
    if (!found.empty()) {
        return io::refuse(err, io::TextBuilder()
                                   .literal("manifest '")
                                   .literal(path)
                                   .literal("': ")
                                   .integer(static_cast<long long>(found.size()))
                                   .literal(" of ")
                                   .integer(static_cast<long long>(checked))
                                   .literal(" entries failed verification"));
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
