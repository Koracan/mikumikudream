#include "session/timeline.h"
#include "core/env.h"

#include "core/physics_stepper.h"
#include "eval/motion_edit.h"
#include "eval/vmd_draft.h"
#include "session/digest_sources.h"
#include "session/phase_ledger.h"
#include "io/json_writer.h"
#include "io/nanoem_support.h"
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "physics/physics_inputs.h"
#include "physics/physics_profile.h"
#include "physics/physics_stepper_factory.h"
#include "report/manifest.h"
#include "report/digest.h"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

#include "session/timeline_internal.h"

namespace mmdm {
namespace gui {

namespace {

constexpr int kSubstepsWithoutPhysics = 2;
//   装载那一刻会话站在这一个模型上：新的选择就落在它上面（当前模型那一格在这里还没有读者）。
constexpr std::size_t kTheModelTheSessionIsBornOn = 0;
}

namespace timeline_detail {

//   这份动作自己的末尾：它全部键的最大帧。控制器键也是它的键（时间视图给控制器画菱形），漏掉一类就会让
//   "写了一个更远的控制器键"的末尾留在原地。
FrameIndex max_motion_key_frame(const Motion &motion) {
    FrameIndex max_frame = 0;
    for (const BoneTrack &track : motion.bone_tracks) {
        for (const BoneKeyframe &key : track.keyframes)
            max_frame = std::max(max_frame, key.frame);
    }
    for (const MorphTrack &track : motion.morph_tracks) {
        for (const MorphKeyframe &key : track.keyframes)
            max_frame = std::max(max_frame, key.frame);
    }
    for (const IkTrack &track : motion.ik_tracks) {
        for (const IkKeyframe &key : track.keyframes)
            max_frame = std::max(max_frame, key.frame);
    }
    for (const ControllerTrack &track : motion.controller_tracks) {
        for (const ControllerKeyframe &key : track.keyframes)
            max_frame = std::max(max_frame, key.frame);
    }
    return max_frame;
}

bool write_binary_file(const std::string &path, const void *data, std::size_t size, std::string *error) {
    std::error_code ec;
    const std::filesystem::path fs_path = std::filesystem::u8path(path);
    std::ofstream stream(fs_path, std::ios::binary | std::ios::trunc);
    if (!stream) {
        if (error != nullptr)
            *error = "cannot open the output file '" + path + "' (cannot write into it)";
        return false;
    }
    if (size != 0)
        stream.write(static_cast<const char *>(data), static_cast<std::streamsize>(size));
    stream.flush();
    if (!stream) {
        if (error != nullptr)
            *error = "writing '" + path + "' failed (disk full / read-only?)";
        return false;
    }
    return true;
}
}

FrameTime frame_time(FrameIndex frame) {
    FrameTime time;
    time.numerator = static_cast<long long>(frame);
    time.denominator = kTimelineFPS;
    return time;
}

std::string reading_text(double value) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.17g", value);
    return buffer;
}

std::string display_text(double value) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.1f", value);
    return buffer;
}

double frame_time_seconds_value(FrameIndex frame, const std::string &time_base) {
    if (time_base == kTimeBaseFloat) {
        const double step = 1.0 / static_cast<double>(kTimelineFPS);
        double seconds = 0.0;
        for (FrameIndex f = 0; f < frame; f++)
            seconds += step;
        return seconds;
    }
    const FrameTime time = frame_time(frame);
    return static_cast<double>(time.numerator) / static_cast<double>(time.denominator);
}

std::string frame_time_seconds_text(FrameIndex frame, const std::string &time_base) {
    return reading_text(frame_time_seconds_value(frame, time_base));
}

// 显示时刻绝不「上一拍 + 一格」：每一拍的取整误差会攒成系统项。

std::int64_t beat_due_ns(std::int64_t anchor_ns, std::int64_t ordinal) { return anchor_ns + ordinal * kBeatPeriodNs; }

int beat_interval_ms(std::int64_t due_ns, std::int64_t now_ns) {
    const std::int64_t rounded = (due_ns - now_ns + kBeatNsPerMs / 2) / kBeatNsPerMs;
    return static_cast<int>(rounded < 1 ? 1 : rounded);
}

int beat_schedule_lag_ms(std::int64_t now_ns, std::int64_t due_ns) {
    const std::int64_t late_ns = now_ns - due_ns;
    return late_ns <= 0 ? 0 : static_cast<int>(late_ns / kBeatNsPerMs);
}

std::string nominal_beat_period_ms_text() {
    char buffer[32];
    std::snprintf(buffer, sizeof(buffer), "%.4f", static_cast<double>(kBeatPeriodNs) / 1000000.0);
    return std::string(buffer);
}

TimelineSession::TimelineSession() = default;
TimelineSession::~TimelineSession() = default;

std::vector<std::string> TimelineSession::warn_codes() const {
    std::vector<std::string> codes;
    codes.reserve(warned_.size());
    for (const auto &entry : warned_) {
        if (entry.second)
            codes.push_back(entry.first);
    }
    return codes;
}

//   The resident state and its versions are one fact: what the state that is resident now was made with.
//   Every trip that leaves a state behind records them here, and nothing else writes them.
void TimelineSession::the_resident_state_holds_this_edit_version() {
    resident_edit_version_ = edit_version();
    resident_gesture_version_ = gesture_version_;
    resident_model_edit_versions_ = model_edit_versions_;
}

void TimelineSession::begin_a_new_session_generation() { session_sequence_++; }

void TimelineSession::note_warning(const std::string &code, const std::string &message) {
    if (warned_.insert(std::make_pair(code, true)).second) {
        log_.push_back("[WARN] timeline: " + message);
    }
}

