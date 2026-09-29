// export_abc 算子（票 07 第二段 t07b；名称与参数表来自 plan §5，冻结）：
//
//   mmdm export_abc --model <pmx> --output <abc>
//                    [--motion <vmd>] [--profile <name|path>] [--substeps <N>]
//                    [--start <f>] [--end <f>] [--manifest <json>]
//                    [--expected-file <json>] [--object-name <name>]
//
// 产物：逐帧**蒙皮后的最终顶点**（拓扑固定）写进一个 Ogawa ABC（**无相机、无 Xform**，
// 带旋转的姿势一律烘进顶点）+ 一份 plan §6.1 的 manifest.json。
//
// 逐帧管线（本算子**自己接线**，不依赖别人的算子）：SkeletonEvaluator（动画 → 付与/付与親 → IK →
// 物理 → 蒙皮，票 04）+ make_bullet_physics_stepper（票 05：逐子步显式固定步长，ADR-0001）。
// **给了 --profile 才有物理**；不给时求值器走 NullPhysicsStepper（并发出票 04 那条说明后果的警告），
// 物理驱动骨停在动画姿态 —— 这两种产物的差异本身就是「物理真的进了产物」的证据（见票面 Comments）。
//
// ---------------------------------------------------------------------------
// 蒙皮：调 `SkeletonEvaluator::skin()`（票 07 t07b2 在 src/eval 里改正之后的那一条）
// ---------------------------------------------------------------------------
// MMD/PMX 的蒙皮矩阵是 `骨骼世界矩阵 × bind 姿态的逆`，参考实现逐字可查：
//   saba/src/Saba/Model/MMD/PMXModel.cpp:289  m_transforms[i] = nodes[i]->GetGlobalTransform()
//                                                              * nodes[i]->GetInverseInitTransform();
//   saba/src/Saba/Model/MMD/MMDNode.cpp:111   m_inverseInit = glm::inverse(m_global);   // 静置姿态
// **历史（这一段是本票查出来并修掉的缺陷）**：t04 的 `skin()` 原来把**绝对**世界矩阵直接交给
// eval/skinning.cpp，少了那一次 bind 逆 —— 真资产 那份第三方模型见证 静置姿态实测 （比率数字按政策移除） = （数字按政策移除）% 的顶点
// 被自己的骨骼静置原点挪走（平均 12.76、最大 17.51，模型高约 20 单位），而 t04 的蒙皮用例是**自证**
// 的（期望值按同一个错误公式手算，测试顶点又正好落在骨骼原点上），所以一路全绿。
// 修法与 A/B、以及「为什么 Blender 往返抓不住它」都写在票 07 的 Comments 里；
// 本算子只留一条蒙皮路径（不许再有第二条实现），锚点断言在
// `tests/test_07_export_abc.py`：静置姿态导出的顶点必须等于 PMX 原始顶点。
//
// 面顺序：`ModelInstance::indices` 就是 PMX 原生顺序（src/io/pmx_reader.cpp 的 convert_indices()
// 原样 assign），**原样**塞进 AbcMeshSpec::face_indices，不再逐面反转（票 07 §11 的正解；
// 写 ABC 时的 abc = (x, y, -z) 已经是那个 det = -1 的镜像）。
//
// 时间轴：写进 ABC 的采样时间恒为 i/fps（i = 0..frames-1，fps = 30 整数帧），
// 所以 ABC 里**没有**绝对帧号 —— 第 i 个采样属于时间轴帧 start + i，由 manifest 的
// timeline.start/end/frames 与 timeline.fps（=30）还原。ABC 文件里没有 fps 字段（t07a 实测），
// 所以 manifest 是外部消费方**唯一**的 fps 来源（plan §6.1 硬要求 4）。
#include "eval/skeleton_evaluator.h"
#include "export/abc_file.h"
#include "io/json_writer.h"
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "operators/registry.h"
#include "physics/physics_profile.h"
#include "physics/physics_stepper_impl.h"
#include "report/manifest.h"
#include "report/sha256.h"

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

static_assert(BT_BULLET_VERSION == 276, "MikuMikuDream 只支持 vendored 的 Bullet 2.76");

#ifndef MMDM_VERSION
#define MMDM_VERSION "0.0.0-unknown"
#endif
#ifndef MMDM_BUILD_KIND
#define MMDM_BUILD_KIND ""
#endif

