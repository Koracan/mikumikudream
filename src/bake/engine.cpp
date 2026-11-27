#include "bake/engine.h"

#include "bake/bake_keys.h"
#include "core/evaluation_model_sources.h"
#include "core/path_text.h"
#include "core/file_ops.h"
#include "core/log_line.h"
#include "core/project_value.h"
#include "core/switch.h"
#include "core/value_doors.h"
#include "eval/append_source.h"
#include "eval/ik_chains.h"
#include "eval/internal_ik.h"
#include "eval/key_space.h"
#include "core/math.h"
#include "eval/motion_sampler.h"
#include "eval/skeleton_evaluator.h"
#include "eval/vmd_draft.h"
#include "eval/world_walk.h"
#include "core/json_writer.h"
#include "io/pmx_reader.h"
#include "io/text_encoding.h"
#include "io/text_spelling.h"
#include "io/vmd_file.h"
#include "mmdm_version.h"
#include "core/progress.h"
#include "physics/physics_profile_load.h"
#include "physics/physics_stepper_factory.h"
#include "report/manifest.h"
#include "report/digest.h"

#include <LinearMath/btScalar.h>

#include <algorithm>
#include <charconv>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <functional>
#include <iostream>
#include <memory>
#include <numeric>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

#ifndef MMDM_BUILD_KIND
#define MMDM_BUILD_KIND ""
#endif

