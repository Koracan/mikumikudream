// Machine-readable lines: one line per step, one fact per cell. The judge reads these lines only.
//
// 器械：驱动产品的会话，把游标在相邻两帧之间来回擦，再在同一帧上换一次选择、握一份候选。
// 每一步自报视图身份、视图的帧键、画面键、这一帧答不答得了（cache=hit/miss/off）与命中、失准计数。
#include "session/derived_store.h"
#include "session/timeline.h"
#include "session/view.h"
#include "session/view_write.h"

#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

namespace {

using namespace mmdm;
using namespace mmdm::session;

struct Walk {
    DerivedStore derived;
    TimelineSession session{derived};
    std::vector<std::string> rows;
};

long long invalidations(TimelineSession &session) {
    long long total = 0;
    for (long long one : session.cache_invalidations_by_model())
        total += one;
    return total;
}

void note(Walk &walk, const std::string &name, const TimelineFrameSample &sample) {
    TimelineSession &session = walk.session;
    char buffer[512];
    std::snprintf(buffer, sizeof(buffer),
                  "VIEW name=%s frame=%d cache=%s view=%s frame_key=%s picture=%s hits=%lld misses=%lld"
                  " invalidations=%lld cells=9",
                  name.c_str(), static_cast<int>(session.view().cursor()),
                  sample.cache.empty() ? "-" : sample.cache.c_str(), session.view().identity().hex().c_str(),
                  session.view().frame_key().hex().c_str(), session.view().picture_key().hex().c_str(),
                  session.cache_hits(), session.cache_misses(), invalidations(session));
    walk.rows.push_back(buffer);
}

bool open_walk(Walk &walk, const std::string &model, const std::string &motion, FrameIndex frame) {
    TimelineRequest request;
    request.preview = kPreviewExport;
    request.profile = "none";
    request.start_frame = 0;
    request.frame_cache = true;
    SessionFiles files;
    files.model = model;
    files.motion = motion;
    std::string error;
    if (!open_and_load(walk.session, request, files, &error)) {
        std::fprintf(stderr, "[FAIL] the session does not come up: %s\n", error.c_str());
        return false;
    }
    if (walk.session.timeline_end() <= frame + 1) {
        std::fprintf(stderr, "[FAIL] this fixture is too short to scrub: its timeline ends at frame %d\n",
                     static_cast<int>(walk.session.timeline_end()));
        return false;
    }
    return true;
}

}

int main(int argc, char **argv) {
    std::string model;
    std::string motion;
    long long first = 0;
    for (int i = 1; i < argc; i++) {
        const std::string argument = argv[i];
        if (argument == "--model" && i + 1 < argc) {
            model = argv[++i];
        } else if (argument == "--motion" && i + 1 < argc) {
            motion = argv[++i];
        } else if (argument == "--frame" && i + 1 < argc) {
            first = std::strtol(argv[++i], nullptr, 10);
        } else {
            std::fprintf(stderr, "[FAIL] unknown argument '%s'\n", argument.c_str());
            return 2;
        }
    }
    if (model.empty() || motion.empty()) {
        std::fprintf(stderr, "[FAIL] --model and --motion are required\n");
        return 2;
    }
    if (first < 0) {
        std::fprintf(stderr, "[FAIL] --frame must not be negative\n");
        return 2;
    }

    Walk walk;
    const FrameIndex a = static_cast<FrameIndex>(first);
    if (!open_walk(walk, model, motion, a))
        return 2;
    if (walk.session.models() == 0) {
        std::fprintf(stderr, "[FAIL] the session holds no model: nothing to scrub over\n");
        return 2;
    }
    const FrameIndex b = a + 1;
    const int identity = walk.session.model_at(0)->model_identity();

    note(walk, "scrub/at-a", walk.session.go_to(a, walk.session.the_start_point_of_the_preview()));
    note(walk, "scrub/at-b", walk.session.go_to(b, walk.session.the_start_point_of_the_preview()));
    note(walk, "scrub/back-at-a", walk.session.go_to(a, walk.session.the_start_point_of_the_preview()));

    walk.session.take_the_view(write_the_selection(
        walk.session.view(), the_selection_after_a_bone_click(walk.session.view().selection(), 0, SelectMode::Replace)));
    note(walk, "selection/at-a", walk.session.go_to(a, walk.session.the_start_point_of_the_preview()));
    note(walk, "scrub/at-b-again", walk.session.go_to(b, walk.session.the_start_point_of_the_preview()));
    note(walk, "scrub/back-at-a-after-the-selection", walk.session.go_to(a, walk.session.the_start_point_of_the_preview()));

    GestureOverride candidate;
    GestureOverrideBone entry;
    entry.bone = 0;
    entry.has_rotation = true;
    entry.rotation = quat_from_axis_angle(Vec3{0.0f, 0.0f, 1.0f}, 0.2f);
    candidate = candidate.placed_on(a, identity);
    candidate.put(entry);
    walk.session.set_gesture_override(candidate);
    note(walk, "candidate/at-a", walk.session.go_to(a, walk.session.the_start_point_of_the_preview()));

    walk.session.clear_gesture_override();
    note(walk, "candidate/dropped", walk.session.go_to(a, walk.session.the_start_point_of_the_preview()));

    //   抬头先写：读者先认这一行，再按它数的行数逐行认标签。
    std::printf("INSTRUMENT version=1 lines=%d cells=2\n", static_cast<int>(walk.rows.size()));
    for (const std::string &row : walk.rows)
        std::printf("%s\n", row.c_str());
    if (!walk.session.last_error().empty()) {
        std::fprintf(stderr, "[FAIL] a scrub was refused: %s\n", walk.session.last_error().c_str());
        return 2;
    }
    return 0;
}
