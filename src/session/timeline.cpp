#include "session/timeline.h"

#include "session/view_write.h"
#include "core/env.h"
#include "core/value_doors.h"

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
#include "physics/physics_profile_load.h"
#include "core/physics_profile.h"
#include "physics/physics_stepper_factory.h"
#include "report/manifest.h"
#include "report/digest.h"

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

#include "session/timeline_internal.h"

#include <chrono>

namespace mmdm {
namespace session {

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

std::int64_t beat_now_ns() {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch())
        .count();
}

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

TimelineSession::TimelineSession(const DerivedStore &derived) : derived_(derived) {}
TimelineSession::~TimelineSession() = default;

//   The resident state and its versions are one fact: what the state that is resident now was made with.
//   Every trip that leaves a state behind records them here, and nothing else writes them.
void TimelineSession::the_resident_state_holds_this_version() {
    resident_edit_identity_ = edit_.identity();

    resident_frame_key_ = view_.frame_key();
    resident_model_identities_.clear();
    for (std::size_t at = 0; at < edit_.models(); at++) {
        const ModelValue *model = edit_.model_at(at);
        resident_model_identities_.push_back(model == nullptr ? Identity{} : model->identity());
    }
}

namespace {

//  这一号只从这一处发：每开一份会话取一个，永不复用 —— 于是"这一条手势属于哪一份会话"是一句可判的话，
//  而不是两个各自从零数起的号碰巧相等。
long long the_next_session_sequence() {
    static long long the_last = 0;
    return ++the_last;
}

} // namespace

void TimelineSession::begin_a_new_session_generation() { session_sequence_ = the_next_session_sequence(); }

void TimelineSession::set_editor_camera(const EditorCamera &editor) {
    take_the_view(write_the_editor_camera(view_, editor));
}

void TimelineSession::set_the_view_attachment(bool attached) {
    take_the_view(write_the_view_attachment(view_, attached));
}

bool TimelineSession::open(const TimelineRequest &request, std::string *error) {
    //   这一路把工程建成一份值：每一笔写都落在这一份上，而撤销栈在它建完之前不长。
    close_the_history();
    struct TheHistoryIsOpenAgain {
        TimelineSession &session;
        ~TheHistoryIsOpenAgain() { session.open_the_history(); }
    } the_history_is_open_again{*this};
    begin_a_new_session_generation();
    meta_ = TimelineRun{};
    log_.clear();
    //   不扫这一份存储：每一格自己记着是按哪一份值的身份算出来的，换一份会话之后上一份的答案自己就不再答。
    //   于是"先建一份候选、建不起来就丢掉"这一路一个字节都碰不到现在这一份的读数。
    //   一次会话只留自己解析过的那几份资产：换一份会话，上一份会话的缓存与它一起走。
    assets_ = ParsedAssetCache{};
    //   换一份会话 = 换视图：游标、选择、候选、预览起点与编辑器相机都从头来，不跟到另一份会话里。
    //   视角附着是这台机器看的方式，不是这份文档的：换文档之后它还站在那里。
    take_the_view(write_the_view_attachment(View(), view_.attached()));
    resident_frame_key_ = view_.frame_key();
    resident_edit_identity_ = Identity{};

    resident_model_identities_.clear();
    take_the_edit(EditData{}, EditDelta{});
    the_load_is_finished_ = false;
    undo_stack_.clear();
    meta_.start_frame = request.start_frame;
    meta_.time_base = request.time_base.empty() ? std::string(kTimeBaseInteger) : request.time_base;
    //   图按骨名与骨数对账到那一份刚落下的模型上，而"哪一份模型"是这次装载之后的那一条调用说的：这一格只是
    //   "这一次装载点名了哪个文件"，装上去之后立刻清空（之后谁再落一份模型都不带它）。
    the_graph_file_this_load_names_ = request.ik_graph_path;

    const auto fail = [&](const std::string &message) {
        last_error_ = message;
        log_.push_back("[FAIL] " + message);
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
    take_the_view(write_the_preview(view_, request.preview));
    meta_.world_start = world_start_point_text(requested_start);
    log_.push_back(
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
    //   这一跑的输入里"住进值"的那几格：起止帧、物理档、帧缓存开关、宽高比都随这一份编辑数据活下去，
    //   于是它们在这里只是一次写门的材料，会话上不另留一格。工程文件带自己的就换成它带的那一份。
    FrameIndex the_start_frame = static_cast<FrameIndex>(request.start_frame);
    std::string requested_profile = request.profile;
    int requested_substeps = request.substeps;
    bool the_frame_cache_is_on = request.frame_cache;
    float the_aspect = request.camera_aspect;

    LoadStats load_stats;
    ProjectDocument project;
    long long motion_frames = 0;
    if (!request.project_load_path.empty()) {
        std::vector<std::uint8_t> document_bytes;
        std::string read_error;
        if (!nanoem_support::read_binary_file(request.project_load_path, document_bytes, read_error)) {
            return fail("cannot read the project file '" + request.project_load_path + "':" + read_error);
        }
        const std::string document_text(document_bytes.begin(), document_bytes.end());
        std::string document_error;
        if (!project_read(document_text, &project, &document_error)) {
            return fail("the project file '" + request.project_load_path + "' cannot be used:" + document_error);
        }
        project.project_path = request.project_load_path;
        if (project.fps != kTimelineFPS) {
            return fail(
                "the timeline.fps= of the project file " + std::to_string(project.fps) +
                " does not match the time base of this program " + std::to_string(kTimelineFPS) +
                ": there is one single implementation of frame number -> time, so interpreting these frame numbers by another fps is refused");
        }
        const bool profile_overridden = !request.profile_override.empty();
        requested_profile = profile_overridden ? request.profile_override : project.session.profile;
        requested_substeps = profile_overridden ? request.substeps : project.session.substeps;
        the_frame_cache_is_on = project.session.frame_cache;
        the_aspect = project.viewport.camera_aspect;
        the_start_frame = static_cast<FrameIndex>(project.start_frame);
        meta_.start_frame = project.start_frame;
        std::vector<std::string> unreadable;
        std::string references_text;
        for (std::size_t index = 0; index < project.models.size(); index++) {
            const ProjectModel &record = project.models[index];
            const std::string reference_path = project_resolve_reference(request.project_load_path, record.reference);
            std::string instance_error;
            LoadStats instance_stats;
            const std::shared_ptr<const ModelAsset> asset =
                bind_the_model_file(reference_path, &instance_error, &instance_stats);
            if (asset == nullptr) {
                unreadable.push_back("scene.models[" + std::to_string(index) + "] reference '" + record.reference +
                                     "' (resolved to '" + reference_path + "') cannot be read:" + instance_error);
                continue;
            }
            load_stats.read_ms += instance_stats.read_ms;
            load_stats.parse_ms += instance_stats.parse_ms;
            load_stats.convert_ms += instance_stats.convert_ms;
            const std::string motion_source =
                record.motion_source.empty()
                    ? std::string()
                    : project_resolve_reference(request.project_load_path, record.motion_source);
            const ModelRecord model_record(asset->key.path, record.reference, motion_source, record.unknown);
            GraphValue graph;
            if (record.graph.present)
                graph = GraphValue(record.graph.bytes, record.graph.source, kIkGraphOriginProject);
            ModelValue model(record.identity, StaticValue(record.transform),
                             the_value_of_a_loaded_motion(record.motion), std::move(graph), model_record);
            std::size_t landed = 0;
            std::string append_error;
            if (!append_the_model(std::move(model), &landed, nullptr, &append_error)) {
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
                        std::to_string(project.models.size()) + " model reference(s) and " +
                        std::to_string(unreadable.size()) + " of them cannot be read: " + joined +
                        " (every reference the file names has to be loaded: taking only the ones that happen to be"
                        " readable would be a silent downgrade of the scene)");
        }
        const std::size_t instance_count = edit_.models();
        //   镜头轨是会话自己的编辑数据：它的来源就是这份工程文件，不借某一份模型的动作来源说话。
        {
            const PersistentVector<CameraKeyframe> keys =
                PersistentVector<CameraKeyframe>::from_a_sequence(project.scene_camera_keys);
            EditDelta camera_delta;
            CameraTrackWrite camera_write;
            camera_write.keys = keys;
            camera_write.source = keys.empty() ? std::string() : ("project(" + request.project_load_path + ")");
            take_the_edit(write_the_camera_track(edit_, camera_write, &camera_delta), camera_delta);
        }
        meta_.camera_track_source = edit_.camera_source();
        meta_.camera_keyframes = edit_.camera_keys().size();
        motion_frames = project.end_record;
        log_.push_back("[INFO] timeline: project file '" + request.project_load_path +
                       "' loaded: format=" + project.format + "; " + std::to_string(instance_count) +
                       " model instance(s): " + (references_text.empty() ? std::string("<none>") : references_text) +
                       "; the motion is EMBEDDED: bone keys " + std::to_string(bone_keys()) + " / morph keys " +
                       std::to_string(morph_keys()) + " / camera keys " + std::to_string(edit_.camera_keys().size()) +
                       "; the load record in the file end=" + std::to_string(project.end_record) +
                       " end_live=" + std::to_string(project.end_live) +
                       " (the end frame is a DERIVED quantity: recomputed from the keys after loading)");
        if (!project.models.empty() && !project.models[0].motion_source.empty()) {
            const std::string source_path =
                project_resolve_reference(request.project_load_path, project.models[0].motion_source);
            std::vector<std::uint8_t> source_bytes;
            std::string source_error;
            if (nanoem_support::read_binary_file(source_path, source_bytes, source_error)) {
                const ModelAsset *first = asset_of(0);
                const MotionReproduction reproduction =
                    reproduce_motion(*edit_.motion_of(0), first == nullptr ? std::string() : first->name,
                                     edit_.camera_keys().to_a_sequence(), source_bytes);
                carrier_.checked = true;
                carrier_.ok = reproduction.ok;
                carrier_.error = reproduction.error;
                carrier_.matches_source = reproduction.matches_source;
                carrier_.reencoded_bytes = reproduction.bytes.size();
                carrier_.source_bytes = source_bytes.size();
                carrier_.first_difference = reproduction.first_difference;
                for (const std::string &text : reproduction.warnings)
                    log_.push_back("[WARN] vmd: " + text);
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
                carrier_.unchecked_reason =
                    "the source motion reference motion_source='" + project.models[0].motion_source +
                    "' cannot be read (" + source_error +
                    "): it is only a DIAGNOSTIC reference (the motion itself is embedded in the project file and loading is unaffected)," +
                    " the reproducibility of the carrier has NO VERDICT (it is not passed)";
                log_.push_back("[WARN] motion_edit.carrier: " + carrier_.unchecked_reason);
            }
        } else if (project.models.empty()) {
            //   自证一份动作要那一份模型的骨与顶点：0 份模型时没有可自证的东西，理由要说这一条，不冒充"文件里没记来源"。
            carrier_.unchecked_reason =
                "this project file holds 0 model instance(s), so there is no motion of a model to reproduce => the"
                " carrier self-check has NO VERDICT (it is not passed)";
            log_.push_back("[INFO] timeline: " + carrier_.unchecked_reason);
        } else {
            carrier_.unchecked_reason =
                "the project file records no source motion reference (motion_source is empty) => the carrier self-check has NO VERDICT (it is not passed)";
            log_.push_back("[INFO] timeline: " + carrier_.unchecked_reason);
        }
    } else {
        carrier_.unchecked_reason =
            "this session carries no motion yet (it was not opened from a project file, and a motion is installed into"
            " a model after the session is open) => the carrier self-check has NO VERDICT (it is not passed)";
        log_.push_back("[INFO] timeline: " + carrier_.unchecked_reason);
    }
    for (std::size_t model = 0; model < edit_.models(); model++) {
        const ModelAsset *asset = asset_of(model);
        if (asset == nullptr)
            continue;
        for (const LoadWarning &warning : asset->warnings) {
            log_.push_back("[WARN] " + warning.code + ": " + warning.message);
        }
    }

    const bool have_motion_record = !request.project_load_path.empty();
    const long long end_frame =
        request.end_frame >= 0
            ? request.end_frame
            : (have_motion_record ? std::max<long long>(motion_frames, static_cast<long long>(the_start_frame))
                                  : static_cast<long long>(the_start_frame));
    if (end_frame < the_start_frame) {
        return fail("--end (" + std::to_string(end_frame) + ") is earlier than --start (" +
                    std::to_string(the_start_frame) + ")");
    }
    meta_.end_frame = static_cast<int>(end_frame);
    meta_.start_frame = static_cast<int>(the_start_frame);
    if (!request.project_load_path.empty()) {
        //   末尾是全部实例的键与镜头轨算出来的：场景里有几份，就有几份材料（不是"当前那一份"，也不是第 0 份）。
        const FrameIndex live = live_end_frame();
        const FrameIndex record = static_cast<FrameIndex>(end_frame);
        //   它自己带着的那几格（重力、对象、不认识的那几段）第一次落在这一份值里：重力不是从别处猜的，
        //   它就是工程文件里写的那一格。
        const ProjectValue from_the_file(edit_.project().timeline(), edit_.project().identity_cursor(), project.gravity,
                                         project.objects, project.viewport, project.session, project.unknown,
                                         project.transform_unknown, project.timeline_unknown, project.scene_unknown,
                                         project.format, project.end_record, project.end_live);
        EditDelta written;
        take_the_edit(
            write_the_project(
                edit_,
                the_project_with_the_timeline(
                    from_the_file, TimelineValue(the_start_frame, kTimelineFPS, request.end_pinned,
                                                 request.end_pinned ? live : static_cast<FrameIndex>(end_frame))),
                &written),
            written);
        log_.push_back(
            "[INFO] timeline: project file loaded: the end frame is a DERIVED quantity - the live value recomputed from the keys = " +
            std::to_string(live) + "; the load record in the file end=" + std::to_string(record) +
            " / end_live=" + std::to_string(project.end_live) +
            " (the two records are diagnostics only and must NOT overwrite the live value - two values side by side)");
    } else {
        //   An empty document opens on the gravity the request names (one cell): a project file brings its own.
        EditDelta written;
        take_the_edit(
            write_the_project(edit_,
                              the_project_with_gravity(
                                  the_project_with_the_timeline(
                                      edit_.project(), TimelineValue(the_start_frame, kTimelineFPS, request.end_pinned,
                                                                     static_cast<FrameIndex>(end_frame))),
                                  request.gravity),
                              &written),
            written);
    }

    std::string loaded_line = "[INFO] timeline: " + std::to_string(edit_.models()) + " model instance(s), frames ";
    loaded_line += std::to_string(the_start_frame) + ".." + std::to_string(end_frame) + " (" +
                   std::to_string(end_frame - the_start_frame + 1) + " frames)";
    if (edit_.models() != 0) {
        loaded_line += ", skin=SkeletonEvaluator::skin (read " + std::to_string(load_stats.total_ms()) + " ms)";
    }
    log_.push_back(loaded_line);

    std::string profile_label = requested_profile;
    ResolvedPhysicsInputs inputs =
        resolve_physics_inputs_without_physics(requested_substeps > 0 ? requested_substeps : kSubstepsWithoutPhysics);
    if (requested_profile != "none") {
        PhysicsProfileLoad loaded = resolve_physics_profile(requested_profile);
        for (const std::string &line : loaded.log)
            log_.push_back(line);
        if (!loaded.ok()) {
            std::string joined;
            for (const std::string &line : loaded.errors) {
                log_.push_back("[FAIL] " + line);
                if (!joined.empty())
                    joined += " | ";
                joined += line;
            }
            return fail("the physics profile '" + requested_profile + "' cannot be used:" + joined);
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
        meta_.profile_request = requested_profile;
        meta_.profile = loaded.profile.name;
        meta_.profile_origin = loaded.profile.origin_name();

        meta_.profile_handover = loaded.profile.is_named_file() ? loaded.profile.source_path : requested_profile;
        std::string profile_sha_error;
        meta_.profile_sha256 = profile_source_sha256(loaded.profile, &profile_sha_error);
        if (meta_.profile_sha256.empty()) {
            return fail(
                "the physics profile '" + requested_profile + "': the source digest of it cannot be computed (" +
                profile_sha_error +
                "): without a digest there is no identity and the export would degrade into resolving by name once again - refused, no session is created.");
        }
        //   The gravity the world runs on is the document's own cell. A profile file that declares one imports its
        //   value into that cell, through the one write gate and one cell; the cell a project file brought is not
        //   replaced (a load is another document).
        Vec3 gravity = edit_.project().gravity();
        std::string gravity_source = "project";
        if (loaded.declares_gravity && !from_project()) {
            gravity_source = "profile";
            EditDelta written;
            EditData landed =
                write_the_project(edit_, the_project_with_gravity(edit_.project(), loaded.gravity), &written);
            if (written.project.before != written.project.after)
                take_the_edit(std::move(landed), written);
            gravity = loaded.gravity;
            log_.push_back("[INFO] timeline: the gravity " + reading_text(loaded.gravity.x) + "/" +
                           reading_text(loaded.gravity.y) + "/" + reading_text(loaded.gravity.z) +
                           " comes from the"
                           " profile file '" +
                           loaded.profile.name +
                           "': a profile imports a gravity into the"
                           " document's own cell (one cell), and from there the world reads it");
        } else if (loaded.declares_gravity) {
            log_.push_back("[INFO] timeline: the profile '" + loaded.profile.name + "' declares the gravity " +
                           reading_text(loaded.gravity.x) + "/" + reading_text(loaded.gravity.y) + "/" +
                           reading_text(loaded.gravity.z) +
                           ", but this session was opened from a project file: that document's own gravity cell is"
                           " kept (a load is another document, not an import)");
        }
        inputs = resolve_physics_inputs(loaded.profile, substeps, gravity, gravity_source.c_str());
        world_profile_ = loaded.profile;
        //   世界只有一份，它住在那份存储里：开一份会话就是把它换成这一份输入建出来的那一份，位置与键重新从零起。
        derived_.world.stepper = make_bullet_physics_stepper(world_profile_, inputs.gravity);
        derived_.world.built_on = WorldKey{};
        derived_.world.walked_from_the_start_frame = false;
        apply_seed_preroll(the_start_point_of_the_preview());

        meta_.substeps = inputs.substeps;
        meta_.step_seconds = inputs.step_seconds;
        log_.push_back(
            "[INFO] timeline: physics: profile '" + loaded.profile.name + "' (" + loaded.profile.origin_name() + "), " +
            std::to_string(substeps) + " substep(s), step_seconds=" + reading_text(inputs.step_seconds) +
            ", gravity=" + reading_text(inputs.gravity.x) + "/" + reading_text(inputs.gravity.y) + "/" +
            reading_text(inputs.gravity.z) + " (" + inputs.gravity_source + ")" +
            " -> physics really advances and the write-back lands on the pose channels (every visible frame, the start frame included, advances N substeps)");
    } else {
        meta_.profile_request = requested_profile;
        meta_.profile = "none";
        meta_.profile_origin = "null-stepper";
        derived_.world.stepper.reset();
        derived_.world.built_on = WorldKey{};
        derived_.world.walked_from_the_start_frame = false;
        meta_.substeps = inputs.substeps;
        meta_.step_seconds = inputs.step_seconds;
        log_.push_back(
            "[INFO] timeline: physics: profile 'none' -> an empty stepper (pure FK/IK),"
            " physics-driven bones stay at the animated pose (the evaluator emits eval.physics_not_advanced)");
    }
    meta_.physics_advanced = the_world() != nullptr;

    evaluator_ = std::make_unique<SkeletonEvaluator>(the_world(), inputs.substeps, profile_label, inputs.step_seconds);
    evaluator_->set_start_frame(the_start_frame);
    //   这一跑自己那几格选项落进文档的那一片叶：物理档、帧缓存开关与宽高比从这一刻起由值回答，会话上不留第二份。
    //   起止帧在它上面那次写里已经落了。装载这一路历史是关着的，所以这几笔不压格。
    {
        EditDelta written;
        take_the_edit(write_the_project(edit_,
                                        the_project_with_the_run_options(edit_.project(), the_aspect, requested_profile,
                                                                         inputs.substeps, the_frame_cache_is_on),
                                        &written),
                      written);
    }

    log_.push_back("[INFO] timeline: time base: fps=" + std::to_string(kTimelineFPS) +
                   " integer frames; frame number -> time = frame number / " + std::to_string(kTimelineFPS) +
                   " (an exact rational, never a floating point accumulation); the real-time preview's"
                   " beat clock keeps a schedule on whole nanoseconds and hands the timer the remaining"
                   " milliseconds of it (the nominal beat period itself is never rounded)");
    if (request.time_base == kTimeBaseFloat) {
        log_.push_back(
            "[WARN] timeline: $MMDM_TIMELINE_TIME_BASE=float-fps is set: frame number -> time is a"
            " FLOATING POINT ACCUMULATION of += 1/fps per frame (it drifts). This is the configured time base"
            " of this session, not the default one (frame number / fps is an exact rational).");
    }
    if (const char *world_input = mmdm::environment("MMDM_TIMELINE_WORLD_INPUT_FROM_ENV");
        world_input != nullptr && std::strcmp(world_input, "") != 0) {
        inject_world_input_mode_ = world_input;
        if (inject_world_input_mode_ != "none" && inject_world_input_mode_ != "profile-identity") {
            return fail("$MMDM_TIMELINE_WORLD_INPUT_FROM_ENV='" + inject_world_input_mode_ +
                        "' is not recognised: only 'none' / 'profile-identity' are (a mistyped value must not be "
                        "silently ignored). The gravity is not a world input an outside world can swap: it is the "
                        "document's own cell, and changing it is an edit of that cell");
        }
        const char *frame_text = mmdm::environment("MMDM_TIMELINE_WORLD_INPUT_FROM_ENV_FRAME");
        char *parsed_end = nullptr;
        const long parsed = std::strtol(frame_text == nullptr ? "" : frame_text, &parsed_end, 10);
        if (frame_text == nullptr || *frame_text == '\0' || parsed_end == nullptr || *parsed_end != '\0' ||
            parsed < 0) {
            return fail(
                "$MMDM_TIMELINE_WORLD_INPUT_FROM_ENV needs $MMDM_TIMELINE_WORLD_INPUT_FROM_ENV_FRAME to be a "
                "non-negative frame number (an environment that names no frame must not look like a clean run)");
        }
        inject_world_input_frame_ = static_cast<FrameIndex>(parsed);
        log_.push_back("[WARN] timeline: $MMDM_TIMELINE_WORLD_INPUT_FROM_ENV=" + inject_world_input_mode_ +
                       " will fire at frame " + std::to_string(inject_world_input_frame_) +
                       ". The world input of this session comes from the environment: one input of the"
                       " outside world is changed on purpose, which is a simulation of an outside world and"
                       " not a normal path.");
    }
    //   图不在这里装：它按骨名与骨数对账到一份模型上，所以装它的时刻是那份模型落进场景的那一处
    //   （append_model -> install_the_graph_the_request_named）。
    if (request.ik_graph_path.empty() && !request.project_load_path.empty()) {
        for (std::size_t model = 0; model < project.models.size() && model < edit_.models(); model++) {
            const ProjectIkGraph &blob = project.models[model].graph;
            if (!blob.present)
                continue;
            //   The graph is the model's own cell: it was reconciled and written by the door that landed it.
            const IkConstraintGraph *loaded = ik_graph_of(model);
            const std::string text_sha256 = ik_graph_sha256(model);
            log_.push_back(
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
    return true;
}

bool TimelineSession::check_the_injected_frames(std::string *problem) const {
    if (problem != nullptr)
        problem->clear();
    const long long end_frame = static_cast<long long>(timeline_end());
    if (inject_world_input_frame_ >= 0 &&
        (inject_world_input_frame_ < edit_.start_frame() || inject_world_input_frame_ > end_frame)) {
        if (problem != nullptr)
            *problem = "$MMDM_TIMELINE_WORLD_INPUT_FROM_ENV_FRAME=" + std::to_string(inject_world_input_frame_) +
                       " falls outside [start, end] = [" + std::to_string(edit_.start_frame()) + ", " +
                       std::to_string(end_frame) +
                       "]: the environment input would never reach that frame anyway (a typo must not be silent)";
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
    return check_the_injected_frames(problem);
}

std::shared_ptr<const ModelAsset> TimelineSession::bind_the_model_file(const std::string &file, std::string *error,
                                                                       LoadStats *stats) {
    if (error != nullptr)
        error->clear();
    AssetKey key;
    std::string read_error;
    if (!asset_key_of(file, &key, &read_error)) {
        if (error != nullptr)
            *error = "cannot read model '" + file + "':" + read_error;
        return nullptr;
    }
    const std::shared_ptr<const ModelAsset> asset = assets_.asset_for(key, &read_error, stats);
    if (!asset) {
        if (error != nullptr)
            *error = "cannot read model '" + file + "':" + read_error;
        return nullptr;
    }
    return asset;
}

std::vector<AssetSlotRow> TimelineSession::asset_slots() const {
    std::vector<AssetSlotRow> rows = asset_slot_rows(edit_, assets_);
    for (AssetSlotRow &row : rows)
        row.key = assets_.key_of(row.id);
    return rows;
}

bool TimelineSession::load_the_model(const std::string &file, std::size_t *index, std::string *error) {
    if (error != nullptr)
        error->clear();
    LoadStats stats;
    std::string read_error;
    //   Read first: a file that cannot be read fails here, and no half-built value lands. A file this session already
    //   parsed a second time is neither read nor parsed again.
    const std::shared_ptr<const ModelAsset> asset = bind_the_model_file(file, &read_error, &stats);
    if (asset == nullptr) {
        if (error != nullptr)
            *error = "cannot read model '" + file + "':" + read_error;
        return false;
    }
    const ModelRecord record(asset->key.path, asset->key.path, std::string(), std::vector<ProjectUnknownMember>());
    ModelValue model(0, StaticValue(InstanceTransform{}), MotionValue(), GraphValue(), record);
    std::size_t landed = 0;
    if (!append_the_model(std::move(model), &landed, nullptr, error))
        return false;
    if (index != nullptr)
        *index = landed;
    log_.push_back("[INFO] timeline: model '" + file + "' parsed in " + std::to_string(stats.total_ms()) +
                   " ms and loaded into the session as model " + std::to_string(landed) + " (" +
                   std::to_string(asset->skeleton.bones.size()) + " bones, " + std::to_string(asset->vertices.size()) +
                   " vertices); where it came from is written on the model's own record");
    return true;
}

//   别的路径不装第二遍。模型没落成时调用者把这一份退回去，于是对不上什么都没写。
bool TimelineSession::install_the_graph_the_request_named(std::size_t model, std::string *error) {
    if (error != nullptr)
        error->clear();
    if (the_graph_file_this_load_names_.empty())
        return true;
    const std::string file = the_graph_file_this_load_names_;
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
    the_graph_file_this_load_names_.clear();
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
    if (model >= edit_.models()) {
        if (error != nullptr)
            *error = "this session holds " + std::to_string(edit_.models()) +
                     " model instance(s) and the motion was asked for model " + std::to_string(model) +
                     " (there is no such instance to hang it on)";
        return false;
    }
    const ModelAsset *asset = asset_of(model);
    if (asset == nullptr) {
        if (error != nullptr)
            *error = "the model " + std::to_string(model) + " of this session has no asset this session parsed";
        return false;
    }
    //   Read aside first: a bad file fails here and the action this session holds is not touched.
    Motion loaded_motion;
    Motion camera_motion;
    std::vector<LoadWarning> motion_warnings;
    MotionLoadStats stats;
    std::string read_error;
    if (!load_motion_file(path, *asset, loaded_motion, camera_motion, &motion_warnings, read_error, &stats)) {
        if (error != nullptr)
            *error = read_error;
        return false;
    }

    MotionWrite write;
    write.model = model;
    write.motion = the_value_of_a_loaded_motion(loaded_motion);
    write.motion_source = path;
    EditDelta delta;
    std::string problem;
    const EditData next = write_the_motion(edit_, write, &delta, &problem);
    if (!problem.empty()) {
        if (error != nullptr)
            *error = problem;
        return false;
    }
    take_the_edit(next, delta);
    for (const LoadWarning &warning : motion_warnings)
        log_.push_back("[WARN] " + warning.code + ": " + warning.message);

    {
        std::vector<std::uint8_t> source_bytes;
        std::string source_error;
        //   The reproduction judges whether this file can be written back as it is, and one VMD carries both halves:
        //   it therefore uses the camera half that was just read, not the session's camera track (this door does not
        //   touch it, and it may come from another action).
        if (nanoem_support::read_binary_file(path, source_bytes, source_error)) {
            const ModelValue *landed = edit_.model_at(model);
            const MotionReproduction reproduction =
                reproduce_motion(landed->motion(), asset->name, camera_motion.camera_keyframes, source_bytes);
            carrier_.checked = true;
            carrier_.ok = reproduction.ok;
            carrier_.error = reproduction.error;
            carrier_.matches_source = reproduction.matches_source;
            carrier_.reencoded_bytes = reproduction.bytes.size();
            carrier_.source_bytes = source_bytes.size();
            carrier_.first_difference = reproduction.first_difference;
            for (const std::string &text : reproduction.warnings)
                log_.push_back("[WARN] vmd: " + text);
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
    meta_.end_frame = static_cast<int>(timeline_end());
    const MotionValue *landed = edit_.motion_of(model);
    const std::size_t camera_keys = camera_motion.camera_keyframes.size();
    if (installed != nullptr) {
        installed->bone_keys = landed->bone_keyframe_count();
        installed->morph_keys = landed->morph_keyframe_count();
        installed->camera_keys_left_out = camera_keys;
    }
    log_.push_back(
        "[INFO] timeline: motion '" + path + "' parsed in " + std::to_string(stats.total_ms()) +
        " ms and loaded into model " + std::to_string(model) + " (bone keys " +
        std::to_string(landed->bone_keyframe_count()) + " / morph keys " +
        std::to_string(landed->morph_keyframe_count()) + "; the " + std::to_string(camera_keys) +
        " camera key(s) of the file were NOT loaded - the camera track belongs to the session and this door does not"
        " touch it); the other model instances keep their own motion; live end " +
        std::to_string(range.timeline_end_before) + " -> " + std::to_string(range.timeline_end_after));
    return true;
}

bool TimelineSession::load_camera_track(const std::string &path, CameraTrackInstall *installed, std::string *error) {
    if (error != nullptr)
        error->clear();
    if (installed != nullptr)
        *installed = CameraTrackInstall{};
    //   Read aside first: a bad file fails here and the session's camera track is not touched.
    ModelAsset no_model;
    Motion loaded_motion;
    Motion camera_motion;
    std::vector<LoadWarning> motion_warnings;
    MotionLoadStats stats;
    std::string read_error;
    if (!load_motion_file(path, no_model, loaded_motion, camera_motion, &motion_warnings, read_error, &stats)) {
        if (error != nullptr)
            *error = read_error;
        return false;
    }
    const std::size_t bone_keys = loaded_motion.bone_keyframe_count();
    const std::size_t morph_keys = loaded_motion.morph_keyframe_count();
    const PersistentVector<CameraKeyframe> keys =
        PersistentVector<CameraKeyframe>::from_a_sequence(camera_motion.camera_keyframes);
    EditDelta camera_delta;
    CameraTrackWrite camera_write;
    camera_write.keys = keys;
    camera_write.source = keys.empty() ? std::string() : ("camera(" + path + ")");
    take_the_edit(write_the_camera_track(edit_, camera_write, &camera_delta), camera_delta);
    meta_.camera_track_source = edit_.camera_source();
    meta_.camera_keyframes = edit_.camera_keys().size();
    meta_.end_frame = static_cast<int>(timeline_end());
    for (const LoadWarning &warning : motion_warnings)
        log_.push_back("[WARN] " + warning.code + ": " + warning.message);
    if (installed != nullptr) {
        installed->camera_keys = edit_.camera_keys().size();
        installed->bone_keys_left_out = bone_keys;
        installed->morph_keys_left_out = morph_keys;
    }
    log_.push_back(
        "[INFO] timeline: camera track '" + path + "' parsed in " + std::to_string(stats.total_ms()) +
        " ms and loaded into the SESSION (camera keys " + std::to_string(edit_.camera_keys().size()) +
        " of the file landed on the session's camera track; the " + std::to_string(bone_keys) + " bone key(s) and " +
        std::to_string(morph_keys) +
        " morph key(s) of the file were NOT loaded - a bone and a morph belong to one model instance, and this door"
        " touches no model at all; the viewport and the pick both sample the session track)");
    return true;
}

std::size_t TimelineSession::bone_keys() const {
    std::size_t keys = 0;
    for (std::size_t model = 0; model < edit_.models(); model++) {
        const MotionValue *motion = edit_.motion_of(model);
        if (motion != nullptr)
            keys += motion->bone_keyframe_count();
    }
    return keys;
}

std::size_t TimelineSession::morph_keys() const {
    std::size_t keys = 0;
    for (std::size_t model = 0; model < edit_.models(); model++) {
        const MotionValue *motion = edit_.motion_of(model);
        if (motion != nullptr)
            keys += motion->morph_keyframe_count();
    }
    return keys;
}

bool TimelineSession::switch_profile(const std::string &profile, std::string *error) {
    if (error != nullptr)
        error->clear();
    if (evaluator_ == nullptr) {
        if (error != nullptr)
            *error = "this timeline session was never opened - there is no profile to switch";
        return false;
    }
    //   The request this switch is: an empty project that starts from the document's own cells (the span with its
    //   pinned end, the frame cache switch, the aspect and the gravity) and from the two cells this run was opened
    //   with (its preview and its time base), on the profile this call names.
    TimelineRequest request;
    request.empty_project = true;
    request.profile = profile;
    request.substeps = 0;
    request.start_frame = static_cast<int>(edit_.start_frame());
    request.end_frame = static_cast<int>(timeline_end());
    request.end_pinned = edit_.project().timeline().end_pinned();
    request.frame_cache = edit_.project().session().frame_cache;
    request.camera_aspect = edit_.project().viewport().camera_aspect;
    request.preview = meta_.preview;
    request.time_base = meta_.time_base;
    //   The document this switch leaves behind is the one it was opened on: the fresh session starts from this
    //   document's gravity cell and replaces it only when the new profile declares another one.
    request.gravity = edit_.project().gravity();
    std::string fresh_error;
    TimelineSession fresh(derived_);
    if (!fresh.open(request, &fresh_error)) {
        if (error != nullptr)
            *error = fresh_error;
        return false;
    }

    meta_.profile_request = fresh.meta_.profile_request;
    meta_.profile = fresh.meta_.profile;
    meta_.profile_origin = fresh.meta_.profile_origin;
    meta_.profile_handover = fresh.meta_.profile_handover;
    meta_.profile_sha256 = fresh.meta_.profile_sha256;
    meta_.substeps = fresh.meta_.substeps;
    meta_.step_seconds = fresh.meta_.step_seconds;
    meta_.physics_advanced = fresh.meta_.physics_advanced;
    world_profile_ = fresh.world_profile_;
    evaluator_ = std::move(fresh.evaluator_);
    //   The fresh session landed on one gravity (the one its profile declares, or the one this document already
    //   carried); that value is this document's cell from here on, so replacing it is one write gate, one cell and
    //   one step -- and no step at all when it is the value the document carries. The world that was just moved in
    //   runs on that same value: one undo moves the cell, and the world follows it on the next read.
    const Vec3 landed_gravity = fresh.edit_.project().gravity();
    bool the_gravity_landed = false;
    {
        EditGesture gesture(undo_stack_, edit_, "switch-profile");
        EditDelta written;
        EditData landed = write_the_project(edit_, the_project_with_gravity(edit_.project(), landed_gravity), &written);
        the_gravity_landed = written.project.before != written.project.after;
        if (the_gravity_landed)
            take_the_edit(std::move(landed), written);
    }
    const std::string gravity_text =
        reading_text(landed_gravity.x) + "/" + reading_text(landed_gravity.y) + "/" + reading_text(landed_gravity.z);
    log_.push_back(the_gravity_landed
                       ? "[INFO] timeline: the profile '" + meta_.profile + "' brought the gravity " + gravity_text +
                             ": it was imported into the document's gravity cell (one cell, one step) and the world"
                             " runs on that value from here"
                       : "[INFO] timeline: the document's gravity stays " + gravity_text +
                             " (this profile brought no other gravity): no cell moved and no step landed");

    begin_a_new_session_generation();
    evaluations_ = 0;
    cache_hits_ = 0;
    cache_misses_ = 0;
    derived_.world_ledger = WorldLedger{};
    edit_records_written_ = 0;
    derived_.frames.clear();
    derived_.records.clear();
    //   旧的求值器连同它的候选姿态一起走了，手势本身还在（它属于那一条拖动，不属于某一个 profile）。
    the_resident_state_holds_this_version();
    apply_seed_preroll(the_start_point_of_the_preview());
    log_.push_back(
        "[INFO] timeline: the profile switched to '" + meta_.profile + "' in place: the " +
        std::to_string(edit_.models()) +
        " model instance(s), their motions, their identities, the scene order and the selection were not touched;"
        " the undo stack stands at depth " +
        std::to_string(undo_stack_.depth()) + ", cursor " + std::to_string(undo_stack_.cursor()) +
        " (the profile is the evaluator and the stepper, not the scene; the gravity this profile declares is"
        " imported into the document's gravity cell -- one cell, one step when it is not the one the document"
        " already carried, and none when it is)");
    return true;
}

SceneCamera TimelineSession::camera_at(FrameIndex frame) const {
    if (the_view_is_attached() || !view_.editor_camera().active)
        return scene_camera_only(frame);
    SceneCamera out;
    out.camera = editor_camera_parameters(view_.editor_camera(), frame);
    out.from_track = false;
    out.source = "editor-camera";
    return out;
}

void TimelineSession::hand_the_view_back_to_the_editor_camera() {
    const FrameIndex frame = static_cast<FrameIndex>(view_.cursor() >= 0 ? view_.cursor() : meta_.start_frame);
    EditorCamera editor = editor_camera_from(scene_camera_only(frame).camera);
    editor.active = true;
    take_the_view(write_the_framing_handed_back(view_, editor));
}

std::string TimelineSession::camera_matrix_sha256(FrameIndex frame, float aspect) const {
    const SceneCamera camera = camera_at(frame);
    const CameraViewProjection matrices = camera_view_projection(camera.camera, aspect);
    const std::string *held = derived_.readings.the_camera_digest_for(aspect, matrices);
    if (held != nullptr)
        return *held;
    derived_.readings.note_the_camera_digest(aspect, matrices, scene_camera_matrix_sha256(camera.camera, aspect));
    return *derived_.readings.the_camera_digest_for(aspect, matrices);
}

long long TimelineSession::world_steps() const { return the_world() != nullptr ? the_world()->readings().steps : 0; }

//   手势覆盖期间这一帧的字节不是帧号的函数（候选姿态只活在那一拍里）：缓存不替它作答，这一份
//   "这一帧的记号"的记事本也一样 —— 否则一次播放中的拖动会把候选姿态的姿态水印记成那一帧的。两个
//   写点（换到这一帧、把这一帧重新发布一遍）共用这一处。
void TimelineSession::note_the_frame_as_reached(FrameIndex frame, const TimelineFrameIdentity &identity,
                                                const std::string &pose_sha256, bool physics_advanced) {
    if (view_.gesture().holds())
        return;
    TimelineFrameState state;
    state.present = true;
    state.frame = frame;
    state.identity = identity;
    state.pose_sha256 = pose_sha256;
    state.physics_advanced = physics_advanced;
    derived_.records[frame] = state;
}

TimelineFrameState TimelineSession::frame_state(FrameIndex frame) const {
    TimelineFrameState state;
    state.frame = frame;
    if (edit_.project().session().frame_cache) {
        const FrameCacheEntry *cached = derived_.frames.find(static_cast<FrameIndex>(frame));
        if (cached != nullptr &&
            the_entry_still_answers(*cached, the_frame_cache_beat_key(frame), the_world_results_are_old()))
            return cached->state;
    }
    //   一条记名只在它记的是手上这份值的那一帧时还算答案：键是那份值的身份，帧号只是查它走的那条路。
    const auto seen = derived_.records.find(frame);
    if (seen != derived_.records.end() && seen->second.identity.edit_version == edit_.identity() &&
        seen->second.identity.sequence == session_sequence_)
        return seen->second;
    return state;
}

bool TimelineSession::frame_in_live_range(FrameIndex frame) const {
    return frame >= edit_.start_frame() && frame <= timeline_end();
}

std::string TimelineSession::out_of_range_text(FrameIndex frame) const {
    return "[FAIL] timeline: frame " + std::to_string(frame) + " is not in [start, end] = [" +
           std::to_string(edit_.start_frame()) + ", " + std::to_string(timeline_end()) +
           "] (the timeline has only this segment; an out-of-range scrub must not be silently clamped. The end here is the LIVE range:"
           " the load record is " +
           std::to_string(meta_.end_frame) + ", and the two differ after an edit)";
}

const TimelineFrameSample &TimelineSession::go_to(FrameIndex frame, WorldStartPoint world_start) {
    //   这一次查询的诊断读数：世界走了几拍、是不是命中、花了多久。它不是答案的一段，答案里没有它。
    const std::chrono::steady_clock::time_point the_query_started = std::chrono::steady_clock::now();
    struct TheQueryIsTimed {
        WorldLedger &ledger;
        std::chrono::steady_clock::time_point started;
        ~TheQueryIsTimed() {
            ledger.elapsed_ms =
                std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - started).count();
        }
    } the_query_is_timed{derived_.world_ledger, the_query_started};
    derived_.world_ledger.hit = false;
    derived_.world_ledger.substeps = 0;
    scratch_ = TimelineFrameSample{};
    TimelineFrameSample &sample = scratch_;
    sample.frame = frame;
    sample.kind = "scrub";
    sample.identity = frame_identity_cells(frame);
    sample.time = frame_time(frame);
    sample.seconds_text = frame_time_seconds_text(frame, meta_.time_base);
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
    stand_on(frame);

    const std::string edit_identity = frame_identity(frame);
    const FrameCacheBeatKey beat = the_frame_cache_beat_key(frame);
    //   导出那一套（从起始帧连续跑到这一帧）是这张缓存唯一答得起的那一种问：实时那一套的字节是这一份世界的路径
    //   给的，不是帧号的函数。
    const bool the_export_rule = world_start == WorldStartPoint::StartFrame;
    //   手势覆盖期间这一帧的字节不是帧号的函数（候选姿态只活在这一条手势里）：缓存不许替它作答。
    const bool cache_in_play = edit_.project().session().frame_cache && the_export_rule && !view_.gesture().holds();
    if (cache_in_play) {
        const int key = static_cast<int>(frame);
        sample.cache_key_frame = static_cast<FrameIndex>(key);
        const FrameCacheEntry *found = derived_.frames.find(static_cast<FrameIndex>(key));
        //   一条缓存只在它还答得起这一帧时才算命中：身份（编辑版本、会话、起始帧）还是今天这一个、世界的
        //   结果不陈旧、并且它真的带着这一帧的姿态与蒙皮。陈旧的那一条不是命中，是"这一帧要重算"。
        const bool answers = found != nullptr && the_entry_still_answers(*found, beat, the_world_results_are_old());
        const bool held_the_frame = answers && hold_the_cached_frame(*found);
        derived_.note_a_frame_query(held_the_frame);
        if (held_the_frame) {
            sample.cache = kCacheHit;
            sample.frames.pose_sha256 = found->state.pose_sha256;
            sample.physics_advanced = found->state.physics_advanced;
            sample.cached_frame = found->state.frame;
            sample.cached_identity = found->state.identity.text();
            sample.edit_identity = edit_identity;
            sample.phys_world_frame = world_readings().world_frame;
            sample.world_frame_after = world_readings().world_frame;
            name_the_world_account(sample);
            //   命中就是世界一步都不走：这一问的答案在那一条里，世界没有被叫醒。
            derived_.world_ledger.hit = true;
            derived_.world_ledger.substeps = 0;
            cache_hits_++;
            derived_.frames.note_the_models_it_answered(*found, beat);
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
            log_.push_back("[INFO] timeline: frame=" + std::to_string(frame) + " cache=hit key=" + std::to_string(key) +
                           " (it records the data of frame " + std::to_string(found->state.frame) +
                           ") the world was not woken (no substep was taken)" +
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
    if (!seek_world(frame, world_start, &sample)) {
        sample.evaluations = evaluations_;
        return sample;
    }
    sample.evaluations = evaluations_;
    name_the_world_account(sample);
    //   这一拍之后求值器的结果集有几份：0 份模型的场景上它是 0，而这与"这一拍没有求值"（evaluations 不长）不同。
    sample.results = evaluator_->results().size();
    const bool recomputed = evaluations_ != evaluations_before_the_seek || !sample.frames.pose_sha256.empty();
    if (recomputed) {
        PhaseTimer timer(Phase::EvaluationReplay);
        //   这一帧的记号只有两样：身份（帧号、起始帧、预览、内容序号、编辑版本、骨数/顶点数）与姿态水印。
        //   全模型内容摘要不在这里算 —— 它只在有人点名时才算（named_frame_digest）。
        sample.frames.pose_sha256 = pose_watermark();
        sample.frames.physics_advanced = the_world() != nullptr && the_world()->last_frame_advanced();
        //   同一帧第二次到达必须交出同一份字节：这条自证由姿态水印回答（身份答不了"字节一样没有"）。
        //   只在世界从起始帧重建、并且这一趟点名要这些检查时判 —— 实时预览不重放历史，那一臂本来就会不同。
        const auto seen = derived_.records.find(frame);
        if (named_frame_checks_ && the_export_rule && seen != derived_.records.end() &&
            seen->second.identity.edit_version == edit_.identity() &&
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
                   " content_digests=" + std::to_string(content_digests_computed()) +
                   " evaluations=" + std::to_string(evaluations_));
    return sample;
}

const TimelineFrameSample &TimelineSession::advance() {
    //   节拍走的那一格：播放把游标往前推一格，与别的移动帧一样丢掉一条手势覆盖 —— 播放中起不了手势，所以那
    //   条覆盖只属于开播之前的那一条拖动。
    if (view_.cursor() < 0)
        return go_to(edit_.start_frame(), the_start_point_of_the_preview());
    const FrameIndex next = static_cast<FrameIndex>(view_.cursor() + 1);
    if (next > timeline_end()) {
        scratch_ = TimelineFrameSample{};
        scratch_.frame = next;
        scratch_.kind = "play";
        scratch_.cache = kCacheNone;
        last_error_ =
            "[FAIL] timeline: play went past the last frame (frame " + std::to_string(next) +
            " > end=" + std::to_string(timeline_end()) +
            "): playing to the end MUST PAUSE, it must not continue (nor wrap). The end here is the LIVE range"
            " (Scene::timeline.end); the load record is " +
            std::to_string(meta_.end_frame) +
            ", and the two differ after an edit (the play range follows the live range)";
        log_.push_back(last_error_);
        return scratch_;
    }
    go_to(next, the_start_point_of_the_preview());
    scratch_.kind = "play";
    return scratch_;
}

}
}
