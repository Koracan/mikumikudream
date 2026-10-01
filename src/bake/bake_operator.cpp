// bake 算子（票 06，plan §5 的算子名冻结为 "bake"）：
//
//   mmdm bake --model <pmx> --motion <vmd> --output-dir <dir> [--profile <name>] [--substeps N]
//             [--start <f>] [--end <f>] [--physics on|off] [--ground-truth <jsonl>] [--stamp 0|1]
//             （--output 是 --output-dir 的同义参数）
//
// 语义（ADR-0004，本票的宪法）：烘焙 = 把「模拟结果」塌陷成**纯 FK**——
//   ① 写终值：每根被写的骨，其局部 TRS 就是求值器算出来的终值（含 IK 与物理的后果）；
//   ② 帧 0 写 IK 关闭键：消费者不再自己解 IK（Blender 的解算器与 MMD 不同）；
//   ③ 受付与/付与親影响的骨骼写**逆变换后的局部值**：VMD 关键帧的语义是「付与之前的局部变换」，
//      而消费者总会重新施加付与（付与没有开关）——所以对这类骨必须先减掉消费者将要施加的付与量，
//      否则就是 MMDBridge issue #3 的双重变换。
//
// 判据：任何消费者按纯 FK 播放烘出的 VMD，逐帧骨骼世界矩阵等于 MikuMikuDream 里的求值结果。
// 本算子自带一条**可执行的自洽证据**：把烘出的文件再喂回我们自己的 reader + SkeletonEvaluator
// （它仍然施加付与、按 IK 开关关掉 IK），逐帧与求值结果比，把最大误差打进日志；--ground-truth
// 另写一份与 dump_bones --format json 同格式的 JSONL 供外部（Blender）比对。
//
// 关键帧的稠密与稀疏（票面验收项）：只有**无法用稀疏关键帧表达**的骨骼才逐帧稠密——
//   * 被物理驱动（模式 1/2 刚体的宿主）与「模式 1 刚体宿主的直接子骨」（物理把世界位置写回宿主骨的
//     origin，子骨的静止偏移因此逐帧变化）；
//   * IK 链的 link（IK 的旋转是逐帧解出来的）；
//   * deform_after_physics 的骨骼（票面明写）；
//   * 有生效付与/付与親的骨骼（付与量逐帧由付与親的动画决定，稀疏键无法表达逆变换）。
// 其余（纯 FK）骨骼**原样保留源动作的关键帧与插值曲线**，一个键都不多加。
//
// 每个模型实例一份 VMD，文件名规则：<模型文件主干名>_baked.vmd（本里程碑一次只读一个 --model）。
// 输出目录里同时写 manifest.json（plan §6.1 的冻结模式）：inputs/outputs 的 sha256+字节数、
// profile name/version/sha256、substeps、Bullet 版本、conventions、timeline.fps 齐全。
#include "core/flag_scope.h"   // 票 06：flag 适用域表在 mmdm_core（唯一一份实现）
#include "eval/math.h"
#include "eval/motion_sampler.h"
#include "eval/skeleton_evaluator.h"
#include "io/json_writer.h"
#include "io/pmx_reader.h"
#include "io/text_encoding.h"
#include "io/vmd_file.h"
#include "io/vmd_reader.h"
#include "operators/progress.h"   // ★ 票 12：进度旁听出口（**旁听**：没人装出口时一个字节都不变）★
#include "operators/registry.h"
#include "physics/physics_profile.h"
#include "physics/physics_stepper_impl.h"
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

// profile 的 version 在文件里是字符串（"1.0.0"），manifest 的字段是整数 —— 取前导整数部分。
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

// 路径的最后一段去掉扩展名：/a/b/那份第三方模型见证 -> 那份第三方模型见证。只用于产物命名，不做任何规范化。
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

std::string sha256_text(const std::string& text) {
    Sha256 hash;
    hash.update(text.data(), text.size());
    return hash.hex_digest();
}

