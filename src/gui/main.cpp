// 票 12 的最小 GUI 目标：本票只要求「窗口程序真的链上了钉死的 Qt」。
// 视口（RHI/D3D11 断言）、时间轴、选择/拖拽/撤销都是票 13+ 的活；本文件刻意保持小，
// 免得给票 13 添一份要拆的脚手架。
//
// 两条自证路径（命令见 docs/build/qt-gui.md）：
//
//   --version   不建 QApplication、不建窗口，只打印**编译期**与**运行期**的 Qt 版本。
//               两者相等 = 「头文件与加载到的 Qt6Core.dll 是同一份安装」，这是本目标
//               「真的链到了 Qt」的最小证据；不需要平台插件，无桌面环境也能跑。
//
//   --self-test 用 offscreen 平台插件建 QApplication + 一个 QMainWindow，跑一次
//               show / 布局 / 事件处理，打印窗口与中心控件的几何，然后 rc=0 退出。
//               这是「无头启动即退出」的证据；票 13 的无头 UI 冒烟会在这条路上长大。
#include <QtCore/QByteArray>
#include <QtCore/QString>
#include <QtCore/qglobal.h>
#include <QtWidgets/QApplication>
#include <QtWidgets/QLabel>
#include <QtWidgets/QMainWindow>
#include <QtWidgets/QVBoxLayout>
#include <QtWidgets/QWidget>

#include <cstdio>
#include <cstring>

namespace {

const char* const kToolVersion = "0.1.0";

void printUsage()
{
    std::printf("用法：mmdm_gui [--version|-v] [--self-test] [--help|-h]\n"
                "  （不带参数 = 开一个窗口；票 13 会把视口与时间轴接进来）\n");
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

int runSelfTest(int argc, char** argv)
{
    // 无头：qtbase 自带 offscreen 平台插件。调用者显式设了 QT_QPA_PLATFORM 就尊重它
    // （例如想在有桌面的机器上真的开一次窗口）。
    if (qEnvironmentVariableIsEmpty("QT_QPA_PLATFORM")) {
        qputenv("QT_QPA_PLATFORM", "offscreen");
    }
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

int runWindow(int argc, char** argv)
{
    QApplication app(argc, argv);
    QMainWindow window;
    QLabel* label = new QLabel(
        QString::fromUtf8("MikuMikuDream：窗口外壳（票 12）；视口是票 13 的活"), &window);
    label->setAlignment(Qt::AlignCenter);
    window.setCentralWidget(label);
    window.setWindowTitle(QString::fromUtf8("MikuMikuDream"));
    window.resize(960, 540);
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
