module;

#include "core/file_ops.h"
#include "core/path_text.h"
#include "mmdm_version.h"

#include <cerrno>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <system_error>
#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <ios>
#include <string>
#include <vector>

module mmdm.manifest;

import mmdm.digest;
import mmdm.physics;
import mmdm.sha256;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace {

constexpr std::size_t kHashChunk = 1u << 20;

std::filesystem::path fs_path(const std::string &path) { return from_utf8(path); }

std::string where_of(const std::string &field, std::size_t index) {
    return TextBuilder().literal(field).literal("[").integer(static_cast<long long>(index)).literal("]").take();
}

bool validate_entries(const std::vector<ManifestEntry> &entries, const std::string &field, std::string *err) {
    for (std::size_t i = 0; i < entries.size(); ++i) {
        const ManifestEntry &entry = entries[i];
        const std::string where = where_of(field, i);
        if (entry.role.empty())
            return refuse(err, TextBuilder().literal(where).literal(".role must not be empty"));
        if (forward_slashes(entry.path).empty())
            return refuse(err, TextBuilder().literal(where).literal(".path must not be empty"));
        if (!is_sha256_hex(entry.sha256)) {
            return refuse(err, TextBuilder()
                                   .literal(where)
                                   .literal(".sha256 is not a 64-char lowercase hex digest: '")
                                   .literal(entry.sha256)
                                   .literal("'"));
        }
        if (entry.bytes < 0)
            return refuse(err, TextBuilder().literal(where).literal(".bytes must not be negative"));
    }
    return true;
}

bool validate_for_write(const Manifest &manifest, std::string *err) {
    if (!(manifest.timeline.fps > 0.0) || !std::isfinite(manifest.timeline.fps))
        return refuse(err, TextBuilder().literal("timeline.fps must be a positive finite number"));
    if (manifest.timeline.frames != manifest.timeline.end - manifest.timeline.start + 1) {
        return refuse(err, TextBuilder()
                               .literal("timeline.frames (")
                               .integer(manifest.timeline.frames)
                               .literal(") != end - start + 1 (")
                               .integer(manifest.timeline.end - manifest.timeline.start + 1)
                               .literal(")"));
    }
    if (manifest.physics.profile_name.empty()) {
        return refuse(err,
                      TextBuilder().literal("physics.profile_name must not be empty (plan section 6.1 requirement 3)"));
    }
    if (!is_sha256_hex(manifest.physics.profile_sha256)) {
        return refuse(err, TextBuilder()
                               .literal("physics.profile_sha256 is not a 64-char lowercase hex digest: '")
                               .literal(manifest.physics.profile_sha256)
                               .literal("'"));
    }
    if (manifest.physics.substeps < 1)
        return refuse(err, TextBuilder().literal("physics.substeps must be >= 1"));
    for (double component : manifest.physics.gravity) {
        if (!std::isfinite(component))
            return refuse(err, TextBuilder().literal("physics.gravity must be finite"));
    }
    if (manifest.physics_inputs.recorded) {
        const ManifestPhysicsInputs &inputs = manifest.physics_inputs;
        if (inputs.profile_name.empty())
            return refuse(err, TextBuilder().literal("physics_inputs.profile_name must not be empty"));
        if (!is_sha256_hex(inputs.profile_sha256)) {
            return refuse(err, TextBuilder()
                                   .literal("physics_inputs.profile_sha256 is not a 64-char lowercase hex digest: '")
                                   .literal(inputs.profile_sha256)
                                   .literal("'"));
        }
        if (inputs.substeps < 1 || inputs.start_frame < 0 || !preroll_seed_named(inputs.preroll_seed, nullptr) ||
            inputs.preroll_blend_steps < 0 || inputs.preroll_hold_steps < 0 || inputs.preroll_curve_x1 < 0 ||
            inputs.preroll_curve_x1 > kCurveByteMaximum || inputs.preroll_curve_y1 < 0 ||
            inputs.preroll_curve_y1 > kCurveByteMaximum || inputs.preroll_curve_x2 < 0 ||
            inputs.preroll_curve_x2 > kCurveByteMaximum || inputs.preroll_curve_y2 < 0 ||
            inputs.preroll_curve_y2 > kCurveByteMaximum) {
            return refuse(err, TextBuilder().literal("physics_inputs carries an out-of-range value"));
        }
    }
    if (manifest.world.recorded) {
        if (manifest.world.models.empty())
            return refuse(err, TextBuilder().literal("world.models must name at least one model of the world"));
        for (const ManifestWorldModel &model : manifest.world.models) {
            if (model.model < 0 || model.bones < 0 || model.rigid_bodies < 0 || model.joints < 0) {
                return refuse(err, TextBuilder().literal("world.models carries a negative count or model number"));
            }
            if (model.bones > 0 && model.master_bone.empty()) {
                return refuse(err, TextBuilder().literal("world.models carries a model with bones and no master bone"));
            }
        }
    }
    if (manifest.settling.recorded) {
        const ManifestSettling &settling = manifest.settling;
        if (settling.blend_steps < 0 || settling.hold_steps < 0 || settling.steps < 0 || settling.dynamic_bodies < 0)
            return refuse(err, TextBuilder().literal("settling carries a negative value"));
    }
    if (manifest.folds.recorded) {
        if (manifest.folds.targets.empty())
            return refuse(err, TextBuilder().literal("folds.targets must name at least one binding the keys were folded"
                                                     " from"));
        for (const ManifestFoldedTarget &target : manifest.folds.targets) {
            if (target.model < 0 || target.bone.empty())
                return refuse(err,
                              TextBuilder().literal("folds.targets carries a negative model number or no bone name"));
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
                    return refuse(
                        err, TextBuilder().literal("start_pose_feasibility carries an inconsistent joint box family"));
                }
            }
            if (snapshot->frame < 0)
                return refuse(err, TextBuilder().literal("start_pose_feasibility carries a negative frame"));
        }
    }
    if (!validate_entries(manifest.inputs, "inputs", err))
        return false;
    if (!validate_entries(manifest.outputs, "outputs", err))
        return false;
    return true;
}

