// 机读行：每个场景一行，每行一件事实。判据只读这些行，不读 src/ 下的文本，也不读墙钟。
//
// 这一支器械驱动产品自己的会话（窗口驱动的那一个 class），把实时预览的每一拍走一遍，报出那一拍
// 到底跑了什么：整趟求值的 FK 那一趟、物理写回、物理写回之后那一趟各跑了几次，三条快路条件各成立
// 吗，以及走完之后画面那一批姿态的摘要。
#include "report/digest.h"
#include "session/session_state.h"
#include "session/timeline.h"

#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

namespace {

struct BeatReading {
    std::string name;
    bool advanced = false;
    long long fk = 0;
    long long write_backs = 0;
    long long after_physics = 0;
    bool same_frame = false;
    bool edit_unchanged = false;
    bool on_cursor = false;
    std::string pose;
};

//   画面那一批姿态：每根骨头的世界矩阵与局部矩阵，加上每个模型的 morph 权重。
std::string pose_digest(const mmdm::SkeletonEvaluator &evaluator) {
    mmdm::DigestBuilder digest;
    for (const mmdm::ModelEvaluation &model : evaluator.results()) {
        for (const mmdm::BonePose &bone : model.bones) {
            float block[32];
            for (int k = 0; k < 16; k++) {
                block[k] = bone.world.m[k];
                block[16 + k] = bone.local.m[k];
            }
            digest.floats(block, 32);
        }
        digest.floats(model.morph_weights.data(), model.morph_weights.size());
    }
    return digest.hex();
}

bool open_session(mmdm::gui::TimelineSession &session, const std::string &model, const std::string &motion,
                  std::string *error) {
    mmdm::gui::TimelineRequest request;
    request.preview = mmdm::kPreviewRealTime;
    request.profile = "stable";
    request.start_frame = 0;
    mmdm::gui::SessionFiles files;
    files.model = model;
    files.motion = motion;
    return mmdm::gui::open_and_load(session, request, files, error);
}

struct Scenario {
    const char *name;
    int beats;
    bool bump_the_edit_version;
    bool move_the_cursor;
    bool ask_about_another_frame;
};

BeatReading run_scenario(const Scenario &scenario, const std::string &model, const std::string &motion,
                         mmdm::FrameIndex frame) {
    BeatReading reading;
    reading.name = scenario.name;
    mmdm::gui::TimelineSession session;
    std::string error;
    if (!open_session(session, model, motion, &error)) {
        std::fprintf(stderr, "[FAIL] the session does not come up: %s\n", error.c_str());
        std::exit(2);
    }
    session.go_to(frame);
    const mmdm::SkeletonEvaluator &evaluator = session.evaluator();
    const long long fk_before = evaluator.fk_passes();
    const long long write_backs_before = evaluator.write_backs();
    const long long after_physics_before = evaluator.after_physics_passes();

    if (scenario.move_the_cursor) {
        const mmdm::FrameIndex start = static_cast<mmdm::FrameIndex>(session.meta().start_frame);
        const mmdm::FrameIndex end = session.timeline_end();
        const mmdm::FrameIndex cursor = frame > start ? frame - 1 : frame + 1;
        if (cursor > end || !session.move_cursor(cursor)) {
            std::fprintf(stderr, "[FAIL] the cursor could not be moved off frame %lld\n",
                         static_cast<long long>(frame));
            std::exit(2);
        }
    }
    if (scenario.bump_the_edit_version)
        session.note_edit_data_may_have_changed();

    const mmdm::FrameIndex asked = scenario.ask_about_another_frame ? frame + 1 : frame;
    const mmdm::gui::TimelineSession::SameFrameConditions conditions = session.same_frame_conditions(asked);
    reading.same_frame = conditions.same_frame;
    reading.edit_unchanged = conditions.edit_version_unchanged;
    reading.on_cursor = conditions.on_the_cursor;

    for (int beat = 0; beat < scenario.beats; beat++) {
        if (scenario.bump_the_edit_version && beat > 0)
            session.note_edit_data_may_have_changed();
        reading.advanced = session.continue_the_world_one_beat();
    }
    reading.fk = evaluator.fk_passes() - fk_before;
    reading.write_backs = evaluator.write_backs() - write_backs_before;
    reading.after_physics = evaluator.after_physics_passes() - after_physics_before;
    reading.pose = pose_digest(evaluator);
    return reading;
}

}

int main(int argc, char **argv) {
    std::string model;
    std::string motion;
    long long frame = 0;
    for (int i = 1; i < argc; i++) {
        const std::string argument = argv[i];
        if (argument == "--model" && i + 1 < argc) {
            model = argv[++i];
        } else if (argument == "--motion" && i + 1 < argc) {
            motion = argv[++i];
        } else if (argument == "--frame" && i + 1 < argc) {
            frame = std::strtol(argv[++i], nullptr, 10);
        } else {
            std::fprintf(stderr, "[FAIL] unknown argument '%s'\n", argument.c_str());
            return 2;
        }
    }
    if (model.empty() || motion.empty()) {
        std::fprintf(stderr, "[FAIL] --model and --motion are required\n");
        return 2;
    }
    if (frame < 0) {
        std::fprintf(stderr, "[FAIL] --frame must not be negative\n");
        return 2;
    }

    const Scenario scenarios[] = {
        {"same-frame", 1, false, false, false},
        {"edit-version-changed", 1, true, false, false},
        {"cursor-moved", 1, false, true, false},
        {"another-frame", 0, false, false, true},
        {"three-beats-same-frame", 3, false, false, false},
        {"three-beats-whole-trip", 3, true, false, false},
    };
    std::vector<BeatReading> readings;
    for (const Scenario &scenario : scenarios)
        readings.push_back(run_scenario(scenario, model, motion, static_cast<mmdm::FrameIndex>(frame)));

    std::printf("INSTRUMENT version=1 lines=%zu cells=2\n", readings.size());
    for (const BeatReading &reading : readings) {
        std::printf("BEAT name=%s advanced=%d fk=%lld write_backs=%lld after_physics=%lld same_frame=%d "
                    "edit_unchanged=%d on_cursor=%d pose=%s cells=9\n",
                    reading.name.c_str(), reading.advanced ? 1 : 0, reading.fk, reading.write_backs,
                    reading.after_physics, reading.same_frame ? 1 : 0, reading.edit_unchanged ? 1 : 0,
                    reading.on_cursor ? 1 : 0, reading.pose.c_str());
    }
    return 0;
}
