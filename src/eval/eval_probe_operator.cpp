//     一行一个 (frame, instance)；用例据此断言「都经过实例变换」与「改一个实例不影响另一个（逐位）」。
//   --shift-compare K>0  故意拿第一遍的第 i 帧与第二遍的第 i+K 帧比 → 比较器必须报出差异（检查会 FAIL）；
#include "eval/skeleton_evaluator.h"

#include "core/instance_transform.h"
#include "eval/skinning.h"
#include "io/json_writer.h"
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "operators/registry.h"
#include "physics/physics_inputs.h"
#include "physics/physics_profile.h"
#include "physics/physics_stepper_factory.h"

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

// 两份旋转（世界矩阵的左上 3x3）的逐元素最大差。**不比四元数夹角**：求值那一侧的世界旋转是
// mat4_from_trs(位置, normalize(通道四元数)) 出来的矩阵，把它再抽回四元数会多一趟来回转换
// （实测那样能到 0.039 度），于是判据的分辨力被那趟转换吃掉。矩阵对矩阵只差归一化那一步。
double rotation_matrix_distance(const Mat4& a, const Mat4& b) {
    double worst = 0.0;
    for (int row = 0; row < 3; row++) {
        for (int col = 0; col < 3; col++) {
            const int k = row * 4 + col;
            worst = max_of(worst, abs_of(static_cast<double>(a.m[k]) - static_cast<double>(b.m[k])));
        }
    }
    return worst;
}

// 那条路径删掉之后，这里留一条**会失败**的检查（--corrupt_rest 反证）：骨、刚体、关节三样都要逐位不变。
struct RestOrigins {
    std::vector<Vec3> bones, bodies, joints;
};

RestOrigins snapshot_rest_origins(const ModelInstance& model) {
    RestOrigins out;
    for (const Bone& bone : model.skeleton.bones) out.bones.push_back(bone.origin);
    for (const RigidBody& body : model.rigid_bodies) out.bodies.push_back(body.origin);
    for (const Joint& joint : model.joints) out.joints.push_back(joint.origin);
    return out;
}

struct RestDiff {
    int bones_changed = 0, bodies_changed = 0, joints_changed = 0;
    double bones_worst = 0.0, bodies_worst = 0.0, joints_worst = 0.0;
    int total() const { return bones_changed + bodies_changed + joints_changed; }
};

void diff_origin_list(const std::vector<Vec3>& current, const std::vector<Vec3>& reference, int& changed,
                      double& worst) {
    if (current.size() != reference.size()) {
        ++changed;                    // 数量都变了：必然不是「逐位相同」
        worst = max_of(worst, 1.0);
        return;
    }
    for (std::size_t i = 0; i < current.size(); ++i) {
        const double d = vec_distance(current[i], reference[i]);
        if (d != 0.0) ++changed;
        worst = max_of(worst, d);
    }
}

RestDiff diff_rest_origins(const RestOrigins& current, const RestOrigins& reference) {
    RestDiff out;
    diff_origin_list(current.bones, reference.bones, out.bones_changed, out.bones_worst);
    diff_origin_list(current.bodies, reference.bodies, out.bodies_changed, out.bodies_worst);
    diff_origin_list(current.joints, reference.joints, out.joints_changed, out.joints_worst);
    return out;
}

void accumulate_rest_diff(RestDiff& into, const RestDiff& from) {
    into.bones_changed += from.bones_changed;
    into.bodies_changed += from.bodies_changed;
    into.joints_changed += from.joints_changed;
    into.bones_worst = max_of(into.bones_worst, from.bones_worst);
    into.bodies_worst = max_of(into.bodies_worst, from.bodies_worst);
    into.joints_worst = max_of(into.joints_worst, from.joints_worst);
}

// 直接读绝对 origin，在 float32 里**不**等于（每次减法与加法各舍入一次）—— 它是仓库里第三条
std::vector<Vec3> rest_world_positions(const DeformSkeleton& skeleton) {
    std::vector<Vec3> origins;
    origins.reserve(skeleton.bones.size());
    for (const Bone& bone : skeleton.bones) origins.push_back(bone.origin);
    const std::vector<Mat4> worlds = bind_world_matrices(origins);
    std::vector<Vec3> out(worlds.size());
    for (std::size_t i = 0; i < worlds.size(); i++) out[i] = translation_of(worlds[i]);
    return out;
}

