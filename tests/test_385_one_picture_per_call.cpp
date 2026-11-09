// 机读行：一个测点一行，每行一件事实。判据只读这些行，不读 src/ 下的文本，也不读墙钟。
//
// 这一支器械驱动产品自己的会话（窗口驱动的那一个 class）与算子调用口，把"这一次调用交出去的那一张画面"
// 自报成几格：这一次调用装了几次（相位表那一格，与 phases 算子读的是同一处）、装出来的那一对像素、
// 产品自己写到盘上的那张图叫什么、同一个调用里两个读者拿到的是不是同一张。
#include "operators/interaction_context.h"
#include "operators/registry.h"
#include "registration/registration.h"
#include "session/app_session.h"
#include "session/phase_ledger.h"
#include "session/viewport_scene.h"

#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

namespace {

struct Picture {
    int width = 0;
    int height = 0;
    bool ok = false;
    std::string digest;
};

Picture picture_of(const mmdm::session::AppViewport &view) {
    Picture picture;
    picture.width = view.width;
    picture.height = view.height;
    picture.ok = view.ok;
    picture.digest = mmdm::session::viewport_scene_digest(view.scene);
    return picture;
}

bool the_same_picture(const Picture &one, const Picture &other) {
    return one.width == other.width && one.height == other.height && one.ok == other.ok && one.digest == other.digest;
}

//  装配发生了几次：相位表那一格，一次装配加一（phases 算子的读者读的也是它）。
long long assemblies() {
    return mmdm::session::phase_totals().phase[static_cast<int>(mmdm::session::Phase::ViewportAssembly)].calls;
}

std::string cell(const char *key, long long value) { return std::string(key) + "=" + std::to_string(value); }

std::string cell(const char *key, const std::string &value) { return std::string(key) + "=" + value; }

std::string row(const char *tag, const std::vector<std::string> &cells) {
    std::string line = tag;
    for (const std::string &one : cells)
        line += " " + one;
    return line + " cells=" + std::to_string(cells.size());
}

std::string the_file_the_call_wrote(const mmdm::OperatorResult &answer) {
    if (answer.outputs.empty())
        return "-";
    const std::string &path = answer.outputs.front().path;
    const std::size_t slash = path.find_last_of("/\\");
    return slash == std::string::npos ? path : path.substr(slash + 1);
}

struct Call {
    mmdm::CallStatus status = mmdm::CallStatus::Ran;
    mmdm::OperatorResult answer;
    std::string problem;
};

//  一次调用：像素那一对与前台名随这一次调用进来（会话不拿着它们）。
Call call_the_door(mmdm::session::AppSession &session, const std::string &name, const mmdm::Params &params, int width,
                   int height) {
    mmdm::InteractionContext context(session);
    context.surface = "one picture per call";
    context.viewport.width = width;
    context.viewport.height = height;
    Call out;
    out.status = mmdm::OperatorDoor::instance().call(name, params, out.answer, context, &out.problem);
    return out;
}

//  一条读数里的一步：这一次调用装了几次、它交出去的那一张，以及它写下（或者没写下）的那个文件。
struct Step {
    long long assemblies = 0;
    Picture picture;
    std::string file = "-";
};

Step one_step(mmdm::session::AppSession &session, const std::string &name, const mmdm::Params &params, int width,
              int height) {
    const long long before = assemblies();
    const Call call = call_the_door(session, name, params, width, height);
    Step step;
    step.assemblies = assemblies() - before;
    step.picture = picture_of(session.the_view());
    step.file = the_file_the_call_wrote(call.answer);
    return step;
}

std::string picture_row(const std::string &scenario, int number, const Step &step, int width, int height) {
    const std::vector<std::string> cells = {
        cell("scenario", scenario),
        cell("step", number),
        cell("assemblies", step.assemblies),
        cell("site_width", width),
        cell("site_height", height),
        cell("width", step.picture.width),
        cell("height", step.picture.height),
        cell("ok", step.picture.ok ? 1 : 0),
        cell("file", step.file),
    };
    return row("PICTURE", cells);
}

//  同一次调用里的两个读者：先是这一条探针自己装配一张，再让产品自己那条 appearance 也读一次（它答的是
//  手里那一张，于是这一条判据在"那一格归会话命令清"的那一版上是红的）。
mmdm::session::AppSession *g_the_session = nullptr;
Picture g_the_first_reader;
Picture g_the_second_reader;

mmdm::Operator the_two_reader_probe() {
    mmdm::Operator op{"picture_probe", {mmdm::AnswerShape::None, mmdm::OperatorVisibility::Visible, mmdm::kWritesTheView}};
    op.summary = "acceptance instrument: one call whose two readers ask for the picture";
    op.set_the_implementation([](const mmdm::Params &, mmdm::InteractionContext &context) -> mmdm::OperatorResult {
        mmdm::OperatorResult result;
        if (g_the_session == nullptr) {
            result.refuse("picture_probe: this instrument has no session to ask");
            return result;
        }
        g_the_first_reader = picture_of(g_the_session->the_view_of_this_call(
            context.viewport, g_the_session->timeline_session().the_start_point_of_the_preview()));
        mmdm::OperatorResult inner;
        std::string problem;
        const mmdm::CallStatus status = mmdm::OperatorDoor::instance().call("appearance", {}, inner, context, &problem);
        g_the_second_reader = picture_of(g_the_session->the_view());
        if (status != mmdm::CallStatus::Ran || !inner.ok) {
            result.refuse("picture_probe: the second reader was refused (" +
                          (inner.refusal.empty() ? problem : inner.refusal) + ")");
            return result;
        }
        result.log.push_back(mmdm::log_line(mmdm::LogLevel::Ok, "picture_probe: two readers asked"));
        return result;
    });
    return op;
}

void the_scenario_with_two_readers(std::vector<std::string> &rows, int width, int height) {
    mmdm::session::DerivedStore derived;
    mmdm::session::AppSession session{derived, mmdm::session::HostFacts{}};
    g_the_first_reader = Picture();
    g_the_second_reader = Picture();
    g_the_session = &session;
    const long long before = assemblies();
    const Call call = call_the_door(session, "picture_probe", {}, width, height);
    const long long took = assemblies() - before;
    g_the_session = nullptr;
    if (call.status != mmdm::CallStatus::Ran || !call.answer.ok) {
        std::fprintf(stderr, "[FAIL] the call with two readers did not run: %s\n",
                     call.answer.refusal.empty() ? call.problem.c_str() : call.answer.refusal.c_str());
        std::exit(2);
    }
    const std::vector<std::string> cells = {
        cell("scenario", "two-readers"),
        cell("assemblies", took),
        cell("site_width", width),
        cell("site_height", height),
        cell("width", g_the_first_reader.width),
        cell("height", g_the_first_reader.height),
        cell("same", the_same_picture(g_the_first_reader, g_the_second_reader) ? 1 : 0),
    };
    rows.push_back(row("READERS", cells));
}

//  两次调用各自要画面：两次之间那一对像素换掉（视口尺寸变了，而这不是一次调用）。
void the_scenario_with_two_calls(std::vector<std::string> &rows, const std::string &directory, int width, int height) {
    mmdm::session::DerivedStore derived;
    mmdm::session::AppSession session{derived, mmdm::session::HostFacts{}};
    const int wider = width + 160;
    const int taller = height + 90;
    const Step first = one_step(session, "render_frame",
                                {{"output", directory + "/two-calls-1.png"}, {"device", "cpu"}}, width, height);
    const Step second = one_step(session, "render_frame",
                                 {{"output", directory + "/two-calls-2.png"}, {"device", "cpu"}}, wider, taller);
    rows.push_back(picture_row("two-calls", 1, first, width, height));
    rows.push_back(picture_row("two-calls", 2, second, wider, taller));
}

//  一条装配的读数之后：尺寸换了，下一次调用要画面时必须按新的那一对装。
void the_scenario_after_a_reading(std::vector<std::string> &rows, const std::string &directory, int width,
                                  int height) {
    mmdm::session::DerivedStore derived;
    mmdm::session::AppSession session{derived, mmdm::session::HostFacts{}};
    const int wider = width + 200;
    const int taller = height + 120;
    const Step reading = one_step(session, "digest",
                                 {{"scope", "viewport_batch"},
                                  {"frame", "None"},
                                  {"start_frame", "None"},
                                  {"preview", "None"}},
                                 width, height);
    const Step picture = one_step(session, "render_frame",
                                  {{"output", directory + "/after-a-reading.png"}, {"device", "cpu"}}, wider, taller);
    rows.push_back(picture_row("after-a-reading", 1, reading, width, height));
    rows.push_back(picture_row("after-a-reading", 2, picture, wider, taller));
}

}

int main(int argc, char **argv) {
    std::string directory;
    for (int i = 1; i < argc; i++) {
        const std::string argument = argv[i];
        if (argument == "--directory" && i + 1 < argc) {
            directory = argv[++i];
        } else {
            std::fprintf(stderr, "[FAIL] unknown argument '%s'\n", argument.c_str());
            return 2;
        }
    }
    if (directory.empty()) {
        std::fprintf(stderr, "[FAIL] --directory is required (the pictures this instrument has the product write)\n");
        return 2;
    }
    mmdm::install_the_operators_or_stop();
    if (!mmdm::add_operator(the_two_reader_probe())) {
        std::fprintf(stderr, "[FAIL] the registry did not take the two-reader probe\n");
        return 2;
    }
    const int width = 640;
    const int height = 360;
    std::vector<std::string> rows;
    the_scenario_with_two_readers(rows, width, height);
    the_scenario_with_two_calls(rows, directory, width, height);
    the_scenario_after_a_reading(rows, directory, width, height);
    std::printf("INSTRUMENT version=1 lines=%zu cells=2\n", rows.size());
    for (const std::string &one : rows)
        std::printf("%s\n", one.c_str());
    return 0;
}
