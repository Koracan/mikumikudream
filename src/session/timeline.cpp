//
#include "session/timeline.h"

#include "core/physics_stepper.h"
#include "eval/motion_edit.h"
#include "eval/vmd_draft.h"
#include "session/digest_sources.h"   // 点名要一份编辑数据摘要（经摘要算子：本仓唯一按请求算内容摘要的地方）
#include "session/phase_ledger.h"   // 分相累计（谁会出现在读数里由那八个相位名说完）
#include "io/json_writer.h"
#include "io/nanoem_support.h"   // io::read_binary_file（读源动作的**原始字节**：自检的判据那一半）
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "physics/physics_inputs.h"
#include "physics/physics_profile.h"
#include "physics/physics_stepper_factory.h"
#include "report/manifest.h"   // profile_source_sha256：会话交给导出的那个摘要只有这一处实现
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

//: profile == "none"（空步进器）那一路没有 profile 可以拿默认：N 只是记账（一个子步都不会走），
//: 所以沿用仓库既有的 2。它**不是**物理离散化的默认值，别把它抄到有 profile 的路上。
constexpr int kSubstepsWithoutPhysics = 2;
}  // namespace

namespace timeline_detail {

// 路径按 UTF-8 走 u8path：非 ASCII 路径在 Windows 上也要能开。
bool write_binary_file(const std::string &path, const void *data, std::size_t size, std::string *error) {
    std::error_code ec;
    const std::filesystem::path fs_path = std::filesystem::u8path(path);
    std::ofstream stream(fs_path, std::ios::binary | std::ios::trunc);
    if (!stream) {
        if (error != nullptr) *error = "cannot open the output file '" + path + "' (cannot write into it)";
        return false;
    }
    if (size != 0) stream.write(static_cast<const char *>(data), static_cast<std::streamsize>(size));
    stream.flush();
    if (!stream) {
        if (error != nullptr) *error = "writing '" + path + "' failed (disk full / read-only?)";
        return false;
    }
    return true;
}
}  // namespace timeline_detail


FrameTime frame_time(FrameIndex frame) {
    FrameTime time;
    time.numerator = static_cast<long long>(frame);
    time.denominator = kTimelineFPS;
    return time;
}

// 机读的十进制文本：%.17g 是 double 逐位往返的最大十进制位数。探针、dump 与日志里的**读数**都走这一条
// 路 —— 读数丢精度就是把读数改成了"给人看的文本"（判据按精确值读，会当场红）。
std::string reading_text(double value) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.17g", value);
    return buffer;
}

// 显示用的十进制文本：给人看的一位小数。**只有界面那条路用它**；上面那条读数路上一处都不许有它。
std::string display_text(double value) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.1f", value);
    return buffer;
}

// 帧号 -> 秒：这里是**唯一**一处把帧号变成那个数的地方（两种时间基准都在这一处）。
double frame_time_seconds_value(FrameIndex frame, const std::string &time_base) {
    if (time_base == kTimeBaseFloat) {
        // 测试注入：按「每帧 += 1/fps」累加 —— 它会漂移，正是「帧号 -> 时刻不许依赖浮点 fps」要抓的东西。
        const double step = 1.0 / static_cast<double>(kTimelineFPS);
        double seconds = 0.0;
        for (FrameIndex f = 0; f < frame; f++) seconds += step;
        return seconds;
    }
    const FrameTime time = frame_time(frame);
    return static_cast<double>(time.numerator) / static_cast<double>(time.denominator);
}

// 机读文本：帧号 -> 秒 -> 逐位往返的十进制。界面要显示这一个数时自己走 display_text 去格式化，
// 值仍然出自上面那**一个**函数（一处算值、两处格式化）。
std::string frame_time_seconds_text(FrameIndex frame, const std::string &time_base) {
    return reading_text(frame_time_seconds_value(frame, time_base));
}

//   到点时刻由拍号直接算出来：一个乘法，锚是唯一的加数 —— 第 k 拍在任何时候都从锚重新算，
//   绝不"上一拍 + 一格"（那样每一拍的取整误差会攒成系统项）。
std::int64_t beat_due_ns(std::int64_t anchor_ns, std::int64_t ordinal) {
    return anchor_ns + ordinal * kBeatPeriodNs;
}

//   把日程化成毫秒只有这一个动作：四舍五入。下限 1ms —— 定时器收 0ms 是"能跑就跑"，
//   那会让欠账以连发的形式还回去。
int beat_interval_ms(std::int64_t due_ns, std::int64_t now_ns) {
    const std::int64_t rounded = (due_ns - now_ns + kBeatNsPerMs / 2) / kBeatNsPerMs;
    return static_cast<int>(rounded < 1 ? 1 : rounded);
}

int beat_schedule_lag_ms(std::int64_t now_ns, std::int64_t due_ns) {
    const std::int64_t late_ns = now_ns - due_ns;
    return late_ns <= 0 ? 0 : static_cast<int>(late_ns / kBeatNsPerMs);
}

//   四位小数：这一格是给人读的读数（判据按它取值），不是算术的一部分 —— 算术全在纳秒上。
std::string nominal_beat_period_ms_text() {
    char buffer[32];
    std::snprintf(buffer, sizeof(buffer), "%.4f", static_cast<double>(kBeatPeriodNs) / 1000000.0);
    return std::string(buffer);
}


TimelineSession::TimelineSession() = default;
TimelineSession::~TimelineSession() = default;

// 警告的**名字**是一份集合：拿它判「某条警告在不在」就不会去匹配那句话的措辞。
std::vector<std::string> TimelineSession::warn_codes() const {
    std::vector<std::string> codes;
    codes.reserve(warned_.size());
    for (const auto &entry : warned_) {
        if (entry.second) codes.push_back(entry.first);
    }
    return codes;
}

void TimelineSession::note_warning(const std::string &code, const std::string &message) {
    if (warned_.insert(std::make_pair(code, true)).second) {
        log_.push_back("[WARN] timeline: " + message);
    }
}

