#include "bake/engine.h"

#include "bake/bake_keys.h"
#include "bake/bake_plan.h"
#include "core/evaluation_model_sources.h"
#include "core/file_ops.h"
#include "core/json_writer.h"
#include "core/log_line.h"
#include "core/math.h"
#include "core/model_asset.h"
#include "core/path_text.h"
#include "core/progress.h"
#include "core/project_value.h"
#include "eval/motion_sampler.h"
#include "eval/world_walk.h"
#include "io/pmx_reader.h"
#include "io/text_spelling.h"
#include "io/vmd_file.h"
#include "mmdm_version.h"
#include "physics/master_bone.h"
#include "physics/physics_profile_load.h"
#include "physics/physics_stepper_factory.h"
#include "report/digest.h"
#include "report/manifest.h"

#include <LinearMath/btScalar.h>

#include <algorithm>
#include <charconv>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <memory>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

#ifndef MMDM_BUILD_KIND
#define MMDM_BUILD_KIND ""
#endif

namespace mmdm {
namespace {

std::string build_kind_text() {
    const std::string kind = MMDM_BUILD_KIND;
    return kind.empty() ? std::string("unknown") : kind;
}

std::string file_stem(const std::string &path) {
    const std::size_t slash = path.find_last_of("/\\");
    std::string name = slash == std::string::npos ? path : path.substr(slash + 1);
    const std::size_t dot = name.find_last_of('.');
    if (dot != std::string::npos && dot > 0)
        name = name.substr(0, dot);
    return name.empty() ? std::string("model") : name;
}

std::string join_path(const std::string &dir, const std::string &name) {
    if (dir.empty())
        return name;
    const char last = dir[dir.size() - 1];
    if (last == '/' || last == '\\')
        return dir + name;
    return TextBuilder().literal(dir).literal("/").literal(name).take();
}

//   A reading a person compares against a limit is a fixed number of decimals, not the shortest form a JSON number is
//   written in: this is the one other spelling in this layer, and only the two tolerance readings below use it.
void append_fixed(TextBuilder &out, double value, int decimals) {
    char buffer[64];
    const std::to_chars_result written =
        std::to_chars(buffer, buffer + sizeof(buffer), value, std::chars_format::fixed, decimals);
    if (written.ec != std::errc()) {
        out.push('0');
        return;
    }
    out.append(buffer, static_cast<std::size_t>(written.ptr - buffer));
}

void append_matrix(TextBuilder &out, const Mat4 &m) {
    out.literal("[");
    for (int i = 0; i < 16; i++) {
        if (i != 0)
            out.literal(",");
        out.number(static_cast<double>(m.m[i]));
    }
    out.literal("]");
}

ManifestJointBoxFamily to_manifest_family(const JointBoxFamily &family) {
    ManifestJointBoxFamily out;
    out.judged = family.judged;
    out.violating = family.violating;
    out.worst_excess = family.worst_excess;
    out.worst_joint = family.worst_joint;
    out.worst_axis = family.worst_axis;
    return out;
}

ManifestJointBoxSnapshot to_manifest_snapshot(const PhysicsFeasibilitySnapshot &snapshot) {
    ManifestJointBoxSnapshot out;
    out.frame = snapshot.frame;
    out.translation = to_manifest_family(snapshot.boxes.translation);
    out.angular = to_manifest_family(snapshot.boxes.angular);
    return out;
}

bool write_staging_file(const std::string &path, const void *data, std::size_t size, std::string *error) {
    std::ofstream out(from_utf8(path), std::ios::binary | std::ios::trunc);
    if (!out) {
        if (error != nullptr)
            *error =
                TextBuilder().literal("cannot open the staging file '").literal(path).literal("' for writing").take();
        return false;
    }
    if (size != 0)
        out.write(static_cast<const char *>(data), static_cast<std::streamsize>(size));
    out.flush();
    if (!out) {
        if (error != nullptr)
            *error = TextBuilder().literal("failed while writing the staging file '").literal(path).literal("'").take();
        return false;
    }
    return true;
}

bool a_bone_track_is_written(const ModelAsset &model, std::size_t bone, bool include_physics) {
    return include_physics || !bone_is_driven_by_physics(model, static_cast<BoneIndex>(bone));
}

void remove_staging_file(const std::string &path) {
    std::error_code ignored;
    std::filesystem::remove(from_utf8(path), ignored);
}

inline bool finite_of(float value) { return std::isfinite(value); }
inline bool finite_of(double value) { return std::isfinite(value); }
inline bool finite_of(const Vec3 &value) { return finite_of(value.x) && finite_of(value.y) && finite_of(value.z); }
inline bool finite_of(const Quat &value) {
    return finite_of(value.x) && finite_of(value.y) && finite_of(value.z) && finite_of(value.w);
}
inline bool finite_of(const Mat4 &value) {
    for (int i = 0; i < 16; i++) {
        if (!finite_of(value.m[i]))
            return false;
    }
    return true;
}

constexpr std::size_t kMaxNonFiniteNames = 4;

struct EvalOutput {
    std::vector<std::vector<std::vector<Mat4>>> worlds;
    std::vector<EvalWarning> warnings;
    std::vector<std::string> stepper_warnings;
    long long physics_steps = 0;
    PhysicsSettlingReport settling;
    PhysicsFeasibilitySnapshot preroll_end;
    PhysicsFeasibilitySnapshot start_frame;
    std::vector<std::string> non_finite;
    long long non_finite_values = 0;
    long long world_models = 0;
    long long world_rigid_bodies = 0;
};

std::string non_finite_eval_error(const EvalOutput &out, const char *pass) {
    TextBuilder text;
    text.literal("bake: the evaluation range (")
        .literal(pass)
        .literal(") produced non-finite numbers: ")
        .literal(out.non_finite.front());
    for (std::size_t i = 1; i < out.non_finite.size(); i++) {
        text.literal(" | ").literal(out.non_finite[i]);
    }
    text.literal(" -- ")
        .integer(out.non_finite_values)
        .literal(" non-finite value(s) in this pass. The bake STOPS here and writes NO product: a non-finite pose "
                 "must not be laundered into one (the baked VMD would carry NaN float bytes, and every JSON number "
                 "printer turns a non-finite value into a silent 0 -- see src/core/json_writer.cpp). Fix the input "
                 "asset (or the model/motion/profile) and bake again");
    return text.take();
}

//   The frame a walk keeps, handed over as the two rows the walk wrote for it: the animated cells a key is written
//   from and the pose the evaluator published, whose own local cells carry the answer for the bones a controller chain
//   moved (their animated cells are not where the half left it). The ordinal is the written model this frame belongs to;
//   the bindings are that frame's own, and the row of the table that model stands in.
using KeptFrame = std::function<void(std::size_t, FrameIndex, const std::vector<LocalPose> &,
                                     const std::vector<BonePose> &, const BindingChain &, std::size_t)>;

//   Everything one bake pass reads, named one by one: the world table it walks (one row per model of the scene), the
//   rows of it this batch writes, and the pose table each of them keeps. The two per-call tables the evaluator and the
//   stepper read come out of the table, so the pass walks the same world the export preview walks.
EvalOutput evaluate_range(const WorldTable &table, const std::vector<std::size_t> &written, PoseSet &poses,
                          PhysicsStepper *stepper, const PhysicsProfile &profile, int substeps, long long seed,
                          long long to, long long keep_from, const KeptFrame &keep_frame, bool want_worlds,
                          bool report_progress = false) {
    EvalOutput out;
    const long long walk_count = to - seed + 1;
    out.worlds.resize(written.size());
    std::vector<std::vector<LocalPose>> frame_poses(written.size());
    for (std::size_t kept = 0; kept < written.size(); kept++) {
        const std::size_t bone_count = table[written[kept]].asset->skeleton.bones.size();
        frame_poses[kept].resize(bone_count);
        if (want_worlds)
            out.worlds[kept].assign(static_cast<std::size_t>(walk_count), std::vector<Mat4>(bone_count));
    }
    SkeletonEvaluator evaluator;
    evaluator.set_start_frame(static_cast<FrameIndex>(seed));
    NullPhysicsStepper null_stepper;
    PhysicsStepper &physics = stepper != nullptr ? *stepper : null_stepper;
    WorldInHand world = a_world_in_hand(table, physics, poses, GestureOverride{});
    world.machine = &evaluator;
    WorldWalk walk;
    walk.world = &world;
    walk.profile = &profile;
    walk.substeps = substeps;
    walk.first = static_cast<FrameIndex>(seed);
    walk.last = static_cast<FrameIndex>(to);
    walk.keep_from = static_cast<FrameIndex>(keep_from);
    walk.pose_of_frame = [&evaluator, &poses, &world](FrameIndex frame) {
        evaluator.evaluate(world.table, poses, frame, GestureOverride{});
    };
    //   The row each frame just walked published, kept for the keep callback that runs right after it on that same
    //   frame: the publish of the next frame is what overwrites it, and that one is a frame later.
    std::vector<const std::vector<BonePose> *> published(written.size(), nullptr);
    walk.frame_is_walked = [&](FrameIndex frame, bool, const std::vector<WorldWrittenRow> &rows) {
        if (report_progress) {
            report_operator_progress(static_cast<long long>(frame) - seed + 1, walk_count);
        }
        //   The rows a frame's write-back wrote are the world's answer for that frame: the pose this pass reads is the
        //   settled one, the way a reader of the picture reads it. A frame the world advanced no step on wrote nothing
        //   back, and its pose stays the animation one.
        const std::vector<ModelEvaluation> &settled =
            rows.empty() ? evaluator.results() : frame_pose_handed_out(world, frame);
        const std::size_t at = static_cast<std::size_t>(static_cast<long long>(frame) - seed);
        for (std::size_t kept = 0; kept < written.size(); kept++) {
            const std::size_t model_at = written[kept];
            if (model_at >= settled.size()) {
                published[kept] = nullptr;
                continue;
            }
            const std::vector<BonePose> &bones = settled[model_at].bones;
            const Skeleton &skeleton = table[model_at].asset->skeleton;
            published[kept] = &bones;
            std::vector<LocalPose> &row = frame_poses[kept];
            std::fill(row.begin(), row.end(), LocalPose{});
            for (std::size_t i = 0; i < row.size() && i < bones.size(); i++) {
                const BonePose &bone = bones[i];
                const bool finite_position = finite_of(bone.translate);
                const bool finite_rotation = finite_of(bone.rotate);
                const bool finite_world = !want_worlds || finite_of(bone.world);
                if (!finite_position || !finite_rotation || !finite_world) {
                    out.non_finite_values++;
                    if (out.non_finite.size() < kMaxNonFiniteNames) {
                        TextBuilder what;
                        what.literal("frame ")
                            .integer(static_cast<long long>(frame))
                            .literal(" model #")
                            .integer(table[model_at].model_identity)
                            .literal(" bone ")
                            .integer(static_cast<long long>(i))
                            .literal(" '")
                            .literal(skeleton.bones[i].name)
                            .literal("'");
                        if (!finite_position)
                            what.literal(" position");
                        if (!finite_rotation)
                            what.literal(" rotation");
                        if (!finite_world)
                            what.literal(" world");
                        out.non_finite.push_back(what.take());
                    }
                    continue;
                }
                row[i].translate = bone.translate;
                row[i].rotate = bone.rotate;
                row[i].base_translate = bone.base_translate;
                row[i].base_rotate = bone.base_rotate;
                row[i].append_translate = bone.append_translate;
                row[i].append_rotate = bone.append_rotate;
                if (want_worlds)
                    out.worlds[kept][at][i] = bone.world;
            }
        }
    };
    static const std::vector<BonePose> kNoPublishedPose;
    walk.keep_frame = [&frame_poses, &keep_frame, &published, &written, &evaluator](FrameIndex frame) {
        for (std::size_t kept = 0; kept < written.size(); kept++) {
            keep_frame(kept, frame, frame_poses[kept], published[kept] != nullptr ? *published[kept] : kNoPublishedPose,
                       evaluator.bindings(), written[kept]);
        }
    };
    const WorldWalkResult walked = walk_the_world(walk);
    out.world_models = walked.models;
    out.world_rigid_bodies = walked.rigid_bodies;
    out.warnings = evaluator.warnings();
    const PhysicsRunReport &report = physics.report(world.physics, poses);
    out.stepper_warnings = report.warnings;
    out.physics_steps = physics.steps();
    out.settling = report.settling;
    const auto note_settling = [&out](const char *field, double value) {
        if (finite_of(value))
            return;
        out.non_finite_values++;
        if (out.non_finite.size() < kMaxNonFiniteNames) {
            out.non_finite.push_back(
                TextBuilder().literal("settling ").literal(field).literal(" (reported and never judged)").take());
        }
    };
    note_settling("max_linear_velocity", out.settling.max_linear_velocity);
    note_settling("max_angular_velocity", out.settling.max_angular_velocity);
    note_settling("max_step_displacement", out.settling.max_step_displacement);
    out.preroll_end = physics.feasibility(world.physics, PhysicsBoxPoint::PrerollEnd);
    out.start_frame = physics.feasibility(world.physics, PhysicsBoxPoint::StartFrame);
    return out;
}

}

BakedBatch bake_models(const BakeRequest &request) {
    BakedBatch result;
    const auto info = [&result](std::string_view text) { result.log.push_back(log_line(LogLevel::Info, text)); };
    const auto warn = [&result](std::string_view text) { result.log.push_back(log_line(LogLevel::Warn, text)); };
    const auto fail_now = [&result](std::string_view message) {
        result.ok = false;
        result.products.clear();
        result.problem = std::string(message);
        const std::string line = log_line(LogLevel::Fail, message);
        result.log.push_back(line);
        std::cerr << line << std::endl;
        return std::move(result);
    };
    const std::size_t count = request.written_models.size();
    if (request.world.empty())
        return fail_now("bake: the request carries no world - a bake writes models of a scene, so it needs the slice "
                        "that scene composes");
    if (count == 0)
        return fail_now("bake: the request writes no model - a batch is the models it names, so it needs at least "
                        "one");
    for (std::size_t at = 0; at < count; at++) {
        const std::size_t row = request.written_models[at];
        if (row >= request.world.size()) {
            return fail_now(TextBuilder()
                                .literal("bake: the request writes row ")
                                .integer(static_cast<long long>(row))
                                .literal(" of a slice that carries ")
                                .integer(static_cast<long long>(request.world.size()))
                                .literal(" model(s)")
                                .take());
        }
        for (std::size_t other = at + 1; other < count; other++) {
            if (row == request.written_models[other]) {
                return fail_now(TextBuilder()
                                    .literal("bake: the request writes row ")
                                    .integer(static_cast<long long>(row))
                                    .literal(" twice, and one product stands for one model of the world")
                                    .take());
            }
        }
    }
    if (request.product_names.size() != count) {
        return fail_now(TextBuilder()
                            .literal("bake: the request names ")
                            .integer(static_cast<long long>(request.product_names.size()))
                            .literal(" product name(s) for ")
                            .integer(static_cast<long long>(count))
                            .literal(" written model(s), and every one of them takes its own name")
                            .take());
    }
    if (!request.ground_truth.empty() && count > 1) {
        return fail_now(TextBuilder()
                            .literal("bake: --ground-truth captures the world matrices of ONE written model, and this "
                                     "batch writes ")
                            .integer(static_cast<long long>(count))
                            .literal(" of them: the file would be a mix of several bone counts. Name one model, or "
                                     "bake without a ground truth")
                            .take());
    }
    const std::string output_dir = request.output_dir;
    if (output_dir.empty())
        return fail_now("bake requires --output-dir <dir> (or --output <dir>)");

    const bool physics_on = request.physics == Switch::On;
    const bool include_physics = request.include_physics;
    const bool stamp = request.stamp;
    const std::string ground_truth_path = request.ground_truth;
    std::string error;

    //   The slice, parsed on this thread: one row per model of the scene, in model order. A row whose file cannot be
    //   read is left out of the world, which is what a world does with a model it holds no asset for; it is left out
    //   instead of carried as a row with no asset because every reader of the physics table walks every row. A row this
    //   batch writes must be readable, or its product does not exist.
    std::vector<char> writes(request.world.size(), 0);
    for (std::size_t row : request.written_models)
        writes[row] = 1;
    std::vector<ModelAsset> parsed(request.world.size());
    std::vector<char> read(request.world.size(), 0);
    std::vector<std::size_t> unreadable;
    {
        LoadStats load_stats;
        for (std::size_t row = 0; row < request.world.size(); row++) {
            const std::string &path = request.world[row].asset_path;
            const bool written = writes[row] != 0;
            if (path.empty()) {
                if (written)
                    return fail_now("bake: the row this bake writes records no model file, so its bones, bodies and "
                                    "joints cannot be read");
                unreadable.push_back(row);
                continue;
            }
            if (load_model_file(path, parsed[row], error, written ? &load_stats : nullptr)) {
                read[row] = 1;
                continue;
            }
            if (written) {
                return fail_now(
                    TextBuilder().literal("cannot read model '").literal(path).literal("': ").literal(error).take());
            }
            unreadable.push_back(row);
        }
    }
    WorldTable table;
    table.reserve(request.world.size() - unreadable.size());
    std::vector<std::size_t> written_at(count, 0);
    for (std::size_t row = 0; row < request.world.size(); row++) {
        if (read[row] == 0)
            continue;
        for (std::size_t at = 0; at < count; at++) {
            if (request.written_models[at] == row)
                written_at[at] = table.size();
        }
        table.push_back(
            EvaluationModelSource{&parsed[row], &request.world[row].motion, request.world[row].model_identity});
    }
    if (!unreadable.empty()) {
        TextBuilder why;
        why.literal("bake.world_rows_dropped: ")
            .integer(static_cast<long long>(unreadable.size()))
            .literal(" of ")
            .integer(static_cast<long long>(request.world.size()))
            .literal(" model(s) of this scene cannot be read, so they are not in the world this batch was baked in "
                     "(their bones, bodies and joints collide with nothing):");
        for (std::size_t row : unreadable) {
            why.literal(" row ")
                .integer(static_cast<long long>(row))
                .literal(" (model #")
                .integer(request.world[row].model_identity)
                .literal(")");
        }
        why.literal(" -- every product still carries the one model this call writes for it, whose own file was read");
        warn(why.take());
    }

    for (std::size_t at = 0; at < count; at++) {
        const std::size_t row = request.written_models[at];
        const ModelAsset &model = parsed[row];
        const std::string &model_path = request.world[row].asset_path;
        const MotionValue &motion = request.world[row].motion;
        info(TextBuilder()
                 .literal("bake: model #")
                 .integer(request.world[row].model_identity)
                 .literal(" '")
                 .literal(model.name)
                 .literal("' (")
                 .integer(static_cast<long long>(model.skeleton.bones.size()))
                 .literal(" bones, ")
                 .integer(static_cast<long long>(model.rigid_bodies.size()))
                 .literal(" rigid bodies, ")
                 .integer(static_cast<long long>(model.joints.size()))
                 .literal(" joints)")
                 .literal(motion.empty() ? " and no motion of its own (rest pose)" : "")
                 .literal(", motion ")
                 .literal(motion.empty() ? std::string("(none)") : motion.identity().hex())
                 .literal(" (")
                 .integer(static_cast<long long>(motion.bone_keyframe_count()))
                 .literal(" bone keys, ")
                 .integer(static_cast<long long>(motion.morph_keyframe_count()))
                 .literal(" morph keys) | ")
                 .literal(model_path)
                 .take());
        for (const LoadWarning &warning : model.warnings) {
            warn(TextBuilder()
                     .literal(warning.code)
                     .literal(": model #")
                     .integer(request.world[row].model_identity)
                     .literal(": ")
                     .literal(warning.message)
                     .take());
        }
    }

    PhysicsProfileLoad profile_load;
    const std::string profile_param = request.profile;
    if (profile_param.empty()) {
        profile_load.profile = builtin_physics_profile();
        warn("bake.physics_profile_builtin_default: no --profile was given, so the bake used the **built-in "
             "default**, which is the compiled-in equivalent of profiles/stable.json. The manifest records its "
             "name/version/sha256 so the result is traceable, but the built-in default is not a file: it cannot "
             "be edited, and profile_sha256 (the sha256 of the canonical text of the built-in values) changes "
             "only when those compiled-in values change.");
    } else {
        profile_load = resolve_physics_profile(profile_param);
    }
    for (const std::string &line : profile_load.log)
        result.log.push_back(line);
    if (!profile_load.ok()) {
        TextBuilder problem;
        for (const std::string &line : profile_load.errors) {
            result.log.push_back(log_line(LogLevel::Fail, line));
            std::cerr << "[FAIL] " << line << std::endl;
            if (!problem.value().empty())
                problem.literal("; ");
            problem.literal(line);
        }
        return fail_now(problem.take());
    }
    PhysicsProfile profile = profile_load.profile;
    if (profile.origin == PhysicsProfile::Origin::BuiltinDefault && !profile_param.empty()) {
        warn(TextBuilder()
                 .literal("bake.physics_profile_builtin_default: --profile '")
                 .literal(profile_param)
                 .literal("' could not be located as a file, so the built-in default was used instead (see the WARN "
                          "above)")
                 .take());
    }

    const std::string expected_profile_sha = request.profile_sha256;
    if (!expected_profile_sha.empty()) {
        std::string digest_error;
        const std::string actual_profile_sha = profile_source_sha256(profile, &digest_error);
        if (actual_profile_sha.empty()) {
            return fail_now(
                TextBuilder()
                    .literal("cannot hash the physics profile this run resolved (")
                    .literal(profile.source_path.empty() ? std::string("built-in default") : profile.source_path)
                    .literal("): ")
                    .literal(digest_error)
                    .take());
        }
        if (actual_profile_sha != expected_profile_sha) {
            return fail_now(
                TextBuilder()
                    .literal("--profile-sha256 expects ")
                    .literal(expected_profile_sha)
                    .literal(", but the profile this run resolved (")
                    .literal(profile.origin_name())
                    .literal(": ")
                    .literal(profile.source_path.empty() ? std::string("built-in default") : profile.source_path)
                    .literal(") is ")
                    .literal(actual_profile_sha)
                    .literal(" -- the profile the caller resolved and the one this run would read are not the same "
                             "bytes (the file changed since, or the expectation is wrong); refusing instead of baking "
                             "with a profile nobody asked for")
                    .take());
        }
        info(TextBuilder()
                 .literal("bake: the profile digest handed over by the caller matches the one this run read: ")
                 .literal(actual_profile_sha)
                 .take());
    }

    int substeps = profile.substeps;
    if (request.substeps.has_value()) {
        if (*request.substeps < 1 || *request.substeps > 1024) {
            return fail_now(
                TextBuilder().literal("--substeps must be in [1, 1024], got ").integer(*request.substeps).take());
        }
        substeps = *request.substeps;
    }
    if (!profile.allows_substeps(substeps)) {
        return fail_now(TextBuilder()
                            .literal("--substeps ")
                            .integer(substeps)
                            .literal(" is not allowed by the profile '")
                            .literal(profile.name)
                            .literal("' (allowed ")
                            .literal(profile.allowed_substeps_text())
                            .literal("): the substep count is the physical discretisation, so a value outside the "
                                     "profile would make the result incomparable with anything recorded")
                            .take());
    }

    const ResolvedPreroll preroll = request.preroll.value_or(ResolvedPreroll{profile.preroll, PrerollSource::Profile});
    profile.preroll = preroll.settings;
    const std::string preroll_source = preroll_source_name(preroll.source);
    //   The gravity this bake runs on: the one the profile file declares, or the one the request names, or -- when
    //   neither says anything -- the value edit data with nothing declared starts from.
    Vec3 gravity = profile_load.declares_gravity ? profile_load.gravity : kDefaultGravity;
    std::string gravity_source = profile_load.declares_gravity ? "profile" : "default";
    if (request.gravity.has_value()) {
        gravity = *request.gravity;
        gravity_source = "override";
    }
    const std::string substeps_source = request.substeps.has_value() ? "override" : "profile";

    //   The window is one window: the walk that carries every product runs from the seed to the farthest frame any
    //   written model's motion reaches, and every product keeps the same from..to.
    long long motion_end = 0;
    for (std::size_t at = 0; at < count; at++) {
        const MotionValue &motion = request.world[request.written_models[at]].motion;
        if (!motion.empty())
            motion_end = std::max(motion_end, static_cast<long long>(motion.max_frame()));
    }
    const long long seed = request.seed.value_or(0);
    const long long to = request.to.value_or(motion_end);
    const long long from = request.from.value_or(seed);
    if (seed < 0 || from < 0 || to < 0)
        return fail_now("the seed frame and the write window must not be negative");
    if (from < seed) {
        return fail_now(TextBuilder()
                            .literal("the write window (")
                            .integer(from)
                            .literal("..")
                            .integer(to)
                            .literal(") begins before the seed frame (")
                            .integer(seed)
                            .literal("): the world is built there and walked forward, so no earlier frame can be "
                                     "written")
                            .take());
    }
    if (to < from) {
        return fail_now(TextBuilder()
                            .literal("the write window ends (")
                            .integer(to)
                            .literal(") before it begins (")
                            .integer(from)
                            .literal(")")
                            .take());
    }
    const long long walk_count = to - seed + 1;
    const long long frame_count = to - from + 1;

    std::vector<BakeKeyPlan> plans(count);
    for (std::size_t at = 0; at < count; at++) {
        const std::size_t row = request.written_models[at];
        const ModelAsset &model = parsed[row];
        if (model.skeleton.bones.empty()) {
            return fail_now(TextBuilder()
                                .literal("bake: model '")
                                .literal(request.world[row].asset_path)
                                .literal("' has no bones, there is nothing to bake")
                                .take());
        }
        const int identity = request.world[row].model_identity;
        const BakeLog model_info = [&info, identity](std::string_view text) {
            info(TextBuilder().literal("model #").integer(identity).literal(": ").literal(text).take());
        };
        const BakeLog model_warn = [&warn, identity](std::string_view text) {
            warn(TextBuilder().literal("model #").integer(identity).literal(": ").literal(text).take());
        };
        plans[at].prepare(model, request.world[row].motion, seed, from, to, model_info, model_warn);
    }

    const auto write_keys_of_frame =
        [&plans](std::size_t kept, FrameIndex frame, const std::vector<LocalPose> &pose_of_frame,
                 const std::vector<BonePose> &published, const BindingChain &bindings, std::size_t model) {
            plans[kept].write_keys_of_frame(frame, pose_of_frame, published, bindings, model);
        };

    std::unique_ptr<PhysicsStepper> stepper;
    if (physics_on)
        stepper = make_bullet_physics_stepper(profile, gravity);
    PoseSet poses;
    const EvalOutput ground_truth = evaluate_range(table, written_at, poses, stepper.get(), profile, substeps, seed, to,
                                                   from, write_keys_of_frame, !ground_truth_path.empty(), true);
    if (!ground_truth.non_finite.empty()) {
        return fail_now(non_finite_eval_error(ground_truth, "the baked frames"));
    }

    const std::string gravity_text = io::vec3_text(gravity);
    info(TextBuilder()
             .literal("bake: evaluated frames ")
             .integer(seed)
             .literal("..")
             .integer(to)
             .literal(" (")
             .integer(walk_count)
             .literal(" frames), of which the write window ")
             .integer(from)
             .literal("..")
             .integer(to)
             .literal(" (")
             .integer(frame_count)
             .literal(" frames) is kept, x ")
             .integer(static_cast<long long>(table.size()))
             .literal(" model(s) of the world | physics ")
             .literal(physics_on ? "on"
                                 : "OFF: no stepper was supplied, so physics driven bones stay at their animated "
                                   "pose")
             .literal(" (profile '")
             .literal(profile.name)
             .literal("', ")
             .integer(substeps)
             .literal(" substep(s), ")
             .integer(ground_truth.physics_steps)
             .literal(" step(s), gravity ")
             .literal(gravity_text)
             .literal(")")
             .take());
    info(TextBuilder()
             .literal("bake: the world this batch was baked in carries ")
             .integer(ground_truth.world_models)
             .literal(" model(s) and ")
             .integer(ground_truth.world_rigid_bodies)
             .literal(" rigid bodies: every one of them collides with every other, and each product still carries "
                      "only the bones and shapes of the one model this call writes for it")
             .take());
    if (profile.preroll.is_on()) {
        info(TextBuilder()
                 .literal("bake: seed frame ")
                 .integer(seed)
                 .literal(" -- the physics world is seeded at the '")
                 .literal(preroll_seed_name(profile.preroll.seed))
                 .literal("' start, eases over ")
                 .integer(profile.preroll.blend_steps_in_effect())
                 .literal(" physics step(s) along the curve ")
                 .integer(static_cast<int>(profile.preroll.curve.x1))
                 .literal(",")
                 .integer(static_cast<int>(profile.preroll.curve.y1))
                 .literal(",")
                 .integer(static_cast<int>(profile.preroll.curve.x2))
                 .literal(",")
                 .integer(static_cast<int>(profile.preroll.curve.y2))
                 .literal(" to THIS frame's animated pose, holds ")
                 .integer(profile.preroll.hold_steps)
                 .literal(" step(s) (")
                 .literal(preroll.source == PrerollSource::Document ? "declared by this project's own physics segment"
                                                                    : "from the physics profile")
                 .literal("), and only then does this frame advance its own ")
                 .integer(substeps)
                 .literal(" substep(s) like every other visible frame: the pre-roll is part of the world seed and "
                          "never shows up in the frame numbers, so the delivered frame ")
                 .integer(seed)
                 .literal(" is still the first visible frame")
                 .take());
    } else {
        info(TextBuilder()
                 .literal("bake: seed frame ")
                 .integer(seed)
                 .literal(" -- the physics world is rebuilt here from THIS frame's animated pose with zero "
                          "velocities, and this frame then advances its substeps like every other visible frame: "
                          "every visible frame advances N substeps, so the delivered frame ")
                 .integer(seed)
                 .literal(" is the first one that already carries physics")
                 .take());
    }
    for (const std::string &line : ground_truth.stepper_warnings)
        result.log.push_back(line);
    for (const EvalWarning &warning : ground_truth.warnings) {
        warn(TextBuilder().literal(warning.code).literal(": ").literal(warning.message).take());
    }

    if (physics_on) {
        const auto family_text = [](const char *family_label, const JointBoxFamily &family, bool angular) {
            const char *axis_name = family.worst_axis == 0 ? "x" : (family.worst_axis == 1 ? "y" : "z");
            TextBuilder out;
            out.literal(family_label).literal(" ");
            if (family.violating == 0) {
                out.integer(family.judged).literal("/").integer(family.judged).literal(" in range");
                return out.take();
            }
            out.integer(family.violating)
                .literal("/")
                .integer(family.judged)
                .literal(" out of range (worst joint '")
                .literal(family.worst_joint)
                .literal("' axis ")
                .literal(axis_name)
                .literal(" by ");
            if (angular) {
                append_fixed(out, family.worst_excess * 180.0 / 3.14159265358979323846, 3);
                out.literal(" degrees)");
            } else {
                append_fixed(out, family.worst_excess, 6);
                out.literal(" MMD units)");
            }
            return out.take();
        };
        TextBuilder feasibility_worst;
        const auto snapshot_report = [&](const char *label, const PhysicsFeasibilitySnapshot &snapshot) {
            info(TextBuilder()
                     .literal("bake: start pose feasibility (zero tolerance, the boxes come from the asset), ")
                     .literal(label)
                     .literal(" frame ")
                     .integer(snapshot.frame)
                     .literal(": ")
                     .literal(family_text("translation", snapshot.boxes.translation, false))
                     .literal(" | ")
                     .literal(family_text("angular", snapshot.boxes.angular, true))
                     .take());
            if (snapshot.boxes.translation.violating > 0 || snapshot.boxes.angular.violating > 0) {
                if (!feasibility_worst.value().empty())
                    feasibility_worst.literal(" | ");
                feasibility_worst.literal(label)
                    .literal(": ")
                    .literal(family_text("translation", snapshot.boxes.translation, false))
                    .literal(", ")
                    .literal(family_text("angular", snapshot.boxes.angular, true));
            }
        };
        if (ground_truth.preroll_end.recorded) {
            snapshot_report("pre-roll end frame", ground_truth.preroll_end);
        }
        if (ground_truth.start_frame.recorded) {
            snapshot_report("visible start frame", ground_truth.start_frame);
        }
        if (!feasibility_worst.value().empty()) {
            warn(TextBuilder()
                     .literal("bake.start_pose_infeasible: at least one joint is outside its own limit box at zero "
                              "tolerance -- ")
                     .literal(feasibility_worst.value())
                     .literal(". A WARNING, never a failure: an infeasible start pose is the motion's or the "
                              "model's business, and the pre-roll is never extended automatically. The two box "
                              "families are judged separately on purpose: the translation box covers the joints "
                              "whose two bodies follow bones, the angular box covers the joints that contain a "
                              "physics-and-bone-position-aligned body, and the angular reading would report a "
                              "flood of false positives for the first family.")
                     .take());
        }
    }

    std::error_code ec;
    std::filesystem::create_directories(from_utf8(output_dir), ec);
    if (ec)
        return fail_now(TextBuilder()
                            .literal("cannot create output directory '")
                            .literal(output_dir)
                            .literal("': ")
                            .literal(ec.message())
                            .take());

    std::vector<std::string> vmd_names(count);
    std::vector<std::string> vmd_paths(count);
    std::vector<std::string> manifest_names(count);
    for (std::size_t at = 0; at < count; at++) {
        const std::string &named = request.product_names[at];
        vmd_names[at] = named.empty() ? TextBuilder()
                                            .literal(file_stem(request.world[request.written_models[at]].asset_path))
                                            .literal("_baked.vmd")
                                            .take()
                                      : named;
        vmd_paths[at] = join_path(output_dir, vmd_names[at]);
        //   The manifest travels under the product's own name, so two products in one directory never share one, and a
        //   reader who finds a VMD finds what it was baked from beside it.
        manifest_names[at] =
            join_path(output_dir, TextBuilder().literal(file_stem(vmd_names[at])).literal(".manifest.json").take());
        for (std::size_t other = 0; other < at; other++) {
            if (manifest_names[other] != manifest_names[at])
                continue;
            return fail_now(TextBuilder()
                                .literal("bake: the written models ")
                                .integer(static_cast<long long>(other))
                                .literal(" and ")
                                .integer(static_cast<long long>(at))
                                .literal(" would land on the same product name '")
                                .literal(vmd_names[at])
                                .literal("' in '")
                                .literal(output_dir)
                                .literal("': the file and the manifest that travels with it are named from it, so one "
                                         "product would overwrite the other")
                                .take());
        }
    }

    const auto build_file = [&](std::size_t at) {
        const std::size_t row = request.written_models[at];
        const ModelAsset &model = parsed[row];
        const MotionValue &motion = request.world[row].motion;
        io::VmdFile file;
        file.version = 2;
        file.model_name = model.name.empty() ? file_stem(request.world[row].asset_path) : model.name;
        const std::vector<std::vector<BakedKey>> &tracks = plans[at].keys();
        for (std::size_t b = 0; b < tracks.size() && b < model.skeleton.bones.size(); b++) {
            if (!a_bone_track_is_written(model, b, include_physics))
                continue;
            for (const BakedKey &key : tracks[b]) {
                io::VmdBoneKey out;
                fill_bone_key(out, model.skeleton.bones[b].name, key);
                file.bone_keys.push_back(out);
            }
        }
        motion.morph_tracks().for_each([&file, from, to](const MorphTrackValue &track) {
            if (a_key_lies_outside_window(track.keyframes, from, to)) {
                for (long long frame = from; frame <= to; frame++) {
                    io::VmdMorphKey out;
                    out.morph_name = track.morph_name;
                    out.frame = static_cast<std::uint32_t>(frame);
                    out.weight = morph_weight_at(track, static_cast<FrameIndex>(frame));
                    file.morph_keys.push_back(out);
                }
                return;
            }
            track.keyframes.for_each([&file, &track](const MorphKeyframe &key) {
                io::VmdMorphKey out;
                out.morph_name = track.morph_name;
                out.frame = static_cast<std::uint32_t>(key.frame);
                out.weight = key.weight;
                file.morph_keys.push_back(out);
            });
        });
        const std::vector<std::string> &ik_names = plans[at].ik_bone_names();
        if (!ik_names.empty()) {
            io::VmdIkKey ik;
            ik.frame = static_cast<std::uint32_t>(from);
            ik.visible = true;
            for (const std::string &name : ik_names) {
                io::VmdIkEnable entry;
                entry.bone_name = name;
                entry.enabled = false;
                ik.ik_enables.push_back(entry);
            }
            file.ik_keys.push_back(ik);
        }
        return file;
    };

    std::vector<std::string> staging_paths;
    const auto drop_stagings = [&staging_paths]() {
        for (const std::string &path : staging_paths)
            remove_staging_file(path);
    };

    std::vector<BakedProduct> products(count);
    for (std::size_t at = 0; at < count; at++) {
        report_operator_stage("finalize", static_cast<long long>(at) + 1, static_cast<long long>(count));
        products[at].vmd_path = vmd_paths[at];
        staging_paths.push_back(
            TextBuilder().literal(vmd_paths[at]).literal(".").literal(unique_suffix("staging")).take());
        std::vector<std::uint8_t> final_bytes;
        std::string write_error;
        std::vector<std::string> write_warnings;
        if (!io::write_vmd_bytes(build_file(at), final_bytes, &write_error, &write_warnings)) {
            drop_stagings();
            return fail_now(TextBuilder()
                                .literal("cannot encode the baked VMD for '")
                                .literal(vmd_paths[at])
                                .literal("': ")
                                .literal(write_error)
                                .take());
        }
        for (const std::string &text : write_warnings)
            warn(TextBuilder().literal("vmd: ").literal(text).take());
        if (!write_staging_file(staging_paths[at], final_bytes.data(), final_bytes.size(), &write_error)) {
            drop_stagings();
            return fail_now(TextBuilder()
                                .literal("cannot write '")
                                .literal(vmd_paths[at])
                                .literal("': ")
                                .literal(write_error)
                                .take());
        }
        products[at].vmd_sha256 = sha256_of_bytes(final_bytes);
        products[at].vmd_bytes = static_cast<long long>(final_bytes.size());
    }

    for (std::size_t at = 0; at < count; at++) {
        report_operator_stage("install", static_cast<long long>(at) + 1, static_cast<long long>(count));
        std::error_code install_error;
        std::filesystem::rename(from_utf8(staging_paths[at]), from_utf8(vmd_paths[at]), install_error);
        if (install_error) {
            drop_stagings();
            return fail_now(TextBuilder()
                                .literal("cannot install the baked VMD as '")
                                .literal(vmd_paths[at])
                                .literal("': renaming '")
                                .literal(staging_paths[at])
                                .literal("' failed: ")
                                .literal(system_error_text(install_error))
                                .take());
        }
        report_export_commit(vmd_paths[at], products[at].vmd_bytes, products[at].vmd_sha256, export_report_events());
        const std::size_t row = request.written_models[at];
        std::size_t bone_keys = 0;
        const std::vector<std::vector<BakedKey>> &tracks = plans[at].keys();
        for (std::size_t b = 0; b < tracks.size(); b++) {
            if (a_bone_track_is_written(parsed[row], b, include_physics))
                bone_keys += tracks[b].size();
        }
        info(TextBuilder()
                 .literal("bake: wrote ")
                 .literal(vmd_paths[at])
                 .literal(" (")
                 .integer(products[at].vmd_bytes)
                 .literal(" bytes, sha256 ")
                 .literal(products[at].vmd_sha256)
                 .literal("): ")
                 .integer(static_cast<long long>(bone_keys))
                 .literal(" bone keys, ")
                 .integer(static_cast<long long>(request.world[row].motion.morph_keyframe_count()))
                 .literal(" morph keys, ")
                 .integer(plans[at].ik_bone_names().empty() ? 0 : 1)
                 .literal(" IK-off key(s) covering ")
                 .integer(static_cast<long long>(plans[at].ik_bone_names().size()))
                 .literal(" IK bone(s)")
                 .take());
    }

    if (!ground_truth_path.empty()) {
        const ModelAsset &model = parsed[request.written_models.front()];
        if (ground_truth.worlds.empty() || ground_truth.worlds.front().empty()) {
            return fail_now("internal error: --ground-truth was requested but no world matrices were captured");
        }
        const std::vector<std::vector<Mat4>> &worlds = ground_truth.worlds.front();
        TextBuilder text;
        for (long long frame = seed; frame <= to; frame++) {
            const std::size_t at = static_cast<std::size_t>(frame - seed);
            for (std::size_t i = 0; i < model.skeleton.bones.size() && at < worlds.size(); i++) {
                text.literal("{\"frame\":");
                text.integer(frame);
                text.literal(",\"bone\":");
                text.text(model.skeleton.bones[i].name);
                text.literal(",\"idx\":");
                text.integer(static_cast<long long>(i));
                text.literal(",\"m\":");
                append_matrix(text, worlds[at][i]);
                text.literal("}\n");
            }
        }
        const std::string truth_staging_path =
            TextBuilder().literal(ground_truth_path).literal(".").literal(unique_suffix("staging")).take();
        std::string truth_error;
        if (!write_staging_file(truth_staging_path, text.value().data(), text.value().size(), &truth_error)) {
            remove_staging_file(truth_staging_path);
            drop_stagings();
            return fail_now(truth_error);
        }
        std::error_code truth_install_error;
        std::filesystem::rename(from_utf8(truth_staging_path), from_utf8(ground_truth_path), truth_install_error);
        if (truth_install_error) {
            remove_staging_file(truth_staging_path);
            drop_stagings();
            return fail_now(TextBuilder()
                                .literal("cannot install the ground truth as '")
                                .literal(ground_truth_path)
                                .literal("': renaming '")
                                .literal(truth_staging_path)
                                .literal("' failed: ")
                                .literal(system_error_text(truth_install_error))
                                .take());
        }
        info(TextBuilder()
                 .literal("bake: wrote the ground truth to ")
                 .literal(ground_truth_path)
                 .literal(" (")
                 .integer(static_cast<long long>(text.value().size()))
                 .literal(" bytes)")
                 .take());
    }

    for (std::size_t at = 0; at < count; at++) {
        const std::size_t row = request.written_models[at];
        const std::string &model_path = request.world[row].asset_path;
        const MotionValue &motion = request.world[row].motion;
        Manifest manifest;
        manifest.tool.name = kToolName;
        manifest.tool.version = MMDM_VERSION;
        manifest.tool.build_kind = build_kind_text();
        manifest.bullet.version = "2.76";
        manifest.bullet.bt_bullet_version = BT_BULLET_VERSION;
        manifest.timeline.fps = static_cast<double>(kTimelineFPS);
        manifest.timeline.start = from;
        manifest.timeline.end = to;
        manifest.timeline.frames = frame_count;
        manifest.physics.profile_name = profile.name;
        manifest.physics.substeps = substeps;
        manifest.physics.gravity[0] = static_cast<double>(gravity.x);
        manifest.physics.gravity[1] = static_cast<double>(gravity.y);
        manifest.physics.gravity[2] = static_cast<double>(gravity.z);
        manifest.physics.has_start_frame = true;
        manifest.physics.start_frame = seed;

        std::string hash_error;
        std::string profile_sha = profile_source_sha256(profile, &hash_error);
        if (profile_sha.empty()) {
            drop_stagings();
            return fail_now(
                TextBuilder()
                    .literal("cannot hash the physics profile '")
                    .literal(profile.source_path.empty() ? std::string("(built-in default)") : profile.source_path)
                    .literal("': ")
                    .literal(hash_error)
                    .take());
        }
        if (profile.origin == PhysicsProfile::Origin::BuiltinDefault) {
            warn("bake.profile_sha256_from_builtin: the physics profile is the built-in default, so "
                 "manifest.physics.profile_sha256 is the sha256 of its canonical text (no file bytes exist); it "
                 "changes only when the compiled-in values change");
        }
        manifest.physics.profile_sha256 = profile_sha;

        manifest.physics_inputs.recorded = true;
        manifest.physics_inputs.profile_name = profile.name;
        manifest.physics_inputs.profile_sha256 = profile_sha;
        manifest.physics_inputs.profile_origin = profile.origin_name();
        manifest.physics_inputs.profile_source =
            profile.origin == PhysicsProfile::Origin::BuiltinDefault ? "builtin" : "file";
        manifest.physics_inputs.substeps = substeps;
        manifest.physics_inputs.substeps_source = substeps_source;
        manifest.physics_inputs.gravity[0] = static_cast<double>(gravity.x);
        manifest.physics_inputs.gravity[1] = static_cast<double>(gravity.y);
        manifest.physics_inputs.gravity[2] = static_cast<double>(gravity.z);
        manifest.physics_inputs.gravity_source = gravity_source;
        manifest.physics_inputs.start_frame = seed;
        manifest.physics_inputs.start_frame_source = "session_start_frame";
        manifest.physics_inputs.preroll_seed = preroll_seed_name(profile.preroll.seed);
        manifest.physics_inputs.preroll_blend_steps = profile.preroll.blend_steps_in_effect();
        manifest.physics_inputs.preroll_hold_steps = profile.preroll.hold_steps;
        manifest.physics_inputs.preroll_curve_x1 = static_cast<int>(profile.preroll.curve.x1);
        manifest.physics_inputs.preroll_curve_y1 = static_cast<int>(profile.preroll.curve.y1);
        manifest.physics_inputs.preroll_curve_x2 = static_cast<int>(profile.preroll.curve.x2);
        manifest.physics_inputs.preroll_curve_y2 = static_cast<int>(profile.preroll.curve.y2);
        manifest.physics_inputs.preroll_source = preroll_source;

        //   The models the world was made of, in the order the world read them: the four inputs the world is keyed by
        //   are already the cells above, and this section adds only the rows that say who was in it.
        manifest.world.recorded = true;
        for (const EvaluationModelSource &each : table) {
            ManifestWorldModel one;
            one.model = each.model_identity;
            one.name = each.asset->name;
            one.master_bone = master_bone_name_of(each.asset->skeleton);
            one.bones = static_cast<long long>(each.asset->skeleton.bones.size());
            one.rigid_bodies = static_cast<long long>(each.asset->rigid_bodies.size());
            one.joints = static_cast<long long>(each.asset->joints.size());
            manifest.world.models.push_back(one);
        }

        //   The bindings this product's keys were folded from, named the way the world's own rows name them: the folded
        //   target is a row of the table and a bone of it, and the manifest says who that is. A product no binding reached
        //   records nothing, so the two manifests differ by this section.
        if (const std::vector<FoldedBinding> &folded = plans[at].folded_bindings(); !folded.empty()) {
            manifest.folds.recorded = true;
            for (const FoldedBinding &binding : folded) {
                ManifestFoldedTarget one;
                one.model = table[binding.target_model].model_identity;
                one.bone = table[binding.target_model].asset->skeleton.bones[binding.target_bone].name;
                manifest.folds.targets.push_back(std::move(one));
            }
        }

        manifest.settling.recorded = physics_on;
        manifest.settling.blend_steps = ground_truth.settling.blend_steps;
        manifest.settling.hold_steps = ground_truth.settling.hold_steps;
        manifest.settling.steps = ground_truth.settling.steps;
        manifest.settling.dynamic_bodies = ground_truth.settling.dynamic_bodies;
        manifest.settling.max_linear_velocity = static_cast<double>(ground_truth.settling.max_linear_velocity);
        manifest.settling.max_angular_velocity = static_cast<double>(ground_truth.settling.max_angular_velocity);
        manifest.settling.max_step_displacement = static_cast<double>(ground_truth.settling.max_step_displacement);
        manifest.feasibility.recorded =
            physics_on && ground_truth.preroll_end.recorded && ground_truth.start_frame.recorded;
        if (manifest.feasibility.recorded) {
            manifest.feasibility.preroll_end = to_manifest_snapshot(ground_truth.preroll_end);
            manifest.feasibility.start_frame = to_manifest_snapshot(ground_truth.start_frame);
        }

        //   The one input of a product is a file: its own model. The action is a value the session hands over, so it has
        //   no path to record, and the manifest names it by the identity of the bytes it was sampled from.
        ManifestEntry entry;
        if (!make_entry("model", model_path, &entry, &error)) {
            drop_stagings();
            return fail_now(TextBuilder().literal("manifest: ").literal(error).take());
        }
        manifest.inputs.push_back(entry);
        entry.role = "baked_motion";
        entry.sha256 = products[at].vmd_sha256;
        entry.bytes = products[at].vmd_bytes;
        entry.path = vmd_names[at];
        manifest.outputs.push_back(entry);

        ManifestOperator bake_op;
        bake_op.name = "bake";
        bake_op.params["model"] = forward_slashes(model_path);
        if (!motion.empty())
            bake_op.params["motion_identity"] = motion.identity().hex();
        bake_op.params["profile"] = profile.name;
        bake_op.params["profile_origin"] = profile.origin_name();
        bake_op.params["substeps"] = json::integer(substeps);
        bake_op.params["seed"] = json::integer(seed);
        bake_op.params["from"] = json::integer(from);
        bake_op.params["to"] = json::integer(to);
        bake_op.params["physics"] = physics_on ? "on" : "off";
        manifest.operators.push_back(bake_op);

        products[at].manifest_path = manifest_names[at];
        std::string manifest_error;
        if (!write_manifest(products[at].manifest_path, manifest, stamp, &manifest_error)) {
            drop_stagings();
            return fail_now(TextBuilder()
                                .literal("cannot write '")
                                .literal(products[at].manifest_path)
                                .literal("': ")
                                .literal(manifest_error)
                                .take());
        }
        info(TextBuilder().literal("bake: wrote ").literal(products[at].manifest_path).take());
    }

    result.world_models = ground_truth.world_models;
    result.world_rigid_bodies = ground_truth.world_rigid_bodies;
    result.products = std::move(products);
    result.log.push_back(log_line(LogLevel::Ok, TextBuilder()
                                                    .literal("bake (")
                                                    .integer(static_cast<long long>(count))
                                                    .literal(" model(s) of the world, ")
                                                    .integer(static_cast<long long>(count))
                                                    .literal(" product(s), write window ")
                                                    .integer(from)
                                                    .literal("..")
                                                    .integer(to)
                                                    .literal(" from a seed at frame ")
                                                    .integer(seed)
                                                    .literal(", profile '")
                                                    .literal(profile.name)
                                                    .literal("', ")
                                                    .integer(substeps)
                                                    .literal(" substep(s), physics ")
                                                    .literal(physics_on ? "on" : "off")
                                                    .literal(")")
                                                    .value()));
    result.ok = true;
    return result;
}

}
