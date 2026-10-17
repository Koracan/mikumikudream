#include <QtCore/QByteArray>
#include <QtCore/QElapsedTimer>
#include <QtCore/QEventLoop>
#include <QtCore/QSize>
#include <QtCore/QString>
#include <QtCore/QTimer>
#include <QtCore/qglobal.h>
#include <QtGui/QGuiApplication>
#include <QtWidgets/QApplication>
#include <QtWidgets/QLabel>
#include <QtWidgets/QMainWindow>
#include <QtWidgets/QProgressBar>
#include <QtWidgets/QStatusBar>
#include <QtWidgets/QToolButton>
#include <QtWidgets/QVBoxLayout>
#include <QtWidgets/QWidget>

#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include "cli/api_json.h"        // --api-json 的正文只有一处渲染（与命令行那个程序同一份）
#include "cli/embedded_python.h"
#include "gui/control_port.h"
#include "session/digest_sources.h"
#include "gui/entries.h"
#include "gui/gizmo_cli.h"
#include "gui/i18n.h"
#include "gui/screenshot.h"
#include "gui/session_executor.h"   // not_implemented_text：那一条菜单项还没实现时的那一句（界面层的话）
#include "gui/timeline_cli.h"
#include "gui/viewport.h"
#include "gui/viewport_cli.h"
#include "gui/shell.h"
#include "gui/timeline_panel.h"
#include "gui/usage_text.h"
#include "registration/registration.h"
#include "report/digest.h"
#include "physics/physics_profile.h"

//   进程入口：入口名与旧拼写怎么落到同一条路上（分派），以及 --help 那两段式解析。
//   跨文件用到的助手在 gui/main_internal.h（其余按族拆在 gui/entry_commands.cpp /
//   gui/window_probe.cpp / gui/window_launch.cpp）。

#include "gui/main_internal.h"

using namespace mmdm::gui::main_detail;

namespace mmdm {
namespace gui {
namespace main_detail {
void printUsage()
{
    std::fputs(mmdm::gui::usage_text().c_str(), stdout);
}
}  // namespace main_detail
}  // namespace gui
}  // namespace mmdm

namespace {

//   --help 只回答"有哪些模式"，它不吃任何参数：命令行那条路把多余的参数按 rc=2 拒绝，
//   这里也必须一样 —— 静默吞掉一个拼错的名字，会让人以为已经拿到了帮助。
//   被接受的名字只有一类：**注册表里的入口名**（见下面 parse_help_request）。这一道闸门因此
//   不需要一张“还认得哪些 flag、哪些吃值”的名单 —— 那两张表正是“手拼的别的族的
//   参数名”，它们会随入口增删而漂，而 --help 又依赖它们 —— 所以它们已经整张删掉。

//   --help 是两段式：第一段列入口，第二段给某个入口的参数表。它至多带**一个**入口名；
//   其余的名字（不论它是个拼错的 flag 还是第二个名字）一律按 rc=2 点名拒绝：--help 不跑任何东西，
//   所以它后面那些字段一定是敲错了的 —— 静默吞掉它会让人以为已经拿到了自己要的那一段。
struct HelpRequest {
    bool asked = false;
    bool for_entry = false;
    std::string entry;
    int exit_code = 0;
    std::string message;
};

HelpRequest refuse_help_argument(HelpRequest request, const std::string& argument)
{
    request.exit_code = mmdm::exit_code_refused();
    request.message = "[FAIL] unexpected argument after --help: " + argument +
                      " (--help takes at most one entry name; an extra argument would be silently "
                      "ignored, so it is rejected)";
    return request;
}

HelpRequest parse_help_request(const std::vector<std::string>& args)
{
    HelpRequest request;
    std::size_t asked_at = args.size();
    for (std::size_t i = 0; i < args.size(); ++i) {
        if (args[i] == "--help" || args[i] == "-h") {
            asked_at = i;
            break;
        }
    }
    if (asked_at == args.size()) return request;
    request.asked = true;

    for (std::size_t i = asked_at + 1; i < args.size(); ++i) {
        const std::string& arg = args[i];
        if (arg == "--") break;
        // 入口名：可见的与内部的都收 —— "--help <入口>" 对一个内部入口照样给完整参数表
        //（内部入口唯一的语义是不进清单，不是拿不到帮助）。至多一个：第二个就是多余的名字。
        //   判据只问注册表：一个名字是不是入口名、它取不取值，都是声明里的事实。
        if (!request.for_entry && mmdm::gui::find_entry(arg) != nullptr) {
            request.for_entry = true;
            request.entry = arg;
            continue;
        }
        return refuse_help_argument(request, arg);
    }
    return request;
}
}  // namespace