bool TimelineSession::open(const TimelineRequest &request, std::string *error) {
    request_ = request;
    //   装载过几次是身份那一格的成分：同一个会话对象被重新装载之后，编辑数据是**另一份**。
    session_sequence_++;
    meta_ = TimelineRun{};
    // 这一次装载会把 scene_ 与图整个换掉（下面那些 push_back / 赋值）⇒ 之前算过的摘要说的不是现在这份数据。
    note_edit_data_may_have_changed();
    undo_stack_.clear();
    ik_graph_ = IkConstraintGraph{};
    has_ik_graph_ = false;
    project_ = ProjectDocument{};
    project_record_end_ = 0;
    // 换会话（重建 / 打开另一个工程）时编辑器相机也重新来：它是「看的方式」、不跨会话，否则会带着上一个会话的视角漂过去。
    editor_camera_ = EditorCamera{};
    editor_camera_.active = false;
    ik_graph_source_.clear();
    meta_.model_path = request.model_path;
    meta_.motion_path = request.motion_path;
    meta_.start_frame = request.start_frame;
    meta_.frame_cache = request.frame_cache;
    meta_.fps = kTimelineFPS;
    meta_.cache_corrupt = request.cache_corrupt.empty() ? std::string("none") : request.cache_corrupt;
    meta_.time_base = request.time_base.empty() ? std::string(kTimeBaseInteger) : request.time_base;
    meta_.write_edit = request.write_edit_frame >= 0 ? std::to_string(request.write_edit_frame)
                                                     : std::string("none");
    meta_.camera_aspect = request.camera_aspect;

    const auto fail = [&](const std::string &message) {
        last_error_ = message;
        meta_.log.push_back("[FAIL] " + message);
        if (error != nullptr) *error = message;
        return false;
    };

    //   世界的起点在**这里**判一次（整个程序里唯一一处比较预览名字的地方），之后这个会话只读那个答案：
    //   回溯那一支、编辑之后那一支、以及帧缓存的取舍问的都是同一个 world_starts_over()。
    //   不认识的名字**不**退回缺省 —— 拼错一个字母就静默按导出预览跑，会让调用方以为自己读的是实时预览。
    //   世界的起点：由名字判一次，答案交给策略持用（它也是三条重建判定的第一处输入）。
    //   不认识的名字**不**退回缺省 —— 拼错一个字母就静默按导出预览跑，会让调用方以为自己读的是实时预览。
    WorldStartPoint requested_start = WorldStartPoint::StartFrame;
    if (!world_start_point_for(request.preview, &requested_start)) {
        return fail(std::string("--preview '") + request.preview + "' is not one of '" + kPreviewExport +
                    "' / '" + kPreviewRealTime + "': the world would silently start from the wrong place, so it is"
                    " refused by name and no session is created");
    }
    meta_.preview = request.preview;
    world_policy_ = ExportWorldPolicy(requested_start);
    meta_.world_start = world_start_point_text(world_policy_.start());
    meta_.log.push_back(
        "[INFO] timeline: preview '" + request.preview + "' -> the world starts from " + meta_.world_start +
        (world_starts_over()
             ? " (a scrub that goes backwards rebuilds the world from the start frame and re-runs continuously to the target;"
               " the bytes of a frame are a function of the frame number alone, so the frame cache may answer for it)"
             : " (a scrub never resets the world: it keeps the state it has, and only the target frame is evaluated;"
               " the frame cache is not consulted, because the bytes of a frame are no longer a function of its number alone)"));

    if (request.model_path.empty() && request.project_load_path.empty()) {
        return fail("the timeline needs --model <pmx>: the bone/vertex digests come from the evaluator's own skinning result, and without a model there is no data"
        " (or open a session from a project file with --project-load <file.json>)");
    }
    if (request.start_frame < 0) {
        return fail("--start must not be negative (the timeline is integer frames, the start frame " +
                    std::to_string(request.start_frame) + ")");
    }

    ModelInstance model;
    LoadStats load_stats;
    std::string load_error;
    long long motion_frames = 0;
    if (!request.project_load_path.empty()) {
        // 工程文件那条路不读源 VMD（动作内嵌在文件里，只存一个路径就会丢工作）：模型引用按相对工程文件的路径解析。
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
        if (project_.models.size() > 1) {
            return fail("the project file has " + std::to_string(project_.models.size()) +
                        " model instances: multiple instances are out of scope here (the session is single-instance, ctx.active_model is always 0)"
                        "- loading is refused rather than silently using only the first one");
        }
        if (project_.fps != kTimelineFPS) {
            return fail("the timeline.fps= of the project file " + std::to_string(project_.fps) +
                        " does not match the time base of this program " + std::to_string(kTimelineFPS) +
                        ": there is one single implementation of frame number -> time, so interpreting these frame numbers by another fps is refused");
        }
        // 会话选项来自文件；唯一例外是调用方点名的 profile 覆盖（窗口的「物理预览」开关）：非空时 profile 用它、substeps 用本次运行带来的那一个。
        const bool profile_overridden = !request.profile_override.empty();
        request_.profile = profile_overridden ? request.profile_override : project_.session.profile;
        request_.substeps = profile_overridden ? request.substeps : project_.session.substeps;
        request_.frame_cache = project_.session.frame_cache;
        request_.camera_aspect = project_.viewport.camera_aspect;
        request_.start_frame = project_.start_frame;
        meta_.frame_cache = request_.frame_cache;
        meta_.camera_aspect = request_.camera_aspect;
        meta_.start_frame = request_.start_frame;
        const std::string model_path =
            project_resolve_reference(request.project_load_path, project_.models[0].reference);
        std::string model_error;
        if (!load_model_file(model_path, model, model_error, &load_stats)) {
            return fail("the project file '" + request.project_load_path + " of the model reference '" +
                        project_.models[0].reference + "' (resolved to '" + model_path + "') cannot be read:" +
                        model_error);
        }
        model.transform = project_.models[0].transform;
        model.motion = project_.models[0].motion;   // 编辑后的动作**本身**（内嵌，不是路径）
        scene_.models.push_back(model);
        scene_.camera_keyframes = project_.scene_camera_keys;
        scene_.objects = project_.objects;
        scene_.physics.gravity = project_.gravity;
        camera_source_ = project_.models[0].motion_source.empty()
                             ? std::string()
                             : ("project(" + project_.models[0].motion_source + ")");
        meta_.camera_track_source = camera_source_;
        meta_.camera_keyframes = scene_.camera_keyframes.size();
        motion_frames = project_.end_record;
        project_record_end_ = project_.end_record;
        meta_.log.push_back("[INFO] timeline: project file '" + request.project_load_path + "' loaded: format=" +
                            project_.format + "; model reference='" + project_.models[0].reference +
                            "' (resolved to '" + model_path + "'); the motion is EMBEDDED: bone keys " +
                            std::to_string(scene_.models[0].motion.bone_keyframe_count()) + " / morph keys " +
                            std::to_string(scene_.models[0].motion.morph_keyframe_count()) + " / camera keys " +
                            std::to_string(scene_.camera_keyframes.size()) +
                            "; the load record in the file end=" + std::to_string(project_.end_record) + " end_live=" +
                            std::to_string(project_.end_live) + " (the end frame is a DERIVED quantity: recomputed from the keys after loading)");
        // 引用的源动作解析得到才自检：拿不到就是「没有结论」，**不是**「通过了」。
        if (!project_.models[0].motion_source.empty()) {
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
                for (const std::string &text : reproduction.warnings) meta_.log.push_back("[WARN] vmd: " + text);
                if (!reproduction.ok) {
                    meta_.log.push_back("[WARN] motion_edit.carrier: the carrier self-check cannot run to the end (re-encoding failed:" +
                                        reproduction.error +
                                        ") => whether this motion reproduces byte for byte has NO VERDICT (the write-back says so too)");
                } else if (reproduction.matches_source) {
                    meta_.log.push_back("[INFO] " + carrier_identical_text(carrier_));
                } else {
                    meta_.log.push_back("[WARN] " + carrier_not_reproducible_text(carrier_));
                    meta_.log.push_back("[WARN] timeline: this verdict from loading stays in the session (carrier); the write-back path"
                    " says it again verbatim - the GUI does NOT refuse to save: destroying what the user just did is worse than a few"
                    " bytes changing while saying so clearly (the CLI motion_set_key does refuse on the same file, that is a deliberate"
                    " difference; the naming on the GUI side is produced by"
                    " carrier_not_reproducible_text() in src/session/edit_seam.h). What is compared here is the SOURCE MOTION FILE,"
                                        " and the motion embedded in the project file is that source AFTER the edits");
                }
            } else {
                carrier_.unchecked_reason =
                    "the source motion reference motion_source='" + project_.models[0].motion_source + "' cannot be read (" +
                    source_error + "): it is only a DIAGNOSTIC reference (the motion itself is embedded in the project file and loading is unaffected)," +
                    " the reproducibility of the carrier has NO VERDICT (it is not passed)";
                meta_.log.push_back("[WARN] motion_edit.carrier: " + carrier_.unchecked_reason);
            }
        } else {
            carrier_.unchecked_reason =
                "the project file records no source motion reference (motion_source is empty) => the carrier self-check has NO VERDICT (it is not passed)";
            meta_.log.push_back("[INFO] timeline: " + carrier_.unchecked_reason);
        }
    } else {
        if (!load_model_file(request.model_path, model, load_error, &load_stats)) {
            return fail("cannot read model '" + request.model_path + "':" + load_error);
        }
        scene_.models.push_back(model);
    }

    if (request.project_load_path.empty() && !request.motion_path.empty()) {
        Motion camera_motion;
        MotionLoadStats motion_stats;
        std::string motion_error;
        if (!load_motion_file(request.motion_path, scene_.models[0], camera_motion, motion_error,
                              &motion_stats)) {
            return fail("cannot read motion '" + request.motion_path + "':" + motion_error);
        }
        motion_frames = static_cast<long long>(scene_.models[0].motion.max_frame);
        // 相机轨属场景、不属模型实例：模型动作里不该有相机帧是 MMD 的用法约定，相机是场景的。
        scene_.camera_keyframes = camera_motion.camera_keyframes;
        camera_source_ = scene_.camera_keyframes.empty()
                             ? std::string()
                             : ("motion(" + request.motion_path + ")");
        meta_.camera_track_source = camera_source_;
        meta_.camera_keyframes = scene_.camera_keyframes.size();
        meta_.log.push_back("[INFO] timeline: motion '" + request.motion_path + "' parsed in " +
                            std::to_string(motion_stats.total_ms()) + " ms | bone keyframes " +
                            std::to_string(scene_.models[0].motion.bone_keyframe_count()) +
                            " | morph keyframes " +
                            std::to_string(scene_.models[0].motion.morph_keyframe_count()) +
                            " | camera keyframes " + std::to_string(camera_motion.camera_keyframes.size()) +
                            " (the camera track goes into the SCENE (Scene::camera_keyframes); the viewport and the pick both sample it)");
        //
        // 与 CLI 的 execute 同一份实现（把读进来的内部动作重新编码，与源文件原始字节逐字节比）。
        // 为什么在装载时做：那是**源文件**的性质（内部表示装不装得下这份动作），与用户后来编辑了什么无关；之后写回时照着念。
        //
        // GUI 与 CLI 的有意差别：CLI 的 motion_set_key 不可复现时拒绝，GUI **不**拒绝保存 ——
        // 在 GUI 里把用户刚做的活弄没，比「几个字节变了、但说清楚了」更糟。
        {
            std::vector<std::uint8_t> source_bytes;
            std::string read_error;
            if (nanoem_support::read_binary_file(request.motion_path, source_bytes, read_error)) {
                const MotionReproduction reproduction = reproduce_motion(
                    scene_.models[0], camera_motion, source_bytes, UnkeyedPlacement::Anchored);
                carrier_.checked = true;
                carrier_.ok = reproduction.ok;
                carrier_.error = reproduction.error;
                carrier_.matches_source = reproduction.matches_source;
                carrier_.reencoded_bytes = reproduction.bytes.size();
                carrier_.source_bytes = source_bytes.size();
                carrier_.first_difference = reproduction.first_difference;
                for (const std::string &text : reproduction.warnings) {
                    meta_.log.push_back("[WARN] vmd: " + text);
                }
                if (!reproduction.ok) {
                    meta_.log.push_back("[WARN] motion_edit.carrier: the carrier self-check cannot run to the end (re-encoding failed:" +
                                        reproduction.error +
                                        ") => whether this motion reproduces byte for byte has NO VERDICT (the write-back says so too)");
                } else if (reproduction.matches_source) {
                    meta_.log.push_back("[INFO] " + carrier_identical_text(carrier_));
                } else {
                    meta_.log.push_back("[WARN] " + carrier_not_reproducible_text(carrier_));
                    meta_.log.push_back("[WARN] timeline: this verdict from loading stays in the session (carrier);"
                                        " the write-back path says it again verbatim - the GUI does NOT refuse to save: destroying what the user"
                                        " just did is worse than a few bytes changing while saying so clearly (the CLI motion_set_key does"
                                        " refuse on the same file, that is a deliberate difference; the naming on the GUI side is produced by "
                                        "carrier_not_reproducible_text() in src/session/edit_seam.h)");
                }
            } else {
                carrier_.unchecked_reason =
                    "the original bytes of the source motion cannot be read (" + read_error +
                    ") => the reproducibility of the carrier has NO VERDICT (it is not passed)";
                meta_.log.push_back("[WARN] motion_edit.carrier: " + carrier_.unchecked_reason);
            }
        }
        if (scene_.camera_keyframes.empty()) {
            meta_.log.push_back("[INFO] timeline: this motion has NOT ONE camera key => the session camera = "
                                "viewport_default_camera(frame) (source=vmd-key-defaults). This is not "
                                " a default camera that was read, it is no camera that was read (the same accounting as in the viewport work).");
        }
    } else if (request.project_load_path.empty()) {
        carrier_.unchecked_reason = "this session has no motion file (no --motion, and it was not loaded from a project file)"
                                    "=> the carrier self-check has NO VERDICT (it is not passed)";
        meta_.log.push_back("[INFO] timeline: " + carrier_.unchecked_reason);
    }
    for (const SceneWarning &warning : scene_.models[0].warnings) {
        meta_.log.push_back("[WARN] " + warning.code + ": " + warning.message);
    }

    const bool have_motion_record = !request.motion_path.empty() || !request.project_load_path.empty();
    const long long end_frame =
        request_.end_frame >= 0
            ? request_.end_frame
            : (have_motion_record
                   ? std::max<long long>(motion_frames, static_cast<long long>(request_.start_frame))
                   : static_cast<long long>(request_.start_frame));
    if (end_frame < request_.start_frame) {
        return fail("--end (" + std::to_string(end_frame) + ") is earlier than --start (" +
                    std::to_string(request_.start_frame) + ")");
    }
    meta_.end_frame = static_cast<int>(end_frame);
    meta_.start_frame = static_cast<int>(request_.start_frame);
    meta_.model_name = scene_.models[0].name;
    scene_.timeline.start = static_cast<FrameIndex>(request_.start_frame);
    scene_.timeline.end = static_cast<FrameIndex>(end_frame);
    scene_.timeline.fps = kTimelineFPS;
    // 装载工程文件之后末帧按「从键重算」处理：文件里的 end / end_live 只是装载记录，拿记录覆盖活值就等于让文件决定时间轴的长度。
    if (!request.project_load_path.empty()) {
        const FrameIndex live = true_max_key_frame();
        const FrameIndex record = static_cast<FrameIndex>(end_frame);
        scene_.models[0].motion.max_frame = live;
        scene_.timeline.end = live;
        meta_.log.push_back("[INFO] timeline: project file loaded: the end frame is a DERIVED quantity - the live value recomputed from the keys = " +
                            std::to_string(live) + "; the load record in the file end=" + std::to_string(record) +
                            " / end_live=" + std::to_string(project_.end_live) +
                            " (the two records are diagnostics only and must NOT overwrite the live value - two values side by side)");
    }

    meta_.log.push_back("[INFO] timeline: model '" + scene_.models[0].name + "' (" +
                        std::to_string(scene_.models[0].skeleton.bones.size()) + " bones, " +
                        std::to_string(scene_.models[0].vertices.size()) + " vertices) x 1 instance, "
                        "frames " + std::to_string(request_.start_frame) + ".." + std::to_string(end_frame) +
                        " (" + std::to_string(end_frame - request_.start_frame + 1) +
                        " frames), skin=SkeletonEvaluator::skin (read " +
                        std::to_string(load_stats.total_ms()) + " ms)");

    std::string profile_label = request_.profile;
    // 这一次模拟的世界输入（dt 的唯一来源）：profile 说的 frame_rate 与子步数 N 算出一个 step_seconds，
    // 求值器与记账（meta_.step_seconds）都从它拿 —— 谁都不许再自己算一遍 1/(30*N)。
    // N 没点名（request_.substeps <= 0）时取 **profile 自己的默认**：同一个具名 profile 在所有入口给出
    // 同一个离散化（profiles/stable.json 的 notes 自己写着换了 N 就不要指望逐帧一致），所以这里没有
    // 「GUI 的 2」这种常量。
    const int requested_substeps = request_.substeps;
    ResolvedPhysicsInputs inputs = resolve_physics_inputs_without_physics(
        requested_substeps > 0 ? requested_substeps : kSubstepsWithoutPhysics);
    if (request_.profile != "none") {
        PhysicsProfileLoad loaded = resolve_physics_profile(request_.profile);
        for (const std::string &line : loaded.log) meta_.log.push_back(line);
        if (!loaded.ok()) {
            std::string joined;
            for (const std::string &line : loaded.errors) {
                meta_.log.push_back("[FAIL] " + line);
                if (!joined.empty()) joined += " | ";
                joined += line;
            }
            return fail("the physics profile '" + request_.profile + "' cannot be used:" + joined);
        }
        const int substeps = requested_substeps > 0 ? requested_substeps : loaded.profile.substeps;
        if (!loaded.profile.allows_substeps(substeps)) {
            return fail("--substeps " + std::to_string(substeps) +
                        " is not allowed by the profile '" + loaded.profile.name + "' (allowed " +
                        loaded.profile.allowed_substeps_text() +
                        "): the substep count is part of the physical discretisation, and a value outside the allowed set of the"
                        " profile makes the result incomparable with anything recorded");
        }
        profile_label = loaded.profile.name;
        meta_.profile = loaded.profile.name;
        meta_.profile_origin = loaded.profile.origin_name();

        // **身份**（T05）：解析到的路径（内置默认没有路径 ⇒ 交本次请求的那个拼写）+ 那一份的来源摘要。
        // 只交名字就等于让导出**按名字重新解析一次** —— 同名的另一份文件会让"窗口里看见的"与"导出的"
        // 变成两个世界（实测：窗口用路径给的那一份，导出却按名字解析到另一份同名文件）。
        meta_.profile_handover = loaded.profile.is_named_file() ? loaded.profile.source_path : request_.profile;
        std::string profile_sha_error;
        meta_.profile_sha256 = profile_source_sha256(loaded.profile, &profile_sha_error);
        if (meta_.profile_sha256.empty()) {
            return fail("the physics profile '" + request_.profile + "': the source digest of it cannot be computed (" + profile_sha_error +
                        "): without a digest there is no identity and the export would degrade into resolving by name once again - refused, no session is created.");
        }
        // **有效重力**（T07）：重力是一件**世界输入**，由 ResolvedPhysicsInputs 持有。工程文件里那一格
        // 就是用户输入（装载过工程就听它的）；没有工程时才由 profile 提供默认值。
        // 为什么"工程优先"：那一格今天被求值覆写成"最后一次 profile 的重力"，于是它既不可信也不可编辑；
        // 只有让有效值真的从它来，它才是一个用户输入而不是一条没人读的记录。
        const Vec3 *gravity_override = from_project() ? &scene_.physics.gravity : nullptr;
        inputs = resolve_physics_inputs(loaded.profile, substeps, gravity_override);
        meta_.gravity = inputs.gravity;
        // 世界只认交给步进器的那一份 profile（步进器不碰 Scene），所以有效重力放进这份副本里。
        PhysicsProfile world_profile = loaded.profile;
        world_profile.gravity = inputs.gravity;
        if (!from_project()) {
            // 没有工程：把 profile 提供的默认值记进**工程状态**，因为存盘写的必须是"真的用过"的那一个
            // （有工程时这里什么都不做 —— 装载进来的那一格不许被求值改掉）。
            scene_.physics.gravity = inputs.gravity;
        }
        //   世界只认交给它的这一份 profile（重力与身份都在里面）。**世界从哪开始不交给它** ——
        //   那一条判定住在策略里（world_policy_），由策略读步进器交出来的读数判完再显式请求重建。
        world_profile_ = world_profile;
        owned_stepper_ = make_bullet_physics_stepper(world_profile);
        // 装载时就把"这一次建世界带的种子暂态"说一次：世界是在**第一次要点名读**的时候才建起来的
        //（那一次也走策略那条路、会再说一次），但这两处说的是同一个答案（seed_preroll_for），
        // 所以步进器手里的那两段从会话存在的那一刻起就是对的。
        apply_seed_preroll();

        meta_.substeps = inputs.substeps;
        meta_.step_seconds = inputs.step_seconds;
        meta_.log.push_back("[INFO] timeline: physics: profile '" + loaded.profile.name + "' (" +
                            loaded.profile.origin_name() + "), " + std::to_string(substeps) +
                            " substep(s), step_seconds=" +
                            reading_text(inputs.step_seconds) +
                            ", gravity=" + reading_text(inputs.gravity.x) + "/" + reading_text(inputs.gravity.y) +
                            "/" + reading_text(inputs.gravity.z) + " (" + inputs.gravity_source + ")" +
                            " -> physics really advances and the write-back lands on the pose channels (every visible frame, the start frame included, advances N substeps)");
    } else {
        meta_.profile = "none";
        meta_.profile_origin = "null-stepper";
        meta_.substeps = inputs.substeps;
        meta_.step_seconds = inputs.step_seconds;
        meta_.log.push_back("[INFO] timeline: physics: profile 'none' -> an empty stepper (pure FK/IK),"
                            " physics-driven bones stay at the animated pose (the evaluator emits eval.physics_not_advanced)");
    }
    // 会话记的是**这一次运行的有效 N**：调用方那个 0（「没点名」）不许流进工程文件 —— 写出去的是真的那个数。
    request_.substeps = inputs.substeps;
    meta_.physics_advanced = owned_stepper_ != nullptr;

    evaluator_ =
        std::make_unique<SkeletonEvaluator>(owned_stepper_.get(), inputs.substeps, profile_label, inputs.step_seconds);
    // 起始帧显式钉住：擦洗可以从任何帧开始，不能靠「第一帧就是起始帧」的隐式推断。
    evaluator_->set_start_frame(static_cast<FrameIndex>(request_.start_frame));

    meta_.log.push_back("[INFO] timeline: time base: fps=" + std::to_string(kTimelineFPS) +
                        " integer frames; frame number -> time = frame number / " + std::to_string(kTimelineFPS) +
                        " (an exact rational, never a floating point accumulation); the real-time preview's"
                        " beat clock keeps a schedule on whole nanoseconds and hands the timer the remaining"
                        " milliseconds of it (the nominal beat period itself is never rounded)");
    if (request.time_base == kTimeBaseFloat) {
        meta_.log.push_back("[WARN] timeline: $MMDM_TIMELINE_TIME_BASE=float-fps is injected: frame number -> time became"
        " a FLOATING POINT ACCUMULATION of += 1/fps per frame (it drifts). This is a TEST INJECTION"
        " (counter-proof of the timeline: the time base must go red), not a normal path.");
    }
    //   世界输入注入缝（判据的开关）：只在 $MMDM_TIMELINE_INJECT_WORLD_INPUT 点名了时才装上，
    //   而且帧号必须在活范围里（一个到不了的帧不许看起来像一次干净地跑完）。
    if (const char *inject_input = std::getenv("MMDM_TIMELINE_INJECT_WORLD_INPUT");
        inject_input != nullptr && std::strcmp(inject_input, "") != 0) {
        inject_world_input_mode_ = inject_input;
        if (inject_world_input_mode_ != "none" && inject_world_input_mode_ != "gravity" &&
            inject_world_input_mode_ != "profile-identity") {
            return fail("$MMDM_TIMELINE_INJECT_WORLD_INPUT='" + inject_world_input_mode_ +
                        "' is not recognised: only 'none' / 'gravity' / 'profile-identity' are (a mistyped value "
                        "must not be silently ignored)");
        }
        const char *inject_frame = std::getenv("MMDM_TIMELINE_INJECT_WORLD_INPUT_FRAME");
        char *parsed_end = nullptr;
        const long parsed = std::strtol(inject_frame == nullptr ? "" : inject_frame, &parsed_end, 10);
        if (inject_frame == nullptr || *inject_frame == '\0' || parsed_end == nullptr || *parsed_end != '\0' ||
            parsed < 0) {
            return fail("$MMDM_TIMELINE_INJECT_WORLD_INPUT needs $MMDM_TIMELINE_INJECT_WORLD_INPUT_FRAME to be a "
                        "non-negative frame number (an injection that names no frame must not look like a clean run)");
        }
        inject_world_input_frame_ = static_cast<FrameIndex>(parsed);
        if (inject_world_input_frame_ < request_.start_frame || inject_world_input_frame_ > end_frame) {
            return fail("$MMDM_TIMELINE_INJECT_WORLD_INPUT_FRAME=" + std::to_string(parsed) +
                        " falls outside [start, end] = [" + std::to_string(request_.start_frame) + ", " +
                        std::to_string(end_frame) + "]: the injection would never reach that frame anyway (a typo "
                        "must not be silent)");
        }
        meta_.log.push_back("[WARN] timeline: $MMDM_TIMELINE_INJECT_WORLD_INPUT=" + inject_world_input_mode_ +
                            " will fire at frame " + std::to_string(inject_world_input_frame_) +
                            ". This is a TEST INJECTION (counter-proof of the world-input rebuild judgment), not a "
                            "normal path.");
    }
    if (request.cache_corrupt == "off-by-one") {
        meta_.log.push_back("[WARN] timeline: $MMDM_TIMELINE_CACHE_CORRUPT=off-by-one is injected: the LOOKUP"
        " key of the frame cache is shifted by one (querying frame N uses the key of frame N-1) => a hit returns the data of"
        " the PREVIOUS frame. This is a TEST INJECTION (counter-proof: the cache must go red), not a normal path.");
    } else if (!request.cache_corrupt.empty()) {
        return fail("$MMDM_TIMELINE_CACHE_CORRUPT='" + request.cache_corrupt +
                    "' is not recognised: only 'off-by-one' is (a mistyped value must not be silently ignored)");
    }
    if (request.write_edit_frame >= 0) {
        meta_.log.push_back("[WARN] timeline: $MMDM_TIMELINE_WRITE_EDIT=" +
                            std::to_string(request.write_edit_frame) +
                            " is injected: scrubbing to this frame writes A KEY into the motion (= scrubbing wrote edit data,"
                            " which the ticket forbids in item 5). This is a TEST INJECTION (counter-proof: scrubbing must go red), not a normal path.");
        if (request.write_edit_frame < request_.start_frame || request.write_edit_frame > end_frame) {
            return fail("$MMDM_TIMELINE_WRITE_EDIT=" + std::to_string(request.write_edit_frame) +
                        " falls outside [start, end] = [" + std::to_string(request_.start_frame) + ", " +
                        std::to_string(end_frame) + "]: the injection would never reach that frame anyway (a typo must not be silent)");
        }
    }

    // 测试注入：在「装载完成」这一刻就把活范围真的弄小。为什么放在这里而不是驱动那一步 ——
    // 装载记录 vs 活范围的账（编辑数据摘要、时间轴末帧、帧缓存）必须自洽；在别处偷偷改数据，后面的不变量会把它当成「擦洗写进了编辑数据」。
    if (const char *shrink = std::getenv("MMDM_TIMELINE_SHRINK_LAST_FRAME");
        shrink != nullptr && std::strcmp(shrink, "1") == 0) {
        std::vector<std::string> deleted;
        std::string shrink_problem;
        shrink_last_frame_keys(&deleted, &shrink_problem);
        meta_.log.push_back("[INFO] timeline: after the $MMDM_TIMELINE_SHRINK_LAST_FRAME=1 injection:"
                            " the live range [start, end] = [" + std::to_string(request_.start_frame) + ", " +
                            std::to_string(scene_.timeline.end) + "], " +
                            std::to_string(deleted.size()) + " bone keys deleted" +
                            (shrink_problem.empty() ? "" : ("(named:" + shrink_problem + ")")));
    }
    // 读盘 -> 唯一解析器 -> 与模型对账（骨名 / 骨数 / 末端骨）：任何一步失败都开不了会话 —— 一张对不上模型的图会静默改坏这份动作。
    // 图不进 Scene：依赖方向不允许（core 不能依赖 eval），它也不是编辑数据的一半。
    std::string graph_text;
    std::string graph_label;
    bool have_graph = false;
    if (!request.ik_graph_path.empty()) {
        std::vector<std::uint8_t> graph_bytes;
        std::string read_error;
        if (!nanoem_support::read_binary_file(request.ik_graph_path, graph_bytes, read_error)) {
            return fail("cannot read the constraint graph '" + request.ik_graph_path + "':" + read_error);
        }
        graph_text.assign(graph_bytes.begin(), graph_bytes.end());
        graph_label = "'" + request.ik_graph_path + "'";
        ik_graph_source_ = request.ik_graph_path;
        have_graph = true;
    } else if (!request.project_load_path.empty() && project_.graph.present) {
        // 图进工程文件当不透明 blob：这里只把那份字节交给唯一的解析器，本函数不解析内容；对不上模型 ⇒ 点名拒绝。
        graph_text = project_.graph.bytes;
        ik_graph_source_ = project_.graph.source;
        graph_label = "the opaque blob in the project file (carrier " + std::string(project_blob_carrier(graph_text)) +
                      ", source=" + (project_.graph.source.empty() ? std::string("<none>")
                                                                   : project_.graph.source) + ")";
        have_graph = true;
    }
    if (have_graph) {
        std::string graph_error;
        if (!set_ik_graph_text(graph_text, &graph_error)) {
            return fail("the constraint graph " + graph_label + " cannot be used:" + graph_error);
        }
        meta_.ik_graph_text_bytes = ik_graph_text().size();
        meta_.ik_graph_text_sha256 = ik_graph_sha256();
        meta_.log.push_back("[INFO] timeline: constraint graph " + graph_label + " loaded:" +
                            std::to_string(ik_graph_.constraints.size()) + " constraints / " +
                            std::to_string(ik_graph_.takeover.size()) + " takeover frames, text " +
                            std::to_string(meta_.ik_graph_text_bytes) + " bytes sha256=" +
                            meta_.ik_graph_text_sha256 +
                            " (held by the session; the only serialiser is ik_constraint_graph_to_text/from_text - at load time"
                            " it is rewritten byte for byte with it, read and write are stable)");
    }
    meta_.edit_graph = edit_graph_slot();
    //   装载**不算**内容摘要：那 11 MB 的账只有在有人点名要那 64 位时才付（dump / 探针那一族自己求）。
    meta_.ok = true;
    log_ = meta_.log;
    return true;
}

