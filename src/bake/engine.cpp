module;

#include "core/file_ops.h"
#include "core/path_text.h"
#include "core/progress.h"
#include "io/alembic_file.h"
#include "mmdm_version.h"
#include <LinearMath/btScalar.h>
#include <algorithm>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <memory>
#include <string>
#include <string_view>
#include <vector>
#include <cstddef>
#include <cstdint>
#include <functional>
#include <iterator>
#include <map>
#include <utility>
#include <set>
#include <ios>
#include <system_error>

module mmdm.bake;

import mmdm.digest;
import mmdm.manifest;
import mmdm.text;
import mmdm.types;
import mmdm.math;
import mmdm.edit;
import mmdm.model;
import mmdm.eval;
import mmdm.motion;
import mmdm.gesture_override;
import mmdm.physics;
import mmdm.physics_bullet;
import mmdm.pmx;
import mmdm.pose;
import mmdm.project;
import mmdm.vmd;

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

std::string path_leaf(const std::string &path) {
    const std::size_t slash = path.find_last_of("/\\");
    return slash == std::string::npos ? path : path.substr(slash + 1);
}

std::string ascii_lower(std::string text) {
    for (char &c : text) {
        if (c >= 'A' && c <= 'Z')
            c = static_cast<char>(c + 32);
    }
    return text;
}

std::string claim_sidecar_name(const std::string &wanted, std::set<std::string> &claimed) {
    std::string base = wanted;
    std::string extension;
    const std::size_t dot = wanted.find_last_of('.');
    if (dot != std::string::npos && dot > 0) {
        base = wanted.substr(0, dot);
        extension = wanted.substr(dot);
    }
    std::string candidate = wanted;
    int suffix = 2;
    while (claimed.count(ascii_lower(candidate)) != 0)
        candidate = TextBuilder().literal(base).literal("_").integer(suffix++).literal(extension).take();
    claimed.insert(ascii_lower(candidate));
    return candidate;
}

struct AbcProductPlan {
    AbcMeshSpec spec;
    std::vector<AbcMaterialSpec> materials;
    struct TextureFile {
        std::string source_path;
        std::string target_name;
    };
    std::vector<TextureFile> textures;
    std::string mtl_name;
    std::string mtl_text;
};