// 建场景时抓的 bind 快照。于是这条自检剩下的唯一差别只可能是**数据**被改写（这正是它要钉的东西）。
// max|delta| / worst_vertex=1）——成因的逐位证据（哪根骨、哪个分量、几次舍入）写在 skinning.h。
std::vector<Mat4> rest_world_matrices(const DeformSkeleton& skeleton) {
    std::vector<Vec3> origins;
    origins.reserve(skeleton.bones.size());
    for (const Bone& bone : skeleton.bones) origins.push_back(bone.origin);
    return bind_world_matrices(origins);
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
    std::vector<std::vector<Mat4>> worlds;     // [实例][骨] 逐骨场景世界矩阵（含实例变换）
    std::vector<PhysicsBodySample> bodies;     // 物理世界里的刚体
    std::vector<PhysicsBonePose> physics_bones;  // 物理报告的逐骨姿态
    FrameIndex pose_frame = -1;                // 本帧结束时姿态通道属于哪一帧（实例 0）
    std::vector<Vec3> pose_positions;          // 本帧结束时姿态通道里的位置（逐骨，实例 0；通道是模型空间）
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
        if (a[i].worlds.empty() || b[static_cast<std::size_t>(j)].worlds.empty()) continue;
        const std::vector<Mat4>& wa = a[i].worlds.front();
        const std::vector<Mat4>& wb = b[static_cast<std::size_t>(j)].worlds.front();
        const std::size_t bones = wa.size() < wb.size() ? wa.size() : wb.size();
        for (std::size_t k = 0; k < bones; k++) {
            ++result.samples;
            const double d = matrix_distance(wa[k], wb[k]);
            if (d != 0.0) ++result.differing;
            result.worst = max_of(result.worst, d);
        }
    }
    return result;
}

// 刻意**复用**同一次求值的结果，不另起一套蒙皮/矩阵算法 —— 「所见即所烘」的前提。
void dump_frame_line(std::string& buffer, const Scene& scene, SkeletonEvaluator& evaluator, FrameIndex frame,
                     const std::vector<std::vector<Mat4>>& worlds) {
    for (std::size_t m = 0; m < scene.models.size(); m++) {
        evaluator.skin(scene, m);
        buffer += "{\"frame\":" + json::integer(frame) + ",\"instance\":" +
                  json::integer(static_cast<long long>(m)) + ",\"name\":" + json::quote(scene.models[m].name) +
                  ",\"transform\":{\"translation\":[" + json::number(scene.models[m].transform.translation.x) + "," +
                  json::number(scene.models[m].transform.translation.y) + "," +
                  json::number(scene.models[m].transform.translation.z) + "],\"rotation\":[" +
                  json::number(scene.models[m].transform.rotation.x) + "," +
                  json::number(scene.models[m].transform.rotation.y) + "," +
                  json::number(scene.models[m].transform.rotation.z) + "," +
                  json::number(scene.models[m].transform.rotation.w) + "]},\"bones\":[";
        const std::vector<Mat4>& instance_worlds = m < worlds.size() ? worlds[m] : std::vector<Mat4>();
        for (std::size_t b = 0; b < instance_worlds.size(); b++) {
            if (b != 0) buffer += ",";
            buffer += "[";
            for (int k = 0; k < 16; k++) {
                if (k != 0) buffer += ",";
                buffer += json::number(instance_worlds[b].m[k]);
            }
            buffer += "]";
        }
        buffer += "],\"vertices\":[";
        const std::vector<Vec3>& vertices = evaluator.results()[m].skinned_positions;
        for (std::size_t v = 0; v < vertices.size(); v++) {
            if (v != 0) buffer += ",";
            buffer += "[" + json::number(vertices[v].x) + "," + json::number(vertices[v].y) + "," +
                      json::number(vertices[v].z) + "]";
        }
        buffer += "]}\n";
    }
}

