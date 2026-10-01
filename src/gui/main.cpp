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
//                **不接进 tools\test.bat 的判定**：见 src/gui/screenshot.h 与 ADR-0017 的「截图只给眼睛」（
//                判据 = --smoke-test + --window-probe）。GUI 的验收仍然只有 --smoke-test。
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
#include "gui/viewport.h"       // 票 01：--window-probe 要读控件里那份"要上传的字节"的指纹（完整类型）
#include "gui/viewport_cli.h"   // 票 14：--viewport-dump / --viewport-render / --rhi-probe
#include "gui/shell.h"
#include "gui/timeline_panel.h"   // 票 04：探针读时间轴控件的**活**游标（Report / frame()）
#include "gui/usage_text.h"        // ★ 票 11：用法文本的唯一来源（--help 与 Help → 用法 同源）★
#include "report/sha256.h"        // ★ 票 11：载荷的 sha256（与 CLI / manifest 同一把尺子）★
#include "physics/physics_profile.h"   // ★ 票 09：--profile 用**唯一**的 resolve_physics_profile 判一次 ★

namespace {

// ★ 票 11：版本**只有一处来源** —— 顶层 CMakeLists 的 project(MikuMikuDream VERSION …)。
//   src/gui/CMakeLists.txt 把它以 MMDM_VERSION 交给这个目标（与 src/report 的 manifest 同源）。
//   没有定义 = 构建配方被绕过：宁可编译不过，也不在这里留第二份字面量。
#ifndef MMDM_VERSION
#error "src/gui 的构建必须定义 MMDM_VERSION（见 src/gui/CMakeLists.txt）"
#endif
const char* const kToolVersion = MMDM_VERSION;

// 关键控件里「要检查尺寸与可见性」的那一类有几个（报告里印出来，省得人去数表）。
int count_size_checked()
{
    int count = 0;
    for (const mmdm::gui::KeyWidget& key : mmdm::gui::key_widgets()) {
        if (key.kind == mmdm::gui::KeyKind::Widget) ++count;
    }
    return count;
}

// ★ 票 11：用法文本搬到 gui/usage_text.h 的 usage_text()（**唯一一份**）★
//
// 为什么搬：票面要求 Help → 用法 与窗口 --help 的用法**同源** —— 只有"两处取同一个函数"才是
// 代码事实（两处各拼一份、靠人保持同步，正是本票要消灭的那种漂）。这里只剩一行：打那一份。
void printUsage()
{
    std::fputs(mmdm::gui::usage_text().c_str(), stdout);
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

// =====================================================================================
// 票 01（.scratch/gui-wiring）：--window-probe —— **窗口接线**的判据
// =====================================================================================
//
// 它回答的问题只有一个：**默认窗口里那些菜单项真的接到会话上了吗？**
// 做法：offscreen 建起与 --smoke-test **同一棵**控件树，然后按 --window-op 的脚本逐条跑；
// 其中 trigger:<动作稳定名> 会**真的** QAction::trigger() 那一个菜单项（不是直接调命令 ——
// 直接调命令只能证明"命令能跑"，证明不了"这一项接上了"）。
//
// 判据三样（都在下面的报告里）：
//   ① 每条 trigger **恰好产生一行**命令日志（没接上 ⇒ 0 行 ⇒ 红）——这一条就是本票的头号判据；
//   ② 会话状态（有没有模型/动作、当前帧、活末帧、装载记录、撤销 depth/cursor、选中骨）；
//   ③ 要上传的那批字节的 sha256（ViewportScene 指纹 = "画面跟着动"的通货）。
//
// ★ 票 02 加了两样（都不改上面三样的 schema）★
//   * 两个 op：open-project:<path> / save-project:<path>（路径留空 = 走文件对话框）—— 于是
//     "打开工程 / 保存工程"这两条命令在**无头**下也有判据；
//   * 一条 `[STATUS]` 行（每条 op 一行，打在它的 [STEP] 后面）：path= / from_queue= 是文件动作
//     "路径从哪来"，statusbar= 是**活控件**此刻真的写着什么 —— 失败面（状态栏 + stderr 一行）的判据。
//
// ★ 反证 A（注掉「新建工程」那一处 connect）与反证 B（把它接到一个空 lambda）都走下面这**一个**
//   check_window_op()：两条反证共用同一个判据函数（票面要求）。
//
// ★ 票 05 加了一样（不改上面任何一行的 schema）★
//   * 一个 op：export-baked-vmd:<path>（路径留空 = 走文件对话框）—— 于是"导出烘焙 VMD"这条命令在
//     **无头**下也有判据：算子自己的日志行（[INFO] bake: …，与 CLI 打的是同一批）作为 notes 原样
//     打出来（它们**不进**命令日志，"每条 trigger 恰好一行"不受影响），产物那一笔账（路径 / 字节数 /
//     sha256）在结论的 message 里、状态栏里、以及磁盘上（测试自己算 sha256 与 CLI 的产物比）。
//
// ★ 票 04 加了三样（都不改上面那些行的 schema）★
//   * 每条 op 之后两行**活控件**的字据：[VIEWPORT]（视口控件的真像素 WxH + 控件手里那一份字节 +
//     结论里那一份 + Viewport::uploads() 的真账本）与 [TIMELINE]（时间轴控件挂的是不是**同一份**
//     会话：matched=1 = 控件游标 == 会话此刻那一帧）；
//   * 真窗口（QT_QPA_PLATFORM=windows）那条路：**后端断言照旧**（D3D11），并且每一条 op 之后等一次
//     **真的**上传（Viewport::uploads() 长一条）——"画面跟着动"在真上传层成立；offscreen 下没有 RHI
//     ⇒ 账本必然是空的，这一格印成 ledger=unavailable，**不静默当绿**；
//   * 两个 op：assemble（装配的失败路径）与 ledger（要真账本；无头 ⇒ 点名拒绝）。
//   判据在 tests/test_62_viewport_timeline_binding.py（正控 + 失败路径 + 三条反证，共用同一个判据函数）。
// ★ 为什么是"要上传的那批字节"而不是 viewport->uploads()：offscreen 平台插件拿不到 RHI
//   （QRhiWidget 需要一个支持 RhiBasedRendering 的平台插件），所以无头下**上传账本是空的**；
//   而"要上传的那批字节"是**同一条装配实现**（gui/viewport_scene.h 的
//   build_viewport_scene_from_session）算出来的，与真窗口里 set_scene() 交出去的是同一份 ——
//   这条口径与 --gizmo-dump / --viewport-dump 一致。
struct WindowArgs {
    bool requested = false;      // 命令行里真的有本票的模式开关之一
    bool help = false;           // --help 优先
    bool error = false;          // 解析失败（message + exit_code）
    int exit_code = 2;
    std::string message;
    std::vector<mmdm::gui::WindowOp> ops;
    // ★★ 票 09：--profile <name|path> —— 窗口会话这一次运行要用的物理 profile ★★
    //   不给 = kAppSessionProfileDefault（"stable"，真的推进物理）。它在这里就被**唯一**的
    //   resolve_physics_profile 判过一遍：装不进来 / 打错字（名字找不到文件，且不是 "stable" /
    //   "builtin" 这一对文档化的名字）⇒ rc=2 点名拒绝（一个会话都不会建起来 —— 不留半个产物）。
    bool profile_given = false;
    std::string profile;
    // ★ 票 07：--window-shot <png>（**给眼睛看**的真窗口图；不是判据）★
    bool shot_requested = false;
    std::string shot_path;
};

// 三条纪律与票 14/15/16/28 的解析**同一条**：
//   * --window-probe / --window-op **一个都不在**命令行里时，它完全不管命令行（既有形状一个字都没变）；
//   * 接管之后与别的模式互斥 ⇒ rc=1 并点名；
//   * 未知参数 ⇒ rc=2（与主循环同码）。
WindowArgs parse_window_args(int argc, char** argv)
{
    WindowArgs args;
    bool started = false;
    for (int i = 1; i < argc; ++i) {
        const std::string arg(argv[i]);
        // ★ 票 07：--window-shot 也属于本模式（它只在 --window-probe 下有意义）★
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
        // ★★ 票 09：--profile <name|path> ★★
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
            // 名字/路径在这里判一次：**唯一**的 resolve_physics_profile（与装载那条路同一份实现）。
            // 两条会红的路：① .json 路径不存在 / 读不动 / 字段不合法；② 名字找不到文件 —— 后者只有
            // 文档化的那几个名字（stable / builtin / builtin-mmd）允许退回内置等价物（那条 [WARN] 与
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
                const bool documented = text == "stable" || text == "builtin" || text == "builtin-mmd";
                if (!loaded.profile.is_named_file() && !documented) {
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
        // ★ 票 07：--window-shot <png> —— 一张"给眼睛看"的真窗口图（装好模型、擦到某一帧）★
        //   它不是判据（不比对像素、不存基线、不进 tools\test.bat 的判定）；重复给 / 不给值都点名。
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

// ★ 本票**唯一**的 op 判据（反证 A / B 都靠它红）★
//
//   ① 每一条 op 都让命令日志长**恰好一行**（trigger 没接上 ⇒ 0 行；命令里忘了记账 ⇒ 0 行）；
//   ② trigger 的那一条结论必须属于**被触发的那个动作**（没接上时 last_outcome() 还是上一条）；
//   ③ 动作清单里 ticket != 0 的项必须**恰好**给出"这一票还没做（票 0X）"（不许静默、不许假装完成）；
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
    // ⑤ ★ 票 11：Help 那条命令的「显示」那一步（**探针自己的判据**）★
    //
    //   载荷有的话：① 显示决策真的跑过、结论与理由都点名；② 无头 ⇒ 结论必须是 log-only、
    //   **一个面板都没亮**（票 02 的规矩：无头下绝不显示）；③ 帮助面板里的**活控件文本**必须与
    //   结论里的载荷**逐字**相同（"面板里的就是那一份"）；④ 状态栏那一行必须**读得到**载荷
    //   （票 11 的病根正是"结论只进了日志与探针"）。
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
        // ⑥ ★ 票 11：用法载荷必须**就是** usage_text()（--help 打的就是那一份）★
        //   —— 这一条抓的是"窗口这一侧手抄了第二份用法文本"（两处各一份 = 必然漂）。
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

// 数值 -> 文本（%.9g）：**唯一**一份实现在下面（本文件的证据行都用它）—— 这里只是提前声明，
// 免得让票 04 的证据行抄第二份格式串。
std::string number_text(double value);

// ★★ 票 04：这个平台能不能给出 RHI（= 上传账本能不能读）★★
//
// 判据是**平台名**（与 viewport.cpp / gizmo_cli.cpp 同一条）：offscreen 平台插件没有
// RhiBasedRendering 能力 ⇒ QRhiWidget 拿不到 RHI ⇒ 一次上传都不会发生。
// 于是"要真上传账本"这件事在无头下**点名说清要真窗口**，绝不静默给空账本当绿。
bool probe_is_headless()
{
    return QGuiApplication::platformName() == QString::fromUtf8("offscreen");
}

// ★ 票 04：[VIEWPORT] 那一行 —— 真控件像素 + 帧号 + 两边（控件/结论）的字节 + 真上传账本 ★
//
// 三个判据都读**活控件**：viewport=WxH 是控件自己的 width()/height()；scene_frame/scene_upload 是
// 控件手里那一份要画的东西；uploads/upload_fingerprint 是 Viewport::uploads() 的**真账本**
//（offscreen 下它是空的 —— 这一行把 ledger=unavailable 印出来，谁也不能把它当"上传过了"）。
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

// 一个关键子控件的**活文本**（按 objectName 找；找不到就是空串）—— [PANEL] / [TIMELINE-LIVE] 都用它。
QString live_label_text(const mmdm::gui::MainWindow& window, const char* object_name)
{
    QLabel* label = window.findChild<QLabel*>(QString::fromUtf8(object_name));
    if (label == nullptr) return QString();
    QString text = label->text();
    text.replace(QString::fromUtf8("\n"), QString::fromUtf8(" / "));
    return text;
}

// ★ 票 04：[TIMELINE] 那一行 —— 时间轴控件挂的是不是**同一份会话** ★
//
// matched=1 是"控件与结论是**同一份状态**"：
//   * 有会话：① 控件那一份游标 == 会话此刻那一帧；② 控件**真的**挂着会话（has_session=1）；
//   * ★ 票 07 ★ 没有会话（`新建工程` 之后）：控件也必须是"没有会话"的样子 —— 游标 / 滑块 / 范围
//     回到 0，而且**活标签**直说"没有会话"（不再复述上一次的帧号与滑块位置：那是票 04 §7 登记的缺口，
//     屏幕上那个数当时不再有任何生产者）。这一格的原文与判据见 [TIMELINE-LIVE] 行。
void print_timeline_evidence(mmdm::gui::MainWindow& window, std::size_t index)
{
    const mmdm::gui::TimelinePanel* panel = window.timeline();
    const mmdm::gui::AppState state = window.session().state();
    const int session_frame = state.frame;
    const mmdm::gui::TimelinePanel::Report report = panel != nullptr ? panel->report()
                                                                     : mmdm::gui::TimelinePanel::Report{};
    const int panel_frame = panel != nullptr ? panel->frame() : -1;
    const bool live_says_no_session =
        live_label_text(window, mmdm::gui::TimelinePanel::kFrameName).contains(QString::fromUtf8("没有会话"));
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

// ★★ 票 07：[TIMELINE-LIVE] 那一行 —— 时间轴控件**活标签**的原文 ★★
//
// 为什么要有它：[TIMELINE] 的 matched 是一个**结论**（0/1），而本票的判据是"控件显示'没有会话'，
// 不再复述旧帧/旧滑块" —— 那就得把**屏幕上真的写着什么**印出来（不拿自己算出来的 0/1 当唯一字据）。
// 读的是活控件的 text()（按 objectName 找），不是源码里的一句话。
void print_timeline_live_evidence(mmdm::gui::MainWindow& window, std::size_t index)
{
    const mmdm::gui::TimelinePanel* panel = window.timeline();
    const mmdm::gui::TimelinePanel::Report report = panel != nullptr ? panel->report()
                                                                     : mmdm::gui::TimelinePanel::Report{};
    const QString frame_label = live_label_text(window, mmdm::gui::TimelinePanel::kFrameName);
    const QString time_label = live_label_text(window, mmdm::gui::TimelinePanel::kTimeName);
    const QString data_label = live_label_text(window, mmdm::gui::TimelinePanel::kDataName);
    const bool says_no_session = frame_label.contains(QString::fromUtf8("没有会话"));
    const bool no_session = says_no_session && !report.has_session;
    std::printf("[TIMELINE-LIVE] window op %d no_session=%d frame_label=%s time_label=%s data_label=%s "
                "slider=%d range=%d..%d\n",
                static_cast<int>(index), no_session ? 1 : 0, qPrintable(frame_label),
                qPrintable(time_label), qPrintable(data_label), report.slider_value, report.start_frame,
                report.end_frame);
}

// ★★ 票 07：[PIXELS] 那一行 —— "装配用的像素"与"拾取用的像素"**并排** ★★
//
// 判据只有一条：三个数**逐字相同**（widget == assembly == picking，而且都不是 0x0）。
//   * widget   = 视口控件自己的 width()/height()（**唯一的**来源）；
//   * assembly = 结论里那一对（装配真的用了它：相机矩阵的 aspect）；
//   * picking  = 操作器会话（GizmoSession）里那一对（像素 -> 射线真的用了它）。
// 任何一处回落到常数（票 01 的 1280x800）都会让这三个数分开 —— 那正是"你点在手上、选中的是别处"
// 的病根：画出来的画面与点下去的射线不是同一台相机。aspect 两格是"另一台相机"那句话的可核对的形态。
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

// 数值 -> 文本（**唯一**一份格式：与 app_session.cpp / properties_panel.cpp 的 %.9g 同一个）——
// 于是"控件里的数"与"结论里的数"可以**逐字**比。
std::string number_text(double value)
{
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.9g", value);
    return std::string(buffer);
}

// "面板上显示的是同一个数吗" —— 比的是**面板的显示精度**（QDoubleSpinBox::setDecimals(6)）。
// 为什么不是双精度逐位比：数值框把值舍到 6 位小数显示（任何 GUI 都这样），
// 于是"1.4101994（会话里的 double）"在框里就是 1.410199 —— 那不是漂，是**显示的精度**。
// 行里仍然把两边的 %.9g 全量值印出来：差在第 7 位小数这件事看得见。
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

// ★ 票 03：属性面板那一行（**活控件**里的七个数 vs 结论里的七个数）★
//
// "matched=1" 是三件事同时成立：① 骨 / 名字 / 帧一致；② 七个数的文本逐个一致；
// ③ "有骨可显示"这件事在控件上也是真的（数值框 enabled）。
void print_panel_evidence(mmdm::gui::MainWindow& window, std::size_t index,
                          const mmdm::gui::AppOutcome& outcome)
{
    const mmdm::gui::PropertiesPanel* panel = window.properties();
    mmdm::gui::PropertiesPanel::LiveFields live;
    if (panel != nullptr) live = panel->live_fields();
    const std::vector<std::pair<std::string, double>> conclusion = outcome.pose.components();
    bool matched = (live.bone == outcome.pose.bone) && (live.bone_name == outcome.pose.bone_name) &&
                   (live.frame == outcome.pose.frame);
    // 控件上"有没有骨可显示"的活事实：没有选中骨时数值框是禁用的（refresh() 按 pose.ok 设的）。
    if (live.has_bone != outcome.pose.ok) matched = false;
    const std::vector<std::pair<std::string, double>>& live_values = live.values;
    if (live_values.size() != conclusion.size()) matched = false;
    for (std::size_t k = 0; matched && k < conclusion.size(); k++) {
        if (live_values[k].first != conclusion[k].first) {
            matched = false;
            break;
        }
        // 没有选中骨时那七个数没有意义（框是禁用的）——只比"有骨可显示"这一个事实。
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

// ★ 票 03：大纲那一行（**活控件**里的行数与当前行 vs 结论里的 selected_bone）★
//
//   rows_matched = 行数 == 1 + 会话里的骨数（"1 个模型 + N 根骨"）；
//   matched      = 活控件当前行的骨 == 结论里的 selected_bone（**选中必须出现在结论里**：
//                  反证 B"只改控件状态"就是让这一格变 0）。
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

// ★ 票 03：**一份 Scene** 那一行 ★
//
//   gizmo_digest         = GizmoSession 借的那一份会话的 edit_digest()（现读）；
//   conclusion_digest    = 窗口这一条结论里的 edit_digest（现读）；
//   digest_same / upload_same：两条路（操作器会话 vs 窗口装配）说的是不是**同一份**会话。
// 谁再自建第二份会话（或在 AppSession 里另开一个）⇒ 拖一次之后这两格当场变 0。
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
        // ★ 票 07：这一格也**不留常数** —— 用操作器会话此刻那一对像素（= 视口控件的真几何；
        //   票 01 的 1280x800 在窗口这条路上一个读点都没有了）。指纹只覆盖顶点/索引字节（不含相机），
        //   所以它与结论里那一份仍然逐字相同 —— 而"相机是不是同一台"由 [PIXELS] 行判。★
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

// ★★ 票 09：[PHYSICS] 那一行 —— "这个会话到底跑不跑物理" + 这一帧"同一批骨"的指纹 ★★
//
// 为什么要有它：票面的判据要的是"窗口**默认**跑物理"与"物理真的在动"，而这两件事在指纹（蒙皮顶点）
// 上只能看出"变了"。这一行把**会话的 profile / 来源 / 子步数 / 有没有步进器 / 这一帧有没有真的推进**
// 与**骨级指纹**（world/bone/pose）并排交出来 —— 它就是"物理真的在跑"的出口。
// 每一格都是现读（AppSession::physics()），与状态栏 / [STEP] state= 读的是同一份数据。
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
// ★ 票 10：一个 Vec3 -> 证据文本（唯一一份；[NAV] / [PIXEL-OF] 两行都用它）。
std::string vector3_text(const mmdm::Vec3& value)
{
    return number_text(value.x) + ", " + number_text(value.y) + ", " + number_text(value.z);
}

// ★★ 票 10：[NAV] 那一行 —— "谁在用哪台相机" + 这一次视图导航做了什么 ★★
//
// 判据（tests/test_66_viewport_navigation.py）读的全部在这一行上：
//   * cameras_matched=1 —— **装配用的**（assembly=）与**拾取用的**（picking=）是**逐字相同**的
//     相机矩阵指纹（本票的头号判据；反证 A 就是让这两个数分开）；
//   * session= 是**会话相机自己**那一台（没被编辑器相机污染：导航前后它必须逐字不变）；
//   * active= / source= 是"谁在赢"（导航之后必须是 editor-camera）；
//   * nav_* 是这一次事件的手势、位移、滚轮格数与到界点名；
//   * nav_events/handled/fell_through/delivery_failures 是**控件那一侧**的字据（这一次 op 让控件
//     交出去几次、导航吃了几次、掉回拾取那条路几次、Qt 投递失败几次）—— 与结论里的手势**并排**判，
//     于是"中键走成了左键那条路"（反证 B）在这里当场现形。
//   * undo_depth/undo_cursor/digest 是**现读**：导航不是编辑（撤销栈与编辑摘要必须一动不动）。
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

// ★ 票 10：[PIXEL-OF] 那一行 —— 那根骨投影到了哪个像素（给"导航之后在骨投影到的像素上拾取
// 必须命中那根骨"那条判据用）。**矩阵也打出来**：判据可以从 world + view + projection **独立重算**
// 那个像素（投影的唯一实现在 gui/gizmo.h，Python 那一边按同一组项独立算一遍 —— 不是自证）。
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

// ★★ 票 11：[HELP] / [HELP-PAYLOAD] —— Help 的「显示」那一步的字据 ★★
//
// 病根（票面 §为什么）：help_usage() / help_about() 确实返回 ok=1 与一段 message、也确实记了一行日志，
// **但窗口里没有任何东西显示它** —— 那段话的唯一消费者是探针。所以这一行判的就是"显示那一步"：
//   ① payload_sha256 / panel_text_sha256 / statusbar_has_payload —— 载荷**逐字**到了面板与状态栏；
//   ② display= / reason= —— **纯函数** help_display_decision(平台是否无头, 窗口是否可见) 的结论
//      （无头 ⇒ log-only，点名为什么；真窗口 ⇒ show）；
//   ③ truth_table= —— 那个纯函数对三种输入组合的结论（探针判的就是它：无头下**绝不**显示）；
//   ④ shown= / panel_visible= —— 真的亮了没有（无头下**一定**是 0；见 check_window_op ⑤）。
// 下面再打一段 [HELP-PAYLOAD]（begin/end 之间是**原样**的载荷）：判据拿它与 mmdm_gui --help 的 stdout
// 逐字节比 —— "Help → 用法 与 --help 同源"就是这样被钉死的（漂一个字就红）。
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
    // 真值表：三种输入组合的结论（平台那一格先判 —— 无头 + "可见"这个组合也必须落在 log-only）。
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
    // 载荷**原样**打出来（判据要逐字比；begin/end 之间的字节 = 结论里那一份）。
    std::printf("[HELP-PAYLOAD] window op %d kind=%s begin bytes=%zu lines=%zu sha256=%s\n",
                static_cast<int>(index), outcome.help_kind.c_str(), payload.size(), lines,
                payload_sha256.c_str());
    std::fputs(payload.c_str(), stdout);
    if (payload.empty() || payload.back() != '\n') std::fputc('\n', stdout);
    std::printf("[HELP-PAYLOAD] window op %d kind=%s end\n", static_cast<int>(index),
                outcome.help_kind.c_str());
}
}  // namespace

// ★★ 票 12：探针自己的**仪器**（[PROGRESS] 行的全部读数都从这里来）★★
//
// 为什么由**探针**来量（不许读被测实现自报的数当证据）：
//   * ticks —— 一个 1ms 的 QTimer，**只可能**在事件循环真的转的时候滴答。计时器与计数都住在探针里，
//     被测实现碰不到它 ⇒ "窗口在烘焙期间冻没冻住"这件事有一个**不是自报**的数（tick=0 ⇒ 冻结 ⇒ 红）。
//   * 进度序列 —— 探针往窗口装的观察者逐条记下来的那一串（帧事件与阶段事件分开）；
//     条数 / 首末 / 单调 / 每帧 +1 / 采样 / 与控件对账，全部在**探针这一侧**算。
//
// 顺便量两件事（票面"实测耗时"要的数）：
//   * first_event_ms / last_event_ms —— 第一条与最后一条进度事件落在这一次 op 的**第几毫秒**
//     （"帧烘焙那一段"与它后面那一段各占多久，从这两个数看得出来）；
//   * widget_ahead_max / widget_behind_max —— 控件**跑在进度前面**的最多格数（必须是 0：
//     "画一根假进度条"正是这条要防的形状）与**落后**的最多格数（窗口按 ≈1% 节流 ⇒ 有上界）；
//   * widget_low / widget_high —— 观察到的控件值区间（判"控件真的在走"，不是只停在某一格）。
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
        // 控件那一份（窗口是先写控件、再转发给探针 ⇒ 这里读到的就是**这一条事件**写进去之后的样子）。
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

// ★★ 票 12：[PROGRESS] 一行 —— 这一次 op 的**进度**与"事件循环真的转过" ★★
//
// 读数（判据读的就是它们）：
//   * ticks / op_ms —— 事件循环转了几次、这一次 op 花了多久（ticks>0 才叫"不冻结"）；
//   * events / frames / frame_first / frame_last / frame_total / per_frame / monotone / seq —— 探针记的
//     进度序列（真资产的帧数要与 [STEP] 里 state= 的 end-start+1 对得上；每帧 +1 才算"跟着帧走"）；
//   * stages / stage / stage_step / stage_steps —— 阶段事件（帧烘完之后那一段也**点名**）；
//   * first_event_ms / last_event_ms —— 第一条/最后一条进度事件落在第几毫秒（票面的实测耗时）；
//   * widget_* —— **活控件** mmdm_progress 的读数 + "每一条帧事件它都跟上了吗"；
//   * feedback_* —— 窗口那侧的反馈账（回调装没装 / 调了几次 / 写了几次控件）；
//   * session_* —— 结论里**自报**的同一批数字（与上面探针自己算的并排：两边不许漂）。
void print_progress_evidence(const mmdm::gui::MainWindow& window, const mmdm::gui::AppOutcome& outcome,
                             std::size_t index, long long op_ms, const ProgressInstrument& instrument)
{
    const std::vector<long long>& sequence = instrument.sequence;
    // 采样：条数不多就**全打**（夹具 41 帧 ⇒ 判据可以逐条比；真资产 7192 帧 ⇒ 首尾 + 均匀采样）。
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
    // 采样后缀里**不许有空格**（这一行的字段是空格分隔的；判据那一侧按"到下一个字段名"读它）。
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

// 真窗口下 initialize() / 帧 / 上传都是毫秒级；这是上限（与 --gizmo-window 同一个数）。
constexpr int kWindowProbeWaitMillis = 20000;

int runWindowProbe(const WindowArgs& args, int argc, char** argv)
{
    use_offscreen_unless_overridden();
    QApplication app(argc, argv);

    mmdm::gui::MainWindow window;
    // ★★ 票 09：--profile —— 这一次运行的会话 profile（必须在**任何装载之前**交给会话）★★
    //   不给 = app_session.h 的 kAppSessionProfileDefault（"stable"：窗口**默认真的推进物理**）。
    //   它同时是"物理开"那一支的 profile（View → 物理预览 切回物理时用的就是它）。
    if (args.profile_given) window.session().set_profile(args.profile);
    // ★ 票 04：真窗口那条路要**后端断言**（D3D11，与 --viewport-render / --gizmo-window 同一份）★
    //   后端策略必须在 show() 之前给：QRhiWidget 把声明放进控件树，顶层窗口第一次 show 时按它建。
    //   offscreen（无头）下 RHI 根本拿不到 ⇒ 不 arm（票 14 的纪律：无头模式不改变退出码，
    //   但失败照样记在 report() 里 —— 而**上传账本**在无头下是空的，这一条由 `ledger` 那条命令点名）。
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

    // ★ 票 04：真窗口那条路先把 RHI 立起来（initialize() 的 D3D11 断言照旧）★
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

    // ---- 属性面板那一格：它显示的必须是**会话状态**（「属性占位（…）」这类化石文本必须已经没了）----
    // 判据在测试那一侧（读的是**活控件**的 text()，不是源码里 grep 一句话）：这一行把原文交出去。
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

    // ---- 动作清单的契约（每个动作一行；探针与正控读**同一份**报告）----
    const mmdm::gui::ActionReport actions = mmdm::gui::action_report(window);
    std::printf("%s\n", actions.lines.c_str());
    bool failed = false;
    if (!actions.ok) {
        std::fprintf(stderr, "[FAIL] gui window probe: %zu 个菜单动作没通过（见上面逐条点名；rc=1）\n",
                     actions.missing);
        failed = true;
    }

    // ★★ 票 12：探针自己的两件仪器 ★★
    //
    //  ① **事件循环真的转过吗**：一个 1ms 的 QTimer，只在事件循环真的转的时候滴答。计时器与计数
    //     都住在**探针**里 —— 被测实现碰不到它，所以这一个数不是"自报"。
    //  ② **进度序列**：探针往窗口装一个观察者（MainWindow::set_export_progress_observer），
    //     逐条把进度事件记下来（[PROGRESS] 行里的条数/首末/单调/每帧 +1 都是**探针这一侧**算的）。
    ProgressInstrument instrument;
    instrument.timer.setInterval(1);
    QObject::connect(&instrument.timer, &QTimer::timeout, [&instrument]() { ++instrument.ticks; });
    // 观察者：**每一条**进度事件都记下来；并顺手把**活控件**此刻的读数记下（判据要的是
    // "控件真的跟着进度走过"，不是"控件存在"）。注意顺序：窗口是先写控件、再转发给探针
    //（见 MainWindow::on_export_progress）—— 所以这里读到的就是那一条事件写进去之后的样子。
    window.set_export_progress_observer([&instrument, &window](const mmdm::gui::AppExportProgress& event) {
        instrument.observe(event, window);
    });

    std::printf("[INFO] gui window probe: 下面是每一条 --window-op 的**原始结论**"
                "（探针只报事实；期望值由外面的测试判 —— 只有「每条 trigger 恰好一行」与"
                "「没实现的项必须点名列票号」这两条是探针自己的判据）\n");
    for (std::size_t i = 0; i < args.ops.size(); ++i) {
        const mmdm::gui::WindowOp& op = args.ops[i];
        const std::size_t before = window.session().command_log().size();
        // ★ 票 12：这一条 op 的两件仪器**现归零**（ticks 与进度序列都是"这一条 op 的"）。
        instrument.reset();
        instrument.arm();
        // ★ 票 10：控件那一侧的字据在 op **之前**取一份（于是 [NAV] 行能报"这一次 op 让控件交出去
        //   几次 / 导航吃了几次 / 掉回拾取那条路几次" —— 反证 B 就是靠这几格现形的）。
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
        // ★★ 票 12：[PROGRESS] —— 进度 + "事件循环真的转过"（两件都由探针自己量）★★
        print_progress_evidence(window, outcome, i, op_ms, instrument);
        // ★ 票 02：**错误面**的那一格 —— 状态栏里此刻**真的**写着什么（活控件，不是源码里的一句话）★
        //   失败 ⇒ "失败：<点名文本>"（带文件名与原因）；成功 ⇒ 会话状态那一行（票 01 的契约）。
        //   path= / from_queue= 是文件动作那一层（"路径从哪来"），非文件动作是 "-"/0。
        {
            QStatusBar* bar = window.findChild<QStatusBar*>(QString::fromUtf8("mmdm_statusbar"));
            QString held = bar != nullptr ? bar->currentMessage() : QString();
            held.replace(QString::fromUtf8("\n"), QString::fromUtf8(" / "));
            std::printf("[STATUS] window op %d path=%s from_queue=%d statusbar=%s\n",
                        static_cast<int>(i),
                        outcome.file_path.empty() ? "-" : outcome.file_path.c_str(),
                        outcome.file_from_queue ? 1 : 0, qPrintable(held));
        }
        // ★★ 票 11：[HELP] / [HELP-PAYLOAD] —— Help 的载荷与"显示决策"（只有 Help 那两条命令有载荷）★★
        //   判据：载荷逐字 == mmdm_gui --help 的 stdout；无头 ⇒ 纯函数给出 log-only 且面板没亮；
        //   状态栏那一行里读得到载荷（"只有探针看得见"这件事到此为止）。
        print_help_evidence(window, i, outcome);
        // ★★ 票 09：[PHYSICS] 一行 —— "这个会话到底跑不跑物理、这一帧有没有真的推进" ★★
        //   每一格都是**现读**（会话的 meta() + 当前那一帧的求值指纹）—— 状态栏 / [STEP] state= 与它
        //   读的是同一份数据（AppSession::physics()）。判据在 tests/test_65_physics_in_the_window.py：
        //   profile / stepper / advanced 与 world_sha256（"同一批骨"的指纹）都要能判"物理真的在跑"。
        print_physics_evidence(window, i);
        // ★ 票 03：三行**活控件**的字据 ★
        //   判据都是"控件里的那一份 vs 结论里的那一份"（逐字比，用同一个 %.9g 格式），
        //   而不是"源码里 grep 一句话" —— 这就是"控件与探针读同一个结论"那条契约。
        print_panel_evidence(window, i, outcome);
        print_outline_evidence(window, i, outcome);
        print_gizmo_evidence(window, i, outcome);
        // ★ 票 04：真窗口那条路 —— 这次 set_scene 必须**真的**传上去（等它一次）★
        //   offscreen 下没有 RHI ⇒ 永远不会不脏 ⇒ 这一格是 0 且 [VIEWPORT] 行印 ledger=unavailable
        //   （判据见 tests/test_62_viewport_timeline_binding.py：无头下要真账本 = 点名拒绝）。
        bool flushed = false;
        if (!headless && window.viewport() != nullptr && window.viewport()->scene_dirty()) {
            flushed = window.flush_viewport_uploads(kWindowProbeWaitMillis);
        }
        print_viewport_evidence(window, i, outcome, headless, flushed);
        print_timeline_evidence(window, i);
        // ★ 票 07：两行新的字据 —— ①“控件显示什么”（活标签原文，不拿结论当唯一字据）；
        //   ②“装配用的像素 vs 拾取用的像素”（并排；判据是逐字相同）。★
        print_timeline_live_evidence(window, i);
        print_pixels_evidence(window, i, outcome);
        // ★★ 票 10：视图导航那两行字据 ★★
        //   [NAV]      —— 谁在用哪台相机（装配 vs 拾取**并排**；判据逐字相同）+ 这一次导航做了什么；
        //   [PIXEL-OF] —— 那根骨投影到的像素（含 view/projection 矩阵：判据可以独立重算）。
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
            // 命令自己**点名拒绝**了：打不开的文件 / 越界的帧 / 空栈的撤销 / 对话框答案队列空 /
            // 本票还没实现的菜单项。判据：
            //   * 「没实现」的那几项是**这一轮设计好的**拒绝（check_window_op ③ 已经要求它"恰好"这么拒绝），
            //     它们不让探针变红（否则"触发一遍所有菜单项"这个正控自己就红了）；
            //   * 其余的一律让探针**变红**（票面：这些失败路径要"点名 + rc 非零"）。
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

    const std::string final_upload = viewport_fingerprint(window);
    std::printf("[STATE] window app-session %s upload=%s\n", window.session().state_text().c_str(),
                final_upload.empty() ? "-" : final_upload.c_str());
    std::fflush(stdout);

    // ★★ 票 07：--window-shot <png> —— “给眼睛看”的真窗口图（**不是判据**）★★
    //
    // 三条前置（缺一条就**点名拒绝**，rc=1，绝不写一张空图 / 假图）：
    //   ① 真窗口（offscreen 拿不到 RHI ⇒ 视口一个像素都没画）；
    //   ② 视口像素非零（0x0 = 控件还没布局出来 ⇒ 这张图没有意义）；
    //   ③ 有会话（没有会话的窗口就是一张空壳，票 04 §7 说的正是“没有一张图是装着模型的”）。
    // 产物那一行复用票 28 的 schema（`[OK] gui screenshot: path=… size=… bytes=… sha256=… colors=…`）——
    // 一张 PNG 的账只有一份拼写。**它不是判据**：不比对像素、不存基线、不进 tools\\test.bat 的判定。
    if (args.shot_requested) {
        // ★ 票 07：这一对读的是**会话手里那一对**（= 装配与拾取用的同一对像素；唯一的来源是
        //   视口控件的真几何）—— 不是"窗口多大"，而是"要画的那套相机有没有像素"。★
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
    // ★ 票 01：默认窗口就是编辑器 ★ —— 它持有会话（MainWindow 的 session_），菜单项真的接到会话上：
    // File 的新建工程 / Edit 的撤销重做 / View 的显隐 / Help 立即可用；导入 / 打开 / 保存 / 导出
    // 这几项由票 02/05 接真对话框，触发它们**点名**说清"这一票还没做"（不是死项）。
    mmdm::gui::MainWindow window;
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

    // ★ 票 01：窗口接线模式（--window-probe / --window-op）★ 与前面几个解析**同一条纪律**：
    // 本票的开关一个都不在命令行里时它完全不管命令行 —— 既有形状的语义一个字都没变。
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
        std::fprintf(stderr, "[FAIL] 未知参数：%s\n", argv[i]);
        printUsage();
        return 2;
    }
    return runWindow(argc, argv);
}
