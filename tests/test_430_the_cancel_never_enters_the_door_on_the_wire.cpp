// 机读行：一个测点一行，每行一件事实。判据只读这些行，不读 src/ 下的文本，也不读墙钟。
//
// 这一支器械自己就是一台宿主：它拿产品自己的控制端口、产品的会话与算子调用口，自己在主线程上转宿主的队列
// （控制端口每一拍取一条排队的请求并就地跑它）。它把三件事自报成机读行：宿主这一条线程自己的号（WIREHOST），
// 算子调用口说给监听者的每一次调用、每一次作用域收尾落在哪条线程上（WIRECALL / WIRESCOPE），以及它自己那一条
// 长算子是不是被"请停"那一格放出来的（WIRELONG）—— 界面那一侧的跟上就挂在口的那两个回调上，于是"回调落在哪条
// 线程"与"取消到没到正在跑的那一段"都是可读的两件事。
//
// 这一条长算子是本器械自己装的：它先在 --dir 里落一个 held 标记，然后等到请停旗子（或判据的 go 文件）出现才收场，
// 这就是"宿主那条线程正卡在一条长算子里面"。请求由判据从线上发（那段脚本调一次这条算子，然后转到被打断为止），
// 看到 held 之后从另一条连接发一次 kill。这一跑看到 <dir>/done 就收工，判据在两条答案都到手之后才写它。
#ifdef _WIN32
#include <winsock2.h>
#include <windows.h>
#else
#error "this instrument drives the control port, and the control port is implemented for Windows only"
#endif

#include "control/control_port.h"
#include "control/control_port_declaration.h"
#include "control/host_session_lender.h"
#include "core/stop_request.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"
#include "registration/registration.h"
#include "session/app_session.h"
#include "session/gizmo_gesture.h"

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

namespace {

//  判据看到那两条答案时，取消还欠宿主一拍：这里最多再转这么多拍把它收掉（每拍只做一件小事）。
constexpr int kTurnsOwedToTheCancel = 64;

//  这一跑自己转一拍队列之后歇多久：判据那头等的是标记与答案，不读这一格。
constexpr int kBetweenTurnsMs = 1;

//  这一次取消在口上叫的名字：产品那一侧只有这一条按名调用。
const char *const kTheCancel = "cancel_export";

//  判据要的那两条路：它调的那一条长算子，与那一跑落在哪个目录里（标记、端口号、读数都从这一格出去）。
const char *const kTheLongOperator = "wire_probe_long";
std::string g_dir;

//  那一条长算子是自己等到请停旗子才收场的（1），还是判据的 go 文件把它放出来的（0）。
bool g_stop_asked = false;

unsigned long the_thread_number() { return static_cast<unsigned long>(::GetCurrentThreadId()); }

bool the_file_is_there(const std::string &path) {
    std::error_code error;
    return std::filesystem::exists(std::filesystem::u8path(path), error);
}

void write_the_file(const std::string &path, const std::string &text) {
    std::ofstream out(std::filesystem::u8path(path), std::ios::binary | std::ios::trunc);
    out << text;
}

//  口说给监听者的那句话，只留判据要的那几格：哪条算子（收尾那一句没有名字）、哪条线程、第几层。
class TheDoorSaid final : public mmdm::OperatorCallListener {
  public:
    struct Said {
        bool it_is_a_call = true;
        std::string name;
        unsigned long thread = 0;
        int depth = 0;
    };

    TheDoorSaid() {
        if (!mmdm::OperatorDoor::instance().listen(*this)) {
            std::fprintf(stderr, "[FAIL] the door did not take a listener with no reason to be refused\n");
            std::exit(2);
        }
    }
    ~TheDoorSaid() override { mmdm::OperatorDoor::instance().stop_listening(*this); }
    TheDoorSaid(const TheDoorSaid &) = delete;
    TheDoorSaid &operator=(const TheDoorSaid &) = delete;

    //  取消在另一条线程上进口的那一版里，这个回调就从那条线程进来，于是这一格必须自己能跨线程写。
    void note_the_call(const mmdm::OperatorCallEvent &the_call) override {
        Said said;
        said.name = the_call.name;
        said.thread = the_thread_number();
        said.depth = the_call.depth;
        std::lock_guard<std::mutex> lock(mutex_);
        said_.push_back(said);
    }

    void note_the_scope_closed(const mmdm::OperatorScopeReport &) override {
        Said said;
        said.it_is_a_call = false;
        said.thread = the_thread_number();
        std::lock_guard<std::mutex> lock(mutex_);
        said_.push_back(said);
    }

    std::vector<Said> said() const {
        std::lock_guard<std::mutex> lock(mutex_);
        return said_;
    }

    bool the_cancel_came() const {
        std::lock_guard<std::mutex> lock(mutex_);
        for (const Said &said : said_) {
            if (said.it_is_a_call && said.name == kTheCancel)
                return true;
        }
        return false;
    }

