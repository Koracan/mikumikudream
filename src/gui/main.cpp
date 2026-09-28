// MikuMikuDream 的 GUI 外壳。票 12 立了「窗口程序真的链上了钉死的 Qt」这条，票 13 在它上面长大了
// 壳子的一半：主窗口骨架（菜单 / 面板 / 时间轴占位 / 视口占位）+ 两条**无头**自证路径。
//
// 五条自证路径（命令见 docs/build/qt-gui.md）：
//
//   --version    不建 QApplication、不建窗口，只打印**编译期**与**运行期**的 Qt 版本。
//                两者相等 = 「头文件与加载到的 Qt6Core.dll 是同一份安装」，这是「真的链到了 Qt」
//                的最小证据；不需要平台插件，无桌面环境也能跑。（票 12 钉住，票 13 不许改）
//
//   --self-test  票 12 的原始自检：offscreen 下建一个 320x200 窗口 + 一个 label，跑一次
//                show / 布局 / 事件处理，打印几何。**票 13 刻意不碰它**：那行输出
//                （window=320x200, label=302x182）是票 12 的回归证据，改了它就是改了别人的验收。
//
//   --smoke-test 票 13 的无头冒烟：不显示窗口地建起**整个控件树**（shell.h 的 MainWindow），
//                跑一次布局，然后按 **objectName** 逐条断言关键控件都在、可见、尺寸非零。
//                缺谁就点名谁，进程以非零码结束（这就是「冒烟可被测试入口调用」的那条缝）。
//                它**只读**：不写文件、不显示窗口、不等输入、不碰求值/物理。
//
//   --python <script> [-- args...]   无头下把上面那棵树建起来 + 跑冒烟，然后执行一段**嵌入 CPython**
//                脚本。脚本里的 mmdm.execute_operator(...) 与 CLI 是**同一份实现、同一个算子注册表**
//                （ADR-0007：GUI 与 Python 是同一批算子的两个前端）—— 于是「界面能做的脚本都能做」
//                这句话在无头环境里可被断言，而不是口号。
//
//   --screenshot <path.png> [--screenshot-size WxH]    ★ **给眼睛用的**，不是验收 ★
//                建**整棵**骨架（与 --smoke-test **同一棵树**，不是第二份）、show() + 抽干事件队列
//                （布局落定）、grab() 主窗口、编 PNG、原子落盘，然后打印一行可核对的信息
//                （绝对路径 / PNG 宽高 / 字节数 / 文件 sha256 / 不同颜色数 / nonblank）。
//                为什么它不是验收、以及为什么**不做**像素金值比对 / **不往仓库放基线 PNG** /
//                **不接进 tools\test.bat 的判定**：见 src/gui/screenshot.h 与
//                docs/build/qt-gui.md §12。GUI 的验收仍然只有 --smoke-test。
#include <QtCore/QByteArray>
#include <QtCore/QEventLoop>
#include <QtCore/QSize>
#include <QtCore/QString>
#include <QtCore/qglobal.h>
#include <QtGui/QGuiApplication>
#include <QtWidgets/QApplication>
#include <QtWidgets/QLabel>
#include <QtWidgets/QMainWindow>
#include <QtWidgets/QVBoxLayout>
#include <QtWidgets/QWidget>

#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include "cli/embedded_python.h"   // 票 13：复用 CLI 那一份 CPython 嵌入（不抄第二份）
#include "gui/gizmo_cli.h"    // 票 16：--gizmo-dump / --gizmo-probe
#include "gui/screenshot.h"
#include "gui/timeline_cli.h"   // 票 15：--timeline-dump / --timeline-scrub / --timeline-play / --timeline-window / --timeline-probe
#include "gui/viewport_cli.h"   // 票 14：--viewport-dump / --viewport-render / --rhi-probe
#include "gui/shell.h"