//
// 谁在赢只有 view_camera_at() 一处：没导航过 ⇒ 会话相机（轨道 -> 取样），导航过 ⇒ 编辑器相机（editor_camera_ 是状态，不是第二台相机）。
// 装配与拾取都调它 ⇒ 画出来的画面与点下去的射线用同一台相机在结构上成立。
//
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

int TimelineSession::cache_key(FrameIndex frame) const { return static_cast<int>(frame); }

// 注入 off-by-one 时用帧号 - 1 的键 ⇒ 往前的每一次擦洗都会命中前一帧，缓存不再是加速器。
int TimelineSession::cache_lookup_key(FrameIndex frame) const {
    if (request_.cache_corrupt == "off-by-one") return static_cast<int>(frame) - 1;
    return static_cast<int>(frame);
}

bool TimelineSession::ensure_evaluation_at(FrameIndex frame, std::string *problem) {
    go_to(frame);   // 同一条请求路径：越界 / 缓存命中 / 缓存未命中都在它里面
    if (!last_error_.empty()) {
        if (problem != nullptr) *problem = last_error_;
        return false;
    }
    if (world_frame_ == frame) return true;   // 求值器已经真的停在这一帧上（未命中那条路就是这个结局）
    TimelineFrameSample rerun;
    if (!seek_world(frame, &rerun)) {
        if (problem != nullptr) {
            *problem = last_error_.empty()
                           ? ("[FAIL] timeline: recomputing the evaluator to frame " + std::to_string(frame) + " failed")
                           : last_error_;
        }
        return false;
    }
    //   走到这里 = 世界本来不站在这一帧上，而这一条请求把它带过来了（重放）。这一帧的字节现在算得出来，
    //   但**没有人要那 64 位**：装配读的是几何向量、窗口读的是那一批字节本身 —— 所以这里一个哈希都不算。
    //   "帧缓存只是加速器"（缓存里那一份 == 从起始帧连续跑到这一帧的那一份）由**点名的那条读数**守：
    //   dump 的两条路（缓存开 / 缓存关）逐位比，以及它逐请求报的 cache_mismatch（见 go_to）。
    return true;
}

