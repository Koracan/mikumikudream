// eval_probe 算子（票 11，**自检用**，不是 plan §5 的公开算子名；与 physics_probe 同一路数）：
//
//   mmdm eval_probe --model <pmx> [--motion <vmd>] [--profile stable] [--substeps 2]
//                   [--start 0] [--frames 30] [--output <json>]
//                   [--shift-compare 0] [--corrupt-rest 0]
//
// 它回答的正是票 11 的验收问题（plan §7 的唯一测试缝是 CLI，所以判定必须能从命令行复现）：
//   ① **求值幂等性**：同一个 Scene 从同一个起始帧连跑两次，逐帧骨骼世界矩阵**逐位相同**。
//      第二遍分两种：用**全新**的物理步进器（专门隔离「静置数据被物理改写」这一条 —— 全新世界
//      必须重放出一模一样的结果），以及复用同一个步进器（这条要求物理世界在帧回退时被重建）。
//   ② **静置数据未被改写**：跑完之后逐位比对每一根骨的 Bone::origin。
//   ③ **姿态通道真的在动**：每帧都发布、恒等对齐，且姿态位置与**静置**世界位置确实不同。
//   ④ **模式 0（跟随骨骼）跟随的是动画姿态**：刚体位移 == 宿主动画骨的位移（宿主刚体偏移为 0 的那些）。
//   ⑤ **物理写回同一帧生效**：模式 1/2 的骨骼，求值看到的世界位置 == 物理报告的位置。
//
// 两个**反证开关**（没有它们，「检查通过」只是一句空话 —— 见 plan §11 的教训「验证工具本身也会骗人」）：
//   --shift-compare K>0  故意拿第一遍的第 i 帧与第二遍的第 i+K 帧比 → 比较器必须报出差异（检查会 FAIL）；
//   --corrupt-rest 1     刻意在产线之外改写一根骨的 origin（+1）→ 「静置未变」这条必须 FAIL。
#include "eval/skeleton_evaluator.h"

#include "eval/skinning.h"
#include "io/json_writer.h"
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "operators/registry.h"
#include "physics/physics_profile.h"
#include "physics/physics_stepper_impl.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <memory>
#include <string>
#include <vector>

