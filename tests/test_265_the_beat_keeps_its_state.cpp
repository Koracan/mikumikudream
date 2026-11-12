// 机读行：每个测点一行，每行一件事实。判据只读这些行，不读 src/ 下的文本，也不读墙钟。
//
// 这一支器械驱动产品自己的会话（窗口驱动的那一个 class），把四种"这一拍"走一遍：同帧连推几拍、
// 换帧、一条候选姿态落在一根骨上、以及一条候选姿态握在手里连推几拍。每个测点报出这一拍到底重建了
// 多少东西：求值运行态建了几次、采样器绑了几次、蒙皮路径上写了几个顶点、为它们新建了几个容器、
// 装配蒙了几次、这一批的身份与字节。
#include "core/instance_transform.h"
#include "core/math.h"
#include "report/digest.h"
#include "session/phase_ledger.h"
#include "session/session_state.h"
#include "session/timeline.h"
#include "session/viewport_scene.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

namespace {

//   这一份模型上"看着哪两根骨"：最深的那一根挂着 mode-1（物理驱动）刚体的骨，以及它最上面的那根祖先
//   （拖动落的那一根）。模型一根都没有时退到骨表最后那根与第 0 根：这两个格于是恒读同一批数，判据看得见。
struct WatchedBones {
    std::size_t root = 0;
    std::size_t watch = 0;
    std::vector<std::size_t> driven;
};

WatchedBones watch_bones(const mmdm::ModelAsset &model) {
    WatchedBones out;
    for (const mmdm::RigidBody &body : model.rigid_bodies) {
        if (body.mode == mmdm::RigidBodyMode::Physics && body.bone >= 0)
            out.driven.push_back(static_cast<std::size_t>(body.bone));
    }
    const std::vector<mmdm::Bone> &bones = model.skeleton.bones;
    if (out.driven.empty()) {
        out.watch = bones.empty() ? 0 : bones.size() - 1;
        return out;
    }
    for (std::size_t bone : out.driven) {
        if (bone > out.watch)
            out.watch = bone;
    }
    out.root = out.watch;
    while (out.root < bones.size() && bones[out.root].parent >= 0)
        out.root = static_cast<std::size_t>(bones[out.root].parent);
    return out;
}

mmdm::Vec3 where(const mmdm::Mat4 &matrix) { return mmdm::Vec3{matrix.m[3], matrix.m[7], matrix.m[11]}; }

bool finite_matrix(const mmdm::Mat4 &matrix) {
    for (int i = 0; i < 16; i++) {
        if (!std::isfinite(matrix.m[i]))
            return false;
    }
    return true;
}

std::string vec_text(const mmdm::Vec3 &value) {
    char buffer[96];
    std::snprintf(buffer, sizeof(buffer), "%.5f,%.5f,%.5f", static_cast<double>(value.x), static_cast<double>(value.y),
                  static_cast<double>(value.z));
    return buffer;
}

//   一格浮点：%.9g 是能把这个 float 逐位读回来的最短写法（判据钉的就是这些字节）。
std::string float_text(float value) {
    char buffer[48];
    std::snprintf(buffer, sizeof(buffer), "%.9g", static_cast<double>(value));
    return buffer;
}

struct Point {
    std::string name;
    int frames = 0;
    int beats = 0;
    long long runtime_builds = 0;
    long long sampler_builds = 0;
    long long fk = 0;
    std::string fk_per_model;
    long long write_backs = 0;
    long long after_physics = 0;
    long long pose_serial = 0;
    long long skin_count = 0;
    long long skinned_vertices = 0;
    long long skin_containers = 0;
    //   这一批的每拍那一半：骨矩阵的行数与字节（行数 x 64）加上形态权重的字节。
    long long bone_matrix_rows = 0;
    long long bone_matrix_bytes = 0;
    long long morph_weight_bytes = 0;
    long long streams = 0;
    std::string batch;
    //   世界读的那一格（姿态通道）与画面读的那一格（求值结果）各自在这两根骨上的读数：世界有没有看见这一份姿态，
    //   判据只认这几格。
    std::string drag_root_channel_x;
    std::string watch_channel_x;
    std::string watch_picture_x;
    int watch_is_the_picture = 0;
    std::string watch_from_root;
};

struct Walk {
    mmdm::session::DerivedStore derived;
    mmdm::session::TimelineSession session{derived};
    mmdm::session::ViewportAssembly assembly;
    std::vector<Point> points;
    std::string last_identity;
    long long streams = 0;
    long long skinned_vertices = 0;
    long long skin_containers = 0;
    int frames = 0;
    int beats = 0;
};

//   这一份姿态蒙出来的那一批顶点（整条流的字节）。同一个数 = 同一个画面。
std::string batch_digest(const mmdm::session::ViewportScene &scene) {
    if (!scene.ok)
        return "refused";
    return mmdm::session::viewport_scene_digest(scene);
}

//   这一拍的四格：世界（姿态通道）与画面（求值结果）在被看的那两根骨上各自在哪儿。四格都是产品的读数：
//   通道那一份来自会话那一份姿态表的第 0 格，画面那一份来自 evaluator().results()，这里只做逐位比较与两点距离。
void fill_the_world_cells(Walk &walk, Point &point) {
    const std::size_t models = walk.session.models();
    const mmdm::PoseSet &poses = walk.session.poses();
    const std::vector<mmdm::ModelEvaluation> &results = walk.session.evaluator().results();
    if (models == 0 || results.empty() || poses.size() == 0 || poses.at(0).bones.empty() ||
        results[0].bones.size() != poses.at(0).bones.size()) {
        point.drag_root_channel_x = "no-channel";
        point.watch_channel_x = "no-channel";
        point.watch_picture_x = "no-channel";
        point.watch_is_the_picture = 0;
        point.watch_from_root = "no-channel";
        return;
    }
    const mmdm::ModelAsset &instance = *walk.session.asset_of(0);
    const mmdm::InstanceTransform transform = walk.session.model_at(0)->static_half().transform();
    const WatchedBones bones = watch_bones(instance);
    const std::vector<mmdm::BonePoseSample> &channel = poses.at(0).bones;
    const std::vector<mmdm::BonePose> &picture = results[0].bones;
    const bool identity = mmdm::instance_transform_is_identity(transform);
    const mmdm::Vec3 root_world = mmdm::instance_transform_point(transform, channel[bones.root].position);
    const mmdm::Vec3 watch_world = mmdm::instance_transform_point(transform, channel[bones.watch].position);
    point.drag_root_channel_x = float_text(root_world.x);
    point.watch_channel_x = float_text(watch_world.x);
    point.watch_picture_x = float_text(where(picture[bones.watch].world).x);
    const mmdm::BonePoseSample &row = channel[bones.watch];
    const mmdm::Mat4 &shown = picture[bones.watch].world;
    const mmdm::Vec3 shown_position = where(shown);
    //   比的是位置：旋转在物理那一路要过一次归一化（apply_physics_pose 读的就是归一化之后的），逐位比旋转会把
    //   那次舍入当成"世界没跟上"；位置没有这一步，刚性增量搬的也正是位置。
    const bool the_same = identity && row.position.x == shown_position.x && row.position.y == shown_position.y &&
                          row.position.z == shown_position.z;
    point.watch_is_the_picture = the_same ? 1 : 0;
    const mmdm::Vec3 root_picture = where(picture[bones.root].world);
    const mmdm::Vec3 away = shown_position - root_picture;
    point.watch_from_root = float_text(std::sqrt(away.x * away.x + away.y * away.y + away.z * away.z));
}

void measure(Walk &walk, const std::string &name) {
    Point point;
    point.name = name;
    point.frames = walk.frames;
    point.beats = walk.beats;
    const mmdm::SkeletonEvaluator &evaluator = walk.session.evaluator();
    point.runtime_builds = evaluator.runtime_builds();
    point.sampler_builds = evaluator.sampler_builds();
    point.fk = evaluator.fk_passes();
    for (std::size_t model = 0; model < evaluator.model_usage().size(); model++) {
        if (model != 0)
            point.fk_per_model += ",";
        point.fk_per_model += std::to_string(evaluator.fk_passes_of(model));
    }
    point.write_backs = evaluator.write_backs();
    point.after_physics = evaluator.after_physics_passes();
    point.pose_serial = evaluator.pose_serial();
    mmdm::session::SessionSceneRequest request;
    request.frame = walk.session.display_frame();
    request.width = 1280;
    request.height = 800;
    const mmdm::session::ViewportScene scene = mmdm::session::assemble_viewport_scene(request, walk.session, &walk.assembly);
    point.skin_count = static_cast<long long>(scene.skin_count);
    point.skinned_vertices = evaluator.skinned_vertices() - walk.skinned_vertices;
    point.skin_containers = evaluator.skin_containers() - walk.skin_containers;
    point.bone_matrix_rows = static_cast<long long>(scene.bone_matrix_rows);
    point.bone_matrix_bytes = static_cast<long long>(scene.bone_matrix_bytes);
    point.morph_weight_bytes = static_cast<long long>(scene.morph_weight_bytes);
    walk.skinned_vertices = evaluator.skinned_vertices();
    walk.skin_containers = evaluator.skin_containers();
    if (scene.identity != walk.last_identity) {
        walk.streams++;
        walk.last_identity = scene.identity;
    }
    point.streams = walk.streams;
    point.batch = batch_digest(scene);
    fill_the_world_cells(walk, point);
    walk.points.push_back(point);
}

bool open_walk(Walk &walk, const std::string &project, const std::string &model, const std::string &motion,
               const std::string &preview, mmdm::FrameIndex frame) {
    mmdm::session::TimelineRequest request;
    request.preview = preview;
    //   The project file names the profile it was saved on, and this instrument needs a world that really steps:
    //   the override is the request's own way of naming one (an offscreen host's birth profile is 'none').
    request.profile = "stable";
    request.profile_override = "stable";
    request.start_frame = 0;
    request.project_load_path = project;
    mmdm::session::SessionFiles files;
    files.model = model;
    files.motion = motion;
    std::string error;
    if (!mmdm::session::open_and_load(walk.session, request, files, &error)) {
        std::fprintf(stderr, "[FAIL] the session does not come up: %s\n", error.c_str());
        return false;
    }
    const mmdm::session::TimelineFrameSample reached =
        walk.session.go_to(frame, walk.session.the_start_point_of_the_preview());
    if (!reached.problem.empty()) {
        std::fprintf(stderr, "[FAIL] the session cannot stand on frame %lld: %s\n", static_cast<long long>(frame),
                     reached.problem.c_str());
        return false;
    }
    return true;
}

//   同一帧连推几拍：世界每拍都真的往前走了，而这一份姿态可以一直不动（刚体不在骨上时就是这样）。
void same_frame_beats(Walk &walk, const std::string &project, const std::string &model, const std::string &motion,
                      mmdm::FrameIndex frame, int beats) {
    if (!open_walk(walk, project, model, motion, mmdm::session::kPreviewRealTime, frame))
        std::exit(2);
    measure(walk, "beats/opened");
    for (int beat = 1; beat <= beats; beat++) {
        if (!walk.session.continue_the_world_one_beat()) {
            std::fprintf(stderr, "[FAIL] beat %d did not advance the world at all\n", beat);
            std::exit(2);
        }
        walk.beats++;
        measure(walk, "beats/beat-" + std::to_string(beat));
    }
}

//   换帧：每一帧都是新的一帧，求值要把这一帧算出来。
void frame_walk(Walk &walk, const std::string &project, const std::string &model, const std::string &motion,
                mmdm::FrameIndex frame, int frames) {
    if (!open_walk(walk, project, model, motion, mmdm::session::kPreviewExport, frame))
        std::exit(2);
    measure(walk, "walk/opened");
    for (int step = 1; step <= frames; step++) {
        if (frame + step > walk.session.timeline_end())
            break;
        const mmdm::session::TimelineFrameSample reached =
            walk.session.go_to(frame + step, walk.session.the_start_point_of_the_preview());
        if (!reached.problem.empty()) {
            std::fprintf(stderr, "[FAIL] the session cannot stand on frame %lld: %s\n",
                         static_cast<long long>(frame + step), reached.problem.c_str());
            std::exit(2);
        }
        walk.frames++;
        measure(walk, "walk/frame-" + std::to_string(step));
    }
}

//   一条候选姿态落在一根骨上：这是拖动喂给求值的那一格（不是编辑数据，没有落笔）。
void dragged(Walk &walk, const std::string &project, const std::string &model, const std::string &motion,
             mmdm::FrameIndex frame) {
    if (!open_walk(walk, project, model, motion, mmdm::session::kPreviewExport, frame))
        std::exit(2);
    measure(walk, "drag/opened");
    const std::size_t bones = walk.session.asset_of(0)->skeleton.bones.size();
    mmdm::GestureOverride candidate;
    candidate.frame = frame;
    candidate.model_identity = walk.session.model_at(0)->model_identity();
    mmdm::GestureOverrideBone entry;
    entry.bone = bones > 1 ? 1 : 0;
    entry.has_rotation = true;
    entry.rotation = mmdm::quat_from_axis_angle(mmdm::Vec3{0.0f, 0.0f, 1.0f}, 0.35f);
    candidate.put(entry);
    walk.session.set_gesture_override(candidate);
    std::string problem;
    if (!walk.session.beat_the_gesture(frame, &problem)) {
        std::fprintf(stderr, "[FAIL] the candidate pose did not reach the evaluation: %s\n", problem.c_str());
        std::exit(2);
    }
    measure(walk, "drag/dragged");
    walk.session.clear_gesture_override();
    measure(walk, "drag/dropped");
}

//   一次拖动配上播放：每一拍之前候选姿态换过一份（拖动每动一下就换一份），于是快路那一条条件每一拍都不
//   成立，每一拍走的都是"整趟求值"那一条路。
void held_beats(Walk &walk, const std::string &project, const std::string &model, const std::string &motion,
                mmdm::FrameIndex frame, int beats) {
    if (!open_walk(walk, project, model, motion, mmdm::session::kPreviewRealTime, frame))
        std::exit(2);
    measure(walk, "held/opened");
    const std::size_t bones = walk.session.asset_of(0)->skeleton.bones.size();
    for (int beat = 1; beat <= beats; beat++) {
        mmdm::GestureOverride candidate;
        candidate.frame = frame;
        candidate.model_identity = walk.session.model_at(0)->model_identity();
        mmdm::GestureOverrideBone entry;
        entry.bone = bones > 1 ? 1 : 0;
        entry.has_rotation = true;
        entry.rotation = mmdm::quat_from_axis_angle(mmdm::Vec3{0.0f, 0.0f, 1.0f}, 0.1f * static_cast<float>(beat));
        candidate.put(entry);
        walk.session.set_gesture_override(candidate);
        if (!walk.session.continue_the_world_one_beat()) {
            std::fprintf(stderr, "[FAIL] the held candidate beat %d did not advance the world at all\n", beat);
            std::exit(2);
        }
        walk.beats++;
        measure(walk, "held/beat-" + std::to_string(beat));
    }
    walk.session.clear_gesture_override();
    measure(walk, "held/dropped");
}

//   两份模型、一份被拖：未被拖那一份的姿态通道一整份逐位不变（它的姿态没动，通道就不该有一个字节动）。
bool the_same_channel(const std::vector<mmdm::BonePoseSample> &one, const std::vector<mmdm::BonePoseSample> &other) {
    if (one.size() != other.size())
        return false;
    for (std::size_t i = 0; i < one.size(); i++) {
        const mmdm::BonePoseSample &a = one[i];
        const mmdm::BonePoseSample &b = other[i];
        if (a.position.x != b.position.x || a.position.y != b.position.y || a.position.z != b.position.z)
            return false;
        if (a.rotation.x != b.rotation.x || a.rotation.y != b.rotation.y || a.rotation.z != b.rotation.z ||
            a.rotation.w != b.rotation.w)
            return false;
        if (a.physics_driven != b.physics_driven || a.physics_position != b.physics_position)
            return false;
        if (a.belongs_to_position.x != b.belongs_to_position.x || a.belongs_to_position.y != b.belongs_to_position.y ||
            a.belongs_to_position.z != b.belongs_to_position.z)
            return false;
        if (a.belongs_to_rotation.x != b.belongs_to_rotation.x || a.belongs_to_rotation.y != b.belongs_to_rotation.y ||
            a.belongs_to_rotation.z != b.belongs_to_rotation.z || a.belongs_to_rotation.w != b.belongs_to_rotation.w)
            return false;
    }
    return true;
}

void probe_two_models(Walk &walk, const std::string &project, mmdm::FrameIndex frame, int steps) {
    if (!open_walk(walk, project, "", "", mmdm::session::kPreviewRealTime, frame))
        std::exit(2);
    if (walk.session.models() < 2 || walk.session.poses().size() < 2) {
        std::fprintf(stderr, "[PROBE] two models: this project holds %zu model(s), nothing to compare\n",
                     walk.session.models());
        return;
    }
    const std::vector<mmdm::BonePoseSample> untouched = walk.session.poses().at(1).bones;
    const std::vector<mmdm::BonePoseSample> touched = walk.session.poses().at(0).bones;
    const WatchedBones bones = watch_bones(*walk.session.asset_of(0));
    for (int beat = 1; beat <= steps; beat++) {
        mmdm::GestureOverride candidate;
        candidate.frame = frame;
        candidate.model_identity = walk.session.model_at(0)->model_identity();
        mmdm::GestureOverrideBone entry;
        entry.bone = static_cast<mmdm::BoneIndex>(bones.root);
        entry.has_translation = true;
        entry.translation = mmdm::Vec3{0.5f * static_cast<float>(beat), 0.0f, 0.0f};
        candidate.put(entry);
        walk.session.set_gesture_override(candidate);
        std::string problem;
        if (!walk.session.beat_the_gesture(frame, &problem)) {
            std::fprintf(stderr, "[PROBE] two models: the drag frame was refused at beat %d: %s\n", beat,
                         problem.c_str());
            std::exit(2);
        }
        const bool untouched_after_the_frame = the_same_channel(untouched, walk.session.poses().at(1).bones);
        if (!walk.session.continue_the_world_one_beat()) {
            std::fprintf(stderr, "[PROBE] two models: beat %d did not advance the world\n", beat);
            std::exit(2);
        }
        const bool untouched_after_the_beat = the_same_channel(untouched, walk.session.poses().at(1).bones);
        const bool touched_moved = !the_same_channel(touched, walk.session.poses().at(0).bones);
        std::fprintf(stderr, "[PROBE] two models beat=%d untouched_channel_identical=%d/%d dragged_channel_moved=%d\n",
                     beat, untouched_after_the_frame ? 1 : 0, untouched_after_the_beat ? 1 : 0, touched_moved ? 1 : 0);
    }
}

//   拍与拍之间：同一帧上连喂几条拖动帧、中间不推拍。世界此时还没有被摆过（摆锚只在拍里），所以画面靠 0040 的刚性
//   增量跟着候选走；这一条臂量的正是"增量有没有被吃掉"。
void midframe_drags(Walk &walk, const std::string &project, const std::string &model, const std::string &motion,
                    mmdm::FrameIndex frame, const std::vector<float> &deltas) {
    if (!open_walk(walk, project, model, motion, mmdm::session::kPreviewRealTime, frame))
        std::exit(2);
    measure(walk, "midframe/base");
    const WatchedBones bones = watch_bones(*walk.session.asset_of(0));
    std::string problem;
    for (std::size_t i = 0; i < deltas.size(); i++) {
        mmdm::GestureOverride candidate;
        candidate.frame = frame;
        candidate.model_identity = walk.session.model_at(0)->model_identity();
        mmdm::GestureOverrideBone entry;
        entry.bone = static_cast<mmdm::BoneIndex>(bones.root);
        entry.has_translation = true;
        entry.translation = mmdm::Vec3{deltas[i], 0.0f, 0.0f};
        candidate.put(entry);
        walk.session.set_gesture_override(candidate);
        if (!walk.session.beat_the_gesture(frame, &problem)) {
            std::fprintf(stderr, "[FAIL] the mid-frame drag %zu did not reach the evaluation: %s\n", i + 1,
                         problem.c_str());
            std::exit(2);
        }
        const std::vector<mmdm::ModelEvaluation> &results = walk.session.evaluator().results();
        const std::vector<mmdm::BonePoseSample> &channel = walk.session.poses().at(0).bones;
        const mmdm::Vec3 root_picture = where(results[0].bones[bones.root].world);
        const mmdm::Vec3 watch_picture = where(results[0].bones[bones.watch].world);
        const mmdm::Vec3 watch_channel =
            mmdm::instance_transform_point(walk.session.model_at(0)->static_half().transform(), channel[bones.watch].position);
        std::fprintf(stderr,
                     "[PROBE] midframe fed=%.3f root_picture_x=%.5f watch_picture_x=%.5f watch_channel_x=%.5f"
                     " watch_from_root_x=%.5f\n",
                     static_cast<double>(deltas[i]), static_cast<double>(root_picture.x),
                     static_cast<double>(watch_picture.x), static_cast<double>(watch_channel.x),
                     static_cast<double>(watch_picture.x - root_picture.x));
        measure(walk, "midframe/after-" + std::to_string(i + 1));
    }
}

//   一显示帧一拍的真实拖动：候选姿态每拍换一份（落在被看的那根骨最上面的祖先上，每拍 +0.5）→ 拖动那一帧
//   重新发布 → 这一拍；推完几拍之后松手，再推一拍。测点前缀是 dragworld。
void dragged_beats(Walk &walk, const std::string &project, const std::string &model, const std::string &motion,
                   mmdm::FrameIndex frame, int beats) {
    if (!open_walk(walk, project, model, motion, mmdm::session::kPreviewRealTime, frame))
        std::exit(2);
    measure(walk, "dragworld/opened");
    const WatchedBones bones = watch_bones(*walk.session.asset_of(0));
    for (int beat = 1; beat <= beats; beat++) {
        mmdm::GestureOverride candidate;
        candidate.frame = frame;
        candidate.model_identity = walk.session.model_at(0)->model_identity();
        mmdm::GestureOverrideBone entry;
        entry.bone = static_cast<mmdm::BoneIndex>(bones.root);
        entry.has_translation = true;
        entry.translation = mmdm::Vec3{0.5f * static_cast<float>(beat), 0.0f, 0.0f};
        candidate.put(entry);
        walk.session.set_gesture_override(candidate);
        std::string problem;
        if (!walk.session.beat_the_gesture(frame, &problem)) {
            std::fprintf(stderr, "[FAIL] the dragged beat %d did not reach the evaluation: %s\n", beat,
                         problem.c_str());
            std::exit(2);
        }
        if (!walk.session.continue_the_world_one_beat()) {
            std::fprintf(stderr, "[FAIL] the dragged beat %d did not advance the world at all\n", beat);
            std::exit(2);
        }
        walk.beats++;
        measure(walk, "dragworld/beat-" + std::to_string(beat));
    }
    //   松手：候选姿态丢掉、这一帧退回作者写的那一份，再推一拍 —— 世界下一拍摆锚读的仍是通道，
    //   所以这一格问的是"通道跟着退回去了没有"。
    walk.session.clear_gesture_override();
    measure(walk, "dragworld/dropped");
    if (!walk.session.continue_the_world_one_beat()) {
        std::fprintf(stderr, "[FAIL] the beat after the release did not advance the world at all\n");
        std::exit(2);
    }
    walk.beats++;
    measure(walk, "dragworld/released");
}

//   原型用的一段：每一拍之前喂一份在变的候选姿态（拖动的那一下），拍后把世界与画面各自走到哪儿报到 stderr。
//   stdout 的 KEEP 行里那四格与这一段无关，一段只在 stderr 上，判据不读它。
struct ProbeWhere {
    mmdm::Vec3 root_results;
    mmdm::Vec3 root_channel;
    mmdm::Vec3 tail_results;
    mmdm::Vec3 tail_channel;
    float tail_from_root = 0.0f;
    float driven_from_root = 0.0f;
    bool all_finite = true;
};

ProbeWhere read_where(const Walk &walk, const WatchedBones &bones) {
    ProbeWhere out;
    const mmdm::ModelAsset &instance = *walk.session.asset_of(0);
    const mmdm::InstanceTransform transform = walk.session.model_at(0)->static_half().transform();
    const mmdm::PoseSet &poses = walk.session.poses();
    if (poses.size() == 0)
        return out;
    const std::vector<mmdm::ModelEvaluation> &results = walk.session.evaluator().results();
    const std::vector<mmdm::BonePose> &pose = results[0].bones;
    out.root_results = where(pose[bones.root].world);
    out.tail_results = where(pose[bones.watch].world);
    out.root_channel = mmdm::instance_transform_point(transform, poses.at(0).bones[bones.root].position);
    out.tail_channel = mmdm::instance_transform_point(transform, poses.at(0).bones[bones.watch].position);
    const mmdm::Vec3 away = out.tail_results - out.root_results;
    out.tail_from_root = std::sqrt(away.x * away.x + away.y * away.y + away.z * away.z);
    for (std::size_t bone : bones.driven) {
        const mmdm::Vec3 offset = where(pose[bone].world) - out.root_results;
        const float length = std::sqrt(offset.x * offset.x + offset.y * offset.y + offset.z * offset.z);
        if (length > out.driven_from_root)
            out.driven_from_root = length;
    }
    for (const mmdm::BonePose &bone : pose) {
        if (!finite_matrix(bone.world))
            out.all_finite = false;
    }
    return out;
}

double beat_ms() {
    return mmdm::session::phase_totals().phase[static_cast<int>(mmdm::session::Phase::RealTimeWorldAdvance)].ms;
}

//   控制器（IK）那一半也接上了：拖控制器不走骨的那条候选，它由求值之后、蒙皮之前那一半解出来写进求值结果，
//   所以"写回通道"必须发生在那一半之后。这一段把"通道里那根目标骨跟着控制器走"报到 stderr。
void parse_deltas(const std::string &list, std::vector<float> &out) {
    std::size_t at = 0;
    while (at <= list.size() && !list.empty()) {
        const std::size_t comma = list.find(',', at);
        out.push_back(static_cast<float>(std::strtod(list.substr(at, comma - at).c_str(), nullptr)));
        if (comma == std::string::npos)
            break;
        at = comma + 1;
    }
}

void probe_the_controller(Walk &walk, const std::string &project, const std::string &model, const std::string &motion,
                          mmdm::FrameIndex frame, const std::vector<float> &deltas) {
    if (!open_walk(walk, project, model, motion, mmdm::session::kPreviewRealTime, frame))
        std::exit(2);
    const mmdm::ModelAsset &instance = *walk.session.asset_of(0);
    const mmdm::InstanceTransform transform = walk.session.model_at(0)->static_half().transform();
    const std::vector<mmdm::Bone> &bones = instance.skeleton.bones;
    std::string controller;
    std::size_t effector = 0;
    for (const mmdm::Bone &bone : bones) {
        if (bone.ik.enabled && bone.ik.target >= 0) {
            controller = bone.name;
            effector = static_cast<std::size_t>(bone.ik.target);
            break;
        }
    }
    if (controller.empty()) {
        std::fprintf(stderr, "[PROBE] this model declares no IK chain: there is no controller to drag\n");
        return;
    }
    std::fprintf(stderr, "[PROBE] controller '%s' effector=%zu '%s'\n", controller.c_str(), effector,
                 bones[effector].name.c_str());
    float fed = 0.0f;
    for (std::size_t beat = 0; beat < deltas.size(); beat++) {
        fed += deltas[beat];
        mmdm::GestureOverride candidate;
        candidate.frame = frame;
        candidate.model_identity = walk.session.model_at(0)->model_identity();
        mmdm::GestureOverrideController entry;
        entry.name = controller;
        entry.has_position = true;
        entry.position = mmdm::Vec3{fed, 0.0f, 0.0f};
        candidate.put_controller(entry);
        walk.session.set_gesture_override(candidate);
        std::string problem;
        if (!walk.session.beat_the_gesture(frame, &problem)) {
            std::fprintf(stderr, "[PROBE] the controller drag frame was refused at beat %zu: %s\n", beat + 1,
                         problem.c_str());
            std::exit(2);
        }
        const std::vector<mmdm::BonePoseSample> &channel = walk.session.poses().at(0).bones;
        const std::vector<mmdm::ModelEvaluation> &results = walk.session.evaluator().results();
        const mmdm::Vec3 shown = where(results[0].bones[effector].world);
        const mmdm::Vec3 held = mmdm::instance_transform_point(transform, channel[effector].position);
        std::fprintf(stderr, "[PROBE] controller before beat=%zu fed=%.3f effector_picture=%s effector_channel=%s\n",
                     beat + 1, static_cast<double>(fed), vec_text(shown).c_str(), vec_text(held).c_str());
        if (!walk.session.continue_the_world_one_beat()) {
            std::fprintf(stderr, "[PROBE] the controller beat %zu did not advance the world\n", beat + 1);
            std::exit(2);
        }
    }
    walk.session.clear_gesture_override();
}

void probe_the_drag(Walk &walk, const std::string &project, const std::string &model, const std::string &motion,
                    mmdm::FrameIndex frame, const std::vector<float> &deltas, int release_at) {
    if (!open_walk(walk, project, model, motion, mmdm::session::kPreviewRealTime, frame))
        std::exit(2);
    const mmdm::ModelAsset &instance = *walk.session.asset_of(0);
    const mmdm::InstanceTransform transform = walk.session.model_at(0)->static_half().transform();
    const WatchedBones bones = watch_bones(instance);
    std::fprintf(
        stderr, "[PROBE] root=%zu '%s' tail=%zu '%s' driven=%zu instance_identity=%d\n", bones.root,
        bones.root < instance.skeleton.bones.size() ? instance.skeleton.bones[bones.root].name.c_str() : "-",
        bones.watch,
        bones.watch < instance.skeleton.bones.size() ? instance.skeleton.bones[bones.watch].name.c_str() : "-",
        bones.driven.size(), mmdm::instance_transform_is_identity(transform) ? 1 : 0);
    if (bones.driven.empty()) {
        std::fprintf(stderr, "[PROBE] this model carries no physics driven (mode 1) body: nothing to watch\n");
        return;
    }
    float fed = 0.0f;
    bool dropped = false;
    std::vector<mmdm::Vec3> previous;
    for (std::size_t beat = 0; beat < deltas.size(); beat++) {
        fed += deltas[beat];
        bool fed_the_candidate = false;
        if (!dropped && (deltas[beat] != 0.0f || beat == 0)) {
            mmdm::GestureOverride candidate;
            candidate.frame = frame;
            candidate.model_identity = walk.session.model_at(0)->model_identity();
            mmdm::GestureOverrideBone entry;
            entry.bone = static_cast<mmdm::BoneIndex>(bones.root);
            entry.has_translation = true;
            entry.translation = mmdm::Vec3{fed, 0.0f, 0.0f};
            candidate.put(entry);
            walk.session.set_gesture_override(candidate);
            fed_the_candidate = true;
        }
        std::string problem;
        if (!dropped && !walk.session.beat_the_gesture(frame, &problem)) {
            std::fprintf(stderr, "[PROBE] the drag frame was refused at beat %zu: %s\n", beat + 1, problem.c_str());
            std::exit(2);
        }
        const ProbeWhere before = read_where(walk, bones);
        std::fprintf(stderr,
                     "[PROBE] before beat=%zu fed=%.5f new_candidate=%d root_results=%s root_channel=%s"
                     " tail_results=%s tail_channel=%s\n",
                     beat + 1, static_cast<double>(fed), fed_the_candidate ? 1 : 0,
                     vec_text(before.root_results).c_str(), vec_text(before.root_channel).c_str(),
                     vec_text(before.tail_results).c_str(), vec_text(before.tail_channel).c_str());
        const double began = beat_ms();
        if (!walk.session.continue_the_world_one_beat()) {
            std::fprintf(stderr, "[PROBE] beat %zu did not advance the world\n", beat + 1);
            std::exit(2);
        }
        const double spent = beat_ms() - began;
        walk.beats++;
        if (release_at > 0 && static_cast<int>(beat) + 1 == release_at) {
            walk.session.clear_gesture_override();
            dropped = true;
            const ProbeWhere released = read_where(walk, bones);
            std::fprintf(stderr,
                         "[PROBE] released after beat=%zu root_results=%s root_channel=%s tail_results=%s"
                         " tail_channel=%s tail_from_root=%.5f\n",
                         beat + 1, vec_text(released.root_results).c_str(), vec_text(released.root_channel).c_str(),
                         vec_text(released.tail_results).c_str(), vec_text(released.tail_channel).c_str(),
                         static_cast<double>(released.tail_from_root));
        }
        const ProbeWhere after = read_where(walk, bones);
        float step = 0.0f;
        const std::vector<mmdm::BonePose> &pose = walk.session.evaluator().results()[0].bones;
        if (previous.size() == pose.size()) {
            for (std::size_t bone = 0; bone < pose.size(); bone++) {
                const mmdm::Vec3 moved = where(pose[bone].world) - previous[bone];
                const float length = std::sqrt(moved.x * moved.x + moved.y * moved.y + moved.z * moved.z);
                if (length > step)
                    step = length;
            }
        }
        previous.clear();
        for (const mmdm::BonePose &bone : pose)
            previous.push_back(where(bone.world));
        std::fprintf(stderr,
                     "[PROBE] after beat=%zu root_results=%s root_channel=%s tail_results=%s tail_channel=%s"
                     " tail_from_root=%.5f driven_from_root=%.5f max_step=%.5f max_speed=%.3f finite=%d"
                     " beat_ms=%.4f\n",
                     beat + 1, vec_text(after.root_results).c_str(), vec_text(after.root_channel).c_str(),
                     vec_text(after.tail_results).c_str(), vec_text(after.tail_channel).c_str(),
                     static_cast<double>(after.tail_from_root), static_cast<double>(after.driven_from_root),
                     static_cast<double>(step), static_cast<double>(step) * 30.0, after.all_finite ? 1 : 0, spent);
    }
    walk.session.clear_gesture_override();
}

}

