//   ③ 受付与/付与親影响的骨骼写**逆变换后的局部值**：VMD 关键帧的语义是「付与之前的局部变换」，
//      而消费者总会重新施加付与（付与没有开关）——所以对这类骨必须先减掉消费者将要施加的付与量，
//      否则就是 MMDBridge issue #3 的双重变换。
#include "core/file_ops.h"
#include "core/flag_scope.h"
#include "eval/math.h"
#include "eval/motion_sampler.h"
#include "eval/skeleton_evaluator.h"
#include "io/json_writer.h"
#include "io/pmx_reader.h"
#include "io/text_encoding.h"
#include "io/vmd_file.h"
#include "io/vmd_reader.h"
#include "operators/progress.h"
#include "operators/registry.h"
#include "physics/physics_driver.h"
#include "physics/physics_inputs.h"
#include "physics/physics_profile.h"
#include "physics/physics_stepper_factory.h"
#include "report/manifest.h"
#include "report/sha256.h"

#include <LinearMath/btScalar.h>

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <memory>
#include <string>
#include <vector>

#ifndef MMDM_VERSION
#define MMDM_VERSION "0.0.0"
#endif
#ifndef MMDM_BUILD_KIND
#define MMDM_BUILD_KIND ""
#endif

namespace mmdm {
namespace {

constexpr float kConvergedPosition = 1.0e-6f;   // MMD 单位
constexpr float kConvergedAngle = 1.0e-6f;      // 弧度
constexpr int kMaxIterations = 8;

OperatorResult fail(const std::string& message) {
    OperatorResult result;
    result.ok = false;
    const std::string line = log_line(LogLevel::Fail, message);
    result.log.push_back(line);
    std::cerr << line << std::endl;
    return result;
}

// --gravity 收 "x,y,z"（每段周围允许空白）。写法与 report --write-manifest 的 --gravity 同义。
bool parse_gravity_text(const std::string& text, Vec3& out, std::string& error) {
    const auto bad = [&]() {
        error = "--gravity expects x,y,z (MMD units), got '" + text + "'";
        return false;
    };
    std::vector<std::string> parts;
    std::string current;
    for (char c : text) {
        if (c == ',') {
            parts.push_back(current);
            current.clear();
        } else {
            current += c;
        }
    }
    parts.push_back(current);
    if (parts.size() != 3) return bad();
    float values[3] = {0.0f, 0.0f, 0.0f};
    for (int i = 0; i < 3; i++) {
        std::string part = parts[i];
        const std::size_t first = part.find_first_not_of(" \t");
        const std::size_t last = part.find_last_not_of(" \t");
        if (first == std::string::npos) return bad();
        part = part.substr(first, last - first + 1);
        char* end = nullptr;
        const double value = std::strtod(part.c_str(), &end);
        if (end == nullptr || *end != '\0') return bad();
        if (!std::isfinite(value)) {
            // profile 是 JSON，写不出 nan/inf；这一条命令行通道能 —— 非有限的重力会一路变成 NaN 姿态，
            // 所以在这里就拒绝（拒绝要早于任何一步物理）。
            error = "--gravity expects three **finite** numbers (MMD units), got '" + text + "'";
            return false;
        }
        values[i] = static_cast<float>(value);
    }
    out = Vec3{values[0], values[1], values[2]};
    return true;
}

bool parse_int(const std::string& text, long long& out) {
    if (text.empty()) return false;
    char* end = nullptr;
    const long long value = std::strtoll(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0') return false;
    out = value;
    return true;
}

bool parse_switch(const std::string& text, bool& out) {
    if (text == "1" || text == "on" || text == "true" || text == "yes") {
        out = true;
        return true;
    }
    if (text == "0" || text == "off" || text == "false" || text == "no") {
        out = false;
        return true;
    }
    return false;
}

std::string build_kind_text() {
    const std::string kind = MMDM_BUILD_KIND;
    return kind.empty() ? std::string("unknown") : kind;
}

long long leading_int(const std::string& text) {
    long long value = 0;
    bool any = false;
    for (char c : text) {
        if (c < '0' || c > '9') break;
        value = value * 10 + (c - '0');
        any = true;
    }
    return any ? value : 0;
}

std::string file_stem(const std::string& path) {
    const std::size_t slash = path.find_last_of("/\\");
    std::string name = slash == std::string::npos ? path : path.substr(slash + 1);
    const std::size_t dot = name.find_last_of('.');
    if (dot != std::string::npos && dot > 0) name = name.substr(0, dot);
    return name.empty() ? std::string("model") : name;
}

std::string join_path(const std::string& dir, const std::string& name) {
    if (dir.empty()) return name;
    const char last = dir[dir.size() - 1];
    if (last == '/' || last == '\\') return dir + name;
    return dir + "/" + name;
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

// 两个单位四元数之间的旋转角（弧度）。数值上**不用** 2*acos(|dot|)：dot 在 1 附近时
// float32 的 1e-7 噪声会被 acos 放大成 ~1e-3 弧度的假误差，把它当成"不收敛"会误导。
// 先按符号对齐，再用 |q1 - sign*q2| = 2*sin(theta/4) 反解 theta —— 小角度下是线性的。
float quat_angle_between(const Quat& a, const Quat& b) {
    const float dot = a.x * b.x + a.y * b.y + a.z * b.z + a.w * b.w;
    const float sign = dot < 0.0f ? -1.0f : 1.0f;
    const float dx = a.x - sign * b.x;
    const float dy = a.y - sign * b.y;
    const float dz = a.z - sign * b.z;
    const float dw = a.w - sign * b.w;
    const float distance = std::sqrt(dx * dx + dy * dy + dz * dz + dw * dw);
    return 4.0f * std::asin(std::fmin(1.0f, 0.5f * distance));
}

ManifestJointBoxFamily to_manifest_family(const JointBoxFamily& family) {
    ManifestJointBoxFamily out;
    out.judged = family.judged;
    out.violating = family.violating;
    out.worst_excess = family.worst_excess;
    out.worst_joint = family.worst_joint;
    out.worst_axis = family.worst_axis;
    return out;
}

ManifestJointBoxSnapshot to_manifest_snapshot(const PhysicsFeasibilitySnapshot& snapshot) {
    ManifestJointBoxSnapshot out;
    out.frame = snapshot.frame;
    out.translation = to_manifest_family(snapshot.boxes.translation);
    out.angular = to_manifest_family(snapshot.boxes.angular);
    return out;
}

std::string sha256_text(const std::string& text) {
    Sha256 hash;
    hash.update(text.data(), text.size());
    return hash.hex_digest();
}

std::string sha256_bytes(const std::vector<std::uint8_t>& bytes) {
    Sha256 hash;
    if (!bytes.empty()) hash.update(bytes.data(), bytes.size());
    return hash.hex_digest();
}

// 每一轮自洽核对都要重写候选产物，而收尾之前那些版本都是"完整但不是最终"的：它们只能落在
// 暂存名上，正式名由收尾那一次改名一次性建立 —— 读正式路径的人要么看不见文件，要么看见最终字节。
bool write_staging_file(const std::string& path, const void* data, std::size_t size, std::string* error) {
    std::ofstream out(std::filesystem::path(io::utf8_to_wide(path)), std::ios::binary | std::ios::trunc);
    if (!out) {
        if (error != nullptr) *error = "cannot open the staging file '" + path + "' for writing";
        return false;
    }
    if (size != 0) out.write(static_cast<const char*>(data), static_cast<std::streamsize>(size));
    out.flush();
    if (!out) {
        if (error != nullptr) *error = "failed while writing the staging file '" + path + "'";
        return false;
    }
    return true;
}

void remove_staging_file(const std::string& path) {
    std::error_code ignored;
    std::filesystem::remove(std::filesystem::path(io::utf8_to_wide(path)), ignored);
}

// 内置默认的规范文本（`builtin_profile_canonical_text`）住在 physics_profile.cpp：
// 会话（窗口）与这里各自要算一次同一个指纹，两处各写一份就会漂。


// ---- 非有限闸门（求值范围那一端）用的判据与反证开关 ----
//
// 为什么闸门落在 evaluate_range：它是 bake **唯一**一段「帧 → 姿态」的求值范围（可见帧那一趟与
// 自洽核对的两趟重放都走它），任何非有限姿态都在这里生出来；再往下就是产物那一侧
//（baked VMD 的浮点字节、--ground-truth 的 JSON、manifest 的数）。
//
// 为什么是**拒绝**而不是「把非有限值换成一个有限值再往下写」：JSON 那一端本来就把非有限值印成 0
//（src/io/json_writer.cpp 的 json::number：非有限值走 return "0"; 那一支），所以「换一个数」=
// 把一件非有限的事写成一个看起来正常的 0 —— 产物会带着一个没人知道是假的动作出门。拒绝 = 没有
// 产物，而故障在 stdout 上点名（哪一帧、哪根骨、哪一半）。这也正是这条不变量要的东西：
// 非有限值**不许静默通过**。
bool no_nonfinite_gate_red_arm() {
    static const bool set = [] {
        const char* text = std::getenv("MMDM_BAKE_NO_NONFINITE_GATE");
        return text != nullptr && std::strcmp(text, "1") == 0;
    }();
    return set;
}

inline bool finite_of(float value) { return std::isfinite(value); }
inline bool finite_of(double value) { return std::isfinite(value); }
inline bool finite_of(const Vec3& value) {
    return finite_of(value.x) && finite_of(value.y) && finite_of(value.z);
}
inline bool finite_of(const Quat& value) {
    return finite_of(value.x) && finite_of(value.y) && finite_of(value.z) && finite_of(value.w);
}
inline bool finite_of(const Mat4& value) {
    for (int i = 0; i < 16; i++) {
        if (!finite_of(value.m[i])) return false;
    }
    return true;
}

//: 判词里最多列出几处越界处（一帧一根骨一条；全列出来会把 stdout 淹掉，总数另行给出）。
constexpr std::size_t kMaxNonFiniteNames = 4;

// 一帧一根骨的局部姿态。前两个字段就是求值结果本身；后四个是**消费者会再加一次**的项（静止偏移 +
// 骨骼形态、付与平移、付与旋转）—— 它们在这里只为一件事：写键那一步要把它们反解掉，而反解用的必须
// 是**同一次**求值交出来的真字段（事后另算一份、或从 translate/rotate 反推，都会多一次舍入）。
struct LocalPose {
    Vec3 translate;
    Quat rotate;
    Vec3 base_translate;
    Quat base_rotate;
    Vec3 append_translate;
    Quat append_rotate;
};

struct EvalOutput {
    std::vector<std::vector<LocalPose>> poses;   // [frame - start][bone]
    std::vector<std::vector<Mat4>> worlds;       // 只在 want_worlds 时填
    std::vector<EvalWarning> warnings;
    std::vector<std::string> stepper_warnings;
    long long physics_steps = 0;
    PhysicsSettlingReport settling;              // 步进器报的收敛残差（预滚没跑时 steps = 0）
    bool has_preroll_end = false;
    PhysicsFeasibilitySnapshot preroll_end;      // 预滚结束帧的单帧快照
    bool has_start_frame = false;
    PhysicsFeasibilitySnapshot start_frame;      // 可见起始帧的单帧快照
    // 非有限闸门的读数：空 = 这一段求值里没有出现过非有限值。每一项是「哪一帧、哪根骨、哪一半」
    // 的人话；non_finite_values 是总数（判词要给数量，而不是只给第一处）。
    std::vector<std::string> non_finite;
    long long non_finite_values = 0;
};

// 非有限闸门的判词只有一处（三处调用点共用）：点名第一处（帧号 + 骨名 + 哪一半）、给出总数，
// 并说清为什么是拒绝而不是「换成 0 往下写」。
std::string non_finite_eval_error(const EvalOutput& out, const char* pass) {
    std::string text = std::string("bake: the evaluation range (") + pass +
                       ") produced non-finite numbers: " + out.non_finite.front();
    for (std::size_t i = 1; i < out.non_finite.size(); i++) {
        text += " | " + out.non_finite[i];
    }
    text += " -- " + std::to_string(out.non_finite_values) +
            " non-finite value(s) in this pass. The bake STOPS here and writes NO product: a non-finite pose must "
            "not be laundered into one (the baked VMD would carry NaN float bytes, and every JSON number printer "
            "turns a non-finite value into a silent 0 -- see src/io/json_writer.cpp). Fix the input asset (or the "
            "model/motion/profile) and bake again";
    return text;
}

//   * 只有**烘焙那一趟**（下面第一次调用）报 —— 它是"帧真的被烘了"这件事唯一的地方；
//     自洽核对那几趟重放**不**报（重放的是同一批帧号：报出来会让帧序列回退）。
//   * 没人装出口 ⇒ report_operator_progress 只判一个线程局部变量：CLI 那条路因此一个字都不变。
EvalOutput evaluate_range(Scene& scene, PhysicsStepper* stepper, const ResolvedPhysicsInputs& inputs,
                          const std::string& profile_name, long long start, long long end, bool want_worlds,
                          bool report_progress = false) {
    EvalOutput out;
    const std::size_t bone_count = scene.models.empty() ? 0 : scene.models[0].skeleton.bones.size();
    out.poses.assign(static_cast<std::size_t>(end - start + 1), std::vector<LocalPose>(bone_count));
    if (want_worlds) out.worlds.assign(static_cast<std::size_t>(end - start + 1), std::vector<Mat4>(bone_count));
    SkeletonEvaluator evaluator(stepper, inputs.substeps, profile_name, inputs.step_seconds);
    evaluator.set_start_frame(static_cast<FrameIndex>(start));
    const long long total_frames = end - start + 1;
    // 「物理关」这条路上也有报告对象：没有步进器时读一份稳定的空步进器，于是 report()/steps() 这份
    // 接口在两条路上都存在，「报告缺席」不是一个状态（空报告的每个字段都等于 EvalOutput 的默认值）。
    NullPhysicsStepper null_stepper;
    PhysicsStepper& physics = stepper != nullptr ? *stepper : null_stepper;
    // 这一趟走的是**唯一那条世界循环**（physics_driver.h 的 drive_physics）：求值器先发布本帧的
    // 姿态通道（世界种子 = 建世界那一刻的姿态），再由它推进这一帧的 N 个子步。physics_probe 走的是
    // 同一条循环、同一个种子。
    PhysicsDriverConfig config;
    config.frames = static_cast<int>(total_frames);
    config.start_frame = static_cast<FrameIndex>(start);
    config.inputs = inputs;
    config.drive_frame = [&evaluator](Scene& target, FrameIndex frame) { evaluator.evaluate(target, frame); };
    config.on_frame_end = [&](FrameIndex frame, int, double) {
        // **每帧**一条（"已烘焙帧 / 总帧数"）。每帧而不是每 N 帧：判据要能判"进度真的跟着
        if (report_progress) {
            report_operator_progress(static_cast<long long>(frame) - start + 1, total_frames);
        }
        if (evaluator.results().empty()) return;
        const std::vector<BonePose>& bones = evaluator.results().front().bones;
        const std::size_t at = static_cast<std::size_t>(static_cast<long long>(frame) - start);
        std::vector<LocalPose>& row = out.poses[at];
        // ★ 非有限闸门（求值范围）★：每一帧每一根骨在**进入求值结果之前**判一次有限性。
        // 非有限 ⇒ ① 记下来（帧号 + 骨名 + 哪一半，判词与总数由调用方说）② **不写进结果**
        // —— 于是就算有人把调用方那道拒绝删掉，产物里也不会是"一个看起来正常的数"。
        // 反证开关（$MMDM_BAKE_NO_NONFINITE_GATE=1）关掉这两条：行为退回到"照抄下去"，
        // 判据的"去掉门就红"因此可以在同一个二进制上复现。
        const bool gate_on = !no_nonfinite_gate_red_arm();
        for (std::size_t i = 0; i < bone_count && i < bones.size(); i++) {
            const BonePose& bone = bones[i];
            const bool finite_position = finite_of(bone.translate);
            const bool finite_rotation = finite_of(bone.rotate);
            const bool finite_world = !want_worlds || finite_of(bone.world);
            if (!finite_position || !finite_rotation || !finite_world) {
                if (gate_on) {
                    out.non_finite_values++;
                    if (out.non_finite.size() < kMaxNonFiniteNames) {
                        const std::string bone_name =
                            !scene.models.empty() && i < scene.models.front().skeleton.bones.size()
                                ? scene.models.front().skeleton.bones[i].name
                                : std::string("(out of range)");
                        std::string what = "frame " + std::to_string(static_cast<long long>(frame)) + " bone " +
                                           std::to_string(i) + " '" + bone_name + "'";
                        if (!finite_position) what += " position";
                        if (!finite_rotation) what += " rotation";
                        if (!finite_world) what += " world";
                        out.non_finite.push_back(what);
                    }
                    continue;   // 非有限值不进求值结果（连"洗成 0"的机会都不给）
                }
            }
            row[i].translate = bone.translate;
            row[i].rotate = bone.rotate;
            // 同一帧、同一次求值的**同一根骨**：这四个量与上面两个一起拷，形态与付与那一趟的结果
            // 从此没有第二个来源。为什么不额外过一道有限闸门：它们只要有一个非有限，上面那两条就
            // 先非有限（translate 是它们的和、rotate 是它们的积再归一化）⇒ 既有那道门已经盖住它们，
            // 多判一次只会改闸门的读数。既有两个字段的值与语义不变。
            row[i].base_translate = bone.base_translate;
            row[i].base_rotate = bone.base_rotate;
            row[i].append_translate = bone.append_translate;
            row[i].append_rotate = bone.append_rotate;
            if (want_worlds) out.worlds[at][i] = bone.world;
        }
    };
    drive_physics(physics, scene, config);
    out.warnings = evaluator.warnings();
    const PhysicsRunReport& report = physics.report();
    out.stepper_warnings = report.warnings;
    out.physics_steps = physics.steps();
    out.settling = report.settling;
    // 收敛残差也要过同一道门：它们进 manifest（产物那一侧），而 manifest 的 JSON 打印器同样会把
    // 非有限值印成 0。max_of 的那笔账（NaN 不许被后面的有限操作数顶掉）在步进器那一端修，
    // 这里判的是"交到产物手上的那份读数是不是有限的"。
    if (!no_nonfinite_gate_red_arm()) {
        const auto note_settling = [&out](const char* field, double value) {
            if (finite_of(value)) return;
            out.non_finite_values++;
            if (out.non_finite.size() < kMaxNonFiniteNames) {
                out.non_finite.push_back(std::string("settling ") + field + " (reported and never judged)");
            }
        };
        note_settling("max_linear_velocity", out.settling.max_linear_velocity);
        note_settling("max_angular_velocity", out.settling.max_angular_velocity);
        note_settling("max_step_displacement", out.settling.max_step_displacement);
    }
    out.has_preroll_end = report.has_preroll_end;
    out.preroll_end = report.preroll_end;
    out.has_start_frame = report.has_start_frame;
    out.start_frame = report.start_frame;
    return out;
}


struct BakedKey {
    FrameIndex frame = 0;
    Vec3 pos;
    Quat rot;
    io::VmdBezier curve[4];
};

struct DenseReasons {
    bool physics_driver = false;
    bool physics_child = false;
    bool ik_link = false;
    bool after_physics = false;
    bool append = false;
    bool any() const { return physics_driver || physics_child || ik_link || after_physics || append; }
};

float axis_value(const Vec3& value, int axis) {
    switch (axis) {
    case 0: return value.x;
    case 1: return value.y;
    default: return value.z;
    }
}

std::uint8_t quantize_unit(float value) {
    if (!(value > 0.0f)) return 0;
    if (value >= 1.0f) return 127;
    const long long rounded = std::lround(static_cast<double>(value) * 127.0);
    return static_cast<std::uint8_t>(rounded < 0 ? 0 : (rounded > 127 ? 127 : rounded));
}

// 由轨迹的两端归一化切线造一条**真实贝塞尔**：控制点 (0,0) (1/3, t0/3) (2/3, 1-t1/3) (1,1)，
// 再按 VMD 的 8 位量化落字节。x/127、y/127 是读侧 motion_sampler 与 mmd_tools importer 的同一套读法；
// t0=t1=1 给出严格线性（42,42,85,85），t0=t1=0 给出「起步就到位再平走」的那一端。
io::VmdBezier curve_from_tangents(float t0, float t1) {
    const float y1 = std::fmax(0.0f, std::fmin(1.0f, t0 / 3.0f));
    const float y2 = std::fmax(0.0f, std::fmin(1.0f, 1.0f - t1 / 3.0f));
    io::VmdBezier curve;
    curve.x1 = 42;   // (1/3) * 127 = 42.3
    curve.x2 = 85;   // (2/3) * 127 = 84.7
    curve.y1 = quantize_unit(y1);
    curve.y2 = quantize_unit(y2);
    return curve;
}

float slope_at(const std::vector<float>& values, const std::vector<BakedKey>& keys, std::size_t i) {
    const std::size_t n = values.size();
    if (n < 2) return 0.0f;
    if (i == 0 || i + 1 >= n) {
        const std::size_t at = i == 0 ? 0 : n - 2;
        const float span = static_cast<float>(keys[at + 1].frame - keys[at].frame);
        return span > 0.0f ? (values[at + 1] - values[at]) / span : 0.0f;
    }
    const float back_span = static_cast<float>(keys[i].frame - keys[i - 1].frame);
    const float fwd_span = static_cast<float>(keys[i + 1].frame - keys[i].frame);
    const float back = back_span > 0.0f ? (values[i] - values[i - 1]) / back_span : 0.0f;
    const float fwd = fwd_span > 0.0f ? (values[i + 1] - values[i]) / fwd_span : 0.0f;
    return 0.5f * (back + fwd);
}

// 逐帧稠密的骨骼：插值曲线从**实际轨迹**推出来，而不是常量默认块。
void derive_dense_curves(std::vector<BakedKey>& keys) {
    const std::size_t n = keys.size();
    if (n == 0) return;
    if (n == 1) {
        for (int channel = 0; channel < 4; channel++) keys[0].curve[channel] = io::VmdBezier{};
        return;
    }
    for (int axis = 0; axis < 3; axis++) {
        std::vector<float> values(n);
        for (std::size_t i = 0; i < n; i++) values[i] = axis_value(keys[i].pos, axis);
        for (std::size_t i = 0; i + 1 < n; i++) {
            const float span = static_cast<float>(keys[i + 1].frame - keys[i].frame);
            const float delta = values[i + 1] - values[i];
            float t0 = 1.0f;
            float t1 = 1.0f;
            if (span > 0.0f && std::fabs(delta) > 1.0e-9f) {
                t0 = slope_at(values, keys, i) * span / delta;
                t1 = slope_at(values, keys, i + 1) * span / delta;
            }
            keys[i].curve[axis] = curve_from_tangents(t0, t1);
        }
        keys[n - 1].curve[axis] = keys[n - 2].curve[axis];
    }
    // 旋转通道：被插值的标量是相邻两键的 slerp 参数，所以轨迹量取「相邻键之间的夹角」（逐区间一条）。
    std::vector<float> angles(n - 1);
    for (std::size_t i = 0; i + 1 < n; i++) angles[i] = quat_angle_between(keys[i].rot, keys[i + 1].rot);
    for (std::size_t i = 0; i + 1 < n; i++) {
        const float span = static_cast<float>(keys[i + 1].frame - keys[i].frame);
        const float delta = angles[i];
        float t = 1.0f;
        if (span > 0.0f && delta > 1.0e-6f) {
            float slope = delta / span;
            if (n >= 3) {
                if (i == 0) {
                    slope = (angles[1] - angles[0]) / static_cast<float>(keys[2].frame - keys[1].frame);
                } else if (i + 1 >= angles.size()) {
                    slope = (angles[i] - angles[i - 1]) / static_cast<float>(keys[i + 1].frame - keys[i].frame);
                } else {
                    const float back =
                        (angles[i] - angles[i - 1]) / static_cast<float>(keys[i + 1].frame - keys[i].frame);
                    const float fwd =
                        (angles[i + 1] - angles[i]) / static_cast<float>(keys[i + 2].frame - keys[i + 1].frame);
                    slope = 0.5f * (back + fwd);
                }
            }
            t = slope * span / delta;
        }
        keys[i].curve[3] = curve_from_tangents(t, t);
    }
    keys[n - 1].curve[3] = keys[n - 2].curve[3];
}

io::VmdBezier to_vmd_curve(const InterpolationCurve& curve) {
    io::VmdBezier out;
    out.x1 = curve.x1;
    out.y1 = curve.y1;
    out.x2 = curve.x2;
    out.y2 = curve.y2;
    return out;
}

void fill_bone_key(io::VmdBoneKey& key, const std::string& name, const BakedKey& source) {
    key.bone_name = name;
    key.frame = static_cast<std::uint32_t>(source.frame);
    key.position[0] = source.pos.x;
    key.position[1] = source.pos.y;
    key.position[2] = source.pos.z;
    key.rotation[0] = source.rot.x;
    key.rotation[1] = source.rot.y;
    key.rotation[2] = source.rot.z;
    key.rotation[3] = source.rot.w;
    for (int channel = 0; channel < 4; channel++) key.curve[channel] = source.curve[channel];
}

}  // namespace

Operator make_bake_operator() {
    Operator op;
    op.name = "bake";
    op.summary =
        "bake a model, a motion and physics into a plain FK motion (VMD) plus a manifest";
    op.params = {
        {"model", true, true, "PMX/PMD file to read (one model instance per run)"},
        {"motion", false, true, "VMD motion file to read (optional; without it the model stays at its rest pose)"},
        {"output-dir", false, true,
         "directory for the baked motion and its manifest (give exactly one of --output-dir and --output)"},
        {"output", false, true, "alias of --output-dir (at most one of the two)"},
        {"profile", false, true,
         "physics profile name or .json path (default: the built-in equivalent of profiles/stable.json, with a warning)"},
        {"profile-sha256", false, true,
         "the caller's expectation for the profile's fingerprint (the sha256 of the file's bytes, or of the built-in "
         "values' canonical text): it must equal the fingerprint of the profile this run actually read, else the bake "
         "refuses instead of baking with a profile nobody asked for. This is how a session hands its profile over "
         "(path + fingerprint + effective values), so a file that changed since the session resolved it is caught here"},
        {"substeps", false, true,
         "physics substeps per frame (default: the profile's own default); needs --physics on"},
        {"start", false, true,
         "first frame of the bake (default 0): the physics world is seeded for this frame and this frame then advances its "
         "substeps like every other visible frame, so it means start simulating here, not clip out a range -- to clip, bake "
         "0..end and cut afterwards. How it is seeded depends on the pre-roll: with the pre-roll on, the world is seeded at "
         "the modeling rest pose, eased to this frame's animated pose and held for the profile's hold steps; with it off "
         "(0,0), the world is built straight from this frame's pose with zero velocities. The start frame is recorded in the "
         "manifest"},
        {"end", false, true, "last frame to bake (default: the motion's last key)"},
        {"physics", false, true,
         "on (default) or off: off drops the physics stepper, so the baked motion carries the FK/IK pose only"},
        {"gravity", false, true,
         "override the profile's gravity for this run: x,y,z in MMD units (default: the profile's own gravity). The "
         "session hands its **effective** gravity over this way -- the project file's gravity is a real project input, "
         "so the window and the export must eat the same one -- and the manifest then records the effective value plus "
         "the fact that it came from outside the profile"},
        {"preroll", false, true,
         "override the profile's pre-roll lengths for this run: <blend_steps>,<hold_steps>, both counted in physics "
         "steps and both >= 0 (0,0 = off). The override does not change the profile's name, and the manifest records "
         "both the effective lengths and that they came from the command line; needs --physics on"},
        {"ground-truth", false, true,
         "also write the evaluated bone world matrices per frame as JSONL (the same layout as dump_bones --format json): what the bake has to reproduce"},
        {"stamp", false, true,
         "1 = also record generated_at_utc in the manifest (for people, never part of the determinism check); 0 (default) = no timestamp"},
    };
    // （所以像 --output/--output-dir 同时给那样"拒绝 = 什么都没做"，连目录都不会被建出来）。
    op.flag_scope_error = bake_flag_scope_error;
    op.execute = [](const Params& params) -> OperatorResult {
        OperatorResult result;
        auto get = [&params](const char* key) -> std::string {
            const auto it = params.find(key);
            return it == params.end() ? std::string() : it->second;
        };
        auto info = [&result](const std::string& text) {
            result.log.push_back(log_line(LogLevel::Info, text));
        };
        auto warn = [&result](const std::string& text) { result.log.push_back(log_line(LogLevel::Warn, text)); };

        const std::string model_path = get("model");
        if (model_path.empty()) return fail("bake requires --model <pmx>");
        std::string output_dir = get("output-dir");
        if (output_dir.empty()) output_dir = get("output");
        if (output_dir.empty()) return fail("bake requires --output-dir <dir> (or --output <dir>)");

        bool physics_on = true;
        if (!get("physics").empty() && !parse_switch(get("physics"), physics_on)) {
            return fail("--physics expects on/off (or 1/0), got '" + get("physics") + "'");
        }
        bool stamp = false;
        if (!get("stamp").empty() && !parse_switch(get("stamp"), stamp)) {
            return fail("--stamp expects 0 or 1, got '" + get("stamp") + "'");
        }
        const std::string ground_truth_path = get("ground-truth");

        ModelInstance model;
        std::string error;
        LoadStats load_stats;
        if (!load_model_file(model_path, model, error, &load_stats)) {
            return fail("cannot read model '" + model_path + "': " + error);
        }
        const std::string motion_path = get("motion");
        Motion camera_motion;
        bool has_motion = false;
        std::size_t source_bone_keys = 0;
        if (!motion_path.empty()) {
            MotionLoadStats motion_stats;
            if (!load_motion_file(motion_path, model, camera_motion, error, &motion_stats)) {
                return fail("cannot read motion '" + motion_path + "': " + error);
            }
            has_motion = true;
            source_bone_keys = model.motion.bone_keyframe_count();
        }

        char buffer[1024];
        std::snprintf(buffer, sizeof(buffer),
                      "bake: model '%s' (%zu bones, %zu rigid bodies, %zu joints)%s, motion '%s' (%zu bone keys, "
                      "%zu morph keys)",
                      model.name.c_str(), model.skeleton.bones.size(), model.rigid_bodies.size(), model.joints.size(),
                      has_motion ? "" : " and no motion (rest pose)",
                      motion_path.empty() ? "(none)" : motion_path.c_str(), source_bone_keys,
                      model.motion.morph_keyframe_count());
        info(buffer);
        for (const SceneWarning& warning : model.warnings) {
            warn(warning.code + ": " + warning.message);
        }

        PhysicsProfileLoad profile_load;
        const std::string profile_param = get("profile");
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
        for (const std::string& line : profile_load.log) result.log.push_back(line);
        if (!profile_load.ok()) {
            for (const std::string& line : profile_load.errors) result.log.push_back(log_line(LogLevel::Fail, line));
            for (const std::string& line : profile_load.errors) std::cerr << "[FAIL] " << line << std::endl;
            result.ok = false;
            return result;
        }
        PhysicsProfile profile = profile_load.profile;
        if (profile.origin == PhysicsProfile::Origin::BuiltinDefault && !profile_param.empty()) {
            warn("bake.physics_profile_builtin_default: --profile '" + profile_param +
                 "' could not be located as a file, so the built-in default was used instead (see the WARN above)");
        }

        // 调用方交过来的**身份**（T05）：这一趟真正读到的那一份必须与它给的那个指纹逐位相同。窗口可以在
        // 盘上那份 profile 被改过之后才导出 —— 那时"按路径再读一份"会静默换成另一份内容，产物就不再是
        // 窗口里看见的那个世界。对不上就点名拒绝，一个字节都不写。
        const std::string expected_profile_sha = get("profile-sha256");
        if (!expected_profile_sha.empty()) {
            std::string fingerprint_error;
            const std::string actual_profile_sha = profile_source_sha256(profile, &fingerprint_error);
            if (actual_profile_sha.empty()) {
                return fail("cannot hash the physics profile this run resolved (" +
                            (profile.source_path.empty() ? std::string("built-in default") : profile.source_path) +
                            "): " + fingerprint_error);
            }
            if (actual_profile_sha != expected_profile_sha) {
                return fail("--profile-sha256 expects " + expected_profile_sha +
                            ", but the profile this run resolved (" + profile.origin_name() + ": " +
                            (profile.source_path.empty() ? std::string("built-in default") : profile.source_path) +
                            ") is " + actual_profile_sha +
                            " -- the profile the caller resolved and the one this run would read are not the same "
                            "bytes (the file changed since, or the expectation is wrong); refusing instead of baking "
                            "with a profile nobody asked for");
            }
            info("bake: the profile fingerprint handed over by the caller matches the one this run read: " +
                 actual_profile_sha);
        }

        int substeps = profile.substeps;
        if (!get("substeps").empty()) {
            long long value = 0;
            if (!parse_int(get("substeps"), value) || value < 1 || value > 1024) {
                return fail("--substeps must be an integer in [1, 1024], got '" + get("substeps") + "'");
            }
            substeps = static_cast<int>(value);
        }
        // 越权的 N 与别的入口同一个结论：**拒绝**，不是「发一条 WARN 再往下跑」—— 后者会让同一个非法组合
        // 在 bake 上是 rc=0、在 probe/eval_probe/export_abc/GUI 上是 rc≠0，于是「入口之间可以互相替代」
        // 这个假设还站得住。manifest 记了覆写不等于允许造一个「与任何记录过的东西都不可比」的产品
        // （profile 的 notes 自己写着附加阻尼与子步数不可复合），而拒绝是唯一能让人当场知道的形状。
        // 判词与 probe/eval_probe/export_abc 逐字同一条：换一个入口就要重读一遍才算数。
        if (!profile.allows_substeps(substeps)) {
            return fail("--substeps " + std::to_string(substeps) + " is not allowed by the profile '" +
                        profile.name + "' (allowed " + profile.allowed_substeps_text() +
                        "): the substep count is the physical discretisation, so a value outside the profile "
                        "would make the result incomparable with anything recorded");
        }

        // --preroll 覆写的是这一次运行的**有效值**：它不改 profile 名、不写回文件，
        // 「覆写发生过」由 manifest 的有效输入集记下来（名字一样但值不同是合法的）。
        std::string preroll_source = "profile";
        if (!get("preroll").empty()) {
            int blend_steps = 0;
            int hold_steps = 0;
            std::string preroll_error;
            if (!parse_preroll_override(get("preroll"), blend_steps, hold_steps, preroll_error)) {
                return fail(preroll_error);
            }
            profile.preroll.blend_steps = blend_steps;
            profile.preroll.hold_steps = hold_steps;
            preroll_source = "override";
        }
        // --gravity 覆写的同样是**有效值**（T07）：工程文件里那一格是用户输入，会话把有效重力交到这里，
        // 于是"窗口里跑的"与"导出烘的"是同一个世界。manifest 记有效值 + 它是从哪来的。
        std::string gravity_source = "profile";
        if (!get("gravity").empty()) {
            Vec3 gravity;
            std::string gravity_error;
            if (!parse_gravity_text(get("gravity"), gravity, gravity_error)) return fail(gravity_error);
            profile.gravity = gravity;
            gravity_source = "override";
        }
        const std::string substeps_source = get("substeps").empty() ? std::string("profile") : std::string("override");

        long long start = 0;
        long long end = has_motion ? static_cast<long long>(model.motion.max_frame) : 0;
        if (!get("start").empty() && !parse_int(get("start"), start)) {
            return fail("--start must be an integer, got '" + get("start") + "'");
        }
        if (!get("end").empty() && !parse_int(get("end"), end)) {
            return fail("--end must be an integer, got '" + get("end") + "'");
        }
        if (start < 0 || end < 0) return fail("--start/--end must not be negative");
        if (end < start) {
            return fail("--end (" + std::to_string(end) + ") is before --start (" + std::to_string(start) + ")");
        }
        const long long frame_count = end - start + 1;
        const std::size_t bone_count = model.skeleton.bones.size();
        if (bone_count == 0) return fail("bake: model '" + model_path + "' has no bones, there is nothing to bake");

        Scene scene;
        scene.models.push_back(std::move(model));
        scene.timeline.start = static_cast<FrameIndex>(start);
        scene.timeline.end = static_cast<FrameIndex>(end);
        scene.timeline.fps = kTimelineFPS;

        std::unique_ptr<PhysicsStepper> stepper;
        if (physics_on) stepper = make_bullet_physics_stepper(profile);
        const Vec3 *gravity_override = gravity_source == "override" ? &profile.gravity : nullptr;
        const ResolvedPhysicsInputs inputs =
            physics_on ? resolve_physics_inputs(profile, substeps, gravity_override, "override")
                       : resolve_physics_inputs_without_physics(substeps);
        const EvalOutput ground_truth =
            evaluate_range(scene, stepper.get(), inputs, profile.name, start, end, !ground_truth_path.empty(),
                           /*report_progress=*/true);
        if (!ground_truth.non_finite.empty()) {
            return fail(non_finite_eval_error(ground_truth, "the baked frames"));
        }
        const ModelInstance& baked_model = scene.models[0];
        const DeformSkeleton& skeleton = baked_model.skeleton;

        std::snprintf(buffer, sizeof(buffer),
                      "bake: evaluated frames %lld..%lld (%lld frames) x %zu bones | physics %s (profile '%s', %d "
                      "substep(s), %lld step(s), gravity %.6g/%.6g/%.6g)",
                      start, end, frame_count, bone_count,
                      physics_on
                          ? "on"
                          : "OFF: no stepper was supplied, so physics driven bones stay at their animated pose",
                      profile.name.c_str(), substeps, ground_truth.physics_steps,
                      static_cast<double>(profile.gravity.x), static_cast<double>(profile.gravity.y),
                      static_cast<double>(profile.gravity.z));
        info(buffer);
        if (profile.preroll.blend_steps > 0 || profile.preroll.hold_steps > 0) {
            std::snprintf(buffer, sizeof(buffer),
                          "bake: start frame %lld -- the physics world is seeded at the modeling rest pose, eases "
                          "over %d physics step(s) with zero velocity at both ends to THIS frame's animated pose, "
                          "holds %d step(s) (%s), and only then does this frame advance its own %d substep(s) like "
                          "every other visible frame: the pre-roll is part of the world seed and never shows up in "
                          "the frame numbers, so the delivered frame %lld is still the first visible frame",
                          start, profile.preroll.blend_steps, profile.preroll.hold_steps,
                          preroll_source == "override" ? "overridden on the command line" : "from the profile",
                          substeps, start);
        } else {
            std::snprintf(buffer, sizeof(buffer),
                          "bake: start frame %lld -- the physics world is rebuilt here from THIS frame's animated "
                          "pose with zero velocities, and this frame then advances its substeps like every other "
                          "visible frame: every visible frame advances N substeps, so the delivered frame %lld is the "
                          "first one that already carries physics",
                          start, start);
        }
        info(buffer);
        for (const std::string& line : ground_truth.stepper_warnings) result.log.push_back(line);
        for (const EvalWarning& warning : ground_truth.warnings) {
            warn(warning.code + ": " + warning.message);
        }

        // 起始姿态可行性：两个单帧快照、两个口径分开，**零容差**（盒子直接来自资产字节）。
        // 只报不判：动作不可行或动作与模型不适配不是软件的责任，所以既不发 FAIL，
        // 也不会因此自动延长预滚。
        if (physics_on) {
            const auto family_text = [](const char* family_label, const JointBoxFamily& family, bool angular) {
                const char* axis_name = family.worst_axis == 0 ? "x" : (family.worst_axis == 1 ? "y" : "z");
                char text[320];
                if (family.violating == 0) {
                    std::snprintf(text, sizeof(text), "%s %d/%d in range", family_label, family.judged, family.judged);
                    return std::string(text);
                }
                if (angular) {
                    std::snprintf(text, sizeof(text),
                                  "%s %d/%d out of range (worst joint '%s' axis %s by %.3f degrees)", family_label,
                                  family.violating, family.judged, family.worst_joint.c_str(), axis_name,
                                  family.worst_excess * 180.0 / 3.14159265358979323846);
                } else {
                    std::snprintf(text, sizeof(text),
                                  "%s %d/%d out of range (worst joint '%s' axis %s by %.6f MMD units)", family_label,
                                  family.violating, family.judged, family.worst_joint.c_str(), axis_name,
                                  family.worst_excess);
                }
                return std::string(text);
            };
            std::string feasibility_worst;
            const auto snapshot_report = [&](const char* label, const PhysicsFeasibilitySnapshot& snapshot) {
                const std::string line =
                    std::string("bake: start pose feasibility (zero tolerance, the boxes come from the asset), ") +
                    label + " frame " + std::to_string(snapshot.frame) + ": " +
                    family_text("translation", snapshot.boxes.translation, false) + " | " +
                    family_text("angular", snapshot.boxes.angular, true);
                info(line);
                if (snapshot.boxes.translation.violating > 0 || snapshot.boxes.angular.violating > 0) {
                    if (!feasibility_worst.empty()) feasibility_worst += " | ";
                    feasibility_worst += std::string(label) + ": " +
                                        family_text("translation", snapshot.boxes.translation, false) + ", " +
                                        family_text("angular", snapshot.boxes.angular, true);
                }
            };
            if (ground_truth.has_preroll_end) {
                snapshot_report("pre-roll end frame", ground_truth.preroll_end);
            }
            if (ground_truth.has_start_frame) {
                snapshot_report("visible start frame", ground_truth.start_frame);
            }
            if (!feasibility_worst.empty()) {
                warn("bake.start_pose_infeasible: at least one joint is outside its own limit box at zero "
                     "tolerance -- " + feasibility_worst +
                     ". A WARNING, never a failure: an infeasible start pose is the motion's or the model's "
                     "business, and the pre-roll is never extended automatically. The two box families are judged "
                     "separately on purpose: the translation box covers the joints whose two bodies follow bones, "
                     "the angular box covers the joints that contain a physics-and-bone-position-aligned body, and "
                     "the angular reading would report a flood of false positives for the first family.");
            }
        }

        std::vector<DenseReasons> dense(bone_count);
        std::vector<char> host_physics_mode1(bone_count, 0);
        for (const RigidBody& body : baked_model.rigid_bodies) {
            if (body.bone < 0 || static_cast<std::size_t>(body.bone) >= bone_count) continue;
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
            const Bone& bone = skeleton.bones[i];
            if (bone.deform_after_physics) dense[i].after_physics = true;
            const BoneAppend& append = bone.append;
            if (append.parent >= 0 && static_cast<std::size_t>(append.parent) < bone_count && !append.external &&
                (append.translation || append.orientation) && append.ratio != 0.0f) {
                dense[i].append = true;
            }
            if (!bone.ik.enabled) continue;
            ik_bone_names.push_back(bone.name);
            for (const IkJointLimit& limit : bone.ik.joint_limits) {
                if (limit.bone >= 0 && static_cast<std::size_t>(limit.bone) < bone_count) {
                    dense[static_cast<std::size_t>(limit.bone)].ik_link = true;
                }
            }
        }
        for (const std::string& name : ik_bone_names) {
            const std::size_t bytes = io::utf8_to_ansi(name).size();
            if (bytes > 15) {
                warn("bake.ik_bone_name_too_long: the IK bone '" + name + "' needs " + std::to_string(bytes) +
                     " CP932 bytes but the VMD IK name field keeps only 15, so the frame-0 IK-off key cannot name "
                     "it: a consumer that matches IK bones by name will keep solving that chain, and the baked bone "
                     "values are already the solved ones, so the chain would be solved twice");
            }
        }

        std::vector<int> source_track(bone_count, -1);
        std::size_t unmatched_tracks = 0;
        for (std::size_t t = 0; t < baked_model.motion.bone_tracks.size(); t++) {
            const BoneIndex bone = skeleton.find(baked_model.motion.bone_tracks[t].bone_name);
            if (bone < 0) {
                unmatched_tracks++;
                continue;
            }
            if (source_track[static_cast<std::size_t>(bone)] < 0) {
                source_track[static_cast<std::size_t>(bone)] = static_cast<int>(t);
            }
        }
        if (unmatched_tracks > 0) {
            warn("bake.motion_tracks_dropped: " + std::to_string(unmatched_tracks) + " of " +
                 std::to_string(baked_model.motion.bone_tracks.size()) +
                 " bone tracks in the source motion name a bone this model does not have; they are inert for this "
                 "instance and are not copied into the baked file");
        }

        std::size_t count_physics_driver = 0;
        std::size_t count_physics_child = 0;
        std::size_t count_ik_link = 0;
        std::size_t count_after_physics = 0;
        std::size_t count_append = 0;
        for (std::size_t i = 0; i < bone_count; i++) {
            if (dense[i].physics_driver) count_physics_driver++;
            if (dense[i].physics_child) count_physics_child++;
            if (dense[i].ik_link) count_ik_link++;
            if (dense[i].after_physics) count_after_physics++;
            if (dense[i].append) count_append++;
        }

        std::vector<std::vector<BakedKey>> baked(bone_count);
        std::size_t dense_bones = 0;
        std::size_t sparse_bones = 0;
        std::size_t empty_bones = 0;
        std::size_t sparse_keys_out = 0;
        for (std::size_t i = 0; i < bone_count; i++) {
            std::vector<BakedKey>& keys = baked[i];
            if (dense[i].any()) {
                dense_bones++;
                keys.resize(static_cast<std::size_t>(frame_count));
                for (long long f = start; f <= end; f++) {
                    const std::size_t at = static_cast<std::size_t>(f - start);
                    keys[at].frame = static_cast<FrameIndex>(f);
                    keys[at].pos = ground_truth.poses[at][i].translate;
                    keys[at].rot = ground_truth.poses[at][i].rotate;
                    for (int channel = 0; channel < 4; channel++) keys[at].curve[channel] = io::VmdBezier{};
                }
                continue;
            }
            const int track = source_track[i];
            if (track < 0 || baked_model.motion.bone_tracks[static_cast<std::size_t>(track)].keyframes.empty()) {
                empty_bones++;
                continue;
            }
            sparse_bones++;
            const BoneTrack& source = baked_model.motion.bone_tracks[static_cast<std::size_t>(track)];
            keys.resize(source.keyframes.size());
            for (std::size_t k = 0; k < source.keyframes.size(); k++) {
                const BoneKeyframe& keyframe = source.keyframes[k];
                BakedKey& key = keys[k];
                key.frame = keyframe.frame;
                key.pos = keyframe.translation;
                key.rot = quat_normalize(Quat{keyframe.rotation.x, keyframe.rotation.y, keyframe.rotation.z,
                                              keyframe.rotation.w});
                key.curve[io::kVmdChannelX] = to_vmd_curve(keyframe.ix);
                key.curve[io::kVmdChannelY] = to_vmd_curve(keyframe.iy);
                key.curve[io::kVmdChannelZ] = to_vmd_curve(keyframe.iz);
                key.curve[io::kVmdChannelRotation] = to_vmd_curve(keyframe.irotation);
            }
            sparse_keys_out += keys.size();
        }
        std::snprintf(buffer, sizeof(buffer),
                      "bake: key layout: %zu of %zu bones need per-frame keys (physics driver %zu, physics child "
                      "%zu, ik link %zu, deform-after-physics %zu, append %zu; categories overlap) | %zu FK bones "
                      "keep the source motion's own %zu sparse keys | %zu bones have no keys at all (rest pose)",
                      dense_bones, bone_count, count_physics_driver, count_physics_child, count_ik_link,
                      count_after_physics, count_append, sparse_bones, sparse_keys_out, empty_bones);
        info(buffer);
        if (!baked_model.motion.ik_tracks.empty()) {
            warn("bake.ik_keys_replaced: the source motion carries " +
                 std::to_string(baked_model.motion.ik_tracks.size()) +
                 " IK on/off tracks; the bake does not copy them -- it writes a single IK-off key at frame 0 for "
                 "every IK bone, because the baked bone values are already the solved ones");
        }

        std::error_code ec;
        std::filesystem::create_directories(std::filesystem::path(io::utf8_to_wide(output_dir)), ec);
        if (ec) return fail("cannot create output directory '" + output_dir + "': " + ec.message());
        const std::string vmd_name = file_stem(model_path) + "_baked.vmd";
        const std::string vmd_path = join_path(output_dir, vmd_name);
        const std::string vmd_staging_path = vmd_path + "." + unique_suffix("staging");
        auto fail_bake = [&](const std::string& message) {
            remove_staging_file(vmd_staging_path);
            return fail(message);
        };
        const std::string model_display_name = baked_model.name.empty() ? file_stem(model_path) : baked_model.name;

        auto build_file = [&](const std::vector<std::vector<BakedKey>>& tracks) {
            io::VmdFile file;
            file.version = 2;
            file.model_name = model_display_name;
            for (std::size_t b = 0; b < bone_count; b++) {
                for (const BakedKey& key : tracks[b]) {
                    io::VmdBoneKey out;
                    fill_bone_key(out, skeleton.bones[b].name, key);
                    file.bone_keys.push_back(out);
                }
            }
            // 形态键原样搬：形态是稀疏的，而骨骼形态会改变静止姿态（base TRS），
            // 所以消费端必须能等价重放它们，否则「按纯 FK 播放得到同样结果」不成立。
            for (const MorphTrack& track : baked_model.motion.morph_tracks) {
                for (const MorphKeyframe& key : track.keyframes) {
                    io::VmdMorphKey out;
                    out.morph_name = track.morph_name;
                    out.frame = static_cast<std::uint32_t>(key.frame);
                    out.weight = key.weight;
                    file.morph_keys.push_back(out);
                }
            }
            // 帧 0 的 IK 关闭键：消费者不再自己解 IK。相机/光照键不写：烘的是模型的动作。
            if (!ik_bone_names.empty()) {
                io::VmdIkKey ik;
                ik.frame = 0;
                ik.visible = true;
                for (const std::string& name : ik_bone_names) {
                    io::VmdIkEnable entry;
                    entry.bone_name = name;
                    entry.enabled = false;
                    ik.ik_enables.push_back(entry);
                }
                file.ik_keys.push_back(ik);
            }
            return file;
        };

        bool replay_warnings_shown = false;
        auto replay = [&](std::vector<std::vector<LocalPose>>& out_poses) -> bool {
            ModelInstance replay_model;
            std::string replay_error;
            if (!load_model_file(model_path, replay_model, replay_error, nullptr)) {
                error = "cannot re-read the model for the self-consistency replay: " + replay_error;
                return false;
            }
            Motion replay_camera;
            if (!load_motion_file(vmd_staging_path, replay_model, replay_camera, replay_error, nullptr)) {
                error = "cannot re-read the candidate baked motion '" + vmd_staging_path + "': " + replay_error;
                return false;
            }
            if (!replay_warnings_shown) {
                replay_warnings_shown = true;
                for (const SceneWarning& warning : replay_model.warnings) {
                    if (warning.code.compare(0, 4, "vmd.") == 0) {
                        warn("replay: " + warning.code + ": " + warning.message);
                    }
                }
            }
            Scene replay_scene;
            replay_scene.models.push_back(std::move(replay_model));
            replay_scene.timeline = scene.timeline;
            EvalOutput replayed = evaluate_range(replay_scene, nullptr,
                                                 resolve_physics_inputs_without_physics(substeps), std::string(),
                                                 start, end, false);
            if (!replayed.non_finite.empty()) {
                // 重放那一趟也过同一道门：它写的是同一批帧号，非有限值进去，自洽核对的残差就
                // 变成 NaN，而残差会被用来"修正"关键帧 —— 修出来的就是 NaN 关键帧。
                error = non_finite_eval_error(replayed, "the self-consistency replay");
                return false;
            }
            out_poses = std::move(replayed.poses);
            return true;
        };

        float residual_position = 0.0f;
        float residual_angle = 0.0f;
        std::size_t compared_samples = 0;
        int iterations_used = 0;
        std::vector<std::vector<LocalPose>> replayed_poses;
        for (int iteration = 0; iteration < kMaxIterations; iteration++) {
            iterations_used = iteration + 1;
            //   进度条量的仍然是"帧"，而"还在干什么"是**说出来**的（不拿一根假条骗人，
            //   也不给这一段编一个权重：那才是假进度）。
            report_operator_stage("self-consistency", iteration + 1, kMaxIterations);
            {
                std::vector<std::uint8_t> candidate_bytes;
                std::string write_error;
                std::vector<std::string> write_warnings;
                if (!io::write_vmd_bytes(build_file(baked), candidate_bytes, &write_error, &write_warnings)) {
                    return fail_bake("cannot encode the baked VMD for '" + vmd_path + "': " + write_error);
                }
                if (iteration == 0) {
                    for (const std::string& text : write_warnings) warn("vmd: " + text);
                }
                if (!write_staging_file(vmd_staging_path, candidate_bytes.data(), candidate_bytes.size(),
                                        &write_error)) {
                    return fail_bake("cannot write '" + vmd_path + "': " + write_error);
                }
            }
            if (!replay(replayed_poses)) return fail_bake(error);

            residual_position = 0.0f;
            residual_angle = 0.0f;
            compared_samples = 0;
            const bool apply_correction = iteration + 1 < kMaxIterations;
            for (std::size_t b = 0; b < bone_count; b++) {
                for (BakedKey& key : baked[b]) {
                    if (key.frame < start || key.frame > end) continue;
                    const std::size_t at = static_cast<std::size_t>(key.frame - start);
                    const LocalPose& truth = ground_truth.poses[at][b];
                    const LocalPose& recon = replayed_poses[at][b];
                    const Vec3 delta = truth.translate - recon.translate;
                    residual_position = std::fmax(residual_position, length(delta));
                    residual_angle = std::fmax(residual_angle, quat_angle_between(truth.rotate, recon.rotate));
                    compared_samples++;
                    if (!apply_correction) continue;
                    if (length(delta) > 0.0f) key.pos = key.pos + delta;
                    const Quat fix = quat_normalize(quat_mul(truth.rotate, quat_conjugate(recon.rotate)));
                    key.rot = quat_normalize(quat_mul(fix, key.rot));
                }
            }
            std::snprintf(buffer, sizeof(buffer),
                          "bake: self-consistency iteration %d/%d: max |dpos| = %.3e, max rotation error = %.3e rad "
                          "over %zu in-range keys",
                          iteration + 1, kMaxIterations, static_cast<double>(residual_position),
                          static_cast<double>(residual_angle), compared_samples);
            info(buffer);
            if (residual_position <= kConvergedPosition && residual_angle <= kConvergedAngle) break;
        }

        report_operator_stage("final-check", 1, 1);
        for (std::size_t b = 0; b < bone_count; b++) {
            if (dense[b].any()) derive_dense_curves(baked[b]);
        }
        std::vector<std::uint8_t> final_bytes;
        {
            std::string write_error;
            std::vector<std::string> write_warnings;
            if (!io::write_vmd_bytes(build_file(baked), final_bytes, &write_error, &write_warnings)) {
                return fail_bake("cannot encode the baked VMD for '" + vmd_path + "': " + write_error);
            }
            if (!write_staging_file(vmd_staging_path, final_bytes.data(), final_bytes.size(), &write_error)) {
                return fail_bake("cannot write '" + vmd_path + "': " + write_error);
            }
        }
        {
            if (!replay(replayed_poses)) return fail_bake(error);
            residual_position = 0.0f;
            residual_angle = 0.0f;
            compared_samples = 0;
            for (std::size_t b = 0; b < bone_count; b++) {
                for (const BakedKey& key : baked[b]) {
                    if (key.frame < start || key.frame > end) continue;
                    const std::size_t at = static_cast<std::size_t>(key.frame - start);
                    const LocalPose& truth = ground_truth.poses[at][b];
                    const LocalPose& recon = replayed_poses[at][b];
                    residual_position = std::fmax(residual_position, length(truth.translate - recon.translate));
                    residual_angle = std::fmax(residual_angle, quat_angle_between(truth.rotate, recon.rotate));
                    compared_samples++;
                }
            }
            std::snprintf(buffer, sizeof(buffer),
                          "bake: self-consistency (baked VMD -> our reader + SkeletonEvaluator, pure FK, IK off): max "
                          "|dpos| = %.3e MMD units, max rotation error = %.3e rad over %zu samples (%lld frames x "
                          "%zu bones), %d iteration(s)",
                          static_cast<double>(residual_position), static_cast<double>(residual_angle),
                          compared_samples, frame_count, bone_count, iterations_used);
            info(buffer);
        }

        // 摘要算在**改名之前**、算在**手里这批字节**上：算子已经不重新打开自己的产物了，
        // 所以"另一个进程恰好占着它"能影响的只剩下面这一次改名。
        const std::string vmd_sha = sha256_bytes(final_bytes);
        const long long vmd_bytes = static_cast<long long>(final_bytes.size());
        std::string hash_error;

        // 正式路径由**这一次**改名一次性建立：自洽核对里那些候选版本只存在于暂存名上，
        // 所以读正式路径的人要么看不见文件，要么看见的就是上面这批 final_bytes。
        std::error_code install_error;
        std::filesystem::rename(std::filesystem::path(io::utf8_to_wide(vmd_staging_path)),
                                std::filesystem::path(io::utf8_to_wide(vmd_path)), install_error);
        if (install_error) {
            return fail_bake("cannot install the baked VMD as '" + vmd_path + "': renaming '" + vmd_staging_path +
                             "' failed: " + system_error_text(install_error));
        }


        std::size_t baked_bone_keys = 0;
        for (const std::vector<BakedKey>& keys : baked) baked_bone_keys += keys.size();
        const std::size_t dense_key_count = baked_bone_keys - sparse_keys_out;
        std::snprintf(buffer, sizeof(buffer),
                      "bake: wrote %s (%lld bytes, sha256 %s): %zu bone keys (%zu on %zu per-frame-dense bones, %zu on "
                      "%zu FK bones), %zu morph keys, %zu IK-off key(s) covering %zu IK bone(s)",
                      vmd_path.c_str(), vmd_bytes, vmd_sha.c_str(), baked_bone_keys, dense_key_count, dense_bones,
                      sparse_keys_out, sparse_bones, baked_model.motion.morph_keyframe_count(),
                      ik_bone_names.empty() ? static_cast<std::size_t>(0) : static_cast<std::size_t>(1),
                      ik_bone_names.size());
        info(buffer);

        // 报出**自己刚写的**那一份（摘要与字节数取自内存里的 final_bytes），前端拿它对账盘上那份：
        // 只凭"输出目录里现成的那个文件"会在并发或残留时安装到别人的中间态。
        OperatorOutput baked_output;
        baked_output.role = "baked_vmd";
        baked_output.path = vmd_path;
        baked_output.bytes = vmd_bytes;
        baked_output.sha256 = vmd_sha;
        result.outputs.push_back(baked_output);

        if (!ground_truth_path.empty()) {
            if (ground_truth.worlds.empty()) {
                return fail_bake("internal error: --ground-truth was requested but no world matrices were captured");
            }
            std::string text;
            text.reserve(static_cast<std::size_t>(frame_count * static_cast<long long>(bone_count)) * 256);
            for (long long frame = start; frame <= end; frame++) {
                const std::size_t at = static_cast<std::size_t>(frame - start);
                for (std::size_t i = 0; i < bone_count; i++) {
                    text += "{\"frame\":";
                    text += json::integer(frame);
                    text += ",\"bone\":";
                    text += json::quote(skeleton.bones[i].name);
                    text += ",\"idx\":";
                    text += json::integer(static_cast<long long>(i));
                    text += ",\"m\":";
                    text += jmatrix(ground_truth.worlds[at][i]);
                    text += "}\n";
                }
            }
            const std::string truth_staging_path = ground_truth_path + "." + unique_suffix("staging");
            std::string truth_error;
            if (!write_staging_file(truth_staging_path, text.data(), text.size(), &truth_error)) {
                remove_staging_file(truth_staging_path);
                return fail_bake(truth_error);
            }
            std::error_code truth_install_error;
            std::filesystem::rename(std::filesystem::path(io::utf8_to_wide(truth_staging_path)),
                                    std::filesystem::path(io::utf8_to_wide(ground_truth_path)),
                                    truth_install_error);
            if (truth_install_error) {
                remove_staging_file(truth_staging_path);
                return fail_bake("cannot install the ground truth as '" + ground_truth_path + "': renaming '" +
                                 truth_staging_path + "' failed: " + system_error_text(truth_install_error));
            }
            std::snprintf(buffer, sizeof(buffer), "bake: wrote the ground truth to %s (%zu bytes)",
                          ground_truth_path.c_str(), text.size());
            info(buffer);
        }

        Manifest manifest;
        manifest.tool.name = kToolName;
        manifest.tool.version = MMDM_VERSION;
        manifest.tool.build_kind = build_kind_text();
        manifest.bullet.version = "2.76";
        manifest.bullet.bt_bullet_version = BT_BULLET_VERSION;
        manifest.timeline.fps = static_cast<double>(kTimelineFPS);
        manifest.timeline.start = start;
        manifest.timeline.end = end;
        manifest.timeline.frames = frame_count;
        manifest.physics.profile_name = profile.name;
        long long profile_version = leading_int(profile.version);
        if (profile_version < 1) {
            warn("bake.profile_version_without_number: the profile version '" + profile.version +
                 "' has no leading integer; the manifest records 1 (the field is an integer by schema)");
            profile_version = 1;
        }
        manifest.physics.profile_version = profile_version;
        manifest.physics.substeps = substeps;
        manifest.physics.gravity[0] = static_cast<double>(profile.gravity.x);
        manifest.physics.gravity[1] = static_cast<double>(profile.gravity.y);
        manifest.physics.gravity[2] = static_cast<double>(profile.gravity.z);
        manifest.physics.has_start_frame = true;
        manifest.physics.start_frame = start;

        // 指纹只有一处实现（report/manifest.cpp 的 profile_source_sha256）：会话交过来的那个数与这里
        // 记下的那个数必须是同一条规则算出来的。
        std::string profile_sha = profile_source_sha256(profile, &hash_error);
        if (profile_sha.empty()) {
            return fail_bake("cannot hash the physics profile '" +
                             (profile.source_path.empty() ? std::string("(built-in default)") : profile.source_path) +
                             "': " + hash_error);
        }
        if (profile.origin == PhysicsProfile::Origin::BuiltinDefault) {
            warn("bake.profile_sha256_from_builtin: the physics profile is the built-in default, so "
                 "manifest.physics.profile_sha256 is the sha256 of its canonical text (no file bytes exist); it "
                 "changes only when the compiled-in values change");
        }
        manifest.physics.profile_sha256 = profile_sha;

        // **完整有效输入集**：值 + 来源。Profile 的指纹是**来源**的指纹、不是数值的指纹，
        // 所以"这一次模拟的有效值是什么、它从哪来"只能在这里记全（覆写不改变 profile 名）。
        manifest.physics_inputs.recorded = true;
        manifest.physics_inputs.profile_name = profile.name;
        manifest.physics_inputs.profile_version = profile_version;
        manifest.physics_inputs.profile_sha256 = profile_sha;
        manifest.physics_inputs.profile_origin = profile.origin_name();
        manifest.physics_inputs.profile_source =
            profile.origin == PhysicsProfile::Origin::BuiltinDefault ? "builtin" : "file";
        manifest.physics_inputs.substeps = substeps;
        manifest.physics_inputs.substeps_source = substeps_source;
        manifest.physics_inputs.gravity[0] = static_cast<double>(profile.gravity.x);
        manifest.physics_inputs.gravity[1] = static_cast<double>(profile.gravity.y);
        manifest.physics_inputs.gravity[2] = static_cast<double>(profile.gravity.z);
        // gravity_source = override ⇒ 有效重力是调用方交过来的（窗口会话交的是**工程文件里那一格**）；
        // = profile ⇒ 就是 profile 自己那一份。值本身记在上面三行。
        manifest.physics_inputs.gravity_source = gravity_source;
        manifest.physics_inputs.start_frame = start;
        manifest.physics_inputs.start_frame_source = "invocation";
        manifest.physics_inputs.preroll_blend_steps = profile.preroll.blend_steps;
        manifest.physics_inputs.preroll_hold_steps = profile.preroll.hold_steps;
        manifest.physics_inputs.preroll_source = preroll_source;

        // 收敛残差与起始姿态可行性的两个快照：都从**步进器**来（世界里的真值），
        // 只报不判，也绝不自动延长预滚。
        manifest.settling.recorded = physics_on;
        manifest.settling.blend_steps = ground_truth.settling.blend_steps;
        manifest.settling.hold_steps = ground_truth.settling.hold_steps;
        manifest.settling.steps = ground_truth.settling.steps;
        manifest.settling.dynamic_bodies = ground_truth.settling.dynamic_bodies;
        manifest.settling.max_linear_velocity = static_cast<double>(ground_truth.settling.max_linear_velocity);
        manifest.settling.max_angular_velocity = static_cast<double>(ground_truth.settling.max_angular_velocity);
        manifest.settling.max_step_displacement = static_cast<double>(ground_truth.settling.max_step_displacement);
        manifest.feasibility.recorded = physics_on && ground_truth.has_preroll_end && ground_truth.has_start_frame;
        if (manifest.feasibility.recorded) {
            manifest.feasibility.preroll_end = to_manifest_snapshot(ground_truth.preroll_end);
            manifest.feasibility.start_frame = to_manifest_snapshot(ground_truth.start_frame);
        }

        ManifestEntry entry;
        if (!make_entry("model", model_path, &entry, &error)) return fail_bake("manifest: " + error);
        manifest.inputs.push_back(entry);
        if (has_motion) {
            if (!make_entry("motion", motion_path, &entry, &error)) return fail_bake("manifest: " + error);
            manifest.inputs.push_back(entry);
        }
        // 产物那一格用手里的摘要：它刚被写出去，再打开一次只是为了重算一个已经有的数，
        // 而重开的那一下正是"别人恰好占着它"的窗口。
        entry.role = "baked_motion";
        entry.sha256 = vmd_sha;
        entry.bytes = vmd_bytes;
        // 产物的 path 改写为**相对于 manifest 所在目录**的形式（就是文件名）：这样「同一输入 + 同一二进制，
        // 跑到两个不同目录」得到的 manifest 才可能逐位相同（tools/check_determinism.py 正是这么比的），
        // 绝对路径只用于哈希与统计字节数，写出去的永远是相对形式。
        entry.path = vmd_name;
        manifest.outputs.push_back(entry);

        ManifestOperator bake_op;
        bake_op.name = "bake";
        bake_op.params["model"] = forward_slashes(model_path);
        if (has_motion) bake_op.params["motion"] = forward_slashes(motion_path);
        bake_op.params["profile"] = profile.name;
        bake_op.params["profile_origin"] = profile.origin_name();
        bake_op.params["substeps"] = std::to_string(substeps);
        if (preroll_source == "override") {
            bake_op.params["preroll"] = std::to_string(profile.preroll.blend_steps) + "," +
                                        std::to_string(profile.preroll.hold_steps);
        }
        bake_op.params["start"] = std::to_string(start);
        bake_op.params["end"] = std::to_string(end);
        bake_op.params["physics"] = physics_on ? "on" : "off";
        // 注意：**不**记录 --output-dir —— 它是目的地，不是输入；记进 params 会让「跑到两个不同目录」
        // 的 manifest 文本不同，直接把确定性验收项做废（见上面 outputs 的相对路径说明）。
        manifest.operators.push_back(bake_op);

        const std::string manifest_path = join_path(output_dir, kManifestFileName);
        std::string manifest_error;
        if (!write_manifest(manifest_path, manifest, stamp, &manifest_error)) {
            return fail_bake("cannot write '" + manifest_path + "': " + manifest_error);
        }
        std::snprintf(buffer, sizeof(buffer), "bake: wrote %s (schema %s)", manifest_path.c_str(), kManifestSchema);
        info(buffer);
        std::snprintf(buffer, sizeof(buffer),
                      "bake (model '%s', %zu bones, frames %lld..%lld, profile '%s' v%lld, %d substep(s), physics %s)",
                      baked_model.name.c_str(), bone_count, start, end, profile.name.c_str(), profile_version,
                      substeps, physics_on ? "on" : "off");
        result.log.push_back(log_line(LogLevel::Ok, buffer));
        result.ok = true;
        return result;
    };
    return op;
}

}  // namespace mmdm

namespace {
const bool k_bake_registered = mmdm::add_operator(mmdm::make_bake_operator());
}  // namespace