void write_components(TextBuilder &out, const double (&components)[3]) {
    out.literal("[");
    for (std::size_t i = 0; i < 3; ++i) {
        if (i != 0)
            out.literal(",");
        out.number(components[i]);
    }
    out.literal("]");
}

void write_joint_box_family(TextBuilder &out, const ManifestJointBoxFamily &family) {
    out.literal("{\"judged\":").integer(family.judged);
    out.literal(",\"violating\":").integer(family.violating);
    out.literal(",\"worst_excess\":").number(family.worst_excess);
    out.literal(",\"worst_joint\":").text(family.worst_joint);
    out.literal(",\"worst_axis\":").integer(family.worst_axis);
    out.literal("}");
}

void write_joint_box_snapshot(TextBuilder &out, const ManifestJointBoxSnapshot &snapshot) {
    out.literal("{\"frame\":").integer(snapshot.frame);
    out.literal(",\"translation\":");
    write_joint_box_family(out, snapshot.translation);
    out.literal(",\"angular\":");
    write_joint_box_family(out, snapshot.angular);
    out.literal("}");
}

void write_physics_inputs(TextBuilder &out, const ManifestPhysicsInputs &inputs) {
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
    out.literal(",\"preroll_seed\":").text(inputs.preroll_seed);
    out.literal(",\"preroll_blend_steps\":").integer(inputs.preroll_blend_steps);
    out.literal(",\"preroll_hold_steps\":").integer(inputs.preroll_hold_steps);
    out.literal(",\"preroll_curve_x1\":").integer(inputs.preroll_curve_x1);
    out.literal(",\"preroll_curve_y1\":").integer(inputs.preroll_curve_y1);
    out.literal(",\"preroll_curve_x2\":").integer(inputs.preroll_curve_x2);
    out.literal(",\"preroll_curve_y2\":").integer(inputs.preroll_curve_y2);
    out.literal(",\"preroll_source\":").text(inputs.preroll_source);
    out.literal("}");
}

void write_world_model(TextBuilder &out, const ManifestWorldModel &model) {
    out.literal("{\"model\":").integer(model.model);
    out.literal(",\"name\":").text(model.name);
    out.literal(",\"master_bone\":").text(model.master_bone);
    out.literal(",\"bones\":").integer(model.bones);
    out.literal(",\"rigid_bodies\":").integer(model.rigid_bodies);
    out.literal(",\"joints\":").integer(model.joints);
    out.literal("}");
}

void write_settling(TextBuilder &out, const ManifestSettling &settling) {
    out.literal("{\"blend_steps\":").integer(settling.blend_steps);
    out.literal(",\"hold_steps\":").integer(settling.hold_steps);
    out.literal(",\"steps\":").integer(settling.steps);
    out.literal(",\"dynamic_bodies\":").integer(settling.dynamic_bodies);
    out.literal(",\"max_linear_velocity\":").number(settling.max_linear_velocity);
    out.literal(",\"max_angular_velocity\":").number(settling.max_angular_velocity);
    out.literal(",\"max_step_displacement\":").number(settling.max_step_displacement);
    out.literal("}");
}