void TimelineSession::write_edit_record(FrameIndex frame) {
    // 只有注入会走到这里：正常路径上一次都不会被调用（request_.write_edit_frame < 0）。
    ModelInstance &model = scene_.models[0];
    BoneTrack *track = nullptr;
    for (BoneTrack &candidate : model.motion.bone_tracks) {
        if (candidate.keyframes.empty()) continue;
        track = &candidate;
        break;
    }
    if (track == nullptr) {
        track = &model.motion.bone_tracks.emplace_back();
        track->bone_name = model.skeleton.bones.empty() ? std::string("center")
                                                        : model.skeleton.bones[0].name;
    }
    BoneKeyframe key;
    key.frame = frame;
    track->keyframes.push_back(key);
    model.motion.max_frame = std::max<FrameIndex>(model.motion.max_frame, frame);
    // 这一笔是**直接**写进 Scene 的（唯一不走那扇门的地方，只有注入会到这里）⇒ 自己记一笔。
    note_edit_data_may_have_changed();
    edit_records_written_++;
    log_.push_back("[FAIL] timeline: scrubbing to frame " + std::to_string(frame) +
                        " wrote a key into the motion (track '" + track->bone_name + "', now " +
                        std::to_string(track->keyframes.size()) +
                        " keys): this is what the ticket FORBIDS in item 5 (a scrub writes no edit data and does not go on the undo stack).");
}