namespace mmdm {
namespace {

BakedProduct fail(const std::string &message) {
    BakedProduct result;
    result.ok = false;
    result.problem = message;
    const std::string line = log_line(LogLevel::Fail, message);
    result.log.push_back(line);
    std::cerr << line << std::endl;
    return result;
}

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

struct LocalPose {
    Vec3 translate;
    Quat rotate;
    Vec3 base_translate;
    Quat base_rotate;
    Vec3 append_translate;
    Quat append_rotate;
};

struct WrittenAppend {
    Vec3 translate;
    Quat rotate;
};

struct EvalOutput {
    std::vector<std::vector<LocalPose>> poses;
    std::vector<std::vector<Mat4>> worlds;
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
//   moved (their animated cells are not where the half left it).
using KeptFrame = std::function<void(FrameIndex, const std::vector<LocalPose> &, const std::vector<BonePose> &)>;

//   Everything one bake pass reads, named one by one: the world table it walks (one row per model of the scene), the
//   row of it whose keys the product carries, and the pose table the pass fills. The two per-call tables the evaluator
//   and the stepper read come out of the table, so the pass walks the same world the export preview walks.
EvalOutput evaluate_range(const WorldTable &table, std::size_t written, PoseSet &poses, PhysicsStepper *stepper,
                          const PhysicsProfile &profile, int substeps, long long seed, long long to,
                          long long keep_from, const KeptFrame &keep_frame, bool want_worlds,
                          bool report_progress = false) {
    EvalOutput out;
    const ModelAsset &asset = *table[written].asset;
    const MotionValue &motion = *table[written].motion;
    const DeformSkeleton &skeleton = asset.skeleton;
    const std::size_t bone_count = skeleton.bones.size();
    const long long walk_count = to - seed + 1;
    out.poses.assign(static_cast<std::size_t>(walk_count), std::vector<LocalPose>(bone_count));
    if (want_worlds)
        out.worlds.assign(static_cast<std::size_t>(walk_count), std::vector<Mat4>(bone_count));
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
    //   The row the frame just walked published, kept for the keep callback that runs right after it on that same frame:
    //   the publish of the next frame is what overwrites it, and that one is a frame later.
    const std::vector<BonePose> *published = nullptr;
    walk.frame_is_walked = [&](FrameIndex frame, bool, const std::vector<WorldWrittenRow> &rows) {
        if (report_progress) {
            report_operator_progress(static_cast<long long>(frame) - seed + 1, walk_count);
        }
        //   The rows a frame's write-back wrote are the world's answer for that frame: the pose this pass reads is the
        //   settled one, the way a reader of the picture reads it. A frame the world advanced no step on wrote nothing
        //   back, and its pose stays the animation one.
        const std::vector<ModelEvaluation> &settled =
            rows.empty() ? evaluator.results() : frame_pose_handed_out(world, frame);
        if (written >= settled.size())
            return;
        const std::vector<BonePose> &bones = settled[written].bones;
        published = &bones;
        const std::size_t at = static_cast<std::size_t>(static_cast<long long>(frame) - seed);
        std::vector<LocalPose> &row = out.poses[at];
        for (std::size_t i = 0; i < bone_count && i < bones.size(); i++) {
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
                out.worlds[at][i] = bone.world;
        }
    };
    static const std::vector<BonePose> kNoPublishedPose;
    walk.keep_frame = [&out, &keep_frame, &published, seed](FrameIndex frame) {
        const std::size_t at = static_cast<std::size_t>(static_cast<long long>(frame) - seed);
        keep_frame(frame, out.poses[at], published != nullptr ? *published : kNoPublishedPose);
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

struct DenseReasons {
    bool physics_driver = false;
    bool physics_child = false;
    bool ik_link = false;
    bool after_physics = false;
    bool append = false;
    //   A bone one of this model's controller-driven chains moves: the chain's links, the twist bones between them, and
    //   the end bone when the goal's own value turns it. The plan says which bones those are, and the half solves the
    //   chain on the pose this frame shows, so the bone has an answer for every frame that its own source keys cannot
    //   carry.
    bool controller_chain = false;
    //   A bone that would otherwise keep its own keys, except that a source key lies outside the write window: the
    //   window would then cut the curve that key bends, so this bone's frames are sampled instead.
    bool source_outside_window = false;
    bool any() const {
        return physics_driver || physics_child || ik_link || after_physics || append || controller_chain ||
               source_outside_window;
    }
};

//   Whether a track carries a key the write window does not hold. One track's records stand in frame order, so its
//   first and its last are the only two that can lie outside.
template <class T> bool a_key_lies_outside_window(const PersistentKeyMap<T> &keys, long long from, long long to) {
    const std::optional<FrameIndex> first = keys.first_frame();
    const std::optional<FrameIndex> last = keys.last_frame();
    if (!first.has_value() || !last.has_value())
        return false;
    return static_cast<long long>(*first) < from || static_cast<long long>(*last) > to;
}

}

BakedProduct bake_model(const BakeRequest &request) {
    BakedProduct result;
    auto info = [&result](std::string_view text) { result.log.push_back(log_line(LogLevel::Info, text)); };
    auto warn = [&result](std::string_view text) { result.log.push_back(log_line(LogLevel::Warn, text)); };

    if (request.world.empty())
        return fail("bake: the request carries no world - a bake writes one model of a scene, so it needs the slice "
                    "that scene composes");
    if (request.written_model >= request.world.size())
        return fail(TextBuilder()
                        .literal("bake: the request writes row ")
                        .integer(static_cast<long long>(request.written_model))
                        .literal(" of a slice that carries ")
                        .integer(static_cast<long long>(request.world.size()))
                        .literal(" model(s)")
                        .take());
    const std::string output_dir = request.output_dir;
    if (output_dir.empty())
        return fail("bake requires --output-dir <dir> (or --output <dir>)");

    const bool physics_on = request.physics == Switch::On;
    const bool stamp = request.stamp;
    const std::string ground_truth_path = request.ground_truth;
    std::string error;

    //   The slice, parsed on this thread: one row per model of the scene, in model order. A row whose file cannot be
    //   read is left out of the world, which is what a world does with a model it holds no asset for; it is left out
    //   instead of carried as a row with no asset because every reader of the physics table walks every row. The row
    //   this bake writes must be readable, or there is no product.
    std::vector<ModelAsset> parsed(request.world.size());
    std::vector<char> read(request.world.size(), 0);
    std::vector<std::size_t> unreadable;
    {
        LoadStats load_stats;
        for (std::size_t row = 0; row < request.world.size(); row++) {
            const std::string &path = request.world[row].asset_path;
            const bool written = row == request.written_model;
            if (path.empty()) {
                if (written)
                    return fail("bake: the row this bake writes records no model file, so its bones, bodies and "
                                "joints cannot be read");
                unreadable.push_back(row);
                continue;
            }
            if (load_model_file(path, parsed[row], error, written ? &load_stats : nullptr)) {
                read[row] = 1;
                continue;
            }
            if (written) {
                return fail(
                    TextBuilder().literal("cannot read model '").literal(path).literal("': ").literal(error).take());
            }
            unreadable.push_back(row);
        }
    }
    WorldTable table;
    table.reserve(request.world.size() - unreadable.size());
    std::size_t written_at = 0;
    for (std::size_t row = 0; row < request.world.size(); row++) {
        if (read[row] == 0)
            continue;
        if (row == request.written_model)
            written_at = table.size();
        table.push_back(
            EvaluationModelSource{&parsed[row], &request.world[row].motion, request.world[row].model_identity});
    }
    const ModelAsset &model = parsed[request.written_model];
    const std::string &model_path = request.world[request.written_model].asset_path;
    const MotionValue &motion = request.world[request.written_model].motion;
    const bool has_motion = !motion.empty();
    const std::size_t source_bone_keys = motion.bone_keyframe_count();
    if (!unreadable.empty()) {
        TextBuilder why;
        why.literal("bake.world_rows_dropped: ")
            .integer(static_cast<long long>(unreadable.size()))
            .literal(" of ")
            .integer(static_cast<long long>(request.world.size()))
            .literal(" model(s) of this scene cannot be read, so they are not in the world this product was baked in "
                     "(their bones, bodies and joints collide with nothing):");
        for (std::size_t row : unreadable) {
            why.literal(" row ")
                .integer(static_cast<long long>(row))
                .literal(" (model #")
                .integer(request.world[row].model_identity)
                .literal(")");
        }
        why.literal(" -- the product still carries the one model this call writes, whose own file was read");
        warn(why.take());
    }

    info(TextBuilder()
             .literal("bake: model '")
             .literal(model.name)
             .literal("' (")
             .integer(static_cast<long long>(model.skeleton.bones.size()))
             .literal(" bones, ")
             .integer(static_cast<long long>(model.rigid_bodies.size()))
             .literal(" rigid bodies, ")
             .integer(static_cast<long long>(model.joints.size()))
             .literal(" joints)")
             .literal(has_motion ? "" : " and no motion (rest pose)")
             .literal(", motion ")
             .literal(has_motion ? motion.identity().hex() : std::string("(none)"))
             .literal(" (")
             .integer(static_cast<long long>(source_bone_keys))
             .literal(" bone keys, ")
             .integer(static_cast<long long>(motion.morph_keyframe_count()))
             .literal(" morph keys)")
             .take());
    for (const LoadWarning &warning : model.warnings) {
        warn(TextBuilder().literal(warning.code).literal(": ").literal(warning.message).take());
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
        for (const std::string &line : profile_load.errors)
            result.log.push_back(log_line(LogLevel::Fail, line));
        for (const std::string &line : profile_load.errors)
            std::cerr << "[FAIL] " << line << std::endl;
        TextBuilder problem;
        problem.literal(result.problem);
        for (const std::string &line : profile_load.errors) {
            if (!problem.value().empty())
                problem.literal("; ");
            problem.literal(line);
        }
        result.problem = problem.take();
        result.ok = false;
        return result;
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
            return fail(
                TextBuilder()
                    .literal("cannot hash the physics profile this run resolved (")
                    .literal(profile.source_path.empty() ? std::string("built-in default") : profile.source_path)
                    .literal("): ")
                    .literal(digest_error)
                    .take());
        }
        if (actual_profile_sha != expected_profile_sha) {
            return fail(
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
            return fail(
                TextBuilder().literal("--substeps must be in [1, 1024], got ").integer(*request.substeps).take());
        }
        substeps = *request.substeps;
    }
    if (!profile.allows_substeps(substeps)) {
        return fail(TextBuilder()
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

    std::string preroll_source = "profile";
    if (request.preroll.has_value()) {
        profile.preroll.blend_steps = request.preroll->blend_steps;
        profile.preroll.hold_steps = request.preroll->hold_steps;
        preroll_source = "override";
    }
    //   The gravity this bake runs on: the one the profile file declares, or the one the request names, or -- when
    //   neither says anything -- the value a document that says nothing starts from.
    Vec3 gravity = profile_load.declares_gravity ? profile_load.gravity : kDefaultGravity;
    std::string gravity_source = profile_load.declares_gravity ? "profile" : "default";
    if (request.gravity.has_value()) {
        gravity = *request.gravity;
        gravity_source = "override";
    }
    const std::string substeps_source = request.substeps.has_value() ? "override" : "profile";

    const long long seed = request.seed.value_or(0);
    const long long to = request.to.value_or(has_motion ? static_cast<long long>(motion.max_frame()) : 0);
    const long long from = request.from.value_or(seed);
    if (seed < 0 || from < 0 || to < 0)
        return fail("the seed frame and the write window must not be negative");
    if (from < seed) {
        return fail(TextBuilder()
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
        return fail(TextBuilder()
                        .literal("the write window ends (")
                        .integer(to)
                        .literal(") before it begins (")
                        .integer(from)
                        .literal(")")
                        .take());
    }
    const long long walk_count = to - seed + 1;
    const long long frame_count = to - from + 1;
    const std::size_t bone_count = model.skeleton.bones.size();
    if (bone_count == 0)
        return fail(TextBuilder()
                        .literal("bake: model '")
                        .literal(model_path)
                        .literal("' has no bones, there is nothing to bake")
                        .take());

    const DeformSkeleton &skeleton = model.skeleton;

    std::vector<Vec3> rest_offset(bone_count);
    for (std::size_t i = 0; i < bone_count; i++) {
        const BoneIndex parent = skeleton.bones[i].parent;
        const bool has_parent =
            parent >= 0 && static_cast<std::size_t>(parent) < bone_count && parent != static_cast<BoneIndex>(i);
        const Vec3 parent_origin = has_parent ? skeleton.bones[static_cast<std::size_t>(parent)].origin : Vec3{};
        rest_offset[i] = skeleton.bones[i].origin - parent_origin;
    }

    std::vector<DenseReasons> dense(bone_count);
    std::vector<char> host_physics_mode1(bone_count, 0);
    for (const RigidBody &body : model.rigid_bodies) {
        if (body.bone < 0 || static_cast<std::size_t>(body.bone) >= bone_count)
            continue;
        const std::size_t at = static_cast<std::size_t>(body.bone);
        if (body.mode == RigidBodyMode::Physics) {
            host_physics_mode1[at] = 1;
            dense[at].physics_driver = true;
        } else if (body.mode == RigidBodyMode::PhysicsAndBone) {
            dense[at].physics_driver = true;
        }
    }
    for (std::size_t i = 0; i < bone_count; i++) {
        const BoneIndex parent = skeleton.bones[i].parent;
        if (parent >= 0 && static_cast<std::size_t>(parent) < bone_count &&
            host_physics_mode1[static_cast<std::size_t>(parent)] != 0) {
            dense[i].physics_child = true;
        }
    }
    std::vector<std::string> ik_bone_names;
    for (std::size_t i = 0; i < bone_count; i++) {
        const Bone &bone = skeleton.bones[i];
        if (bone.deform_after_physics)
            dense[i].after_physics = true;
        const BoneAppend &append = bone.append;
        if (append.parent >= 0 && static_cast<std::size_t>(append.parent) < bone_count && !append.external &&
            (append.translation || append.orientation) && append.ratio != 0.0f) {
            dense[i].append = true;
        }
        if (!bone.ik.enabled)
            continue;
        ik_bone_names.push_back(bone.name);
        for (const IkJointLimit &limit : bone.ik.joint_limits) {
            if (limit.bone >= 0 && static_cast<std::size_t>(limit.bone) < bone_count) {
                dense[static_cast<std::size_t>(limit.bone)].ik_link = true;
            }
        }
    }
    //   The chains a controller drives, bone by bone, from the one plan the evaluator solves the same chains from: a
    //   chain whose goal carries no value on any frame drives nothing, so it adds no bone here -- which is what keeps a
    //   motion without a controller key baking to the bytes it baked to before the controller half existed.
    std::size_t controller_chains = 0;
    {
        IkChainPlan chain_plan;
        std::string chain_plan_problem;
        if (ik_plan_chains(skeleton, chain_plan, chain_plan_problem)) {
            const auto mark = [&dense](BoneIndex bone) {
                if (bone >= 0 && static_cast<std::size_t>(bone) < dense.size())
                    dense[static_cast<std::size_t>(bone)].controller_chain = true;
            };
            for (const GeneratedArmChain &arm : chain_plan.generated.chains) {
                if (!arm.usable)
                    continue;
                const ControllerTrackValue *track = find_controller_track(motion, arm.goal_controller);
                if (track == nullptr || !track->keyframes.last_frame().has_value())
                    continue;
                controller_chains++;
                mark(arm.arm);
                mark(arm.elbow);
                for (const std::string &twist : arm.twist_names)
                    mark(skeleton.find(twist));
                //   The end bone's own local is the only cell a goal's rotation moves, and an identity one moves nothing:
                //   the same judgement the solve makes, asked once of every key the track carries.
                bool turns_the_end = false;
                track->keyframes.for_each([&turns_the_end](const BoneKeyframe &keyframe) {
                    const Quat own = quat_normalize(
                        Quat{keyframe.rotation.x, keyframe.rotation.y, keyframe.rotation.z, keyframe.rotation.w});
                    if (ik_turn_of_value(own, mat4_identity()).has)
                        turns_the_end = true;
                });
                if (turns_the_end)
                    mark(arm.wrist);
            }
        }
    }
    for (const std::string &name : ik_bone_names) {
        const std::size_t bytes = io::utf8_to_ansi(name).size();
        if (bytes > 15) {
            warn(TextBuilder()
                     .literal("bake.ik_bone_name_too_long: the IK bone '")
                     .literal(name)
                     .literal("' needs ")
                     .integer(static_cast<long long>(bytes))
                     .literal(" CP932 bytes but the VMD IK name field keeps only 15, so the frame-0 IK-off key "
                              "cannot name it: a consumer that matches IK bones by name will keep solving that "
                              "chain, and the baked bone values are already the solved ones, so the chain would be "
                              "solved twice")
                     .take());
        }
    }

    std::vector<int> source_track(bone_count, -1);
    std::size_t unmatched_tracks = 0;
    std::size_t track_at = 0;
    motion.bone_tracks().for_each([&](const BoneTrackValue &track) {
        const std::size_t t = track_at++;
        const BoneIndex bone = skeleton.find(track.bone_name);
        if (bone < 0) {
            unmatched_tracks++;
            return;
        }
        if (source_track[static_cast<std::size_t>(bone)] < 0) {
            source_track[static_cast<std::size_t>(bone)] = static_cast<int>(t);
        }
    });
    if (unmatched_tracks > 0) {
        warn(TextBuilder()
                 .literal("bake.motion_tracks_dropped: ")
                 .integer(static_cast<long long>(unmatched_tracks))
                 .literal(" of ")
                 .integer(static_cast<long long>(motion.bone_tracks().size()))
                 .literal(" bone tracks in the source motion name a bone this model does not have; they are inert "
                          "for this instance and are not copied into the baked file")
                 .take());
    }

    std::size_t count_physics_driver = 0;
    std::size_t count_physics_child = 0;
    std::size_t count_ik_link = 0;
    std::size_t count_after_physics = 0;
    std::size_t count_append = 0;
    std::size_t count_controller_chain = 0;
    for (std::size_t i = 0; i < bone_count; i++) {
        if (dense[i].physics_driver)
            count_physics_driver++;
        if (dense[i].physics_child)
            count_physics_child++;
        if (dense[i].ik_link)
            count_ik_link++;
        if (dense[i].after_physics)
            count_after_physics++;
        if (dense[i].append)
            count_append++;
        if (dense[i].controller_chain)
            count_controller_chain++;
    }

    std::vector<std::vector<BakedKey>> baked(bone_count);
    std::size_t sparse_bones = 0;
    std::size_t empty_bones = 0;
    std::size_t sparse_keys_out = 0;
    std::size_t outside_bones = 0;
    for (std::size_t i = 0; i < bone_count; i++) {
        std::vector<BakedKey> &keys = baked[i];
        if (dense[i].any())
            continue;
        const int track = source_track[i];
        if (track < 0 || motion.bone_tracks().at(static_cast<std::size_t>(track)).keyframes.empty()) {
            empty_bones++;
            continue;
        }
        const BoneTrackValue &source = motion.bone_tracks().at(static_cast<std::size_t>(track));
        if (a_key_lies_outside_window(source.keyframes, from, to)) {
            dense[i].source_outside_window = true;
            outside_bones++;
            continue;
        }
        sparse_bones++;
        source.keyframes.for_each([&keys](const BoneKeyframe &keyframe) {
            BakedKey key;
            key.frame = keyframe.frame;
            key.pos = keyframe.translation;
            key.rot = quat_normalize(
                Quat{keyframe.rotation.x, keyframe.rotation.y, keyframe.rotation.z, keyframe.rotation.w});
            key.curve[io::kVmdChannelX] = to_vmd_curve(keyframe.ix);
            key.curve[io::kVmdChannelY] = to_vmd_curve(keyframe.iy);
            key.curve[io::kVmdChannelZ] = to_vmd_curve(keyframe.iz);
            key.curve[io::kVmdChannelRotation] = to_vmd_curve(keyframe.irotation);
            keys.push_back(key);
        });
        sparse_keys_out += keys.size();
    }

    std::size_t dense_bones = 0;
    for (std::size_t i = 0; i < bone_count; i++) {
        if (dense[i].any())
            dense_bones++;
    }

    std::vector<BoneIndex> write_order(bone_count);
    std::iota(write_order.begin(), write_order.end(), 0);
    std::stable_sort(write_order.begin(), write_order.end(), [&skeleton](BoneIndex a, BoneIndex b) {
        return skeleton.bones[static_cast<std::size_t>(a)].deform_layer <
               skeleton.bones[static_cast<std::size_t>(b)].deform_layer;
    });
    std::vector<std::vector<WrittenAppend>> written_append(bone_count);
    for (BoneIndex ordered : write_order) {
        const std::size_t i = static_cast<std::size_t>(ordered);
        if (dense[i].any() && eats_append(skeleton, i))
            written_append[i].resize(static_cast<std::size_t>(walk_count));
    }

    //   The frame the write window keeps, written as keys the moment the walk has walked it: the pose of that frame
    //   is the one the driver just handed back, so the bake never walks the frames twice and never keeps a pose of
    //   its own besides the keys it writes here.
    const auto write_keys_of_frame = [&](FrameIndex frame, const std::vector<LocalPose> &pose_of_frame,
                                         const std::vector<BonePose> &published) {
        const std::size_t at = static_cast<std::size_t>(static_cast<long long>(frame) - seed);
        const std::size_t out_at = static_cast<std::size_t>(static_cast<long long>(frame) - from);
        for (BoneIndex ordered : write_order) {
            const std::size_t i = static_cast<std::size_t>(ordered);
            if (!dense[i].any())
                continue;
            const BoneAppend &append = skeleton.bones[i].append;
            const std::size_t append_parent = append.parent >= 0 ? static_cast<std::size_t>(append.parent) : 0;
            //   A dense bone writes one key per frame of the write window, so a parent whose keys run past this frame's
            //   slot already holds the key this bone reads: the write order can put this bone before its parent.
            const bool parent_key_is_written = append.parent >= 0 && append_parent < bone_count &&
                                               dense[append_parent].any() && baked[append_parent].size() > out_at;
            const LocalPose &truth = pose_of_frame[i];
            BakedKey key;
            key.frame = frame;
            Vec3 local_translate = truth.translate;
            Quat local_rotate = truth.rotate;
            //   A bone a controller chain moves carries its answer in the published local, not in the animated cells: the
            //   half wrote the world the solver answered and the local that decomposes out of it, and the cells a key
            //   reads are the ones the FK pass filled. The two agree for a chain link and for a twist bone the chain
            //   turned with its parent, and differ for the end bone a goal's own rotation turned.
            if (dense[i].controller_chain && i < published.size()) {
                const Mat4 &local = published[i].local;
                local_translate = Vec3{local.m[3], local.m[7], local.m[11]};
                local_rotate = quat_from_mat4(local);
            }
            Vec3 append_translate = truth.append_translate;
            Quat append_rotate = truth.append_rotate;
            if (parent_key_is_written) {
                const LocalPose &parent_truth = pose_of_frame[append_parent];
                AppendSourcePose source;
                source.anim_translate = baked[append_parent][out_at].pos;
                source.anim_rotate = baked[append_parent][out_at].rot;
                source.base_translate = parent_truth.base_translate;
                source.base_rotate = parent_truth.base_rotate;
                source.initial_translate = rest_offset[append_parent];
                source.append_translate =
                    written_append[append_parent].empty() ? Vec3{} : written_append[append_parent][at].translate;
                source.append_rotate =
                    written_append[append_parent].empty() ? Quat{} : written_append[append_parent][at].rotate;
                source.ik_rotate = Quat{};
                source.parent_has_append = eats_append(skeleton, append_parent);
                source.parent_is_ik_link = dense[append_parent].ik_link;
                append_translate = append_translate_from(source, append);
                append_rotate = append_rotate_from(source, append);
            }
            key.pos = key_space_translate(local_translate, truth.base_translate, append_translate);
            key.rot = key_space_rotation(local_rotate, append_rotate, truth.base_rotate);
            for (int channel = 0; channel < 4; channel++)
                key.curve[channel] = io::VmdBezier{};
            baked[i].push_back(key);
            if (!written_append[i].empty()) {
                written_append[i][at].translate = append_translate;
                written_append[i][at].rotate = append_rotate;
            }
        }
    };

    std::unique_ptr<PhysicsStepper> stepper;
    if (physics_on)
        stepper = make_bullet_physics_stepper(profile, gravity);
    PoseSet poses;
    const EvalOutput ground_truth = evaluate_range(table, written_at, poses, stepper.get(), profile, substeps, seed, to,
                                                   from, write_keys_of_frame, !ground_truth_path.empty(), true);
    if (!ground_truth.non_finite.empty()) {
        return fail(non_finite_eval_error(ground_truth, "the baked frames"));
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
             .integer(static_cast<long long>(bone_count))
             .literal(" bones | physics ")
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
             .literal("bake: the world this product was baked in carries ")
             .integer(ground_truth.world_models)
             .literal(" model(s) and ")
             .integer(ground_truth.world_rigid_bodies)
             .literal(" rigid bodies: every one of them collides with every other, and the product still carries "
                      "only the bones and shapes of the model this call writes")
             .take());
    if (profile.preroll.blend_steps > 0 || profile.preroll.hold_steps > 0) {
        info(TextBuilder()
                 .literal("bake: seed frame ")
                 .integer(seed)
                 .literal(" -- the physics world is seeded at the modeling rest pose, eases over ")
                 .integer(profile.preroll.blend_steps)
                 .literal(" physics step(s) with zero velocity at both ends to THIS frame's animated pose, holds ")
                 .integer(profile.preroll.hold_steps)
                 .literal(" step(s) (")
                 .literal(preroll_source == "override" ? "overridden on the command line" : "from the profile")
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

    info(TextBuilder()
             .literal("bake: key layout: ")
             .integer(static_cast<long long>(dense_bones))
             .literal(" of ")
             .integer(static_cast<long long>(bone_count))
             .literal(" bones need per-frame keys (physics driver ")
             .integer(static_cast<long long>(count_physics_driver))
             .literal(", physics child ")
             .integer(static_cast<long long>(count_physics_child))
             .literal(", ik link ")
             .integer(static_cast<long long>(count_ik_link))
             .literal(", deform-after-physics ")
             .integer(static_cast<long long>(count_after_physics))
             .literal(", append ")
             .integer(static_cast<long long>(count_append))
             .literal(", controller chain ")
             .integer(static_cast<long long>(count_controller_chain))
             .literal(" of ")
             .integer(static_cast<long long>(controller_chains))
             .literal(" chain(s), source keys outside the write window ")
             .integer(static_cast<long long>(outside_bones))
             .literal("; categories overlap) | ")
             .integer(static_cast<long long>(sparse_bones))
             .literal(" FK bones keep the source motion's own ")
             .integer(static_cast<long long>(sparse_keys_out))
             .literal(" sparse keys | ")
             .integer(static_cast<long long>(empty_bones))
             .literal(" bones have no keys at all (rest pose)")
             .take());
    if (!motion.ik_tracks().empty()) {
        warn(TextBuilder()
                 .literal("bake.ik_keys_replaced: the source motion carries ")
                 .integer(static_cast<long long>(motion.ik_tracks().size()))
                 .literal(" IK on/off tracks; the bake does not copy them -- it writes a single IK-off key at frame ")
                 .integer(from)
                 .literal(", the first frame the product carries, for every IK bone, because the baked bone values "
                          "are already the solved ones")
                 .take());
    }

    std::error_code ec;
    std::filesystem::create_directories(from_utf8(output_dir), ec);
    if (ec)
        return fail(TextBuilder()
                        .literal("cannot create output directory '")
                        .literal(output_dir)
                        .literal("': ")
                        .literal(ec.message())
                        .take());
    const std::string vmd_name = request.product_name.empty()
                                     ? TextBuilder().literal(file_stem(model_path)).literal("_baked.vmd").take()
                                     : request.product_name;
    const std::string vmd_path = join_path(output_dir, vmd_name);
    const std::string vmd_staging_path =
        TextBuilder().literal(vmd_path).literal(".").literal(unique_suffix("staging")).take();
    auto fail_bake = [&](const std::string &message) {
        remove_staging_file(vmd_staging_path);
        return fail(message);
    };
    const std::string model_display_name = model.name.empty() ? file_stem(model_path) : model.name;

    auto build_file = [&](const std::vector<std::vector<BakedKey>> &tracks) {
        io::VmdFile file;
        file.version = 2;
        file.model_name = model_display_name;
        for (std::size_t b = 0; b < bone_count; b++) {
            for (const BakedKey &key : tracks[b]) {
                io::VmdBoneKey out;
                fill_bone_key(out, skeleton.bones[b].name, key);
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
        if (!ik_bone_names.empty()) {
            io::VmdIkKey ik;
            ik.frame = static_cast<std::uint32_t>(from);
            ik.visible = true;
            for (const std::string &name : ik_bone_names) {
                io::VmdIkEnable entry;
                entry.bone_name = name;
                entry.enabled = false;
                ik.ik_enables.push_back(entry);
            }
            file.ik_keys.push_back(ik);
        }
        return file;
    };

    report_operator_stage("finalize", 1, 1);
    for (std::size_t b = 0; b < bone_count; b++) {
        if (dense[b].any())
            derive_dense_curves(baked[b]);
    }
    std::vector<std::uint8_t> final_bytes;
    {
        std::string write_error;
        std::vector<std::string> write_warnings;
        if (!io::write_vmd_bytes(build_file(baked), final_bytes, &write_error, &write_warnings)) {
            return fail_bake(TextBuilder()
                                 .literal("cannot encode the baked VMD for '")
                                 .literal(vmd_path)
                                 .literal("': ")
                                 .literal(write_error)
                                 .take());
        }
        for (const std::string &text : write_warnings)
            warn(TextBuilder().literal("vmd: ").literal(text).take());
        if (!write_staging_file(vmd_staging_path, final_bytes.data(), final_bytes.size(), &write_error)) {
            return fail_bake(
                TextBuilder().literal("cannot write '").literal(vmd_path).literal("': ").literal(write_error).take());
        }
    }

    const std::string vmd_sha = sha256_of_bytes(final_bytes);
    const long long vmd_bytes = static_cast<long long>(final_bytes.size());
    std::string hash_error;

    std::error_code install_error;
    std::filesystem::rename(from_utf8(vmd_staging_path), from_utf8(vmd_path), install_error);
    if (install_error) {
        return fail_bake(TextBuilder()
                             .literal("cannot install the baked VMD as '")
                             .literal(vmd_path)
                             .literal("': renaming '")
                             .literal(vmd_staging_path)
                             .literal("' failed: ")
                             .literal(system_error_text(install_error))
                             .take());
    }
    report_export_commit(vmd_path, vmd_bytes, vmd_sha, export_report_events());

    std::size_t baked_bone_keys = 0;
    for (const std::vector<BakedKey> &keys : baked)
        baked_bone_keys += keys.size();
    const std::size_t dense_key_count = baked_bone_keys - sparse_keys_out;
    info(TextBuilder()
             .literal("bake: wrote ")
             .literal(vmd_path)
             .literal(" (")
             .integer(vmd_bytes)
             .literal(" bytes, sha256 ")
             .literal(vmd_sha)
             .literal("): ")
             .integer(static_cast<long long>(baked_bone_keys))
             .literal(" bone keys (")
             .integer(static_cast<long long>(dense_key_count))
             .literal(" on ")
             .integer(static_cast<long long>(dense_bones))
             .literal(" per-frame-dense bones, ")
             .integer(static_cast<long long>(sparse_keys_out))
             .literal(" on ")
             .integer(static_cast<long long>(sparse_bones))
             .literal(" FK bones), ")
             .integer(static_cast<long long>(motion.morph_keyframe_count()))
             .literal(" morph keys, ")
             .integer(ik_bone_names.empty() ? 0 : 1)
             .literal(" IK-off key(s) covering ")
             .integer(static_cast<long long>(ik_bone_names.size()))
             .literal(" IK bone(s)")
             .take());

    result.vmd_path = vmd_path;
    result.vmd_bytes = vmd_bytes;
    result.vmd_sha256 = vmd_sha;
    result.world_models = ground_truth.world_models;
    result.world_rigid_bodies = ground_truth.world_rigid_bodies;

    if (!ground_truth_path.empty()) {
        if (ground_truth.worlds.empty()) {
            return fail_bake("internal error: --ground-truth was requested but no world matrices were captured");
        }
        TextBuilder text;
        for (long long frame = seed; frame <= to; frame++) {
            const std::size_t at = static_cast<std::size_t>(frame - seed);
            for (std::size_t i = 0; i < bone_count; i++) {
                text.literal("{\"frame\":");
                text.integer(frame);
                text.literal(",\"bone\":");
                text.text(skeleton.bones[i].name);
                text.literal(",\"idx\":");
                text.integer(static_cast<long long>(i));
                text.literal(",\"m\":");
                append_matrix(text, ground_truth.worlds[at][i]);
                text.literal("}\n");
            }
        }
        const std::string truth_staging_path =
            TextBuilder().literal(ground_truth_path).literal(".").literal(unique_suffix("staging")).take();
        std::string truth_error;
        if (!write_staging_file(truth_staging_path, text.value().data(), text.value().size(), &truth_error)) {
            remove_staging_file(truth_staging_path);
            return fail_bake(truth_error);
        }
        std::error_code truth_install_error;
        std::filesystem::rename(from_utf8(truth_staging_path), from_utf8(ground_truth_path), truth_install_error);
        if (truth_install_error) {
            remove_staging_file(truth_staging_path);
            return fail_bake(TextBuilder()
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

    std::string profile_sha = profile_source_sha256(profile, &hash_error);
    if (profile_sha.empty()) {
        return fail_bake(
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
    manifest.physics_inputs.preroll_blend_steps = profile.preroll.blend_steps;
    manifest.physics_inputs.preroll_hold_steps = profile.preroll.hold_steps;
    manifest.physics_inputs.preroll_source = preroll_source;

    //   The models the world was made of, in the order the world read them: the four inputs the world is keyed by are
    //   already the cells above, and this section adds only the rows that say who was in it.
    manifest.world.recorded = true;
    for (const EvaluationModelSource &row : table) {
        ManifestWorldModel one;
        one.model = row.model_identity;
        one.name = row.asset->name;
        one.bones = static_cast<long long>(row.asset->skeleton.bones.size());
        one.rigid_bodies = static_cast<long long>(row.asset->rigid_bodies.size());
        one.joints = static_cast<long long>(row.asset->joints.size());
        manifest.world.models.push_back(one);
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

    //   The one input of this run is a file: the model. The action is a value the session hands over, so it has no
    //   path to record, and the manifest names it by the identity of the bytes it was sampled from.
    ManifestEntry entry;
    if (!make_entry("model", model_path, &entry, &error))
        return fail_bake(TextBuilder().literal("manifest: ").literal(error).take());
    manifest.inputs.push_back(entry);
    entry.role = "baked_motion";
    entry.sha256 = vmd_sha;
    entry.bytes = vmd_bytes;
    entry.path = vmd_name;
    manifest.outputs.push_back(entry);

    ManifestOperator bake_op;
    bake_op.name = "bake";
    bake_op.params["model"] = forward_slashes(model_path);
    if (has_motion)
        bake_op.params["motion_identity"] = motion.identity().hex();
    bake_op.params["profile"] = profile.name;
    bake_op.params["profile_origin"] = profile.origin_name();
    bake_op.params["substeps"] = json::integer(substeps);
    if (preroll_source == "override") {
        bake_op.params["preroll"] =
            TextBuilder().integer(profile.preroll.blend_steps).literal(",").integer(profile.preroll.hold_steps).take();
    }
    bake_op.params["seed"] = json::integer(seed);
    bake_op.params["from"] = json::integer(from);
    bake_op.params["to"] = json::integer(to);
    bake_op.params["physics"] = physics_on ? "on" : "off";
    manifest.operators.push_back(bake_op);

    result.manifest_path = join_path(output_dir, kManifestFileName);
    std::string manifest_error;
    if (!write_manifest(result.manifest_path, manifest, stamp, &manifest_error)) {
        return fail_bake(TextBuilder()
                             .literal("cannot write '")
                             .literal(result.manifest_path)
                             .literal("': ")
                             .literal(manifest_error)
                             .take());
    }
    const std::string &manifest_path = result.manifest_path;
    info(TextBuilder().literal("bake: wrote ").literal(manifest_path).take());
    result.log.push_back(log_line(LogLevel::Ok, TextBuilder()
                                                    .literal("bake (model '")
                                                    .literal(model.name)
                                                    .literal("', ")
                                                    .integer(static_cast<long long>(bone_count))
                                                    .literal(" bones, write window ")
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
