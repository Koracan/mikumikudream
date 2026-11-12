// 机读行：每一段一行，每行一件事实。判据只读这些行，不读 src/ 下的文本，也不读墙钟。
//
// 这一支器械驱动产品自己的会话（窗口驱动的那一个 class）：以某一条预览开会话、读一帧、走一拍让世界站在
// 游标上，然后在同一帧上编辑一根宿主骨，再读一次这一帧，报出这一次世界重建的理由与 rewinds 涨了几格。
// 对照段是同一份脚本去掉那一笔编辑。
#include "core/__TO_REMOVE_operator_call.h"
#include "eval/motion_edit.h"
#include "session/app_session.h"
#include "session/session_state.h"
#include "session/timeline.h"

#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

namespace {

struct ArmReading {
    std::string name;
    std::string reason;
    long long rewinds = 0;
    long long beats = 0;
    bool on_cursor = false;
    long long host_bodies = 0;
};

//   第一根载着刚体的骨，以及载在这根骨上的刚体数：宿主骨这个说法在读数里自己站得住。
int the_host_bone_of(const mmdm::ModelAsset &model, long long *bodies) {
    int host = -1;
    *bodies = 0;
    for (const mmdm::RigidBody &body : model.rigid_bodies) {
        if (body.bone < 0 || static_cast<std::size_t>(body.bone) >= model.skeleton.bones.size())
            continue;
        if (host < 0)
            host = body.bone;
        if (body.bone == host)
            ++(*bodies);
    }
    return host;
}

bool open_session(mmdm::session::TimelineSession &session, const std::string &preview, const std::string &model,
                  const std::string &motion, std::string *error) {
    mmdm::session::TimelineRequest request;
    request.preview = preview;
    request.profile = "stable";
    request.start_frame = 0;
    mmdm::session::SessionFiles files;
    files.model = model;
    files.motion = motion;
    return mmdm::session::open_and_load(session, request, files, error);
}

ArmReading run_arm(const std::string &name, const std::string &preview, const std::string &model,
                   const std::string &motion, mmdm::FrameIndex frame, bool edit) {
    ArmReading reading;
    reading.name = name;
    mmdm::session::DerivedStore derived;
    mmdm::session::TimelineSession session(derived);
    std::string error;
    if (!open_session(session, preview, model, motion, &error)) {
        std::fprintf(stderr, "[FAIL] the session does not come up: %s\n", error.c_str());
        std::exit(2);
    }
    const mmdm::session::TimelineFrameSample reached =
        session.go_to(frame, session.the_start_point_of_the_preview());
    if (!reached.problem.empty()) {
        std::fprintf(stderr, "[FAIL] the session cannot stand on frame %lld: %s\n", static_cast<long long>(frame),
                     reached.problem.c_str());
        std::exit(2);
    }
    if (!session.continue_the_world_one_beat()) {
        std::fprintf(stderr, "[FAIL] %s: one beat did not advance the world at frame %lld\n", name.c_str(),
                     static_cast<long long>(frame));
        std::exit(2);
    }
    reading.beats = 1;
    const long long rewinds_before = session.rewinds();
    if (edit) {
        long long host_bodies = 0;
        const int host = the_host_bone_of(*session.asset_of(0), &host_bodies);
        reading.host_bodies = host_bodies;
        if (host < 0) {
            std::fprintf(stderr,
                         "[FAIL] %s: this model has no bone with a rigid body on it, so there is no host"
                         " bone to edit\n",
                         name.c_str());
            std::exit(2);
        }
        const mmdm::Quat turn = mmdm::quat_from_axis_angle(mmdm::Vec3{0.0f, 0.0f, 1.0f}, 0.35f);
        mmdm::session::DerivedStore app_derived;
        mmdm::session::AppPictureInHand the_picture;
        mmdm::session::AppVerdict verdict;
        mmdm::session::AppSession app(app_derived, the_picture, verdict);
        mmdm::WritingContext ctx(app);
        ctx.read.edit = &session.edit();
        ctx.read.assets = mmdm::session::model_assets_of(session.edit(), session.assets());
        ctx.read.active_model = 0;
        mmdm::BoneKeyEdit key;
        key.model = 0;
        key.bone = session.asset_of(0)->skeleton.bones[static_cast<std::size_t>(host)].name;
        key.frame = frame;
        key.has_rotation = true;
        key.rotation = mmdm::Vec4{turn.x, turn.y, turn.z, turn.w};
        mmdm::EditOutcome written = mmdm::apply_bone_key_edit(ctx, mmdm::BoneKeyEditKind::Set, key);
        if (!written.ok || !written.changed) {
            std::fprintf(stderr, "[FAIL] %s: the bone key was not written (%s)\n", name.c_str(),
                         written.message.c_str());
            std::exit(2);
        }
        //  这一笔落在会话上：走门的那条路上由口交出去，这一支自己造借条的器械于是自己交。
        written.the_edit.land(session);
    }
    const mmdm::session::TimelineFrameSample &sample =
        session.go_to(frame, session.the_start_point_of_the_preview());
    if (!reached.problem.empty()) {
        std::fprintf(stderr, "[FAIL] %s: the frame was not read again: %s\n", name.c_str(),
                     reached.problem.c_str());
        std::exit(2);
    }
    reading.reason = sample.world_rebuild_reason;
    reading.rewinds = session.rewinds() - rewinds_before;
    //   读完之后世界是不是就站在这一帧上：由产品自己那一句读数回答，位置本身不进这一行。
    reading.on_cursor = session.world_stands_on_the_cursor();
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

    const mmdm::FrameIndex at = static_cast<mmdm::FrameIndex>(frame);
    std::vector<ArmReading> readings;
    readings.push_back(run_arm("real-time/no-edit", mmdm::session::kPreviewRealTime, model, motion, at, false));
    readings.push_back(run_arm("real-time/same-frame-edit", mmdm::session::kPreviewRealTime, model, motion, at, true));
    readings.push_back(run_arm("export/no-edit", mmdm::session::kPreviewExport, model, motion, at, false));
    readings.push_back(run_arm("export/same-frame-edit", mmdm::session::kPreviewExport, model, motion, at, true));

    std::printf("INSTRUMENT version=1 lines=%zu cells=2\n", readings.size());
    for (const ArmReading &reading : readings) {
        std::printf("RERUN name=%s reason=%s rewinds=%lld beats=%lld on_cursor=%d host_bodies=%lld cells=6\n",
                    reading.name.c_str(), reading.reason.c_str(), reading.rewinds, reading.beats,
                    reading.on_cursor ? 1 : 0, reading.host_bodies);
    }
    return 0;
}