namespace mmdm {
namespace {

// 期望 JSON 的模式串（只给票 07 的无头 Blender 验收脚本消费，不是对外契约）。
constexpr const char* kExpectedSchema = "mmdm-abc-export-expected/1";

// 写出器要一次性拿到全部采样（12 字节/顶点）：超过下面第一档就提醒，超过第二档就明确失败
// （宁可报错，也不 OOM —— 真资产 那份第三方模型见证 （数量按政策移除） x （数量按政策移除）就要 ~（体积数字按政策移除））。
constexpr long long kSampleWarnVertices = 32000000;    // ~384 MB
constexpr long long kSampleLimitVertices = 250000000;  // ~3.0 GB

// 没有 --profile 时 manifest 里 physics 段的**标记名**（见下面建 manifest 的地方）。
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

// profile 的 version 是自由文本（"1.0.0"）；manifest 的 physics.profile_version 是整数。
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

std::string sha256_of_text(const std::string& text) {
    Sha256 hash;
    hash.update(text.data(), text.size());
    return hash.hex_digest();
}

// ---- 期望 JSON（给 tests/blender/abc_check.py 当比对目标）----
//
// 与 abc_selftest 的 JSON 同一个用途：Blender 侧期望看到的 (x, z, y) 顶点。字段名与
// abc_selftest 保持一致（vertex_count / face_vertex_counts / face_indices / abc_face_indices /
// frames[].blender_vertices），这样外部读取器脚本只有一条读法。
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

    // 绕向判据的口径：**资产的逐顶点法线是静置姿态的事实**，所以只在「这一份导出就是静置姿态」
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

    // 第一帧的内部坐标（诊断用，与 abc_selftest 的 abc_vertices_frame0 同口径）。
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
            // Blender 侧坐标 = copy_zup_from_yup(abc) = (abc.x, -abc.z, abc.y) = (x, z, y)。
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
    op.summary = "evaluate a model with a motion (+ optional physics) and write the per-frame skinned mesh to .abc + manifest.json";
    op.params = {
        {"model", true, true, "PMX model to read (the only model instance exported)"},
        {"output", true, true, "path of the .abc file to write (Ogawa, uniform 1/30 s TimeSampling, no camera, no Xform)"},
        {"motion", false, true, "VMD motion to read (optional; without it every frame is the rest pose + no IK keys)"},
        {"profile", false, true,
         "physics profile name or .json path (default: none = the physical world is NOT advanced; with it the world "
         "is stepped by make_bullet_physics_stepper). It must resolve to a profile FILE: the manifest records that "
         "file's name + version + sha256 (plan section 6.1 requirement 3)"},
        {"substeps", false, true,
         "substeps per 30fps frame N (default: the profile's own default; must be one of its allowed values). "
         "Without --profile the value is recorded but has no effect (physics is not advanced)"},
        {"start", false, true, "first frame to export (default 0)"},
        {"end", false, true, "last frame to export (default: the motion's last keyframe, else 0)"},
        {"manifest", false, true,
         "path of the manifest.json to write (default: <output stem>.manifest.json next to --output)"},
        {"expected-file", false, true,
         "optional: also dump the expected Blender-side per-frame vertices (JSON) for tests/blender/abc_check.py"},
        {"object-name", false, true,
         "ABC object name (default: the model file stem; this is the name Blender shows after import)"},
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


        // ---- 模型（+ 动作）----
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

        // ---- 帧范围 ----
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

        // ---- 物理（plan §5：给了 --profile 才建世界；不给就走 NullPhysicsStepper）----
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

        // ---- 拓扑：PMX 的面索引**原样**透传（见文件头）----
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
        SkeletonEvaluator evaluator(stepper.get(), substeps, profile_label);

        char summary[640];
        std::snprintf(summary, sizeof(summary),
                      "export_abc: %zu verts / %zu faces / frames %lld..%lld (%lld samples @%dfps) object=%s",
                      vertex_count, spec.face_vertex_counts.size(), start, end, frame_count, kTimelineFPS,
                      spec.object_name.c_str());
        info(summary);
        std::snprintf(summary, sizeof(summary), "physics: profile=%s substeps N=%d dt=1/(30*%d) stepper=%s",
                      profile_label.c_str(), substeps, substeps, stepper ? "bullet-2.76" : "none (not advanced)");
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

        // ---- 期望 JSON（可选；票 07 的外部读取器验收用它）----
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

        // ---- manifest.json（plan §6.1）----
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
            // 没有物理：写一个**明确的标记三元组**，不是某个 profile 文件的摘要。
            // plan §6.1 要求 profile_sha256 是 sha256 形状、profile_version >= 1，而这里根本没有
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
