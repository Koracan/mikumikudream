#include "core/file_ops.h"
#include "core/flag_scope.h"
#include "core/switch.h"
#include "eval/append_source.h"
#include "eval/key_space.h"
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
#include "report/digest.h"
#include "core/env.h"

#include <LinearMath/btScalar.h>

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <memory>
#include <numeric>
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

OperatorResult fail(const std::string &message) {
    OperatorResult result;
    result.ok = false;
    const std::string line = log_line(LogLevel::Fail, message);
    result.log.push_back(line);
    std::cerr << line << std::endl;
    return result;
}

bool parse_gravity_text(const std::string &text, Vec3 &out, std::string &error) {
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
    if (parts.size() != 3)
        return bad();
    float values[3] = {0.0f, 0.0f, 0.0f};
    for (int i = 0; i < 3; i++) {
        std::string part = parts[i];
        const std::size_t first = part.find_first_not_of(" \t");
        const std::size_t last = part.find_last_not_of(" \t");
        if (first == std::string::npos)
            return bad();
        part = part.substr(first, last - first + 1);
        char *end = nullptr;
        const double value = std::strtod(part.c_str(), &end);
        if (end == nullptr || *end != '\0')
            return bad();
        if (!std::isfinite(value)) {
            // JSON profile 写不出 nan/inf，命令行通道能：非有限的重力会一路变成 NaN 姿态。

            error = "--gravity expects three **finite** numbers (MMD units), got '" + text + "'";
            return false;
        }
        values[i] = static_cast<float>(value);
    }
    out = Vec3{values[0], values[1], values[2]};
    return true;
}

