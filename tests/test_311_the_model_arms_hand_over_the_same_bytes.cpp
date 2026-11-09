//  机读行：这一趟把产品的求值器按帧走一遍（两个模型、每帧每模型都 FK 与蒙皮），把交出去的字节写成
//  盘上的产物，并自报这一趟的线程、轮次、计数与警告序列。判据只读这些行与那些字节，不读 src/ 下的文本。
#include "core/project_value.h"
#include "core/value_doors.h"
#include "eval/model_workers.h"
#include "eval/skeleton_evaluator.h"
#include "io/json_writer.h"
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "physics/physics_inputs.h"
#include "physics/physics_profile_load.h"
#include "physics/physics_stepper_factory.h"

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <memory>
#include <string>
#include <vector>

namespace {

struct Input {
    std::string model;
    std::string motion;
};

std::string list_of(const std::vector<std::string> &values) {
    std::string out;
    for (std::size_t at = 0; at < values.size(); at++)
        out += (at == 0 ? "" : ",") + values[at];
    return out.empty() ? std::string("-") : out;
}

bool write_bytes(const std::string &path, const std::vector<float> &values, std::string *error) {
    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    if (!out) {
        *error = "cannot open '" + path + "' for writing";
        return false;
    }
    if (!values.empty())
        out.write(reinterpret_cast<const char *>(values.data()),
                  static_cast<std::streamsize>(values.size() * sizeof(float)));
    out.flush();
    if (!out) {
        *error = "writing '" + path + "' failed";
        return false;
    }
    return true;
}

}

