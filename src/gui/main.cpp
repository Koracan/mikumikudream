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
#include "report/digest.h"
#include "physics/physics_profile.h"

namespace {

//   没有定义 = 构建配方被绕过：宁可编译不过，也不在这里留第二份字面量。
#ifndef MMDM_VERSION
#error "the build of src/gui must define MMDM_VERSION (see src/gui/CMakeLists.txt)"
#endif
const char* const kToolVersion = MMDM_VERSION;

int count_size_checked()
{
    int count = 0;
    for (const mmdm::gui::KeyWidget& key : mmdm::gui::key_widgets()) {
        if (key.kind == mmdm::gui::KeyKind::Widget) ++count;
    }
    return count;
}

void printUsage()
{
    std::fputs(mmdm::gui::usage_text().c_str(), stdout);
}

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

void use_offscreen_unless_overridden()
{
    if (qEnvironmentVariableIsEmpty("QT_QPA_PLATFORM")) {
        qputenv("QT_QPA_PLATFORM", "offscreen");
    }
}

// 判据用：$MMDM_UI_LANG_CLICKS=<n> 让探针真的点 n 次状态栏那个语言按钮
// （QAbstractButton::click() 与人手点同一条路：clicked -> set_language -> retranslate_ui），
// 用来判「改语言不必重启」。不给或给 0 = 一次都不点，默认路径不受影响。
int language_clicks()
{
    const QByteArray raw = qgetenv("MMDM_UI_LANG_CLICKS");
    if (raw.isEmpty()) return 0;
    bool ok = false;
    const int count = raw.toInt(&ok);
    return ok && count > 0 ? count : 0;
}

int printVersion()
{
    std::printf("mmdm_gui %s (MikuMikuDream)\n", kToolVersion);
    std::printf("Qt: build %s / runtime %s\n", QT_VERSION_STR, qVersion());
    std::fflush(stdout);
    const bool same = std::strcmp(QT_VERSION_STR, qVersion()) == 0;
    if (!same) {
        std::fprintf(stderr, "[FAIL] the build-time Qt %s and the run-time Qt %s differ: the headers and the DLL are not the same installation\n",
                     QT_VERSION_STR, qVersion());
    }
    return same ? 0 : 1;
}

int runSelfTest(int argc, char** argv)
{
    use_offscreen_unless_overridden();
    QApplication app(argc, argv);

    QMainWindow window;
    QWidget* central = new QWidget(&window);
    QVBoxLayout* layout = new QVBoxLayout(central);
    QLabel* label = new QLabel(mmdm::gui::i18n::tr("selftest.label"), central);
    label->setObjectName(QString::fromUtf8("mmdm_gui_selftest_label"));
    layout->addWidget(label);
    window.setCentralWidget(central);
    window.setWindowTitle(mmdm::gui::i18n::tr("window.title"));
    window.resize(320, 200);
    window.show();       // offscreen 下这也是一次真的 show
    app.processEvents(); // 让布局真的发生（否则几何还是惰性值）

    std::printf("[OK] gui self-test: Qt build %s / runtime %s, platform=%s, "
                "window=%dx%d, label(visible=%d)=%dx%d, top-level widgets=%d\n",
                QT_VERSION_STR, qVersion(), qPrintable(QGuiApplication::platformName()),
                window.width(), window.height(), label->isVisible() ? 1 : 0,
                label->width(), label->height(), QApplication::topLevelWidgets().size());
    std::fflush(stdout);
    return 0;
}

int runSmokeTest(int argc, char** argv)
{
    use_offscreen_unless_overridden();
    QApplication app(argc, argv);

    mmdm::gui::MainWindow window;
    window.show();
    app.processEvents();

    const QString report = mmdm::gui::smoke_report(window);
    if (!report.isEmpty()) {
        std::fprintf(stderr, "%s\n", qPrintable(report));
        std::fprintf(stderr, "[FAIL] gui smoke: see the ones named above, one by one (rc=1)\n");
        std::fflush(stderr);
        return 1;
    }
    std::printf("[OK] gui smoke: Qt build %s / runtime %s, platform=%s, window=%dx%d, "
                "key widgets=%d/%d (size + visibility checked on %d of them), menus=%s, top-level widgets=%d\n",
                QT_VERSION_STR, qVersion(), qPrintable(QGuiApplication::platformName()),
                window.width(), window.height(),
                static_cast<int>(mmdm::gui::key_widgets().size()),
                static_cast<int>(mmdm::gui::key_widgets().size()),
                count_size_checked(), qPrintable(mmdm::gui::menu_titles(window)),
                static_cast<int>(QApplication::topLevelWidgets().size()));
    std::printf("%s\n", qPrintable(mmdm::gui::widget_dump(window)));
    std::fflush(stdout);
    return 0;
}

int runPythonScript(const std::string& script, const std::vector<std::string>& script_args)
{
    use_offscreen_unless_overridden();
    int fake_argc = 1;
    char program[] = "mmdm_gui";
    char* fake_argv[] = {program, nullptr};
    QApplication app(fake_argc, fake_argv);

    mmdm::gui::MainWindow window;
    window.show();
    app.processEvents();

    const QString report = mmdm::gui::smoke_report(window);
    if (!report.isEmpty()) {
        std::fprintf(stderr, "%s\n", qPrintable(report));
        std::fprintf(stderr, "[FAIL] gui --python: the shell smoke test went red first, so the script did not run (rc=1)\n");
        std::fflush(stderr);
        return 1;
    }
    std::printf("[INFO] gui shell came up headless (%d key widgets all present by objectName); running the script now: %s\n",
                static_cast<int>(mmdm::gui::key_widgets().size()), script.c_str());
    std::fflush(stdout);
    return mmdm::run_python_script(script, script_args);
}

// 为什么不是 app.exec()：这条路上没有人会来关窗口，exec() 会永远等下去；这里要的只是"抽干队列"。
int settle_layout(QApplication& app, QWidget& window)
{
    const int max_rounds = 8;
    QSize previous;
    for (int round = 1; round <= max_rounds; ++round) {
        app.processEvents(QEventLoop::AllEvents);
        const QSize current = window.size();
        if (current == previous && !current.isEmpty()) return round;
        previous = current;
    }
    return max_rounds;
}

int runScreenshot(const mmdm::gui::ScreenshotRequest& request, int argc, char** argv)
{
    use_offscreen_unless_overridden();
    QApplication app(argc, argv);

    mmdm::gui::MainWindow window;
    window.resize(request.width, request.height);
    window.show();
    const int rounds = settle_layout(app, window);

    const QString report = mmdm::gui::smoke_report(window);
    if (!report.isEmpty()) {
        std::fprintf(stderr, "%s\n", qPrintable(report));
        std::fprintf(stderr, "[FAIL] gui --screenshot: the shell smoke test went red first, so the screenshot means nothing (rc=1)\n");
        std::fflush(stderr);
        return 1;
    }

    const mmdm::gui::ScreenshotOutcome shot = mmdm::gui::capture_screenshot(window, request);
    if (!shot.ok) {
        std::fprintf(stderr, "%s\n", qPrintable(shot.failure));
        std::fprintf(stderr, "[FAIL] gui --screenshot: no product landed (rc=1; the kind of failure is in the previous line)\n");
        std::fflush(stderr);
        return 1;
    }

    std::printf("[OK] gui smoke: Qt build %s / runtime %s, platform=%s, window=%dx%d, "
                "key widgets=%d/%d (size + visibility checked on %d of them), menus=%s, top-level widgets=%d\n",
                QT_VERSION_STR, qVersion(), qPrintable(QGuiApplication::platformName()),
                window.width(), window.height(),
                static_cast<int>(mmdm::gui::key_widgets().size()),
                static_cast<int>(mmdm::gui::key_widgets().size()),
                count_size_checked(), qPrintable(mmdm::gui::menu_titles(window)),
                static_cast<int>(QApplication::topLevelWidgets().size()));
    std::printf("%s\n", qPrintable(shot.line));
    std::printf("[INFO] this is not acceptance (acceptance = --smoke-test): this PNG is only for checking that it looks right;"
                " %d event rounds were pumped while the layout settled. The pixels differ from machine to machine anyway - nothing is compared and there is no baseline.\n",
                rounds);
    std::fflush(stdout);
    return 0;
}

// 为什么是"要上传的那批字节"而不是 viewport->uploads()：offscreen 平台插件拿不到 RHI
//   而"要上传的那批字节"是**同一条装配实现**（session/viewport_scene.h 的
struct WindowProbeRequest {
    std::vector<mmdm::gui::WindowOp> ops;   // --op 给几次就按顺序跑几次（可重复是入口自己的声明）
    bool profile_given = false;
    std::string profile;
    bool shot_requested = false;
    std::string shot_path;
};

//   这一族的参数表**声明在入口表里**（gui/entries.cpp 的 window_probe）：哪些参数、哪个可重复、哪个必填、
//   没声明的名字怎么点名拒绝，全在那一处 —— 这里不再抄一份参数名，也不再抄一份"别的族的参数名"当互斥
//   清单（跨族混用因此天然落到入口表那条"没声明"上）。这一段只做**声明之后**的那件事：把 op 文本与
//   profile 名字解析成会话要用的东西。两样都在**建窗口之前**解析，所以 op 打错、profile 打错 ⇒ 一个
//   窗口都不建、一条命令日志都不写、一个产物都不落（拒绝 = 什么都没做）。
bool window_probe_request_from(const mmdm::gui::EntryArgs& args, WindowProbeRequest* request,
                               std::string* message)
{
    for (const std::string& text : args.values("op")) {
        mmdm::gui::WindowOp op;
        std::string why;
        if (!mmdm::gui::parse_window_op(text, &op, &why)) {
            *message = "[FAIL] entry 'window_probe': nothing was done; " + why;
            return false;
        }
        request->ops.push_back(op);
    }
    if (args.has("profile")) {
        const std::string profile = args.value("profile");
        if (profile.empty()) {
            *message = "[FAIL] entry 'window_probe': nothing was done; --profile needs a value: one "
                       "profile name (such as stable) or one .json path (none = plain FK/IK)";
            return false;
        }
        // 名字在装载时就地解析一次。打错的名字**不许**静默退回内置默认（那会让"没找到"看起来像"跑成功了"）。
        if (profile != "none") {
            const mmdm::PhysicsProfileLoad loaded = mmdm::resolve_physics_profile(profile);
            if (!loaded.ok()) {
                std::string joined;
                for (const std::string& line : loaded.errors) {
                    if (!joined.empty()) joined += " | ";
                    joined += line;
                }
                *message = "[FAIL] entry 'window_probe': nothing was done; --profile " + profile +
                           ": this profile cannot be installed:" + joined +
                           " (not a single session was created; fix the path, or give a named profile)";
                return false;
            }
            if (!loaded.profile.is_named_file() && !mmdm::is_documented_builtin_profile_name(profile)) {
                *message = "[FAIL] entry 'window_probe': nothing was done; --profile " + profile +
                           ": no profile file with this name was found (looked for: $MMDM_PROFILES_DIR/<name>.json and "
                           "<mmdm_gui.exe>/../profiles/<name>.json) - "
                           "a mistyped name must NOT silently fall back to the built-in default (that would make not-found look like it-ran-successfully)."
                           " the documented names are only stable / builtin / builtin-mmd (the last one allows the built-in equivalent plus "
                           "one [WARN]), or give the path of an existing .json; for pure FK/IK give none.";
                return false;
            }
        }
        request->profile_given = true;
        request->profile = profile;
    }
    if (args.has("shot")) {
        const std::string path = args.value("shot");
        if (path.empty()) {
            *message = "[FAIL] entry 'window_probe': nothing was done; --shot needs a PNG "
                       "path (--shot <path.png>)";
            return false;
        }
        request->shot_requested = true;
        request->shot_path = path;
    }
    return true;
}

namespace {

//   ① 这一条 op 恰好写了一行账（会话账 + 前端记录 = 1；面板开关那一条 0，控制台那一条按前端记录判）；
//   ② trigger 的那一条结论必须属于**被触发的那个动作**（没接上时 last_outcome() 还是上一条）；
//   ④ 这条 op 交下去的那批字节必须真的到了控件手里 —— 比的是**交接那一刻**两枚**内容摘要**
//      （身份那一格里有一格是会话侧只增的装配序号，两边差一步是合法的；为什么不在很久之后再读控件，
//      见下面那条守卫）。
struct OpCheck {
    bool ok = false;
    std::string failure;
};

OpCheck check_window_op(const mmdm::gui::MainWindow& window, const mmdm::gui::WindowOp& op,
                        std::size_t account_before, std::size_t account_after,
                        std::size_t record_before, std::size_t record_after,
                        const std::string& conclusion_upload_sha256,
                        const std::string& widget_upload_sha256)
{
    OpCheck check;
    const long long account = static_cast<long long>(account_after) - static_cast<long long>(account_before);
    const long long record = static_cast<long long>(record_after) - static_cast<long long>(record_before);
    const mmdm::gui::AppOutcome& outcome = window.last_outcome();
    //   这一条 op 往**会话账**（真的动了会话的动作）与**前端记录**（这个前端自己的事）里各添了几行。
    //   会计分家之后这里判三件事（都按**计数差**，不读行文本）：
    //
    //   ① 面板开关（View → 控制台那一项）**不动会话**：它不是会话上的动作，会话账一行都不该长。
    //      长了就是它偷偷记了会话的账（会话上的动作与面板开关要分开）；也因为它根本不经过会话那一层，
    //      它连一条前端记录都不该长（这一档反过来也判 record == 0）。
    //   ② 控制台那一条**不适用**「恰好一行」：动会话的不是这条 op，是那段代码（脚本真的跑了几条
    //      会话动作，会话账就长几行）。它要判的是另一件事：执行器自己那一笔账记上了 —— 那条账
    //      今天住在**前端记录**里（脚本自己跑的那些动作各有自己的会话账行）。少行 = 有人把记账摘掉了。
    //   ③ 别的一律"恰好一行账"：合起来（会话账 + 前端记录）必须是 1 —— 一条 op 写一行，两列各归各的。
    //      这一条仍然是窗口这一摊的**头号判词**：摘掉一个接线、接成空 lambda、忘了记账，三条里任意
    //      一条都会让这个数变成 0（"这一项根本没接上会话"正是它要抓的）。
    //   「哪几条该进会话账」由判据（tests/ 与 tools/check_portable.py）逐条钉：探针自己只判合计、
    //   面板开关那一档与控制台那一档，不去替判据认一份"谁动了会话"的名单。
    if (op.kind == mmdm::gui::WindowOpKind::Trigger &&
        mmdm::gui::find_panel_toggle(op.name) != nullptr) {
        if (account != 0 || record != 0) {
            check.failure = "op '" + op.text + "' made the session account grow by " + std::to_string(account) +
                            " lines and the front-end record by " + std::to_string(record) +
                            " lines (expected 0 and 0: a panel toggle is not an action on the session and does not"
                            " go through the session's accounting at all)";
            return check;
        }
        check.ok = true;
        return check;
    }
    if (op.kind == mmdm::gui::WindowOpKind::Console) {
        if (record < 1) {
            check.failure = "op '" + op.text + "' made the front-end record grow by " + std::to_string(record) +
                            " lines (expected at least 1: that one is the executor's own ledger; the session"
                            " account may stay at 0 when the code ran no session action)";
            return check;
        }
        check.ok = true;
        return check;
    }
    if (account + record != 1) {
        check.failure = "op '" + op.text + "' added " + std::to_string(account) + " lines to the session account"
                        " and " + std::to_string(record) + " lines to the front-end record (together expected"
                        " exactly 1): this one is NOT wired to the session"
                        " (was the connect removed? wired to an empty lambda? did the command forget to account?)."
                        " This is the top verdict of the window work - both counter-proof A (commenting out one connect)"
                        " and counter-proof B (wiring it to an empty lambda) go red on it.";
        return check;
    }
    if (op.kind == mmdm::gui::WindowOpKind::Trigger) {
        const mmdm::gui::AppAction* spec = mmdm::gui::find_app_action(op.name);
        if (spec == nullptr) {
            check.failure = "the action '" + op.name + "' is not in the action list (app_actions())";
            return check;
        }
        if (outcome.action != op.name) {
            check.failure = "triggering '" + op.name + "' yields a verdict that belongs to '" + outcome.action +
                            "' - that QAction is not wired up (or the objectName has drifted from the action list)";
            return check;
        }
        if (spec->ticket != 0) {
            const std::string expected = mmdm::gui::not_implemented_text(*spec);
            if (outcome.ok || outcome.message.find(expected) == std::string::npos) {
                check.failure = "the action '" + op.name + "' is one of the NOT IMPLEMENTED ones in the list (ticket " +
                                std::to_string(spec->ticket) + "), so it must give ok=false and name " +
                                expected + "; the actual ok=" + (outcome.ok ? "1" : "0") + " message='" +
                                outcome.message + "'";
                return check;
            }
        }
    }
    if (outcome.upload_ok && window.viewport() != nullptr) {
        //   这一条问的是"控件收到了这条 op 交下去的那批字节没有" —— 比**内容摘要**，而且比的是
        //   **交接那一刻**控件手里那一枚（两枚都由调用方当场读好传进来）。
        //   不比身份串：那一格里有一格是会话侧只增的装配序号（常驻那一拍的去重就靠它），
        //   两边差一步装配序号是**合法**的，那一格之差会把"同一批字节"读成"不是"。
        //   也不在**很久之后**再读一次控件：实时预览下常驻那一拍会把下一拍的世界交给窗口（合法），
        //   拿那个去比就是拿"另一批"去比"这一批" —— 那是误报，不是这条判据要抓的坏法。
        if (widget_upload_sha256 != conclusion_upload_sha256) {
            check.failure = "the bytes to upload in the widget (sha256 " + widget_upload_sha256 +
                            ") and the ones in the verdict (sha256 " + conclusion_upload_sha256 +
                            ") are not the same batch - the widget and the probe must read the SAME verdict"
                            " (these are the two content digests of those two batches)";
            return check;
        }
    }
    if (!outcome.help_payload.empty()) {
        const mmdm::gui::MainWindow::HelpDisplayReport report = window.help_display_report();
        if (!report.attempted || report.display.empty() || report.reason.empty()) {
            check.failure = "the payload of Help never reached the display-decision step (display='" + report.display +
                            "' reason='" + report.reason + "') - was the pure function never called?";
            return check;
        }
        if (report.headless && (report.display != "log-only" || report.shown != 0 || report.panel_visible)) {
            check.failure = "under a headless (offscreen) platform the display verdict of Help must be log-only and NOT ONE panel may be shown,"
                            " the actual display='" + report.display + "' shown=" + std::to_string(report.shown) +
                            " panel_visible=" + (report.panel_visible ? "1" : "0") +
                            " - a modal exec() under a headless platform would wait forever";
            return check;
        }
        if (outcome.help_kind == "usage" && outcome.help_payload != mmdm::gui::usage_text()) {
            check.failure = "the payload of Help -> Usage is NOT usage_text() (mmdm_gui --help prints exactly that) - "
                            "did the window side hand-copy a second usage text? payload " +
                            std::to_string(outcome.help_payload.size()) + " bytes vs usage_text() " +
                            std::to_string(mmdm::gui::usage_text().size()) + " bytes";
            return check;
        }
        const std::string panel_text = window.help_panel_text().toStdString();
        if (panel_text != outcome.help_payload) {
            check.failure = "the live widget text in the help panel and the payload in the verdict are not the same one (panel " +
                            std::to_string(panel_text.size()) + " bytes vs payload " +
                            std::to_string(outcome.help_payload.size()) +
                            " bytes) - the widget and the probe must read the SAME verdict";
            return check;
        }
        QStatusBar* bar = window.findChild<QStatusBar*>(QString::fromUtf8("mmdm_statusbar"));
        const std::string held = bar != nullptr ? bar->currentMessage().toStdString() : std::string();
        const std::string folded = mmdm::gui::one_line(outcome.help_payload);
        const bool has = !folded.empty() && held.size() >= folded.size() &&
                         held.compare(held.size() - folded.size(), folded.size(), folded) == 0;
        if (!has) {
            check.failure = "the payload of Help cannot be read in the status bar line (the root cause: the verdict only reached the log and the probe) - "
                            "the status bar currently holds " + std::to_string(held.size()) + " bytes, the payload folded onto one line is " +
                            std::to_string(folded.size()) + " bytes";
            return check;
        }
    }
    check.ok = true;
    return check;
}

std::string viewport_identity(const mmdm::gui::MainWindow& window)
{
    if (window.viewport() == nullptr) return std::string();
    return window.viewport()->scene().identity;
}

std::string number_text(double value);

bool probe_is_headless()
{
    return QGuiApplication::platformName() == QString::fromUtf8("offscreen");
}

void print_viewport_evidence(mmdm::gui::MainWindow& window, std::size_t index,
                             const mmdm::gui::AppOutcome& outcome, bool headless, bool flushed,
                             const std::string& conclusion_batch_sha256)
{
    mmdm::gui::Viewport* viewport = window.viewport();
    const mmdm::gui::MainWindow::ViewportLedger ledger = window.viewport_ledger();
    const int width = viewport != nullptr ? viewport->width() : 0;
    const int height = viewport != nullptr ? viewport->height() : 0;
    const int scene_frame = viewport != nullptr ? viewport->scene().frame : -1;
    const std::string scene_upload =
        viewport != nullptr && !viewport->scene().identity.empty() ? viewport->scene().identity
                                                                     : std::string();
    //   这一行在**探针**里读，而探针就是"点名要这些字节"的那一类入口：承认了要看那 64 位，
    //   就自己付这一遍。**产品那条路不付**：常驻那一拍与普通命令都不经过这里，
    //   装配自己一个字节都不喂给 sha256。这一趟里点名要它的不止这一行（[GIZMO] 那一行也要），
    //   所以那一遍由调用方算一次、两条结论行共用这一份值（同一个几何哈希不在同一趟里算两遍）。
    const std::string aspect = outcome.upload_scene.aspect > 0.0f ? number_text(outcome.upload_scene.aspect)
                                                                  : std::string();
    const std::string camera = outcome.upload_scene.camera_matrix_sha256;
    std::printf("[VIEWPORT] window op %d viewport=%dx%d session_frame=%d scene_frame=%d scene_upload=%s "
                "conclusion_frame=%d conclusion_upload=%s conclusion_batch_sha256=%s aspect=%s camera=%s uploads=%zu "
                "upload_identity=%s upload_frame=%d upload_vertex_bytes=%zu dirty=%d ledger=%s flushed=%d\n",
                static_cast<int>(index), width, height, window.session().state().frame, scene_frame,
                scene_upload.empty() ? "-" : scene_upload.c_str(), outcome.upload_frame,
                outcome.upload_identity.empty() ? "-" : outcome.upload_identity.c_str(),
                conclusion_batch_sha256.empty() ? "-" : conclusion_batch_sha256.c_str(),
                aspect.empty() ? "-" : aspect.c_str(), camera.empty() ? "-" : camera.c_str(),
                ledger.uploads, ledger.last_identity.empty() ? "-" : ledger.last_identity.c_str(),
                ledger.last_scene_frame, ledger.last_vertex_bytes,
                viewport != nullptr && viewport->scene_dirty() ? 1 : 0,
                headless ? "unavailable(offscreen)" : "real", flushed ? 1 : 0);
}

QString live_label_text(const mmdm::gui::MainWindow& window, const char* object_name)
{
    QLabel* label = window.findChild<QLabel*>(QString::fromUtf8(object_name));
    if (label == nullptr) return QString();
    QString text = label->text();
    text.replace(QString::fromUtf8("\n"), QString::fromUtf8(" / "));
    return text;
}

void print_timeline_evidence(mmdm::gui::MainWindow& window, std::size_t index)
{
    const mmdm::gui::TimelinePanel* panel = window.timeline();
    const mmdm::gui::AppState state = window.session().state();
    const int session_frame = state.frame;
    const mmdm::gui::TimelinePanel::Report report = panel != nullptr ? panel->report()
                                                                     : mmdm::gui::TimelinePanel::Report{};
    const int panel_frame = panel != nullptr ? panel->frame() : -1;
    // 界面文案走语言目录 ⇒ 这里比的是 tr()，不是一句手抄的中文字面量（否则判据会跟着机器区域走）。
    const bool live_says_no_session =
        live_label_text(window, mmdm::gui::TimelinePanel::kFrameName) ==
        mmdm::gui::i18n::tr("timeline.no_session_short");
    const bool matched = panel != nullptr &&
                         (report.has_session
                              ? (panel_frame == session_frame)
                              : (!state.has_session && !report.has_session && panel_frame == 0 &&
                                 report.slider_value == 0 && report.start_frame == 0 && report.end_frame == 0 &&
                                 live_says_no_session));
    std::printf("[TIMELINE] window op %d slider=%d frame=%d session_frame=%d matched=%d start=%d end=%d "
                "load_end=%d playing=%d has_session=%d cache=%s error=%s\n",
                static_cast<int>(index), report.slider_value, panel_frame, session_frame, matched ? 1 : 0,
                report.start_frame, report.end_frame, report.load_end_frame, report.playing ? 1 : 0,
                report.has_session ? 1 : 0, report.cache.c_str(),
                report.error.empty() ? "-" : report.error.c_str());
}

void print_timeline_live_evidence(mmdm::gui::MainWindow& window, std::size_t index)
{
    const mmdm::gui::TimelinePanel* panel = window.timeline();
    const mmdm::gui::TimelinePanel::Report report = panel != nullptr ? panel->report()
                                                                     : mmdm::gui::TimelinePanel::Report{};
    const QString frame_label = live_label_text(window, mmdm::gui::TimelinePanel::kFrameName);
    const QString time_label = live_label_text(window, mmdm::gui::TimelinePanel::kTimeName);
    const QString data_label = live_label_text(window, mmdm::gui::TimelinePanel::kDataName);
    // 这一格是界面文案：拿 tr() 比，不许拿一句手抄的中文字面量比（那会让判据跟着机器区域走）。
    const bool says_no_session = frame_label == mmdm::gui::i18n::tr("timeline.no_session_short");
    const bool no_session = says_no_session && !report.has_session;
    std::printf("[TIMELINE-LIVE] window op %d no_session=%d frame_label=%s time_label=%s data_label=%s "
                "slider=%d range=%d..%d\n",
                static_cast<int>(index), no_session ? 1 : 0, qPrintable(frame_label),
                qPrintable(time_label), qPrintable(data_label), report.slider_value, report.start_frame,
                report.end_frame);
}

void print_pixels_evidence(mmdm::gui::MainWindow& window, std::size_t index,
                           const mmdm::gui::AppOutcome& outcome)
{
    const mmdm::gui::Viewport* viewport = window.viewport();
    const int widget_width = viewport != nullptr ? viewport->width() : 0;
    const int widget_height = viewport != nullptr ? viewport->height() : 0;
    const mmdm::gui::AppSession& session = window.session();
    const int assembly_width = outcome.viewport_width;
    const int assembly_height = outcome.viewport_height;
    const int picking_width = session.gizmo().viewport_width();
    const int picking_height = session.gizmo().viewport_height();
    const bool matched = widget_width > 0 && widget_height > 0 && assembly_width == widget_width &&
                         assembly_height == widget_height && picking_width == widget_width &&
                         picking_height == widget_height;
    const std::string assembly_aspect =
        outcome.upload_scene.aspect > 0.0f ? number_text(outcome.upload_scene.aspect) : std::string("-");
    const std::string picking_aspect =
        picking_width > 0 && picking_height > 0
            ? number_text(static_cast<double>(picking_width) / static_cast<double>(picking_height))
            : std::string("-");
    std::printf("[PIXELS] window op %d widget=%dx%d assembly=%dx%d picking=%dx%d matched=%d "
                "assembly_aspect=%s picking_aspect=%s\n",
                static_cast<int>(index), widget_width, widget_height, assembly_width, assembly_height,
                picking_width, picking_height, matched ? 1 : 0, assembly_aspect.c_str(),
                picking_aspect.c_str());
}

std::string number_text(double value)
{
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.9g", value);
    return std::string(buffer);
}

// 为什么不是双精度逐位比：数值框把值舍到 6 位小数显示（任何 GUI 都这样），
bool same_as_displayed(double a, double b)
{
    char left[64];
    char right[64];
    std::snprintf(left, sizeof(left), "%.6f", a);
    std::snprintf(right, sizeof(right), "%.6f", b);
    return std::strcmp(left, right) == 0;
}

std::string fields_text(const std::vector<std::pair<std::string, double>>& fields)
{
    std::string text;
    for (const auto& field : fields) {
        if (!text.empty()) text += ",";
        text += field.first + ":" + number_text(field.second);
    }
    return text;
}

void print_panel_evidence(mmdm::gui::MainWindow& window, std::size_t index,
                          const mmdm::gui::AppOutcome& outcome)
{
    const mmdm::gui::PropertiesPanel* panel = window.properties();
    mmdm::gui::PropertiesPanel::LiveFields live;
    if (panel != nullptr) live = panel->live_fields();
    const std::vector<std::pair<std::string, double>> conclusion = outcome.pose.components();
    bool matched = (live.bone == outcome.pose.bone) && (live.bone_name == outcome.pose.bone_name) &&
                   (live.frame == outcome.pose.frame);
    if (live.has_bone != outcome.pose.ok) matched = false;
    const std::vector<std::pair<std::string, double>>& live_values = live.values;
    if (live_values.size() != conclusion.size()) matched = false;
    for (std::size_t k = 0; matched && k < conclusion.size(); k++) {
        if (live_values[k].first != conclusion[k].first) {
            matched = false;
            break;
        }
        if (!outcome.pose.ok) continue;
        if (!same_as_displayed(live_values[k].second, conclusion[k].second)) matched = false;
    }
    std::printf("[PROPS] window op %zu bone=%d name='%s' frame=%d has_bone=%d fields=%zu matched=%d "
                "live=[%s] conclusion=[%s] pose_line=%s\n",
                index, outcome.pose.bone, outcome.pose.bone_name.c_str(), outcome.pose.frame,
                live.has_bone ? 1 : 0, live.fields, matched ? 1 : 0, fields_text(live_values).c_str(),
                fields_text(conclusion).c_str(),
                outcome.pose.problem.empty() ? live.pose_line.c_str() : outcome.pose.problem.c_str());
}

void print_outline_evidence(mmdm::gui::MainWindow& window, std::size_t index,
                            const mmdm::gui::AppOutcome& outcome)
{
    const mmdm::gui::OutlinerPanel* panel = window.outliner();
    const mmdm::gui::AppState state = window.session().state();
    const int rows = panel != nullptr ? panel->rows_in_widget() : 0;
    const int selected_row = panel != nullptr ? panel->selected_row() : -1;
    const int row_bone = panel != nullptr ? panel->selected_bone() : -2;
    const std::string name = panel != nullptr ? panel->selected_name() : std::string();
    const bool rows_matched = rows == static_cast<int>(state.bones) + 1;
    const bool matched = row_bone == state.selected_bone;
    std::printf("[OUTLINE] window op %zu rows=%d session_bones=%zu rows_matched=%d selected_row=%d "
                "row_bone=%d conclusion_bone=%d selected_name='%s' matched=%d\n",
                index, rows, state.bones, rows_matched ? 1 : 0, selected_row, row_bone,
                state.selected_bone, name.c_str(), matched ? 1 : 0);
}

void print_gizmo_evidence(mmdm::gui::MainWindow& window, std::size_t index,
                          const mmdm::gui::AppOutcome& outcome,
                          const std::string& conclusion_upload_sha256)
{
    mmdm::gui::AppSession& session = window.session();
    mmdm::gui::GizmoSession& gizmo = session.gizmo();
    //   窗口这一侧的那一份：会话自己点名求一次（经摘要算子）。
    std::string gizmo_digest;
    std::string gizmo_digest_problem;
    if (gizmo.has_session()) {
        mmdm::gui::named_edit_data_digest(gizmo.timeline(), &gizmo_digest, &gizmo_digest_problem);
    }
    const int frame = session.state().frame >= 0 ? session.state().frame : 0;
    std::string gizmo_upload;
    if (gizmo.has_session() && session.state().has_model) {
        const mmdm::gui::GizmoUploadEvidence evidence =
            gizmo.upload_evidence(frame, gizmo.viewport_width(), gizmo.viewport_height());
        if (evidence.ok) gizmo_upload = evidence.digest;
    }
    //   结论那一侧**点名**要那一份摘要：问的是**会话自己那一个**对象（它俩是同一个时两处读数必须
    //   逐位相同；gizmo 另开一个会话就会当场红）。缝与证据都不再顺手带它，所以这里读不到"免费的
    //   那一份"：探针要它就得自己问一次，经摘要算子。
    std::string named_digest;
    std::string named_problem;
    if (session.timeline_session() != nullptr) {
        mmdm::gui::named_edit_data_digest(*session.timeline_session(), &named_digest, &named_problem);
    }
    const bool digest_same = !gizmo_digest.empty() && gizmo_digest == named_digest;
    //   两侧是不是同一批**字节**：比的是两枚**内容摘要** —— 算子会话那一侧的是 gizmo_upload，
    //   窗口结论那一侧的是结论那一行上的 conclusion_batch_sha256（调用方算一次，两条结论行共用；
    //   那一格就在同一趟的 [VIEWPORT] 行上，所以这里不再往这一行里塞第二份）。
    const bool upload_same =
        !gizmo_upload.empty() && !conclusion_upload_sha256.empty() &&
        gizmo_upload == conclusion_upload_sha256;
    std::printf("[GIZMO] window op %zu gizmo_digest=%s conclusion_digest=%s digest_same=%d "
                "gizmo_upload=%s conclusion_upload=%s upload_same=%d edit_attempted=%d edit_wrote=%d "
                "edit_bypassed=%d edit_operator=%s edit_translation=%d edit_rotation=%d\n",
                index, gizmo_digest.empty() ? "-" : gizmo_digest.c_str(),
                named_digest.empty() ? "-" : named_digest.c_str(), digest_same ? 1 : 0,
                gizmo_upload.empty() ? "-" : gizmo_upload.c_str(),
                outcome.upload_identity.empty() ? "-" : outcome.upload_identity.c_str(),
                upload_same ? 1 : 0, outcome.edit_attempted ? 1 : 0, outcome.edit_wrote ? 1 : 0,
                outcome.edit_bypassed ? 1 : 0,
                outcome.edit_operator.empty() ? "-" : outcome.edit_operator.c_str(),
                outcome.edit_has_translation ? 1 : 0, outcome.edit_has_rotation ? 1 : 0);
}

void print_physics_evidence(mmdm::gui::MainWindow& window, std::size_t index)
{
    const mmdm::gui::AppPhysics physical = window.session().physics();
    std::printf("[PHYSICS] window op %zu has_session=%d profile=%s origin=%s substeps=%d step_seconds=%s "
                "stepper=%d advanced=%d frame=%d bones=%zu world_sha256=%s bone_sha256=%s pose_sha256=%s "
                "vertex_sha256=%s\n",
                index, physical.has_session ? 1 : 0,
                physical.profile.empty() ? "-" : physical.profile.c_str(),
                physical.profile_origin.empty() ? "-" : physical.profile_origin.c_str(),
                physical.substeps, number_text(physical.step_seconds).c_str(), physical.stepper ? 1 : 0,
                physical.advanced ? 1 : 0, physical.frame, physical.bones,
                physical.world_sha256.empty() ? "-" : physical.world_sha256.c_str(),
                physical.bone_sha256.empty() ? "-" : physical.bone_sha256.c_str(),
                physical.pose_sha256.empty() ? "-" : physical.pose_sha256.c_str(),
                physical.vertex_sha256.empty() ? "-" : physical.vertex_sha256.c_str());
}
std::string vector3_text(const mmdm::Vec3& value)
{
    return number_text(value.x) + ", " + number_text(value.y) + ", " + number_text(value.z);
}

void print_navigation_evidence(mmdm::gui::MainWindow& window, std::size_t index,
                               const mmdm::gui::AppOutcome& outcome,
                               const mmdm::gui::Viewport::ViewNavigationEvents& nav_before)
{
    const mmdm::gui::AppViewCamera view = window.session().view_camera();
    const mmdm::gui::AppState state = window.session().state();
    //   这一格也是**点名**要来的（经摘要算子）：导航那条路不会自己产生它。
    std::string named_digest;
    std::string named_problem;
    if (window.session().timeline_session() != nullptr) {
        mmdm::gui::named_edit_data_digest(*window.session().timeline_session(), &named_digest, &named_problem);
    }
    const mmdm::gui::Viewport* viewport = window.viewport();
    const mmdm::gui::Viewport::ViewNavigationEvents nav =
        viewport != nullptr ? viewport->view_navigation_events()
                            : mmdm::gui::Viewport::ViewNavigationEvents{};
    const std::string widget_camera =
        viewport != nullptr && !viewport->scene().camera_matrix_sha256.empty()
            ? viewport->scene().camera_matrix_sha256
            : std::string();
    const mmdm::gui::AppView& step = outcome.view_nav;
    std::printf("[NAV] window op %zu has_session=%d active=%d source=%s session_source=%s frame=%d "
                "pivot=(%s) yaw=%s pitch=%s distance=%s "
                "gesture=%s phase=%s button=%s dx=%s dy=%s steps=%d clamped=%d clamp=%s "
                "assembly=%s picking=%s session=%s cameras_matched=%d upload=%s widget_camera=%s "
                "nav_events=%d handled=%d fell_through=%d delivery_failures=%d "
                "undo_depth=%zu undo_cursor=%zu digest=%s\n",
                index, view.has_session ? 1 : 0, view.editor_camera ? 1 : 0,
                view.camera_source.empty() ? "-" : view.camera_source.c_str(),
                view.session_camera_source.empty() ? "-" : view.session_camera_source.c_str(), view.frame,
                vector3_text(view.pivot).c_str(), number_text(view.yaw).c_str(),
                number_text(view.pitch).c_str(), number_text(view.distance).c_str(),
                step.gesture.empty() ? "-" : step.gesture.c_str(),
                step.phase.empty() ? "-" : step.phase.c_str(),
                step.button.empty() ? "-" : step.button.c_str(), number_text(step.dx).c_str(),
                number_text(step.dy).c_str(), step.steps, step.clamped ? 1 : 0,
                step.clamp.empty() ? "-" : step.clamp.c_str(),
                view.assembly_camera_sha256.empty() ? "-" : view.assembly_camera_sha256.c_str(),
                view.picking_camera_sha256.empty() ? "-" : view.picking_camera_sha256.c_str(),
                view.session_camera_sha256.empty() ? "-" : view.session_camera_sha256.c_str(),
                view.cameras_matched ? 1 : 0,
                outcome.upload_scene.camera_matrix_sha256.empty()
                    ? "-"
                    : outcome.upload_scene.camera_matrix_sha256.c_str(),
                widget_camera.empty() ? "-" : widget_camera.c_str(),
                nav.events - nav_before.events, nav.handled - nav_before.handled,
                nav.fell_through - nav_before.fell_through, nav.delivery_failures,
                state.undo_depth, state.undo_cursor,
                named_digest.empty() ? "-" : named_digest.c_str());
}

void print_bone_pixel_evidence(mmdm::gui::MainWindow& window, std::size_t index,
                               const mmdm::gui::AppOutcome& outcome)
{
    const mmdm::gui::GizmoSession::BonePixelProjection& p = outcome.bone_pixel;
    if (!p.ok && p.error.empty()) return;   // 这一条 op 与骨像素无关：不打空行
    std::string view_text;
    std::string projection_text;
    if (p.ok) {
        for (int i = 0; i < 16; ++i) {
            if (i != 0) {
                view_text += ",";
                projection_text += ",";
            }
            view_text += number_text(p.matrices.view.m[i]);
            projection_text += number_text(p.matrices.projection.m[i]);
        }
    }
    std::printf("[PIXEL-OF] window op %zu ok=%d bone=%d name='%s' frame=%d size=%dx%d world=(%s) "
                "pixel=(%s) look_at=(%s) look_at_pixel=(%s) camera=%s view=[%s] projection=[%s] error=%s\n",
                index, p.ok ? 1 : 0, p.bone, p.bone_name.c_str(), p.frame, p.width, p.height,
                vector3_text(p.world).c_str(),
                (number_text(p.pixel.x) + "," + number_text(p.pixel.y)).c_str(),
                vector3_text(p.look_at).c_str(),
                (number_text(p.look_at_pixel.x) + "," + number_text(p.look_at_pixel.y)).c_str(),
                p.camera_matrix_sha256.empty() ? "-" : p.camera_matrix_sha256.c_str(),
                p.ok ? view_text.c_str() : "-", p.ok ? projection_text.c_str() : "-",
                p.error.empty() ? "-" : p.error.c_str());
}

//   控制台面板的**活控件**读数：它此刻印着什么、亮不亮、这一份命名空间跑过几次。
//   窗口探针那条 console: op 与人按面板上那个「运行」走的是**同一条**执行器，所以这一行
//   读到的就是控制台本身（换成执行器，它就红）。
void print_console_evidence(const mmdm::gui::MainWindow& window, std::size_t index)
{
    const mmdm::gui::ConsolePanel* console = window.console();
    if (console == nullptr) {
        std::printf("[CONSOLE] window op %d found=0\n", static_cast<int>(index));
        return;
    }
    QString text = console->panel_text();
    text.replace(QString::fromUtf8("\n"), QString::fromUtf8(" | "));
    std::printf("[CONSOLE] window op %d found=1 visible=%d executions=%lld text=%s\n",
                static_cast<int>(index), console->visible() ? 1 : 0,
                console->executions(), qPrintable(text));
}

void print_help_evidence(const mmdm::gui::MainWindow& window, std::size_t index,
                         const mmdm::gui::AppOutcome& outcome)
{
    if (outcome.help_payload.empty()) return;
    const mmdm::gui::MainWindow::HelpDisplayReport report = window.help_display_report();
    const std::string payload = outcome.help_payload;
    const std::string payload_sha256 = mmdm::sha256_of_text(payload);
    const QString panel = window.help_panel_text();
    const std::string panel_text = panel.toStdString();
    const std::string panel_text_sha256 = mmdm::sha256_of_text(panel_text);
    QStatusBar* bar = window.findChild<QStatusBar*>(QString::fromUtf8("mmdm_statusbar"));
    const QString held = bar != nullptr ? bar->currentMessage() : QString();
    const std::string statusbar = held.toStdString();
    const std::string folded = mmdm::gui::one_line(payload);
    const bool statusbar_has_payload = !folded.empty() && statusbar.size() >= folded.size() &&
                                       statusbar.compare(statusbar.size() - folded.size(), folded.size(),
                                                         folded) == 0;
    std::size_t lines = 0;
    for (const char ch : payload) {
        if (ch == '\n') ++lines;
    }
    const mmdm::gui::HelpDisplayDecision arm_headless = mmdm::gui::help_display_decision(true, true);
    const mmdm::gui::HelpDisplayDecision arm_hidden = mmdm::gui::help_display_decision(false, false);
    const mmdm::gui::HelpDisplayDecision arm_window = mmdm::gui::help_display_decision(false, true);
    std::printf("[HELP] window op %d kind=%s platform=%s headless=%d interactive=%d display=%s "
                "reason='%s' display_calls=%zu shown=%zu panel_found=%d panel_visible=%d "
                "payload_bytes=%zu payload_lines=%zu payload_sha256=%s panel_text_bytes=%zu "
                "panel_text_sha256=%s panel_text_matches_payload=%d statusbar_has_payload=%d "
                "truth_table=headless:%s,hidden:%s,window:%s\n",
                static_cast<int>(index), outcome.help_kind.c_str(),
                qPrintable(QGuiApplication::platformName()), report.headless ? 1 : 0,
                report.interactive ? 1 : 0, report.display.c_str(), report.reason.c_str(),
                report.display_calls, report.shown, report.panel_found ? 1 : 0,
                report.panel_visible ? 1 : 0, payload.size(), lines, payload_sha256.c_str(),
                panel_text.size(), panel_text_sha256.c_str(),
                panel_text == payload ? 1 : 0, statusbar_has_payload ? 1 : 0,
                arm_headless.name.c_str(), arm_hidden.name.c_str(), arm_window.name.c_str());
    std::printf("[HELP-PAYLOAD] window op %d kind=%s begin bytes=%zu lines=%zu sha256=%s\n",
                static_cast<int>(index), outcome.help_kind.c_str(), payload.size(), lines,
                payload_sha256.c_str());
    std::fputs(payload.c_str(), stdout);
    if (payload.empty() || payload.back() != '\n') std::fputc('\n', stdout);
    std::printf("[HELP-PAYLOAD] window op %d kind=%s end\n", static_cast<int>(index),
                outcome.help_kind.c_str());
}
}  // namespace

// 为什么由**探针**来量（不许读被测实现自报的数当证据）：
struct ProgressInstrument {
    long long ticks = 0;
    QTimer timer;
    QElapsedTimer clock;
    std::vector<mmdm::gui::AppExportProgress> events;
    long long first_event_ms = 0;
    long long last_event_ms = 0;
    bool widget_seen = false;        // 控件真的被写过吗
    bool widget_visible_during = false;
    int widget_value = 0;            // 观察到的**最后**一个控件读数（活控件）
    int widget_max = 0;
    int widget_low = 0;              // 观察到的控件值的区间（判"控件真的在走"）
    int widget_high = 0;
    long long widget_ahead_max = 0;  // 控件**跑在进度前面**的最大格数（必须是 0：假进度就是这一条）
    long long widget_behind_max = 0; // 控件**落后**的最大格数（窗口按 ≈1% 节流 ⇒ 有上界）
    std::string widget_text;
    long long frames = 0;
    long long frame_first = 0;
    long long frame_last = 0;
    long long frame_total = 0;
    bool per_frame = true;
    bool monotone = true;
    long long stages = 0;
    std::string stage;
    long long stage_step = 0;
    long long stage_steps = 0;
    std::vector<long long> sequence;

