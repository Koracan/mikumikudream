#include "cli/temporary_session.h"

#include <iostream>
#include <string>
#include <vector>

#include "cli/embedded_python.h"
#include "cli/session_host.h"
#include "core/log_line.h"
#include "control/host.h"
#include "control/host_session_lender.h"
#include "operators/registry.h"
#include "session/app_session.h"

namespace mmdm {
namespace {

const char *const kTemporarySessionSurface = "script";

}

int run_a_script_in_a_temporary_session(const std::vector<std::string> &args) {
    if (args.empty()) {
        std::cerr << log_line(LogLevel::Fail, "mmdm python needs a script path: mmdm python <script.py> [-- args...]")
                  << "\n";
        return exit_code_refused();
    }
    const std::string script = args.front();
    std::size_t from = 1;
    if (from < args.size()) {
        if (args[from] != "--") {
            std::cerr << log_line(LogLevel::Fail,
                                  "mmdm python: '" + args[from] +
                                      "' is not an argument of this gesture; a script's own arguments go after '--'")
                      << "\n";
            return exit_code_refused();
        }
        ++from;
    }
    const std::vector<std::string> script_args(
        args.begin() + static_cast<std::vector<std::string>::difference_type>(from), args.end());

    session::DerivedStore derived;
    //   这一跑也有一格"手里这一张"：没有窗口，装配出来的那张只有它自己的读数读得到。
    session::AppPictureInHand the_picture;
    //   没有窗口的这一跑同样有"上一句判词"那一格：它由这一跑持有，会话只借。
    session::AppVerdict verdict;
    session::AppSession session(derived, the_picture, verdict);
    //   这一跑自己的手势现场：临时会话没有窗口，它就是这一段脚本的调用者。
    session::GizmoGesture gesture;
    HostSessionLender access(session, std::string(kTemporarySessionSurface), gesture);
    access.the_canvas_is(kCanvasWidth, kCanvasHeight);
    //  这一段脚本收尾时推一次检查点：监听者比作用域先来，于是它一定听得见那一下。
    const mmdm::CheckpointOnScopeClose the_checkpoint(access);
    //  一次脚本运行是一个最外层作用域，开它的是持有这一份会话的这一跑；这一段跑在哪一份绑定上也由这里说。
    const mmdm::OperatorDoor::ScriptScope the_scope(access);
    return run_python_script(script, script_args);
}

}