// 只读：会话**现在**这一帧的状态 —— 一次求值都不做、世界与帧号一个都不动。
// 数据与 go_to 用时同源：帧缓存里那一格（查询键 = cache_lookup_key，注入 off-by-one 时与它一致），
// 没有就问 frames_ 里这一帧的记账（帧缓存关掉时那条路是唯一的来源）。
// 为什么状态查询不能走 go_to：那条路是请求（会重建世界、会推进求值），而且它命中缓存时会把
// 「这一帧推进过没有」这个结论留在默认值上 —— 查询只报事实，不改状态。
TimelineFrameState TimelineSession::frame_state(FrameIndex frame) const {
    TimelineFrameState state;
    state.frame = frame;
    if (request_.frame_cache) {
        const auto cached = cache_.find(cache_lookup_key(frame));
        if (cached != cache_.end()) {
            state.present = true;
            state.frames = cached->second.frames;
            return state;
        }
    }
    const auto seen = frames_.find(frame);
    if (seen != frames_.end()) {
        state.present = true;
        state.frames = seen->second;
    }
    return state;
}

// 越界判据跟的是活范围（Scene::timeline.end），装载记录只作诊断：编辑会让活范围变小，拿记录判会拒绝
// 显示会话自己认为在范围内的帧。挪游标那条路（move_cursor）与求值那条路（go_to）问的是**同一处** ——
// "跳过求值"不许顺手把越界检查也丢掉。
bool TimelineSession::frame_in_live_range(FrameIndex frame) const {
    return frame >= static_cast<FrameIndex>(request_.start_frame) && frame <= scene_.timeline.end;
}