// 内置默认 profile 的**规范文本**：字段全列、顺序固定，供 manifest 的 profile_sha256 用。
// （内置默认不是文件，没有字节可 hash；这样「profile 变了 sha 就变」仍然成立，而且日志里说清了这一点。）
std::string builtin_profile_canonical_text(const PhysicsProfile& profile) {
    char buffer[1024];
    std::snprintf(buffer, sizeof(buffer),
                  "mmdm.builtin.physics.profile/1\nname=%s\nversion=%s\nframe_rate=%.9g\nsubsteps.default=%d\n"
                  "gravity=%.9g,%.9g,%.9g\nsolver.iterations=%d\nsolver.split_impulse=%d\n"
                  "solver.split_impulse_penetration_threshold=%.9g\nerp=%.9g\nerp2=%.9g\n"
                  "sleeping.linear_threshold=%.9g\nsleeping.angular_threshold_deg=%.9g\n"
                  "sleeping.disable_deactivation=%d\nadditional_damping.enabled=%d\n"
                  "additional_damping.factor=%.9g\nadditional_damping.linear_threshold_sqr=%.9g\n"
                  "additional_damping.angular_threshold_sqr=%.9g\n"
                  "joints.disable_collisions_between_linked_bodies=%d\n",
                  profile.name.c_str(), profile.version.c_str(), static_cast<double>(profile.frame_rate),
                  profile.substeps, static_cast<double>(profile.gravity.x), static_cast<double>(profile.gravity.y),
                  static_cast<double>(profile.gravity.z), profile.solver.iterations,
                  profile.solver.split_impulse ? 1 : 0,
                  static_cast<double>(profile.solver.split_impulse_penetration_threshold),
                  static_cast<double>(profile.erp), static_cast<double>(profile.erp2),
                  static_cast<double>(profile.sleeping.linear_threshold),
                  static_cast<double>(profile.sleeping.angular_threshold_deg),
                  profile.sleeping.disable_deactivation ? 1 : 0, profile.additional_damping.enabled ? 1 : 0,
                  static_cast<double>(profile.additional_damping.factor),
                  static_cast<double>(profile.additional_damping.linear_threshold_sqr),
                  static_cast<double>(profile.additional_damping.angular_threshold_sqr),
                  profile.joints.disable_collisions_between_linked_bodies ? 1 : 0);
    return std::string(buffer);
}

// ---- 求值结果（一帧、一根骨的局部 TRS 与世界矩阵）----

struct LocalPose {
    Vec3 translate;
    Quat rotate;
};

struct EvalOutput {
    std::vector<std::vector<LocalPose>> poses;   // [frame - start][bone]
    std::vector<std::vector<Mat4>> worlds;       // 只在 want_worlds 时填
    std::vector<EvalWarning> warnings;
    std::vector<std::string> stepper_warnings;
    long long physics_steps = 0;
};

