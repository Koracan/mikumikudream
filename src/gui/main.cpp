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

#include "cli/embedded_python.h"
#include "gui/entries.h"
#include "gui/gizmo_cli.h"
#include "gui/i18n.h"
#include "gui/screenshot.h"
#include "gui/timeline_cli.h"
#include "gui/viewport.h"
#include "gui/viewport_cli.h"
#include "gui/shell.h"
#include "gui/timeline_panel.h"
#include "gui/usage_text.h"
#include "report/sha256.h"
#include "physics/physics_profile.h"

namespace {

//   没有定义 = 构建配方被绕过：宁可编译不过，也不在这里留第二份字面量。
#ifndef MMDM_VERSION
#error "src/gui 的构建必须定义 MMDM_VERSION（见 src/gui/CMakeLists.txt）"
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
//   这张表是 argv 解析器接受的那份名字集合，判据把它与解析器逐名双向核对。
static const char *const kFlagNames[] = {
"-h", "-v",
"--camera", "--camera-aspect", "--end", "--frame",
"--gizmo-dump", "--gizmo-op", "--gizmo-probe", "--gizmo-radius",
"--gizmo-shot", "--gizmo-shot-before", "--gizmo-window", "--help",
"--ik-graph", "--ik-graph-out", "--instances",
"--model", "--motion", "--no-frame-cache",
"--profile", "--project-load", "--project-save",
"--project-write-graph", "--project-write-motion", "--python",
"--rhi", "--rhi-probe", "--screenshot", "--screenshot-size",
"--self-test", "--smoke-test", "--start", "--substeps",
"--timeline-dump", "--timeline-play", "--timeline-probe",
"--timeline-scrub", "--timeline-shot", "--timeline-window",
"--version",
"--viewport-dump", "--viewport-print-vertices", "--viewport-render",
"--viewport-shot", "--viewport-size", "--window-op",
"--window-probe", "--window-shot",
};

static const char *const kFlagsWithValue[] = {
"--camera", "--camera-aspect", "--end", "--frame",
"--gizmo-dump", "--gizmo-op", "--gizmo-radius", "--gizmo-shot",
"--gizmo-shot-before", "--ik-graph", "--ik-graph-out", "--instances",
"--model", "--motion", "--profile", "--project-load",
"--project-save", "--project-write-graph", "--project-write-motion",
"--python", "--rhi", "--screenshot", "--screenshot-size",
"--start", "--substeps", "--timeline-dump", "--timeline-play",
"--timeline-scrub", "--timeline-shot", "--viewport-dump",
"--viewport-print-vertices", "--viewport-shot", "--viewport-size",
"--window-op", "--window-shot",
};

bool list_has(const char *const *table, std::size_t count, const std::string& name)
{
    for (std::size_t i = 0; i < count; ++i) {
        if (name == table[i]) return true;
    }
    return false;
}

bool is_known_flag(const std::string& arg)
{
    return list_has(kFlagNames, sizeof(kFlagNames) / sizeof(kFlagNames[0]), arg);
}

bool takes_value(const std::string& arg)
{
    return list_has(kFlagsWithValue, sizeof(kFlagsWithValue) / sizeof(kFlagsWithValue[0]), arg);
}

//   --help 是两段式：第一段列入口，第二段给某个入口的参数表。它至多带**一个**入口名；
//   其余的名字一律按 rc=2 点名拒绝 —— 静默吞掉一个拼错的名字，会让人以为已经拿到了自己要的那一段。
//   （后面跟着别的 flag 不算多余：那是这条命令行本来就要跑的东西，--help 只是照打一份用法。）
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