bool TimelineSession::open(const TimelineRequest &request, std::string *error) {
    request_ = request;
    begin_a_new_session_generation();
    meta_ = TimelineRun{};
    //   一次会话只留自己解析过的那几份资产：换一份会话，上一份会话的缓存与它一起走。
    assets_ = ParsedAssetCache{};
    asset_injection_named_ = false;
    //   换一份会话 = 换模型：手势覆盖只属于一条手势，不跟到另一份会话里。
    put_the_gesture(GestureOverride{});
    resident_gesture_version_ = gesture_version_;
    note_edit_data_may_have_changed();
    undo_stack_.clear();
    ik_graphs_.clear();
    project_ = ProjectDocument{};
    project_record_end_ = 0;
    editor_camera_ = EditorCamera{};
    editor_camera_.active = false;
    end_pinned_ = request.end_pinned;
    meta_.start_frame = request.start_frame;
    meta_.frame_cache = request.frame_cache;
    meta_.fps = kTimelineFPS;
    meta_.cache_corrupt = request.cache_corrupt.empty() ? std::string("none") : request.cache_corrupt;
    meta_.time_base = request.time_base.empty() ? std::string(kTimeBaseInteger) : request.time_base;
    meta_.write_edit = request.write_edit_frame >= 0 ? std::to_string(request.write_edit_frame) : std::string("none");
    meta_.camera_aspect = request.camera_aspect;

    const auto fail = [&](const std::string &message) {
        last_error_ = message;
        meta_.log.push_back("[FAIL] " + message);
        if (error != nullptr)
            *error = message;
        return false;
    };

    WorldStartPoint requested_start = WorldStartPoint::StartFrame;
    if (!world_start_point_for(request.preview, &requested_start)) {
        return fail(std::string("--preview '") + request.preview + "' is not one of '" + kPreviewExport + "' / '" +
                    kPreviewRealTime +
                    "': the world would silently start from the wrong place, so it is"
                    " refused by name and no session is created");
    }
    meta_.preview = request.preview;
    world_policy_ = ExportWorldPolicy(requested_start);
    meta_.world_start = world_start_point_text(world_policy_.start());
    meta_.log.push_back(
        "[INFO] timeline: preview '" + request.preview + "' -> the world starts from " + meta_.world_start +
        (world_starts_over()
             ? " (a scrub that goes backwards puts the world back on its newest snapshot before the target and"
               " replays only the tail; when no snapshot reaches that far the world is rebuilt from the start frame and"
               " runs continuously to the target. Either way the bytes of a frame are a function of the frame number"
               " alone, so the frame cache may answer for it)"
             : " (a scrub never resets the world: it keeps the state it has, and only the target frame is evaluated;"
               " the frame cache is not consulted, because the bytes of a frame are no longer a function of its number alone)"));

    //   0 份模型的会话是一个能站住的状态（启动窗口、新建工程、装载一份 0 份模型的工程）：它不是"没有会话"。
    //   于是"什么都没有"要由调用者说出来：没点名工程时，这一条请求得说它开的是一份空工程。
    if (request.project_load_path.empty() && !request.empty_project) {
        return fail(
            "this request names neither a project file nor an empty project: the bone/vertex digests come from the evaluator's own skinning result, and a scene that holds nothing"
            " has to be asked for as one (empty_project) instead of being read as a session whose model is missing");
    }
    if (request.start_frame < 0) {
        return fail("--start must not be negative (the timeline is integer frames, the start frame " +
                    std::to_string(request.start_frame) + ")");
    }

    LoadStats load_stats;
    long long motion_frames = 0;
    if (!request.project_load_path.empty()) {
        std::vector<std::uint8_t> document_bytes;
        std::string read_error;
        if (!nanoem_support::read_binary_file(request.project_load_path, document_bytes, read_error)) {
            return fail("cannot read the project file '" + request.project_load_path + "':" + read_error);
        }
        const std::string document_text(document_bytes.begin(), document_bytes.end());
        std::string document_error;
        if (!project_read(document_text, &project_, &document_error)) {
            return fail("the project file '" + request.project_load_path + "' cannot be used:" + document_error);
        }
        project_.project_path = request.project_load_path;
        if (project_.fps != kTimelineFPS) {
            return fail(
                "the timeline.fps= of the project file " + std::to_string(project_.fps) +
                " does not match the time base of this program " + std::to_string(kTimelineFPS) +
                ": there is one single implementation of frame number -> time, so interpreting these frame numbers by another fps is refused");
        }
        const bool profile_overridden = !request.profile_override.empty();
        request_.profile = profile_overridden ? request.profile_override : project_.session.profile;
        request_.substeps = profile_overridden ? request.substeps : project_.session.substeps;
        request_.frame_cache = project_.session.frame_cache;
        request_.camera_aspect = project_.viewport.camera_aspect;
        request_.start_frame = project_.start_frame;
        meta_.frame_cache = request_.frame_cache;
        meta_.camera_aspect = request_.camera_aspect;
        meta_.start_frame = request_.start_frame;
        std::vector<std::string> unreadable;
        std::string references_text;
        for (std::size_t index = 0; index < project_.models.size(); index++) {
            const ProjectModel &record = project_.models[index];
            const std::string reference_path = project_resolve_reference(request.project_load_path, record.reference);
            ModelInstance instance;
            std::string instance_error;
            LoadStats instance_stats;
            if (!bind_the_model_file(reference_path, &instance, &instance_error, &instance_stats)) {
                unreadable.push_back("scene.models[" + std::to_string(index) + "] reference '" + record.reference +
                                     "' (resolved to '" + reference_path + "') cannot be read:" + instance_error);
                continue;
            }
            load_stats.read_ms += instance_stats.read_ms;
            load_stats.parse_ms += instance_stats.parse_ms;
            load_stats.convert_ms += instance_stats.convert_ms;
            instance.transform = record.transform;
            instance.motion = record.motion;
            instance.motion_source = record.motion_source.empty()
                                         ? std::string()
                                         : project_resolve_reference(request.project_load_path, record.motion_source);
            //   身份来自文件：装载不从位置重新编号，存盘再写回的就是它。
            instance.identity = record.identity;
            std::size_t landed = 0;
            std::string append_error;
            if (!append_model(std::move(instance), &landed, &append_error)) {
                return fail("scene.models[" + std::to_string(index) + "] of the project file '" +
                            request.project_load_path + "' cannot be added:" + append_error);
            }
            references_text +=
                (references_text.empty() ? "'" : ", '") + record.reference + "' (resolved to '" + reference_path + "')";
        }
        if (!unreadable.empty()) {
            std::string joined;
            for (const std::string &problem : unreadable) {
                if (!joined.empty())
                    joined += "; ";
                joined += problem;
            }
            return fail("the project file '" + request.project_load_path + "' names " +
                        std::to_string(project_.models.size()) + " model reference(s) and " +
                        std::to_string(unreadable.size()) + " of them cannot be read: " + joined +
                        " (every reference the file names has to be loaded: taking only the ones that happen to be"
                        " readable would be a silent downgrade of the scene)");
        }
        const std::size_t instance_count = scene_.models.size();
        scene_.camera_keyframes = project_.scene_camera_keys;
        scene_.objects = project_.objects;
        scene_.physics.gravity = project_.gravity;
        //   镜头轨是场景的：它的来源就是这份工程文件，不借某一份模型的动作来源说话。
        camera_source_ =
            scene_.camera_keyframes.empty() ? std::string() : ("project(" + request.project_load_path + ")");
        meta_.camera_track_source = camera_source_;
        meta_.camera_keyframes = scene_.camera_keyframes.size();
        motion_frames = project_.end_record;
        project_record_end_ = project_.end_record;
        meta_.log.push_back(
            "[INFO] timeline: project file '" + request.project_load_path + "' loaded: format=" + project_.format +
            "; " + std::to_string(instance_count) +
            " model instance(s): " + (references_text.empty() ? std::string("<none>") : references_text) +
            "; the motion is EMBEDDED: bone keys " + std::to_string(scene_bone_keys()) + " / morph keys " +
            std::to_string(scene_morph_keys()) + " / camera keys " + std::to_string(scene_.camera_keyframes.size()) +
            "; the load record in the file end=" + std::to_string(project_.end_record) +
            " end_live=" + std::to_string(project_.end_live) +
            " (the end frame is a DERIVED quantity: recomputed from the keys after loading)");
        if (!project_.models.empty() && !project_.models[0].motion_source.empty()) {
            const std::string source_path =
                project_resolve_reference(request.project_load_path, project_.models[0].motion_source);
            std::vector<std::uint8_t> source_bytes;
            std::string source_error;
            Motion camera_motion;
            camera_motion.camera_keyframes = scene_.camera_keyframes;
            if (nanoem_support::read_binary_file(source_path, source_bytes, source_error)) {
                const MotionReproduction reproduction =
                    reproduce_motion(scene_.models[0], camera_motion, source_bytes, UnkeyedPlacement::Anchored);
                carrier_.checked = true;
                carrier_.ok = reproduction.ok;
                carrier_.error = reproduction.error;
                carrier_.matches_source = reproduction.matches_source;
                carrier_.reencoded_bytes = reproduction.bytes.size();
                carrier_.source_bytes = source_bytes.size();
                carrier_.first_difference = reproduction.first_difference;
                for (const std::string &text : reproduction.warnings)
                    meta_.log.push_back("[WARN] vmd: " + text);
                if (!reproduction.ok) {
                    meta_.log.push_back(
                        "[WARN] motion_edit.carrier: the carrier self-check cannot run to the end (re-encoding failed:" +
                        reproduction.error +
                        ") => whether this motion reproduces byte for byte has NO VERDICT (the write-back says so too)");
                } else if (reproduction.matches_source) {
                    meta_.log.push_back("[INFO] " + carrier_identical_text(carrier_));
                } else {
                    meta_.log.push_back("[WARN] " + carrier_not_reproducible_text(carrier_));
                    meta_.log.push_back(carrier_stays_in_the_session_text());
                }
            } else {
                carrier_.unchecked_reason =
                    "the source motion reference motion_source='" + project_.models[0].motion_source +
                    "' cannot be read (" + source_error +
                    "): it is only a DIAGNOSTIC reference (the motion itself is embedded in the project file and loading is unaffected)," +
                    " the reproducibility of the carrier has NO VERDICT (it is not passed)";
                meta_.log.push_back("[WARN] motion_edit.carrier: " + carrier_.unchecked_reason);
            }
        } else if (project_.models.empty()) {
            //   自证一份动作要那一份模型的骨与顶点：0 份模型时没有可自证的东西，理由要说这一条，不冒充"文件里没记来源"。
            carrier_.unchecked_reason =
                "this project file holds 0 model instance(s), so there is no motion of a model to reproduce => the"
                " carrier self-check has NO VERDICT (it is not passed)";
            meta_.log.push_back("[INFO] timeline: " + carrier_.unchecked_reason);
        } else {
            carrier_.unchecked_reason =
                "the project file records no source motion reference (motion_source is empty) => the carrier self-check has NO VERDICT (it is not passed)";
            meta_.log.push_back("[INFO] timeline: " + carrier_.unchecked_reason);
        }
    } else {
        carrier_.unchecked_reason =
            "this session carries no motion yet (it was not opened from a project file, and a motion is installed into"
            " a model after the session is open) => the carrier self-check has NO VERDICT (it is not passed)";
        meta_.log.push_back("[INFO] timeline: " + carrier_.unchecked_reason);
    }
    for (const ModelInstance &instance : scene_.models) {
        for (const SceneWarning &warning : instance.warnings) {
            meta_.log.push_back("[WARN] " + warning.code + ": " + warning.message);
        }
    }

    const bool have_motion_record = !request.project_load_path.empty();
    const long long end_frame =
        request_.end_frame >= 0
            ? request_.end_frame
            : (have_motion_record ? std::max<long long>(motion_frames, static_cast<long long>(request_.start_frame))
                                  : static_cast<long long>(request_.start_frame));
    if (end_frame < request_.start_frame) {
        return fail("--end (" + std::to_string(end_frame) + ") is earlier than --start (" +
                    std::to_string(request_.start_frame) + ")");
    }
    meta_.end_frame = static_cast<int>(end_frame);
    meta_.start_frame = static_cast<int>(request_.start_frame);
    //   名字这一格说的是装载之后会话站着的那一份（选择清成默认值，adopt 也清成它）；0 份时为空。
    meta_.model_name = scene_.models.empty() ? std::string() : scene_.models.front().name;
    scene_.timeline.start = static_cast<FrameIndex>(request_.start_frame);
    scene_.timeline.end = static_cast<FrameIndex>(end_frame);
    scene_.timeline.fps = kTimelineFPS;
    if (!request.project_load_path.empty()) {
        //   末尾是全部实例的键与镜头轨算出来的：场景里有几份，就有几份材料（不是"当前那一份"，也不是第 0 份）。
        const FrameIndex live = live_end_frame();
        const FrameIndex record = static_cast<FrameIndex>(end_frame);
        scene_.timeline.end = live;
        meta_.log.push_back(
            "[INFO] timeline: project file loaded: the end frame is a DERIVED quantity - the live value recomputed from the keys = " +
            std::to_string(live) + "; the load record in the file end=" + std::to_string(record) +
            " / end_live=" + std::to_string(project_.end_live) +
            " (the two records are diagnostics only and must NOT overwrite the live value - two values side by side)");
    }

    std::string loaded_line =
        "[INFO] timeline: " + std::to_string(scene_.models.size()) + " model instance(s), frames ";
    loaded_line += std::to_string(request_.start_frame) + ".." + std::to_string(end_frame) + " (" +
                   std::to_string(end_frame - request_.start_frame + 1) + " frames)";
    if (!scene_.models.empty()) {
        loaded_line += ", skin=SkeletonEvaluator::skin (read " + std::to_string(load_stats.total_ms()) + " ms)";
    }
    meta_.log.push_back(loaded_line);

    std::string profile_label = request_.profile;
    const int requested_substeps = request_.substeps;
    ResolvedPhysicsInputs inputs =
        resolve_physics_inputs_without_physics(requested_substeps > 0 ? requested_substeps : kSubstepsWithoutPhysics);
    if (request_.profile != "none") {
        PhysicsProfileLoad loaded = resolve_physics_profile(request_.profile);
        for (const std::string &line : loaded.log)
            meta_.log.push_back(line);
        if (!loaded.ok()) {
            std::string joined;
            for (const std::string &line : loaded.errors) {
                meta_.log.push_back("[FAIL] " + line);
                if (!joined.empty())
                    joined += " | ";
                joined += line;
            }
            return fail("the physics profile '" + request_.profile + "' cannot be used:" + joined);
        }
        const int substeps = requested_substeps > 0 ? requested_substeps : loaded.profile.substeps;
        if (!loaded.profile.allows_substeps(substeps)) {
            return fail(
                "--substeps " + std::to_string(substeps) + " is not allowed by the profile '" + loaded.profile.name +
                "' (allowed " + loaded.profile.allowed_substeps_text() +
                "): the substep count is part of the physical discretisation, and a value outside the allowed set of the"
                " profile makes the result incomparable with anything recorded");
        }
        profile_label = loaded.profile.name;
        meta_.profile = loaded.profile.name;
        meta_.profile_origin = loaded.profile.origin_name();

        meta_.profile_handover = loaded.profile.is_named_file() ? loaded.profile.source_path : request_.profile;
        std::string profile_sha_error;
        meta_.profile_sha256 = profile_source_sha256(loaded.profile, &profile_sha_error);
        if (meta_.profile_sha256.empty()) {
            return fail(
                "the physics profile '" + request_.profile + "': the source digest of it cannot be computed (" +
                profile_sha_error +
                "): without a digest there is no identity and the export would degrade into resolving by name once again - refused, no session is created.");
        }
        const Vec3 *gravity_override = from_project() ? &scene_.physics.gravity : nullptr;
        inputs = resolve_physics_inputs(loaded.profile, substeps, gravity_override);
        meta_.gravity = inputs.gravity;
        PhysicsProfile world_profile = loaded.profile;
        world_profile.gravity = inputs.gravity;
        if (!from_project()) {
            scene_.physics.gravity = inputs.gravity;
        }
        world_profile_ = world_profile;
        owned_stepper_ = make_bullet_physics_stepper(world_profile);
        apply_seed_preroll();

        meta_.substeps = inputs.substeps;
        meta_.step_seconds = inputs.step_seconds;
        meta_.log.push_back(
            "[INFO] timeline: physics: profile '" + loaded.profile.name + "' (" + loaded.profile.origin_name() + "), " +
            std::to_string(substeps) + " substep(s), step_seconds=" + reading_text(inputs.step_seconds) +
            ", gravity=" + reading_text(inputs.gravity.x) + "/" + reading_text(inputs.gravity.y) + "/" +
            reading_text(inputs.gravity.z) + " (" + inputs.gravity_source + ")" +
            " -> physics really advances and the write-back lands on the pose channels (every visible frame, the start frame included, advances N substeps)");
    } else {
        meta_.profile = "none";
        meta_.profile_origin = "null-stepper";
        meta_.substeps = inputs.substeps;
        meta_.step_seconds = inputs.step_seconds;
        meta_.log.push_back(
            "[INFO] timeline: physics: profile 'none' -> an empty stepper (pure FK/IK),"
            " physics-driven bones stay at the animated pose (the evaluator emits eval.physics_not_advanced)");
    }
    request_.substeps = inputs.substeps;
    meta_.physics_advanced = owned_stepper_ != nullptr;

    evaluator_ =
        std::make_unique<SkeletonEvaluator>(owned_stepper_.get(), inputs.substeps, profile_label, inputs.step_seconds);
    evaluator_->set_start_frame(static_cast<FrameIndex>(request_.start_frame));

    meta_.log.push_back("[INFO] timeline: time base: fps=" + std::to_string(kTimelineFPS) +
                        " integer frames; frame number -> time = frame number / " + std::to_string(kTimelineFPS) +
                        " (an exact rational, never a floating point accumulation); the real-time preview's"
                        " beat clock keeps a schedule on whole nanoseconds and hands the timer the remaining"
                        " milliseconds of it (the nominal beat period itself is never rounded)");
    if (request.time_base == kTimeBaseFloat) {
        meta_.log.push_back(
            "[WARN] timeline: $MMDM_TIMELINE_TIME_BASE=float-fps is injected: frame number -> time became"
            " a FLOATING POINT ACCUMULATION of += 1/fps per frame (it drifts). This is a TEST INJECTION"
            " (counter-proof of the timeline: the time base must go red), not a normal path.");
    }
    if (const char *inject_input = mmdm::environment("MMDM_TIMELINE_INJECT_WORLD_INPUT");
        inject_input != nullptr && std::strcmp(inject_input, "") != 0) {
        inject_world_input_mode_ = inject_input;
        if (inject_world_input_mode_ != "none" && inject_world_input_mode_ != "gravity" &&
            inject_world_input_mode_ != "profile-identity") {
            return fail("$MMDM_TIMELINE_INJECT_WORLD_INPUT='" + inject_world_input_mode_ +
                        "' is not recognised: only 'none' / 'gravity' / 'profile-identity' are (a mistyped value "
                        "must not be silently ignored)");
        }
        const char *inject_frame = mmdm::environment("MMDM_TIMELINE_INJECT_WORLD_INPUT_FRAME");
        char *parsed_end = nullptr;
        const long parsed = std::strtol(inject_frame == nullptr ? "" : inject_frame, &parsed_end, 10);
        if (inject_frame == nullptr || *inject_frame == '\0' || parsed_end == nullptr || *parsed_end != '\0' ||
            parsed < 0) {
            return fail("$MMDM_TIMELINE_INJECT_WORLD_INPUT needs $MMDM_TIMELINE_INJECT_WORLD_INPUT_FRAME to be a "
                        "non-negative frame number (an injection that names no frame must not look like a clean run)");
        }
        inject_world_input_frame_ = static_cast<FrameIndex>(parsed);
        meta_.log.push_back("[WARN] timeline: $MMDM_TIMELINE_INJECT_WORLD_INPUT=" + inject_world_input_mode_ +
                            " will fire at frame " + std::to_string(inject_world_input_frame_) +
                            ". This is a TEST INJECTION (counter-proof of the world-input rebuild judgment), not a "
                            "normal path.");
    }
    if (request.cache_corrupt == "off-by-one") {
        meta_.log.push_back(
            "[WARN] timeline: $MMDM_TIMELINE_CACHE_CORRUPT=off-by-one is injected: the LOOKUP"
            " key of the frame cache is shifted by one (querying frame N uses the key of frame N-1) => a hit returns the data of"
            " the PREVIOUS frame. This is a TEST INJECTION (counter-proof: the cache must go red), not a normal path.");
    } else if (request.cache_corrupt == "stale-pose") {
        meta_.log.push_back(
            "[WARN] timeline: $MMDM_TIMELINE_CACHE_CORRUPT=stale-pose is injected: a hit fills the frame's cells"
            " but leaves the pose where it was => the cache hands back the pose of another frame. This is a TEST"
            " INJECTION (counter-proof: a frame the cache answers must be that frame itself), not a normal path.");
    } else if (request.cache_corrupt == "stale-entry") {
        meta_.log.push_back(
            "[WARN] timeline: $MMDM_TIMELINE_CACHE_CORRUPT=stale-entry is injected: an entry answers although the"
            " edit data moved under it => a frame edited after it was computed is answered with the bytes from"
            " before that edit. This is a TEST INJECTION (counter-proof: an entry must compare its identity with"
            " the session's), not a normal path.");
    } else if (!request.cache_corrupt.empty()) {
        return fail("$MMDM_TIMELINE_CACHE_CORRUPT='" + request.cache_corrupt +
                    "' is not recognised: only 'off-by-one' / 'stale-pose' / 'stale-entry' are (a mistyped value"
                    " must not be silently ignored)");
    }
    if (request.write_edit_frame >= 0) {
        meta_.log.push_back(
            "[WARN] timeline: $MMDM_TIMELINE_WRITE_EDIT=" + std::to_string(request.write_edit_frame) +
            " is injected: scrubbing to this frame writes A KEY into the motion (= scrubbing wrote edit data,"
            " which the ticket forbids in item 5). This is a TEST INJECTION (counter-proof: scrubbing must go red), not a normal path.");
    }
    //   图不在这里装：它按骨名与骨数对账到一份模型上，所以装它的时刻是那份模型落进场景的那一处
    //   （append_model -> install_the_graph_the_request_named）。这一格只跟着请求活下去。
    if (request.ik_graph_path.empty() && !request.project_load_path.empty()) {
        //   工程文件里每一份模型各带一份图：装进它自己那一格（不按骨名加骨数去找一份对得上的：
        //   两份模型可以同名同骨数，那样两张图会撞到同一格上）。
        for (std::size_t model = 0; model < project_.models.size(); model++) {
            const ProjectIkGraph &blob = project_.models[model].graph;
            if (!blob.present)
                continue;
            std::string graph_error;
            if (!set_ik_graph_text(model, blob.bytes, blob.source, kIkGraphOriginProject, &graph_error)) {
                return fail("the constraint graph of scene.models[" + std::to_string(model) +
                            "] in the project file '" + request.project_load_path + "' cannot be used:" + graph_error);
            }
            const IkConstraintGraph *loaded = ik_graph_of(model);
            const std::string text_sha256 = ik_graph_sha256(model);
            meta_.log.push_back(
                "[INFO] timeline: constraint graph of model " + std::to_string(model) +
                " loaded from the project file (carrier " + std::string(project_blob_carrier(blob.bytes)) +
                ", source=" + (blob.source.empty() ? std::string("<none>") : blob.source) +
                "): " + std::to_string(loaded->constraints.size()) + " constraints / " +
                std::to_string(loaded->count_with_source(IkConstraintSource::kModel)) + " from the model / " +
                std::to_string(loaded->count_with_source(IkConstraintSource::kController)) +
                " from controllers, text " + std::to_string(blob.bytes.size()) + " bytes sha256=" + text_sha256 +
                " (held by the session in that model's own slot; the only serialiser is"
                " ik_constraint_graph_to_text/from_text - at load time it is rewritten byte for byte with it,"
                " read and write are stable)");
            if (model == kTheModelTheSessionIsBornOn) {
                meta_.ik_graph_text_bytes = blob.bytes.size();
                meta_.ik_graph_text_sha256 = text_sha256;
            }
        }
    }
    meta_.edit_graph = edit_graph_slot();
    //   空工程的那几份模型与动作是之后几次调用装进来的：装载完成的那个时刻由那几条门说，所以这些注入落在那之后。
    std::string injection_problem;
    if (!request.empty_project && !finish_the_load(&injection_problem))
        return fail(injection_problem);
    meta_.ok = true;
    log_ = meta_.log;
    return true;
}

