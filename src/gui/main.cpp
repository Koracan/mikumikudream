// MikuMikuDream 的 GUI 外壳。票 12 立了「窗口程序真的链上了钉死的 Qt」这条，票 13 在它上面长大了
// 壳子的一半：主窗口骨架（菜单 / 面板 / 时间轴占位 / 视口占位）+ 两条**无头**自证路径。
//
// 四条自证路径（命令见 docs/build/qt-gui.md）：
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
#include <QtCore/QByteArray>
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
                "[--python <script> [-- args...]] [--help|-h]\n"
                "  --version    打印编译期 / 运行期的 Qt 版本（不建窗口）\n"
                "  --self-test  票 12 的最小窗口自检（offscreen，320x200）\n"
                "  --smoke-test 票 13 的无头冒烟：整个控件树 + 按 objectName 的逐条断言\n"
                "  --python     无头建起外壳后跑一段嵌入 CPython 脚本（脚本里用 mmdm.execute_operator）\n"
                "  （不带参数 = 开一个窗口：菜单 / 面板 / 时间轴占位 / 视口占位）\n");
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