namespace {

const char* const kToolVersion = "0.1.0";

// 关键控件里「要检查尺寸与可见性」的那一类有几个（报告里印出来，省得人去数表）。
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
    std::printf("用法：mmdm_gui [--version|-v] [--self-test] [--smoke-test] "
                "[--screenshot <path.png> [--screenshot-size WxH]] "
                "[--timeline-dump <file.json>] [--timeline-scrub <帧[,帧...]>] [--timeline-play <首>-<末>] "
                "[--timeline-window] [--timeline-probe] [--no-frame-cache] "
                "[--viewport-dump <file.json>] [--viewport-render [--viewport-shot <png>]] "
                "[--rhi-probe] [--rhi <name>] "
                "[--python <script> [-- args...]] [--help|-h]\n"
                "  --version    打印编译期 / 运行期的 Qt 版本（不建窗口）\n"
                "  --self-test  票 12 的最小窗口自检（offscreen，320x200）\n"
                "  --smoke-test 票 13 的无头冒烟：整个控件树 + 按 objectName 的逐条断言（**这才是验收**）\n"
                "  --screenshot 建起**与 --smoke-test 同一棵**控件树，grab() 主窗口存成 PNG（★给眼睛用的）\n"
                "               **这不是验收**（验收 = --smoke-test）：不做金值比对、不存基线 PNG\n"
                "               不做像素 / 金值比对；报告里给绝对路径 / 宽高 / 字节数 / sha256 / 颜色数\n"
                "  --screenshot-size WxH   PNG 的宽高（默认 %dx%d；两边都必须 > 0，例：640x480）\n"
                "  --python     无头建起外壳后跑一段嵌入 CPython 脚本（脚本里用 mmdm.execute_operator）\n"
                "  平台：没设 QT_QPA_PLATFORM 时默认 offscreen（无头）；设成 windows 就抓真窗口，实现同一份\n"
                "  （不带参数 = 开一个窗口：菜单 / 面板 / 时间轴占位 / 视口占位）\n",
                mmdm::gui::kDefaultScreenshotWidth, mmdm::gui::kDefaultScreenshotHeight);
    // 票 15：时间轴模式的用法（--timeline-* 与它们的数据参数）。
    std::fputs(mmdm::gui::timeline_usage_text().c_str(), stdout);
    // 票 16：选择/操作器模式的用法（--gizmo-dump / --gizmo-probe 与它们的数据参数）。
    std::fputs(mmdm::gui::gizmo_usage_text().c_str(), stdout);
    // 票 14：视口模式的用法（--viewport-dump / --viewport-render / --rhi-probe 与它们的数据参数）。
    std::fputs(mmdm::gui::viewport_usage_text().c_str(), stdout);
}

// 无头：qtbase 自带 offscreen 平台插件。调用者显式设了 QT_QPA_PLATFORM 就尊重它
// （例如想在有桌面的机器上真的开一次窗口）。
void use_offscreen_unless_overridden()
{
    if (qEnvironmentVariableIsEmpty("QT_QPA_PLATFORM")) {
        qputenv("QT_QPA_PLATFORM", "offscreen");
    }
}

int printVersion()
{
    // QT_VERSION_STR 来自头文件（编译期），qVersion() 来自运行期加载的 Qt6Core.dll。
    // 不等 = 头与 DLL 不是同一份安装：报 rc=1，不装作没事。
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

// ---- 票 12 的原始自检：**一个字都不改**（输出里的 302x182 是票 12 的回归证据）----
int runSelfTest(int argc, char** argv)
{
    use_offscreen_unless_overridden();
    QApplication app(argc, argv);

    QMainWindow window;
    QWidget* central = new QWidget(&window);
    QVBoxLayout* layout = new QVBoxLayout(central);
    QLabel* label = new QLabel(QString::fromUtf8("mmdm_gui 无头自检（票 12）"), central);
    label->setObjectName(QString::fromUtf8("mmdm_gui_selftest_label"));
    layout->addWidget(label);
    window.setCentralWidget(central);
    window.setWindowTitle(QString::fromUtf8("MikuMikuDream"));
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

// ---- 票 13：无头冒烟 ----
//
// 「无头」= 不显示窗口（offscreen 插件）也把**整棵控件树**建起来并跑一次布局：
// show() 之后 processEvents()，布局与几何才真的算出来（否则宽高还是惰性值，
// 「尺寸非零」这条断言就成了空转）。返回进程退出码：0 = 绿，1 = 有控件没通过（**点名**）。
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

// ---- 票 13：无头下跑一段嵌入 CPython 脚本 ----
//
// 先建外壳 + 跑冒烟（冒烟红就不跑脚本：连树都没建好时，脚本的结论没有意义），
// 然后把脚本交给 src/cli/embedded_python.cpp 的**同一份实现**（同一套算子注册表、同一套
// execute_operator 语义、同一个 FlagScopeError / 退出码约定）。rc = 脚本的 rc。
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

// ---- 票 28：窗口截图（**给眼睛用的**，不是验收；理由见 src/gui/screenshot.h）----
//
// 「事件循环跑到布局稳定」：反复抽事件，直到连着两轮窗口**尺寸**一样（或到轮数上限）。
// 为什么不是 app.exec()：这条路上没有人会来关窗口，exec() 会永远等下去；这里要的只是"抽干队列"。
// 返回抽了几轮（打进报告，省得人猜）。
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

// --screenshot / --screenshot-size 的解析结果。
struct ScreenshotArgs {
    bool requested = false;   // 命令行里真的要一张截图（有 --screenshot <path>）
    bool help = false;        // 出现了 --help / -h（它优先：它问的就是"有哪些模式"）
    bool error = false;       // 解析失败（message + exit_code 说明是哪一种）
    int exit_code = 1;
    QString message;
    mmdm::gui::ScreenshotRequest request;
};

// 认「截图模式」这一组参数。三条纪律：
//   * **只在第一个模式参数就是它**时才接管命令行 —— 所有既有调用形状（--version / --self-test /
//     --smoke-test / --python / --help / 裸开窗口 / 未知参数）的语义因此一个字都没变；
//   * **互斥**：接管之后，别的模式参数（--version / --self-test / --smoke-test / --python）出现
//     = rc=1 并点名 —— 被悄悄忽略的 flag 最坏（它训练人相信它生效了；票 23/29 的教训）。
//     --help 例外：它优先（打印用法，rc=0）。
//   * **未知参数** = rc=2（与主循环里那条未知参数同码）。
// 「--python」之后的参数属于**脚本自己**（main.cpp 的既有约定），本段不解析：脚本参数里出现
// --screenshot 也不会被这一层吃掉。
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
        // 只给尺寸不给路径 = 有人以为它会截一张默认路径的图。点名，别装作没事（也**不**写进仓库）。
        args.error = true;
        args.message = QString::fromUtf8(
            "[FAIL] --screenshot-size 只在 --screenshot 下有意义：没给 --screenshot <path.png>，它无处可用");
        return args;
    }
    args.requested = has_path;
    return args;
}