bool TimelineSession::check_the_injected_frames(std::string *problem) const {
    if (problem != nullptr)
        problem->clear();
    const long long end_frame = static_cast<long long>(scene_.timeline.end);
    if (request_.write_edit_frame >= 0 &&
        (request_.write_edit_frame < request_.start_frame || request_.write_edit_frame > end_frame)) {
        if (problem != nullptr)
            *problem = "$MMDM_TIMELINE_WRITE_EDIT=" + std::to_string(request_.write_edit_frame) +
                       " falls outside [start, end] = [" + std::to_string(request_.start_frame) + ", " +
                       std::to_string(end_frame) +
                       "]: the injection would never reach that frame anyway (a typo must not be silent)";
        return false;
    }
    if (inject_world_input_frame_ >= 0 &&
        (inject_world_input_frame_ < request_.start_frame || inject_world_input_frame_ > end_frame)) {
        if (problem != nullptr)
            *problem = "$MMDM_TIMELINE_INJECT_WORLD_INPUT_FRAME=" + std::to_string(inject_world_input_frame_) +
                       " falls outside [start, end] = [" + std::to_string(request_.start_frame) + ", " +
                       std::to_string(end_frame) +
                       "]: the injection would never reach that frame anyway (a typo must not be silent)";
        return false;
    }
    return true;
}

