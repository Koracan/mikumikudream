// 机读行：一个测点一行，每行一件事实。判据只读这些行，不读 src/ 下的文本，也不读墙钟。
//
// 这一支器械拿产品自己的会话（窗口驱动的那一个 class）与算子调用口，把「一次调用前后代次差多少」自报成两行：
// 一次只读的调用（代次不该动）与一次换掉项目层的调用（代次该动）。两个数都取自产品自己：
// 一层是口在调用两头读到的那个号，另一层是器械在调用前后直接问会话拿到的号。
#include "operators/interaction_context.h"
#include "operators/registry.h"
#include "registration/registration.h"
#include "session/app_session.h"

#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

namespace {

//  口在同一次调用两头读到的那个号，以及这一次调用的判词。
struct Watched {
    long long before = 0;
    long long after = 0;
    std::string status = "none";
};

class TheOutermostCall final : public mmdm::OperatorCallListener {
  public:
    explicit TheOutermostCall(Watched &watched) : watched_(watched) {}
    ~TheOutermostCall() override { mmdm::OperatorDoor::instance().stop_listening(*this); }
    TheOutermostCall(const TheOutermostCall &) = delete;
    TheOutermostCall &operator=(const TheOutermostCall &) = delete;

    void note_the_call(const mmdm::OperatorCallEvent &the_call) override {
        if (the_call.depth != 1)
            return;
        watched_.before = the_call.session_generation_before;
        watched_.after = the_call.session_generation_after;
        watched_.status = mmdm::call_status_name(the_call.status);
    }

  private:
    Watched &watched_;
};

mmdm::CallStatus call_the_door(mmdm::session::AppSession &session, const std::string &name,
                               const mmdm::Params &params) {
    mmdm::WritingContext context(session);
    context.read.surface = "the generation instrument";
    mmdm::OperatorResult answer;
    std::string problem;
    return mmdm::OperatorDoor::instance().call(name, params, answer, context, session.timeline_session(), &problem);
}

void say(std::vector<std::string> &rows, const char *name, const Watched &watched, long long session_before,
         long long session_after, const std::string &project) {
    char buffer[1024];
    std::snprintf(buffer, sizeof(buffer),
                  "PROJECT name=%s generation_before=%lld generation_after=%lld session_before=%lld session_after=%lld"
                  " project_after=%s status=%s cells=7",
                  name, watched.before, watched.after, session_before, session_after,
                  project.empty() ? "-" : project.c_str(), watched.status.c_str());
    rows.push_back(buffer);
}

} // namespace

int main(int argc, char **argv) {
    std::string project;
    for (int i = 1; i < argc; i++) {
        const std::string argument = argv[i];
        if (argument == "--project" && i + 1 < argc) {
            project = argv[++i];
        } else {
            std::fprintf(stderr, "[FAIL] unknown argument '%s'\n", argument.c_str());
            return 2;
        }
    }
    if (project.empty()) {
        std::fprintf(stderr, "[FAIL] --project is required (the project this instrument opens before it swaps)\n");
        return 2;
    }
    mmdm::install_the_operators_or_stop();

    mmdm::session::DerivedStore derived;
    //  这一支器械也是宿主：手里那一张画面与上一句判词由它持有，与真的宿主同一条边。
    mmdm::session::AppPictureInHand the_picture;
    mmdm::session::AppVerdict verdict;
    mmdm::session::AppSession session{derived, the_picture, verdict, mmdm::session::HostFacts{}};
    mmdm::Params opening;
    opening["path"] = project;
    if (call_the_door(session, "open_project", opening) != mmdm::CallStatus::Ran) {
        std::fprintf(stderr, "[FAIL] the project this instrument opened did not open: %s\n", project.c_str());
        return 2;
    }

    std::vector<std::string> rows;
    {
        //  一次只读的调用：代次自己不该动（这个号说的是"换了一份会话"，不是"跑过一次算子"）。
        Watched watched;
        TheOutermostCall listener(watched);
        mmdm::OperatorDoor::instance().listen(listener);
        const long long before = session.session_generation();
        call_the_door(session, "state", {});
        const long long after = session.session_generation();
        say(rows, "a-reading", watched, before, after, session.project_path());
    }
    {
        //  一次换掉项目层的调用：调用两头一比，必须答"这一次改动了会话"。
        Watched watched;
        TheOutermostCall listener(watched);
        mmdm::OperatorDoor::instance().listen(listener);
        const long long before = session.session_generation();
        call_the_door(session, "new_project", {});
        const long long after = session.session_generation();
        say(rows, "new-project", watched, before, after, session.project_path());
    }

    std::printf("INSTRUMENT version=1 lines=%zu cells=2\n", rows.size());
    for (const std::string &one : rows)
        std::printf("%s\n", one.c_str());
    return 0;
}
