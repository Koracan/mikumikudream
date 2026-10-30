// 机读行：每个测点一行，每行一件事实。判据只读这些行，不读 src/ 下的文本，也不读墙钟。
//
// 这一支器械驱动产品自己的会话（窗口驱动的那一个 class），把四种"这一拍"走一遍：同帧连推几拍、
// 换帧、一条候选姿态落在一根骨上、以及一条候选姿态握在手里连推几拍。每个测点报出这一拍到底重建了
// 多少东西：求值运行态建了几次、采样器绑了几次、蒙皮路径上写了几个顶点、为它们新建了几个容器、
// 装配蒙了几次、这一批的身份与字节。
#include "report/digest.h"
#include "session/session_state.h"
#include "session/timeline.h"
#include "session/viewport_scene.h"

#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

namespace {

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
};

struct Walk {
    mmdm::gui::TimelineSession session;
    mmdm::gui::ViewportAssembly assembly;
    std::vector<Point> points;
    std::string last_identity;
    long long streams = 0;
    long long skinned_vertices = 0;
    long long skin_containers = 0;
    int frames = 0;
    int beats = 0;
};

//   这一份姿态蒙出来的那一批顶点（整条流的字节）。同一个数 = 同一个画面。
std::string batch_digest(const mmdm::gui::ViewportScene &scene) {
    if (!scene.ok)
        return "refused";
    return mmdm::gui::viewport_scene_digest(scene);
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
    mmdm::gui::SessionSceneRequest request;
    request.frame = walk.session.display_frame();
    request.width = 1280;
    request.height = 800;
    const mmdm::gui::ViewportScene scene = mmdm::gui::assemble_viewport_scene(request, walk.session, &walk.assembly);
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
    walk.points.push_back(point);
}

bool open_walk(Walk &walk, const std::string &project, const std::string &model, const std::string &motion,
               const std::string &preview, mmdm::FrameIndex frame) {
    mmdm::gui::TimelineRequest request;
    request.preview = preview;
    request.profile = "stable";
    request.start_frame = 0;
    request.project_load_path = project;
    mmdm::gui::SessionFiles files;
    files.model = model;
    files.motion = motion;
    std::string error;
    if (!mmdm::gui::open_and_load(walk.session, request, files, &error)) {
        std::fprintf(stderr, "[FAIL] the session does not come up: %s\n", error.c_str());
        return false;
    }
    walk.session.go_to(frame);
    if (!walk.session.last_error().empty()) {
        std::fprintf(stderr, "[FAIL] the session cannot stand on frame %lld: %s\n", static_cast<long long>(frame),
                     walk.session.last_error().c_str());
        return false;
    }
    return true;
}

//   同一帧连推几拍：世界每拍都真的往前走了，而这一份姿态可以一直不动（刚体不在骨上时就是这样）。
void same_frame_beats(Walk &walk, const std::string &project, const std::string &model, const std::string &motion,
                      mmdm::FrameIndex frame, int beats) {
    if (!open_walk(walk, project, model, motion, mmdm::kPreviewRealTime, frame))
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
    if (!open_walk(walk, project, model, motion, mmdm::kPreviewExport, frame))
        std::exit(2);
    measure(walk, "walk/opened");
    for (int step = 1; step <= frames; step++) {
        if (frame + step > walk.session.timeline_end())
            break;
        walk.session.go_to(frame + step);
        if (!walk.session.last_error().empty()) {
            std::fprintf(stderr, "[FAIL] the session cannot stand on frame %lld: %s\n",
                         static_cast<long long>(frame + step), walk.session.last_error().c_str());
            std::exit(2);
        }
        walk.frames++;
        measure(walk, "walk/frame-" + std::to_string(step));
    }
}

//   一条候选姿态落在一根骨上：这是拖动喂给求值的那一格（不是编辑数据，没有落笔）。
void dragged(Walk &walk, const std::string &project, const std::string &model, const std::string &motion,
             mmdm::FrameIndex frame) {
    if (!open_walk(walk, project, model, motion, mmdm::kPreviewExport, frame))
        std::exit(2);
    measure(walk, "drag/opened");
    const std::size_t bones = walk.session.scene().models[0].skeleton().bones.size();
    mmdm::GestureOverride candidate;
    candidate.model = 0;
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
    if (!open_walk(walk, project, model, motion, mmdm::kPreviewRealTime, frame))
        std::exit(2);
    measure(walk, "held/opened");
    const std::size_t bones = walk.session.scene().models[0].skeleton().bones.size();
    for (int beat = 1; beat <= beats; beat++) {
        mmdm::GestureOverride candidate;
        candidate.model = 0;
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

}

int main(int argc, char **argv) {
    std::string model;
    std::string motion;
    std::string project;
    long long frame = 0;
    int steps = 3;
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

    Walk beats;
    same_frame_beats(beats, project, model, motion, static_cast<mmdm::FrameIndex>(frame), steps);
    Walk walk;
    frame_walk(walk, project, model, motion, static_cast<mmdm::FrameIndex>(frame), steps);
    Walk drag;
    dragged(drag, project, model, motion, static_cast<mmdm::FrameIndex>(frame));
    Walk held;
    held_beats(held, project, model, motion, static_cast<mmdm::FrameIndex>(frame), steps);

    std::vector<Point> points;
    points.insert(points.end(), beats.points.begin(), beats.points.end());
    points.insert(points.end(), walk.points.begin(), walk.points.end());
    points.insert(points.end(), drag.points.begin(), drag.points.end());
    points.insert(points.end(), held.points.begin(), held.points.end());

    std::printf("INSTRUMENT version=1 lines=%zu cells=2\n", points.size());
    for (const Point &point : points) {
        std::printf("KEEP name=%s frames=%d beats=%d runtime_builds=%lld sampler_builds=%lld fk=%lld"
                    " fk_per_model=%s write_backs=%lld after_physics=%lld pose_serial=%lld skin_count=%lld"
                    " skinned_vertices=%lld skin_containers=%lld bone_matrix_rows=%lld bone_matrix_bytes=%lld"
                    " morph_weight_bytes=%lld streams=%lld batch=%s cells=18\n",
                    point.name.c_str(), point.frames, point.beats, point.runtime_builds, point.sampler_builds, point.fk,
                    point.fk_per_model.c_str(), point.write_backs, point.after_physics, point.pose_serial,
                    point.skin_count, point.skinned_vertices, point.skin_containers, point.bone_matrix_rows,
                    point.bone_matrix_bytes, point.morph_weight_bytes, point.streams, point.batch.c_str());
    }
    return 0;
}