bool TimelineSession::finish_the_load(std::string *problem) {
    if (problem != nullptr)
        problem->clear();
    if (the_load_is_finished_)
        return true;
    the_load_is_finished_ = true;
    if (const char *shrink = mmdm::environment("MMDM_TIMELINE_SHRINK_LAST_FRAME");
        shrink != nullptr && std::strcmp(shrink, "1") == 0) {
        std::vector<std::string> deleted;
        std::string shrink_problem;
        shrink_last_frame_keys(kTheModelTheSessionIsBornOn, &deleted, &shrink_problem);
        meta_.log.push_back("[INFO] timeline: after the $MMDM_TIMELINE_SHRINK_LAST_FRAME=1 injection:"
                            " the live range [start, end] = [" +
                            std::to_string(request_.start_frame) + ", " + std::to_string(scene_.timeline.end) + "], " +
                            std::to_string(deleted.size()) + " bone keys deleted" +
                            (shrink_problem.empty() ? "" : ("(named:" + shrink_problem + ")")));
    }
    return check_the_injected_frames(problem);
}

bool TimelineSession::bind_the_model_file(const std::string &file, ModelInstance *instance, std::string *error,
                                          LoadStats *stats) {
    if (error != nullptr)
        error->clear();
    AssetKey key;
    std::string read_error;
    if (!asset_key_of(file, &key, &read_error)) {
        if (error != nullptr)
            *error = "cannot read model '" + file + "':" + read_error;
        return false;
    }
    if (!asset_injection_named_ && ParsedAssetCache::key_is_the_path_alone()) {
        asset_injection_named_ = true;
        log_.push_back(std::string("[WARN] timeline: $") + ParsedAssetCache::path_only_injection() +
                       "=1 is injected: an asset is recognised by its path alone, so a file rewritten on disk under"
                       " the same path comes back as the bytes this session already parsed. This is a TEST"
                       " INJECTION (counter-proof: the mtime arm has to go red on it), not a normal path.");
    }
    const std::shared_ptr<const ModelAsset> asset = assets_.asset_for(key, &read_error, stats);
    if (!asset) {
        if (error != nullptr)
            *error = "cannot read model '" + file + "':" + read_error;
        return false;
    }
    if (instance != nullptr) {
        *instance = ModelInstance{};
        bind_the_asset(*instance, asset);
    }
    return true;
}