bool parse_int(const std::string &text, long long &out) {
    if (text.empty())
        return false;
    char *end = nullptr;
    const long long value = std::strtoll(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0')
        return false;
    out = value;
    return true;
}

std::string build_kind_text() {
    const std::string kind = MMDM_BUILD_KIND;
    return kind.empty() ? std::string("unknown") : kind;
}

long long leading_int(const std::string &text) {
    long long value = 0;
    bool any = false;
    for (char c : text) {
        if (c < '0' || c > '9')
            break;
        value = value * 10 + (c - '0');
        any = true;
    }
    return any ? value : 0;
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
    return dir + "/" + name;
}

std::string jmatrix(const Mat4 &m) {
    std::string out = "[";
    for (int i = 0; i < 16; i++) {
        if (i != 0)
            out += ",";
        out += json::number(m.m[i]);
    }
    out += "]";
    return out;
}

float quat_angle_between(const Quat &a, const Quat &b) {
    const float dot = a.x * b.x + a.y * b.y + a.z * b.z + a.w * b.w;
    const float sign = dot < 0.0f ? -1.0f : 1.0f;
    const float dx = a.x - sign * b.x;
    const float dy = a.y - sign * b.y;
    const float dz = a.z - sign * b.z;
    const float dw = a.w - sign * b.w;
    const float distance = std::sqrt(dx * dx + dy * dy + dz * dz + dw * dw);
    return 4.0f * std::asin(std::fmin(1.0f, 0.5f * distance));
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
    std::ofstream out(std::filesystem::path(io::utf8_to_wide(path)), std::ios::binary | std::ios::trunc);
    if (!out) {
        if (error != nullptr)
            *error = "cannot open the staging file '" + path + "' for writing";
        return false;
    }
    if (size != 0)
        out.write(static_cast<const char *>(data), static_cast<std::streamsize>(size));
    out.flush();
    if (!out) {
        if (error != nullptr)
            *error = "failed while writing the staging file '" + path + "'";
        return false;
    }
    return true;
}

void remove_staging_file(const std::string &path) {
    std::error_code ignored;
    std::filesystem::remove(std::filesystem::path(io::utf8_to_wide(path)), ignored);
}

bool no_nonfinite_gate_red_arm() {
    static const bool set = [] {
        const char *text = mmdm::environment("MMDM_BAKE_NO_NONFINITE_GATE");
        return text != nullptr && std::strcmp(text, "1") == 0;
    }();
    return set;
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

//   这一次烘焙自己的场景由这个算子就地建起来，只装它被交给的那一份模型：它的位置是这一趟的，不是池里的第几份。
constexpr std::size_t the_one_model_of_this_bake = 0;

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
    bool has_preroll_end = false;
    PhysicsFeasibilitySnapshot preroll_end;
    bool has_start_frame = false;
    PhysicsFeasibilitySnapshot start_frame;
    std::vector<std::string> non_finite;
    long long non_finite_values = 0;
};

std::string non_finite_eval_error(const EvalOutput &out, const char *pass) {
    std::string text =
        std::string("bake: the evaluation range (") + pass + ") produced non-finite numbers: " + out.non_finite.front();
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

EvalOutput evaluate_range(Scene &scene, std::size_t model, PhysicsStepper *stepper, const ResolvedPhysicsInputs &inputs,
                          const std::string &profile_name, long long start, long long end, bool want_worlds,
                          bool report_progress = false) {
    EvalOutput out;
    const std::size_t bone_count = model < scene.models.size() ? scene.models[model].skeleton().bones.size() : 0;
    out.poses.assign(static_cast<std::size_t>(end - start + 1), std::vector<LocalPose>(bone_count));
    if (want_worlds)
        out.worlds.assign(static_cast<std::size_t>(end - start + 1), std::vector<Mat4>(bone_count));
    SkeletonEvaluator evaluator(stepper, inputs.substeps, profile_name, inputs.step_seconds);
    evaluator.set_start_frame(static_cast<FrameIndex>(start));
    const long long total_frames = end - start + 1;
    NullPhysicsStepper null_stepper;
    PhysicsStepper &physics = stepper != nullptr ? *stepper : null_stepper;
    PhysicsDriverConfig config;
    config.frames = static_cast<int>(total_frames);
    config.start_frame = static_cast<FrameIndex>(start);
    config.inputs = inputs;
    config.drive_frame = [&evaluator](Scene &target, FrameIndex frame) { evaluator.evaluate(target, frame); };
    config.on_frame_end = [&](FrameIndex frame, int, double) {
        if (report_progress) {
            report_operator_progress(static_cast<long long>(frame) - start + 1, total_frames);
        }
        if (model >= evaluator.results().size())
            return;
        const std::vector<BonePose> &bones = evaluator.results()[model].bones;
        const std::size_t at = static_cast<std::size_t>(static_cast<long long>(frame) - start);
        std::vector<LocalPose> &row = out.poses[at];
        const bool gate_on = !no_nonfinite_gate_red_arm();
        for (std::size_t i = 0; i < bone_count && i < bones.size(); i++) {
            const BonePose &bone = bones[i];
            const bool finite_position = finite_of(bone.translate);
            const bool finite_rotation = finite_of(bone.rotate);
            const bool finite_world = !want_worlds || finite_of(bone.world);
            if (!finite_position || !finite_rotation || !finite_world) {
                if (gate_on) {
                    out.non_finite_values++;
                    if (out.non_finite.size() < kMaxNonFiniteNames) {
                        const std::string bone_name =
                            model < scene.models.size() && i < scene.models[model].skeleton().bones.size()
                                ? scene.models[model].skeleton().bones[i].name
                                : std::string("(out of range)");
                        std::string what = "frame " + std::to_string(static_cast<long long>(frame)) + " bone " +
                                           std::to_string(i) + " '" + bone_name + "'";
                        if (!finite_position)
                            what += " position";
                        if (!finite_rotation)
                            what += " rotation";
                        if (!finite_world)
                            what += " world";
                        out.non_finite.push_back(what);
                    }
                    continue;
                }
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
    drive_physics(physics, scene, config);
    out.warnings = evaluator.warnings();
    const PhysicsRunReport &report = physics.report();
    out.stepper_warnings = report.warnings;
    out.physics_steps = physics.steps();
    out.settling = report.settling;
    if (!no_nonfinite_gate_red_arm()) {
        const auto note_settling = [&out](const char *field, double value) {
            if (finite_of(value))
                return;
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

float axis_value(const Vec3 &value, int axis) {
    switch (axis) {
    case 0:
        return value.x;
    case 1:
        return value.y;
    default:
        return value.z;
    }
}

std::uint8_t quantize_unit(float value) {
    if (!(value > 0.0f))
        return 0;
    if (value >= 1.0f)
        return 127;
    const long long rounded = std::lround(static_cast<double>(value) * 127.0);
    return static_cast<std::uint8_t>(rounded < 0 ? 0 : (rounded > 127 ? 127 : rounded));
}

// VMD 旋转按 8 位量化落字节：x/127、y/127，与读侧（motion_sampler、mmd_tools）同一套。

io::VmdBezier curve_from_tangents(float t0, float t1) {
    const float y1 = std::fmax(0.0f, std::fmin(1.0f, t0 / 3.0f));
    const float y2 = std::fmax(0.0f, std::fmin(1.0f, 1.0f - t1 / 3.0f));
    io::VmdBezier curve;
    curve.x1 = 42;
    curve.x2 = 85;
    curve.y1 = quantize_unit(y1);
    curve.y2 = quantize_unit(y2);
    return curve;
}

float slope_at(const std::vector<float> &values, const std::vector<BakedKey> &keys, std::size_t i) {
    const std::size_t n = values.size();
    if (n < 2)
        return 0.0f;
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

void derive_dense_curves(std::vector<BakedKey> &keys) {
    const std::size_t n = keys.size();
    if (n == 0)
        return;
    if (n == 1) {
        for (int channel = 0; channel < 4; channel++)
            keys[0].curve[channel] = io::VmdBezier{};
        return;
    }
    for (int axis = 0; axis < 3; axis++) {
        std::vector<float> values(n);
        for (std::size_t i = 0; i < n; i++)
            values[i] = axis_value(keys[i].pos, axis);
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
    std::vector<float> angles(n - 1);
    for (std::size_t i = 0; i + 1 < n; i++)
        angles[i] = quat_angle_between(keys[i].rot, keys[i + 1].rot);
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

io::VmdBezier to_vmd_curve(const InterpolationCurve &curve) {
    io::VmdBezier out;
    out.x1 = curve.x1;
    out.y1 = curve.y1;
    out.x2 = curve.x2;
    out.y2 = curve.y2;
    return out;
}

void fill_bone_key(io::VmdBoneKey &key, const std::string &name, const BakedKey &source) {
    key.bone_name = name;
    key.frame = static_cast<std::uint32_t>(source.frame);
    key.position[0] = source.pos.x;
    key.position[1] = source.pos.y;
    key.position[2] = source.pos.z;
    key.rotation[0] = source.rot.x;
    key.rotation[1] = source.rot.y;
    key.rotation[2] = source.rot.z;
    key.rotation[3] = source.rot.w;
    for (int channel = 0; channel < 4; channel++)
        key.curve[channel] = source.curve[channel];
}

}

Operator make_bake_operator() {
    Operator op{"bake", {kWayExecute, false, false, OperatorVisibility::Visible, false}};
    op.summary = "bake a model, a motion and physics into a plain FK motion (VMD) plus a manifest";
    op.params = {
        {"model", true, "PMX/PMD file to read (one model instance per run)", "", ParamType::Text},
        {"motion", false, "VMD motion file to read (optional; without it the model stays at its rest pose)", "",
         ParamType::Text},
        {"output-dir", false,
         "directory for the baked motion and its manifest (give exactly one of --output-dir and --output)", "",
         ParamType::Text},
        {"output", false, "alias of --output-dir (at most one of the two)", "", ParamType::Text},
        {"profile", false,
         "physics profile name or .json path (default: the built-in equivalent of profiles/stable.json, with a warning)",
         "", ParamType::Text},
        {"profile-sha256", false,
         "the caller's expectation for the profile's digest (the sha256 of the file's bytes, or of the built-in "
         "values' canonical text): it must equal the digest of the profile this run actually read, else the bake "
         "refuses instead of baking with a profile nobody asked for. This is how a session hands its profile over "
         "(path + digest + effective values), so a file that changed since the session resolved it is caught here",
         "", ParamType::Text},
        {"substeps", false, "physics substeps per frame (default: the profile's own default); needs --physics on", "",
         ParamType::Integer},
        {"start", false,
         "first frame of the bake (default 0): the physics world is seeded for this frame and this frame then advances its "
         "substeps like every other visible frame, so it means start simulating here, not clip out a range -- to clip, bake "
         "0..end and cut afterwards. How it is seeded depends on the pre-roll: with the pre-roll on, the world is seeded at "
         "the modeling rest pose, eased to this frame's animated pose and held for the profile's hold steps; with it off "
         "(0,0), the world is built straight from this frame's pose with zero velocities. The start frame is recorded in the "
         "manifest",
         "", ParamType::Integer},
        {"end", false, "last frame to bake (default: the motion's last key)", "", ParamType::Integer},
        {"physics", false,
         "on (default) = run the physics stepper, so the baked motion carries what the physics did; off = drop the stepper, so the baked motion carries the FK/IK pose only",
         "", ParamType::Switch},
        {"gravity", false,
         "override the profile's gravity for this run: x,y,z in MMD units (default: the profile's own gravity). The "
         "session hands its **effective** gravity over this way -- the project file's gravity is a real project input, "
         "so the window and the export must eat the same one -- and the manifest then records the effective value plus "
         "the fact that it came from outside the profile",
         "", ParamType::Numbers},
        {"preroll", false,
         "override the profile's pre-roll lengths for this run: <blend_steps>,<hold_steps>, both counted in physics "
         "steps and both >= 0 (0,0 = off). The override does not change the profile's name, and the manifest records "
         "both the effective lengths and that they came from the command line; needs --physics on",
         "", ParamType::Integers},
        {"ground-truth", false,
         "also write the evaluated bone world matrices per frame as JSONL (the same layout as dump_bones --format json): what the bake has to reproduce",
         "", ParamType::Text},
        {"stamp", false,
         "off (default) = the manifest carries no timestamp; on = also record generated_at_utc in the manifest (for people, never part of the determinism check)",
         "", ParamType::Switch},
    };
    op.rules_of_the_way = bake_flag_scope_error;
    op.execute = [](const Params &params) -> OperatorResult {
        OperatorResult result;
        auto get = [&params](const char *key) -> std::string {
            const auto it = params.find(key);
            return it == params.end() ? std::string() : it->second;
        };
        auto info = [&result](const std::string &text) { result.log.push_back(log_line(LogLevel::Info, text)); };
        auto warn = [&result](const std::string &text) { result.log.push_back(log_line(LogLevel::Warn, text)); };

        const std::string model_path = get("model");
        if (model_path.empty())
            return fail("bake requires --model <pmx>");
        std::string output_dir = get("output-dir");
        if (output_dir.empty())
            output_dir = get("output");
        if (output_dir.empty())
            return fail("bake requires --output-dir <dir> (or --output <dir>)");

        Switch physics_value = Switch::On;
        if (!parse_switch_or_default(get("physics"), Switch::On, &physics_value)) {
            return fail("--physics expects on/off (or 1/0), got '" + get("physics") + "'");
        }
        const bool physics_on = physics_value == Switch::On;
        Switch stamp_value = Switch::Off;
        if (!parse_switch_or_default(get("stamp"), Switch::Off, &stamp_value)) {
            return fail("--stamp expects 0 or 1, got '" + get("stamp") + "'");
        }
        const bool stamp = stamp_value == Switch::On;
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
                      model.name.c_str(), model.skeleton().bones.size(), model.rigid_bodies().size(),
                      model.joints().size(), has_motion ? "" : " and no motion (rest pose)",
                      motion_path.empty() ? "(none)" : motion_path.c_str(), source_bone_keys,
                      model.motion.morph_keyframe_count());
        info(buffer);
        for (const SceneWarning &warning : model.warnings) {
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
        for (const std::string &line : profile_load.log)
            result.log.push_back(line);
        if (!profile_load.ok()) {
            for (const std::string &line : profile_load.errors)
                result.log.push_back(log_line(LogLevel::Fail, line));
            for (const std::string &line : profile_load.errors)
                std::cerr << "[FAIL] " << line << std::endl;
            result.ok = false;
            return result;
        }
        PhysicsProfile profile = profile_load.profile;
        if (profile.origin == PhysicsProfile::Origin::BuiltinDefault && !profile_param.empty()) {
            warn("bake.physics_profile_builtin_default: --profile '" + profile_param +
                 "' could not be located as a file, so the built-in default was used instead (see the WARN above)");
        }

        const std::string expected_profile_sha = get("profile-sha256");
        if (!expected_profile_sha.empty()) {
            std::string digest_error;
            const std::string actual_profile_sha = profile_source_sha256(profile, &digest_error);
            if (actual_profile_sha.empty()) {
                return fail("cannot hash the physics profile this run resolved (" +
                            (profile.source_path.empty() ? std::string("built-in default") : profile.source_path) +
                            "): " + digest_error);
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
            info("bake: the profile digest handed over by the caller matches the one this run read: " +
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
        if (!profile.allows_substeps(substeps)) {
            return fail("--substeps " + std::to_string(substeps) + " is not allowed by the profile '" + profile.name +
                        "' (allowed " + profile.allowed_substeps_text() +
                        "): the substep count is the physical discretisation, so a value outside the profile "
                        "would make the result incomparable with anything recorded");
        }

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
        std::string gravity_source = "profile";
        if (!get("gravity").empty()) {
            Vec3 gravity;
            std::string gravity_error;
            if (!parse_gravity_text(get("gravity"), gravity, gravity_error))
                return fail(gravity_error);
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
        if (start < 0 || end < 0)
            return fail("--start/--end must not be negative");
        if (end < start) {
            return fail("--end (" + std::to_string(end) + ") is before --start (" + std::to_string(start) + ")");
        }
        const long long frame_count = end - start + 1;
        const std::size_t bone_count = model.skeleton().bones.size();
        if (bone_count == 0)
            return fail("bake: model '" + model_path + "' has no bones, there is nothing to bake");

        Scene scene;
        scene.models.push_back(std::move(model));
        scene.timeline.start = static_cast<FrameIndex>(start);
        scene.timeline.end = static_cast<FrameIndex>(end);
        scene.timeline.fps = kTimelineFPS;

        std::unique_ptr<PhysicsStepper> stepper;
        if (physics_on)
            stepper = make_bullet_physics_stepper(profile);
        const Vec3 *gravity_override = gravity_source == "override" ? &profile.gravity : nullptr;
        const ResolvedPhysicsInputs inputs =
            physics_on ? resolve_physics_inputs(profile, substeps, gravity_override, "override")
                       : resolve_physics_inputs_without_physics(substeps);
        const EvalOutput ground_truth = evaluate_range(scene, the_one_model_of_this_bake, stepper.get(), inputs,
                                                       profile.name, start, end, !ground_truth_path.empty(), true);
        if (!ground_truth.non_finite.empty()) {
            return fail(non_finite_eval_error(ground_truth, "the baked frames"));
        }
        const ModelInstance &baked_model = scene.models[the_one_model_of_this_bake];
        const DeformSkeleton &skeleton = baked_model.skeleton();

        std::snprintf(
            buffer, sizeof(buffer),
            "bake: evaluated frames %lld..%lld (%lld frames) x %zu bones | physics %s (profile '%s', %d "
            "substep(s), %lld step(s), gravity %.6g/%.6g/%.6g)",
            start, end, frame_count, bone_count,
            physics_on ? "on" : "OFF: no stepper was supplied, so physics driven bones stay at their animated pose",
            profile.name.c_str(), substeps, ground_truth.physics_steps, static_cast<double>(profile.gravity.x),
            static_cast<double>(profile.gravity.y), static_cast<double>(profile.gravity.z));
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
        for (const std::string &line : ground_truth.stepper_warnings)
            result.log.push_back(line);
        for (const EvalWarning &warning : ground_truth.warnings) {
            warn(warning.code + ": " + warning.message);
        }

        if (physics_on) {
            const auto family_text = [](const char *family_label, const JointBoxFamily &family, bool angular) {
                const char *axis_name = family.worst_axis == 0 ? "x" : (family.worst_axis == 1 ? "y" : "z");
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
            const auto snapshot_report = [&](const char *label, const PhysicsFeasibilitySnapshot &snapshot) {
                const std::string line =
                    std::string("bake: start pose feasibility (zero tolerance, the boxes come from the asset), ") +
                    label + " frame " + std::to_string(snapshot.frame) + ": " +
                    family_text("translation", snapshot.boxes.translation, false) + " | " +
                    family_text("angular", snapshot.boxes.angular, true);
                info(line);
                if (snapshot.boxes.translation.violating > 0 || snapshot.boxes.angular.violating > 0) {
                    if (!feasibility_worst.empty())
                        feasibility_worst += " | ";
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
                     "tolerance -- " +
                     feasibility_worst +
                     ". A WARNING, never a failure: an infeasible start pose is the motion's or the model's "
                     "business, and the pre-roll is never extended automatically. The two box families are judged "
                     "separately on purpose: the translation box covers the joints whose two bodies follow bones, "
                     "the angular box covers the joints that contain a physics-and-bone-position-aligned body, and "
                     "the angular reading would report a flood of false positives for the first family.");
            }
        }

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
        for (const RigidBody &body : baked_model.rigid_bodies()) {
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
        for (const std::string &name : ik_bone_names) {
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
        }

        std::vector<std::vector<BakedKey>> baked(bone_count);
        std::size_t dense_bones = 0;
        std::size_t sparse_bones = 0;
        std::size_t empty_bones = 0;
        std::size_t sparse_keys_out = 0;
        for (std::size_t i = 0; i < bone_count; i++) {
            std::vector<BakedKey> &keys = baked[i];
            if (dense[i].any())
                continue;
            const int track = source_track[i];
            if (track < 0 || baked_model.motion.bone_tracks[static_cast<std::size_t>(track)].keyframes.empty()) {
                empty_bones++;
                continue;
            }
            sparse_bones++;
            const BoneTrack &source = baked_model.motion.bone_tracks[static_cast<std::size_t>(track)];
            keys.resize(source.keyframes.size());
            for (std::size_t k = 0; k < source.keyframes.size(); k++) {
                const BoneKeyframe &keyframe = source.keyframes[k];
                BakedKey &key = keys[k];
                key.frame = keyframe.frame;
                key.pos = keyframe.translation;
                key.rot = quat_normalize(
                    Quat{keyframe.rotation.x, keyframe.rotation.y, keyframe.rotation.z, keyframe.rotation.w});
                key.curve[io::kVmdChannelX] = to_vmd_curve(keyframe.ix);
                key.curve[io::kVmdChannelY] = to_vmd_curve(keyframe.iy);
                key.curve[io::kVmdChannelZ] = to_vmd_curve(keyframe.iz);
                key.curve[io::kVmdChannelRotation] = to_vmd_curve(keyframe.irotation);
            }
            sparse_keys_out += keys.size();
        }

        std::vector<BoneIndex> write_order(bone_count);
        std::iota(write_order.begin(), write_order.end(), 0);
        std::stable_sort(write_order.begin(), write_order.end(), [&skeleton](BoneIndex a, BoneIndex b) {
            return skeleton.bones[static_cast<std::size_t>(a)].deform_layer <
                   skeleton.bones[static_cast<std::size_t>(b)].deform_layer;
        });
        std::vector<std::vector<WrittenAppend>> written_append(bone_count);
        std::vector<char> written(bone_count, 0);
        for (BoneIndex ordered : write_order) {
            const std::size_t i = static_cast<std::size_t>(ordered);
            if (!dense[i].any())
                continue;
            std::vector<BakedKey> &keys = baked[i];
            dense_bones++;
            keys.resize(static_cast<std::size_t>(frame_count));
            const BoneAppend &append = skeleton.bones[i].append;
            const std::size_t append_parent = append.parent >= 0 ? static_cast<std::size_t>(append.parent) : 0;
            const bool read_written_parent = append.parent >= 0 && append_parent < bone_count &&
                                             dense[append_parent].any() && written[append_parent] != 0;
            if (eats_append(skeleton, i)) {
                written_append[i].resize(static_cast<std::size_t>(frame_count));
            }
            for (long long f = start; f <= end; f++) {
                const std::size_t at = static_cast<std::size_t>(f - start);
                const LocalPose &truth = ground_truth.poses[at][i];
                keys[at].frame = static_cast<FrameIndex>(f);
                Vec3 append_translate = truth.append_translate;
                Quat append_rotate = truth.append_rotate;
                if (read_written_parent) {
                    const LocalPose &parent_truth = ground_truth.poses[at][append_parent];
                    AppendSourcePose source;
                    source.anim_translate = baked[append_parent][at].pos;
                    source.anim_rotate = baked[append_parent][at].rot;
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
                keys[at].pos = key_space_translate(truth.translate, truth.base_translate, append_translate);
                keys[at].rot = key_space_rotation(truth.rotate, append_rotate, truth.base_rotate);
                for (int channel = 0; channel < 4; channel++)
                    keys[at].curve[channel] = io::VmdBezier{};
                if (!written_append[i].empty()) {
                    written_append[i][at].translate = append_translate;
                    written_append[i][at].rotate = append_rotate;
                }
            }
            written[i] = 1;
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
        if (ec)
            return fail("cannot create output directory '" + output_dir + "': " + ec.message());
        const std::string vmd_name = file_stem(model_path) + "_baked.vmd";
        const std::string vmd_path = join_path(output_dir, vmd_name);
        const std::string vmd_staging_path = vmd_path + "." + unique_suffix("staging");
        auto fail_bake = [&](const std::string &message) {
            remove_staging_file(vmd_staging_path);
            return fail(message);
        };
        const std::string model_display_name = baked_model.name.empty() ? file_stem(model_path) : baked_model.name;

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
            for (const MorphTrack &track : baked_model.motion.morph_tracks) {
                for (const MorphKeyframe &key : track.keyframes) {
                    io::VmdMorphKey out;
                    out.morph_name = track.morph_name;
                    out.frame = static_cast<std::uint32_t>(key.frame);
                    out.weight = key.weight;
                    file.morph_keys.push_back(out);
                }
            }
            if (!ik_bone_names.empty()) {
                io::VmdIkKey ik;
                ik.frame = 0;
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
                return fail_bake("cannot encode the baked VMD for '" + vmd_path + "': " + write_error);
            }
            for (const std::string &text : write_warnings)
                warn("vmd: " + text);
            if (!write_staging_file(vmd_staging_path, final_bytes.data(), final_bytes.size(), &write_error)) {
                return fail_bake("cannot write '" + vmd_path + "': " + write_error);
            }
        }

        const std::string vmd_sha = sha256_of_bytes(final_bytes);
        const long long vmd_bytes = static_cast<long long>(final_bytes.size());
        std::string hash_error;

        std::error_code install_error;
        std::filesystem::rename(std::filesystem::path(io::utf8_to_wide(vmd_staging_path)),
                                std::filesystem::path(io::utf8_to_wide(vmd_path)), install_error);
        if (install_error) {
            return fail_bake("cannot install the baked VMD as '" + vmd_path + "': renaming '" + vmd_staging_path +
                             "' failed: " + system_error_text(install_error));
        }
        report_export_commit(vmd_path, vmd_bytes, vmd_sha, export_report_events());

        std::size_t baked_bone_keys = 0;
        for (const std::vector<BakedKey> &keys : baked)
            baked_bone_keys += keys.size();
        const std::size_t dense_key_count = baked_bone_keys - sparse_keys_out;
        std::snprintf(buffer, sizeof(buffer),
                      "bake: wrote %s (%lld bytes, sha256 %s): %zu bone keys (%zu on %zu per-frame-dense bones, %zu on "
                      "%zu FK bones), %zu morph keys, %zu IK-off key(s) covering %zu IK bone(s)",
                      vmd_path.c_str(), vmd_bytes, vmd_sha.c_str(), baked_bone_keys, dense_key_count, dense_bones,
                      sparse_keys_out, sparse_bones, baked_model.motion.morph_keyframe_count(),
                      ik_bone_names.empty() ? static_cast<std::size_t>(0) : static_cast<std::size_t>(1),
                      ik_bone_names.size());
        info(buffer);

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
                                    std::filesystem::path(io::utf8_to_wide(ground_truth_path)), truth_install_error);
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
        manifest.physics_inputs.gravity_source = gravity_source;
        manifest.physics_inputs.start_frame = start;
        manifest.physics_inputs.start_frame_source = "invocation";
        manifest.physics_inputs.preroll_blend_steps = profile.preroll.blend_steps;
        manifest.physics_inputs.preroll_hold_steps = profile.preroll.hold_steps;
        manifest.physics_inputs.preroll_source = preroll_source;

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
        if (!make_entry("model", model_path, &entry, &error))
            return fail_bake("manifest: " + error);
        manifest.inputs.push_back(entry);
        if (has_motion) {
            if (!make_entry("motion", motion_path, &entry, &error))
                return fail_bake("manifest: " + error);
            manifest.inputs.push_back(entry);
        }
        entry.role = "baked_motion";
        entry.sha256 = vmd_sha;
        entry.bytes = vmd_bytes;
        entry.path = vmd_name;
        manifest.outputs.push_back(entry);

        ManifestOperator bake_op;
        bake_op.name = "bake";
        bake_op.params["model"] = forward_slashes(model_path);
        if (has_motion)
            bake_op.params["motion"] = forward_slashes(motion_path);
        bake_op.params["profile"] = profile.name;
        bake_op.params["profile_origin"] = profile.origin_name();
        bake_op.params["substeps"] = std::to_string(substeps);
        if (preroll_source == "override") {
            bake_op.params["preroll"] =
                std::to_string(profile.preroll.blend_steps) + "," + std::to_string(profile.preroll.hold_steps);
        }
        bake_op.params["start"] = std::to_string(start);
        bake_op.params["end"] = std::to_string(end);
        bake_op.params["physics"] = physics_on ? "on" : "off";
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
                      baked_model.name.c_str(), bone_count, start, end, profile.name.c_str(), profile_version, substeps,
                      physics_on ? "on" : "off");
        result.log.push_back(log_line(LogLevel::Ok, buffer));
        result.ok = true;
        return result;
    };
    return op;
}

}