int main(int argc, char **argv) {
    std::string model;
    std::string motion;
    std::string project;
    long long frame = 0;
    int steps = 3;
    std::vector<float> deltas;
    std::vector<float> controller_deltas;
    std::vector<float> midframe_deltas;
    int release_at = 0;
    for (int i = 1; i < argc; i++) {
        const std::string argument = argv[i];
        if (argument == "--model" && i + 1 < argc) {
            model = argv[++i];
        } else if (argument == "--motion" && i + 1 < argc) {
            motion = argv[++i];
        } else if (argument == "--project" && i + 1 < argc) {
            project = argv[++i];
        } else if (argument == "--frame" && i + 1 < argc) {
            frame = std::strtol(argv[++i], nullptr, 10);
        } else if (argument == "--steps" && i + 1 < argc) {
            steps = static_cast<int>(std::strtol(argv[++i], nullptr, 10));
        } else if (argument == "--probe-two-models") {
            const int count = i + 1 < argc ? static_cast<int>(std::strtol(argv[i + 1], nullptr, 10)) : 3;
            if (i + 1 < argc)
                i++;
            Walk two;
            probe_two_models(two, project, static_cast<mmdm::FrameIndex>(frame), count > 0 ? count : 3);
            std::printf("INSTRUMENT version=1 lines=0 cells=2\n");
            return 0;
        } else if (argument == "--probe-midframe" && i + 1 < argc) {
            parse_deltas(argv[++i], midframe_deltas);
        } else if (argument == "--probe-controller" && i + 1 < argc) {
            parse_deltas(argv[++i], controller_deltas);
        } else if (argument == "--probe-release-at" && i + 1 < argc) {
            release_at = static_cast<int>(std::strtol(argv[++i], nullptr, 10));
        } else if (argument == "--probe-deltas" && i + 1 < argc) {
            parse_deltas(argv[++i], deltas);
        } else {
            std::fprintf(stderr, "[FAIL] unknown argument '%s'\n", argument.c_str());
            return 2;
        }
    }
    if (project.empty() && (model.empty() || motion.empty())) {
        std::fprintf(stderr, "[FAIL] --model and --motion are required (or --project instead)\n");
        return 2;
    }
    if (frame < 0 || steps < 1) {
        std::fprintf(stderr, "[FAIL] --frame must not be negative and --steps must be at least 1\n");
        return 2;
    }

    if (!deltas.empty()) {
        Walk probe;
        probe_the_drag(probe, project, model, motion, static_cast<mmdm::FrameIndex>(frame), deltas, release_at);
        std::printf("INSTRUMENT version=1 lines=0 cells=2\n");
        return 0;
    }
    if (!midframe_deltas.empty()) {
        Walk probe;
        midframe_drags(probe, project, model, motion, static_cast<mmdm::FrameIndex>(frame), midframe_deltas);
        for (const Point &point : probe.points) {
            std::printf("KEEP name=%s drag_root_channel_x=%s watch_channel_x=%s watch_picture_x=%s"
                        " watch_is_the_picture=%d watch_from_root=%s cells=5\n",
                        point.name.c_str(), point.drag_root_channel_x.c_str(), point.watch_channel_x.c_str(),
                        point.watch_picture_x.c_str(), point.watch_is_the_picture, point.watch_from_root.c_str());
        }
        std::printf("INSTRUMENT version=1 lines=0 cells=2\n");
        return 0;
    }
    if (!controller_deltas.empty()) {
        Walk probe;
        probe_the_controller(probe, project, model, motion, static_cast<mmdm::FrameIndex>(frame), controller_deltas);
        std::printf("INSTRUMENT version=1 lines=0 cells=2\n");
        return 0;
    }

    Walk beats;
    same_frame_beats(beats, project, model, motion, static_cast<mmdm::FrameIndex>(frame), steps);
    Walk walk;
    frame_walk(walk, project, model, motion, static_cast<mmdm::FrameIndex>(frame), steps);
    Walk drag;
    dragged(drag, project, model, motion, static_cast<mmdm::FrameIndex>(frame));
    Walk held;
    held_beats(held, project, model, motion, static_cast<mmdm::FrameIndex>(frame), steps);
    Walk dragged_walk;
    dragged_beats(dragged_walk, project, model, motion, static_cast<mmdm::FrameIndex>(frame), steps);
    Walk midframe;
    midframe_drags(midframe, project, model, motion, static_cast<mmdm::FrameIndex>(frame), {0.5f, 1.0f, 1.5f});

    std::vector<Point> points;
    points.insert(points.end(), beats.points.begin(), beats.points.end());
    points.insert(points.end(), walk.points.begin(), walk.points.end());
    points.insert(points.end(), drag.points.begin(), drag.points.end());
    points.insert(points.end(), held.points.begin(), held.points.end());
    points.insert(points.end(), dragged_walk.points.begin(), dragged_walk.points.end());
    points.insert(points.end(), midframe.points.begin(), midframe.points.end());

    std::printf("INSTRUMENT version=1 lines=%zu cells=2\n", points.size());
    for (const Point &point : points) {
        std::printf("KEEP name=%s frames=%d beats=%d runtime_builds=%lld sampler_builds=%lld fk=%lld"
                    " fk_per_model=%s write_backs=%lld after_physics=%lld pose_serial=%lld skin_count=%lld"
                    " skinned_vertices=%lld skin_containers=%lld bone_matrix_rows=%lld bone_matrix_bytes=%lld"
                    " morph_weight_bytes=%lld streams=%lld batch=%s drag_root_channel_x=%s watch_channel_x=%s"
                    " watch_picture_x=%s watch_is_the_picture=%d watch_from_root=%s cells=23\n",
                    point.name.c_str(), point.frames, point.beats, point.runtime_builds, point.sampler_builds, point.fk,
                    point.fk_per_model.c_str(), point.write_backs, point.after_physics, point.pose_serial,
                    point.skin_count, point.skinned_vertices, point.skin_containers, point.bone_matrix_rows,
                    point.bone_matrix_bytes, point.morph_weight_bytes, point.streams, point.batch.c_str(),
                    point.drag_root_channel_x.c_str(), point.watch_channel_x.c_str(), point.watch_picture_x.c_str(),
                    point.watch_is_the_picture, point.watch_from_root.c_str());
    }
    return 0;
}