std::string TimelineSession::out_of_range_text(FrameIndex frame) const {
    return "[FAIL] timeline: frame " + std::to_string(frame) + " is not in [start, end] = [" +
           std::to_string(request_.start_frame) + ", " + std::to_string(scene_.timeline.end) +
           "] (the timeline has only this segment; an out-of-range scrub must not be silently clamped. The end here is the LIVE range:"
           " the load record is " + std::to_string(meta_.end_frame) + ", and the two differ after an edit)";
}

//   只挪游标。**不动世界**：不建、不重放、不算这一帧 —— 这一帧的读数谁要谁点名（装配那条路 /
//   要画的窗口 / 属性面板那一步）。所以那条命令的账里"求值重放"那一相一次都不增长，而"世界还停在
//   哪一帧"由 world_frame() 如实报出来（不是把游标那一帧答成就是世界的帧）。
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
    display_frame_ = frame;
    log_.push_back("[INFO] timeline: frame=" + std::to_string(frame) + " cursor=only world=" +
                   std::to_string(world_frame_) +
                   (world_frame_ == static_cast<int>(frame)
                        ? " (the world is already on this frame)"
                        : " (the world is NOT on this frame: it runs when a read that needs it is named)") +
                   " evaluations=" + std::to_string(evaluations_));
    return true;
}