std::vector<AssetSlotRow> TimelineSession::asset_slots() const {
    std::vector<AssetSlotRow> rows = asset_slot_rows(scene_);
    for (AssetSlotRow &row : rows)
        row.key = assets_.key_of(row.id);
    return rows;
}

bool TimelineSession::load_the_model(const std::string &file, std::size_t *index, std::string *error) {
    if (error != nullptr)
        error->clear();
    ModelInstance instance;
    LoadStats stats;
    std::string read_error;
    //   先读：读不出来的文件在这里失败，场景里不会多出一份半成品实例；同一个文件第二次装进来时这一步不解析。
    if (!bind_the_model_file(file, &instance, &read_error, &stats)) {
        if (error != nullptr)
            *error = "cannot read model '" + file + "':" + read_error;
        return false;
    }
    std::size_t landed = 0;
    if (!append_model(std::move(instance), &landed, error))
        return false;
    meta_.model_path = scene_.models[landed].source_path;
    meta_.model_name = scene_.models[landed].name;
    if (index != nullptr)
        *index = landed;
    log_.push_back("[INFO] timeline: model '" + file + "' parsed in " + std::to_string(stats.total_ms()) +
                   " ms and loaded into the scene as instance " + std::to_string(landed) + " (" +
                   std::to_string(scene_.models[landed].skeleton().bones.size()) + " bones, " +
                   std::to_string(scene_.models[landed].vertices().size()) +
                   " vertices); where it came from is written on the instance itself");
    return true;
}

//   这一处就是"图什么时候装"的唯一答案：请求点名的那份图由落进场景的那一份模型装（骨名与骨数对得上它），
//   别的路径不装第二遍。模型没落成时调用者把这一份退回去，于是对不上什么都没写。
bool TimelineSession::install_the_graph_the_request_named(std::size_t model, std::string *error) {
    if (error != nullptr)
        error->clear();
    if (request_.ik_graph_path.empty())
        return true;
    const std::string file = request_.ik_graph_path;
    std::vector<std::uint8_t> graph_bytes;
    std::string read_error;
    if (!nanoem_support::read_binary_file(file, graph_bytes, read_error)) {
        if (error != nullptr)
            *error = "cannot read the constraint graph '" + file + "':" + read_error;
        return false;
    }
    const std::string text(graph_bytes.begin(), graph_bytes.end());
    std::string graph_error;
    if (!set_ik_graph_text(model, text, file, kIkGraphOriginFile, &graph_error)) {
        if (error != nullptr)
            *error = "the constraint graph '" + file + "' cannot be used:" + graph_error;
        return false;
    }
    request_.ik_graph_path.clear();
    const IkConstraintGraph *graph = ik_graph_of(model);
    meta_.ik_graph_text_bytes = ik_graph_text(model).size();
    meta_.ik_graph_text_sha256 = ik_graph_sha256(model);
    meta_.edit_graph = edit_graph_slot();
    log_.push_back("[INFO] timeline: constraint graph '" + file + "' loaded onto model " + std::to_string(model) +
                   " (the model that just landed, the one it matches by bone names and bone count):" +
                   std::to_string(graph->constraints.size()) + " constraints / " +
                   std::to_string(graph->count_with_source(IkConstraintSource::kModel)) + " from the model / " +
                   std::to_string(graph->count_with_source(IkConstraintSource::kController)) +
                   " from controllers, text " + std::to_string(meta_.ik_graph_text_bytes) +
                   " bytes sha256=" + meta_.ik_graph_text_sha256 +
                   " (held by the session; the only serialiser is ik_constraint_graph_to_text/from_text - at load"
                   " time it is rewritten byte for byte with it, read and write are stable)");
    return true;
}

std::string graph_has_no_model_to_hang_on(const TimelineRequest &request, const std::string &model_file) {
    if (request.ik_graph_path.empty() || !model_file.empty())
        return std::string();
    return "the constraint graph '" + request.ik_graph_path +
           "' has to hang on a model: it is reconciled against that model's bone names and bone count, and a call"
           " that does not bring the model it belongs to has nothing to hang it on; nothing was done";
}

bool open_and_load(TimelineSession &session, const TimelineRequest &request, const SessionFiles &files,
                   std::string *error) {
    //   图按骨名与骨数对账到一份模型上，所以点名了图却没点名模型，它就没有地方可挂：按名拒绝，不悄悄丢掉。
    const std::string graph_with_no_model = graph_has_no_model_to_hang_on(request, files.model);
    if (!graph_with_no_model.empty()) {
        if (error != nullptr)
            *error = graph_with_no_model;
        return false;
    }
    TimelineRequest opening = request;
    //   一份会话先开起来：一份还没有模型的场景是能站住的状态，模型与动作是它之后的两次调用。
    opening.empty_project = opening.project_load_path.empty();
    if (!session.open(opening, error))
        return false;
    if (files.model.empty())
        return true;
    std::size_t landed = 0;
    if (!session.load_the_model(files.model, &landed, error))
        return false;
    if (!files.motion.empty()) {
        MotionInstall installed;
        if (!session.load_motion_into(landed, files.motion, &installed, error))
            return false;
        CameraTrackInstall camera;
        if (!session.load_camera_track(files.motion, &camera, error))
            return false;
    }
    //   一份只有模型、没有动作的装载也要走完那几道装载期的检查（动作那道门自己也走一次，它是幂等的）。
    return session.finish_the_load(error);
}