  private:
    mutable std::mutex mutex_;
    std::vector<Said> said_;
};

//  这一跑那条长算子：先落 held，然后等到请停旗子（或判据的 go 文件）出现才收场 —— 这就是"宿主那条线程正卡在一条
//  长算子里面"那件事本身，判据据此判取消到没到正在跑的那一段。
mmdm::Operator wire_probe_long() {
    mmdm::Operator op{kTheLongOperator,
                      {mmdm::AnswerShape::None, mmdm::OperatorVisibility::Visible, mmdm::kWritesNothing}};
    op.summary = "acceptance instrument: the long call a kill has to stop";
    op.set_the_implementation([](const mmdm::Params &, mmdm::ReadingContext &) -> mmdm::OperatorResult {
        write_the_file(g_dir + "/held", std::string());
        for (;;) {
            if (mmdm::the_running_call_was_asked_to_stop()) {
                g_stop_asked = true;
                break;
            }
            if (the_file_is_there(g_dir + "/go"))
                break;
            std::this_thread::yield();
        }
        return mmdm::OperatorResult{};
    });
    return op;
}

void say_the_rows(std::vector<std::string> &rows, unsigned long host_thread,
                  const std::vector<TheDoorSaid::Said> &said) {
    {
        char buffer[256];
        std::snprintf(buffer, sizeof(buffer), "WIREHOST thread=%lu cells=1", host_thread);
        rows.push_back(buffer);
    }
    {
        char buffer[128];
        std::snprintf(buffer, sizeof(buffer), "WIRELONG stop_asked=%d cells=1", g_stop_asked ? 1 : 0);
        rows.push_back(buffer);
    }
    for (const TheDoorSaid::Said &one : said) {
        char buffer[512];
        if (one.it_is_a_call) {
            std::snprintf(buffer, sizeof(buffer), "WIRECALL name=%s thread=%lu depth=%d cells=3", one.name.c_str(),
                          one.thread, one.depth);
        } else {
            std::snprintf(buffer, sizeof(buffer), "WIRESCOPE thread=%lu cells=1", one.thread);
        }
        rows.push_back(buffer);
    }
}

} // namespace

int main(int argc, char **argv) {
    std::string dir;
    for (int i = 1; i < argc; i++) {
        const std::string argument = argv[i];
        if (argument == "--dir" && i + 1 < argc) {
            dir = argv[++i];
        } else {
            std::fprintf(stderr, "[FAIL] unknown argument '%s'\n", argument.c_str());
            return 2;
        }
    }
    if (dir.empty()) {
        std::fprintf(stderr, "[FAIL] --dir is required (where this run draws its port number, its markers and"
                             " the criterion's go signal)\n");
        return 2;
    }
    mmdm::install_the_operators_or_stop();
    g_dir = dir;
    if (!mmdm::add_operator(wire_probe_long())) {
        std::fprintf(stderr, "[FAIL] the registry did not take %s\n", kTheLongOperator);
        return 2;
    }

    mmdm::session::DerivedStore derived;
    //  这一支器械也是宿主：手里那一张画面与上一句判词由它持有，与真的宿主同一条边。
    mmdm::session::AppPictureInHand the_picture;
    mmdm::session::AppVerdict verdict;
    mmdm::session::AppSession session{derived, the_picture, verdict, mmdm::session::HostFacts{}};
    mmdm::session::GizmoGesture gesture;
    mmdm::HostSessionLender lender(session, mmdm::kControlPortSurface, gesture);
    mmdm::ControlPort port;
    port.use_the_session_lender(lender);
    port.attach_the_view(nullptr);

    const unsigned long host_thread = the_thread_number();
    TheDoorSaid listener;
    const mmdm::PortWireStart wire = port.start_the_wire(0);
    if (wire.refused) {
        std::fprintf(stderr, "[FAIL] this instrument's wire did not come up: %s\n", wire.message.c_str());
        return 2;
    }
    write_the_file(dir + "/port", std::to_string(wire.port) + "\n");

    const std::string done = dir + "/done";
    for (;;) {
        port.drain_once();
        if (the_file_is_there(done))
            break;
        std::this_thread::sleep_for(std::chrono::milliseconds(kBetweenTurnsMs));
    }
    for (int turn = 0; turn < kTurnsOwedToTheCancel && !listener.the_cancel_came(); ++turn) {
        port.drain_once();
        std::this_thread::sleep_for(std::chrono::milliseconds(kBetweenTurnsMs));
    }
    port.stop();

    std::vector<std::string> rows;
    say_the_rows(rows, host_thread, listener.said());
    //  这一份读数落盘再交给读者：宿主的 stdout 上还有解释器自己那几行，而管道忙的时候一次写可能只落一半。
    std::string reading = "INSTRUMENT version=1 lines=" + std::to_string(rows.size()) + " cells=2\n";
    for (const std::string &row : rows)
        reading += row + "\n";
    write_the_file(dir + "/reading", reading);
    return 0;
}