const TimelineFrameSample &TimelineSession::go_to(FrameIndex frame) {
    scratch_ = TimelineFrameSample{};
    TimelineFrameSample &sample = scratch_;
    sample.frame = frame;
    sample.kind = "scrub";
    //   身份每一次都算得出来（几格数）：读数（面板那一行、探针、提交的帧）靠它。
    sample.identity = frame_identity_cells(frame);
    sample.time = frame_time(frame);
    sample.seconds_text = frame_time_seconds_text(frame, request_.time_base);
    // 会话相机按 (场景相机轨, 这一帧) 现算，不取自帧缓存 ⇒「缓存只是加速器」对它天然成立。
    sample.camera = camera_at(frame);
    //   矩阵摘要那一格**不在这里算**：常驻那一拍每一拍都要走到这里（装配 → go_to），
    //   而它的读者只有**点名要帧字节**的那几处（dump 的逐请求 JSON / 文本报告 / 它自己那行
    //   INFO）—— 它们自己从 sample.camera 与它们自己那个 aspect 现算，值逐位相同。
    sample.camera_matrix_sha256.clear();
    last_error_.clear();
    if (evaluator_ == nullptr) {
        last_error_ = "[FAIL] timeline: a scrub happened before the session was opened";
        sample.cache = "none";
        sample.evaluations = evaluations_;
        return sample;
    }
    if (!frame_in_live_range(frame)) {
        last_error_ = out_of_range_text(frame);
        sample.cache = "out-of-range";
        sample.evaluations = evaluations_;
        log_.push_back(last_error_);
        return sample;
    }

    //   帧缓存的契约是「这一帧的字节只由帧号决定」（= 从起始帧跑过来那一份），世界从当前状态继续时
    //   这条契约不再成立：同一个帧号在两次到达之间可以给出不同的字节。所以那条路上**一次都不问它** ——
    //   命中它就会把世界继续走之后该重算的这一帧换成上一次那份（那是假绿，不是加速）。
    const bool starts_over = world_starts_over();
    const bool cache_in_play = request_.frame_cache && starts_over;
    if (cache_in_play) {
        const int key = cache_lookup_key(frame);
        sample.cache_key_frame = static_cast<FrameIndex>(key);
        const auto found = cache_.find(key);
        if (found != cache_.end()) {
            sample.cache = "hit";
            sample.frames = found->second.frames;
            sample.edit_identity = found->second.edit_identity;
            sample.phys_world_frame = static_cast<FrameIndex>(world_frame_);
            sample.world_frame_after = static_cast<FrameIndex>(world_frame_);
            cache_hits_++;
            //   **具名检查**（点名时跑，不再每帧自证）：缓存交回的是**别的帧**的数据。它比的是两格
            //   记事（请求的帧号 vs 那一格自己记的帧号），一个字节都不算摘要，所以它只在"有人点名要这一帧
            //   的字节"的那条读数上跑（run_timeline 那条 dump），常驻那一拍与普通命令一个都不跑。
            if (named_frame_checks_ && found->second.frame != frame) {
                sample.cache_mismatch = true;
                const std::string text = "[FAIL] timeline: the frame cache handed back the data of ANOTHER frame (requested frame " +
                                         std::to_string(frame) + ", the key it hit " + std::to_string(key) +
                                         " records frame " + std::to_string(found->second.frame) +
                                         "). The cache is only an accelerator: it must return bit for bit the result of running continuously to the requested frame.";
                if (violation_.empty()) violation_ = text;
                log_.push_back(text);
            }
            if (request_.cache_corrupt == "off-by-one") {
                note_warning("timeline.cache_corrupt",
                             "the frame cache has an off-by-one injected (lookup key = frame number - 1): requested frame " + std::to_string(frame) +
                                 ", the key it hit is " + std::to_string(key) + " (it records the data of frame " +
                                 std::to_string(found->second.frame) +
                                 " data) - this is exactly what the cache-returns-the-previous-frame counter-proof must see.");
            }
            log_.push_back("[INFO] timeline: frame=" + std::to_string(frame) + " cache=hit key=" +
                           std::to_string(key) + " (it records the data of frame " + std::to_string(found->second.frame) +
                           " frames) world=" + std::to_string(world_frame_) + " evaluations=" +
                           std::to_string(evaluations_));
            sample.evaluations = evaluations_;
            display_frame_ = frame;
            return sample;
        }
    }

    sample.cache = cache_in_play ? "miss" : "off";
    if (cache_in_play) cache_misses_++;
    const long long evaluations_before_the_seek = evaluations_;
    if (!seek_world(frame, &sample)) {
        sample.evaluations = evaluations_;
        return sample;
    }
    // 这一次请求自己做了几次求值（累计值）：相减就能读「只重算了目标那一帧」这种结论。
    sample.evaluations = evaluations_;
    //   **这一帧的内容摘要在没被点名时不存在**：它只在这一条请求真的把求值器重放到这一帧上时产生
    //   —— 那时手里这份结果就是这一帧的字节，当场哈希它对得上，而且这一笔算在"跑到这一帧要付多少"里
    //   （与重放记在同一相）。没有重放（世界本来就站在这一帧上：常驻那一拍点名要写给窗口的那一批、
    //   一条什么都没改的命令）就**一个字节都不喂给 sha256**，那几格是**缺席**，不是上一次的旧值
    //   —— 旧值是**另一帧**的字节，拿它顶替是最坏的一种假绿。谁要它谁点名。
    const bool recomputed = evaluations_ != evaluations_before_the_seek;
    if (recomputed) {
        PhaseTimer timer(Phase::EvaluationReplay);
        sample.frames = digest_frame();
        // 「这一帧真的推进过 substep 没有」是**这一帧**的事实，跟着摘要一起记账：只读的状态查询照抄它，
        // 而不是自己再请求一遍（请求那条路命中缓存时会把这一格留在默认的 false 上）。
        sample.frames.physics_advanced = owned_stepper_ != nullptr && owned_stepper_->last_frame_advanced();
        //   **具名检查**（点名时跑，不再每帧自证）："回擦到任意帧 == 从起始帧连续跑到该帧"。
        //   它的前提是「帧号决定字节」—— 世界从起始帧跑过来时才成立；世界从当前状态
        //   继续时，同一帧号给出另一份字节正是**它要走的路**，把它当故障就是把正常读数判成红。
        const auto seen = frames_.find(frame);
        if (named_frame_checks_ && starts_over && seen != frames_.end() &&
            seen->second.digest != sample.frames.digest) {
            sample.frame_mismatch = true;
            violation_ = "[FAIL] timeline: after going back to frame " + std::to_string(frame) +
                         " the computed bytes differ from the FIRST time this frame was reached (bone " +
                         seen->second.bone_sha256 + " -> " + sample.frames.bone_sha256 + ", vertex " +
                         seen->second.vertex_sha256 + " -> " + sample.frames.vertex_sha256 +
                         "): the rewind/rebuild did not reproduce the same frame (the"
                         " any-frame-equals-running-from-the-start-frame rule is violated on the spot)";
            log_.push_back(violation_);
        }
        // 这份记账留给**点名**的只读查询（frame_state）：它记的是"这一帧的字节最后一次被算出来时是哪一份"。
        frames_[frame] = sample.frames;
    }

    if (request_.write_edit_frame == frame && !write_edit_done_) {
        write_edit_record(frame);
        write_edit_done_ = true;
        sample.wrote_edit = true;
    }
    sample.edit_identity = frame_identity(frame);

    if (recomputed && cache_in_play) {
        CacheEntry entry;
        entry.frame = frame;
        entry.frames = sample.frames;
        entry.edit_identity = sample.edit_identity;
        cache_[cache_key(frame)] = entry;
    }
    log_.push_back("[INFO] timeline: frame=" + std::to_string(frame) + " cache=" + sample.cache +
                   " key=" + std::to_string(sample.cache_key_frame) + " world=" +
                   std::to_string(sample.phys_world_frame) + "->" + std::to_string(sample.world_frame_after) +
                   " rewound=" + (sample.rewound ? "yes" : "no") + " physics_advanced=" +
                   (sample.physics_advanced ? "yes" : "no") + " bone=" + sample.frames.bone_sha256.substr(0, 16) +
                   " vertex=" + sample.frames.vertex_sha256.substr(0, 16) + " digest=" +
                   sample.frames.digest.substr(0, 16) + " evaluations=" + std::to_string(evaluations_));
    display_frame_ = frame;
    return sample;
}

const TimelineFrameSample &TimelineSession::advance() {
    if (display_frame_ < 0) return go_to(static_cast<FrameIndex>(request_.start_frame));
    const FrameIndex next = static_cast<FrameIndex>(display_frame_ + 1);
    // 播放的末帧也用活范围：删掉末帧的键之后装载记录还停在旧值，播放会跑到已经没有键的帧上。
    if (next > scene_.timeline.end) {
        scratch_ = TimelineFrameSample{};
        scratch_.frame = next;
        scratch_.kind = "play";
        scratch_.cache = "none";
        last_error_ = "[FAIL] timeline: play went past the last frame (frame " + std::to_string(next) +
                      " > end=" + std::to_string(scene_.timeline.end) +
                      "): playing to the end MUST PAUSE, it must not continue (nor wrap). The end here is the LIVE range"
                      " (Scene::timeline.end); the load record is " + std::to_string(meta_.end_frame) +
                      ", and the two differ after an edit (the play range follows the live range)";
        log_.push_back(last_error_);
        return scratch_;
    }
    go_to(next);              // 同一条路（go_to），只是记下「这是播放推过来的」
    scratch_.kind = "play";
    return scratch_;
}

}  // namespace gui
}  // namespace mmdm