bool TimelineSession::load_motion_into(std::size_t model, const std::string &path, MotionInstall *installed,
                                       std::string *error) {
    if (error != nullptr)
        error->clear();
    if (installed != nullptr)
        *installed = MotionInstall{};
    if (model >= scene_.models.size()) {
        if (error != nullptr)
            *error = "this session holds " + std::to_string(scene_.models.size()) +
                     " model instance(s) and the motion was asked for model " + std::to_string(model) +
                     " (there is no such instance to hang it on)";
        return false;
    }
    const ModelInstance &standing = scene_.models[model];
    //   先在旁边读：坏文件在读的时候失败，场景里的那一份动作一个字节都不动。
    ModelInstance staging = standing;
    Motion camera_motion;
    MotionLoadStats stats;
    std::string read_error;
    if (!load_motion_file(path, staging, camera_motion, read_error, &stats)) {
        if (error != nullptr)
            *error = read_error;
        return false;
    }

    {
        Scene &scene = scene_for_write_back();
        ModelInstance &target = scene.models[model];
        target.motion = std::move(staging.motion);
        target.motion_source = path;
        target.warnings.insert(target.warnings.end(), staging.warnings.begin(), staging.warnings.end());
    }
    if (from_project() && model < project_.models.size())
        project_.models[model].motion_source =
            request_.project_load_path.empty() ? path : project_relative_reference(request_.project_load_path, path);

    {
        std::vector<std::uint8_t> source_bytes;
        std::string source_error;
        //   逐字节复现判的是"这个文件能不能被原样写回去"，而一份 VMD 的两半同在一条文件里：复现因此用刚读出来的
        //   镜头那半，不用场景的镜头轨（这条门没碰它，它可能来自另一份动作）。
        if (nanoem_support::read_binary_file(path, source_bytes, source_error)) {
            const MotionReproduction reproduction =
                reproduce_motion(scene_.models[model], camera_motion, source_bytes, UnkeyedPlacement::Anchored);
            carrier_.checked = true;
            carrier_.ok = reproduction.ok;
            carrier_.error = reproduction.error;
            carrier_.matches_source = reproduction.matches_source;
            carrier_.reencoded_bytes = reproduction.bytes.size();
            carrier_.source_bytes = source_bytes.size();
            carrier_.first_difference = reproduction.first_difference;
            for (const std::string &text : reproduction.warnings)
                log_.push_back("[WARN] vmd: " + text);
            //   这一趟的判词说出来（与打开一份工程那一路同一个说法）：读它的人要知道这一份能不能原样写回去。
            if (!reproduction.ok) {
                log_.push_back(
                    "[WARN] motion_edit.carrier: the carrier self-check cannot run to the end (re-encoding failed:" +
                    reproduction.error +
                    ") => whether this motion reproduces byte for byte has NO VERDICT (the write-back says so too)");
            } else if (reproduction.matches_source) {
                log_.push_back("[INFO] " + carrier_identical_text(carrier_));
            } else {
                log_.push_back("[WARN] " + carrier_not_reproducible_text(carrier_));
                log_.push_back(carrier_stays_in_the_session_text());
            }
        } else {
            carrier_.unchecked_reason = "the original bytes of the imported motion cannot be read (" + source_error +
                                        ") => the reproducibility of the carrier has NO VERDICT (it is not passed)";
            log_.push_back("[WARN] motion_edit.carrier: " + carrier_.unchecked_reason);
        }
    }

    const MotionRange range = refresh_after_edit(model);
    meta_.end_frame = static_cast<int>(scene_.timeline.end);
    meta_.motion_path = scene_.models[model].motion_source;
    const std::size_t camera_keys = camera_motion.camera_keyframes.size();
    if (installed != nullptr) {
        installed->bone_keys = scene_.models[model].motion.bone_keyframe_count();
        installed->morph_keys = scene_.models[model].motion.morph_keyframe_count();
        installed->camera_keys_left_out = camera_keys;
    }
    log_.push_back(
        "[INFO] timeline: motion '" + path + "' parsed in " + std::to_string(stats.total_ms()) +
        " ms and loaded into model " + std::to_string(model) + " (bone keys " +
        std::to_string(scene_.models[model].motion.bone_keyframe_count()) + " / morph keys " +
        std::to_string(scene_.models[model].motion.morph_keyframe_count()) + "; the " + std::to_string(camera_keys) +
        " camera key(s) of the file were NOT loaded - the camera track lives on the SCENE and this door does not"
        " touch it); the other model instances keep their own motion; live end " +
        std::to_string(range.timeline_end_before) + " -> " + std::to_string(range.timeline_end_after));
    return true;
}

bool TimelineSession::load_camera_track(const std::string &path, CameraTrackInstall *installed, std::string *error) {
    if (error != nullptr)
        error->clear();
    if (installed != nullptr)
        *installed = CameraTrackInstall{};
    //   先在旁边读：坏文件在读的时候失败，场景里那一份轨一个字节都不动。
    ModelInstance staging;
    Motion camera_motion;
    MotionLoadStats stats;
    std::string read_error;
    if (!load_motion_file(path, staging, camera_motion, read_error, &stats)) {
        if (error != nullptr)
            *error = read_error;
        return false;
    }
    const std::size_t bone_keys = staging.motion.bone_keyframe_count();
    const std::size_t morph_keys = staging.motion.morph_keyframe_count();
    scene_.camera_keyframes = std::move(camera_motion.camera_keyframes);
    camera_source_ = scene_.camera_keyframes.empty() ? std::string() : ("camera(" + path + ")");
    meta_.camera_track_source = camera_source_;
    meta_.camera_keyframes = scene_.camera_keyframes.size();
    //   末尾是按键算出来的派生量：这一轨能把末尾推后，不能把它提前（模型那几份的键不归这条门管）。
    //   钉住的末尾是会话自己那一格，这条门也不推它。
    if (!end_pinned_)
        scene_.timeline.end = std::max(scene_.timeline.end, camera_track_max_frame());
    meta_.end_frame = static_cast<int>(scene_.timeline.end);
    //   镜头轨与末尾都是编辑数据（工程文件里写着它们）：场景自己这一处写点也要把版本推一格。
    note_edit_data_may_have_changed();
    if (installed != nullptr) {
        installed->camera_keys = scene_.camera_keyframes.size();
        installed->bone_keys_left_out = bone_keys;
        installed->morph_keys_left_out = morph_keys;
    }
    log_.push_back(
        "[INFO] timeline: camera track '" + path + "' parsed in " + std::to_string(stats.total_ms()) +
        " ms and loaded into the SCENE (camera keys " + std::to_string(scene_.camera_keyframes.size()) +
        " of the file landed on the scene; the " + std::to_string(bone_keys) + " bone key(s) and " +
        std::to_string(morph_keys) +
        " morph key(s) of the file were NOT loaded - a bone and a morph belong to one model instance, and this door"
        " touches no model at all; the viewport and the pick both sample the scene track)");
    return true;
}

std::size_t TimelineSession::scene_bone_keys() const {
    std::size_t keys = 0;
    for (const ModelInstance &model : scene_.models)
        keys += model.motion.bone_keyframe_count();
    return keys;
}

std::size_t TimelineSession::scene_morph_keys() const {
    std::size_t keys = 0;
    for (const ModelInstance &model : scene_.models)
        keys += model.motion.morph_keyframe_count();
    return keys;
}

bool TimelineSession::switch_profile(const std::string &profile, std::string *error) {
    if (error != nullptr)
        error->clear();
    if (evaluator_ == nullptr) {
        if (error != nullptr)
            *error = "there is no session yet - there is no profile to switch";
        return false;
    }
    TimelineRequest request = request_;
    request.project_load_path.clear();
    request.ik_graph_path.clear();
    request.project_save_path.clear();
    request.project_motion_out.clear();
    request.project_graph_out.clear();
    request.empty_project = true;
    request.profile = profile;
    request.substeps = 0;
    request.start_frame = request_.start_frame;
    request.end_frame = static_cast<int>(scene_.timeline.end);
    request.write_edit_frame = -1;
    std::string fresh_error;
    TimelineSession fresh;
    if (!fresh.open(request, &fresh_error)) {
        if (error != nullptr)
            *error = fresh_error;
        return false;
    }

    request_.profile = fresh.request_.profile;
    request_.substeps = fresh.request_.substeps;
    meta_.profile = fresh.meta_.profile;
    meta_.profile_origin = fresh.meta_.profile_origin;
    meta_.profile_handover = fresh.meta_.profile_handover;
    meta_.profile_sha256 = fresh.meta_.profile_sha256;
    meta_.gravity = fresh.meta_.gravity;
    meta_.substeps = fresh.meta_.substeps;
    meta_.step_seconds = fresh.meta_.step_seconds;
    meta_.physics_advanced = fresh.meta_.physics_advanced;
    owned_stepper_ = std::move(fresh.owned_stepper_);
    world_profile_ = fresh.world_profile_;
    evaluator_ = std::move(fresh.evaluator_);
    evaluator_->set_gesture_override(gesture_);
    if (from_project()) {
        const ResolvedPhysicsInputs inputs =
            resolve_physics_inputs(world_profile_, request_.substeps, &scene_.physics.gravity);
        meta_.gravity = inputs.gravity;
        world_profile_.gravity = inputs.gravity;
    } else {
        scene_.physics.gravity = meta_.gravity;
    }

    begin_a_new_session_generation();
    evaluations_ = 0;
    cache_hits_ = 0;
    cache_misses_ = 0;
    rewinds_ = 0;
    rebuild_requests_ = 0;
    edit_records_written_ = 0;
    content_digests_computed_ = 0;
    cache_.clear();
    frames_.clear();
    replay_watermarks_.clear();
    world_frame_ = -1;
    world_results_stale_ = false;
    //   旧的求值器连同它的候选姿态一起走了，手势本身还在（它属于那一条拖动，不属于某一个 profile）。
    note_edit_data_may_have_changed();
    apply_seed_preroll();
    log_.push_back(
        "[INFO] timeline: the profile switched to '" + meta_.profile + "' in place: the " +
        std::to_string(scene_.models.size()) +
        " model instance(s), their motions, their identities, the scene order, the undo stack (depth " +
        std::to_string(undo_stack_.depth()) + ", cursor " + std::to_string(undo_stack_.cursor()) +
        ") and the selection were not touched (the profile is the evaluator and the stepper, not the scene)");
    return true;
}

