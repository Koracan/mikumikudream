// **给了 --profile 才有物理**；不给时求值器走 NullPhysicsStepper（并发出一条说明后果的警告），
// MMD/PMX 的蒙皮矩阵是 `骨骼世界矩阵 × bind 姿态的逆`，参考实现逐字可查：
//                                                              * nodes[i]->GetInverseInitTransform();
//   saba/src/Saba/Model/MMD/MMDNode.cpp:111   m_inverseInit = glm::inverse(m_global);   // 静置姿态
#include "eval/skeleton_evaluator.h"
#include "export/abc_file.h"
#include "io/json_writer.h"
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "operators/registry.h"
#include "physics/physics_inputs.h"
#include "physics/physics_profile.h"
#include "physics/physics_stepper_factory.h"
#include "report/manifest.h"
#include "report/digest.h"

#include <btBulletDynamicsCommon.h>   // BT_BULLET_VERSION：manifest 的 bullet 段来自真正链接进来的 Bullet

#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <memory>
#include <string>
#include <vector>

static_assert(BT_BULLET_VERSION == 276, "MikuMikuDream only supports the vendored Bullet 2.76");

#ifndef MMDM_VERSION
#define MMDM_VERSION "0.0.0-unknown"
#endif
#ifndef MMDM_BUILD_KIND
#define MMDM_BUILD_KIND ""
#endif