    void reset() {
        ticks = 0;
        events.clear();
        first_event_ms = 0;
        last_event_ms = 0;
        widget_seen = false;
        widget_visible_during = false;
        widget_value = 0;
        widget_max = 0;
        widget_low = 0;
        widget_high = 0;
        widget_ahead_max = 0;
        widget_behind_max = 0;
        widget_text.clear();
        frames = 0;
        frame_first = 0;
        frame_last = 0;
        frame_total = 0;
        per_frame = true;
        monotone = true;
        stages = 0;
        stage.clear();
        stage_step = 0;
        stage_steps = 0;
        sequence.clear();
    }
    void arm() {
        clock.start();
        timer.start();
    }
    void disarm() { timer.stop(); }
    long long op_ms() const { return clock.elapsed(); }
    void observe(const mmdm::gui::AppExportProgress& event, const mmdm::gui::MainWindow& window) {
        if (events.empty()) first_event_ms = clock.elapsed();
        last_event_ms = clock.elapsed();
        events.push_back(event);
        if (event.frame_kind) {
            if (frames == 0) frame_first = event.done;
            else {
                if (event.done < frame_last) monotone = false;
                if (event.done != frame_last + 1) per_frame = false;
            }
            ++frames;
            frame_last = event.done;
            frame_total = event.total;
            sequence.push_back(event.done);
        } else {
            ++stages;
            stage = event.stage;
            stage_step = event.step;
            stage_steps = event.steps;
        }
        const mmdm::gui::MainWindow::ExportProgressFeedback feedback = window.export_progress_feedback();
        if (feedback.widget_writes > 0) {
            if (!widget_seen) widget_low = feedback.widget_value;
            widget_seen = true;
            widget_value = feedback.widget_value;
            widget_max = feedback.widget_max;
            widget_text = feedback.widget_text.toStdString();
            widget_visible_during = widget_visible_during || feedback.widget_visible;
            if (event.frame_kind) {
                const long long ahead = static_cast<long long>(feedback.widget_value) - event.done;
                const long long behind = event.done - static_cast<long long>(feedback.widget_value);
                if (ahead > widget_ahead_max) widget_ahead_max = ahead;
                if (behind > widget_behind_max) widget_behind_max = behind;
                if (feedback.widget_value < widget_low) widget_low = feedback.widget_value;
                if (feedback.widget_value > widget_high) widget_high = feedback.widget_value;
            }
        }
    }
};

void print_progress_evidence(const mmdm::gui::MainWindow& window, const mmdm::gui::AppOutcome& outcome,
                             std::size_t index, long long op_ms, const ProgressInstrument& instrument)
{
    const std::vector<long long>& sequence = instrument.sequence;
    std::string seq_text;
    const std::size_t n = sequence.size();
    for (std::size_t k = 0; k < n; ++k) {
        bool take = n <= 64;
        if (!take) {
            const std::size_t stride = n / 8 == 0 ? 1 : n / 8;
            take = k < 4 || k + 4 >= n || (stride != 0 && k % stride == 0);
        }
        if (!take) continue;
        if (!seq_text.empty()) seq_text += ",";
        seq_text += std::to_string(sequence[k]);
    }
    if (!n) seq_text = "-";
    if (n > 64) seq_text = seq_text + ",…(" + std::to_string(n) + " lines)";

    const mmdm::gui::MainWindow::ExportProgressFeedback feedback = window.export_progress_feedback();
    const std::string live_widget_text = feedback.widget_text.toStdString();
    const mmdm::gui::AppExportProgressReport& report = outcome.export_progress;
    std::printf("[PROGRESS] window op %d ticks=%lld op_ms=%lld events=%zu frames=%lld frame_first=%lld "
                "frame_last=%lld frame_total=%lld per_frame=%d monotone=%d stages=%lld stage=%s "
                "stage_step=%lld/%lld first_event_ms=%lld last_event_ms=%lld seq=%s "
                "widget_seen=%d widget_visible_during=%d widget_ahead_max=%lld widget_behind_max=%lld "
                "widget_low=%d widget_high=%d widget_during_value=%d "
                "widget_during_max=%d widget_during_text='%s' widget_found=%d widget_value=%d "
                "widget_max=%d widget_visible=%d widget_text='%s' feedback_wired=%d feedback_mode=%s "
                "feedback_callbacks=%lld feedback_widget_writes=%lld feedback_thrown=%lld "
                "session_frames=%lld session_first=%lld session_last=%lld session_total=%lld "
                "session_per_frame=%d session_monotone=%d session_stages=%lld session_stage=%s "
                "session_pumps=%lld session_callback_errors=%lld session_callback_error='%s'\n",
                static_cast<int>(index), instrument.ticks, op_ms, instrument.events.size(),
                instrument.frames, instrument.frame_first, instrument.frame_last, instrument.frame_total,
                instrument.per_frame ? 1 : 0, instrument.monotone ? 1 : 0, instrument.stages,
                instrument.stage.empty() ? "-" : instrument.stage.c_str(), instrument.stage_step,
                instrument.stage_steps, instrument.first_event_ms, instrument.last_event_ms,
                seq_text.c_str(), instrument.widget_seen ? 1 : 0,
                instrument.widget_visible_during ? 1 : 0, instrument.widget_ahead_max,
                instrument.widget_behind_max, instrument.widget_low, instrument.widget_high,
                instrument.widget_value, instrument.widget_max,
                instrument.widget_text.c_str(), feedback.widget_found ? 1 : 0, feedback.widget_value,
                feedback.widget_max, feedback.widget_visible ? 1 : 0, live_widget_text.c_str(),
                feedback.wired ? 1 : 0, feedback.mode.c_str(), feedback.callbacks,
                feedback.widget_writes, feedback.thrown, report.frame_events, report.frame_first,
                report.frame_done, report.frame_total, report.frame_per_frame ? 1 : 0,
                report.frame_monotone ? 1 : 0, report.stage_events,
                report.stage.empty() ? "-" : report.stage.c_str(), report.pumps,
                report.callback_errors, report.callback_error.empty() ? "-" : report.callback_error.c_str());
}

constexpr int kWindowProbeWaitMillis = 20000;

int runWindowProbe(const WindowProbeRequest& args, int argc, char** argv)
{
    use_offscreen_unless_overridden();
    QApplication app(argc, argv);

    mmdm::gui::MainWindow window;
    if (args.profile_given) window.session().set_profile(args.profile);
    const bool headless = probe_is_headless();
    if (!headless) {
        const char* env_rhi = std::getenv("MMDM_RHI_BACKEND");
        const std::string env_name = env_rhi == nullptr ? std::string() : std::string(env_rhi);
        const mmdm::gui::RhiArgs resolved =
            mmdm::gui::resolve_rhi_request(std::string(), false, env_name, env_rhi != nullptr);
        if (!resolved.ok) {
            std::fprintf(stderr, "%s\n", resolved.error.c_str());
            std::fprintf(stderr, "[FAIL] window_probe: the backend request of the real-window path is not recognised (rc=2)\n");
            return 2;
        }
        mmdm::gui::RhiRequest rhi_request = resolved.request;
        if (env_rhi != nullptr) rhi_request.explicit_request = true;
        if (window.viewport() != nullptr) {
            window.viewport()->set_rhi_policy(rhi_request, /*enforce=*/true);
        }
    }
    window.show();
    settle_layout(app, window);

    const QString report = mmdm::gui::smoke_report(window);
    if (!report.isEmpty()) {
        std::fprintf(stderr, "%s\n", qPrintable(report));
        std::fprintf(stderr, "[FAIL] gui window probe: the shell smoke test went red first, so the wiring probe means nothing (rc=1)\n");
        std::fflush(stderr);
        return 1;
    }

    std::printf("[INFO] gui window probe: platform=%s window=%dx%d viewport=%dx%d key widgets=%d/%d menus=%s\n",
                qPrintable(QGuiApplication::platformName()), window.width(), window.height(),
                window.viewport() != nullptr ? window.viewport()->width() : 0,
                window.viewport() != nullptr ? window.viewport()->height() : 0,
                static_cast<int>(mmdm::gui::key_widgets().size()),
                static_cast<int>(mmdm::gui::key_widgets().size()),
                qPrintable(mmdm::gui::menu_titles(window)));

    std::printf("[INFO] gui window probe: the session profile selection is '%s' (--profile was given=%d; not given = the default '%s' -"
                " the window default really advances physics. The physics preview item (View menu) can switch it in the session; the state is in the"
                " [PHYSICS] line of every op and in the profile= / physics= cells of state=)\n",
                window.session().profile_choice().c_str(), args.profile_given ? 1 : 0,
                mmdm::gui::kAppSessionProfileDefault);

    std::printf("%s\n", qPrintable(mmdm::gui::i18n_report(window, QString::fromUtf8("window i18n"))));
    std::fflush(stdout);

    const int clicks = language_clicks();
    for (int i = 0; i < clicks; ++i) {
        QToolButton* cell = window.findChild<QToolButton*>(QString::fromUtf8("mmdm_statusbar_language"));
        if (cell == nullptr) {
            std::fprintf(stderr, "[FAIL] $MMDM_UI_LANG_CLICKS=%d: the language button cannot be found on the status bar"
            " (mmdm_statusbar_language is not in the tree, rc=2)\n", clicks);
            std::fflush(stderr);
            return 2;
        }
        cell->click();
        app.processEvents(QEventLoop::AllEvents);
    }
    if (clicks > 0) {
        const QString clicked = QString::fromUtf8("window i18n after-clicks clicks=%1").arg(clicks);
        std::printf("%s\n", qPrintable(mmdm::gui::i18n_report(window, clicked)));
        std::printf("%s\n", qPrintable(mmdm::gui::i18n_tip_report(window, clicked)));
    }
    std::fflush(stdout);

    if (!headless) {
        const bool drew = window.wait_for_viewport_frames(kWindowProbeWaitMillis);
        const mmdm::gui::Viewport::Report& viewport_report =
            window.viewport() != nullptr ? window.viewport()->report() : mmdm::gui::Viewport::Report{};
        if (!drew || !viewport_report.ok) {
            const std::string failure =
                (viewport_report.attempted || !viewport_report.failure.empty())
                    ? viewport_report.failure
                    : std::string("[FAIL] gui window probe: initialize() was never called before the timeout - the top-level window of platform ") +
                          QGuiApplication::platformName().toStdString() +
                          " has no RHI at all. The requested backend is in $MMDM_RHI_BACKEND (default d3d11). " +
                          mmdm::gui::rhi_environment_report();
            std::fprintf(stderr, "%s", failure.c_str());
            if (!failure.empty() && failure.back() != '\n') std::fprintf(stderr, "\n");
            std::fprintf(stderr,
                         "[FAIL] gui window probe: the backend assertion of the real-window path did not hold => the viewport drew NOT ONE PIXEL and"
                         " there was no upload at all (rc=1): that is the premise of the path that needs a real upload ledger\n");
            std::fflush(stderr);
            return 1;
        }
        std::printf("%s\n", viewport_report.line.c_str());
    }

    {
        QLabel* properties = window.findChild<QLabel*>(QString::fromUtf8("mmdm_properties_state"));
        QString properties_text;
        if (properties != nullptr) {
            properties_text = properties->text();
            properties_text.replace(QString::fromUtf8("\n"), QString::fromUtf8(" / "));
        }
        std::printf("[PANEL] window properties objectName=mmdm_properties_state found=%d text=%s\n",
                    properties != nullptr ? 1 : 0, qPrintable(properties_text));
    }

    const mmdm::gui::ActionReport actions = mmdm::gui::action_report(window);
    std::printf("%s\n", actions.lines.c_str());
    //   菜单那一张表是谁的事 / 落点叫什么 / 勾了没有 / 能不能用：四格都是"这一个窗口此刻"的读数
    //   （行那一侧自己不去刷新它们）。
    std::printf("%s\n", qPrintable(mmdm::gui::menu_state_report(window)));
    std::fflush(stdout);
    std::printf("%s\n", qPrintable(mmdm::gui::i18n_tip_report(window, QString::fromUtf8("window i18n"))));
    bool failed = false;
    if (!actions.ok) {
        std::fprintf(stderr, "[FAIL] gui window probe: %zu menu actions did not pass (see the ones named above, one by one; rc=1)\n",
                     actions.missing);
        failed = true;
    }

    ProgressInstrument instrument;
    instrument.timer.setInterval(1);
    QObject::connect(&instrument.timer, &QTimer::timeout, [&instrument]() { ++instrument.ticks; });
    window.set_export_progress_observer([&instrument, &window](const mmdm::gui::AppExportProgress& event) {
        instrument.observe(event, window);
    });

    std::printf("[INFO] gui window probe: below are the RAW verdicts of every --op"
    " (the probe only reports facts; the expected values are judged by the tests outside - only one-line-per-trigger"
    " and a not-implemented item must name its ticket number are verdicts of the probe itself)\n");
    for (std::size_t i = 0; i < args.ops.size(); ++i) {
        const mmdm::gui::WindowOp& op = args.ops[i];
        //   这一条 op 各往两本账里添了几行：**会话账**（真的动了会话的动作）与**前端记录**
        //   （这一跑里这个前端做的事：帮助 / 面板开关 / 视角 / 控制台那一笔执行账…）。
        //   两条都按**计数差**读（不读行文本：判据不判措辞），合起来是"这一条 op 恰好写了一行账"。
        const std::size_t account_before = window.session().session_account().size();
        const std::size_t record_before = window.session().front_end_record().size();
        instrument.reset();
        instrument.arm();
        const mmdm::gui::Viewport::ViewNavigationEvents nav_before =
            window.viewport() != nullptr ? window.viewport()->view_navigation_events()
                                         : mmdm::gui::Viewport::ViewNavigationEvents{};
        const mmdm::gui::AppOutcome& outcome = window.run_window_op(op);
        //   控件**此刻**手里那一批的**内容摘要** —— 就在这条 op 自己把那一批交下去的那一刻读
        //   （窗口那条命令路的收尾就是 show_the_session_now(结局那一份)，交完才回到这里）。
        //   守卫问的是"这条 op 交下去的那一批，控件收到了没有"，不是"这条 op 之后很久控件还拿着它没有"：
        //   实时预览下常驻那一拍（resident_world_beat）本来就按拍把**又走了一拍**的世界交给窗口，
        //   于是"op 之后控件手里换成下一拍那一份"是**合法**的，不是这条判据要抓的坏法。
        const std::string widget_upload_sha256 =
            outcome.upload_ok && window.viewport() != nullptr
                ? viewport_scene_digest(window.viewport()->scene())
                : std::string();
        instrument.disarm();   // 仪器只覆盖"这一条 op 本身"（后面的抽事件/刷新不算法）
        const long long op_ms = instrument.op_ms();
        const std::size_t account_after = window.session().session_account().size();
        const std::size_t record_after = window.session().front_end_record().size();
        for (const std::string& note : outcome.notes) std::printf("%s\n", note.c_str());
        std::printf("[STEP] window op %d %s ok=%d status=%s action=%s command=%s account_delta=%lld "
                    "account_lines=%zu record_delta=%lld record_lines=%zu upload=%s viewport=%s "
                    "upload_vertices=%zu upload_indices=%zu "
                    "upload_frame=%d state=%s upload_error=%s message=%s\n",
                    static_cast<int>(i), op.text.c_str(), outcome.ok ? 1 : 0, outcome.status.c_str(),
                    outcome.action.c_str(), outcome.command.c_str(),
                    static_cast<long long>(account_after) - static_cast<long long>(account_before),
                    account_after,
                    static_cast<long long>(record_after) - static_cast<long long>(record_before),
                    record_after,
                    outcome.upload_identity.empty() ? "-" : outcome.upload_identity.c_str(),
                    viewport_identity(window).empty() ? "-" : viewport_identity(window).c_str(),
                    outcome.upload_vertices, outcome.upload_indices, outcome.upload_frame,
                    window.session().state_text().c_str(),
                    outcome.upload_error.empty() ? "-" : outcome.upload_error.c_str(),
                    outcome.message.c_str());
        print_progress_evidence(window, outcome, i, op_ms, instrument);
        {
            QStatusBar* bar = window.findChild<QStatusBar*>(QString::fromUtf8("mmdm_statusbar"));
            QString held = bar != nullptr ? bar->currentMessage() : QString();
            held.replace(QString::fromUtf8("\n"), QString::fromUtf8(" / "));
            std::printf("[STATUS] window op %d path=%s from_queue=%d statusbar=%s\n",
                        static_cast<int>(i),
                        outcome.file_path.empty() ? "-" : outcome.file_path.c_str(),
                        outcome.file_from_queue ? 1 : 0, qPrintable(held));
        }
        print_console_evidence(window, i);
        print_help_evidence(window, i, outcome);
        print_physics_evidence(window, i);
        print_panel_evidence(window, i, outcome);
        print_outline_evidence(window, i, outcome);
        //   这一批字节的**内容摘要**：算一遍，两条结论行（[GIZMO] 与 [VIEWPORT]）读同一份值。
        const std::string conclusion_upload_sha256 =
            outcome.upload_scene.ok ? viewport_scene_digest(outcome.upload_scene) : std::string();
        print_gizmo_evidence(window, i, outcome, conclusion_upload_sha256);
        bool flushed = false;
        if (!headless && window.viewport() != nullptr && window.viewport()->scene_dirty()) {
            flushed = window.flush_viewport_uploads(kWindowProbeWaitMillis);
        }
        print_viewport_evidence(window, i, outcome, headless, flushed, conclusion_upload_sha256);
        print_timeline_evidence(window, i);
        print_timeline_live_evidence(window, i);
        print_pixels_evidence(window, i, outcome);
        print_navigation_evidence(window, i, outcome, nav_before);
        print_bone_pixel_evidence(window, i, outcome);
        if (window.viewport() != nullptr &&
            window.viewport()->view_navigation_events().delivery_failures >
                nav_before.delivery_failures) {
            std::fprintf(stderr, "[FAIL] window op %d %s: %s\n", static_cast<int>(i), op.text.c_str(),
                         window.viewport()->view_navigation_events().last_failure.c_str());
            failed = true;
        }
        if (!headless && !flushed && window.viewport() != nullptr &&
            window.viewport()->scene_dirty()) {
            std::fprintf(stderr,
                         "[FAIL] window op %d %s: the widget did NOT hand over a new batch of bytes (the scene stayed dirty,"
                         " uploads stayed at %zu) - that-the-picture-follows is broken at the real upload layer (rc=1)\n",
                         static_cast<int>(i), op.text.c_str(), window.viewport_ledger().uploads);
            failed = true;
        }
        const OpCheck check =
            check_window_op(window, op, account_before, account_after, record_before, record_after,
                            conclusion_upload_sha256, widget_upload_sha256);
        if (!check.ok) {
            std::fprintf(stderr, "[FAIL] window op %d %s: %s\n", static_cast<int>(i), op.text.c_str(),
                         check.failure.c_str());
            failed = true;
            continue;   // 这一条已经点名了（同一件事不报两遍）
        }
        if (!outcome.ok) {
            const mmdm::gui::AppAction* spec = op.kind == mmdm::gui::WindowOpKind::Trigger
                                                   ? mmdm::gui::find_app_action(op.name)
                                                   : nullptr;
            const bool designed_refusal = spec != nullptr && spec->ticket != 0;
            if (!designed_refusal) {
                std::fprintf(stderr, "[FAIL] window op %d %s: the command named a refusal (rc=1): %s\n",
                             static_cast<int>(i), op.text.c_str(), outcome.message.c_str());
                failed = true;
            }
        }
    }

    // 跑完 op 之后再报一次界面文本：面板里那几句是**有会话时**才刷新的，起步那一次读到的是空会话。
    std::printf("%s\n", qPrintable(mmdm::gui::i18n_report(window, QString::fromUtf8("window i18n after-ops"))));
    std::printf("%s\n", qPrintable(mmdm::gui::i18n_tip_report(window, QString::fromUtf8("window i18n after-ops"))));
    //   跑完那一串 op 之后再读一次菜单那一张表：勾选态从下层现读这件事在这一行上读得到
    //   （比如"切到实时预览之后，勾的是实时那一项而不是导出那一项"）。
    std::printf("%s\n", qPrintable(mmdm::gui::menu_state_report(window, QString::fromUtf8("after-ops"))));
    std::fflush(stdout);

    const std::string final_upload = viewport_identity(window);
    std::printf("[STATE] window app-session %s upload=%s\n", window.session().state_text().c_str(),
                final_upload.empty() ? "-" : final_upload.c_str());
    std::fflush(stdout);

    if (args.shot_requested) {
        const int shot_vw = window.session().viewport_width();
        const int shot_vh = window.session().viewport_height();
        std::string refusal;
        if (headless) {
            refusal = "--shot needs a REAL WINDOW: this is HEADLESS (platform=" +
                      QGuiApplication::platformName().toStdString() +
                      ") - the offscreen platform plugin has no RhiBasedRendering capability => the viewport drew not one pixel,"
                      " so what is captured is an empty shell. For a picture: set QT_QPA_PLATFORM=windows and run the same window_probe again.";
        } else if (shot_vw <= 0 || shot_vh <= 0) {
            refusal = "--shot: the real widget pixels of the viewport are " + std::to_string(shot_vw) + "x" +
                      std::to_string(shot_vh) + " (size zero) - the widget has not been laid out yet => this picture means nothing."
                      " (assembly and picking use the same pair; 0x0 is always a named refusal and a constant is never substituted.)";
        } else if (!window.session().has_session()) {
            refusal = "--shot: there is NO SESSION yet (first File -> New Project / Import PMX . VMD,"
                      " or --op open-model:<pmx> --op open-motion:<vmd>) - "
                      "the gap registered in item 7 is exactly that there is no picture of a real window WITH a model loaded.";
        }
        if (!refusal.empty()) {
            std::fprintf(stderr, "[FAIL] %s\n", refusal.c_str());
            std::fflush(stderr);
            failed = true;
        } else {
            mmdm::gui::ScreenshotRequest request;
            request.path = QString::fromUtf8(args.shot_path.c_str());
            request.width = window.width();
            request.height = window.height();
            std::printf("[SHOT] --shot %s: the line below is the PRODUCT ITSELF (* not a verdict *: the pixels are not compared,"
                        " no baseline is stored, it does not enter the tools\\test.bat judgement - it is only for checking that it looks right)\n",
                        args.shot_path.c_str());
            const mmdm::gui::ScreenshotOutcome shot = mmdm::gui::capture_screenshot(window, request);
            if (!shot.ok) {
                std::fprintf(stderr, "%s\n", qPrintable(shot.failure));
                std::fprintf(stderr, "[FAIL] --shot: no product landed (rc=1; the kind of failure is in the previous line)\n");
                std::fflush(stderr);
                failed = true;
            } else {
                std::printf("%s\n", qPrintable(shot.line));
                std::printf("[INFO] --shot is not a verdict (acceptance = smoke_test):"
                            " this PNG is only for checking that it looks right; the pixels differ from machine to machine anyway -"
                            " nothing is compared and there is no baseline.\n");
            }
            std::fflush(stdout);
        }
    }
    if (failed) {
        std::fprintf(stderr, "[FAIL] gui window probe: one of the ones named above did not hold (rc=1)\n");
        std::fflush(stderr);
        return 1;
    }
    const mmdm::gui::MainWindow::ViewportLedger final_ledger = window.viewport_ledger();
    std::printf("[OK] gui window probe: actions=%zu ops=%zu account_lines=%zu record_lines=%zu viewport=%dx%d uploads=%zu "
                "ledger=%s (exactly one line per trigger, in the session's own account when the action really acted and in the front-end record otherwise; the session state, the sha256 of the bytes to upload and the real upload ledger are above)\n",
                mmdm::gui::app_actions().size(), args.ops.size(),
                window.session().session_account().size(), window.session().front_end_record().size(),
                window.viewport() != nullptr ? window.viewport()->width() : 0,
                window.viewport() != nullptr ? window.viewport()->height() : 0, final_ledger.uploads,
                headless ? "unavailable(offscreen)" : "real");
    if (headless) {
        std::printf("[INFO] gui window probe: headless (offscreen) gets no RHI => the upload ledger is EMPTY (ledger="
                    " unavailable); what is judged here is the sha256 of the bytes to upload (the same assembly implementation that set_scene()"
                    " hands over in a real window). To read the real ledger: set QT_QPA_PLATFORM=windows and run the same command again"
                    " (after every op the probe waits for a REAL upload, then prints a [VIEWPORT] line + the ledger op).\n");
    } else {
        std::printf("[INFO] gui window probe: real window (platform=%s) - uploads=%zu, first identity %s,"
                    " last identity %s (identities changed=%s). The ledger comes from Viewport::uploads(): every record is the"
                    " sha256 computed over that same batch of bytes AT THE MOMENT OF UPLOAD.\n",
                    qPrintable(QGuiApplication::platformName()), final_ledger.uploads,
                    final_ledger.first_identity.empty() ? "-" : final_ledger.first_identity.c_str(),
                    final_ledger.last_identity.empty() ? "-" : final_ledger.last_identity.c_str(),
                    (!final_ledger.first_identity.empty() &&
                     final_ledger.first_identity != final_ledger.last_identity)
                        ? "true"
                        : "false");
    }
    std::fflush(stdout);
    return 0;
}

//   控制端口：GUI 一启动就开一个（默认开，两个显式开关：--port <n> / --no-port，
//   外加便携数据目录里那个偏好开关）。开不开是**先于窗口**的一个决定：偏好开关认不出来时
//   什么都不做（连窗口都不建），因为「拒绝 = 什么都没做」。
int runWindow(int argc, char** argv, const mmdm::gui::ControlPortRequest& port_request)
{
    const mmdm::gui::ControlPortPlan plan = mmdm::gui::plan_control_port(port_request);
    if (plan.refused) {
        std::fprintf(stderr, "%s\n", plan.message.c_str());
        std::fflush(stderr);
        return plan.exit_code;
    }

    QApplication app(argc, argv);
    mmdm::gui::MainWindow window;
    window.show();

    mmdm::gui::ControlPort port;
    const mmdm::gui::ControlPortStart started = port.start(window, plan);
    if (started.refused) {
        std::fprintf(stderr, "%s\n", started.message.c_str());
        std::fflush(stderr);
        return started.exit_code;
    }
    //   报出点之二：stdout **一行**（端口号、绑定地址、三条限额、端口文件、为什么是这个开关）。
    std::fputs((started.report_line + "\n").c_str(), stdout);
    std::fflush(stdout);

    const int code = app.exec();
    port.stop();
    return code;
}

//   新形态 "mmdm_gui <entry> --key value"：参数先按**声明**收（没声明的一律点名拒绝），参数表是
//   解析期的事，于是拒绝 = 什么都没做（退出码问注册表那一份映射要）。截图尺寸的判定仍走
//   parse_screenshot_size —— 那是唯一一份尺寸校验，新旧两种拼写共用它。
bool screenshot_request_from(const mmdm::gui::EntryArgs& args, mmdm::gui::ScreenshotRequest* request,
                             std::string* message)
{
    request->path = QString::fromStdString(args.value("output"));
    const std::string size = args.value("size");
    if (size.empty()) return true;
    QString why;
    if (mmdm::gui::parse_screenshot_size(QString::fromStdString(size), &request->width, &request->height,
                                          &why)) {
        return true;
    }
    char buffer[256];
    std::snprintf(buffer, sizeof(buffer),
                  "[FAIL] entry 'screenshot': --size %s is not a size: write it as width x height, both "
                  "sides above zero and neither wider than %d (for example %dx%d); nothing was done",
                  size.c_str(), mmdm::gui::kMaxScreenshotSide, mmdm::gui::kDefaultScreenshotWidth,
                  mmdm::gui::kDefaultScreenshotHeight);
    *message = buffer;
    return false;
}

//   一个入口的**帮助**只有这一份渲染："--help <入口>" 与 "<入口> --help" 两个拼写都走它，
//   所以那两段文本逐字相同（判据就钉这一条）。入口自己声明的一段附加段落接在参数表后面 ——
//   哪一段由这一层按入口名说（就像下面那张分派表一样：入口的行为在这一层，不在渲染器里），
//   段落的内容由**唯一的那个来源**生成，所以它与解析期的点名拒绝不可能漂成两份。
std::string render_entry_help(const mmdm::gui::Entry& entry)
{
    std::string text = mmdm::gui::entry_help_text(entry);
    if (entry.name == "window_probe") {
        // op 语法是这一族的私有词汇（合成鼠标 / 按像素拾取 / 逐行大纲…），所以它**不**进面向用户的
        // 清单，只在这条**内部**入口自己的帮助里 —— 而这一段与拒绝文本读的是同一个函数
        // （mmdm::gui::window_op_grammar()），于是「登记了没有」只有一个答案。
        text += "\nop grammar (one --op per operation, run in the order given):\n  ";
        text += mmdm::gui::window_op_grammar();
        text += "\n";
    }
    return text;
}

//   一个入口的实现只有这一份：新形态与旧拼写（--version / --self-test / --smoke-test /
//   --screenshot）都走到下面这几行。第二套业务逻辑会长出来的位置就是这张分派表，所以它
//   是 switch 而不是第二份实现。
int run_gui_entry(const mmdm::gui::Entry& entry, const std::vector<std::string>& args, int argc, char** argv)
{
    const mmdm::gui::EntryArgs parsed = mmdm::gui::parse_entry_args(entry, args, 1);
    if (parsed.refused) {
        std::fprintf(stderr, "%s\n", parsed.message.c_str());
        std::fflush(stderr);
        return parsed.exit_code;
    }
    if (parsed.help) {
        std::fputs(render_entry_help(entry).c_str(), stdout);
        std::fflush(stdout);
        return mmdm::exit_code_judged(true);
    }
    if (entry.name == "version") return printVersion();
    if (entry.name == "self_test") return runSelfTest(argc, argv);
    if (entry.name == "smoke_test") return runSmokeTest(argc, argv);
    if (entry.name == "screenshot") {
        mmdm::gui::ScreenshotRequest request;
        std::string message;
        if (!screenshot_request_from(parsed, &request, &message)) {
            std::fprintf(stderr, "%s\n", message.c_str());
            std::fflush(stderr);
            return mmdm::exit_code_refused();
        }
        return runScreenshot(request, argc, argv);
    }
    //   视口的三个形态（数据路径 / 真窗口渲染 / 后端探针）：参数已经按声明收过，这里只把取值
    //   判定接上——没声明的名字在解析期就 rc=2 了，所以这一段做不出「拒绝」以外的别的东西。
    if (entry.name == "viewport_dump" || entry.name == "viewport_render" ||
        entry.name == "rhi_probe") {
        const mmdm::gui::ViewportArgs viewport = mmdm::gui::viewport_args_from_entry(entry, parsed);
        if (viewport.refused) {
            std::fprintf(stderr, "%s\n", viewport.message.c_str());
            std::fflush(stderr);
            return viewport.exit_code;
        }
        use_offscreen_unless_overridden();
        return mmdm::gui::run_viewport_mode(viewport, argc, argv);
    }
    //   脚本入口：与时间轴那三个入口共用**一份**「会话来源」解析（同一个函数），只是拿它去
    //   开一个会话、再把一段 Python 交给那**一个**执行器（控制台与它共用）。
    //   时间轴的三个形态（数据路径 / 真窗口 / 探针）是三个入口，参数表共用「会话来源」那份
    //   参数组。参数表与「未声明就点名拒绝」在上面已经过了一遍，这里只把文本变成会话请求。
    if (entry.name == "python") {
        mmdm::gui::TimelineArgs script;
        std::string message;
        if (!mmdm::gui::timeline_args_from_entry(entry.name, parsed, &script, &message)) {
            std::fprintf(stderr, "%s\n", message.c_str());
            std::fflush(stderr);
            return mmdm::exit_code_refused();
        }
        use_offscreen_unless_overridden();
        return mmdm::gui::run_timeline_mode(script, argc, argv);
    }
    if (entry.name == "timeline_dump" || entry.name == "timeline_window" ||
        entry.name == "timeline_probe") {
        mmdm::gui::TimelineArgs timeline;
        std::string message;
        if (!mmdm::gui::timeline_args_from_entry(entry.name, parsed, &timeline, &message)) {
            std::fprintf(stderr, "%s\n", message.c_str());
            std::fflush(stderr);
            return mmdm::exit_code_refused();
        }
        use_offscreen_unless_overridden();
        return mmdm::gui::run_timeline_mode(timeline, argc, argv);
    }
    if (entry.name == "window_probe") {
        WindowProbeRequest request;
        std::string message;
        if (!window_probe_request_from(parsed, &request, &message)) {
            std::fprintf(stderr, "%s\n", message.c_str());
            std::fflush(stderr);
            return mmdm::exit_code_refused();
        }
        return runWindowProbe(request, argc, argv);
    }
    //   手柄的三个形态 = 三个入口（数据路径 / 探针 / 真窗口）：入口名**就是**形态，参数表来自
    //   那份声明。取值判定与"探针与真窗口不接数据路径操作器"那条判决都在 gizmo_cli 里做。
    if (entry.name == "gizmo_dump" || entry.name == "gizmo_probe" || entry.name == "gizmo_window") {
        mmdm::gui::GizmoArgs gizmo;
        std::string message;
        if (!mmdm::gui::gizmo_request_from(entry, parsed, &gizmo, &message)) {
            std::fprintf(stderr, "%s\n", message.c_str());
            std::fflush(stderr);
            return mmdm::exit_code_refused();
        }
        return mmdm::gui::run_gizmo_mode(gizmo, argc, argv);
    }
    // 声明里有、这里没有实现的入口：当场点名，绝不静默跑成别的东西。
    std::fprintf(stderr,
                 "[FAIL] entry '%s' is declared, but this front end has no implementation for it "
                 "(rc=%d)\n",
                 entry.name.c_str(), mmdm::exit_code_no_entry());
    std::fflush(stderr);
    return mmdm::exit_code_no_entry();
}

} // namespace


int main(int argc, char** argv)
{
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