namespace mmdm {
namespace {

double abs_of(double value) { return value < 0.0 ? -value : value; }
double max_of(double a, double b) { return a > b ? a : b; }

double matrix_distance(const Mat4& a, const Mat4& b) {
    double worst = 0.0;
    for (int i = 0; i < 16; i++) {
        worst = max_of(worst, abs_of(static_cast<double>(a.m[i]) - static_cast<double>(b.m[i])));
    }
    return worst;
}

double vec_distance(const Vec3& a, const Vec3& b) {
    const double dx = static_cast<double>(a.x) - b.x;
    const double dy = static_cast<double>(a.y) - b.y;
    const double dz = static_cast<double>(a.z) - b.z;
    return std::sqrt(dx * dx + dy * dy + dz * dz);
}

Vec3 translation_of(const Mat4& m) { return Vec3{m.m[3], m.m[7], m.m[11]}; }

// 静置姿态的世界位置（只用 Bone::origin 的层级，与求值无关）：姿态通道「确实在动」的对照。
std::vector<Vec3> rest_world_positions(const DeformSkeleton& skeleton) {
    const std::size_t count = skeleton.bones.size();
    std::vector<BoneIndex> parent(count, -1);
    for (std::size_t i = 0; i < count; i++) {
        const BoneIndex p = skeleton.bones[i].parent;
        if (p >= 0 && static_cast<std::size_t>(p) < count && static_cast<std::size_t>(p) != i) parent[i] = p;
    }
    std::vector<Vec3> out(count);
    std::vector<char> done(count, 0);
    for (std::size_t i = 0; i < count; i++) {
        std::vector<std::size_t> pending;
        std::size_t walk = i;
        std::size_t steps = 0;
        while (!done[walk] && steps++ <= count) {
            pending.push_back(walk);
            const BoneIndex p = parent[walk];
            if (p < 0) break;   // 根：其世界位置就是自己的 origin
            walk = static_cast<std::size_t>(p);
        }
        for (std::size_t k = pending.size(); k-- > 0;) {
            const std::size_t index = pending[k];
            const BoneIndex p = parent[index];
            // PMX 的 Bone::origin 是**绝对**模型坐标：静置局部偏移是 origin - parent_origin，
            // 沿层级累加之后正好回到 origin 本身（与 Runtime 的 initial_translate 同义）。
            const Vec3 parent_position =
                (p >= 0 && done[static_cast<std::size_t>(p)]) ? out[static_cast<std::size_t>(p)] : Vec3{};
            const Vec3 parent_origin =
                (p >= 0 && static_cast<std::size_t>(p) < count) ? skeleton.bones[static_cast<std::size_t>(p)].origin
                                                               : Vec3{};
            out[index] = parent_position + (skeleton.bones[index].origin - parent_origin);
            done[index] = 1;
        }
    }
    return out;
}

// 静置（bind）世界矩阵：旋转恒为单位，平移沿层级累加（与 SkeletonEvaluator::skin 里的 bind 姿态同义）。
std::vector<Mat4> rest_world_matrices(const DeformSkeleton& skeleton) {
    const std::size_t count = skeleton.bones.size();
    std::vector<Mat4> out(count);
    std::vector<char> done(count, 0);
    for (std::size_t i = 0; i < count; i++) {
        std::vector<std::size_t> pending;
        std::size_t walk = i;
        std::size_t steps = 0;
        while (!done[walk] && steps++ <= count) {
            pending.push_back(walk);
            const BoneIndex p = skeleton.bones[walk].parent;
            if (p < 0 || static_cast<std::size_t>(p) >= count || static_cast<std::size_t>(p) == walk) break;
            walk = static_cast<std::size_t>(p);
        }
        for (std::size_t k = pending.size(); k-- > 0;) {
            const std::size_t index = pending[k];
            const BoneIndex p = skeleton.bones[index].parent;
            const Mat4 parent_world =
                (p >= 0 && static_cast<std::size_t>(p) < count && done[static_cast<std::size_t>(p)])
                    ? out[static_cast<std::size_t>(p)]
                    : Mat4{};
            const Vec3 parent_origin =
                (p >= 0 && static_cast<std::size_t>(p) < count) ? skeleton.bones[static_cast<std::size_t>(p)].origin
                                                               : Vec3{};
            // 静置局部偏移 = origin - parent_origin（PMX 的 origin 是绝对坐标），累加后 bind_world[i] = T(origin_i)。
            out[index] = mat4_mul(parent_world,
                                  mat4_from_trs(skeleton.bones[index].origin - parent_origin, Quat{}));
            done[index] = 1;
        }
    }
    return out;
}

bool parse_int(const std::string& text, long long& out) {
    if (text.empty()) return false;
    char* end = nullptr;
    const long long value = std::strtoll(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0') return false;
    out = value;
    return true;
}

bool parse_bool(const std::string& text, bool& out) {
    if (text == "1" || text == "true" || text == "yes" || text == "on") {
        out = true;
        return true;
    }
    if (text == "0" || text == "false" || text == "no" || text == "off") {
        out = false;
        return true;
    }
    return false;
}

struct FrameSample {
    std::vector<Mat4> worlds;                  // 求值看到的逐骨世界矩阵
    std::vector<PhysicsBodySample> bodies;     // 物理世界里的刚体
    std::vector<PhysicsBonePose> physics_bones;  // 物理报告的逐骨姿态
    FrameIndex pose_frame = -1;                // 本帧结束时姿态通道属于哪一帧
    std::vector<Vec3> pose_positions;          // 本帧结束时姿态通道里的世界位置（逐骨）
};

struct CompareResult {
    int samples = 0;
    int differing = 0;
    double worst = 0.0;
};

CompareResult compare_passes(const std::vector<FrameSample>& a, const std::vector<FrameSample>& b, int frame_shift) {
    CompareResult result;
    for (std::size_t i = 0; i < a.size(); i++) {
        const long long j = static_cast<long long>(i) + frame_shift;
        if (j < 0 || static_cast<std::size_t>(j) >= b.size()) continue;
        const std::size_t bones = a[i].worlds.size() < b[static_cast<std::size_t>(j)].worlds.size()
                                      ? a[i].worlds.size()
                                      : b[static_cast<std::size_t>(j)].worlds.size();
        for (std::size_t k = 0; k < bones; k++) {
            ++result.samples;
            const double d = matrix_distance(a[i].worlds[k], b[static_cast<std::size_t>(j)].worlds[k]);
            if (d != 0.0) ++result.differing;
            result.worst = max_of(result.worst, d);
        }
    }
    return result;
}

void run_pass(Scene& scene, SkeletonEvaluator& evaluator, BulletPhysicsStepper& stepper, int start, int frames,
              std::vector<FrameSample>& out) {
    for (int i = 0; i < frames; i++) {
        evaluator.evaluate(scene, static_cast<FrameIndex>(start + i));
        FrameSample sample;
        for (const BonePose& pose : evaluator.results().front().bones) sample.worlds.push_back(pose.world);
        stepper.current_body_samples(sample.bodies);
        sample.physics_bones = stepper.report().bones;
        const PoseChannel& channel = scene.models[0].pose;
        sample.pose_frame = channel.frame;
        for (const BonePoseSample& bone : channel.bones) sample.pose_positions.push_back(bone.position);
        out.push_back(std::move(sample));
    }
}

bool has_warning(const std::vector<std::string>& warnings, const std::string& needle) {
    for (const std::string& line : warnings) {
        if (line.find(needle) != std::string::npos) return true;
    }
    return false;
}

struct Check {
    std::string name;
    bool ok = true;
    std::string detail;
};

struct FollowReport {
    std::size_t body = 0;
    std::string body_name;
    int bone = -1;
    std::string bone_name;
    double body_delta = 0.0;
    double bone_delta = 0.0;
    double mismatch = 0.0;
    double offset_translation = 0.0;
    bool asserted = false;
};

struct WritebackReport {
    std::string body_name;
    std::string bone_name;
    std::string mode;
    double worst_distance = 0.0;
};

std::string jchecks(const std::vector<Check>& checks) {
    std::string out = "[";
    for (std::size_t i = 0; i < checks.size(); i++) {
        if (i != 0) out += ",";
        out += "{\"name\":" + json::quote(checks[i].name) + ",\"ok\":" + std::string(checks[i].ok ? "true" : "false") +
               ",\"detail\":" + json::quote(checks[i].detail) + "}";
    }
    out += "]";
    return out;
}

}  // namespace

Operator make_eval_probe_operator() {
    Operator op;
    op.name = "eval_probe";
    op.summary =
        "self-check (ticket 11): evaluation idempotence, rest-data immutability, pose channel, mode-0 follow, "
        "same-frame physics writeback";
    op.params = {
        {"model", true, true, "PMX/PMD file to read"},
        {"motion", false, true, "VMD motion file (optional; without it there is nothing to follow)"},
        {"profile", false, true, "physics profile name or path (default: stable)"},
        {"substeps", false, true, "physics substeps per frame (default: the profile's default)"},
        {"start", false, true, "first frame of a pass (default 0)"},
        {"frames", false, true, "how many frames each pass evaluates (default 30)"},
        {"output", false, true, "write the JSON result to this path"},
        {"shift_compare", false, true,
         "self-check knob: compare pass-1 frame i against pass-2 frame i+K instead of i (K>0 must FAIL; proves "
         "the comparator is not vacuous)"},
        {"corrupt_rest", false, true,
         "self-check knob: deliberately bump one rest origin by +1 after the passes (must make the 'rest "
         "unchanged' check FAIL; proves that check is not vacuous)"},
    };
    op.execute = [](const Params& params) -> OperatorResult {
        std::vector<std::string> log;
        const auto fail = [&log](const std::string& message) {
            const std::string line = log_line(LogLevel::Fail, message);
            log.push_back(line);
            std::fprintf(stderr, "%s\n", line.c_str());   // 失败必须在 stderr 留话（与 dump_bones 同一约定）
            return OperatorResult{false, log};
        };

        const auto model_param = params.find("model");
        if (model_param == params.end() || model_param->second.empty()) {
            return fail("eval_probe requires --model <pmx>");
        }

        long long start = 0;
        if (const auto it = params.find("start"); it != params.end() && !it->second.empty()) {
            if (!parse_int(it->second, start)) return fail("--start must be an integer, got '" + it->second + "'");
        }
        long long frames = 30;
        if (const auto it = params.find("frames"); it != params.end() && !it->second.empty()) {
            if (!parse_int(it->second, frames) || frames < 1) {
                return fail("--frames must be a positive integer, got '" + it->second + "'");
            }
        }
        long long shift_compare = 0;
        if (const auto it = params.find("shift_compare"); it != params.end() && !it->second.empty()) {
            if (!parse_int(it->second, shift_compare) || shift_compare < 0) {
                return fail("--shift_compare must be a non-negative integer, got '" + it->second + "'");
            }
        }
        bool corrupt_rest = false;
        if (const auto it = params.find("corrupt_rest"); it != params.end() && !it->second.empty()) {
            if (!parse_bool(it->second, corrupt_rest)) return fail("--corrupt_rest must be 1/0");
        }

        std::string profile_request = "stable";
        if (const auto it = params.find("profile"); it != params.end() && !it->second.empty()) {
            profile_request = it->second;
        }
        PhysicsProfileLoad loaded = resolve_physics_profile(profile_request);
        for (const std::string& line : loaded.log) log.push_back(line);
        if (!loaded.ok()) {
            for (const std::string& error : loaded.errors) log.push_back(log_line(LogLevel::Fail, error));
            return {false, log};
        }
        const PhysicsProfile& profile = loaded.profile;
        int substeps = profile.substeps;
        if (const auto it = params.find("substeps"); it != params.end() && !it->second.empty()) {
            long long value = 0;
            if (!parse_int(it->second, value)) return fail("--substeps must be an integer, got '" + it->second + "'");
            substeps = static_cast<int>(value);
            if (!profile.allows_substeps(substeps)) {
                return fail("--substeps " + std::to_string(substeps) + " is not allowed by the profile '" +
                            profile.name + "' (allowed " + profile.allowed_substeps_text() +
                            "): the substep count is the physical discretisation, so a value outside the profile "
                            "would make the result incomparable with anything recorded");
            }
        }

        ModelInstance model;
        std::string error;
        LoadStats load_stats;
        if (!load_model_file(model_param->second, model, error, &load_stats)) {
            return fail("cannot read model '" + model_param->second + "': " + error);
        }
        Motion camera_motion;
        std::string motion_path;
        MotionLoadStats motion_stats;
        if (const auto it = params.find("motion"); it != params.end() && !it->second.empty()) {
            motion_path = it->second;
            if (!load_motion_file(motion_path, model, camera_motion, error, &motion_stats)) {
                return fail("cannot read motion '" + motion_path + "': " + error);
            }
        }

        Scene scene;
        scene.models.push_back(std::move(model));
        ModelInstance& instance = scene.models[0];
        const std::size_t bone_count = instance.skeleton.bones.size();
        const std::vector<Vec3> rest_positions = rest_world_positions(instance.skeleton);

        char summary[512];
        std::snprintf(summary, sizeof(summary),
                      "eval_probe: model=%s (%zu bones, %zu rigid bodies) motion=%s frames=%lld..%lld substeps=%d "
                      "profile=%s step_seconds=%.10g",
                      instance.name.c_str(), bone_count, instance.rigid_bodies.size(),
                      motion_path.empty() ? "(none)" : motion_path.c_str(), start, start + frames - 1, substeps,
                      profile.name.c_str(), profile.step_seconds(substeps));
        log.push_back(log_line(LogLevel::Info, summary));
        if (motion_path.empty()) {
            log.push_back(log_line(LogLevel::Warn,
                                   "eval_probe was given no --motion: the pose channel is published but no bone "
                                   "moves, so 'mode-0 follow' has nothing to follow and its numbers are 0 by "
                                   "construction"));
        }

        // 模式 0（跟随骨骼）刚体：宿主骨 + 刚体相对静置骨骼的偏移（偏移平移为 0 时，刚体位移必须逐位等于
        // 动画骨位移 —— 这条是等式，不是上界）。
        struct FollowBinding {
            std::size_t body = 0;
            int bone = -1;
            double offset_translation = 0.0;
        };
        std::vector<FollowBinding> follow;
        for (std::size_t i = 0; i < instance.rigid_bodies.size(); i++) {
            const RigidBody& rb = instance.rigid_bodies[i];
            if (rb.mode != RigidBodyMode::FollowBone) continue;
            FollowBinding binding;
            binding.body = i;
            binding.bone = rb.bone;
            if (rb.bone >= 0 && static_cast<std::size_t>(rb.bone) < bone_count) {
                binding.offset_translation = vec_distance(rb.origin, instance.skeleton.bones[rb.bone].origin);
            }
            follow.push_back(binding);
        }
        std::vector<std::size_t> physics_bones;   // 模式 1/2 的宿主骨
        for (const RigidBody& rb : instance.rigid_bodies) {
            if (rb.mode != RigidBodyMode::Physics && rb.mode != RigidBodyMode::PhysicsAndBone) continue;
            if (rb.bone < 0 || static_cast<std::size_t>(rb.bone) >= bone_count) continue;
            physics_bones.push_back(static_cast<std::size_t>(rb.bone));
        }

        // ---- 第一遍 ----
        std::vector<Vec3> rest_before;
        for (const Bone& bone : instance.skeleton.bones) rest_before.push_back(bone.origin);

        auto stepper_a = make_bullet_physics_stepper(profile);
        BulletPhysicsStepper* bullets_a = dynamic_cast<BulletPhysicsStepper*>(stepper_a.get());
        if (bullets_a == nullptr) return fail("internal error: the profile did not produce a BulletPhysicsStepper");
        SkeletonEvaluator evaluator_a(bullets_a, substeps, profile.name);   // bind 快照在这一遍里被抓
        std::vector<FrameSample> pass1;
        run_pass(scene, evaluator_a, *bullets_a, static_cast<int>(start), static_cast<int>(frames), pass1);

        // 姿态通道是否每帧都发布、是否真的与静置不同
        bool published_every_frame = true;
        double pose_vs_rest = 0.0;
        long long pose_worst_frame = -1;
        std::string pose_worst_bone;
        for (std::size_t i = 0; i < pass1.size(); i++) {
            const FrameSample& sample = pass1[i];
            if (sample.pose_positions.size() != bone_count ||
                sample.pose_frame != static_cast<FrameIndex>(start + static_cast<long long>(i))) {
                published_every_frame = false;
                continue;
            }
            for (std::size_t b = 0; b < bone_count; b++) {
                const double d = vec_distance(sample.pose_positions[b], rest_positions[b]);
                if (d > pose_vs_rest) {
                    pose_vs_rest = d;
                    pose_worst_frame = static_cast<long long>(start) + static_cast<long long>(i);
                    pose_worst_bone = instance.skeleton.bones[b].name;
                }
            }
        }

        // 模式 0 跟随 + 物理写回（都用第一遍的数据）
        std::vector<FollowReport> follow_reports;
        for (const FollowBinding& binding : follow) {
            FollowReport report;
            report.body = binding.body;
            report.bone = binding.bone;
            report.offset_translation = binding.offset_translation;
            const RigidBody& rb = instance.rigid_bodies[binding.body];
            report.body_name = rb.name.empty() ? rb.name_en : rb.name;
            if (binding.bone >= 0 && static_cast<std::size_t>(binding.bone) < bone_count) {
                report.bone_name = instance.skeleton.bones[static_cast<std::size_t>(binding.bone)].name;
            }
            if (binding.bone < 0 || pass1.empty() || binding.body >= pass1.front().bodies.size()) {
                follow_reports.push_back(report);
                continue;
            }
            const std::size_t bone = static_cast<std::size_t>(binding.bone);
            const Vec3 body0 = pass1.front().bodies[binding.body].position;
            const Vec3 body1 = pass1.back().bodies[binding.body].position;
            const Vec3 bone0 = translation_of(pass1.front().worlds[bone]);
            const Vec3 bone1 = translation_of(pass1.back().worlds[bone]);
            report.body_delta = vec_distance(body0, body1);
            report.bone_delta = vec_distance(bone0, bone1);
            double worst = 0.0;
            for (const FrameSample& frame : pass1) {
                const Vec3 body_position = frame.bodies[binding.body].position;
                const Vec3 bone_position = translation_of(frame.worlds[bone]);
                const Vec3 body_delta{body_position.x - body0.x, body_position.y - body0.y,
                                      body_position.z - body0.z};
                const Vec3 bone_delta{bone_position.x - bone0.x, bone_position.y - bone0.y,
                                      bone_position.z - bone0.z};
                worst = max_of(worst, vec_distance(body_delta, bone_delta));
            }
            report.mismatch = worst;
            report.asserted = binding.offset_translation <= 1.0e-6;   // 偏移平移为 0 才能要求位移逐位相等
            follow_reports.push_back(report);
        }

        std::vector<WritebackReport> writeback_reports;
        for (std::size_t bone : physics_bones) {
            WritebackReport report;
            report.bone_name = instance.skeleton.bones[bone].name;
            for (const RigidBody& rb : instance.rigid_bodies) {
                if (rb.bone != static_cast<BoneIndex>(bone)) continue;
                if (rb.mode != RigidBodyMode::Physics && rb.mode != RigidBodyMode::PhysicsAndBone) continue;
                report.body_name = rb.name.empty() ? rb.name_en : rb.name;
                report.mode = rigid_body_mode_name(rb.mode);
                break;
            }
            for (const FrameSample& frame : pass1) {
                if (bone >= frame.physics_bones.size() || bone >= frame.worlds.size()) continue;
                report.worst_distance =
                    max_of(report.worst_distance,
                           vec_distance(translation_of(frame.worlds[bone]), frame.physics_bones[bone].position));
            }
            writeback_reports.push_back(report);
        }

        // ---- 第二遍：全新步进器（隔离「静置数据被改写」）----
        auto stepper_b = make_bullet_physics_stepper(profile);
        BulletPhysicsStepper* bullets_b = dynamic_cast<BulletPhysicsStepper*>(stepper_b.get());
        SkeletonEvaluator evaluator_b(bullets_b, substeps, profile.name);
        std::vector<FrameSample> pass2;
        run_pass(scene, evaluator_b, *bullets_b, static_cast<int>(start), static_cast<int>(frames), pass2);
        const CompareResult fresh = compare_passes(pass1, pass2, static_cast<int>(shift_compare));

        // ---- 第三遍：复用同一个步进器（是否在帧回退时重建了世界）----
        SkeletonEvaluator evaluator_c(bullets_a, substeps, profile.name);
        std::vector<FrameSample> pass3;
        run_pass(scene, evaluator_c, *bullets_a, static_cast<int>(start), static_cast<int>(frames), pass3);
        const CompareResult same = compare_passes(pass1, pass3, static_cast<int>(shift_compare));
        const bool rewound = has_warning(bullets_a->report().warnings, "physics world rewound");

        if (corrupt_rest) {
            // 反证用：产线之外刻意改写**每一根骨**的静置原点（+1）。
            // 只改一根不够：静置局部偏移是 origin - parent_origin，改父骨会在子骨里抵消掉，
            // 只有「被改的那根骨自己承载的顶点」才会变；全改才能让这条检查在样机上也必然变红。
            for (Bone& bone : instance.skeleton.bones) bone.origin.x += 1.0f;
        }

        // ---- bind 快照 vs「当场读到的静置数据」（票 07b 与票 11 合流的关键验收点）----
        // 票 07b 的 skin() 用「骨骼世界矩阵 × bind 逆」，bind 逆来自**第一次求值时抓的静置原点快照**。
        // 那份快照曾经是**承重的绕法**：票 05 的物理把 Bone::origin 当回写通道，不缓存快照就会让物理位移
        // 在蒙皮矩阵里自我抵消（票 07 实测帧 0 的 0.0955 假差异）。
        // 票 11 之后 origin 只读，快照与「当场读 origin」必须**逐位相同** —— 这条检查就是在钉它：
        // 用**跑完之后**的 origin（若被任何东西改写就会变）重算 bind 世界矩阵，自己做一遍蒙皮，
        // 与 evaluator_a.skin()（用内部快照）的输出逐位比对。--corrupt_rest 1 会把这条打红（反证）。
        double bind_mismatch = 0.0;
        long long bind_worst_vertex = -1;
        bool bind_checked = false;
        if (!pass1.empty() && !evaluator_a.results().empty()) {
            const std::vector<BonePose>& last_pose = evaluator_a.results().front().bones;
            const std::vector<Mat4> bind_worlds = rest_world_matrices(instance.skeleton);
            std::vector<Mat4> skin_matrix(last_pose.size());
            for (std::size_t i = 0; i < last_pose.size() && i < bind_worlds.size(); i++) {
                skin_matrix[i] = mat4_mul(last_pose[i].world, mat4_inverse_rigid(bind_worlds[i]));
            }
            std::vector<Vec3> mine;
            std::vector<Vec3> mine_normals;
            skin_vertices(instance, skin_matrix, evaluator_a.results().front().morph_weights, mine, &mine_normals);
            evaluator_a.skin(scene, 0);   // 内部 bind 快照那条路
            const std::vector<Vec3>& snapshot = evaluator_a.results().front().skinned_positions;
            if (mine.size() == snapshot.size()) {
                bind_checked = true;
                for (std::size_t v = 0; v < mine.size(); v++) {
                    const double d = vec_distance(mine[v], snapshot[v]);
                    if (d > bind_mismatch) {
                        bind_mismatch = d;
                        bind_worst_vertex = static_cast<long long>(v);
                    }
                }
            }
        }

        int rest_changed = 0;
        double rest_worst = 0.0;
        for (std::size_t i = 0; i < bone_count; i++) {
            const double d = vec_distance(rest_before[i], instance.skeleton.bones[i].origin);
            if (d != 0.0) ++rest_changed;
            rest_worst = max_of(rest_worst, d);
        }

        // ---- 判定 ----
        std::vector<Check> checks;
        {
            char buffer[320];
            std::snprintf(buffer, sizeof(buffer), "samples=%d differing=%d max|d|=%.9g%s", fresh.samples,
                          fresh.differing, fresh.worst,
                          shift_compare > 0 ? " (deliberately shifted comparison: this MUST fail)" : "");
            checks.push_back(Check{"repeat(fresh stepper, bit-identical)",
                                   fresh.differing == 0 && fresh.samples > 0, buffer});
        }
        {
            char buffer[320];
            std::snprintf(buffer, sizeof(buffer), "samples=%d differing=%d max|d|=%.9g rewound=%s", same.samples,
                          same.differing, same.worst, rewound ? "yes" : "no");
            checks.push_back(
                Check{"repeat(same stepper, bit-identical after rewind)", same.differing == 0 && same.samples > 0 &&
                                                                             (rewound || frames == 0),
                      buffer});
        }
        {
            char buffer[400];
            std::snprintf(buffer, sizeof(buffer),
                          "bones=%zu changed=%d max|d|=%.9g%s (the corruption bumps every bone by +1 in x)", bone_count,
                          rest_changed, rest_worst,
                          corrupt_rest ? "; deliberately corrupted: this MUST fail" : "");
            checks.push_back(Check{"rest data unchanged (Bone::origin is read-only)", rest_changed == 0, buffer});
        }
        {
            char buffer[400];
            std::snprintf(buffer, sizeof(buffer),
                          "checked=%s vertices=%zu max|delta|=%.9g worst_vertex=%lld (skin() with its bind snapshot vs "
                          "the same skinning rebuilt from the live Bone::origin; the snapshot is not load-bearing)",
                          bind_checked ? "yes" : "no", evaluator_a.results().empty()
                                                               ? static_cast<std::size_t>(0)
                                                               : evaluator_a.results().front().skinned_positions.size(),
                          bind_mismatch, bind_worst_vertex);
            checks.push_back(Check{"skin() bind snapshot equals the live rest data", bind_checked && bind_mismatch == 0.0,
                                   buffer});
        }
        {
            char buffer[320];
            std::snprintf(buffer, sizeof(buffer), "frames=%zu bones=%zu published_every_frame=%s max|pose-rest|=%.6f "
                                                  "at frame %lld bone '%s'",
                          pass1.size(), bone_count, published_every_frame ? "yes" : "no", pose_vs_rest,
                          pose_worst_frame, pose_worst_bone.c_str());
            checks.push_back(Check{"pose channel published every frame", published_every_frame, buffer});
        }
        {
            double worst = 0.0;
            int asserted = 0;
            for (const FollowReport& report : follow_reports) {
                if (!report.asserted) continue;
                ++asserted;
                worst = max_of(worst, report.mismatch);
            }
            char buffer[400];
            std::snprintf(buffer, sizeof(buffer),
                          "asserted bodies=%d max|dbody-dbone|=%.9g (equality only holds exactly where the rigid body "
                          "sits on its host bone, i.e. offset translation = 0; the others are reported in the JSON)",
                          asserted, worst);
            checks.push_back(Check{"mode-0 rigid bodies follow the animated bone (displacement equality where the "
                                   "rigid-body offset translation is 0)",
                                   asserted == 0 || worst <= 1.0e-5, buffer});
        }
        {
            double worst = 0.0;
            for (const WritebackReport& report : writeback_reports) worst = max_of(worst, report.worst_distance);
            char buffer[320];
            std::snprintf(buffer, sizeof(buffer),
                          "physics-driven bones=%zu max|eval world position - physics position|=%.9g",
                          writeback_reports.size(), worst);
            checks.push_back(Check{"mode-1/2 results reach the evaluation in the same frame",
                                   writeback_reports.empty() || worst <= 1.0e-4, buffer});
        }
        {
            char buffer[320];
            std::snprintf(buffer, sizeof(buffer), "rewound=%s (the rerun of the same start frame rebuilt the world)",
                          rewound ? "yes" : "no");
            checks.push_back(Check{"physics world is rewound when the frame goes backwards", rewound, buffer});
        }

        // 物理侧的警告（含「世界被回退重建」）照实带出来：它们是判定的一部分，不该只留在 JSON 里。
        for (const std::string& warning : bullets_a->report().warnings) log.push_back(warning);

        bool ok = true;
        for (const Check& check : checks) {
            log.push_back(check.ok ? log_line(LogLevel::Ok, check.name + ": " + check.detail)
                                   : log_line(LogLevel::Fail, check.name + ": " + check.detail));
            if (!check.ok) ok = false;
        }

        // ---- JSON ----
        if (const auto it = params.find("output"); it != params.end() && !it->second.empty()) {
            std::string json = "{";
            json += "\"operator\":\"eval_probe\"";
            json += ",\"profile\":{\"name\":" + json::quote(profile.name) + ",\"version\":" +
                    json::quote(profile.version) + ",\"origin\":" + json::quote(profile.origin_name()) + "}";
            json += ",\"run\":{\"start\":" + json::integer(start) + ",\"frames\":" + json::integer(frames) +
                    ",\"substeps\":" + json::integer(substeps) + ",\"step_seconds\":" +
                    json::number(profile.step_seconds(substeps)) + ",\"shift_compare\":" + json::integer(shift_compare) +
                    ",\"corrupt_rest\":" + std::string(corrupt_rest ? "true" : "false") + "}";
            json += ",\"model\":{\"name\":" + json::quote(instance.name) + ",\"bones\":" +
                    json::integer(static_cast<long long>(bone_count)) + ",\"rigid_bodies\":" +
                    json::integer(static_cast<long long>(instance.rigid_bodies.size())) + "}";
            json += ",\"pose_channel\":{\"published_every_frame\":" +
                    std::string(published_every_frame ? "true" : "false") + ",\"max_position_delta_from_rest\":" +
                    json::number(pose_vs_rest) + ",\"worst_frame\":" + json::integer(pose_worst_frame) +
                    ",\"worst_bone\":" + json::quote(pose_worst_bone) + "}";
            json += ",\"repeat_fresh_stepper\":{\"samples\":" + json::integer(fresh.samples) + ",\"differing\":" +
                    json::integer(fresh.differing) + ",\"max_abs_diff\":" + json::number(fresh.worst) + "}";
            json += ",\"repeat_same_stepper\":{\"samples\":" + json::integer(same.samples) + ",\"differing\":" +
                    json::integer(same.differing) + ",\"max_abs_diff\":" + json::number(same.worst) +
                    ",\"rewound\":" + std::string(rewound ? "true" : "false") + "}";
            json += ",\"rest\":{\"bones\":" + json::integer(static_cast<long long>(bone_count)) + ",\"changed\":" +
                    json::integer(rest_changed) + ",\"max_abs_diff\":" + json::number(rest_worst) + "}";
            json += ",\"bind_snapshot\":{\"checked\":" + std::string(bind_checked ? "true" : "false") +
                    ",\"max_vertex_delta\":" + json::number(bind_mismatch) + ",\"worst_vertex\":" +
                    json::integer(bind_worst_vertex) + "}";
            json += ",\"mode0_follow\":[";
            for (std::size_t i = 0; i < follow_reports.size(); i++) {
                const FollowReport& report = follow_reports[i];
                if (i != 0) json += ",";
                json += "{\"body_index\":" + json::integer(static_cast<long long>(report.body)) + ",\"body\":" +
                        json::quote(report.body_name) + ",\"bone\":" + json::integer(report.bone) + ",\"bone_name\":" +
                        json::quote(report.bone_name) + ",\"offset_translation\":" +
                        json::number(report.offset_translation) + ",\"asserted\":" +
                        std::string(report.asserted ? "true" : "false") + ",\"body_delta\":" +
                        json::number(report.body_delta) + ",\"bone_delta\":" + json::number(report.bone_delta) +
                        ",\"max_delta_mismatch\":" + json::number(report.mismatch) + "}";
            }
            json += "]";
            json += ",\"writeback\":[";
            for (std::size_t i = 0; i < writeback_reports.size(); i++) {
                const WritebackReport& report = writeback_reports[i];
                if (i != 0) json += ",";
                json += "{\"body\":" + json::quote(report.body_name) + ",\"bone\":" + json::quote(report.bone_name) +
                        ",\"mode\":" + json::quote(report.mode) + ",\"max_distance\":" +
                        json::number(report.worst_distance) + "}";
            }
            json += "]";
            json += ",\"checks\":" + jchecks(checks);
            json += ",\"ok\":" + std::string(ok ? "true" : "false");
            json += "}";

            const std::filesystem::path path(it->second);
            std::error_code code;
            if (!path.parent_path().empty()) std::filesystem::create_directories(path.parent_path(), code);
            std::ofstream file(path, std::ios::binary | std::ios::trunc);
            if (!file) return fail("cannot write --output " + it->second);
            file << json;
            file.close();
            if (!file) return fail("failed while writing --output " + it->second);
            log.push_back(log_line(LogLevel::Info,
                                   "wrote " + it->second + " (" + std::to_string(json.size()) + " bytes)"));
        }

        if (ok) {
            log.push_back(log_line(LogLevel::Ok, "eval_probe: " + std::to_string(checks.size()) +
                                                     " checks passed (model '" + instance.name + "', frames " +
                                                     std::to_string(start) + ".." +
                                                     std::to_string(start + frames - 1) + ")"));
        } else {
            log.push_back(log_line(LogLevel::Fail, "eval_probe: at least one check FAILED (see the [FAIL] lines above)"));
        }
        OperatorResult result;
        result.ok = ok;
        result.log = log;
        return result;
    };
    return op;
}

}  // namespace mmdm

namespace {
const bool k_eval_probe_registered = mmdm::add_operator(mmdm::make_eval_probe_operator());
}  // namespace