    bool value_position = false;
    for (std::size_t i = asked_at + 1; i < args.size(); ++i) {
        const std::string& arg = args[i];
        if (arg == "--") break;
        if (value_position) {
            value_position = false;
            continue;
        }
        if (!arg.empty() && arg[0] == '-') {
            if (!is_known_flag(arg)) return refuse_help_argument(request, arg);
            value_position = takes_value(arg);
            continue;
        }
        // 入口名：可见的与内部的都收 —— "--help <入口>" 对一个内部入口照样给完整参数表
        //（内部入口唯一的语义是不进清单，不是拿不到帮助）。至多一个：第二个就是多余的名字。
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
        std::fprintf(stderr, "[FAIL] 编译期 Qt %s 与运行期 Qt %s 不一致：头与 DLL 不是同一份安装\n",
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
        std::fprintf(stderr, "[FAIL] gui smoke: 见上面逐条点名（rc=1）\n");
        std::fflush(stderr);
        return 1;
    }
    std::printf("[OK] gui smoke: Qt build %s / runtime %s, platform=%s, window=%dx%d, "
                "key widgets=%d/%d（尺寸+可见性检查 %d 个）, menus=%s, top-level widgets=%d\n",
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
        std::fprintf(stderr, "[FAIL] gui --python: 外壳冒烟先红了，脚本没有运行（rc=1）\n");
        std::fflush(stderr);
        return 1;
    }
    std::printf("[INFO] gui shell 无头建起（%d 个关键控件按 objectName 全在）；下面跑脚本：%s\n",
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

struct ScreenshotArgs {
    bool requested = false;   // 命令行里真的要一张截图（有 --screenshot <path>）
    bool help = false;        // 出现了 --help / -h（它优先：它问的就是"有哪些模式"）
    bool error = false;       // 解析失败（message + exit_code 说明是哪一种）
    int exit_code = 1;
    QString message;
    mmdm::gui::ScreenshotRequest request;
};

ScreenshotArgs parse_screenshot_args(int argc, char** argv)
{
    ScreenshotArgs args;
    bool started = false;
    bool has_path = false;
    bool has_size = false;
    for (int i = 1; i < argc; ++i) {
        const QByteArray arg(argv[i]);
        if (!started) {
            if (arg != "--screenshot" && arg != "--screenshot-size") {
                return args;   // 第一个模式参数不是截图 => 交给主循环（它认得其余的每一种形态）
            }
            started = true;
        }
        if (arg == "--screenshot") {
            if (has_path) {
                args.error = true;
                args.message = QString::fromUtf8("[FAIL] --screenshot 给了两次（只认一个输出路径）");
                return args;
            }
            if (i + 1 >= argc) {
                args.error = true;
                args.message = QString::fromUtf8(
                    "[FAIL] --screenshot 需要一个 PNG 路径（--screenshot <path.png>）");
                return args;
            }
            has_path = true;
            args.request.path = QString::fromLocal8Bit(argv[++i]);
            continue;
        }
        if (arg == "--screenshot-size") {
            if (has_size) {
                args.error = true;
                args.message = QString::fromUtf8("[FAIL] --screenshot-size 给了两次（只认一个 WxH）");
                return args;
            }
            if (i + 1 >= argc) {
                args.error = true;
                args.message = QString::fromUtf8(
                    "[FAIL] --screenshot-size 需要一个 WxH（例如 1280x800）");
                return args;
            }
            QString why;
            if (!mmdm::gui::parse_screenshot_size(QString::fromLocal8Bit(argv[++i]),
                                                  &args.request.width, &args.request.height, &why)) {
                args.error = true;
                args.message = why;
                return args;
            }
            has_size = true;
            continue;
        }
        if (arg == "--help" || arg == "-h") {
            args.help = true;
            continue;
        }
        if (arg == "--version" || arg == "-v" || arg == "--self-test" || arg == "--smoke-test"
            || arg == "--python") {
            args.error = true;
            args.message = QString::fromUtf8(
                "[FAIL] --screenshot 不能与 %1 同时用（截图模式只认 --screenshot / --screenshot-size；"
                "各模式见 --help）").arg(QString::fromLocal8Bit(arg));
            return args;
        }
        args.error = true;
        args.exit_code = 2;   // 与主循环里那条"未知参数"同码
        args.message = QString::fromUtf8("[FAIL] 未知参数：%1").arg(QString::fromLocal8Bit(arg));
        return args;
    }
    if (has_size && !has_path) {
        args.error = true;
        args.message = QString::fromUtf8(
            "[FAIL] --screenshot-size 只在 --screenshot 下有意义：没给 --screenshot <path.png>，它无处可用");
        return args;
    }
    args.requested = has_path;
    return args;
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
        std::fprintf(stderr, "[FAIL] gui --screenshot: 外壳冒烟先红了，截图没有意义（rc=1）\n");
        std::fflush(stderr);
        return 1;
    }

    const mmdm::gui::ScreenshotOutcome shot = mmdm::gui::capture_screenshot(window, request);
    if (!shot.ok) {
        std::fprintf(stderr, "%s\n", qPrintable(shot.failure));
        std::fprintf(stderr, "[FAIL] gui --screenshot: 没有产物落下（rc=1；失败种类见上一行）\n");
        std::fflush(stderr);
        return 1;
    }

    std::printf("[OK] gui smoke: Qt build %s / runtime %s, platform=%s, window=%dx%d, "
                "key widgets=%d/%d（尺寸+可见性检查 %d 个）, menus=%s, top-level widgets=%d\n",
                QT_VERSION_STR, qVersion(), qPrintable(QGuiApplication::platformName()),
                window.width(), window.height(),
                static_cast<int>(mmdm::gui::key_widgets().size()),
                static_cast<int>(mmdm::gui::key_widgets().size()),
                count_size_checked(), qPrintable(mmdm::gui::menu_titles(window)),
                static_cast<int>(QApplication::topLevelWidgets().size()));
    std::printf("%s\n", qPrintable(shot.line));
    std::printf("[INFO] 这不是验收（验收 = --smoke-test）：这张 PNG 只用来「看起来对」地核对；"
                "布局落定抽了 %d 轮事件。换机器时像素本来就不一样 —— 不比对、也没有基线。\n",
                rounds);
    std::fflush(stdout);
    return 0;
}

// ★ 为什么是"要上传的那批字节"而不是 viewport->uploads()：offscreen 平台插件拿不到 RHI
//   而"要上传的那批字节"是**同一条装配实现**（gui/viewport_scene.h 的
struct WindowArgs {
    bool requested = false;      // 命令行里真的出现了它的模式开关之一
    bool help = false;           // --help 优先
    bool error = false;          // 解析失败（message + exit_code）
    int exit_code = 2;
    std::string message;
    std::vector<mmdm::gui::WindowOp> ops;
    bool profile_given = false;
    std::string profile;
    bool shot_requested = false;
    std::string shot_path;
};

WindowArgs parse_window_args(int argc, char** argv)
{
    WindowArgs args;
    bool started = false;
    for (int i = 1; i < argc; ++i) {
        const std::string arg(argv[i]);
        if (arg == "--window-probe" || arg == "--window-op" || arg == "--window-shot") {
            started = true;
            break;
        }
    }
    if (!started) return args;
    args.requested = true;

    bool has_probe = false;
    bool has_shot = false;
    for (int i = 1; i < argc; ++i) {
        const std::string arg(argv[i]);
        const auto value = [&](const char* what, std::string* out) -> bool {
            if (i + 1 >= argc) {
                args.error = true;
                args.exit_code = 2;
                args.message = std::string("[FAIL] ") + what + " 需要一个值（" + arg + " 后面什么都没有）";
                return false;
            }
            *out = argv[++i];
            return true;
        };
        std::string text;
        if (arg == "--window-probe") {
            if (has_probe) {
                args.error = true;
                args.exit_code = 1;
                args.message = "[FAIL] --window-probe 给了两次（它是一次运行，不是开关）";
                return args;
            }
            has_probe = true;
            continue;
        }
        if (arg == "--window-op") {
            if (!value("--window-op", &text)) return args;
            mmdm::gui::WindowOp op;
            std::string why;
            if (!mmdm::gui::parse_window_op(text, &op, &why)) {
                args.error = true;
                args.exit_code = 2;
                args.message = "[FAIL] --window-op：" + why;
                return args;
            }
            args.ops.push_back(op);
            continue;
        }
        if (arg == "--profile") {
            if (args.profile_given) {
                args.error = true;
                args.exit_code = 1;
                args.message = "[FAIL] --profile 给了两次（会话只有一个 profile 选择）";
                return args;
            }
            if (!value("--profile", &text)) return args;
            if (text.empty()) {
                args.error = true;
                args.exit_code = 2;
                args.message = "[FAIL] --profile 需要一个值：一个 profile 名（如 stable）或一个 .json 路径"
                               "（none = 纯 FK/IK）";
                return args;
            }
            args.profile_given = true;
            args.profile = text;
            // CLI 的默认同一个兜底），别的名字一律点名拒绝（打错字不许静默降级成"跑成功了"）。
            if (text != "none") {
                const mmdm::PhysicsProfileLoad loaded = mmdm::resolve_physics_profile(text);
                if (!loaded.ok()) {
                    std::string joined;
                    for (const std::string& line : loaded.errors) {
                        if (!joined.empty()) joined += " | ";
                        joined += line;
                    }
                    args.error = true;
                    args.exit_code = 2;
                    args.message = "[FAIL] --profile " + text + "：这份 profile 装不进来：" + joined +
                                   "（一个会话都没建起来；把路径改对，或者给一个具名 profile）";
                    return args;
                }
                if (!loaded.profile.is_named_file() && !mmdm::is_documented_builtin_profile_name(text)) {
                    args.error = true;
                    args.exit_code = 2;
                    args.message = "[FAIL] --profile " + text + "：找不到这个名字的 profile 文件（找过："
                                   "$MMDM_PROFILES_DIR/<name>.json 与 <mmdm_gui.exe>/../profiles/<name>.json）"
                                   "—— 打错的名字**不许**静默退回内置默认（那会让「没找到」看起来像「跑成功了」）。"
                                   "文档化的名字只有 stable / builtin / builtin-mmd（那一个允许用内置等价物 + "
                                   "一条 [WARN]），或者给一个存在的 .json 路径；要纯 FK/IK 就给 none。";
                    return args;
                }
            }
            continue;
        }
        if (arg == "--window-shot") {
            if (has_shot) {
                args.error = true;
                args.exit_code = 1;
                args.message = "[FAIL] --window-shot 给了两次（只认一个输出路径）";
                return args;
            }
            if (!value("--window-shot", &text)) return args;
            if (text.empty()) {
                args.error = true;
                args.exit_code = 1;
                args.message = "[FAIL] --window-shot 需要一个 PNG 路径（--window-shot <path.png>）";
                return args;
            }
            has_shot = true;
            args.shot_requested = true;
            args.shot_path = text;
            continue;
        }
        if (arg == "--help" || arg == "-h") {
            args.help = true;
            continue;
        }
        if (arg == "--version" || arg == "-v" || arg == "--self-test" || arg == "--smoke-test" ||
            arg == "--screenshot" || arg == "--screenshot-size" || arg == "--python" ||
            arg == "--timeline-dump" || arg == "--timeline-scrub" || arg == "--timeline-play" ||
            arg == "--timeline-window" || arg == "--timeline-probe" || arg == "--no-frame-cache" ||
            arg == "--gizmo-dump" || arg == "--gizmo-probe" || arg == "--gizmo-window" ||
            arg == "--viewport-dump" || arg == "--viewport-render" || arg == "--rhi-probe" ||
            arg == "--rhi") {
            args.error = true;
            args.exit_code = 1;
            args.message = "[FAIL] " + arg +
                           " 不能与 --window-probe 同时用（本模式只认 --window-probe / --window-op；"
                           "各模式见 --help）";
            return args;
        }
        args.error = true;
        args.exit_code = 2;
        args.message = "[FAIL] 未知参数：" + arg;
        return args;
    }
    if (args.help) return args;
    if (!has_probe) {
        args.error = true;
        args.exit_code = 1;
        args.message = "[FAIL] --window-op / --window-shot 只在 --window-probe 下有意义："
                       "一次运行要跑哪一串 op、要不要一张给眼睛看的图，得说清楚";
        return args;
    }
    if (args.ops.empty()) {
        args.error = true;
        args.exit_code = 2;
        args.message = "[FAIL] 一个 --window-op 都没给：要说清楚触发哪些菜单项、打开什么文件、"
                       "擦到哪一帧（语法：" + mmdm::gui::window_op_grammar() + "）";
        return args;
    }
    return args;
}

namespace {

//   ② trigger 的那一条结论必须属于**被触发的那个动作**（没接上时 last_outcome() 还是上一条）；
//   ④ 有要上传的那批字节时，控件里那一份必须与结论里那一份**逐字相同**（"控件与探针读同一份"）。
struct OpCheck {
    bool ok = false;
    std::string failure;
};

OpCheck check_window_op(const mmdm::gui::MainWindow& window, const mmdm::gui::WindowOp& op,
                        std::size_t log_before, std::size_t log_after)
{
    OpCheck check;
    const long long delta = static_cast<long long>(log_after) - static_cast<long long>(log_before);
    const mmdm::gui::AppOutcome& outcome = window.last_outcome();
    if (delta != 1) {
        check.failure = "op '" + op.text + "' 让命令日志长了 " + std::to_string(delta) +
                        " 行（期望**恰好 1 行**）：这一项**没有接到会话上**"
                        "（connect 被摘掉了？接到一个空 lambda 了？命令里忘了记账？）。"
                        "这一条就是票 01 的头号判据 —— 反证 A（注掉一处 connect）与反证 B"
                        "（把它接到空 lambda）都靠它红。";
        return check;
    }
    if (op.kind == mmdm::gui::WindowOpKind::Trigger) {
        const mmdm::gui::AppAction* spec = mmdm::gui::find_app_action(op.name);
        if (spec == nullptr) {
            check.failure = "动作 '" + op.name + "' 不在动作清单（app_actions()）里";
            return check;
        }
        if (outcome.action != op.name) {
            check.failure = "触发 '" + op.name + "' 之后的结论属于 '" + outcome.action +
                            "' —— 那个 QAction 没接上（或者 objectName 与动作清单漂了）";
            return check;
        }
        if (spec->ticket != 0) {
            const std::string expected = mmdm::gui::not_implemented_text(*spec);
            if (outcome.ok || outcome.message.find(expected) == std::string::npos) {
                check.failure = "动作 '" + op.name + "' 在清单里是**没实现**的那一类（票 " +
                                std::to_string(spec->ticket) + "），所以它必须给出 ok=false 且点名「" +
                                expected + "」；实际 ok=" + (outcome.ok ? "1" : "0") + " message='" +
                                outcome.message + "'";
                return check;
            }
        }
    }
    if (outcome.upload_ok && window.viewport() != nullptr) {
        const std::string held = window.viewport()->scene().fingerprint;
        const std::string produced = outcome.upload_scene.fingerprint;
        if (held != produced) {
            check.failure = "控件里那份要上传的字节（" + held + "）与结论里那份（" + produced +
                            "）不是同一批 —— 控件与探针读的必须是**同一份**结论";
            return check;
        }
    }
    if (!outcome.help_payload.empty()) {
        const mmdm::gui::MainWindow::HelpDisplayReport report = window.help_display_report();
        if (!report.attempted || report.display.empty() || report.reason.empty()) {
            check.failure = "Help 的载荷没有走到「显示决策」那一步（display='" + report.display +
                            "' reason='" + report.reason + "'）—— 票 11 的纯函数没被调用？";
            return check;
        }
        if (report.headless && (report.display != "log-only" || report.shown != 0 || report.panel_visible)) {
            check.failure = "无头（offscreen）下 Help 的显示结论必须是 log-only 且**一个面板都不亮**，"
                            "实际 display='" + report.display + "' shown=" + std::to_string(report.shown) +
                            " panel_visible=" + (report.panel_visible ? "1" : "0") +
                            " —— 票 02 的规矩：无头下模态 exec() 会永远等下去";
            return check;
        }
        if (outcome.help_kind == "usage" && outcome.help_payload != mmdm::gui::usage_text()) {
            check.failure = "Help → 用法 的载荷**不是** usage_text()（mmdm_gui --help 打的就是那一份）—— "
                            "窗口这一侧手抄了第二份用法文本？载荷 " +
                            std::to_string(outcome.help_payload.size()) + " 字节 vs usage_text() " +
                            std::to_string(mmdm::gui::usage_text().size()) + " 字节";
            return check;
        }
        const std::string panel_text = window.help_panel_text().toStdString();
        if (panel_text != outcome.help_payload) {
            check.failure = "帮助面板里的活控件文本与结论里的载荷不是同一份（面板 " +
                            std::to_string(panel_text.size()) + " 字节 vs 载荷 " +
                            std::to_string(outcome.help_payload.size()) +
                            " 字节）—— 控件与探针读的必须是**同一份**结论";
            return check;
        }
        QStatusBar* bar = window.findChild<QStatusBar*>(QString::fromUtf8("mmdm_statusbar"));
        const std::string held = bar != nullptr ? bar->currentMessage().toStdString() : std::string();
        const std::string folded = mmdm::gui::one_line(outcome.help_payload);
        const bool has = !folded.empty() && held.size() >= folded.size() &&
                         held.compare(held.size() - folded.size(), folded.size(), folded) == 0;
        if (!has) {
            check.failure = "状态栏那一行里**读不到** Help 的载荷（票 11 的病根：结论只进了日志与探针）—— "
                            "状态栏此刻写着 " + std::to_string(held.size()) + " 字节，载荷折成一行是 " +
                            std::to_string(folded.size()) + " 字节";
            return check;
        }
    }
    check.ok = true;
    return check;
}

std::string viewport_fingerprint(const mmdm::gui::MainWindow& window)
{
    if (window.viewport() == nullptr) return std::string();
    return window.viewport()->scene().fingerprint;
}

std::string number_text(double value);

bool probe_is_headless()
{
    return QGuiApplication::platformName() == QString::fromUtf8("offscreen");
}

void print_viewport_evidence(mmdm::gui::MainWindow& window, std::size_t index,
                             const mmdm::gui::AppOutcome& outcome, bool headless, bool flushed)
{
    mmdm::gui::Viewport* viewport = window.viewport();
    const mmdm::gui::MainWindow::ViewportLedger ledger = window.viewport_ledger();
    const int width = viewport != nullptr ? viewport->width() : 0;
    const int height = viewport != nullptr ? viewport->height() : 0;
    const int scene_frame = viewport != nullptr ? viewport->scene().frame : -1;
    const std::string scene_upload =
        viewport != nullptr && !viewport->scene().fingerprint.empty() ? viewport->scene().fingerprint
                                                                     : std::string();
    const std::string aspect = outcome.upload_scene.aspect > 0.0f ? number_text(outcome.upload_scene.aspect)
                                                                  : std::string();
    const std::string camera = outcome.upload_scene.camera_matrix_sha256;
    std::printf("[VIEWPORT] window op %d viewport=%dx%d session_frame=%d scene_frame=%d scene_upload=%s "
                "conclusion_frame=%d conclusion_upload=%s aspect=%s camera=%s uploads=%zu "
                "upload_fingerprint=%s upload_frame=%d upload_vertex_bytes=%zu dirty=%d ledger=%s flushed=%d\n",
                static_cast<int>(index), width, height, window.session().state().frame, scene_frame,
                scene_upload.empty() ? "-" : scene_upload.c_str(), outcome.upload_frame,
                outcome.upload_fingerprint.empty() ? "-" : outcome.upload_fingerprint.c_str(),
                aspect.empty() ? "-" : aspect.c_str(), camera.empty() ? "-" : camera.c_str(),
                ledger.uploads, ledger.last_fingerprint.empty() ? "-" : ledger.last_fingerprint.c_str(),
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
                          const mmdm::gui::AppOutcome& outcome)
{
    mmdm::gui::AppSession& session = window.session();
    mmdm::gui::GizmoSession& gizmo = session.gizmo();
    const std::string gizmo_digest =
        gizmo.has_session() ? gizmo.timeline().edit_digest() : std::string();
    const int frame = session.state().frame >= 0 ? session.state().frame : 0;
    std::string gizmo_upload;
    if (gizmo.has_session() && session.state().has_model) {
        const mmdm::gui::GizmoUploadEvidence evidence =
            gizmo.upload_evidence(frame, gizmo.viewport_width(), gizmo.viewport_height());
        if (evidence.ok) gizmo_upload = evidence.fingerprint;
    }
    const bool digest_same = !gizmo_digest.empty() && gizmo_digest == outcome.edit_digest;
    const bool upload_same =
        !gizmo_upload.empty() && !outcome.upload_fingerprint.empty() &&
        gizmo_upload == outcome.upload_fingerprint;
    std::printf("[GIZMO] window op %zu gizmo_digest=%s conclusion_digest=%s digest_same=%d "
                "gizmo_upload=%s conclusion_upload=%s upload_same=%d edit_attempted=%d edit_wrote=%d "
                "edit_bypassed=%d edit_operator=%s edit_translation=%d edit_rotation=%d\n",
                index, gizmo_digest.empty() ? "-" : gizmo_digest.c_str(),
                outcome.edit_digest.empty() ? "-" : outcome.edit_digest.c_str(), digest_same ? 1 : 0,
                gizmo_upload.empty() ? "-" : gizmo_upload.c_str(),
                outcome.upload_fingerprint.empty() ? "-" : outcome.upload_fingerprint.c_str(),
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
                outcome.edit_digest.empty() ? "-" : outcome.edit_digest.c_str());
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

void print_help_evidence(const mmdm::gui::MainWindow& window, std::size_t index,
                         const mmdm::gui::AppOutcome& outcome)
{
    if (outcome.help_payload.empty()) return;
    const mmdm::gui::MainWindow::HelpDisplayReport report = window.help_display_report();
    const std::string payload = outcome.help_payload;
    mmdm::Sha256 payload_hash;
    payload_hash.update(payload.data(), payload.size());
    const std::string payload_sha256 = payload_hash.hex_digest();
    const QString panel = window.help_panel_text();
    const std::string panel_text = panel.toStdString();
    mmdm::Sha256 panel_hash;
    panel_hash.update(panel_text.data(), panel_text.size());
    const std::string panel_text_sha256 = panel_hash.hex_digest();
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
    if (n > 64) seq_text = seq_text + ",…(" + std::to_string(n) + "条)";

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

int runWindowProbe(const WindowArgs& args, int argc, char** argv)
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
            std::fprintf(stderr, "[FAIL] --window-probe：真窗口那条路的后端请求认不出来（rc=2）\n");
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
        std::fprintf(stderr, "[FAIL] gui window probe: 外壳冒烟先红了，接线探针没有意义（rc=1）\n");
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

    std::printf("[INFO] gui window probe: 会话 profile 选择='%s'（--profile 给过=%d；不给 = 默认 '%s' —— "
                "窗口默认真的推进物理。「物理预览」那一项（View 菜单）可以在会话里切；状态见每条 op 的 "
                "[PHYSICS] 行与 state= 的 profile= / physics= 两格）\n",
                window.session().profile_choice().c_str(), args.profile_given ? 1 : 0,
                mmdm::gui::kAppSessionProfileDefault);

    std::printf("%s\n", qPrintable(mmdm::gui::i18n_report(window, QString::fromUtf8("window i18n"))));
    std::fflush(stdout);

    const int clicks = language_clicks();
    for (int i = 0; i < clicks; ++i) {
        QToolButton* cell = window.findChild<QToolButton*>(QString::fromUtf8("mmdm_statusbar_language"));
        if (cell == nullptr) {
            std::fprintf(stderr, "[FAIL] $MMDM_UI_LANG_CLICKS=%d：状态栏上找不到那个语言按钮"
                         "（mmdm_statusbar_language 不在树上，rc=2）\n", clicks);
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
                    : std::string("[FAIL] gui window probe: initialize() 到超时都没被调用 —— 平台 ") +
                          QGuiApplication::platformName().toStdString() +
                          " 的顶层窗口根本没有 RHI。请求后端见 $MMDM_RHI_BACKEND（默认 d3d11）。 " +
                          mmdm::gui::rhi_environment_report();
            std::fprintf(stderr, "%s", failure.c_str());
            if (!failure.empty() && failure.back() != '\n') std::fprintf(stderr, "\n");
            std::fprintf(stderr,
                         "[FAIL] gui window probe: 真窗口那条路的后端断言没过 ⇒ 视口**一个像素都没画**、"
                         "也没有任何上传（rc=1）：这就是「要真上传账本」那条路的前提（票 04）\n");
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
    std::printf("%s\n", qPrintable(mmdm::gui::i18n_tip_report(window, QString::fromUtf8("window i18n"))));
    bool failed = false;
    if (!actions.ok) {
        std::fprintf(stderr, "[FAIL] gui window probe: %zu 个菜单动作没通过（见上面逐条点名；rc=1）\n",
                     actions.missing);
        failed = true;
    }

    ProgressInstrument instrument;
    instrument.timer.setInterval(1);
    QObject::connect(&instrument.timer, &QTimer::timeout, [&instrument]() { ++instrument.ticks; });
    window.set_export_progress_observer([&instrument, &window](const mmdm::gui::AppExportProgress& event) {
        instrument.observe(event, window);
    });

    std::printf("[INFO] gui window probe: 下面是每一条 --window-op 的**原始结论**"
                "（探针只报事实；期望值由外面的测试判 —— 只有「每条 trigger 恰好一行」与"
                "「没实现的项必须点名列票号」这两条是探针自己的判据）\n");
    for (std::size_t i = 0; i < args.ops.size(); ++i) {
        const mmdm::gui::WindowOp& op = args.ops[i];
        const std::size_t before = window.session().command_log().size();
        instrument.reset();
        instrument.arm();
        const mmdm::gui::Viewport::ViewNavigationEvents nav_before =
            window.viewport() != nullptr ? window.viewport()->view_navigation_events()
                                         : mmdm::gui::Viewport::ViewNavigationEvents{};
        const mmdm::gui::AppOutcome& outcome = window.run_window_op(op);
        instrument.disarm();   // 仪器只覆盖"这一条 op 本身"（后面的抽事件/刷新不算法）
        const long long op_ms = instrument.op_ms();
        const std::size_t after = window.session().command_log().size();
        for (const std::string& note : outcome.notes) std::printf("%s\n", note.c_str());
        std::printf("[STEP] window op %d %s ok=%d status=%s action=%s command=%s log_delta=%lld "
                    "log_lines=%zu upload=%s viewport=%s upload_vertices=%zu upload_indices=%zu "
                    "upload_frame=%d state=%s upload_error=%s message=%s\n",
                    static_cast<int>(i), op.text.c_str(), outcome.ok ? 1 : 0, outcome.status.c_str(),
                    outcome.action.c_str(), outcome.command.c_str(),
                    static_cast<long long>(after) - static_cast<long long>(before), after,
                    outcome.upload_fingerprint.empty() ? "-" : outcome.upload_fingerprint.c_str(),
                    viewport_fingerprint(window).empty() ? "-" : viewport_fingerprint(window).c_str(),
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
        print_help_evidence(window, i, outcome);
        print_physics_evidence(window, i);
        print_panel_evidence(window, i, outcome);
        print_outline_evidence(window, i, outcome);
        print_gizmo_evidence(window, i, outcome);
        bool flushed = false;
        if (!headless && window.viewport() != nullptr && window.viewport()->scene_dirty()) {
            flushed = window.flush_viewport_uploads(kWindowProbeWaitMillis);
        }
        print_viewport_evidence(window, i, outcome, headless, flushed);
        print_timeline_evidence(window, i);
        print_timeline_live_evidence(window, i);
        print_pixels_evidence(window, i, outcome);
        print_navigation_evidence(window, i, outcome, nav_before);
        print_bone_pixel_evidence(window, i, outcome);
        if (window.viewport() != nullptr &&
            window.viewport()->view_navigation_events().delivery_failures >
                nav_before.delivery_failures) {
            std::fprintf(stderr, "[FAIL] window op %d %s：%s\n", static_cast<int>(i), op.text.c_str(),
                         window.viewport()->view_navigation_events().last_failure.c_str());
            failed = true;
        }
        if (!headless && !flushed && window.viewport() != nullptr &&
            window.viewport()->scene_dirty()) {
            std::fprintf(stderr,
                         "[FAIL] window op %d %s：控件**没有**把新的一批字节传上去（scene 一直是脏的，"
                         "uploads 停在 %zu）—— 「画面跟着动」在真上传这一层断了（rc=1）\n",
                         static_cast<int>(i), op.text.c_str(), window.viewport_ledger().uploads);
            failed = true;
        }
        const OpCheck check = check_window_op(window, op, before, after);
        if (!check.ok) {
            std::fprintf(stderr, "[FAIL] window op %d %s：%s\n", static_cast<int>(i), op.text.c_str(),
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
                std::fprintf(stderr, "[FAIL] window op %d %s：命令点名拒绝了（rc=1）：%s\n",
                             static_cast<int>(i), op.text.c_str(), outcome.message.c_str());
                failed = true;
            }
        }
    }

    // 跑完 op 之后再报一次界面文本：面板里那几句是**有会话时**才刷新的，起步那一次读到的是空会话。
    std::printf("%s\n", qPrintable(mmdm::gui::i18n_report(window, QString::fromUtf8("window i18n after-ops"))));
    std::printf("%s\n", qPrintable(mmdm::gui::i18n_tip_report(window, QString::fromUtf8("window i18n after-ops"))));
    std::fflush(stdout);

    const std::string final_upload = viewport_fingerprint(window);
    std::printf("[STATE] window app-session %s upload=%s\n", window.session().state_text().c_str(),
                final_upload.empty() ? "-" : final_upload.c_str());
    std::fflush(stdout);

    if (args.shot_requested) {
        const int shot_vw = window.session().viewport_width();
        const int shot_vh = window.session().viewport_height();
        std::string refusal;
        if (headless) {
            refusal = "--window-shot 要**真窗口**：现在是**无头**（platform=" +
                      QGuiApplication::platformName().toStdString() +
                      "）—— offscreen 平台插件没有 RhiBasedRendering 能力 ⇒ 视口一个像素都没画，"
                      "截出来的是一张空壳。要图：set QT_QPA_PLATFORM=windows 再跑同一条 --window-probe。";
        } else if (shot_vw <= 0 || shot_vh <= 0) {
            refusal = "--window-shot：视口的**真控件像素**是 " + std::to_string(shot_vw) + "x" +
                      std::to_string(shot_vh) + "（尺寸为零）—— 控件还没布局出来 ⇒ 这张图没有意义。"
                      "（票 07：装配与拾取用的是同一对；0x0 一律点名拒绝，不拿常数顶上。）";
        } else if (!window.session().has_session()) {
            refusal = "--window-shot：**还没有会话**（先 File → 新建工程 / 导入 PMX · VMD，"
                      "或者 --window-op open-model:<pmx> --window-op open-motion:<vmd>）—— "
                      "票 04 §7 登记的缺口正是“没有一张图是**装着模型**的真窗口”。";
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
            std::printf("[SHOT] --window-shot %s：下面那一行是**产物本身**（★不是判据★：不比对像素、"
                        "不存基线、不进 tools\\\\test.bat 的判定 —— 它只用来“看起来对”地核对）\n",
                        args.shot_path.c_str());
            const mmdm::gui::ScreenshotOutcome shot = mmdm::gui::capture_screenshot(window, request);
            if (!shot.ok) {
                std::fprintf(stderr, "%s\n", qPrintable(shot.failure));
                std::fprintf(stderr, "[FAIL] --window-shot：没有产物落下（rc=1；失败种类见上一行）\n");
                std::fflush(stderr);
                failed = true;
            } else {
                std::printf("%s\n", qPrintable(shot.line));
                std::printf("[INFO] --window-shot 不是判据（验收 = --smoke-test + --window-probe）："
                            "这张 PNG 只用来“看起来对”地核对；换机器时像素本来就不一样 —— "
                            "不比对、也没有基线。\n");
            }
            std::fflush(stdout);
        }
    }
    if (failed) {
        std::fprintf(stderr, "[FAIL] gui window probe: 上面逐条点名的那一条没过（rc=1）\n");
        std::fflush(stderr);
        return 1;
    }
    const mmdm::gui::MainWindow::ViewportLedger final_ledger = window.viewport_ledger();
    std::printf("[OK] gui window probe: actions=%zu ops=%zu log_lines=%zu viewport=%dx%d uploads=%zu "
                "ledger=%s（每条 trigger 恰好一行；会话状态、要上传的那批字节的 sha256 与真上传账本见上）\n",
                mmdm::gui::app_actions().size(), args.ops.size(), window.session().command_log().size(),
                window.viewport() != nullptr ? window.viewport()->width() : 0,
                window.viewport() != nullptr ? window.viewport()->height() : 0, final_ledger.uploads,
                headless ? "unavailable(offscreen)" : "real");
    if (headless) {
        std::printf("[INFO] gui window probe: 无头（offscreen）拿不到 RHI ⇒ 上传账本**空**（ledger="
                    "unavailable）；这里判的是**要上传的那批字节**的 sha256（与真窗口里 set_scene() 交出去的"
                    "是同一份装配实现）。要读真账本：set QT_QPA_PLATFORM=windows 再跑同一条命令"
                    "（每一条 op 之后探针会等一次**真的**上传，然后打 [VIEWPORT] 行 + ledger 那条 op）。\n");
    } else {
        std::printf("[INFO] gui window probe: 真窗口（platform=%s）—— uploads=%zu，第一次指纹 %s，"
                    "最后一次指纹 %s（指纹变过=%s）。账本来自 Viewport::uploads()：每一条记录都是"
                    "**上传那一刻**按同一批字节算的 sha256。\n",
                    qPrintable(QGuiApplication::platformName()), final_ledger.uploads,
                    final_ledger.first_fingerprint.empty() ? "-" : final_ledger.first_fingerprint.c_str(),
                    final_ledger.last_fingerprint.empty() ? "-" : final_ledger.last_fingerprint.c_str(),
                    (!final_ledger.first_fingerprint.empty() &&
                     final_ledger.first_fingerprint != final_ledger.last_fingerprint)
                        ? "true"
                        : "false");
    }
    std::fflush(stdout);
    return 0;
}

int runWindow(int argc, char** argv)
{
    QApplication app(argc, argv);
    mmdm::gui::MainWindow window;
    window.show();
    return app.exec();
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
        std::fputs(mmdm::gui::entry_help_text(entry).c_str(), stdout);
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
    //   手柄三入口：入口名**就是**形态（数据路径 / 探针 / 真窗口），参数表来自上面那份声明，
    //   值层面的校验与"探针与真窗口不接数据路径操作器"那条判决都在 gizmo_cli 里做。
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

    const HelpRequest help = parse_help_request(args);
    if (!help.message.empty()) {
        std::fprintf(stderr, "%s\n", help.message.c_str());
        std::fflush(stderr);
        return help.exit_code;
    }
    if (help.asked) {
        if (help.for_entry) {
            std::fputs(mmdm::gui::entry_help_text(*mmdm::gui::find_entry(help.entry)).c_str(), stdout);
        } else {
            printUsage();
        }
        std::fflush(stdout);
        return mmdm::exit_code_judged(true);
    }

    const ScreenshotArgs shot = parse_screenshot_args(argc, argv);
    if (shot.error) {
        std::fprintf(stderr, "%s\n", qPrintable(shot.message));
        printUsage();
        return shot.exit_code;
    }
    if (shot.help) {          // --help 优先：它问的就是"有哪些模式"
        printUsage();
        return 0;
    }
    if (shot.requested) {
        return runScreenshot(shot.request, argc, argv);
    }

    const mmdm::gui::ViewportArgs viewport = mmdm::gui::parse_viewport_args(argc, argv);
    if (viewport.requested) {
        if (viewport.error) {
            std::fprintf(stderr, "%s\n", viewport.message.c_str());
            printUsage();
            return viewport.exit_code;
        }
        if (viewport.help) {
            printUsage();
            return 0;
        }
        use_offscreen_unless_overridden();
        return mmdm::gui::run_viewport_mode(viewport, argc, argv);
    }

    const mmdm::gui::TimelineArgs timeline = mmdm::gui::parse_timeline_args(argc, argv);
    if (timeline.requested) {
        if (timeline.error) {
            std::fprintf(stderr, "%s\n", timeline.message.c_str());
            printUsage();
            return timeline.exit_code;
        }
        if (timeline.help) {
            printUsage();
            return 0;
        }
        use_offscreen_unless_overridden();
        return mmdm::gui::run_timeline_mode(timeline, argc, argv);
    }

    const WindowArgs window_probe = parse_window_args(argc, argv);
    if (window_probe.requested) {
        if (window_probe.error) {
            std::fprintf(stderr, "%s\n", window_probe.message.c_str());
            printUsage();
            return window_probe.exit_code;
        }
        if (window_probe.help) {
            printUsage();
            return 0;
        }
        return runWindowProbe(window_probe, argc, argv);
    }

    for (int i = 1; i < argc; ++i) {
        const QByteArray arg(argv[i]);
        if (arg == "--version" || arg == "-v") {
            return printVersion();
        }
        if (arg == "--self-test") {
            return runSelfTest(argc, argv);
        }
        if (arg == "--smoke-test") {
            return runSmokeTest(argc, argv);
        }
        if (arg == "--python") {
            if (i + 1 >= argc) {
                std::fprintf(stderr, "[FAIL] --python 需要一个脚本路径\n");
                printUsage();
                return 2;
            }
            const std::string script(argv[i + 1]);
            std::vector<std::string> script_args;
            for (int j = i + 2; j < argc; ++j) {
                if (std::strcmp(argv[j], "--") == 0) continue;   // 与 CLI 同形状：分隔符就是它本身
                script_args.push_back(argv[j]);
            }
            return runPythonScript(script, script_args);
        }
        if (arg == "--help" || arg == "-h") {
            printUsage();
            return 0;
        }
        std::fprintf(stderr,
                     "[FAIL] mmdm_gui: no flag named '%s' that this front end takes\n"
                     "       ('mmdm_gui --help' lists the entries and the flags)\n",
                     argv[i]);
        printUsage();
        return mmdm::exit_code_refused();
    }
    return runWindow(argc, argv);
}