void write_folded_target(TextBuilder &out, const ManifestFoldedTarget &target) {
    out.literal("{\"model\":").integer(target.model);
    out.literal(",\"bone\":").text(target.bone);
    out.literal("}");
}

void write_feasibility(TextBuilder &out, const ManifestStartPoseFeasibility &feasibility) {
    out.literal("{\"tolerance\":0,\"preroll_end\":");
    write_joint_box_snapshot(out, feasibility.preroll_end);
    out.literal(",\"start_frame\":");
    write_joint_box_snapshot(out, feasibility.start_frame);
    out.literal("}");
}

void write_entry(TextBuilder &out, const ManifestEntry &entry) {
    out.literal("{\"role\":").text(entry.role);
    out.literal(",\"path\":").text(forward_slashes(entry.path));
    out.literal(",\"sha256\":").text(entry.sha256);
    out.literal(",\"bytes\":").integer(entry.bytes);
    out.literal("}");
}

void write_operator(TextBuilder &out, const ManifestOperator &op) {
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

template <typename T, typename Fn> void write_list(TextBuilder &out, const std::vector<T> &items, Fn fn) {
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

void write_errno_detail(TextBuilder &out) {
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
        TextBuilder why;
        why.literal("cannot open '").literal(path).literal("' for hashing: ");
        write_errno_detail(why);
        refuse(err, why);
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
        refuse(err, TextBuilder().literal("failed while reading '").literal(path).literal("'"));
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
            refuse(err, TextBuilder().literal("file not found: ").literal(path));
        } else if (directory) {
            refuse(err, TextBuilder().literal("not a regular file: ").literal(path));
        } else {
            refuse(err, TextBuilder().literal("cannot stat '").literal(path).literal("': ").literal(detail));
        }
        return false;
    }
    if (out_bytes != nullptr)
        *out_bytes = static_cast<long long>(size);
    return true;
}

bool make_entry(const std::string &role, const std::string &path, ManifestEntry *out, std::string *err) {
    if (out == nullptr)
        return refuse(err, TextBuilder().literal("make_entry: null output"));
    if (role.empty())
        return refuse(err, TextBuilder().literal("make_entry: role must not be empty"));
    const std::string normalized = forward_slashes(path);
    if (normalized.empty())
        return refuse(err, TextBuilder().literal("make_entry: path must not be empty"));
    std::string hash_error;
    const std::string digest = sha256_file(normalized, &hash_error);
    if (digest.empty()) {
        return refuse(err,
                      TextBuilder().literal("cannot hash '").literal(normalized).literal("': ").literal(hash_error));
    }
    long long bytes = 0;
    if (!file_bytes(normalized, &bytes, &hash_error)) {
        return refuse(err,
                      TextBuilder().literal("cannot stat '").literal(normalized).literal("': ").literal(hash_error));
    }
    out->role = role;
    out->path = normalized;
    out->sha256 = digest;
    out->bytes = bytes;
    return true;
}

std::string manifest_json(const Manifest &manifest, bool stamp) {
    TextBuilder out;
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
    if (manifest.world.recorded) {
        out.literal(",\"world\":{\"models\":");
        write_list(out, manifest.world.models, write_world_model);
        out.literal("}");
    }
    if (manifest.settling.recorded) {
        out.literal(",\"settling\":");
        write_settling(out, manifest.settling);
    }
    if (manifest.folds.recorded) {
        out.literal(",\"folds\":{\"targets\":");
        write_list(out, manifest.folds.targets, write_folded_target);
        out.literal("}");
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
    const std::string staging = TextBuilder().literal(path).literal(".").literal(unique_suffix("staging")).take();
    {
        std::ofstream out(fs_path(staging), std::ios::binary | std::ios::trunc);
        if (!out) {
            TextBuilder why;
            why.literal("cannot open the staging file '")
                .literal(staging)
                .literal("' for writing (the target '")
                .literal(path)
                .literal("' is untouched): ");
            write_errno_detail(why);
            refuse(err, why);
            return false;
        }
        out.write(text.data(), static_cast<std::streamsize>(text.size()));
        out.flush();
        if (!out) {
            refuse(err, TextBuilder()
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
        refuse(err, TextBuilder()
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

}