// 把整个区间求值一遍（逐帧、逐子步显式推进物理）。
//
// 物理与求值之间的接缝是**姿态通道**（core/scene.h 的 PoseChannel，票 11）：求值把「物理之前」的姿态发布到
// scene.models[*].pose，物理读它（模式 0 跟随骨骼的驱动）并把模式 1/2 的结果写回它，求值再吃回来做
// 「物理之后」那一遍。静置数据 Bone::origin 在整条路径上**只读**，所以这里只从 evaluator.results() 取
// BonePose 的 translate/rotate/world —— 不读也不写场景里的静置数据（票 05 那套「物理就地改写
// Bone::origin、下一帧才可见」的偏离已经不存在；帧 k 的产物包含帧 k 自己的子步）。
// ★ 票 12 ★ report_progress：这一趟要不要把"已烘焙帧 / 总帧数"报给**旁听者**。
//   * 只有**烘焙那一趟**（下面第一次调用）报 —— 它是"帧真的被烘了"这件事唯一的地方；
//     自洽核对那几趟重放**不**报（重放的是同一批帧号：报出来会让帧序列回退，见票 12 的票面）。
//   * 没人装出口 ⇒ report_operator_progress 只判一个线程局部变量：CLI 那条路因此一个字都不变。
EvalOutput evaluate_range(Scene& scene, PhysicsStepper* stepper, int substeps, const std::string& profile_name,
                          long long start, long long end, bool want_worlds, bool report_progress = false) {
    EvalOutput out;
    const std::size_t bone_count = scene.models.empty() ? 0 : scene.models[0].skeleton.bones.size();
    out.poses.assign(static_cast<std::size_t>(end - start + 1), std::vector<LocalPose>(bone_count));
    if (want_worlds) out.worlds.assign(static_cast<std::size_t>(end - start + 1), std::vector<Mat4>(bone_count));
    SkeletonEvaluator evaluator(stepper, substeps, profile_name);
    // 起始帧是**显式**概念（ADR-0009）：这里不是"第一帧恰好是它"，而是把 --start 明确交给求值器。
    evaluator.set_start_frame(static_cast<FrameIndex>(start));
    const long long total_frames = end - start + 1;
    for (long long frame = start; frame <= end; frame++) {
        evaluator.evaluate(scene, static_cast<FrameIndex>(frame));
        // ★ 票 12：**每帧**一条（"已烘焙帧 / 总帧数"）。每帧而不是每 N 帧：判据要能判"进度真的跟着
        //   帧走"（每帧 +1）；代价 = 一次线程局部变量的判断 + 一次回调（7192 帧可以忽略）。
        if (report_progress) report_operator_progress(frame - start + 1, total_frames);
        if (evaluator.results().empty()) continue;
        const std::vector<BonePose>& bones = evaluator.results().front().bones;
        std::vector<LocalPose>& row = out.poses[static_cast<std::size_t>(frame - start)];
        for (std::size_t i = 0; i < bone_count && i < bones.size(); i++) {
            row[i].translate = bones[i].translate;
            row[i].rotate = bones[i].rotate;
            if (want_worlds) out.worlds[static_cast<std::size_t>(frame - start)][i] = bones[i].world;
        }
    }
    out.warnings = evaluator.warnings();
    if (auto* bullet = dynamic_cast<BulletPhysicsStepper*>(stepper); bullet != nullptr) {
        out.stepper_warnings = bullet->report().warnings;
        out.physics_steps = bullet->steps();
    }
    return out;
}

// ---- 写出用的键 ----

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