int main(int argc, char** argv)
{
    //   第一句就是它：这一层读注册表的每一条路（入口表、--help、--api-json、控制端口、脚本出口）都
    //   排在装完之后，于是"这一版有什么"只有一个答案。
    mmdm::install_the_operators_or_stop();
    const std::vector<std::string> args(argv + 1, argv + argc);

    //   入口名 + 参数表（新形态）。放在 --help 之前：入口自己的 "--help" 要渲染**它**那张表，
    //   而 "--help <入口>" 由下面那段负责。内部入口同样可被调用，只是不进 --help 的清单。
    if (!args.empty()) {
        if (const mmdm::gui::Entry* entry = mmdm::gui::find_entry(args.front())) {
            return run_gui_entry(*entry, args, argc, argv);
        }
        if (args.front()[0] != '-') {
            std::fprintf(stderr,
                         "[FAIL] mmdm_gui: no entry named '%s' (an entry takes --key value parameters; "
                         "'mmdm_gui --help' lists them)\n",
                         args.front().c_str());
            std::fflush(stderr);
            return mmdm::exit_code_refused();
        }
    }

    //   机器可读的那一份（与命令行那个程序同一份渲染，见 cli/api_json.cpp 那一张形状）：它只读
    //   注册表与那几张声明表，不建窗口、不起解释器、不执行任何算子，也不写任何文件。
    //   两个前端上的这一份**答的不一样**：这个前端两层各自的 Python 出口都在，命令行那个前端
    //   只有算子层那一层 —— "这一版有什么"因此问的是**眼前这个前端**，不是某一台机器上的仓库。
    if (!args.empty() && args.front() == "--api-json") {
        if (args.size() != 1) {
            std::fprintf(stderr, "[FAIL] --api-json takes no arguments\n");
            std::fflush(stderr);
            return mmdm::exit_code_refused();
        }
        const std::string text = mmdm::api_json_text();
        std::fwrite(text.data(), 1, text.size(), stdout);
        std::fflush(stdout);
        return mmdm::exit_code_judged(true);
    }

    const HelpRequest help = parse_help_request(args);
    if (!help.message.empty()) {
        std::fprintf(stderr, "%s\n", help.message.c_str());
        std::fflush(stderr);
        return help.exit_code;
    }
    if (help.asked) {
        if (help.for_entry) {
            std::fputs(render_entry_help(*mmdm::gui::find_entry(help.entry)).c_str(), stdout);
        } else {
            printUsage();
        }
        std::fflush(stdout);
        return mmdm::exit_code_judged(true);
    }

    //   旧拼写（"--version" / "--self-test" / "--smoke-test" / "--screenshot" /
    //   "--screenshot-size"）收下来，翻译成"入口名 + 已声明的参数"之后走**同一条路**：这几条这么
    //   写的写在**它所属那条入口的声明里**（gui/entries.cpp），所以这里没有一张“还认得哪些名字”的
    //   手拼名单，两种拼写的退出码与拒绝也是逐字相同的那一份。
    //   「不带参数 = 开窗口」（双击 exe 的形态）必须在这里就接走：下面那几处 args.front() 在空
    //   vector 上是**未定义行为** —— 实测：不接走的话，双击 exe 这一条最常见的路直接崩在读 front() 上。
    if (args.empty()) return runWindow(argc, argv, mmdm::gui::ControlPortRequest{});

    const mmdm::gui::EntryLegacyFlag* legacy = nullptr;
    if (const mmdm::gui::Entry* spelled = mmdm::gui::find_legacy_flag(args.front(), &legacy)) {
        std::vector<std::string> translated;
        translated.push_back(spelled->name);
        std::size_t start = 1;
        //   那个旧拼写自己带值时（--screenshot <path>），它的值归到那个已声明的参数。
        if (!legacy->parameter.empty()) {
            translated.push_back("--" + legacy->parameter);
            if (start < args.size()) translated.push_back(args[start++]);
        }
        for (std::size_t i = start; i < args.size(); ++i) {
            const mmdm::gui::EntryLegacyFlag* again = nullptr;
            //   只翻译**同一条入口**的那几个旧拼写；别的入口的旧拼写原样透传，所以
            //   "版本 --screenshot" 这种互用仍然是一条点名拒绝（那条入口没声明它）。
            if (mmdm::gui::find_legacy_flag(args[i], &again) == spelled) {
                if (again->parameter.empty()) continue;   // 只把入口选出来，不带值
                translated.push_back("--" + again->parameter);
                if (i + 1 < args.size()) translated.push_back(args[++i]);
                continue;
            }
            translated.push_back(args[i]);
        }
        return run_gui_entry(*spelled, translated, argc, argv);
    }

    //   --python：脚本入口今天还没有入口的身份，所以它进不了注册表（它一旦拥有身份就会自己
    //   带上参数表与那一套退出码）。因此这里是**一条**有名有姓的分支，不是一张名单里的一行。
    if (args.front() == "--python") {
        if (args.size() < 2) {
            std::fprintf(stderr, "[FAIL] --python needs a script path\n");
            printUsage();
            return mmdm::exit_code_refused();
        }
        std::vector<std::string> script_args;
        for (std::size_t j = 2; j < args.size(); ++j) {
            if (args[j] == "--") continue;   // 与 CLI 同形状：分隔符就是它本身
            script_args.push_back(args[j]);
        }
        return runPythonScript(args[1], script_args);
    }

    //   控制端口的两个**全局 flag**：--port <n> / --no-port。它们只属于「不带参数 = 开窗口」那条路
    //   （入口的参数表里没有它们 ⇒ 别的入口给了它们就是一条点名拒绝，下面那张「没有这个 flag」
    //   已经接住了别的名字）。这里收下它们之后交给开窗口那条路，端口在那里开起来。
    for (const std::string& arg : args) {
        if (arg == "--port" || arg == "--no-port" || arg.compare(0, 7, "--port=") == 0) {
            const mmdm::gui::ControlPortRequestParse parsed =
                mmdm::gui::parse_control_port_request(args);
            if (parsed.refused) {
                std::fprintf(stderr, "%s\n", parsed.message.c_str());
                std::fflush(stderr);
                return parsed.exit_code;
            }
            return runWindow(argc, argv, parsed.request);
        }
    }

    if (!args.front().empty() && args.front()[0] == '-') {
        std::fprintf(stderr,
                     "[FAIL] mmdm_gui: no flag named '%s' that this front end takes\n"
                     "       ('mmdm_gui --help' lists the entries and the flags)\n",
                     args.front().c_str());
        printUsage();
        return mmdm::exit_code_refused();
    }

    return runWindow(argc, argv, mmdm::gui::ControlPortRequest{});
}