bool plan_abc_product(const ModelAsset &model, const std::string &model_path, const std::string &product_name,
                      int frame_count, std::set<std::string> &claimed_names, AbcProductPlan *plan, std::string *error) {
    const auto refuse = [error](const TextBuilder &why) {
        error->assign(why.value());
        return false;
    };
    if (model.materials.empty()) {
        return refuse(TextBuilder()
                          .literal("bake: model '")
                          .literal(model_path)
                          .literal("' has no materials, and Alembic export writes one mesh per material"));
    }
    const std::size_t index_count = model.indices.size();
    std::size_t offset = 0;
    std::vector<int> remap(model.vertices.size(), -1);
    for (std::size_t material_at = 0; material_at < model.materials.size(); ++material_at) {
        const Material &material = model.materials[material_at];
        const std::size_t count = material.vertex_index_count;
        if (count == 0)
            continue;
        if (count % 3 != 0) {
            return refuse(
                TextBuilder()
                    .literal("bake: model '")
                    .literal(model_path)
                    .literal("' material ")
                    .integer(static_cast<long long>(material_at))
                    .literal(" has ")
                    .integer(static_cast<long long>(count))
                    .literal(" vertex indices, which is not a multiple of 3: cannot split it into triangles"));
        }
        if (offset + count > index_count) {
            return refuse(TextBuilder()
                              .literal("bake: model '")
                              .literal(model_path)
                              .literal("' material ")
                              .integer(static_cast<long long>(material_at))
                              .literal(" claims vertex indices past the end of the mesh"));
        }
        AbcChunkSpec chunk;
        chunk.material_index = static_cast<int>(material_at);
        chunk.face_vertex_counts.assign(count / 3, 3);
        chunk.face_indices.reserve(count);
        chunk.vertex_indices.reserve(count);
        for (std::size_t k = 0; k < count; ++k) {
            const std::uint32_t original = model.indices[offset + k];
            int &local = remap[original];
            if (local < 0) {
                local = static_cast<int>(chunk.vertex_indices.size());
                chunk.vertex_indices.push_back(static_cast<int>(original));
            }
            chunk.face_indices.push_back(local);
        }
        chunk.texcoords.reserve(chunk.vertex_indices.size());
        for (int original : chunk.vertex_indices) {
            const Vec2 &uv = model.vertices[static_cast<std::size_t>(original)].texcoord;
            chunk.texcoords.push_back({uv.x, uv.y});
        }
        for (int original : chunk.vertex_indices)
            remap[static_cast<std::size_t>(original)] = -1;
        plan->spec.chunks.push_back(std::move(chunk));
        offset += count;
    }
    if (offset != index_count) {
        return refuse(TextBuilder()
                          .literal("bake: model '")
                          .literal(model_path)
                          .literal("' material ranges cover ")
                          .integer(static_cast<long long>(offset))
                          .literal(" of ")
                          .integer(static_cast<long long>(index_count))
                          .literal(" vertex indices, so some faces belong to no material"));
    }
    if (plan->spec.chunks.empty()) {
        return refuse(TextBuilder()
                          .literal("bake: model '")
                          .literal(model_path)
                          .literal("' has no material with any faces, so there is no mesh to write"));
    }
    plan->spec.frame_count = frame_count;
    plan->spec.fps = static_cast<double>(kTimelineFPS);
    plan->mtl_name = TextBuilder().literal(file_stem(product_name)).literal(".mtl").take();
    if (claimed_names.count(ascii_lower(plan->mtl_name)) != 0) {
        return refuse(TextBuilder()
                          .literal("bake: the sidecar name '")
                          .literal(plan->mtl_name)
                          .literal("' is already used by another file in this export"));
    }
    claimed_names.insert(ascii_lower(plan->mtl_name));
    std::map<std::string, std::string> texture_names;
    const std::filesystem::path model_dir = from_utf8(model_path).parent_path();
    for (const AbcChunkSpec &chunk : plan->spec.chunks) {
        const Material &material = model.materials[static_cast<std::size_t>(chunk.material_index)];
        AbcMaterialSpec out;
        out.material_index = chunk.material_index;
        out.ambient = {material.ambient.x, material.ambient.y, material.ambient.z};
        out.diffuse = {material.diffuse.x, material.diffuse.y, material.diffuse.z};
        out.alpha = material.diffuse.w;
        out.specular = {material.specular.x, material.specular.y, material.specular.z};
        out.specular_power = material.specular_power;
        if (material.diffuse_texture >= 0 &&
            static_cast<std::size_t>(material.diffuse_texture) < model.textures.size()) {
            const std::string &raw = model.textures[static_cast<std::size_t>(material.diffuse_texture)].path;
            const std::string leaf = path_leaf(raw);
            if (!leaf.empty()) {
                std::filesystem::path source = from_utf8(raw);
                if (source.is_relative())
                    source = model_dir / source;
                std::error_code probe_error;
                if (std::filesystem::is_regular_file(source, probe_error)) {
                    const std::string source_key = to_utf8(source.lexically_normal());
                    const auto found = texture_names.find(source_key);
                    if (found != texture_names.end()) {
                        out.texture = found->second;
                    } else {
                        const std::string chosen = claim_sidecar_name(leaf, claimed_names);
                        texture_names.emplace(source_key, chosen);
                        plan->textures.push_back({source_key, chosen});
                        out.texture = chosen;
                    }
                } else {
                    out.texture = leaf;
                }
            }
        }
        plan->materials.push_back(std::move(out));
    }
    plan->mtl_text = abc_mtl_text(plan->materials);
    return true;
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

bool read_staged_file(const std::string &path, std::vector<std::uint8_t> *bytes, std::string *error) {
    std::ifstream in(from_utf8(path), std::ios::binary);
    if (!in) {
        if (error != nullptr)
            *error = TextBuilder().literal("cannot open the staged file '").literal(path).literal("'").take();
        return false;
    }
    bytes->assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    if (!in.eof() && in.fail()) {
        if (error != nullptr)
            *error = TextBuilder().literal("failed while reading the staged file '").literal(path).literal("'").take();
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
    std::vector<std::vector<std::vector<Vec3>>> skins;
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
                 "must not be laundered into one (the baked product would carry NaN float bytes, and every JSON number "
                 "printer turns a non-finite value into a silent 0 -- see src/core/text.cppm). Fix the input "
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
                          bool want_skins, bool report_progress = false) {
    EvalOutput out;
    const long long walk_count = to - seed + 1;
    out.worlds.resize(written.size());
    out.skins.resize(written.size());
    std::vector<std::vector<LocalPose>> frame_poses(written.size());
    for (std::size_t kept = 0; kept < written.size(); kept++) {
        const std::size_t bone_count = table[written[kept]].asset->skeleton.bones.size();
        frame_poses[kept].resize(bone_count);
        if (want_worlds)
            out.worlds[kept].assign(static_cast<std::size_t>(walk_count), std::vector<Mat4>(bone_count));
        if (want_skins)
            out.skins[kept].assign(static_cast<std::size_t>(to - keep_from + 1), std::vector<Vec3>{});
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
    walk.keep_frame = [&frame_poses, &keep_frame, &published, &written, &evaluator, &out, &table, &poses, want_skins,
                       keep_from](FrameIndex frame) {
        if (want_skins) {
            const std::size_t at = static_cast<std::size_t>(static_cast<long long>(frame) - keep_from);
            for (std::size_t kept = 0; kept < written.size(); kept++) {
                const std::size_t model_at = written[kept];
                if (model_at >= table.size() || at >= out.skins[kept].size())
                    continue;
                evaluator.skin(table, poses, model_at);
                const std::vector<Vec3> &positions = evaluator.results()[model_at].skinned_positions;
                for (std::size_t vertex = 0; vertex < positions.size(); vertex++) {
                    if (finite_of(positions[vertex]))
                        continue;
                    out.non_finite_values++;
                    if (out.non_finite.size() < kMaxNonFiniteNames) {
                        TextBuilder what;
                        what.literal("frame ")
                            .integer(static_cast<long long>(frame))
                            .literal(" model #")
                            .integer(table[model_at].model_identity)
                            .literal(" skinned vertex ")
                            .integer(static_cast<long long>(vertex));
                        out.non_finite.push_back(what.take());
                    }
                    break;
                }
                out.skins[kept][at].assign(positions.begin(), positions.end());
            }
        }
        for (std::size_t kept = 0; kept < written.size(); kept++) {
            keep_frame(kept, frame, frame_poses[kept], published[kept] != nullptr ? *published[kept] : kNoPublishedPose,
                       evaluator.bindings(), written[kept]);
        }
    };
    const WorldWalkResult walked = walk_the_world(walk);
    out.world_models = walked.models;
    out.world_rigid_bodies = walked.rigid_bodies;
    const PhysicsRunReport &report = physics.report(world.physics, poses);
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
    const auto fail_now = [&result](std::string_view message) {
        result.ok = false;
        result.products.clear();
        result.problem = std::string(message);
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
    const bool alembic = request.format == BakeRequest::Format::Alembic;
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
    PhysicsProfileLoad profile_load;
    const std::string profile_param = request.profile;
    if (profile_param.empty()) {
        profile_load.profile = builtin_physics_profile();
    } else {
        profile_load = resolve_physics_profile(profile_param);
    }
    if (!profile_load.ok()) {
        TextBuilder problem;
        for (const std::string &line : profile_load.errors) {
            if (!problem.value().empty())
                problem.literal("; ");
            problem.literal(line);
        }
        return fail_now(problem.take());
    }
    PhysicsProfile profile = profile_load.profile;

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
        if (alembic) {
            if (model.vertices.empty())
                return fail_now(TextBuilder()
                                    .literal("bake: model '")
                                    .literal(request.world[row].asset_path)
                                    .literal("' has no vertices: nothing to export")
                                    .take());
            if (model.indices.empty() || model.indices.size() % 3 != 0)
                return fail_now(TextBuilder()
                                    .literal("bake: model '")
                                    .literal(request.world[row].asset_path)
                                    .literal("' has ")
                                    .integer(static_cast<long long>(model.indices.size()))
                                    .literal(" vertex indices, which is not a positive multiple of 3: cannot build "
                                             "triangle topology")
                                    .take());
            for (std::uint32_t index : model.indices) {
                if (index < model.vertices.size())
                    continue;
                return fail_now(TextBuilder()
                                    .literal("bake: model '")
                                    .literal(request.world[row].asset_path)
                                    .literal("' has a face index ")
                                    .integer(static_cast<long long>(index))
                                    .literal(" >= vertex count ")
                                    .integer(static_cast<long long>(model.vertices.size()))
                                    .literal(": refusing to write a broken mesh")
                                    .take());
            }
            continue;
        }
        plans[at].prepare(model, request.world[row].motion, seed, from, to);
    }

    const auto write_keys_of_frame =
        [&plans, alembic](std::size_t kept, FrameIndex frame, const std::vector<LocalPose> &pose_of_frame,
                          const std::vector<BonePose> &published, const BindingChain &bindings, std::size_t model) {
            if (alembic)
                return;
            plans[kept].write_keys_of_frame(frame, pose_of_frame, published, bindings, model);
        };

    std::unique_ptr<PhysicsStepper> stepper;
    if (physics_on)
        stepper = make_bullet_physics_stepper(profile, gravity);
    PoseSet poses;
    const EvalOutput ground_truth =
        evaluate_range(table, written_at, poses, stepper.get(), profile, substeps, seed, to, from, write_keys_of_frame,
                       !ground_truth_path.empty(), alembic, true);
    if (!ground_truth.non_finite.empty()) {
        return fail_now(non_finite_eval_error(ground_truth, "the baked frames"));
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
                                            .literal(alembic ? "_baked.abc" : "_baked.vmd")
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
    std::vector<std::string> sidecar_paths;
    const auto drop_stagings = [&staging_paths, &sidecar_paths]() {
        for (const std::string &path : staging_paths)
            remove_staging_file(path);
        for (const std::string &path : sidecar_paths)
            remove_staging_file(path);
    };

    std::set<std::string> claimed_sidecar_names;
    std::vector<BakedProduct> products(count);
    for (std::size_t at = 0; at < count; at++) {
        report_operator_stage("finalize", static_cast<long long>(at) + 1, static_cast<long long>(count));
        products[at].path = vmd_paths[at];
        staging_paths.push_back(
            TextBuilder().literal(vmd_paths[at]).literal(".").literal(unique_suffix("staging")).take());
        std::vector<std::uint8_t> final_bytes;
        std::string write_error;
        std::vector<std::string> write_warnings;
        if (alembic) {
            const std::size_t row = request.written_models[at];
            const ModelAsset &model = parsed[row];
            AbcProductPlan plan;
            std::string plan_error;
            if (!plan_abc_product(model, request.world[row].asset_path, vmd_names[at], static_cast<int>(frame_count),
                                  claimed_sidecar_names, &plan, &plan_error)) {
                drop_stagings();
                return fail_now(plan_error);
            }
            if (ground_truth.skins.size() <= at ||
                ground_truth.skins[at].size() != static_cast<std::size_t>(frame_count)) {
                drop_stagings();
                return fail_now(
                    "internal error: the walk did not keep one skinned frame per frame of the write window");
            }
            std::vector<AbcMeshSample> samples;
            samples.reserve(static_cast<std::size_t>(frame_count));
            for (const std::vector<Vec3> &positions : ground_truth.skins[at]) {
                if (positions.size() != model.vertices.size()) {
                    drop_stagings();
                    return fail_now(TextBuilder()
                                        .literal("internal error: skinning produced ")
                                        .integer(static_cast<long long>(positions.size()))
                                        .literal(" positions for ")
                                        .integer(static_cast<long long>(model.vertices.size()))
                                        .literal(" vertices")
                                        .take());
                }
                AbcMeshSample sample;
                sample.vertices.reserve(positions.size());
                for (const Vec3 &position : positions)
                    sample.vertices.push_back({position.x, position.y, position.z});
                samples.push_back(std::move(sample));
            }
            if (!write_poly_mesh_abc(staging_paths[at], plan.spec, samples, write_error)) {
                drop_stagings();
                return fail_now(TextBuilder()
                                    .literal("cannot encode the baked Alembic for '")
                                    .literal(vmd_paths[at])
                                    .literal("': ")
                                    .literal(write_error)
                                    .take());
            }
            if (!read_staged_file(staging_paths[at], &final_bytes, &write_error)) {
                drop_stagings();
                return fail_now(TextBuilder()
                                    .literal("cannot read back '")
                                    .literal(vmd_paths[at])
                                    .literal("': ")
                                    .literal(write_error)
                                    .take());
            }
            const std::string mtl_path = join_path(output_dir, plan.mtl_name);
            if (!write_staging_file(mtl_path, plan.mtl_text.data(), plan.mtl_text.size(), &write_error)) {
                drop_stagings();
                return fail_now(TextBuilder()
                                    .literal("cannot write the Alembic material library '")
                                    .literal(mtl_path)
                                    .literal("': ")
                                    .literal(write_error)
                                    .take());
            }
            sidecar_paths.push_back(mtl_path);
            products[at].sidecars.push_back({"alembic_mtl", plan.mtl_name, mtl_path});
            for (const AbcProductPlan::TextureFile &texture : plan.textures) {
                const std::string texture_path = join_path(output_dir, texture.target_name);
                std::error_code copy_error;
                std::filesystem::copy_file(from_utf8(texture.source_path), from_utf8(texture_path),
                                           std::filesystem::copy_options::overwrite_existing, copy_error);
                if (copy_error) {
                    drop_stagings();
                    return fail_now(TextBuilder()
                                        .literal("cannot copy the texture '")
                                        .literal(texture.source_path)
                                        .literal("' to '")
                                        .literal(texture_path)
                                        .literal("': ")
                                        .literal(system_error_text(copy_error))
                                        .take());
                }
                sidecar_paths.push_back(texture_path);
                products[at].sidecars.push_back({"alembic_texture", texture.target_name, texture_path});
            }
        } else {
            if (!io::write_vmd_bytes(build_file(at), final_bytes, &write_error, &write_warnings)) {
                drop_stagings();
                return fail_now(TextBuilder()
                                    .literal("cannot encode the baked VMD for '")
                                    .literal(vmd_paths[at])
                                    .literal("': ")
                                    .literal(write_error)
                                    .take());
            }
            if (!write_staging_file(staging_paths[at], final_bytes.data(), final_bytes.size(), &write_error)) {
                drop_stagings();
                return fail_now(TextBuilder()
                                    .literal("cannot write '")
                                    .literal(vmd_paths[at])
                                    .literal("': ")
                                    .literal(write_error)
                                    .take());
            }
        }
        products[at].sha256 = sha256_of_bytes(final_bytes);
        products[at].bytes = static_cast<long long>(final_bytes.size());
    }

    for (std::size_t at = 0; at < count; at++) {
        report_operator_stage("install", static_cast<long long>(at) + 1, static_cast<long long>(count));
        std::error_code install_error = replace_file(from_utf8(staging_paths[at]), from_utf8(vmd_paths[at]));
        if (install_error) {
            drop_stagings();
            return fail_now(TextBuilder()
                                .literal("cannot install the baked product as '")
                                .literal(vmd_paths[at])
                                .literal("': renaming '")
                                .literal(staging_paths[at])
                                .literal("' failed: ")
                                .literal(system_error_text(install_error))
                                .take());
        }
        report_export_commit(vmd_paths[at], products[at].bytes, products[at].sha256, export_report_events());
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
        std::error_code truth_install_error = replace_file(from_utf8(truth_staging_path), from_utf8(ground_truth_path));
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
        if (!alembic)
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
        entry.sha256 = products[at].sha256;
        entry.bytes = products[at].bytes;
        entry.path = vmd_names[at];
        manifest.outputs.push_back(entry);
        for (const BakedSidecar &sidecar : products[at].sidecars) {
            ManifestEntry sidecar_entry;
            if (!make_entry(sidecar.role, sidecar.path, &sidecar_entry, &error)) {
                drop_stagings();
                return fail_now(TextBuilder().literal("manifest: ").literal(error).take());
            }
            sidecar_entry.path = sidecar.name;
            manifest.outputs.push_back(sidecar_entry);
        }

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
        bake_op.params["format"] = alembic ? "alembic" : "vmd";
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
    }

    result.world_models = ground_truth.world_models;
    result.world_rigid_bodies = ground_truth.world_rigid_bodies;
    result.products = std::move(products);
    result.ok = true;
    return result;
}

}
