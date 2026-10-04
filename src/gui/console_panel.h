#pragma once

#include "cli/embedded_python.h"

#include <QtCore/QString>

#include <functional>
#include <string>

class QDockWidget;
class QLineEdit;
class QPlainTextEdit;
class QToolButton;
class QWidget;

namespace mmdm {
namespace gui {

//   窗口里那个可停靠的 Python 控制台。**默认隐藏**（View 菜单开合），跑在**眼前这个会话**上。
//
//   它持有那一份**长活**的命名空间（REPL 语义：第一次执行定义的变量，第二次仍可见），而执行器
//   只有一份（cli/embedded_python.cpp 的 mmdm::ScriptInterpreter）：窗口探针那条「跑代码」的 op
//   与命令行上的脚本入口都调同一个执行器，只是不共享这一份命名空间。
//
//   面板只管「把代码交给执行器、把结论印出来」；绑哪一个会话由宿主给（set_target_provider），
//   所以这一层不依赖会话怎么来的。
class ConsolePanel {
public:
    explicit ConsolePanel(QWidget* parent);
    ~ConsolePanel();

    QDockWidget* dock() const { return dock_; }

    // 宿主告诉这一层「这一次执行跑在谁身上」。返回空值 = 这个前端没有会话（于是每一条
    // 会话命令按缺会话具名拒绝）。
    void set_target_provider(std::function<mmdm::SessionBinding*()> provider);

    // 跑一段代码（面板的「运行」按钮、回车、窗口探针那条 op 都走它 —— 一条路径）。
    mmdm::ScriptReport run(const std::string& code);

    const mmdm::ScriptReport& last() const { return last_; }
    long long executions() const;
    // 面板此刻印着的文本（判据读的是**活控件**的文本，不是这里缓存的一份）。
    QString panel_text() const;
    bool visible() const;

    void set_visible(bool on);
    void retranslate();

private:
    void append(const QString& line);

    QDockWidget* dock_ = nullptr;
    QPlainTextEdit* output_ = nullptr;
    QLineEdit* input_ = nullptr;
    QToolButton* run_button_ = nullptr;
    std::function<mmdm::SessionBinding*()> target_provider_;
    mmdm::ScriptInterpreter interpreter_;
    mmdm::ScriptReport last_;
};

}  // namespace gui
}  // namespace mmdm
