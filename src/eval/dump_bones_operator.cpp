// dump_bones 算子（票 04，plan §5 的名称与参数冻结）：
//
//   mmdm dump_bones --model <pmx> --motion <vmd> --start <f> --end <f> --output <file> --format json|csv
//                   [--profile <name>] [--substeps <N>]
//
// 产物：逐帧、逐骨骼的**世界矩阵**（4x4、行主序、MMD 左手系 —— ADR-0008，与 saba dump 的 --layout math、
// Blender 的 matrix_world 同一布局；平移在 3/7/11）。骨名用 PMX **原名**（UTF-8）。
//
//   --format json（默认）：JSONL，一行一个样本，字段 {"frame":N,"bone":"<名字>","idx":<序号>,"m":[16 个数]}，
//                        方便脚本消费与 oracle 比对（字段名与 saba_dump / compare_bone_dumps.py 一致）。
//   --format csv        ：表头 + 每行 frame,bone,idx,m00..m33（骨名按 RFC4180 需要时加引号）。
//
// --profile：给了名字/路径就**真的推进物理**（票 05 的 BulletPhysicsStepper），逐帧结果因此包含物理回写；
//            不给（默认 "none"）时仍用空实现（NullPhysicsStepper）并发出 eval.physics_not_advanced 警告，
//            也就是「纯 FK/IK 求值」这条既有契约（票 04 的 oracle 对账测试依赖它）。
// --substeps：给了 profile 时必须落在该 profile 的 substeps.allowed 里（步长是物理离散化的一部分，
//            允许集合之外的值会让结果无法与记录过的任何东西比较）。
//            票 29：不给 --profile 时它**没有效果**（没有 stepper，子步一步都不走；dump 出来的 JSONL/CSV
//            与不给 --substeps 逐位相同，只在那条 "physics_not_advanced" 的 WARN 文字里带个数）。于是本算子
//            **声明**这个适用域（op.flag_scope_error，表在 src/core/flag_scope.cpp），由唯一的入口
//            mmdm::run_operator() 在 execute 之前拦成"拒绝 + 一行点名"。
//            票 06：这段声明原来只写在 CLI 前端（mmdm_eval 当时不能反向依赖 mmdm_report），于是**从 Python
//            的 execute_operator 调用时被静默忽略**（实测：ok=true、产物与不给 --substeps 逐位相同）；
//            表搬进 mmdm_core 之后声明跟着算子走，CLI 与 Python 得到同一个拒绝。
//
// 日志约定：进度/统计走 stdout 的 [INFO]/[WARN]/[OK] 行（CLI 统一打印 log）；失败行同时写 stderr，
// 与 src/io/inspect_operator.cpp 的约定一致（出错的运行必须在 stderr 留话）。
#include "core/flag_scope.h"   // 票 06：flag 适用域表在 mmdm_core（声明贴在本算子的工厂里）
#include "eval/skeleton_evaluator.h"

#include "io/json_writer.h"
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "operators/registry.h"
#include "physics/physics_profile.h"
#include "physics/physics_stepper_impl.h"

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

// RFC4180：含逗号/引号/换行的字段加引号，内部引号翻倍。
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
    op.summary = "evaluate a model with a motion and dump per-frame bone world matrices (JSONL or CSV)";
    op.params = {
        {"model", true, true, "PMX/PMD file to read"},
        {"motion", false, true, "VMD motion file to read (optional; without it the model stays at its rest pose)"},
        {"start", false, true, "first frame to simulate from (default 0); the physics world is REBUILT at this frame (velocities start from zero), so this means 'start simulating here', NOT 'clip out a range' -- to clip, bake/evaluate 0..end and cut afterwards"},
        {"end", false, true, "last frame to dump (default: the motion's last keyframe)"},
        {"output", true, true, "output file (JSONL for --format json, CSV for --format csv)"},
        {"format", false, true, "json (default) or csv"},
        {"profile", false, true,
         "physics profile name or path; giving it advances physics (bullets' rigid bodies/joints drive the "
         "physics bones). Omit it for the FK/IK-only evaluation (null physics stepper)"},
        {"substeps", false, true,
         "physics substeps per frame (default 1); requires --profile (giving it without a profile is refused with "
         "rc=2: there is no stepper, so no substep would be taken and the dump would be byte-identical), and with "
         "--profile it must be one of that profile's allowed values"},
        {"vertices", false, true,
         "optional: also dump per-frame skinned vertices as JSONL ({\"frame\":N,\"count\":V,\"v\":[[x,y,z],...]})"},
    };
    // 票 06：算子在注册时**声明**自己接受哪些 flag（表在 src/core/flag_scope.cpp，唯一一份实现）。
    // 声明非空 => run_operator() 在 execute 之前拒绝（ok=false + 一行 [FAIL]，execute 一次都不跑），
    // 所以 CLI（rc=2）与 Python（同样的点名文本）走的是同一个判定。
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

        int substeps = 1;
        if (const auto it = params.find("substeps"); it != params.end() && !it->second.empty()) {
            long long value = 0;
            if (!parse_int(it->second, value) || value < 1 || value > 1024) {
                return fail("--substeps must be an integer in [1, 1024], got '" + it->second + "'");
            }
            substeps = static_cast<int>(value);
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

        // 读入期的警告（含「动作里有多少轨道其实没作用于本模型」）如实带出来。
        for (const SceneWarning& warning : model.warnings) {
            result.log.push_back(log_line(LogLevel::Warn, warning.code + ": " + warning.message));
        }

        Scene scene;
        scene.models.push_back(model);
        scene.timeline.start = static_cast<FrameIndex>(start);
        scene.timeline.end = static_cast<FrameIndex>(end);
        scene.timeline.fps = kTimelineFPS;

        // ---- 物理接缝（票 05）----
        // 给了 --profile 就用真的 BulletPhysicsStepper；不给就保留票 04 的「纯 FK/IK + 空物理」契约
        // （那个分支会由求值器发出 eval.physics_not_advanced 警告，oracle 对账测试依赖它）。
        std::unique_ptr<PhysicsStepper> owned_stepper;
        PhysicsStepper* stepper = nullptr;
        std::string profile_label = profile;
        if (profile != "none") {
            PhysicsProfileLoad loaded = resolve_physics_profile(profile);
            for (const std::string& line : loaded.log) result.log.push_back(line);
            if (!loaded.ok()) {
                for (const std::string& error : loaded.errors) result.log.push_back(log_line(LogLevel::Fail, error));
                result.ok = false;   // 非零退出码：profile 读不进来时绝不能假装求值成功
                return result;
            }
            if (!loaded.profile.allows_substeps(substeps)) {
                return fail("--substeps " + std::to_string(substeps) + " is not allowed by the profile '" +
                            loaded.profile.name + "' (allowed " + loaded.profile.allowed_substeps_text() +
                            "): the substep count is the physical discretisation, so a value outside the profile "
                            "would make the result incomparable with anything recorded; edit the profile instead");
            }
            profile_label = loaded.profile.name;
            owned_stepper = make_bullet_physics_stepper(loaded.profile);
            stepper = owned_stepper.get();
            char physics_summary[512];
            std::snprintf(physics_summary, sizeof(physics_summary),
                          "physics: profile '%s' (%s), %d substep(s), step_seconds=%.10g -> rigid bodies and joints "
                          "are advanced and the physics bones are written back",
                          loaded.profile.name.c_str(), loaded.profile.origin_name(), substeps,
                          loaded.profile.step_seconds(substeps));
            result.log.push_back(log_line(LogLevel::Info, physics_summary));
        }

        SkeletonEvaluator evaluator(stepper, substeps, profile_label);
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
