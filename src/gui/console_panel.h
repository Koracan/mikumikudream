#pragma once

#include "cli/embedded_python.h"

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

    void set_target_provider(std::function<mmdm::SessionAccess *()> provider);
    //  这一行代码跑在哪一份会话上：它是一段脚本的最外层作用域，口按会话开那一格。
    void set_session_provider(std::function<mmdm::Session *()> provider);

    mmdm::ScriptReport run(const std::string &code);

    const mmdm::ScriptReport &last() const { return last_; }
    long long executions() const;
    QString panel_text() const;
    bool visible() const;

    void set_visible(bool on);
    void retranslate();

  private:
    void append(const QString &line);

    QDockWidget *dock_ = nullptr;
    QPlainTextEdit *output_ = nullptr;
    QLineEdit *input_ = nullptr;
    QToolButton *run_button_ = nullptr;
    std::function<mmdm::SessionAccess *()> target_provider_;
    std::function<mmdm::Session *()> session_provider_;
    mmdm::ScriptInterpreter interpreter_;
    mmdm::ScriptReport last_;
};

}
}
