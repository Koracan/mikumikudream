//            允许集合之外的值会让结果无法与记录过的任何东西比较）。
// 与 src/io/inspect_operator.cpp 的约定一致（出错的运行必须在 stderr 留话）。
#include "core/flag_scope.h"
#include "eval/skeleton_evaluator.h"

#include "io/json_writer.h"
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "operators/registry.h"
#include "physics/physics_inputs.h"
#include "physics/physics_profile.h"
#include "physics/physics_stepper_factory.h"

#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <memory>
#include <string>
#include <vector>

namespace mmdm {
namespace {

OperatorResult fail(const std::string& message) {
    OperatorResult result;
    result.ok = false;
    const std::string line = log_line(LogLevel::Fail, message);
    result.log.push_back(line);
    std::cerr << line << std::endl;
    return result;
}

bool parse_int(const std::string& text, long long& out) {
    if (text.empty()) return false;
    char* end = nullptr;
    const long long value = std::strtoll(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0') return false;
    out = value;
    return true;
}

std::string jmatrix(const Mat4& m) {
    std::string out = "[";
    for (int i = 0; i < 16; i++) {
        if (i != 0) out += ",";
        out += json::number(m.m[i]);
    }
    out += "]";
    return out;
}

std::string csv_field(const std::string& value) {
    bool needs_quote = false;
    for (char c : value) {
        if (c == ',' || c == '"' || c == '\n' || c == '\r') needs_quote = true;
    }
    if (!needs_quote) return value;
    std::string out = "\"";
    for (char c : value) {
        if (c == '"') out += "\"\"";
        else out.push_back(c);
    }
    out += "\"";
    return out;
}

std::string csv_header() {
    std::string out = "frame,bone,idx";
    for (int row = 0; row < 4; row++) {
        for (int col = 0; col < 4; col++) {
            char buffer[16];
            std::snprintf(buffer, sizeof(buffer), ",m%d%d", row, col);
            out += buffer;
        }
    }
    return out;
}

std::string csv_matrix(const Mat4& m) {
    std::string out;
    for (int i = 0; i < 16; i++) {
        out += ",";
        out += json::number(m.m[i]);
    }
    return out;
}

}  // namespace

Operator make_dump_bones_operator() {
    Operator op;
    op.name = "dump_bones";
    op.summary = "play a model through a motion and write every bone's world matrix for every frame (JSONL or CSV)";
    op.params = {
        {"model", true, true, "PMX/PMD file to read"},
        {"motion", false, true, "VMD motion file to read (optional; without it the model stays at its rest pose)"},
        {"start", false, true,
         "first frame to simulate from (default 0): the physics world is seeded for this frame and this frame then advances its "
         "substeps like every other visible frame, so it means start simulating here, not clip out a range -- to clip, evaluate "
         "0..end and cut afterwards. How it is seeded depends on the pre-roll: with the pre-roll on, the world is seeded at the "
         "modeling rest pose, eased to this frame's animated pose and held for the profile's hold steps; with it off (0,0), the "
         "world is built straight from this frame's pose with zero velocities"},
        {"end", false, true, "last frame to write (default: the motion's last key)"},
        {"output", true, true, "output file (JSONL for --format json, CSV for --format csv)"},
        {"format", false, true, "json (default) or csv"},
        {"profile", false, true,
         "physics profile name or path; with it the rigid bodies and joints are advanced and the physics bones are written back, without it the model is evaluated with FK/IK only"},
        {"substeps", false, true,
         "physics substeps per frame (default: the profile's own default -- the substep count is the physical "
         "discretisation, so every entry point has to take the same one from the same profile); needs a physics "
         "profile, and the value must be one that profile allows"},
        {"vertices", false, true,
         "optional: also dump per-frame skinned vertices as JSONL ({\"frame\":N,\"count\":V,\"v\":[[x,y,z],...]})"},
    };
    op.flag_scope_error = dump_bones_flag_scope_error;
    op.execute = [](const Params& params) -> OperatorResult {
        OperatorResult result;

        const auto model_param = params.find("model");
        if (model_param == params.end() || model_param->second.empty()) {
            return fail("dump_bones requires --model <pmx>");
        }
        const auto output_param = params.find("output");
        if (output_param == params.end() || output_param->second.empty()) {
            return fail("dump_bones requires --output <file>");
        }

        std::string format = "json";
        if (const auto it = params.find("format"); it != params.end() && !it->second.empty()) format = it->second;
        if (format != "json" && format != "csv") {
            return fail("unknown --format '" + format + "': expected json or csv");
        }

        // N 的默认不是这里的常量：不给 --substeps 时它取 profile 自己的默认（下面加载 profile 之后），
        // 否则同一份 profile 在 dump_bones 与 bake/GUI 上是两个物理离散化。
        int substeps = 1;
        bool substeps_given = false;
        if (const auto it = params.find("substeps"); it != params.end() && !it->second.empty()) {
            long long value = 0;
            if (!parse_int(it->second, value) || value < 1 || value > 1024) {
                return fail("--substeps must be an integer in [1, 1024], got '" + it->second + "'");
            }
            substeps = static_cast<int>(value);
            substeps_given = true;
        }
        std::string profile = "none";
        if (const auto it = params.find("profile"); it != params.end() && !it->second.empty()) profile = it->second;
        std::string vertices_path;
        if (const auto it = params.find("vertices"); it != params.end() && !it->second.empty()) {
            vertices_path = it->second;
        }

        ModelInstance model;
        std::string error;
        LoadStats load_stats;
        if (!load_model_file(model_param->second, model, error, &load_stats)) {
            return fail("cannot read model '" + model_param->second + "': " + error);
        }

        Motion camera_motion;
        bool has_motion = false;
        std::string motion_path;
        MotionLoadStats motion_stats;
        if (const auto it = params.find("motion"); it != params.end() && !it->second.empty()) {
            motion_path = it->second;
            if (!load_motion_file(motion_path, model, camera_motion, error, &motion_stats)) {
                return fail("cannot read motion '" + motion_path + "': " + error);
            }
            has_motion = true;
        }

        long long start = 0;
        long long end = has_motion ? static_cast<long long>(model.motion.max_frame) : 0;
        if (const auto it = params.find("start"); it != params.end() && !it->second.empty()) {
            if (!parse_int(it->second, start)) return fail("--start must be an integer, got '" + it->second + "'");
        }
        if (const auto it = params.find("end"); it != params.end() && !it->second.empty()) {
            if (!parse_int(it->second, end)) return fail("--end must be an integer, got '" + it->second + "'");
        }
        if (start < 0 || end < 0) return fail("--start/--end must not be negative");
        if (end < start) return fail("--end (" + std::to_string(end) + ") is before --start (" + std::to_string(start) + ")");

        const std::size_t bone_count = model.skeleton.bones.size();
        const std::size_t frame_count = static_cast<std::size_t>(end - start + 1);
        char summary[640];
        std::snprintf(summary, sizeof(summary),
                      "evaluating model '%s' (%zu bones) frames %lld..%lld (%zu frames)%s", model.name.c_str(),
                      bone_count, start, end, frame_count, has_motion ? "" : " with no motion (rest pose + no IK keys)");
        result.log.push_back(log_line(LogLevel::Info, summary));
        if (has_motion) {
            std::snprintf(summary, sizeof(summary), "motion file '%s' parsed in %.1f ms | camera keyframes %zu",
                          motion_path.c_str(), motion_stats.total_ms(), camera_motion.camera_keyframes.size());
            result.log.push_back(log_line(LogLevel::Info, summary));
        }

        for (const SceneWarning& warning : model.warnings) {
            result.log.push_back(log_line(LogLevel::Warn, warning.code + ": " + warning.message));
        }

        Scene scene;
        scene.models.push_back(model);
        scene.timeline.start = static_cast<FrameIndex>(start);
        scene.timeline.end = static_cast<FrameIndex>(end);
        scene.timeline.fps = kTimelineFPS;

        std::unique_ptr<PhysicsStepper> owned_stepper;
        PhysicsStepper* stepper = nullptr;
        std::string profile_label = profile;
        ResolvedPhysicsInputs inputs = resolve_physics_inputs_without_physics(substeps);
        if (profile != "none") {
            PhysicsProfileLoad loaded = resolve_physics_profile(profile);
            for (const std::string& line : loaded.log) result.log.push_back(line);
            if (!loaded.ok()) {
                for (const std::string& error : loaded.errors) result.log.push_back(log_line(LogLevel::Fail, error));
                result.ok = false;   // 非零退出码：profile 读不进来时绝不能假装求值成功
                return result;
            }
            if (!substeps_given) substeps = loaded.profile.substeps;   // 没点名 ⇒ profile 自己的默认
            if (!loaded.profile.allows_substeps(substeps)) {
                return fail("--substeps " + std::to_string(substeps) + " is not allowed by the profile '" +
                            loaded.profile.name + "' (allowed " + loaded.profile.allowed_substeps_text() +
                            "): the substep count is the physical discretisation, so a value outside the profile "
                            "would make the result incomparable with anything recorded; edit the profile instead");
            }
            profile_label = loaded.profile.name;
            inputs = resolve_physics_inputs(loaded.profile, substeps);
            owned_stepper = make_bullet_physics_stepper(loaded.profile);
            stepper = owned_stepper.get();
            char physics_summary[512];
            std::snprintf(physics_summary, sizeof(physics_summary),
                          "physics: profile '%s' (%s), %d substep(s), step_seconds=%.10g -> rigid bodies and joints "
                          "are advanced and the physics bones are written back",
                          loaded.profile.name.c_str(), loaded.profile.origin_name(), inputs.substeps,
                          inputs.step_seconds);
            result.log.push_back(log_line(LogLevel::Info, physics_summary));
        }

        SkeletonEvaluator evaluator(stepper, inputs.substeps, profile_label, inputs.step_seconds);
        std::string buffer;
        buffer.reserve(static_cast<std::size_t>(frame_count * bone_count) * 160);
        std::string vertex_buffer;
        if (format == "csv") {
            buffer += csv_header();
            buffer += "\n";
        }
        for (long long frame = start; frame <= end; frame++) {
            evaluator.evaluate(scene, static_cast<FrameIndex>(frame));
            const std::vector<BonePose>& bones = evaluator.results().front().bones;
            for (std::size_t i = 0; i < bones.size(); i++) {
                const std::string& name = scene.models[0].skeleton.bones[i].name;
                if (format == "json") {
                    buffer += "{\"frame\":";
                    buffer += json::integer(frame);
                    buffer += ",\"bone\":";
                    buffer += json::quote(name);
                    buffer += ",\"idx\":";
                    buffer += json::integer(static_cast<long long>(i));
                    buffer += ",\"m\":";
                    buffer += jmatrix(bones[i].world);
                    buffer += "}\n";
                } else {
                    buffer += json::integer(frame);
                    buffer += ",";
                    buffer += csv_field(name);
                    buffer += ",";
                    buffer += json::integer(static_cast<long long>(i));
                    buffer += csv_matrix(bones[i].world);
                    buffer += "\n";
                }
            }
            if (!vertices_path.empty()) {
                evaluator.skin(scene, 0);
                const std::vector<Vec3>& positions = evaluator.results().front().skinned_positions;
                vertex_buffer += "{\"frame\":";
                vertex_buffer += json::integer(frame);
                vertex_buffer += ",\"count\":";
                vertex_buffer += json::integer(static_cast<long long>(positions.size()));
                vertex_buffer += ",\"v\":[";
                for (std::size_t v = 0; v < positions.size(); v++) {
                    if (v != 0) vertex_buffer += ",";
                    vertex_buffer += "[";
                    vertex_buffer += json::number(positions[v].x);
                    vertex_buffer += ",";
                    vertex_buffer += json::number(positions[v].y);
                    vertex_buffer += ",";
                    vertex_buffer += json::number(positions[v].z);
                    vertex_buffer += "]";
                }
                vertex_buffer += "]}\n";
            }
        }

        {
            std::ofstream out(output_param->second, std::ios::binary | std::ios::trunc);
            if (!out) return fail("cannot open output file '" + output_param->second + "' for writing");
            out.write(buffer.data(), static_cast<std::streamsize>(buffer.size()));
            out.flush();
            if (!out) return fail("failed to write output file '" + output_param->second + "'");
        }
        if (!vertices_path.empty()) {
            std::ofstream out(vertices_path, std::ios::binary | std::ios::trunc);
            if (!out) return fail("cannot open vertices output file '" + vertices_path + "' for writing");
            out.write(vertex_buffer.data(), static_cast<std::streamsize>(vertex_buffer.size()));
            out.flush();
            if (!out) return fail("failed to write vertices output file '" + vertices_path + "'");
            std::snprintf(summary, sizeof(summary), "wrote %zu skinned vertex frames to %s", frame_count,
                          vertices_path.c_str());
            result.log.push_back(log_line(LogLevel::Info, summary));
        }

        for (const EvalWarning& warning : evaluator.warnings()) {
            result.log.push_back(log_line(LogLevel::Warn, warning.code + ": " + warning.message));
        }

        const std::size_t sample_count = frame_count * bone_count;
        std::snprintf(summary, sizeof(summary),
                      "wrote %zu samples (%zu frames x %zu bones) to %s as %s (%zu bytes)", sample_count,
                      frame_count, bone_count, output_param->second.c_str(), format.c_str(), buffer.size());
        result.log.push_back(log_line(LogLevel::Info, summary));
        std::snprintf(summary, sizeof(summary), "dump_bones (read %.1f ms, %zu bones)", load_stats.total_ms(), bone_count);
        result.log.push_back(log_line(LogLevel::Ok, summary));
        result.ok = true;
        return result;
    };
    return op;
}

}  // namespace mmdm

namespace {
const bool k_dump_bones_registered = mmdm::add_operator(mmdm::make_dump_bones_operator());
}  // namespace