int main(int argc, char **argv) {
    std::vector<Input> inputs;
    long long frames = 1;
    long long start = 0;
    std::string profile = "none";
    std::string out_dir;
    std::string label = "arm";
    bool timed = false;
    bool wants_the_skin = true;
    for (int at = 1; at < argc; at++) {
        const std::string argument = argv[at];
        const bool has_value = at + 1 < argc;
        if (argument == "--model" && has_value) {
            inputs.push_back(Input{argv[++at], std::string()});
        } else if (argument == "--motion" && has_value) {
            if (inputs.empty()) {
                std::fprintf(stderr, "[FAIL] --motion before any --model\n");
                return 2;
            }
            inputs.back().motion = argv[++at];
        } else if (argument == "--frames" && has_value) {
            frames = std::strtoll(argv[++at], nullptr, 10);
        } else if (argument == "--start" && has_value) {
            start = std::strtoll(argv[++at], nullptr, 10);
        } else if (argument == "--profile" && has_value) {
            profile = argv[++at];
        } else if (argument == "--out" && has_value) {
            out_dir = argv[++at];
        } else if (argument == "--label" && has_value) {
            label = argv[++at];
        } else if (argument == "--time") {
            timed = true;
        } else if (argument == "--no-skin") {
            wants_the_skin = false;
        } else {
            std::fprintf(stderr, "[FAIL] unknown argument '%s'\n", argument.c_str());
            return 2;
        }
    }
    if (inputs.empty() || out_dir.empty()) {
        std::fprintf(stderr, "[FAIL] --model (at least one) and --out are required\n");
        return 2;
    }
    if (frames < 1 || start < 0) {
        std::fprintf(stderr, "[FAIL] --frames must be at least 1 and --start must not be negative\n");
        return 2;
    }

    std::vector<mmdm::ModelAsset> assets;
    std::vector<mmdm::MotionValue> motions;
    std::vector<mmdm::InstanceTransform> transforms;
    std::vector<std::string> bone_cells;
    std::vector<std::string> vertex_cells;
    assets.resize(inputs.size());
    for (std::size_t at = 0; at < inputs.size(); at++) {
        mmdm::ModelAsset &instance = assets[at];
        std::string error;
        if (!mmdm::load_model_file(inputs[at].model, instance, error)) {
            std::fprintf(stderr, "[FAIL] cannot read model '%s': %s\n", inputs[at].model.c_str(), error.c_str());
            return 2;
        }
        if (!inputs[at].motion.empty()) {
            mmdm::Motion loaded_motion;
            mmdm::Motion camera_motion;
            std::vector<mmdm::LoadWarning> motion_warnings;
            if (!mmdm::load_motion_file(inputs[at].motion, instance, loaded_motion, camera_motion, &motion_warnings,
                                        error)) {
                std::fprintf(stderr, "[FAIL] cannot read motion '%s': %s\n", inputs[at].motion.c_str(), error.c_str());
                return 2;
            }
            motions.push_back(mmdm::the_value_of_a_loaded_motion(loaded_motion));
        } else {
            motions.push_back(mmdm::MotionValue());
        }
        //   两条实例不许叠在同一个位置上：叠在一起时"哪一份动了"在字节里看不出来。
        mmdm::InstanceTransform transform;
        transform.translation = mmdm::Vec3{2.5f * static_cast<float>(at), 0.0f, 0.0f};
        transforms.push_back(transform);
        bone_cells.push_back(std::to_string(instance.skeleton.bones.size()));
        vertex_cells.push_back(std::to_string(instance.vertices.size()));
    }

    std::unique_ptr<mmdm::PhysicsStepper> stepper;
    int substeps = 1;
    double step_seconds = mmdm::SkeletonEvaluator::kStepSecondsAuto;
    std::string profile_label;
    if (profile != "none") {
        const mmdm::PhysicsProfileLoad loaded = mmdm::resolve_physics_profile(profile);
        if (!loaded.ok()) {
            std::fprintf(stderr, "[FAIL] the profile '%s' does not load: %s\n", profile.c_str(),
                         loaded.errors.empty() ? "(no line)" : loaded.errors.front().c_str());
            return 2;
        }
        const mmdm::Vec3 gravity = loaded.declares_gravity ? loaded.gravity : mmdm::kDefaultGravity;
        const mmdm::ResolvedPhysicsInputs resolved =
            mmdm::resolve_physics_inputs(loaded.profile, loaded.profile.substeps, gravity);
        substeps = resolved.substeps;
        step_seconds = resolved.step_seconds;
        profile_label = loaded.profile.name;
        stepper = mmdm::make_bullet_physics_stepper(loaded.profile, gravity);
    }

    mmdm::SkeletonEvaluator evaluator(stepper.get(), substeps, profile_label, step_seconds);
    mmdm::PoseSet poses;
    std::vector<mmdm::EvaluationModelSource> models;
    for (std::size_t at = 0; at < assets.size(); at++) {
        mmdm::EvaluationModelSource row;
        row.asset = &assets[at];
        row.motion = &motions[at];
        row.transform = transforms[at];
        models.push_back(row);
    }
    const std::size_t model_count = models.size();
    std::vector<float> bones;
    std::vector<float> skinned;
    bones.reserve(static_cast<std::size_t>(frames) * model_count * 206 * 16);
    for (long long frame = start; frame < start + frames; frame++) {
        const auto before = std::chrono::steady_clock::now();
        evaluator.evaluate(models, poses, static_cast<mmdm::FrameIndex>(frame), mmdm::GestureOverride{},
                           wants_the_skin ? mmdm::SkeletonEvaluator::SkinTheModels::EveryModel
                                          : mmdm::SkeletonEvaluator::SkinTheModels::None);
        const auto after = std::chrono::steady_clock::now();
        if (timed) {
            const long long micros =
                static_cast<long long>(std::chrono::duration_cast<std::chrono::microseconds>(after - before).count());
            std::printf("TIME label=%s frame=%lld us=%lld\n", label.c_str(), frame, micros);
        }
        const std::vector<mmdm::ModelEvaluation> &results = evaluator.results();
        if (results.size() != model_count) {
            std::fprintf(stderr, "[FAIL] the evaluator answered %zu row(s) for %zu model(s)\n", results.size(),
                         model_count);
            return 2;
        }
        for (const mmdm::ModelEvaluation &row : results) {
            for (const mmdm::BonePose &bone : row.bones) {
                for (int component = 0; component < 16; component++)
                    bones.push_back(bone.world.m[component]);
            }
        }
        for (const mmdm::ModelEvaluation &row : results) {
            for (const mmdm::Vec3 &position : row.skinned_positions) {
                skinned.push_back(position.x);
                skinned.push_back(position.y);
                skinned.push_back(position.z);
            }
            for (const mmdm::Vec3 &normal : row.skinned_normals) {
                skinned.push_back(normal.x);
                skinned.push_back(normal.y);
                skinned.push_back(normal.z);
            }
        }
    }

    std::string write_error;
    if (!write_bytes(out_dir + "/" + label + ".bones.bin", bones, &write_error) ||
        !write_bytes(out_dir + "/" + label + ".skinned.bin", skinned, &write_error)) {
        std::fprintf(stderr, "[FAIL] %s\n", write_error.c_str());
        return 2;
    }

    std::vector<std::string> skins;
    std::vector<std::string> skinned_vertices;
    std::vector<std::string> runtime_builds;
    std::vector<std::string> pose_serials;
    const std::vector<mmdm::SkeletonEvaluator::ModelUsage> &usage = evaluator.model_usage();
    const std::vector<mmdm::ModelEvaluation> &results = evaluator.results();
    for (std::size_t at = 0; at < model_count; at++) {
        const mmdm::SkeletonEvaluator::ModelUsage row =
            at < usage.size() ? usage[at] : mmdm::SkeletonEvaluator::ModelUsage{};
        skins.push_back(std::to_string(row.skins));
        skinned_vertices.push_back(std::to_string(row.skinned_vertices));
        runtime_builds.push_back(std::to_string(row.runtime_builds));
        pose_serials.push_back(std::to_string(at < results.size() ? results[at].pose_serial : 0));
    }

    std::printf("SHAPE label=%s frames=%lld start=%lld models=%zu bones=%s vertices=%s\n", label.c_str(), frames, start,
                model_count, list_of(bone_cells).c_str(), list_of(vertex_cells).c_str());
    std::printf("ARM label=%s threads=%d resident=%d starts=%lld rounds=%lld jobs=%lld fk=%lld write_backs=%lld"
                " after_physics=%lld skins=%s skinned_vertices=%s runtime_builds=%s pose_serials=%s\n",
                label.c_str(), evaluator.model_threads(), evaluator.resident_model_threads(),
                evaluator.model_thread_starts(), evaluator.model_rounds(), evaluator.model_jobs(),
                evaluator.fk_passes(), evaluator.write_backs(), evaluator.after_physics_passes(),
                list_of(skins).c_str(), list_of(skinned_vertices).c_str(), list_of(runtime_builds).c_str(),
                list_of(pose_serials).c_str());
    const std::vector<mmdm::EvalWarning> &warnings = evaluator.warnings();
    for (std::size_t at = 0; at < warnings.size(); at++) {
        std::printf("WARN label=%s index=%zu code=%s message=%s\n", label.c_str(), at, warnings[at].code.c_str(),
                    mmdm::json::quote(warnings[at].message).c_str());
    }
    std::printf("WARNINGS label=%s count=%zu\n", label.c_str(), warnings.size());
    std::printf("BYTES label=%s bones_bytes=%zu skinned_bytes=%zu\n", label.c_str(), bones.size() * sizeof(float),
                skinned.size() * sizeof(float));
    return 0;
}