SessionCamera TimelineSession::camera_at(FrameIndex frame) const {
    return view_camera_at(scene_.camera_keyframes, camera_source_, frame, editor_camera_);
}

std::string TimelineSession::camera_matrix_sha256(FrameIndex frame, float aspect) const {
    const SessionCamera camera = camera_at(frame);
    const CameraViewProjection matrices = camera_view_projection(camera.camera, aspect);
    if (camera_digest_valid_ && camera_digest_aspect_ == aspect &&
        std::memcmp(&camera_digest_matrices_, &matrices, sizeof(matrices)) == 0) {
        return camera_digest_value_;
    }
    camera_digest_valid_ = true;
    camera_digest_aspect_ = aspect;
    camera_digest_matrices_ = matrices;
    camera_digest_value_ = session_camera_matrix_sha256(camera.camera, aspect);
    return camera_digest_value_;
}

long long TimelineSession::world_steps() const {
    return owned_stepper_ != nullptr ? owned_stepper_->readings().steps : 0;
}

int TimelineSession::cache_lookup_key(FrameIndex frame) const {
    if (request_.cache_corrupt == "off-by-one")
        return static_cast<int>(frame) - 1;
    return static_cast<int>(frame);
}

bool TimelineSession::ensure_evaluation_at(FrameIndex frame, std::string *problem) {
    const std::string cache_cell = go_to(frame).cache;
    if (!last_error_.empty()) {
        if (problem != nullptr)
            *problem = last_error_;
        return false;
    }
    //   缓存答得了这一帧：这一帧的字节已经在手里，世界不必站到它上面（推它是没人点名的活）。
    if (cache_cell == kCacheHit)
        return true;
    if (world_frame_ == frame)
        return true;
    TimelineFrameSample rerun;
    if (!seek_world(frame, &rerun)) {
        if (problem != nullptr) {
            *problem =
                last_error_.empty()
                    ? ("[FAIL] timeline: recomputing the evaluator to frame " + std::to_string(frame) + " failed")
                    : last_error_;
        }
        return false;
    }
    return true;
}

//   手势覆盖期间这一帧的字节不是帧号的函数（候选姿态只活在那一拍里）：缓存不替它作答，这一份
//   "这一帧的记号"的记事本也一样 —— 否则一次播放中的拖动会把候选姿态的姿态水印记成那一帧的。两个
//   写点（换到这一帧、把这一帧重新发布一遍）共用这一处。
void TimelineSession::note_the_frame_as_reached(FrameIndex frame, const TimelineFrameIdentity &identity,
                                                const std::string &pose_sha256, bool physics_advanced) {
    if (gesture_.holds())
        return;
    TimelineFrameState state;
    state.present = true;
    state.frame = frame;
    state.identity = identity;
    state.pose_sha256 = pose_sha256;
    state.physics_advanced = physics_advanced;
    frames_[frame] = state;
}

void TimelineSession::write_edit_record(FrameIndex frame) {
    ModelInstance &model = scene_.models[0];
    BoneTrack *track = nullptr;
    for (BoneTrack &candidate : model.motion.bone_tracks) {
        if (candidate.keyframes.empty())
            continue;
        track = &candidate;
        break;
    }
    if (track == nullptr) {
        track = &model.motion.bone_tracks.emplace_back();
        track->bone_name = model.skeleton().bones.empty() ? std::string("center") : model.skeleton().bones[0].name;
    }
    BoneKeyframe key;
    key.frame = frame;
    track->keyframes.push_back(key);
    model.motion.max_frame = std::max<FrameIndex>(model.motion.max_frame, frame);
    note_edit_data_may_have_changed(0);
    edit_records_written_++;
    log_.push_back(
        "[FAIL] timeline: scrubbing to frame " + std::to_string(frame) + " wrote a key into the motion (track '" +
        track->bone_name + "', now " + std::to_string(track->keyframes.size()) +
        " keys): this is what the ticket FORBIDS in item 5 (a scrub writes no edit data and does not go on the undo stack).");
}

TimelineFrameState TimelineSession::frame_state(FrameIndex frame) const {
    TimelineFrameState state;
    state.frame = frame;
    if (request_.frame_cache) {
        const FrameCacheEntry *cached = cache_.find(static_cast<FrameIndex>(cache_lookup_key(frame)));
        if (cached != nullptr &&
            the_entry_still_answers(*cached, the_frame_cache_beat_key(frame), world_results_stale_))
            return cached->state;
    }
    const auto seen = frames_.find(frame);
    if (seen != frames_.end())
        return seen->second;
    return state;
}

bool TimelineSession::frame_in_live_range(FrameIndex frame) const {
    return frame >= static_cast<FrameIndex>(request_.start_frame) && frame <= scene_.timeline.end;
}

std::string TimelineSession::out_of_range_text(FrameIndex frame) const {
    return "[FAIL] timeline: frame " + std::to_string(frame) + " is not in [start, end] = [" +
           std::to_string(request_.start_frame) + ", " + std::to_string(scene_.timeline.end) +
           "] (the timeline has only this segment; an out-of-range scrub must not be silently clamped. The end here is the LIVE range:"
           " the load record is " +
           std::to_string(meta_.end_frame) + ", and the two differ after an edit)";
}

bool TimelineSession::move_cursor(FrameIndex frame) {
    last_error_.clear();
    if (evaluator_ == nullptr) {
        last_error_ = "[FAIL] timeline: a scrub happened before the session was opened";
        return false;
    }
    if (!frame_in_live_range(frame)) {
        last_error_ = out_of_range_text(frame);
        log_.push_back(last_error_);
        return false;
    }
    //   用户自己点的帧：换帧清空手势覆盖（判词在 stand_on 那一处，与节拍走的那一格共用同一份）。
    stand_on(frame, CursorMove::TheUserNamedIt);
    const FrameStanding standing = standing_of(frame);
    log_.push_back("[INFO] timeline: frame=" + std::to_string(frame) +
                   " cursor=only world=" + std::to_string(world_frame_) +
                   (standing == FrameStanding::TheWorldProducedIt ? " (the world is already on this frame)"
                    : standing == FrameStanding::TheCacheAnswersIt
                        ? " (the frame cache answers this frame: the world stays where it stands)"
                        : " (the world is NOT on this frame: it runs when a read that needs it is named)") +
                   " evaluations=" + std::to_string(evaluations_));
    return true;
}

