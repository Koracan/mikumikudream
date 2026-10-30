#include "physics/physics_driver.h"
#include "physics/physics_inputs.h"
#include "physics/physics_stepper_factory.h"
#include "physics/physics_text.h"

#include "core/flag_scope.h"
#include "core/instance_transform.h"
#include "core/switch.h"
#include "eval/skeleton_evaluator.h"
#include "io/json_writer.h"
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "operators/registry.h"

#include <algorithm>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <memory>
#include <string>
#include <vector>

#include "physics/physics_probe_internal.h"

namespace mmdm {
namespace {

constexpr const char *kProbeOutputSchema = "mmdm.physics.probe/1";
constexpr int kProbeOutputVersion = 1;

const std::string *param(const Params &params, const char *key) {
    const auto it = params.find(key);
    return it == params.end() ? nullptr : &it->second;
}

std::string param_or(const Params &params, const char *key, const std::string &fallback) {
    const std::string *value = param(params, key);
    return value == nullptr ? fallback : *value;
}

bool parse_int(const std::string &text, int &out) {
    if (text.empty())
        return false;
    char *end = nullptr;
    const long value = std::strtol(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0')
        return false;
    out = static_cast<int>(value);
    return true;
}

bool parse_vec3(const std::string &text, Vec3 &out) {
    float values[3] = {0.0f, 0.0f, 0.0f};
    std::size_t begin = 0;
    for (int i = 0; i < 3; ++i) {
        const std::size_t comma = text.find(',', begin);
        const std::string token = i == 2 ? text.substr(begin) : text.substr(begin, comma - begin);
        if (i != 2 && comma == std::string::npos)
            return false;
        try {
            values[i] = std::stof(token);
        } catch (...) {
            return false;
        }
        begin = comma + 1;
    }
    out = Vec3{values[0], values[1], values[2]};
    return true;
}

std::string jbool(bool value) { return value ? "true" : "false"; }
std::string jint(long long value) { return json::integer(value); }
std::string jnum(double value) { return json::number(value); }
std::string jstr(const std::string &value) { return json::quote(value); }

std::string jvec3(const Vec3 &v) { return "[" + jnum(v.x) + "," + jnum(v.y) + "," + jnum(v.z) + "]"; }
std::string jvec4(const Vec4 &v) { return "[" + jnum(v.x) + "," + jnum(v.y) + "," + jnum(v.z) + "," + jnum(v.w) + "]"; }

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

class JsonList {
  public:
    void add(const std::string &item) {
        if (!first_)
            body_ += ",";
        first_ = false;
        body_ += item;
    }
    std::string str() const { return "[" + body_ + "]"; }

  private:
    std::string body_;
    bool first_ = true;
};

std::string jstr_list(const std::vector<std::string> &values) {
    JsonList list;
    for (const auto &value : values)
        list.add(jstr(value));
    return list.str();
}

struct FrameSample {
    FrameIndex frame = 0;
    std::vector<PhysicsBodySample> bodies;
    std::vector<PhysicsBonePose> bones;
    PhysicsWorldReadings readings;
};

struct InstanceInfo {
    std::string name;
    std::string source;
    std::size_t rigid_body_count = 0;
    std::size_t joint_count = 0;
};

std::string file_name_only(const std::string &path) {
    std::error_code code;
    const std::filesystem::path name = std::filesystem::path(path).filename();
    return name.empty() ? path : name.string();
}

struct RestOrigins {
    std::vector<Vec3> bone_origins;
    std::vector<Vec3> body_origins;
    std::vector<Vec3> joint_origins;
};

RestOrigins snapshot_rest_origins(const ModelInstance &model) {
    RestOrigins out;
    for (const Bone &bone : model.skeleton().bones)
        out.bone_origins.push_back(bone.origin);
    for (const RigidBody &body : model.rigid_bodies())
        out.body_origins.push_back(body.origin);
    for (const Joint &joint : model.joints())
        out.joint_origins.push_back(joint.origin);
    return out;
}

bool vec3_bits_equal(const Vec3 &a, const Vec3 &b) { return a.x == b.x && a.y == b.y && a.z == b.z; }

double vec3_distance(const Vec3 &a, const Vec3 &b) {
    const double dx = static_cast<double>(a.x) - static_cast<double>(b.x);
    const double dy = static_cast<double>(a.y) - static_cast<double>(b.y);
    const double dz = static_cast<double>(a.z) - static_cast<double>(b.z);
    return std::sqrt(dx * dx + dy * dy + dz * dz);
}

struct RestDiff {
    long long changed = 0;
    double worst = 0.0;
    std::vector<std::string> examples;
};

void diff_rest_list(const char *kind, std::size_t model_index, const std::vector<Vec3> &current,
                    const std::vector<Vec3> &reference, const std::vector<std::string> &names, RestDiff &out) {
    if (current.size() != reference.size()) {
        ++out.changed;
        out.examples.push_back("model " + std::to_string(model_index) + ": " + std::string(kind) + " count is " +
                               std::to_string(current.size()) + ", the reference has " +
                               std::to_string(reference.size()));
        return;
    }
    for (std::size_t i = 0; i < current.size(); ++i) {
        if (vec3_bits_equal(current[i], reference[i]))
            continue;
        ++out.changed;
        const double distance = vec3_distance(current[i], reference[i]);
        if (distance > out.worst)
            out.worst = distance;
        if (out.examples.size() < 6) {
            out.examples.push_back("model " + std::to_string(model_index) + " " + std::string(kind) + " #" +
                                   std::to_string(i) + (i < names.size() ? " '" + names[i] + "'" : std::string()) +
                                   ": origin (" + std::to_string(current[i].x) + ", " + std::to_string(current[i].y) +
                                   ", " + std::to_string(current[i].z) + ") != (" + std::to_string(reference[i].x) +
                                   ", " + std::to_string(reference[i].y) + ", " + std::to_string(reference[i].z) + ")");
        }
    }
}

RestDiff diff_rest_origins(const RestOrigins &current, const RestOrigins &reference, std::size_t model_index,
                           const ModelInstance &current_model) {
    RestDiff out;
    std::vector<std::string> bone_names, body_names, joint_names;
    for (const Bone &bone : current_model.skeleton().bones)
        bone_names.push_back(bone.name);
    for (const RigidBody &body : current_model.rigid_bodies())
        body_names.push_back(body.name.empty() ? body.name_en : body.name);
    for (const Joint &joint : current_model.joints())
        joint_names.push_back(joint.name.empty() ? joint.name_en : joint.name);
    diff_rest_list("bone", model_index, current.bone_origins, reference.bone_origins, bone_names, out);
    diff_rest_list("rigid body", model_index, current.body_origins, reference.body_origins, body_names, out);
    diff_rest_list("joint", model_index, current.joint_origins, reference.joint_origins, joint_names, out);
    return out;
}

}

Operator make_physics_probe_operator() {
    Operator op{"physics_probe", {kWayExecute, false, false, OperatorVisibility::Internal, true}};
    op.summary =
        "self-check: step the physics world frame by frame and write what the bodies and the physics bones did";
    op.params = {
        {"synthetic", false,
         "use a built-in scene instead of a PMX file: three-modes | clamp | extremes | chain-clean | pendulum-static | collision-demo",
         "", ParamType::Text},
        {"model", false, "PMX model path (instance 0)", "", ParamType::Text},
        {"motion", false,
         "VMD motion for instance 0. With it the probe drives the **pose channel** exactly like bake/GUI do "
         "(SkeletonEvaluator publishes this frame's FK/IK pose, then the same begin_frame -> N x substep -> "
         "end_frame runs), so the pre-roll goes rest -> pose and the world is seeded at this frame's pose. "
         "Without it there is no pose channel and the world is seeded from the modeled rest pose (the synthetic "
         "self-check path). This is what makes 'probe and bake are the same world' judgeable at all",
         "", ParamType::Text},
        {"model2", false, "second PMX model path (instance 1, same physics world)", "", ParamType::Text},
        {"model2_offset", false,
         "x,y,z translation of instance 1; shorthand for --instance_transform 1:t=x,y,z. It moves the instance and does not change the model's rest data",
         "", ParamType::Numbers},
        {"instance_transform", false,
         "per-instance transform: <index>:t=x,y,z[;r=x,y,z,w][;s=x,y,z], entries separated by pipe. p_scene = R * p_model + T (rotate about the model's own origin, then translate). There is no scale: any s other than (1,1,1) is refused",
         "", ParamType::Text},
        {"corrupt_rest", false,
         "off (default) = run the checks as they are; on = after the scene is built, deliberately move the first bone, rigid body and joint origin of every instance by +1, so the rest-data-unchanged check has to fail",
         "", ParamType::Switch},
        {"inject_substep", false,
         "deliberately hand ONE illegal substep context to the stepper on the first visible frame: none | "
         "no-begin-frame | bad-range | bad-step-seconds | zero-step-seconds | plus-one-ulp (default none). The first "
         "four give the stepper's defensive warnings a red arm; the last two move the fixed step itself "
         "(zero-step-seconds = the world walks no step at all, plus-one-ulp = the boundary where it must still walk "
         "exactly one). No production entry point reaches any of them",
         "", ParamType::Text},
        {"inject_input_change", false,
         "deliberately change ONE world input between two begin_frame() calls on the SAME frame number: none | "
         "gravity | substeps | profile-identity (default none). none is the positive control (nothing is changed, so "
         "the world must NOT be rebuilt); the other three change exactly one input outside the entry point (which "
         "would refuse the injected substep count and the injected profile identity), so the world MUST be rebuilt "
         "even though the frame number does not go backwards. The conclusion is read from the stepper's "
         "world_rewound flag, never from prose, and --output gains no field. No production entry point reaches this "
         "seam: changing an input means rebuilding the session",
         "", ParamType::Text},
        {"inject_input_frame", false,
         "frame the --inject_input_change seam fires on (default: the second visible frame when the run has one, "
         "else the first). A frame outside [start, start+frames-1] is refused: an injection that cannot be reached "
         "must not look like a clean run",
         "", ParamType::Integer},
        {"continue_substeps", false,
         "after the driven frames, take k MORE substeps on the frame the world is already on (continue on the same "
         "frame: k substeps, no reset, no frame change). 0 = off (default). The readings after it (world frame, "
         "stepper steps, world_rewound) are what the criterion reads: a reset would re-run the pre-roll and report "
         "a rewind, and the world frame would move. No production entry point reaches this seam yet: the resident "
         "loop is the one that will call it",
         "", ParamType::Integer},
        {"corrupt_nan", false,
         "off (default) = run the checks as they are; on = after the scene is built, put a non-finite number into it "
         "(the first rigid body's rest origin of every instance -- the measured side of the joint-box check), so the "
         "joint-box check has to count NaN as out of range instead of reading it as 'inside the box'",
         "", ParamType::Switch},
        {"profile", false, "physics profile name or path (default: stable)", "", ParamType::Text},
        {"substeps", false, "substeps per 30fps frame; must be one that the profile allows", "", ParamType::Integer},
        {"frames", false, "number of frames to simulate (default 90)", "", ParamType::Integer},
        {"preroll", false,
         "override the profile's pre-roll lengths for this run: <blend_steps>,<hold_steps>, both counted in physics "
         "steps and both >= 0 (0,0 = off). The override does not change the profile's name, and the report records "
         "both the effective lengths and that they came from the command line",
         "", ParamType::Integers},
        {"start", false,
         "first frame (default 0): the world is seeded here (at the modeled rest pose when the pre-roll is on, at this frame's pose when it is off), and then this frame advances its substeps like every other visible frame, so it means start simulating here, not clip out a range",
         "", ParamType::Integer},
        {"sample_every", false, "sample the per-frame dump every K frames (default 1)", "", ParamType::Integer},
        {"bones", false,
         "on (default) = the per-frame dump carries the bone poses too; off = it carries the rigid bodies only", "",
         ParamType::Switch},
        {"instances", false, "built-in scenes only: keep only the first K instances", "", ParamType::Integer},
        {"output", false,
         "write the JSON result (per-frame bodies and bones, plus the reports) here. Every one of these documents "
         "carries the format identity (schema + version) next to \"operator\"",
         "", ParamType::Text},
        {"ground-truth", false,
         "also write the evaluated per-frame bone world matrices of instance 0 as JSONL, in exactly the format "
         "bake --ground-truth / dump_bones --format json write. It is the **same file** a bake of the same model, "
         "motion, profile and frame range writes: that is how 'probe and bake are the same world' is judged (byte "
         "for byte, line for line). It is a bake-format exchange file, so it carries bake's format identity and "
         "not the probe's",
         "", ParamType::Text},
        {"bones", false,
         "on (default) = the per-frame dump carries the bone poses too; off = it carries the rigid bodies only", "",
         ParamType::Switch},
    };
    op.rules_of_the_way = physics_probe_flag_scope_error;
    op.execute = [](const Params &params) -> OperatorResult {
        std::vector<std::string> log;
        const auto fail = [&log](const std::string &message) {
            log.push_back(log_line(LogLevel::Fail, message));
            return OperatorResult{false, log};
        };

        const std::string profile_request = param_or(params, "profile", "stable");
        PhysicsProfileLoad loaded = resolve_physics_profile(profile_request);
        for (const auto &line : loaded.log)
            log.push_back(line);
        if (!loaded.ok()) {
            for (const auto &error : loaded.errors)
                log.push_back(log_line(LogLevel::Fail, error));
            return {false, log};
        }
        PhysicsProfile profile = loaded.profile;
        std::string preroll_source = "profile";
        if (const std::string *value = param(params, "preroll")) {
            int blend_steps = 0;
            int hold_steps = 0;
            std::string preroll_error;
            if (!parse_preroll_override(*value, blend_steps, hold_steps, preroll_error)) {
                return fail(preroll_error);
            }
            profile.preroll.blend_steps = blend_steps;
            profile.preroll.hold_steps = hold_steps;
            preroll_source = "override";
        }

        int substeps = profile.substeps;
        if (const std::string *value = param(params, "substeps")) {
            if (!parse_int(*value, substeps)) {
                return fail("--substeps must be an integer, got: " + *value);
            }
            if (!profile.allows_substeps(substeps)) {
                return fail("--substeps " + std::to_string(substeps) + " is not allowed by the profile '" +
                            profile.name + "' (allowed " + profile.allowed_substeps_text() +
                            "): the substep count is the physical discretisation, so a value outside the profile would "
                            "make the result incomparable with anything recorded; edit the profile instead");
            }
        }

        const ResolvedPhysicsInputs inputs = resolve_physics_inputs(profile, substeps);

        int frames = 90;
        if (const std::string *value = param(params, "frames")) {
            if (!parse_int(*value, frames) || frames < 0)
                return fail("--frames must be a non-negative integer, got: " + *value);
        }
        int start = 0;
        if (const std::string *value = param(params, "start")) {
            if (!parse_int(*value, start))
                return fail("--start must be an integer, got: " + *value);
        }
        if (start < 0)
            return fail("--start must not be negative");
        int sample_every = 1;
        if (const std::string *value = param(params, "sample_every")) {
            if (!parse_int(*value, sample_every) || sample_every < 1) {
                return fail("--sample_every must be an integer >= 1, got: " + *value);
            }
        }
        Switch bones_value = Switch::On;
        if (const std::string *value = param(params, "bones")) {
            (void)parse_switch_or_default(*value, Switch::On, &bones_value);
        }
        const bool include_bones = bones_value == Switch::On;
        int keep_instances = 0;
        if (const std::string *value = param(params, "instances")) {
            if (!parse_int(*value, keep_instances) || keep_instances < 1) {
                return fail("--instances must be an integer >= 1, got: " + *value);
            }
        }
        Switch corrupt_rest_value = Switch::Off;
        if (const std::string *value = param(params, "corrupt_rest")) {
            if (!parse_switch_or_default(*value, Switch::Off, &corrupt_rest_value)) {
                return fail("--corrupt-rest must be 1/0, got: " + *value);
            }
        }
        const bool corrupt_rest = corrupt_rest_value == Switch::On;
        Switch corrupt_nan_value = Switch::Off;
        if (const std::string *value = param(params, "corrupt_nan")) {
            if (!parse_switch_or_default(*value, Switch::Off, &corrupt_nan_value)) {
                return fail("--corrupt_nan must be 1/0, got: " + *value);
            }
        }
        const bool corrupt_nan = corrupt_nan_value == Switch::On;
        const std::string inject_substep = param_or(params, "inject_substep", "none");
        if (inject_substep != "none" && inject_substep != "no-begin-frame" && inject_substep != "bad-range" &&
            inject_substep != "bad-step-seconds" && inject_substep != "zero-step-seconds" &&
            inject_substep != "plus-one-ulp") {
            return fail("--inject_substep '" + inject_substep +
                        "' is not one of: none | no-begin-frame | bad-range | bad-step-seconds | zero-step-seconds | "
                        "plus-one-ulp (a misspelling must not be silently ignored)");
        }
        const std::string *inject_input_value = param(params, "inject_input_change");
        const std::string inject_input = param_or(params, "inject_input_change", "none");
        if (inject_input != "none" && inject_input != "gravity" && inject_input != "substeps" &&
            inject_input != "profile-identity") {
            return fail("--inject_input_change '" + inject_input +
                        "' is not one of: none | gravity | substeps | profile-identity (a misspelling must not be "
                        "silently ignored)");
        }
        if (inject_input_value != nullptr && inject_substep != "none") {
            return fail("--inject_substep " + inject_substep + " and --inject_input_change " + inject_input +
                        " were both given: both wrap the stepper and both change what the run means, so there is no "
                        "defensible winner between them (a stack would make the red arm unattributable) -- give one "
                        "of them");
        }
        if (param(params, "inject_input_frame") != nullptr && inject_input_value == nullptr) {
            return fail("--inject_input_frame needs --inject_input_change: on its own it names the frame of a seam "
                        "that is not there");
        }
        int continue_substeps = 0;
        if (const std::string *value = param(params, "continue_substeps")) {
            if (!parse_int(*value, continue_substeps) || continue_substeps < 0 || continue_substeps > 1024) {
                return fail("--continue_substeps must be an integer in [0, 1024], got '" + *value + "'");
            }
        }
        int inject_input_frame = -1;
        if (param(params, "inject_input_frame") != nullptr) {
            if (!parse_int(*param(params, "inject_input_frame"), inject_input_frame)) {
                return fail("--inject_input_frame must be an integer, got: " + *param(params, "inject_input_frame"));
            }
            if (inject_input_frame < 0) {
                return fail("--inject_input_frame must not be negative, got: " + *param(params, "inject_input_frame") +
                            " (the default is used only when the flag is not given at all: a negative frame must "
                            "not silently become the default)");
            }
        }

        Scene scene;
        std::vector<InstanceInfo> instances;
        std::vector<std::string> rest_source_paths;
        const std::string synthetic = param_or(params, "synthetic", "");
        if (!synthetic.empty()) {
            if (synthetic == "three-modes") {
                build_three_modes_scene(scene);
            } else if (synthetic == "clamp") {
                build_clamp_scene(scene);
            } else if (synthetic == "extremes") {
                build_extremes_scene(scene);
            } else if (synthetic == "chain-clean") {
                build_chain_clean_scene(scene);
            } else if (synthetic == "pendulum-static") {
                build_pendulum_static_scene(scene);
            } else if (synthetic == "collision-demo") {
                build_collision_demo_scene(scene);
            } else {
                return fail("unknown --synthetic scene '" + synthetic +
                            "' (three-modes | clamp | extremes | chain-clean | pendulum-static | collision-demo)");
            }
            if (keep_instances > 0 && static_cast<std::size_t>(keep_instances) < scene.models.size()) {
                scene.models.resize(static_cast<std::size_t>(keep_instances));
                log.push_back(log_line(LogLevel::Info, "--instances " + std::to_string(keep_instances) +
                                                           ": the synthetic scene keeps only the first " +
                                                           std::to_string(keep_instances) + " instance(s)"));
            }
            for (std::size_t i = 0; i < scene.models.size(); ++i) {
                instances.push_back(InstanceInfo{scene.models[i].name, "synthetic:" + synthetic,
                                                 scene.models[i].rigid_bodies().size(),
                                                 scene.models[i].joints().size()});
            }
        } else {
            const std::string *model_path = param(params, "model");
            if (model_path == nullptr)
                return fail("physics_probe needs --model <pmx> or --synthetic <scene>");
            struct Source {
                std::string path;
            };
            std::vector<Source> sources{{*model_path}};
            if (const std::string *second = param(params, "model2"))
                sources.push_back(Source{*second});
            for (const auto &source : sources)
                rest_source_paths.push_back(source.path);
            for (const auto &source : sources) {
                ModelInstance instance;
                std::string error;
                LoadStats stats;
                if (!load_model_file(source.path, instance, error, &stats)) {
                    return fail("cannot read model '" + source.path + "': " + error);
                }
                for (const auto &warning : instance.warnings) {
                    log.push_back(
                        log_line(LogLevel::Warn, "model '" + instance.name + "' (reader): " + warning.message));
                }
                instances.push_back(InstanceInfo{instance.name, file_name_only(source.path),
                                                 instance.rigid_bodies().size(), instance.joints().size()});
                scene.models.push_back(std::move(instance));
            }
            if (const std::string *offset_text = param(params, "model2_offset")) {
                Vec3 offset;
                if (!parse_vec3(*offset_text, offset)) {
                    return fail("--model2_offset must be x,y,z, got: " + *offset_text);
                }
                if (scene.models.size() < 2) {
                    return fail("--model2_offset needs --model2");
                }
                if (param(params, "instance_transform") != nullptr) {
                    return fail("--model2_offset and --instance_transform were both given: both set instance 1's "
                                "transform and there is no defensible winner between them, so this is refused "
                                "instead of silently picking one (--model2_offset is exactly the shorthand "
                                "--instance_transform \"1:t=<x>,<y>,<z>\")");
                }
                scene.models[1].transform.translation = offset;
            }
            if (scene.models.empty())
                return fail("no model loaded");
        }

        if (const std::string *spec = param(params, "instance_transform")) {
            std::vector<InstanceTransform> transforms;
            for (const ModelInstance &model : scene.models)
                transforms.push_back(model.transform);
            const std::string problem = instance_transform_parse(*spec, scene.models.size(), transforms);
            if (!problem.empty())
                return fail(problem);
            for (std::size_t i = 0; i < scene.models.size(); ++i)
                scene.models[i].transform = transforms[i];
        }
        std::string motion_path;
        if (const std::string *value = param(params, "motion"))
            motion_path = *value;
        if (!motion_path.empty()) {
            if (scene.models.empty()) {
                return fail("--motion needs a model: there is no instance 0 to sample the motion onto");
            }
            Motion camera_motion;
            MotionLoadStats motion_stats;
            std::string motion_error;
            if (!load_motion_file(motion_path, scene.models[0], camera_motion, motion_error, &motion_stats)) {
                return fail("cannot read motion '" + motion_path + "': " + motion_error);
            }
            for (const SceneWarning &warning : scene.models[0].warnings) {
                if (warning.code.compare(0, 4, "vmd.") == 0) {
                    log.push_back(
                        log_line(LogLevel::Warn, "motion '" + motion_path + "' (reader): " + warning.message));
                }
            }
            log.push_back(log_line(LogLevel::Info,
                                   "motion '" + motion_path + "': sampled onto instance 0 (bone keys " +
                                       std::to_string(scene.models[0].motion.bone_keyframe_count()) + ", morph keys " +
                                       std::to_string(scene.models[0].motion.morph_keyframe_count()) + "), max frame " +
                                       std::to_string(static_cast<long long>(scene.models[0].motion.max_frame)) +
                                       "; the pose channel is now published every frame, so the pre-roll target is "
                                       "this frame's pose (rest -> pose, the same seed as bake)"));
        }
        scene.timeline.start = static_cast<FrameIndex>(start);
        scene.timeline.end =
            static_cast<FrameIndex>(static_cast<long long>(start) + static_cast<long long>(frames) - 1);
        scene.timeline.fps = kTimelineFPS;
        for (std::size_t i = 0; i < scene.models.size(); ++i) {
            log.push_back(
                log_line(LogLevel::Info, "instance " + std::to_string(i) + " '" + scene.models[i].name +
                                             "' transform: " + instance_transform_text(scene.models[i].transform)));
        }

        std::vector<RestOrigins> rest_before;
        for (const ModelInstance &model : scene.models)
            rest_before.push_back(snapshot_rest_origins(model));
        if (corrupt_rest) {
            for (ModelInstance &model : scene.models) {
                ModelAsset *asset = model.an_asset_of_its_own();
                if (!asset->skeleton.bones.empty())
                    asset->skeleton.bones[0].origin.x += 1.0f;
                if (!asset->rigid_bodies.empty())
                    asset->rigid_bodies[0].origin.x += 1.0f;
                if (!asset->joints.empty())
                    asset->joints[0].origin.x += 1.0f;
            }
            log.push_back(log_line(LogLevel::Warn,
                                   "--corrupt-rest 1: the rest origins (first bone/rigid body/joint of every "
                                   "instance) were deliberately bumped by +1 outside the production path, so the "
                                   "'rest data unchanged' check MUST fail below (this is the counter-proof that the "
                                   "check is not vacuous)"));
        }
        if (corrupt_nan) {
            const float nan = std::numeric_limits<float>::quiet_NaN();
            for (ModelInstance &instance : scene.models) {
                ModelAsset *asset = instance.an_asset_of_its_own();
                if (!asset->rigid_bodies.empty())
                    asset->rigid_bodies[0].origin.x = nan;
            }
            log.push_back(log_line(
                LogLevel::Warn,
                "--corrupt_nan 1: a NaN was put into the first rigid body's rest origin of every instance (the "
                "measured side of the joint-box check), so the check has to count it as OUT OF RANGE instead of "
                "reading it as 'inside the box'. This is a deliberate injection outside the production path"));
        }

        std::string header;
        header = format_text("profile=%s origin=%s named_profile=%s substeps N=%d dt=1/(%g*%d) frames=%d start=%d "
                             "steps_expected=%d (frames x N: every visible frame advances N substeps) "
                             "gravity=(%g, %g, %g)",
                             profile.name.c_str(), profile.origin_name(), profile.is_named_file() ? "yes" : "no",
                             inputs.substeps, inputs.frame_rate, inputs.substeps, frames, start,
                             frames * inputs.substeps, static_cast<double>(profile.gravity.x),
                             static_cast<double>(profile.gravity.y), static_cast<double>(profile.gravity.z));
        log.push_back(log_line(LogLevel::Info, header));
        header =
            format_text("solver: iterations=%d split_impulse=%d split_impulse_penetration_threshold=%g erp=%g erp2=%g",
                        profile.solver.iterations, profile.solver.split_impulse ? 1 : 0,
                        static_cast<double>(profile.solver.split_impulse_penetration_threshold),
                        static_cast<double>(profile.erp), static_cast<double>(profile.erp2));
        log.push_back(log_line(LogLevel::Info, header));
        header = format_text(
            "sleeping: linear_threshold=%g angular_threshold_deg=%g disable_deactivation=%d | "
            "additional_damping: enabled=%d factor=%g linear_threshold_sqr=%g angular_threshold_sqr=%g | "
            "joints: disable_collisions_between_linked_bodies=%d",
            static_cast<double>(profile.sleeping.linear_threshold),
            static_cast<double>(profile.sleeping.angular_threshold_deg), profile.sleeping.disable_deactivation ? 1 : 0,
            profile.additional_damping.enabled ? 1 : 0, static_cast<double>(profile.additional_damping.factor),
            static_cast<double>(profile.additional_damping.linear_threshold_sqr),
            static_cast<double>(profile.additional_damping.angular_threshold_sqr),
            profile.joints.disable_collisions_between_linked_bodies ? 1 : 0);
        log.push_back(log_line(LogLevel::Info, header));
        header = format_text("preroll: blend_steps=%d hold_steps=%d (both counted in physics steps; 0 + 0 switches the "
                             "pre-roll off) | source=%s",
                             profile.preroll.blend_steps, profile.preroll.hold_steps, preroll_source.c_str());
        log.push_back(log_line(LogLevel::Info, header));

        std::unique_ptr<PhysicsStepper> stepper_owned = make_bullet_physics_stepper(profile);
        PhysicsStepper &stepper = *stepper_owned;
        std::unique_ptr<SubstepInjector> injector;
        PhysicsStepper *driven = &stepper;
        if (inject_substep != "none") {
            const char *expectation =
                inject_substep == "no-begin-frame"
                    ? "substep() before the first begin_frame() -> the 'substep() was called before begin_frame()' "
                      "warning"
                    : (inject_substep == "bad-range"
                           ? "substep_index == substep_count on the first substep -> the 'invalid substep range' "
                             "warning"
                           : "step_seconds 1.5x the profile's fixed step on the first substep -> the 'the evaluator "
                             "asked for step_seconds' warning");
            injector = std::make_unique<SubstepInjector>(stepper, inject_substep, inputs.substeps, inputs.step_seconds);
            driven = injector.get();
            log.push_back(log_line(LogLevel::Warn,
                                   "--inject_substep " + inject_substep +
                                       ": one deliberately illegal substep context is handed to the stepper on the "
                                       "first visible frame, expect " +
                                       expectation +
                                       ". This seam exists only to give the stepper's defensive warnings a red arm: "
                                       "no production entry point reaches them, and --output gains no field."));
        }
        std::unique_ptr<InputChangeInjector> input_injector;
        if (inject_input_value != nullptr) {
            if (frames < 1) {
                return fail("--inject_input_change needs at least one visible frame (--frames >= 1): the seam fires "
                            "on a frame that is actually driven");
            }
            const long long first_frame = start;
            const long long last_frame = static_cast<long long>(start) + frames - 1;
            const long long default_frame = frames > 1 ? first_frame + 1 : first_frame;
            const long long seam_frame = inject_input_frame >= 0 ? inject_input_frame : default_frame;
            if (seam_frame < first_frame || seam_frame > last_frame) {
                return fail(format_text("--inject_input_frame %lld is outside the driven range [%lld, %lld]: an "
                                        "injection that cannot be reached must not look like a clean run (write the "
                                        "wrong frame and this seam would silently do nothing)",
                                        seam_frame, first_frame, last_frame));
            }
            input_injector = std::make_unique<InputChangeInjector>(
                stepper, inject_input, static_cast<FrameIndex>(seam_frame), profile, inputs.substeps, scene);
            driven = input_injector.get();
            log.push_back(log_line(
                LogLevel::Warn,
                "--inject_input_change " + inject_input + ": at frame " + std::to_string(seam_frame) +
                    " begin_frame() is called a second time on the SAME frame number, " +
                    (inject_input == "none"
                         ? std::string("with the world inputs left alone (that is the positive control: the world "
                                       "must NOT be rebuilt)")
                         : ("after deliberately swapping ONE world input (" + inject_input +
                            ") outside the entry point, so the world MUST be rebuilt even though the frame number "
                            "does not go backwards")) +
                    ". This is a deliberate injection and is NOT on any production path (changing an input means "
                    "rebuilding the session), it exists only to give the 'the world is rebuilt because its inputs "
                    "changed, not because the frame number went backwards' rule a red arm, and --output gains no "
                    "field."));
        }
        std::vector<FrameSample> samples;
        PhysicsContactStats contacts_peak;
        long long frames_with_cross_contacts = 0;
        SkeletonEvaluator evaluator(driven, inputs.substeps, profile.name, inputs.step_seconds);
        evaluator.set_start_frame(static_cast<FrameIndex>(start));
        const std::string *ground_truth_param = param(params, "ground-truth");
        const std::string ground_truth_path = ground_truth_param == nullptr ? std::string() : *ground_truth_param;
        std::vector<std::vector<Mat4>> ground_truth_worlds;
        if (!ground_truth_path.empty()) {
            if (scene.models.empty() || frames < 1) {
                return fail("--ground-truth needs at least one instance and at least one frame (--frames >= 1)");
            }
            ground_truth_worlds.resize(static_cast<std::size_t>(frames));
        }
        PhysicsDriverConfig config;
        config.frames = frames;
        config.start_frame = start;
        config.inputs = inputs;
        config.drive_frame = [&evaluator](Scene &target, FrameIndex frame) { evaluator.evaluate(target, frame); };
        config.on_frame_end = [&](FrameIndex frame, int, double) {
            const long long index = static_cast<long long>(frame) - static_cast<long long>(start);
            if (!ground_truth_worlds.empty() && index >= 0 &&
                index < static_cast<long long>(ground_truth_worlds.size()) && !evaluator.results().empty()) {
                const std::vector<BonePose> &bones = evaluator.results().front().bones;
                std::vector<Mat4> &row = ground_truth_worlds[static_cast<std::size_t>(index)];
                row.resize(bones.size());
                for (std::size_t b = 0; b < bones.size(); ++b)
                    row[b] = bones[b].world;
            }
            if (frames > 0 && index % sample_every != 0 && index != frames - 1)
                return;
            const PhysicsContactStats frame_contacts = stepper.contacts();
            contacts_peak.manifolds_same_model =
                std::max(contacts_peak.manifolds_same_model, frame_contacts.manifolds_same_model);
            contacts_peak.manifolds_cross_model =
                std::max(contacts_peak.manifolds_cross_model, frame_contacts.manifolds_cross_model);
            contacts_peak.contact_points_cross_model =
                std::max(contacts_peak.contact_points_cross_model, frame_contacts.contact_points_cross_model);
            if (frame_contacts.manifolds_cross_model > 0)
                ++frames_with_cross_contacts;
            FrameSample sample;
            sample.frame = frame;
            sample.readings = driven->readings();
            stepper.current_body_samples(sample.bodies);
            if (include_bones)
                sample.bones = stepper.report().bones;
            samples.push_back(std::move(sample));
        };
        PhysicsWorldReadings continue_readings;
        long long continue_delta = -1;
        const PhysicsDriverResult run = drive_physics(*driven, scene, config);
        if (run.steps != static_cast<long long>(frames) * substeps) {
            return fail("internal invariant broken: steps=" + std::to_string(run.steps) +
                        " but frames*N=" + std::to_string(static_cast<long long>(frames) * substeps));
        }
        if (input_injector && !input_injector->observed()) {
            return fail("internal invariant broken: the --inject_input_change seam never fired although its frame "
                        "was inside the driven range");
        }
        if (input_injector) {
            log.push_back(log_line(LogLevel::Info,
                                   format_text("input-change seam: mode=%s frame=%d world_digest_before=0x%016llx "
                                               "world_digest_after=0x%016llx world_rewound=%d",
                                               inject_input.c_str(), static_cast<int>(input_injector->inject_frame()),
                                               static_cast<unsigned long long>(input_injector->before_digest()),
                                               static_cast<unsigned long long>(input_injector->after_digest()),
                                               input_injector->rewound() ? 1 : 0)));
        }
        if (continue_substeps > 0) {
            const PhysicsWorldReadings before_continue = stepper.readings();
            driven->continue_substeps(scene, continue_substeps, inputs.step_seconds);
            const PhysicsWorldReadings after_continue = stepper.readings();
            log.push_back(log_line(
                LogLevel::Info,
                format_text("continue-substeps seam: k=%d world_frame=%d (unchanged) steps %lld -> %lld "
                            "(delta %lld) world_rewound=%d",
                            continue_substeps, static_cast<int>(after_continue.world_frame), before_continue.steps,
                            after_continue.steps, after_continue.steps - before_continue.steps,
                            stepper.report().world_rewound ? 1 : 0)));
            continue_readings = after_continue;
            continue_delta = after_continue.steps - before_continue.steps;
        }
        const PhysicsRunReport &report = stepper.report();
        const PhysicsContactStats contacts = stepper.contacts();
        if (const long long preroll_steps = report.settling.steps; preroll_steps > 0) {
            header = format_text(
                "pre-roll: %lld physics step(s) (blend %d + hold %d) ran before the first visible frame; "
                "the stepper took %lld step(s) in total, of which %lld are the visible frames x N",
                preroll_steps, report.settling.blend_steps, report.settling.hold_steps, stepper.steps(), run.steps);
            log.push_back(log_line(LogLevel::Info, header));
            header =
                format_text("settling (at the end of the hold, reported and never judged): dynamic bodies=%d "
                            "max |linear velocity|=%.9g max |angular velocity|=%.9g max per-step displacement=%.9g",
                            report.settling.dynamic_bodies, static_cast<double>(report.settling.max_linear_velocity),
                            static_cast<double>(report.settling.max_angular_velocity),
                            static_cast<double>(report.settling.max_step_displacement));
            log.push_back(log_line(LogLevel::Info, header));
        }
        const auto family_text = [](const char *label, const JointBoxFamily &family, bool angular) {
            std::string text;
            if (angular) {
                text = format_text("%s %d/%d out of range (worst %s %.3f deg)", label, family.violating, family.judged,
                                   family.worst_joint.c_str(), family.worst_excess * 180.0 / 3.14159265358979323846);
            } else {
                text = format_text("%s %d/%d out of range (worst %s %.6f units)", label, family.violating,
                                   family.judged, family.worst_joint.c_str(), family.worst_excess);
            }
            return text;
        };
        const PhysicsFeasibilitySnapshot preroll_end = stepper.feasibility(PhysicsBoxPoint::PrerollEnd);
        if (preroll_end.recorded) {
            header = format_text(
                "start pose feasibility (zero tolerance, the boxes come from the asset), pre-roll end frame "
                "%lld: %s | %s",
                preroll_end.frame, family_text("translation", preroll_end.boxes.translation, false).c_str(),
                family_text("angular", preroll_end.boxes.angular, true).c_str());
            log.push_back(log_line(LogLevel::Info, header));
        }
        const PhysicsFeasibilitySnapshot start_frame = stepper.feasibility(PhysicsBoxPoint::StartFrame);
        if (start_frame.recorded) {
            header =
                format_text("start pose feasibility (zero tolerance), visible start frame %lld: %s | %s",
                            start_frame.frame, family_text("translation", start_frame.boxes.translation, false).c_str(),
                            family_text("angular", start_frame.boxes.angular, true).c_str());
            log.push_back(log_line(LogLevel::Info, header));
        }

        std::string non_finite;
        for (const auto &sample : samples) {
            for (const auto &body : sample.bodies) {
                if (!std::isfinite(body.position.x) || !std::isfinite(body.position.y) ||
                    !std::isfinite(body.position.z)) {
                    non_finite = "body position";
                }
            }
        }
        if (!non_finite.empty()) {
            return fail("physics produced non-finite " + non_finite + " values: the run diverged (NaN/inf)");
        }

        RestDiff rest_snapshot_diff;
        RestDiff rest_file_diff;
        std::vector<std::string> rest_file_labels;
        for (std::size_t i = 0; i < scene.models.size(); ++i) {
            const ModelInstance &model = scene.models[i];
            const RestOrigins current = snapshot_rest_origins(model);
            const RestDiff against_snapshot = diff_rest_origins(current, rest_before[i], i, model);
            rest_snapshot_diff.changed += against_snapshot.changed;
            rest_snapshot_diff.worst = std::max(rest_snapshot_diff.worst, against_snapshot.worst);
            for (const std::string &example : against_snapshot.examples) {
                if (rest_snapshot_diff.examples.size() < 6)
                    rest_snapshot_diff.examples.push_back(example);
            }
            if (i >= rest_source_paths.size() || rest_source_paths[i].empty())
                continue;
            ModelInstance reference;
            std::string error;
            if (!load_model_file(rest_source_paths[i], reference, error, nullptr)) {
                return fail("rest check: cannot re-read '" + rest_source_paths[i] +
                            "' to compare the rest data against the file: " + error);
            }
            const RestDiff against_file = diff_rest_origins(current, snapshot_rest_origins(reference), i, model);
            rest_file_diff.changed += against_file.changed;
            rest_file_diff.worst = std::max(rest_file_diff.worst, against_file.worst);
            rest_file_labels.push_back("instance " + std::to_string(i) + "=" + file_name_only(rest_source_paths[i]));
            for (const std::string &example : against_file.examples) {
                if (rest_file_diff.examples.size() < 6)
                    rest_file_diff.examples.push_back(example);
            }
        }
        std::string rest_files_text;
        for (std::size_t i = 0; i < rest_file_labels.size(); ++i) {
            if (i != 0)
                rest_files_text += ", ";
            rest_files_text += rest_file_labels[i];
        }
        if (rest_files_text.empty())
            rest_files_text = "synthetic (no file to re-read)";
        std::string rest_line;
        rest_line =
            format_text("rest data unchanged (Bone::origin / RigidBody::origin / Joint::origin are read-only): "
                        "instances=%zu changed_vs_snapshot=%lld max|d|=%.9g changed_vs_re_read_file=%lld max|d|=%.9g "
                        "files=[%s]%s",
                        scene.models.size(), rest_snapshot_diff.changed, rest_snapshot_diff.worst,
                        rest_file_diff.changed, rest_file_diff.worst, rest_files_text.c_str(),
                        corrupt_rest ? "; deliberately corrupted: this MUST fail" : "");
        std::string rest_text = rest_line;
        for (const std::string &example : rest_snapshot_diff.examples)
            rest_text += " | " + example;
        log.push_back((rest_snapshot_diff.changed == 0 && rest_file_diff.changed == 0)
                          ? log_line(LogLevel::Ok, rest_text)
                          : log_line(LogLevel::Fail, rest_text));

        std::vector<std::string> extreme_values;
        for (const auto &body : report.bodies) {
            for (const auto &item : body.extreme) {
                extreme_values.push_back("model " + std::to_string(body.model) + " '" + body.model_name +
                                         "' rigid body " + std::to_string(body.rigid_body_index) + " '" + body.name +
                                         "': " + item);
            }
        }
        const ImplicitGroundReport &ground = report.implicit_ground;
        if (ground.present) {
            header = format_text(
                "world composition: 1 implicit ground (in no PMX, in no scene, in no profile): static "
                "plane normal=(%g, %g, %g) offset=%g (Bullet's convention is normal.x = offset, so a "
                "normal of +Y with offset 0 is the y=0 plane), mass=0, friction=%g, restitution=%g, its "
                "own broadphase group/mask=%d/%d, %s",
                static_cast<double>(ground.normal.x), static_cast<double>(ground.normal.y),
                static_cast<double>(ground.normal.z), static_cast<double>(ground.offset),
                static_cast<double>(ground.friction), static_cast<double>(ground.restitution), ground.collision_group,
                ground.collision_mask,
                ground.filter_exempt ? "registered as not participating in the PMX group/mask filter (no mask can "
                                       "exclude it: it collides with every rigid body)"
                                     : "NOT registered as filter-exempt (a PMX group/mask can exclude it, and a body "
                                       "whose mask excludes it falls straight through)");
        } else {
            header = "world composition: 0 implicit ground (in no PMX, in no scene, in no profile): this world has "
                     "no ground body at all, so a rigid body that leaves its joint box keeps falling through y=0";
        }
        log.push_back(log_line(ground.present ? LogLevel::Info : LogLevel::Warn, header));
        log.push_back(log_line(
            LogLevel::Info,
            "instances=" + std::to_string(scene.models.size()) + " bodies=" + std::to_string(report.bodies.size()) +
                " joints=" + std::to_string(report.joints.size()) + " frames=" + std::to_string(run.frames) +
                " substeps=" + std::to_string(run.substeps) + " steps=" + std::to_string(run.steps)));
        if (!extreme_values.empty()) {
            log.push_back(log_line(LogLevel::Info, "legal-but-extreme rigid body values (passed through unchanged): " +
                                                       std::to_string(extreme_values.size()) + " item(s)"));
            constexpr std::size_t kMaxPrintedExtreme = 40;
            for (std::size_t i = 0; i < extreme_values.size() && i < kMaxPrintedExtreme; ++i) {
                log.push_back(log_line(LogLevel::Info, "  extreme: " + extreme_values[i]));
            }
            if (extreme_values.size() > kMaxPrintedExtreme) {
                log.push_back(log_line(LogLevel::Info, "  extreme: ... " +
                                                           std::to_string(extreme_values.size() - kMaxPrintedExtreme) +
                                                           " more (all of them are in --output JSON)"));
            }
        }
        for (const auto &warning : report.warnings)
            log.push_back(warning);
        header = format_text(
            "contacts (at the end of the run): same_model_manifolds=%d cross_model_manifolds=%d "
            "cross_model_points=%d | peak over the run: cross_model_manifolds=%d cross_model_points=%d, "
            "frames with cross-model contacts=%lld",
            contacts.manifolds_same_model, contacts.manifolds_cross_model, contacts.contact_points_cross_model,
            contacts_peak.manifolds_cross_model, contacts_peak.contact_points_cross_model, frames_with_cross_contacts);
        log.push_back(log_line(LogLevel::Info, header));

        if (!samples.empty()) {
            const FrameSample &first = samples.front();
            const FrameSample &last = samples.back();
            for (std::size_t i = 0; i < report.bodies.size(); ++i) {
                const PhysicsBodyReport &body = report.bodies[i];
                const Vec3 final_position = i < last.bodies.size() ? last.bodies[i].position : body.initial_position;
                const double speed =
                    i < last.bodies.size()
                        ? std::sqrt(
                              static_cast<double>(last.bodies[i].linear_velocity.x) * last.bodies[i].linear_velocity.x +
                              static_cast<double>(last.bodies[i].linear_velocity.y) * last.bodies[i].linear_velocity.y +
                              static_cast<double>(last.bodies[i].linear_velocity.z) * last.bodies[i].linear_velocity.z)
                        : 0.0;
                header = format_text(
                    "body model=%zu '%s' #%d '%s' mode=%s p0=(%.6f, %.6f, %.6f) p1=(%.6f, %.6f, %.6f) |v1|=%.6f",
                    body.model, body.model_name.c_str(), body.rigid_body_index, body.name.c_str(), body.mode.c_str(),
                    static_cast<double>(body.initial_position.x), static_cast<double>(body.initial_position.y),
                    static_cast<double>(body.initial_position.z), static_cast<double>(final_position.x),
                    static_cast<double>(final_position.y), static_cast<double>(final_position.z), speed);
                log.push_back(log_line(LogLevel::Info, header));
                (void)first;
            }
        }

        if (!ground_truth_path.empty()) {
            if (ground_truth_worlds.empty()) {
                return fail("internal error: --ground-truth was requested but no world matrices were captured");
            }
            const std::vector<Bone> &truth_bones = scene.models[0].skeleton().bones;
            std::string text;
            text.reserve(ground_truth_worlds.size() * truth_bones.size() * 160);
            for (std::size_t at = 0; at < ground_truth_worlds.size(); ++at) {
                const long long frame = static_cast<long long>(start) + static_cast<long long>(at);
                for (std::size_t i = 0; i < truth_bones.size() && i < ground_truth_worlds[at].size(); ++i) {
                    text += "{\"frame\":";
                    text += jint(frame);
                    text += ",\"bone\":";
                    text += jstr(truth_bones[i].name);
                    text += ",\"idx\":";
                    text += jint(static_cast<long long>(i));
                    text += ",\"m\":";
                    text += jmatrix(ground_truth_worlds[at][i]);
                    text += "}\n";
                }
            }
            std::error_code code;
            const std::filesystem::path path(ground_truth_path);
            if (!path.parent_path().empty())
                std::filesystem::create_directories(path.parent_path(), code);
            std::ofstream file(path, std::ios::binary | std::ios::trunc);
            if (!file)
                return fail("cannot write --ground-truth " + ground_truth_path);
            file << text;
            file.close();
            if (!file)
                return fail("failed while writing --ground-truth " + ground_truth_path);
            log.push_back(log_line(
                LogLevel::Info, "wrote the ground truth to " + ground_truth_path + " (" + std::to_string(text.size()) +
                                    " bytes; the layout bake --ground-truth / dump_bones --format json write, "
                                    "instance 0 only, frames " +
                                    std::to_string(start) + ".." +
                                    std::to_string(static_cast<long long>(start) + frames - 1) + ")"));
        }

        if (const std::string *output = param(params, "output")) {
            std::string json = "{";
            json += "\"operator\":\"physics_probe\"";
            json += ",\"schema\":" + jstr(kProbeOutputSchema);
            json += ",\"version\":" + jint(kProbeOutputVersion);
            json += ",\"profile\":{\"name\":" + jstr(profile.name) + ",\"schema\":" + jstr(profile.schema) +
                    ",\"version\":" + jstr(profile.version) + ",\"origin\":" + jstr(profile.origin_name()) +
                    ",\"named_file\":" + jbool(profile.is_named_file()) +
                    ",\"frame_rate\":" + jnum(profile.frame_rate) + ",\"substeps_default\":" + jint(profile.substeps);
            JsonList allowed;
            for (int value : profile.allowed_substeps)
                allowed.add(jint(value));
            json += ",\"substeps_allowed\":" + allowed.str();
            json += ",\"gravity\":" + jvec3(profile.gravity) +
                    ",\"preroll\":{\"blend_steps\":" + jint(profile.preroll.blend_steps) +
                    ",\"hold_steps\":" + jint(profile.preroll.hold_steps) + "}" +
                    ",\"preroll_source\":" + jstr(preroll_source);
            json += "}";
            const std::string dt_text = "1/(" + jnum(inputs.frame_rate) + "*" + std::to_string(inputs.substeps) + ")";
            json += ",\"run\":{\"start_frame\":" + jint(start) + ",\"frames\":" + jint(frames) +
                    ",\"substeps\":" + jint(inputs.substeps) + ",\"steps\":" + jint(run.steps) +
                    ",\"preroll_steps\":" + jint(report.settling.steps) +
                    ",\"stepper_steps\":" + jint(stepper.steps()) +
                    ",\"continue_substeps\":" + jint(continue_substeps) +
                    ",\"continue_world_frame\":" + jint(continue_readings.world_frame) +
                    ",\"continue_steps_delta\":" + jint(continue_delta) +
                    ",\"step_seconds\":" + jnum(run.step_seconds) + ",\"dt_text\":" + jstr(dt_text) + "}";
            const PhysicsReportBuilds builds = stepper.report_builds();
            json += ",\"report_builds\":{\"bodies\":" + jint(builds.bodies) + ",\"joints\":" + jint(builds.joints) +
                    ",\"bones\":" + jint(builds.bones) + "}";
            json += ",\"rigid_body_count\":" + jint(static_cast<long long>(physics_body_count(scene)));
            const PhysicsWorldReadings boxes = stepper.readings();
            json += ",\"box_builds\":{\"snapshots\":" + jint(boxes.box_snapshots) +
                    ",\"joint_geometry\":" + jint(boxes.joint_geometry_builds) +
                    ",\"joint_geometry_reuses\":" + jint(boxes.joint_geometry_reuses) + "}";
            json +=
                ",\"solver\":{\"iterations\":" + jint(profile.solver.iterations) +
                ",\"split_impulse\":" + jbool(profile.solver.split_impulse) +
                ",\"split_impulse_penetration_threshold\":" + jnum(profile.solver.split_impulse_penetration_threshold) +
                ",\"erp\":" + jnum(profile.erp) + ",\"erp2\":" + jnum(profile.erp2) +
                ",\"sleeping\":{\"linear_threshold\":" + jnum(profile.sleeping.linear_threshold) +
                ",\"angular_threshold_deg\":" + jnum(profile.sleeping.angular_threshold_deg) +
                ",\"disable_deactivation\":" + jbool(profile.sleeping.disable_deactivation) +
                "},\"additional_damping\":{\"enabled\":" + jbool(profile.additional_damping.enabled) +
                ",\"factor\":" + jnum(profile.additional_damping.factor) +
                ",\"linear_threshold_sqr\":" + jnum(profile.additional_damping.linear_threshold_sqr) +
                ",\"angular_threshold_sqr\":" + jnum(profile.additional_damping.angular_threshold_sqr) +
                "},\"joints\":{\""
                "disable_collisions_between_linked_bodies\":" +
                jbool(profile.joints.disable_collisions_between_linked_bodies) + "}}";

            JsonList instance_list;
            for (std::size_t i = 0; i < instances.size(); ++i) {
                const InstanceTransform transform =
                    i < scene.models.size() ? scene.models[i].transform : InstanceTransform{};
                instance_list.add(
                    "{\"index\":" + jint(static_cast<long long>(i)) + ",\"name\":" + jstr(instances[i].name) +
                    ",\"source\":" + jstr(instances[i].source) +
                    ",\"rigid_body_count\":" + jint(static_cast<long long>(instances[i].rigid_body_count)) +
                    ",\"joint_count\":" + jint(static_cast<long long>(instances[i].joint_count)) +
                    ",\"transform\":{\"translation\":" + jvec3(transform.translation) +
                    ",\"rotation\":" + jvec4(transform.rotation) + "}}");
            }
            json += ",\"instances\":" + instance_list.str();
            json += ",\"implicit_ground\":{\"present\":" + jbool(ground.present) +
                    ",\"normal\":" + jvec3(ground.normal) + ",\"offset\":" + jnum(ground.offset) +
                    ",\"friction\":" + jnum(ground.friction) + ",\"restitution\":" + jnum(ground.restitution) +
                    ",\"filter_exempt\":" + jbool(ground.filter_exempt) +
                    ",\"collision_group\":" + jint(ground.collision_group) +
                    ",\"collision_mask\":" + jint(ground.collision_mask) + "}";
            json += ",\"rest\":{\"snapshot_changed\":" + jint(rest_snapshot_diff.changed) +
                    ",\"snapshot_max_abs_diff\":" + jnum(rest_snapshot_diff.worst) +
                    ",\"file_changed\":" + jint(rest_file_diff.changed) +
                    ",\"file_max_abs_diff\":" + jnum(rest_file_diff.worst) +
                    ",\"files\":" + jstr_list(rest_file_labels) + ",\"corrupt_rest\":" + jbool(corrupt_rest) +
                    ",\"snapshot_examples\":" + jstr_list(rest_snapshot_diff.examples) +
                    ",\"file_examples\":" + jstr_list(rest_file_diff.examples) + "}";

            JsonList body_list;
            for (const auto &body : report.bodies) {
                JsonList extreme;
                for (const auto &item : body.extreme)
                    extreme.add(jstr(item));
                body_list.add("{\"model\":" + jint(static_cast<long long>(body.model)) +
                              ",\"model_name\":" + jstr(body.model_name) + ",\"index\":" + jint(body.rigid_body_index) +
                              ",\"name\":" + jstr(body.name) + ",\"mode\":" + jstr(body.mode) + ",\"mode_byte\":" +
                              jint(body.mode_byte) + ",\"shape\":" + jstr(body.shape) + ",\"bone\":" + jint(body.bone) +
                              ",\"mass\":" + jnum(body.mass) + ",\"collision_group\":" + jint(body.collision_group) +
                              ",\"collision_mask\":" + jint(static_cast<long long>(body.collision_mask)) +
                              ",\"linear_damping_file\":" + jnum(body.linear_damping_file) +
                              ",\"linear_damping_effective\":" + jnum(body.linear_damping_effective) +
                              ",\"angular_damping_file\":" + jnum(body.angular_damping_file) +
                              ",\"angular_damping_effective\":" + jnum(body.angular_damping_effective) +
                              ",\"friction_file\":" + jnum(body.friction_file) + ",\"friction_effective\":" +
                              jnum(body.friction_effective) + ",\"restitution_file\":" + jnum(body.restitution_file) +
                              ",\"restitution_effective\":" + jnum(body.restitution_effective) +
                              ",\"damping_clamped\":" + jbool(body.damping_clamped) + ",\"initial_position\":" +
                              jvec3(body.initial_position) + ",\"initial_rotation\":" + jvec4(body.initial_rotation) +
                              ",\"initial_linear_velocity\":" + jvec3(body.initial_linear_velocity) +
                              ",\"initial_angular_velocity\":" + jvec3(body.initial_angular_velocity) +
                              ",\"extreme\":" + extreme.str() + "}");
            }
            json += ",\"rigid_bodies\":" + body_list.str();

            JsonList joint_list;
            for (const auto &joint : report.joints) {
                joint_list.add("{\"model\":" + jint(static_cast<long long>(joint.model)) +
                               ",\"index\":" + jint(joint.joint_index) + ",\"name\":" + jstr(joint.name) +
                               ",\"type_byte\":" + jint(joint.type_byte) + ",\"type\":" + jstr(joint.type) +
                               ",\"mapping\":" + jstr(joint.mapping) + ",\"approximate\":" + jbool(joint.approximate) +
                               ",\"note\":" + jstr(joint.note) + "}");
            }
            json += ",\"joints\":" + joint_list.str();
            json += ",\"extreme_values\":" + jstr_list(extreme_values);
            json += ",\"warnings\":" + jstr_list(report.warnings);
            json += ",\"contacts\":{\"same_model_manifolds\":" + jint(contacts.manifolds_same_model) +
                    ",\"cross_model_manifolds\":" + jint(contacts.manifolds_cross_model) +
                    ",\"cross_model_points\":" + jint(contacts.contact_points_cross_model) +
                    ",\"peak_cross_model_manifolds\":" + jint(contacts_peak.manifolds_cross_model) +
                    ",\"peak_cross_model_points\":" + jint(contacts_peak.contact_points_cross_model) +
                    ",\"frames_with_cross_model_contacts\":" + jint(frames_with_cross_contacts) + "}";

            JsonList frame_list;
            for (const auto &sample : samples) {
                JsonList bodies;
                for (const auto &body : sample.bodies) {
                    bodies.add("[" + jnum(body.position.x) + "," + jnum(body.position.y) + "," + jnum(body.position.z) +
                               "," + jnum(body.rotation.x) + "," + jnum(body.rotation.y) + "," + jnum(body.rotation.z) +
                               "," + jnum(body.rotation.w) + "," + jnum(body.linear_velocity.x) + "," +
                               jnum(body.linear_velocity.y) + "," + jnum(body.linear_velocity.z) + "," +
                               jnum(body.angular_velocity.x) + "," + jnum(body.angular_velocity.y) + "," +
                               jnum(body.angular_velocity.z) + "," + jbool(body.body_active) + "]");
                }
                JsonList bones;
                for (const auto &bone : sample.bones) {
                    bones.add("[" + jnum(bone.position.x) + "," + jnum(bone.position.y) + "," + jnum(bone.position.z) +
                              "," + jnum(bone.rotation.x) + "," + jnum(bone.rotation.y) + "," + jnum(bone.rotation.z) +
                              "," + jnum(bone.rotation.w) + "," + jbool(bone.physics_driven) + "]");
                }
                JsonList finite;
                (void)finite;
                frame_list.add("{\"frame\":" + jint(sample.frame) +
                               ",\"bones_touched\":" + jint(sample.readings.bones_touched) +
                               ",\"models_skipped\":" + jint(sample.readings.models_skipped) +
                               ",\"preroll_bone_reads\":" + jint(sample.readings.preroll_bone_reads) +
                               ",\"box_snapshots\":" + jint(sample.readings.box_snapshots) +
                               ",\"bodies\":" + bodies.str() + ",\"bones\":" + bones.str() + "}");
            }
            json += ",\"frames\":" + frame_list.str();
            json += "}";

            std::error_code code;
            const std::filesystem::path path(*output);
            if (!path.parent_path().empty()) {
                std::filesystem::create_directories(path.parent_path(), code);
            }
            std::ofstream file(path, std::ios::binary | std::ios::trunc);
            if (!file)
                return fail("cannot write --output " + *output);
            file << json;
            file.close();
            if (!file)
                return fail("failed while writing --output " + *output);
            log.push_back(
                log_line(LogLevel::Info, "wrote " + *output + " (" + std::to_string(json.size()) + " bytes)"));
        }

        const PhysicsReportBuilds final_builds = stepper.report_builds();
        log.push_back(log_line(
            LogLevel::Info,
            "report builds: bodies=" + std::to_string(final_builds.bodies) +
                " joints=" + std::to_string(final_builds.joints) + " bones=" + std::to_string(final_builds.bones) +
                " | rigid bodies (counted from the assets, no report built for it)=" +
                std::to_string(physics_body_count(scene)) +
                " | every one of the three families is built when somebody asks for the report, never with the"
                " world, so this line says which of them this run asked for"));
        const PhysicsWorldReadings box_builds = stepper.readings();
        log.push_back(log_line(
            LogLevel::Info,
            "box snapshots: built=" + std::to_string(box_builds.box_snapshots) +
                " | joint geometry: built=" + std::to_string(box_builds.joint_geometry_builds) +
                " reused=" + std::to_string(box_builds.joint_geometry_reuses) +
                " (a snapshot is built when the named reading or a bake asks for it, and the joint geometry it is "
                "made of belongs to the scene's assets, so every later snapshot of the same assets reuses it)"));
        const bool rest_ok = rest_snapshot_diff.changed == 0 && rest_file_diff.changed == 0;
        const std::string summary_text =
            "physics_probe: profile=" + profile.name + " frames=" + std::to_string(run.frames) +
            " substeps=" + std::to_string(run.substeps) + " steps=" + std::to_string(run.steps) +
            " bodies=" + std::to_string(report.bodies.size()) + " joints=" + std::to_string(report.joints.size()) +
            " warnings=" + std::to_string(report.warnings.size()) +
            " rest_changed=" + std::to_string(rest_snapshot_diff.changed + rest_file_diff.changed);
        log.push_back(rest_ok ? log_line(LogLevel::Ok, summary_text)
                              : log_line(LogLevel::Fail, summary_text + " -- at least one check FAILED (see the "
                                                                        "[FAIL] lines above)"));
        return {rest_ok, log};
    };
    return op;
}

}