void run_pass(Scene& scene, SkeletonEvaluator& evaluator, PhysicsStepper& stepper, int start, int frames,
              std::vector<FrameSample>& out, std::string* dump = nullptr) {
    for (int i = 0; i < frames; i++) {
        const FrameIndex frame = static_cast<FrameIndex>(start + i);
        evaluator.evaluate(scene, frame);
        FrameSample sample;
        sample.worlds.resize(evaluator.results().size());
        for (std::size_t m = 0; m < evaluator.results().size(); m++) {
            for (const BonePose& pose : evaluator.results()[m].bones) sample.worlds[m].push_back(pose.world);
        }
        stepper.current_body_samples(sample.bodies);
        sample.physics_bones = stepper.report().bones;
        const PoseChannel& channel = scene.models[0].pose;
        sample.pose_frame = channel.frame;
        for (const BonePoseSample& bone : channel.bones) sample.pose_positions.push_back(bone.position);
        if (dump != nullptr) dump_frame_line(*dump, scene, evaluator, frame, sample.worlds);
        out.push_back(std::move(sample));
    }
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
    double worst_distance = 0.0;    // |求值输出的世界位置 - 物理报告的位置|
    double worst_rotation = 0.0;    // 求值输出的世界旋转 与 物理报告的旋转 的 3x3 逐元素最大差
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
        "self-check: evaluating the same thing twice gives the same result, and the model's rest data is not modified";
    op.params = {
        {"model", true, true, "PMX/PMD file to read", "", ParamType::Text},
        {"model2", false, true,
         "second model instance (may be the same file): it joins the same scene and physics world, so the two instances collide", "", ParamType::Text},
        {"instance_transform", false, true,
         "per-instance transform: <index>:t=x,y,z[;r=x,y,z,w][;s=x,y,z], entries separated by pipe (e.g. 0:t=0,0,0|1:t=1,0,0). p_scene = R * p_model + T. There is no scale: any s other than (1,1,1) is refused", "", ParamType::Text},
        {"motion", false, true, "VMD motion file (optional; without it there is nothing to follow)", "", ParamType::Text},
        {"profile", false, true, "physics profile name or path (default: stable)", "", ParamType::Text},
        {"substeps", false, true, "physics substeps per frame (default: the profile's default)", "", ParamType::Integer},
        {"start", false, true, "first frame of a pass (default 0)", "", ParamType::Integer},
        {"frames", false, true, "how many frames each pass evaluates (default 30)", "", ParamType::Integer},
        {"output", false, true, "write the JSON result to this path", "", ParamType::Text},
        {"dump_frames", false, true,
         "also write, per frame and per instance, the bone world matrices and the skinned vertex positions as JSONL", "", ParamType::Text},
        {"shift_compare", false, true,
         "compare pass-1 frame i against pass-2 frame i+K instead of i; a K > 0 must fail the check, which is what shows the comparison is not vacuous", "", ParamType::Integer},
        {"corrupt_rest", false, true,
         "off (default) = run the passes as they are; on = after the passes, deliberately move one rest origin by +1, which must fail the rest-data-unchanged check (that is what shows the check is not vacuous)", "", ParamType::Switch},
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
        // 场景里只有实例 0 会动，「两个实例各自变换」就退化成一个有动作、一个停在静置。
        if (const auto it = params.find("model2"); it != params.end() && !it->second.empty()) {
            ModelInstance second;
            LoadStats second_stats;
            if (!load_model_file(it->second, second, error, &second_stats)) {
                return fail("cannot read model '" + it->second + "': " + error);
            }
            for (const SceneWarning& warning : second.warnings) {
                log.push_back(log_line(LogLevel::Warn, "model '" + second.name + "' (reader): " + warning.message));
            }
            if (!motion_path.empty()) {
                Motion second_camera;
                MotionLoadStats second_motion_stats;
                if (!load_motion_file(motion_path, second, second_camera, error, &second_motion_stats)) {
                    return fail("cannot read motion '" + motion_path + "' for instance 1: " + error);
                }
            }
            scene.models.push_back(std::move(second));
        }
        if (const auto it = params.find("instance_transform"); it != params.end()) {
            std::vector<InstanceTransform> transforms;
            for (const ModelInstance& candidate : scene.models) transforms.push_back(candidate.transform);
            const std::string problem = instance_transform_parse(it->second, scene.models.size(), transforms);
            if (!problem.empty()) return fail(problem);
            for (std::size_t i = 0; i < scene.models.size(); ++i) scene.models[i].transform = transforms[i];
        }
        for (std::size_t i = 0; i < scene.models.size(); ++i) {
            log.push_back(log_line(LogLevel::Info, "instance " + std::to_string(i) + " '" + scene.models[i].name +
                                                       "' transform: " +
                                                       instance_transform_text(scene.models[i].transform)));
        }
        ModelInstance& instance = scene.models[0];
        const std::size_t bone_count = instance.skeleton.bones.size();
        const std::vector<Vec3> rest_positions = rest_world_positions(instance.skeleton);

        const ResolvedPhysicsInputs inputs = resolve_physics_inputs(profile, substeps);
        char summary[512];
        std::snprintf(summary, sizeof(summary),
                      "eval_probe: model=%s (%zu bones, %zu rigid bodies) motion=%s frames=%lld..%lld substeps=%d "
                      "profile=%s step_seconds=%.10g",
                      instance.name.c_str(), bone_count, instance.rigid_bodies.size(),
                      motion_path.empty() ? "(none)" : motion_path.c_str(), start, start + frames - 1,
                      inputs.substeps, profile.name.c_str(), inputs.step_seconds);
        log.push_back(log_line(LogLevel::Info, summary));
        if (motion_path.empty()) {
            log.push_back(log_line(LogLevel::Warn,
                                   "eval_probe was given no --motion: the pose channel is published but no bone "
                                   "moves, so 'mode-0 follow' has nothing to follow and its numbers are 0 by "
                                   "construction"));
        }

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

        // physics_probe translate_instance() 正是把这三样一起改写的，所以三者都要被钉住。
        std::vector<RestOrigins> rest_before;
        for (const ModelInstance& candidate : scene.models) rest_before.push_back(snapshot_rest_origins(candidate));

        std::string dump_buffer;
        const bool dump_frames = params.find("dump_frames") != params.end() && !params.at("dump_frames").empty();

        auto stepper_a = make_bullet_physics_stepper(profile);
        SkeletonEvaluator evaluator_a(stepper_a.get(), inputs.substeps, profile.name,
                                      inputs.step_seconds);   // bind 快照在这一遍里被抓
        std::vector<FrameSample> pass1;
        run_pass(scene, evaluator_a, *stepper_a, static_cast<int>(start), static_cast<int>(frames), pass1,
                 dump_frames ? &dump_buffer : nullptr);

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
            const Vec3 bone0 = translation_of(pass1.front().worlds.front()[bone]);
            const Vec3 bone1 = translation_of(pass1.back().worlds.front()[bone]);
            report.body_delta = vec_distance(body0, body1);
            report.bone_delta = vec_distance(bone0, bone1);
            double worst = 0.0;
            for (const FrameSample& frame : pass1) {
                const Vec3 body_position = frame.bodies[binding.body].position;
                const Vec3 bone_position = translation_of(frame.worlds.front()[bone]);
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
                if (frame.worlds.empty() || bone >= frame.physics_bones.size() ||
                    bone >= frame.worlds.front().size()) {
                    continue;
                }
                report.worst_distance =
                    max_of(report.worst_distance, vec_distance(translation_of(frame.worlds.front()[bone]),
                                                               frame.physics_bones[bone].position));
                const Vec4 written = frame.physics_bones[bone].rotation;
                report.worst_rotation =
                    max_of(report.worst_rotation,
                           rotation_matrix_distance(frame.worlds.front()[bone],
                                                    mat4_from_quat(Quat{written.x, written.y, written.z, written.w})));
            }
            writeback_reports.push_back(report);
        }

        auto stepper_b = make_bullet_physics_stepper(profile);
        SkeletonEvaluator evaluator_b(stepper_b.get(), inputs.substeps, profile.name, inputs.step_seconds);
        std::vector<FrameSample> pass2;
        run_pass(scene, evaluator_b, *stepper_b, static_cast<int>(start), static_cast<int>(frames), pass2);
        const CompareResult fresh = compare_passes(pass1, pass2, static_cast<int>(shift_compare));

        // 第三遍用**同一个**步进器重跑同一段帧：帧号倒回去了，所以世界必须重建 —— 而"要不要
        // 重建"不住在步进器里（公共结构没有那条判定），**调用方**显式请求它。请求不带，第三遍就会
        // 带着前两遍的物理状态跑，下面的逐位比对当场红。
        {
            const PhysicsWorldReadings before = stepper_a->readings();
            PhysicsWorldRebuildNote note;
            note.previous_frame = before.world_frame;
            note.previous_inputs_digest = before.built_inputs_digest;
            note.wanted_inputs_digest = before.built_inputs_digest;
            stepper_a->request_rebuild(static_cast<FrameIndex>(start), note);
        }
        SkeletonEvaluator evaluator_c(stepper_a.get(), inputs.substeps, profile.name, inputs.step_seconds);
        std::vector<FrameSample> pass3;
        run_pass(scene, evaluator_c, *stepper_a, static_cast<int>(start), static_cast<int>(frames), pass3);
        const CompareResult same = compare_passes(pass1, pass3, static_cast<int>(shift_compare));
        // 世界重建了没有：读步进器报告里的**标志**（散文只负责报，不参与结论）。
        const bool rewound = stepper_a->report().world_rewound;

        if (corrupt_rest) {
            // 只改一根不够：静置局部偏移是 origin - parent_origin，改父骨会在子骨里抵消掉，
            for (ModelInstance& candidate : scene.models) {
                for (Bone& bone : candidate.skeleton.bones) bone.origin.x += 1.0f;
                if (!candidate.rigid_bodies.empty()) candidate.rigid_bodies[0].origin.x += 1.0f;
                if (!candidate.joints.empty()) candidate.joints[0].origin.x += 1.0f;
            }
        }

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

        RestDiff rest;
        for (std::size_t m = 0; m < scene.models.size(); ++m) {
            accumulate_rest_diff(rest, diff_rest_origins(snapshot_rest_origins(scene.models[m]), rest_before[m]));
        }
        const int rest_changed = rest.bones_changed;
        const double rest_worst = rest.bones_worst;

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
            char buffer[560];
            std::snprintf(buffer, sizeof(buffer),
                          "instances=%zu bones=%zu changed=%d max|d|=%.9g | rigid bodies=%zu changed=%d max|d|=%.9g | "
                          "joints=%zu changed=%d max|d|=%.9g%s (the corruption bumps every bone, the first rigid "
                          "body and the first joint of every instance by +1 in x)",
                          scene.models.size(), bone_count, rest.bones_changed, rest.bones_worst,
                          instance.rigid_bodies.size(), rest.bodies_changed, rest.bodies_worst,
                          instance.joints.size(), rest.joints_changed, rest.joints_worst,
                          corrupt_rest ? "; deliberately corrupted: this MUST fail" : "");
            checks.push_back(Check{"rest data unchanged (Bone::origin / RigidBody::origin / Joint::origin are "
                                   "read-only)",
                                   rest.total() == 0, buffer});
        }
        {
            char buffer[520];
            std::snprintf(buffer, sizeof(buffer),
                          "checked=%s vertices=%zu max|delta|=%.9g worst_vertex=%lld (skin() with its bind snapshot vs "
                          "the same skinning rebuilt from the live Bone::origin; both sides go through the single "
                          "bind_world_matrices() implementation, so only mutated data can differ; the snapshot is "
                          "not load-bearing)",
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
            // 写回到求值的那一步，两种模式**归属不同**：
            //   * **旋转**：模式 1 与模式 2 都由刚体给（通道里的 rotation）⇒ 它必须与求值输出的世界旋转同帧相同
            //     （判据，两种模式一视同仁：写回迟到一帧或者丢了，这里就红）；
            //   * **位置**：只有模式 1（physics）由刚体给。模式 2（physics-and-bone）按 saba 的
            //     DynamicAndBoneMergeMotionState::ReflectGlobalTransform 只把**旋转**写进骨骼，位置由求值从
            //     「物理旋转后的父链」求（父骨世界 × 自己的局部平移，见 skeleton_evaluator 的 update_globals_from）
            //     —— 所以模式 2 的位置与物理报告里的位置**必然**分开：报告里那份是这一帧发布的 FK 位置。
            //     这里对它不设判据（判它等于把两种模式的语义混为一谈），但照样量出来，写进 detail 与 JSON。
            double worst_position = 0.0;        // 模式 1 的位置（判据）
            double worst_merge_position = 0.0;  // 模式 2 的位置（信息，不判）
            double worst_rotation = 0.0;
            for (const WritebackReport& report : writeback_reports) {
                worst_rotation = max_of(worst_rotation, report.worst_rotation);
                if (report.mode == "physics-and-bone") {
                    worst_merge_position = max_of(worst_merge_position, report.worst_distance);
                } else {
                    worst_position = max_of(worst_position, report.worst_distance);
                }
            }
            char buffer[480];
            std::snprintf(buffer, sizeof(buffer),
                          "physics-driven bones=%zu max|eval world rotation - physics rotation|=%.9g (3x3, element-wise) "
                          "| mode-1 max|eval world position - physics position|=%.9g (mode-2 position is the parent-chain "
                          "derivation, so it differs from the FK position in the report by up to %.9g)",
                          writeback_reports.size(), worst_rotation, worst_position, worst_merge_position);
            checks.push_back(Check{"mode-1/2 results reach the evaluation in the same frame",
                                   writeback_reports.empty() ||
                                       (worst_position <= 1.0e-4 && worst_rotation <= 1.0e-4),
                                   buffer});
        }
        {
            char buffer[320];
            std::snprintf(buffer, sizeof(buffer), "rewound=%s (the rerun of the same start frame rebuilt the world)",
                          rewound ? "yes" : "no");
            checks.push_back(Check{"physics world is rewound when the frame goes backwards", rewound, buffer});
        }

        // 物理侧的警告（含「世界被回退重建」）照实带出来：它们是判定的一部分，不该只留在 JSON 里。
        for (const std::string& warning : stepper_a->report().warnings) log.push_back(warning);

        bool ok = true;
        for (const Check& check : checks) {
            log.push_back(check.ok ? log_line(LogLevel::Ok, check.name + ": " + check.detail)
                                   : log_line(LogLevel::Fail, check.name + ": " + check.detail));
            if (!check.ok) ok = false;
        }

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
                    json::integer(rest_changed) + ",\"max_abs_diff\":" + json::number(rest_worst) +
                    ",\"instances\":" + json::integer(static_cast<long long>(scene.models.size())) +
                    ",\"rigid_bodies\":" + json::integer(static_cast<long long>(instance.rigid_bodies.size())) +
                    ",\"rigid_bodies_changed\":" + json::integer(rest.bodies_changed) +
                    ",\"rigid_bodies_max_abs_diff\":" + json::number(rest.bodies_worst) +
                    ",\"joints\":" + json::integer(static_cast<long long>(instance.joints.size())) +
                    ",\"joints_changed\":" + json::integer(rest.joints_changed) +
                    ",\"joints_max_abs_diff\":" + json::number(rest.joints_worst) +
                    ",\"changed_total\":" + json::integer(rest.total()) + "}";
            json += ",\"instances\":[";
            for (std::size_t i = 0; i < scene.models.size(); ++i) {
                if (i != 0) json += ",";
                json += "{\"index\":" + json::integer(static_cast<long long>(i)) + ",\"name\":" +
                        json::quote(scene.models[i].name) + ",\"bones\":" +
                        json::integer(static_cast<long long>(scene.models[i].skeleton.bones.size())) +
                        ",\"rigid_bodies\":" +
                        json::integer(static_cast<long long>(scene.models[i].rigid_bodies.size())) +
                        ",\"transform\":{\"translation\":[" + json::number(scene.models[i].transform.translation.x) +
                        "," + json::number(scene.models[i].transform.translation.y) + "," +
                        json::number(scene.models[i].transform.translation.z) + "],\"rotation\":[" +
                        json::number(scene.models[i].transform.rotation.x) + "," +
                        json::number(scene.models[i].transform.rotation.y) + "," +
                        json::number(scene.models[i].transform.rotation.z) + "," +
                        json::number(scene.models[i].transform.rotation.w) + "]}}";
            }
            json += "]";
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
                        json::number(report.worst_distance) + ",\"max_rotation_delta\":" +
                        json::number(report.worst_rotation) + "}";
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

        if (dump_frames) {
            const std::string& path = params.at("dump_frames");
            std::error_code code;
            const std::filesystem::path file(path);
            if (!file.parent_path().empty()) std::filesystem::create_directories(file.parent_path(), code);
            std::ofstream out(file, std::ios::binary | std::ios::trunc);
            if (!out) return fail("cannot write --dump_frames " + path);
            out << dump_buffer;
            out.close();
            if (!out) return fail("failed while writing --dump_frames " + path);
            log.push_back(log_line(LogLevel::Info,
                                   "wrote " + path + " (" + std::to_string(dump_buffer.size()) + " bytes, " +
                                       std::to_string(pass1.size()) + " frame(s) x " +
                                       std::to_string(scene.models.size()) + " instance(s): bone world matrices "
                                       "(scene world, instance transform included) + skinned vertex positions)"));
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