const TimelineFrameSample &TimelineSession::go_to(FrameIndex frame, CursorMove why) {
    scratch_ = TimelineFrameSample{};
    TimelineFrameSample &sample = scratch_;
    sample.frame = frame;
    sample.kind = "scrub";
    sample.identity = frame_identity_cells(frame);
    sample.time = frame_time(frame);
    sample.seconds_text = frame_time_seconds_text(frame, request_.time_base);
    sample.camera = camera_at(frame);
    sample.camera_matrix_sha256.clear();
    last_error_.clear();
    if (evaluator_ == nullptr) {
        last_error_ = "[FAIL] timeline: a scrub happened before the session was opened";
        sample.cache = kCacheNone;
        sample.evaluations = evaluations_;
        return sample;
    }
    if (!frame_in_live_range(frame)) {
        last_error_ = out_of_range_text(frame);
        sample.cache = kCacheOutOfRange;
        sample.evaluations = evaluations_;
        log_.push_back(last_error_);
        return sample;
    }
    stand_on(frame, why);

    const std::string edit_identity = frame_identity(frame);
    const FrameCacheBeatKey beat = the_frame_cache_beat_key(frame);
    const bool starts_over = world_starts_over();
    //   手势覆盖期间这一帧的字节不是帧号的函数（候选姿态只活在这一条手势里）：缓存不许替它作答。
    const bool cache_in_play = request_.frame_cache && starts_over && !gesture_.holds();
    if (cache_in_play) {
        const int key = cache_lookup_key(frame);
        sample.cache_key_frame = static_cast<FrameIndex>(key);
        const FrameCacheEntry *found = cache_.find(static_cast<FrameIndex>(key));
        //   一条缓存只在它还答得起这一帧时才算命中：身份（编辑版本、会话、起始帧）还是今天这一个、世界的
        //   结果不陈旧、并且它真的带着这一帧的姿态与蒙皮。陈旧的那一条不是命中，是"这一帧要重算"。
        const bool put_the_pose_back = !the_cache_is_injected("stale-pose");
        //   off-by-one 把上一帧那一条连身份一起当成这一帧的，stale-entry 让编辑数据已经在它身下动过的条目照样
        //   作答：前者由 cache_mismatch 当场点名，后者由那一帧的姿态与摘要那几格点名（它们与重算的那一份不同）。
        const bool answers =
            found != nullptr && (the_cache_is_injected("off-by-one") || the_cache_is_injected("stale-entry") ||
                                 the_entry_still_answers(*found, beat, world_results_stale_));
        if (answers && (put_the_pose_back ? hold_the_cached_frame(*found) : true)) {
            sample.cache = kCacheHit;
            sample.frames.pose_sha256 = found->state.pose_sha256;
            sample.physics_advanced = found->state.physics_advanced;
            sample.cached_frame = found->state.frame;
            sample.cached_identity = found->state.identity.text();
            sample.edit_identity = edit_identity;
            sample.phys_world_frame = static_cast<FrameIndex>(world_frame_);
            sample.world_frame_after = static_cast<FrameIndex>(world_frame_);
            name_the_world_account(sample);
            cache_hits_++;
            cache_.note_the_models_it_answered(*found, beat);
            if (named_frame_checks_ && found->state.frame != frame) {
                sample.cache_mismatch = true;
                const std::string text =
                    "[FAIL] timeline: the frame cache handed back the data of ANOTHER frame (requested frame " +
                    std::to_string(frame) + ", the key it hit " + std::to_string(key) + " records frame " +
                    std::to_string(found->state.frame) +
                    "). The cache is only an accelerator: it must return bit for bit the result of running continuously to the requested frame.";
                if (violation_.empty())
                    violation_ = text;
                log_.push_back(text);
            }
            if (request_.cache_corrupt == "off-by-one") {
                note_warning(
                    "timeline.cache_corrupt",
                    "the frame cache has an off-by-one injected (lookup key = frame number - 1): requested frame " +
                        std::to_string(frame) + ", the key it hit is " + std::to_string(key) +
                        " (it records the data of frame " + std::to_string(found->state.frame) +
                        " data) - this is exactly what the cache-returns-the-previous-frame counter-proof must see.");
            }
            log_.push_back("[INFO] timeline: frame=" + std::to_string(frame) + " cache=hit key=" + std::to_string(key) +
                           " (it records the data of frame " + std::to_string(found->state.frame) +
                           ") world=" + std::to_string(world_frame_) +
                           (world_frame_ == static_cast<int>(frame)
                                ? " (the world stands on this frame)"
                                : " (the world stands on another frame: the picture came from the cache)") +
                           " evaluations=" + std::to_string(evaluations_));
            sample.evaluations = evaluations_;
            sample.results = evaluator_->results().size();
            return sample;
        }
    }

    sample.cache = cache_in_play ? kCacheMiss : kCacheOff;
    if (cache_in_play) {
        cache_misses_++;
        count_the_models_the_cache_invalidated(frame, beat);
    }
    const long long evaluations_before_the_seek = evaluations_;
    if (!seek_world(frame, &sample)) {
        sample.evaluations = evaluations_;
        return sample;
    }
    sample.evaluations = evaluations_;
    name_the_world_account(sample);
    //   这一拍之后求值器的结果集有几份：0 份模型的场景上它是 0，而这与"这一拍没有求值"（evaluations 不长）不同。
    sample.results = evaluator_->results().size();
    const bool recomputed = evaluations_ != evaluations_before_the_seek;
    if (recomputed) {
        PhaseTimer timer(Phase::EvaluationReplay);
        //   这一帧的记号只有两样：身份（帧号、起始帧、预览、内容序号、编辑版本、骨数/顶点数）与姿态水印。
        //   全模型内容摘要不在这里算 —— 它只在有人点名时才算（named_frame_digest）。
        sample.frames.pose_sha256 = pose_watermark();
        sample.frames.physics_advanced = owned_stepper_ != nullptr && owned_stepper_->last_frame_advanced();
        //   同一帧第二次到达必须交出同一份字节：这条自证由姿态水印回答（身份答不了"字节一样没有"）。
        //   只在世界从起始帧重建、并且这一趟点名要这些检查时判 —— 实时预览不重放历史，那一臂本来就会不同。
        const auto seen = frames_.find(frame);
        if (named_frame_checks_ && starts_over && seen != frames_.end() &&
            seen->second.pose_sha256 != sample.frames.pose_sha256) {
            sample.frame_mismatch = true;
            violation_ = "[FAIL] timeline: after going back to frame " + std::to_string(frame) +
                         " the pose watermark differs from the FIRST time this frame was reached (" +
                         seen->second.pose_sha256 + " -> " + sample.frames.pose_sha256 +
                         "): the rewind/rebuild did not reproduce the same frame (the"
                         " any-frame-equals-running-from-the-start-frame rule is violated on the spot)";
            log_.push_back(violation_);
        }
        note_the_frame_as_reached(frame, sample.identity, sample.frames.pose_sha256, sample.frames.physics_advanced);
    }

    if (request_.write_edit_frame == frame && !write_edit_done_) {
        write_edit_record(frame);
        write_edit_done_ = true;
        sample.wrote_edit = true;
    }
    sample.edit_identity = frame_identity(frame);

    if (recomputed && cache_in_play) {
        remember_the_frame_in_the_cache(frame, sample.identity, sample.frames.pose_sha256,
                                        sample.frames.physics_advanced);
    }
    log_.push_back("[INFO] timeline: frame=" + std::to_string(frame) + " cache=" + sample.cache + " key=" +
                   std::to_string(sample.cache_key_frame) + " world=" + std::to_string(sample.phys_world_frame) + "->" +
                   std::to_string(sample.world_frame_after) + " rewound=" + (sample.rewound() ? "yes" : "no") +
                   " physics_advanced=" + (sample.physics_advanced ? "yes" : "no") +
                   " identity=" + sample.identity.text() + " pose=" + sample.frames.pose_sha256.substr(0, 16) +
                   " content_digests=" + std::to_string(content_digests_computed_) +
                   " evaluations=" + std::to_string(evaluations_));
    return sample;
}

const TimelineFrameSample &TimelineSession::advance() {
    //   节拍走的那一格：播放推的是世界/拍，不是用户点了另一帧。这一格不动一条手势覆盖 —— 播放中拖着的
    //   那一条手势就走在每一拍上，画面每拍跟着它走，松手才落在站的那一帧上。
    if (display_frame_ < 0)
        return go_to(static_cast<FrameIndex>(request_.start_frame), CursorMove::TheBeatWalked);
    const FrameIndex next = static_cast<FrameIndex>(display_frame_ + 1);
    if (next > scene_.timeline.end) {
        scratch_ = TimelineFrameSample{};
        scratch_.frame = next;
        scratch_.kind = "play";
        scratch_.cache = kCacheNone;
        last_error_ =
            "[FAIL] timeline: play went past the last frame (frame " + std::to_string(next) +
            " > end=" + std::to_string(scene_.timeline.end) +
            "): playing to the end MUST PAUSE, it must not continue (nor wrap). The end here is the LIVE range"
            " (Scene::timeline.end); the load record is " +
            std::to_string(meta_.end_frame) +
            ", and the two differ after an edit (the play range follows the live range)";
        log_.push_back(last_error_);
        return scratch_;
    }
    go_to(next, CursorMove::TheBeatWalked);
    scratch_.kind = "play";
    return scratch_;
}

}
}