// ---- 票 28：--screenshot ----
//
// 与 --smoke-test **同一棵树**（同一个 mmdm::gui::MainWindow；关键控件清单只有 shell.cpp 的
// key_widgets() 一份），流程：resize(请求尺寸) -> show() -> 抽干事件队列 -> 先跑一遍冒烟
// （树都没建好时截出来的图没有意义，与 --python 同一条纪律）-> grab() -> 编 PNG -> 原子落盘。
//
// 平台：**同一份实现**跑 offscreen 与真窗口（由 QT_QPA_PLATFORM 决定；为空时本进程用 offscreen）。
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

int runWindow(int argc, char** argv)
{
    QApplication app(argc, argv);
    mmdm::gui::MainWindow window;   // 票 13 的骨架：菜单 / 面板 / 时间轴占位 / 视口占位
    window.show();
    return app.exec();
}

} // namespace

int main(int argc, char** argv)
{
    // 票 28：先把「截图模式」这一组参数认出来（--screenshot / --screenshot-size，两者顺序任意）。
    // 纪律见 parse_screenshot_args() 的注释；关键一条：它**只在第一个模式参数就是它**时才接管命令行
    // —— 于是所有既有调用形状（--version / --self-test / --smoke-test / --python / --help /
    // 裸开窗口 / 未知参数）的语义**一个字都没变**。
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

    // 票 16：选择/操作器模式（--gizmo-dump / --gizmo-probe）。与票 28/14/15 的解析**同一条纪律**：
    // 本票的开关一个都不在命令行里时它完全不管命令行 —— 既有形状的语义一个字都没变。
    const mmdm::gui::GizmoArgs gizmo = mmdm::gui::parse_gizmo_args(argc, argv);
    if (gizmo.requested) {
        if (gizmo.error) {
            std::fprintf(stderr, "%s\n", gizmo.message.c_str());
            printUsage();
            return gizmo.exit_code;
        }
        if (gizmo.help) {
            printUsage();
            return 0;
        }
        return mmdm::gui::run_gizmo_mode(gizmo, argc, argv);
    }

    // 票 14：视口模式（--viewport-dump / --viewport-render / --rhi-probe）。与票 28 的截图解析**同一
    // 条纪律**：三个开关一个都不在命令行里时它完全不管命令行 —— 既有形状（--version / --self-test /
    // --smoke-test / --python / --help / 裸开窗口 / 未知参数）的语义一个字都没变。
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
        // 平台：没设 QT_QPA_PLATFORM 时默认 offscreen（票 12 的决定，一个字都没改）。
        // 真窗口要**显式**设 QT_QPA_PLATFORM=windows —— 票 14 的 D3D11 断言只能在那条路上走
        // （offscreen 平台插件没有 RhiBasedRendering 能力 ⇒ QRhiWidget 拿不到 RHI）。
        use_offscreen_unless_overridden();
        return mmdm::gui::run_viewport_mode(viewport, argc, argv);
    }

    // 票 15：时间轴模式（--timeline-dump / --timeline-window / --timeline-probe）。与票 14/28 的解析
    // **同一条纪律**：本票的开关一个都不在命令行里时它完全不管命令行 —— 既有形状的语义一个字都没变。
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
        // 平台：没设 QT_QPA_PLATFORM 时默认 offscreen（票 12 的决定，一个字都没改）；
        // 真窗口要**显式**设 QT_QPA_PLATFORM=windows。
        use_offscreen_unless_overridden();
        return mmdm::gui::run_timeline_mode(timeline, argc, argv);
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
        std::fprintf(stderr, "[FAIL] 未知参数：%s\n", argv[i]);
        printUsage();
        return 2;
    }
    return runWindow(argc, argv);
}