// 一个标量序列在键 i 处的中心差分斜率（端点退化为单侧差分）。values 与 keys 一一对应。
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
        "collapse a model + motion + physics into a pure-FK VMD (dense physics/IK/append bones, sparse FK bones, "
        "frame-0 IK-off keys, append inverse-transformed) plus manifest.json";
    op.params = {
        {"model", true, true, "PMX/PMD file to read (one model instance per run)"},
        {"motion", false, true, "VMD motion file to read (optional; without it the model stays at its rest pose)"},
        {"output-dir", false, true,
         "output directory for the baked VMD + manifest.json (give exactly one of --output-dir / --output: giving "
         "both is refused with rc=2, because there is no defensible winner between two destinations)"},
        {"output", false, true, "alias of --output-dir (at most one of the two may be given)"},
        {"profile", false, true,
         "physics profile name or .json path (default: the built-in equivalent of profiles/stable.json, with a WARN)"},
        {"substeps", false, true,
         "physics substeps per frame (default: the profile's own default); only honored with --physics on -- "
         "with --physics off no stepper exists, so no substep is taken and giving both is refused with rc=2"},
        {"start", false, true,
         "the START FRAME (default 0, ADR-0009): the physics world is REBUILT here from THIS frame's animated pose "
         "with zero velocities, and physics is NOT advanced within the start frame -- that frame's output is "
         "bit-equal to its FK pose, so the physics starts on the next frame. This means 'start simulating here', NOT "
         "'clip out a range' -- to clip, bake/evaluate 0..end and cut afterwards. The start frame is recorded in "
         "manifest.json physics.start_frame"},
        {"end", false, true, "last baked frame (default: the motion's last keyframe)"},
        {"physics", false, true,
         "on (default) or off: 'off' detaches the physics stepper (this is the A/B evidence that the profile really "
         "enters the artifact)"},
        {"ground-truth", false, true,
         "optional: also write the evaluated per-frame bone world matrices as JSONL (the same format as "
         "dump_bones --format json): this is exactly what the bake has to reproduce"},
        {"stamp", false, true,
         "0 (default) or 1: add manifest.generated_at_utc (never part of the determinism comparison)"},
    };
    // 票 06：声明我接受哪些 flag（表在 src/core/flag_scope.cpp）。声明非空 => run_operator() 在
    // execute 之前拒绝，CLI 拿到 rc=2、Python 拿到同样的点名文本，而 execute 一次都没跑
    // （所以像 --output/--output-dir 同时给那样"拒绝 = 什么都没做"，连目录都不会被建出来）。
    // 票 29 时代"CLI 一份 + 算子内部再调一次"的第二处调用已删：守卫现在只有入口这一处。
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

        // ---- 模型与动作 ----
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

        // ---- 物理 profile（--profile 缺省 → 内置默认 + [WARN]，票面明写）----
        PhysicsProfileLoad profile_load;
        const std::string profile_param = get("profile");
        if (profile_param.empty()) {
            profile_load.profile = builtin_physics_profile();
            // 内置默认必须与 profiles/stable.json **数值等价**（票面要求「缺省用 profiles/stable.json 的内置等价物」），
            // 但 src/physics 的结构默认值与那个文件有一处不同：solver.split_impulse 是 Bullet 2.76 的引擎默认 true，
            // 而 stable.json 显式写 false（profiles/README.md 说明了为什么写 false）。tech lead 的决定是**以
            // stable.json 为准**，所以缺省路径在这里就地对齐。不改 src/physics：那是票 05 的文件（结构默认值仍然
            // 是引擎默认 true，「内置默认」这个语义由 bake 负责）。
            // tests/test_06_bake.py::test_builtin_default_matches_the_named_stable_profile 用「不给 --profile 与
            // --profile profiles/stable.json 烘出的 VMD 逐位相同」把这条钉住：谁改了一边没改另一边，测试立刻红。
            profile_load.profile.solver.split_impulse = false;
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
        const PhysicsProfile profile = profile_load.profile;
        if (profile.origin == PhysicsProfile::Origin::BuiltinDefault && !profile_param.empty()) {
            warn("bake.physics_profile_builtin_default: --profile '" + profile_param +
                 "' could not be located as a file, so the built-in default was used instead (see the WARN above)");
        }

        int substeps = profile.substeps;
        if (!get("substeps").empty()) {
            long long value = 0;
            if (!parse_int(get("substeps"), value) || value < 1 || value > 1024) {
                return fail("--substeps must be an integer in [1, 1024], got '" + get("substeps") + "'");
            }
            substeps = static_cast<int>(value);
        }
        if (!profile.allows_substeps(substeps)) {
            std::snprintf(buffer, sizeof(buffer),
                          "bake.substeps_not_in_profile: --substeps %d is not in the profile's allowed set %s; the "
                          "profile's own note says the additional damping does not compose with the substep count, so "
                          "this run is not comparable to one at the profile's own substeps",
                          substeps, profile.allowed_substeps_text().c_str());
            warn(buffer);
        }

        // ---- 时间范围 ----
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

        // ---- 直接求值（ground truth：含 IK 与物理）----
        Scene scene;
        scene.models.push_back(std::move(model));
        scene.timeline.start = static_cast<FrameIndex>(start);
        scene.timeline.end = static_cast<FrameIndex>(end);
        scene.timeline.fps = kTimelineFPS;

        std::unique_ptr<PhysicsStepper> stepper;
        if (physics_on) stepper = make_bullet_physics_stepper(profile);
        const EvalOutput ground_truth =
            evaluate_range(scene, stepper.get(), substeps, profile.name, start, end, !ground_truth_path.empty(),
                           /*report_progress=*/true);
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
        std::snprintf(buffer, sizeof(buffer),
                      "bake: start frame %lld (ADR-0009) -- the physics world is rebuilt here from THIS frame's "
                      "animated pose with zero velocities, and this frame advances no physics: its output is "
                      "bit-equal to its FK pose, so physics begins on frame %lld. The cost is recorded in the "
                      "manifest: our delivered frame %lld has one physics step less than MMD's render path",
                      start, start + 1, start);
        info(buffer);
        for (const std::string& line : ground_truth.stepper_warnings) result.log.push_back(line);
        for (const EvalWarning& warning : ground_truth.warnings) {
            warn(warning.code + ": " + warning.message);
        }

        // ---- 哪些骨必须逐帧稠密 ----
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
                // 宿主骨被物理驱动时，它的直接子骨**曾经**必须逐帧稠密：票 11 之前物理把结果写回
                // **静置数据** Bone::origin，子骨的静止偏移（本骨原点 - 父骨原点）因此逐帧变，稀疏键表达不了。
                // 票 11 之后物理走姿态通道、origin 只读，子骨自己的局部量不再随物理变化 —— 这条规则于是成了
                // **保守的冗余**（本次收尾只改注释、不动行为）。实测（那两份第三方见证，（帧域按政策移除），物理 on/off 各烘一次）：
                // 宿主骨的直接子骨里绝大多数自己就是物理宿主骨（本来就算 physics_driver、稠密），剩下那几根纯子骨
                // 的局部量整段只变 **float32 噪声量级**（子骨数 / 宿主子骨数 / 纯子骨数与两个偏差按政策移除）——
                // 也就是说这些骨写出去的每一个键都是同一个值。删掉这条规则是**行为变更**（键数会少一截），
                // 要单独做实测与验收，见票 06 Comments。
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

        // ---- 稀疏骨骼沿用源动作的关键帧 ----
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

        // ---- 输出路径 ----
        std::error_code ec;
        std::filesystem::create_directories(std::filesystem::path(io::utf8_to_wide(output_dir)), ec);
        if (ec) return fail("cannot create output directory '" + output_dir + "': " + ec.message());
        const std::string vmd_name = file_stem(model_path) + "_baked.vmd";
        const std::string vmd_path = join_path(output_dir, vmd_name);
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
            // 帧 0 的 IK 关闭键（ADR-0004 的核心之一）。相机/光照键不写：烘的是模型的动作。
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

        // 纯 FK 重放（消费者视角）：读回烘出的文件 + SkeletonEvaluator（无物理；IK 被帧 0 的关掉键关掉）。
        bool replay_warnings_shown = false;
        auto replay = [&](std::vector<std::vector<LocalPose>>& out_poses) -> bool {
            ModelInstance replay_model;
            std::string replay_error;
            if (!load_model_file(model_path, replay_model, replay_error, nullptr)) {
                error = "cannot re-read the model for the self-consistency replay: " + replay_error;
                return false;
            }
            Motion replay_camera;
            if (!load_motion_file(vmd_path, replay_model, replay_camera, replay_error, nullptr)) {
                error = "cannot re-read the baked motion '" + vmd_path + "': " + replay_error;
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
            EvalOutput replayed = evaluate_range(replay_scene, nullptr, substeps, std::string(), start, end, false);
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
            // ★ 票 12：**帧数已经数完**之后的那一段也点名（它是另一种事件，不是帧进度）：
            //   UI 那一侧据此把**文字**换成"7192/7192 帧已烘完 · 自洽核对 第 1/8 轮"——
            //   进度条量的仍然是"帧"，而"还在干什么"是**说出来**的（不拿一根假条骗人，
            //   也不给这一段编一个权重：那才是假进度）。
            report_operator_stage("self-consistency", iteration + 1, kMaxIterations);
            {
                io::VmdFile candidate = build_file(baked);
                std::string write_error;
                std::vector<std::string> write_warnings;
                if (!io::write_vmd(vmd_path, candidate, &write_error, &write_warnings)) {
                    return fail("cannot write '" + vmd_path + "': " + write_error);
                }
                if (iteration == 0) {
                    for (const std::string& text : write_warnings) warn("vmd: " + text);
                }
            }
            if (!replay(replayed_poses)) return fail(error);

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

        // ★ 票 12：收尾那一段也点名（写出 + 把盘上那份重放一遍核对）。
        report_operator_stage("final-check", 1, 1);
        // 稠密骨骼的插值曲线从**最终轨迹**推导（稀疏骨骼保留源动作的曲线，上面已设）。
        for (std::size_t b = 0; b < bone_count; b++) {
            if (dense[b].any()) derive_dense_curves(baked[b]);
        }
        {
            io::VmdFile final_file = build_file(baked);
            std::string write_error;
            std::vector<std::string> write_warnings;
            if (!io::write_vmd(vmd_path, final_file, &write_error, &write_warnings)) {
                return fail("cannot write '" + vmd_path + "': " + write_error);
            }
        }
        // 最终核对：把**盘上的那份文件**重放一遍（这一次不再修正）。
        {
            if (!replay(replayed_poses)) return fail(error);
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

        long long vmd_bytes = 0;
        std::string hash_error;
        const std::string vmd_sha = sha256_file(vmd_path, &hash_error);
        {
            std::error_code size_code;
            const auto size =
                std::filesystem::file_size(std::filesystem::path(io::utf8_to_wide(vmd_path)), size_code);
            if (!size_code) vmd_bytes = static_cast<long long>(size);
        }
        if (vmd_sha.empty()) return fail("cannot hash '" + vmd_path + "': " + hash_error);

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

        // ---- ground truth JSONL（与 dump_bones --format json 同格式）----
        if (!ground_truth_path.empty()) {
            if (ground_truth.worlds.empty()) {
                return fail("internal error: --ground-truth was requested but no world matrices were captured");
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
            std::ofstream out(std::filesystem::path(io::utf8_to_wide(ground_truth_path)),
                              std::ios::binary | std::ios::trunc);
            if (!out) return fail("cannot open '" + ground_truth_path + "' for writing");
            out.write(text.data(), static_cast<std::streamsize>(text.size()));
            out.flush();
            if (!out) return fail("failed to write '" + ground_truth_path + "'");
            std::snprintf(buffer, sizeof(buffer), "bake: wrote the ground truth to %s (%zu bytes)",
                          ground_truth_path.c_str(), text.size());
            info(buffer);
        }

        // ---- manifest（plan §6.1 的冻结模式）----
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
        // 起始帧（ADR-0009）：机器可读的字段 + 它带来的那条代价。
        // 代价如实记在这里：我们交付的第 0 帧（= 起始帧）比 MMD 渲染路径**少一步物理**，因为起始帧内不推进物理。
        manifest.physics.has_start_frame = true;
        manifest.physics.start_frame = start;

        std::string profile_sha;
        if (profile.origin != PhysicsProfile::Origin::BuiltinDefault && !profile.source_path.empty()) {
            profile_sha = sha256_file(profile.source_path, &hash_error);
            if (profile_sha.empty()) {
                return fail("cannot hash the physics profile '" + profile.source_path + "': " + hash_error);
            }
        } else {
            profile_sha = sha256_text(builtin_profile_canonical_text(profile));
            warn("bake.profile_sha256_from_builtin: the physics profile is the built-in default, so "
                 "manifest.physics.profile_sha256 is the sha256 of its canonical text (no file bytes exist); it "
                 "changes only when the compiled-in values change");
        }
        manifest.physics.profile_sha256 = profile_sha;

        ManifestEntry entry;
        if (!make_entry("model", model_path, &entry, &error)) return fail("manifest: " + error);
        manifest.inputs.push_back(entry);
        if (has_motion) {
            if (!make_entry("motion", motion_path, &entry, &error)) return fail("manifest: " + error);
            manifest.inputs.push_back(entry);
        }
        if (!make_entry("baked_motion", vmd_path, &entry, &error)) return fail("manifest: " + error);
        // 产物的 path 改写为**相对于 manifest 所在目录**的形式（就是文件名）：这样「同一输入 + 同一二进制，
        // 跑到两个不同目录」得到的 manifest 才可能逐位相同（plan §6.1 硬要求 1；票 08 的
        // tools/check_determinism.py 正是这么比的），而且路径跨机器也稳定（硬要求 6）。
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
        bake_op.params["start"] = std::to_string(start);
        bake_op.params["end"] = std::to_string(end);
        bake_op.params["physics"] = physics_on ? "on" : "off";
        // 注意：**不**记录 --output-dir —— 它是目的地，不是输入；记进 params 会让「跑到两个不同目录」
        // 的 manifest 文本不同，直接把确定性验收项做废（见上面 outputs 的相对路径说明）。
        manifest.operators.push_back(bake_op);

        const std::string manifest_path = join_path(output_dir, kManifestFileName);
        std::string manifest_error;
        if (!write_manifest(manifest_path, manifest, stamp, &manifest_error)) {
            return fail("cannot write '" + manifest_path + "': " + manifest_error);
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
