#pragma once

#include "host_next/python_script.h"

#include <QtCore/QObject>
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

class ConsolePanel : public QObject {
  public:
    explicit ConsolePanel(QWidget *parent);
    ~ConsolePanel();

    QDockWidget *dock() const { return dock_; }

    //  这一行代码要跑：交出去的那一处是这一段脚本开始的地方（它是这段代码的最外层作用域）。
    void set_line_entered(std::function<void(const std::string &)> callback) { line_entered_ = std::move(callback); }

    mmdm::ScriptReport run(const std::string &code);

    const mmdm::ScriptReport &last() const { return last_; }
    long long executions() const;
    QString panel_text() const;
    bool visible() const;

    void set_visible(bool on);
    void retranslate();

  private:
    void append(const QString &line);
    //  人按下的那一行：这段代码要跑，可跑它的是窗口那一次调用（控件手里没有会话，也不开作用域）。
    void hand_the_typed_line_over();

    QDockWidget *dock_ = nullptr;
    QPlainTextEdit *output_ = nullptr;
    QLineEdit *input_ = nullptr;
    QToolButton *run_button_ = nullptr;
    std::function<void(const std::string &)> line_entered_;
    mmdm::ScriptInterpreter interpreter_;
    mmdm::ScriptReport last_;
};

}
}