namespace mmdm {
namespace {

constexpr const char* kExpectedSchema = "mmdm-abc-export-expected/1";

// 写出器要一次性拿到全部采样（12 字节/顶点）：超过下面第一档就提醒，超过第二档就明确失败
constexpr long long kSampleWarnVertices = 32000000;    // ~384 MB
constexpr long long kSampleLimitVertices = 250000000;  // ~3.0 GB

constexpr const char* kNoPhysicsName = "none";

std::string build_kind_text() {
    const std::string kind = MMDM_BUILD_KIND;
    return kind.empty() ? std::string("unknown") : kind;
}

bool parse_int(const std::string& text, long long& out) {
    if (text.empty()) return false;
    char* end = nullptr;
    const long long value = std::strtoll(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0') return false;
    out = value;
    return true;
}

const std::string* param(const Params& params, const char* name) {
    const auto it = params.find(name);
    if (it == params.end() || it->second.empty()) return nullptr;
    return &it->second;
}

std::string param_or(const Params& params, const char* name, const char* fallback) {
    const std::string* value = param(params, name);
    return value != nullptr ? *value : std::string(fallback);
}

// 取前导十进制数字（"1.0.0" -> 1）。取不到时返回 0 并让调用方失败 —— 不许伪造一个版本号。
long long leading_integer(const std::string& text) {
    std::size_t i = 0;
    while (i < text.size() && (text[i] == ' ' || text[i] == 'v' || text[i] == 'V')) i++;
    std::size_t j = i;
    while (j < text.size() && text[j] >= '0' && text[j] <= '9') j++;
    if (j == i) return 0;
    long long value = 0;
    for (std::size_t k = i; k < j; k++) value = value * 10 + (text[k] - '0');
    return value;
}

bool write_expected_json(const std::string& path, const AbcMeshSpec& spec, const ModelInstance& model,
                         const std::vector<AbcMeshSample>& samples, long long start_frame,
                         const std::string& source_motion, bool with_asset_normals, const std::string& winding_note,
                         std::string& error) {
    std::ofstream out(path, std::ios::binary);
    if (!out) {
        error = "cannot open --expected-file for writing: " + path;
        return false;
    }
    char buffer[160];
    std::snprintf(buffer, sizeof(buffer), "%.9g", spec.fps);
    out << "{\n";
    out << "  \"schema\": " << json::quote(kExpectedSchema) << ",\n";
    out << "  \"object_name\": " << json::quote(spec.object_name) << ",\n";
    out << "  \"source_model\": " << json::quote(model.source_path) << ",\n";
    if (!source_motion.empty()) out << "  \"source_motion\": " << json::quote(source_motion) << ",\n";
    out << "  \"fps\": " << buffer << ",\n";
    out << "  \"frame_count\": " << spec.frame_count << ",\n";
    out << "  \"start_frame\": " << start_frame << ",\n";
    out << "  \"vertex_count\": " << samples[0].vertices.size() << ",\n";
    out << "  \"face_vertex_counts\": [";
    for (std::size_t i = 0; i < spec.face_vertex_counts.size(); ++i)
        out << (i ? ", " : "") << spec.face_vertex_counts[i];
    out << "],\n";
    out << "  \"face_indices\": [";
    for (std::size_t i = 0; i < spec.face_indices.size(); ++i) out << (i ? ", " : "") << spec.face_indices[i];
    out << "],\n";
    const std::vector<int> abc_faces = abc_face_indices_from_internal(spec);
    out << "  \"abc_face_indices\": [";
    for (std::size_t i = 0; i < abc_faces.size(); ++i) out << (i ? ", " : "") << abc_faces[i];
    out << "],\n";

    // （没有动作、也没有物理）时才拿它当绕向真值；动画/物理的帧只比位置（Blender 里的网格逐帧变形，
    // 但资产法线不跟着变，拿它算出来的比例没有意义）。
    out << "  \"winding_check\": " << json::quote(with_asset_normals ? "asset_normals" : "none") << ",\n";
    out << "  \"winding_check_note\": " << json::quote(winding_note) << ",\n";
    if (with_asset_normals) {
        out << "  \"blender_normals\": [";
        for (std::size_t v = 0; v < model.vertices.size(); ++v) {
            const Vec3& n = model.vertices[v].normal;
            std::snprintf(buffer, sizeof(buffer), "[%.9g, %.9g, %.9g]", static_cast<double>(n.x),
                          static_cast<double>(n.z), static_cast<double>(n.y));
            out << (v ? ", " : "") << buffer;
        }
        out << "],\n";
    }

    out << "  \"abc_vertices_frame0\": [";
    for (std::size_t v = 0; v < samples[0].vertices.size(); ++v) {
        const std::array<float, 3>& p = samples[0].vertices[v];
        std::snprintf(buffer, sizeof(buffer), "[%.9g, %.9g, %.9g]", static_cast<double>(p[0]),
                      static_cast<double>(p[1]), static_cast<double>(-p[2]));
        out << (v ? ", " : "") << buffer;
    }
    out << "],\n";

    out << "  \"frames\": [";
    for (int f = 0; f < spec.frame_count; ++f) {
        out << (f ? ",\n" : "\n");
        out << "    {\"frame\": " << (start_frame + f) << ", \"blender_vertices\": [";
        const std::vector<std::array<float, 3>>& verts = samples[static_cast<std::size_t>(f)].vertices;
        for (std::size_t v = 0; v < verts.size(); ++v) {
            std::snprintf(buffer, sizeof(buffer), "[%.9g, %.9g, %.9g]", static_cast<double>(verts[v][0]),
                          static_cast<double>(verts[v][2]), static_cast<double>(verts[v][1]));
            out << (v ? ", " : "") << buffer;
        }
        out << "]}";
    }
    out << "\n  ]\n}\n";
    out.flush();
    if (!out) {
        error = "failed while writing --expected-file: " + path;
        return false;
    }
    return true;
}

std::string default_manifest_path(const std::string& output) {
    std::filesystem::path path(output);
    std::string stem = path.stem().string();
    if (stem.empty()) stem = "out";
    path.replace_filename(stem + ".manifest.json");
    return path.string();
}

std::string file_stem(const std::string& path) {
    const std::string stem = std::filesystem::path(path).stem().string();
    return stem.empty() ? std::string("mesh") : stem;
}

}  // namespace

Operator make_export_abc_operator() {
    Operator op;
    op.name = "export_abc";
    op.summary = "evaluate a model and write the deformed mesh frame by frame as Alembic (.abc), plus a manifest";
    op.params = {
        {"model", true, true, "PMX model to read (the only model exported)", "", ParamType::Text},
        {"output", true, true, "path of the .abc file to write (Ogawa, one sample per 1/30 s, no camera and no transform)", "", ParamType::Text},
        {"motion", false, true, "VMD motion to read (optional; without it every frame is the rest pose)", "", ParamType::Text},
        {"profile", false, true,
         "physics profile name or .json path (default: none, the world is not advanced). It has to be a profile file: the manifest records that file's name, version and sha256", "", ParamType::Text},
        {"substeps", false, true,
         "substeps per frame (default: the profile's own default, and it must be one the profile allows). Without --profile the value is recorded but changes nothing", "", ParamType::Integer},
        {"start", false, true, "first frame to export (default 0)", "", ParamType::Integer},
        {"end", false, true, "last frame to export (default: the motion's last key, else 0)", "", ParamType::Integer},
        {"manifest", false, true,
         "path of the manifest.json to write (default: next to --output, named after it)", "", ParamType::Text},
        {"expected-file", false, true,
         "also write the expected per-frame vertices as JSON, for comparing with Blender", "", ParamType::Text},
        {"object-name", false, true,
         "name of the object inside the .abc file (default: the model file's name without extension; this is what Blender shows after importing)", "", ParamType::Text},
    };
    op.execute = [](const Params& params) -> OperatorResult {
        std::vector<std::string> log;
        const auto fail = [&log](const std::string& message) {
            log.push_back(log_line(LogLevel::Fail, message));
            std::cerr << log.back() << std::endl;
            return OperatorResult{false, log};
        };
        const auto warn = [&log](const std::string& message) { log.push_back(log_line(LogLevel::Warn, message)); };
        const auto info = [&log](const std::string& message) { log.push_back(log_line(LogLevel::Info, message)); };

        const std::string model_path = param_or(params, "model", "");
        if (model_path.empty()) return fail("export_abc requires --model <pmx>");
        const std::string output_path = param_or(params, "output", "");
        if (output_path.empty()) return fail("export_abc requires --output <abc>");


        ModelInstance model;
        std::string error;
        LoadStats load_stats;
        if (!load_model_file(model_path, model, error, &load_stats)) {
            return fail("cannot read model '" + model_path + "': " + error);
        }
        if (model.vertices.empty()) return fail("model '" + model_path + "' has no vertices: nothing to export");
        if (model.indices.empty() || model.indices.size() % 3 != 0) {
            return fail("model '" + model_path + "' has " + std::to_string(model.indices.size()) +
                        " vertex indices, which is not a positive multiple of 3: cannot build triangle topology");
        }
        const std::size_t vertex_count = model.vertices.size();
        for (std::uint32_t index : model.indices) {
            if (index >= vertex_count) {
                return fail("model '" + model_path + "' has a face index " + std::to_string(index) +
                            " >= vertex count " + std::to_string(vertex_count) + ": refusing to write a broken mesh");
            }
        }

        std::string motion_path;
        Motion camera_motion;
        bool has_motion = false;
        if (const std::string* value = param(params, "motion")) {
            motion_path = *value;
            MotionLoadStats motion_stats;
            if (!load_motion_file(motion_path, model, camera_motion, error, &motion_stats)) {
                return fail("cannot read motion '" + motion_path + "': " + error);
            }
            has_motion = true;
            std::size_t ik_keys = 0;
            for (const IkTrack& track : model.motion.ik_tracks) ik_keys += track.keyframes.size();
            char buffer[400];
            std::snprintf(buffer, sizeof(buffer),
                          "motion '%s': %zu bone keyframes, %zu morph keyframes, %zu ik keys, max frame %lld "
                          "(camera keyframes %zu: not exported, the ABC has no camera)",
                          motion_path.c_str(), model.motion.bone_keyframe_count(), model.motion.morph_keyframe_count(),
                          ik_keys, static_cast<long long>(model.motion.max_frame), camera_motion.camera_keyframes.size());
            info(buffer);
            for (const SceneWarning& warning : model.warnings) {
                warn(warning.code + ": " + warning.message);
            }
        }

        long long start = 0;
        long long end = has_motion ? static_cast<long long>(model.motion.max_frame) : 0;
        if (const std::string* value = param(params, "start")) {
            if (!parse_int(*value, start)) return fail("--start must be an integer, got '" + *value + "'");
        }
        if (const std::string* value = param(params, "end")) {
            if (!parse_int(*value, end)) return fail("--end must be an integer, got '" + *value + "'");
        }
        if (start < 0 || end < 0) return fail("--start/--end must not be negative");
        if (end < start) {
            return fail("--end (" + std::to_string(end) + ") is before --start (" + std::to_string(start) + ")");
        }
        const long long frame_count = end - start + 1;
        const long long sample_vertices = frame_count * static_cast<long long>(vertex_count);
        if (sample_vertices > kSampleLimitVertices) {
            return fail("this range needs " + std::to_string(frame_count) + " frames x " + std::to_string(vertex_count) +
                        " vertices = " + std::to_string(sample_vertices) + " vertex samples (~" +
                        std::to_string(sample_vertices * 12 / (1024 * 1024 * 1024)) +
                        " GB of positions); the writer needs them all in memory -- narrow --start/--end");
        }
        if (sample_vertices > kSampleWarnVertices) {
            warn("this range holds " + std::to_string(sample_vertices) + " vertex samples (~" +
                 std::to_string(sample_vertices * 12 / (1024 * 1024)) + " MB of positions) in memory");
        }

        std::unique_ptr<PhysicsStepper> stepper;
        PhysicsProfile profile;
        std::string profile_request;
        int substeps = 1;
        if (const std::string* value = param(params, "profile")) {
            profile_request = *value;
            PhysicsProfileLoad loaded = resolve_physics_profile(profile_request);
            for (const std::string& line : loaded.log) log.push_back(line);
            if (!loaded.ok()) {
                for (const std::string& message : loaded.errors) {
                    log.push_back(log_line(LogLevel::Fail, message));
                    std::cerr << log.back() << std::endl;
                }
                return {false, log};
            }
            profile = loaded.profile;
            if (!profile.is_named_file()) {
                return fail("physics profile '" + profile_request +
                            "' resolved to the BUILT-IN default, which has no file to hash; the manifest must record "
                            "profile_name + profile_version + profile_sha256 of a real profile FILE (plan section 6.1 "
                            "requirement 3). Pass --profile <path/to/profile.json>, or put the profile where the "
                            "lookup finds it (MMDM_PROFILES_DIR or <exe dir>/../profiles)");
            }
            substeps = profile.substeps;
            if (const std::string* substeps_param = param(params, "substeps")) {
                long long parsed = 0;
                if (!parse_int(*substeps_param, parsed) || parsed < 1) {
                    return fail("--substeps must be a positive integer, got '" + *substeps_param + "'");
                }
                substeps = static_cast<int>(parsed);
                if (!profile.allows_substeps(substeps)) {
                    return fail("--substeps " + std::to_string(substeps) + " is not allowed by the profile '" +
                                profile.name + "' (allowed " + profile.allowed_substeps_text() +
                                "): the substep count is the physical discretisation, so a value outside the profile "
                                "would make the result incomparable with anything recorded");
                }
            }
            stepper = make_bullet_physics_stepper(profile);
        } else {
            substeps = 1;
            if (const std::string* substeps_param = param(params, "substeps")) {
                long long parsed = 0;
                if (!parse_int(*substeps_param, parsed) || parsed < 1) {
                    return fail("--substeps must be a positive integer, got '" + *substeps_param + "'");
                }
                substeps = static_cast<int>(parsed);
                warn("--substeps " + std::to_string(substeps) +
                     " is recorded but has NO effect: there is no --profile, so the physical world is not advanced");
            }
            warn("no --profile: physics is NOT advanced (NullPhysicsStepper). Physics driven bones stay at their "
                 "animated pose and deform-after-physics bones get no physical second deformation; pass "
                 "--profile stable to step the real world");
        }

        AbcMeshSpec spec;
        spec.object_name = param_or(params, "object-name", "");
        if (spec.object_name.empty()) spec.object_name = file_stem(model_path);
        spec.frame_count = static_cast<int>(frame_count);
        spec.fps = static_cast<double>(kTimelineFPS);
        spec.face_vertex_counts.assign(model.indices.size() / 3, 3);
        spec.face_indices.reserve(model.indices.size());
        for (std::uint32_t index : model.indices) spec.face_indices.push_back(static_cast<int>(index));

        Scene scene;
        scene.models.push_back(model);
        scene.timeline.start = static_cast<FrameIndex>(start);
        scene.timeline.end = static_cast<FrameIndex>(end);
        scene.timeline.fps = kTimelineFPS;

        const std::string profile_label = profile_request.empty() ? std::string(kNoPhysicsName) : profile.name;
        const ResolvedPhysicsInputs inputs = stepper != nullptr ? resolve_physics_inputs(profile, substeps)
                                                                : resolve_physics_inputs_without_physics(substeps);
        SkeletonEvaluator evaluator(stepper.get(), inputs.substeps, profile_label, inputs.step_seconds);

        char summary[640];
        std::snprintf(summary, sizeof(summary),
                      "export_abc: %zu verts / %zu faces / frames %lld..%lld (%lld samples @%dfps) object=%s",
                      vertex_count, spec.face_vertex_counts.size(), start, end, frame_count, kTimelineFPS,
                      spec.object_name.c_str());
        info(summary);
        std::snprintf(summary, sizeof(summary), "physics: profile=%s substeps N=%d dt=1/(%g*%d)=%.10g stepper=%s",
                      profile_label.c_str(), inputs.substeps, inputs.frame_rate, inputs.substeps,
                      inputs.step_seconds, stepper ? "bullet-2.76" : "none (not advanced)");
        info(summary);
        info("skinning: SkeletonEvaluator::skin() = bone world matrix x inverse(bind pose) [MMD/saba formula]");
        info("conventions: internal MMD left-handed (x, y, z) -> ABC (x, y, -z); Blender shows (x, z, y); face indices "
             "are passed through unchanged (no extra reversal); ABC sample i is at time i/30 s and belongs to timeline "
             "frame start + i (the ABC itself has no fps field: manifest.json carries the 30fps)");

        std::vector<AbcMeshSample> samples;
        samples.reserve(static_cast<std::size_t>(frame_count));
        for (long long frame = start; frame <= end; frame++) {
            evaluator.evaluate(scene, static_cast<FrameIndex>(frame));
            evaluator.skin(scene, 0);   // 唯一的蒙皮实现：world × inverse(bind)，见文件头与 src/eval
            const std::vector<Vec3>& positions = evaluator.results().front().skinned_positions;
            if (positions.size() != vertex_count) {
                return fail("internal error: skinning produced " + std::to_string(positions.size()) +
                            " positions for " + std::to_string(vertex_count) + " vertices at frame " +
                            std::to_string(frame));
            }
            AbcMeshSample sample;
            sample.vertices.reserve(vertex_count);
            for (const Vec3& p : positions) sample.vertices.push_back({p.x, p.y, p.z});
            samples.push_back(std::move(sample));
        }

        if (!write_poly_mesh_abc(output_path, spec, samples, error)) {
            return fail(error);
        }

        const bool rest_pose = !has_motion && !stepper;
        std::string expected_path;
        if (const std::string* value = param(params, "expected-file")) {
            expected_path = *value;
            const std::string winding_note =
                rest_pose
                    ? std::string("rest-pose export (no motion, no physics): the PMX per-vertex normals ARE this "
                                  "export's normals, so they are valid ground truth for the per-face winding check")
                    : std::string("animated/physical export: the PMX per-vertex normals describe the REST pose, not "
                                  "these frames, so the winding check is SKIPPED here (it is done on the static "
                                  "single-sample rest-pose export); only positions are compared frame by frame");
            if (!write_expected_json(expected_path, spec, model, samples, start, motion_path, rest_pose, winding_note,
                                     error)) {
                return fail(error);
            }
            info(std::string("expected JSON: ") +
                 (rest_pose ? "asset normals included -> the winding check applies on the Blender side"
                            : "positions only -> the winding check is skipped (animated/physical frames)"));
        }

        std::string manifest_path = param_or(params, "manifest", "");
        if (manifest_path.empty()) manifest_path = default_manifest_path(output_path);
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
        if (stepper) {
            const long long version = leading_integer(profile.version);
            if (version < 1) {
                return fail("physics profile '" + profile.source_path + "' has version '" + profile.version +
                            "', which does not start with an integer: the manifest needs profile_version >= 1 "
                            "(plan section 6.1 requirement 3)");
            }
            manifest.physics.profile_name = profile.name;
            manifest.physics.profile_version = version;
            manifest.physics.profile_sha256 = sha256_file(profile.source_path, &error);
            if (!is_sha256_hex(manifest.physics.profile_sha256)) {
                return fail("cannot hash the physics profile '" + profile.source_path + "': " + error);
            }
            manifest.physics.substeps = substeps;
            manifest.physics.gravity[0] = profile.gravity.x;
            manifest.physics.gravity[1] = profile.gravity.y;
            manifest.physics.gravity[2] = profile.gravity.z;
        } else {
            // profile 文件可摘要：所以名字写 kNoPhysicsName（"none"），摘要写**字符串 "none" 的 sha256**
            // （tests/test_07_export_abc.py 里锁死这个值），版本只能写 1；gravity 写 [0,0,0] 表示
            // 这个世界根本没有被推进过。消费方看到 profile_name == "none" 就不该去找同名 profile 文件。
            manifest.physics.profile_name = kNoPhysicsName;
            manifest.physics.profile_version = 1;
            manifest.physics.profile_sha256 = sha256_of_text(kNoPhysicsName);
            manifest.physics.substeps = substeps;
            manifest.physics.gravity[0] = 0.0;
            manifest.physics.gravity[1] = 0.0;
            manifest.physics.gravity[2] = 0.0;
        }
        {
            ManifestEntry entry;
            if (!make_entry("model", model_path, &entry, &error)) return fail("manifest input: " + error);
            manifest.inputs.push_back(entry);
            if (has_motion) {
                if (!make_entry("motion", motion_path, &entry, &error)) return fail("manifest input: " + error);
                manifest.inputs.push_back(entry);
            }
            if (!make_entry("mesh_abc", output_path, &entry, &error)) return fail("manifest output: " + error);
            manifest.outputs.push_back(entry);
            if (!expected_path.empty()) {
                if (!make_entry("expected_vertices", expected_path, &entry, &error)) {
                    return fail("manifest output: " + error);
                }
                manifest.outputs.push_back(entry);
            }
        }
        {
            ManifestOperator op_entry;
            op_entry.name = "export_abc";
            op_entry.params["model"] = model_path;
            if (has_motion) op_entry.params["motion"] = motion_path;
            op_entry.params["output"] = output_path;
            op_entry.params["profile"] = profile_request.empty() ? kNoPhysicsName : profile_request;
            op_entry.params["substeps"] = std::to_string(substeps);
            op_entry.params["start"] = std::to_string(start);
            op_entry.params["end"] = std::to_string(end);
            manifest.operators.push_back(op_entry);
        }
        if (!write_manifest(manifest_path, manifest, false, &error)) {
            return fail("cannot write manifest '" + manifest_path + "': " + error);
        }

        for (const EvalWarning& warning : evaluator.warnings()) {
            warn(warning.code + ": " + warning.message);
        }

        std::error_code code;
        const auto abc_bytes = std::filesystem::file_size(output_path, code);
        std::snprintf(summary, sizeof(summary), "wrote %s (%llu bytes, %zu verts x %lld samples) and %s",
                      output_path.c_str(), code ? 0ull : static_cast<unsigned long long>(abc_bytes), vertex_count,
                      frame_count, manifest_path.c_str());
        info(summary);
        std::snprintf(summary, sizeof(summary), "export_abc (model read %.1f ms; frames %lld..%lld%s%s)",
                      load_stats.total_ms(), start, end, has_motion ? ", with motion" : ", rest pose",
                      stepper ? ", with physics" : ", no physics");
        log.push_back(log_line(LogLevel::Ok, summary));
        return {true, log};
    };
    return op;
}

}  // namespace mmdm

namespace {
const bool k_export_abc_registered = mmdm::add_operator(mmdm::make_export_abc_operator());
}  // namespace
