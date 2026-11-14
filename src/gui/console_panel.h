#pragma once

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

//   The Python console's panel: one line at a time, the output above it, and the dock it lives in. This front end
//   carries no interpreter yet, so a line that comes back refused is written here and no namespace is kept.
class ConsolePanel {
  public:
    explicit ConsolePanel(QWidget *parent);

    static const char *const kDockName;
    static const char *const kOutputName;
    static const char *const kInputName;
    static const char *const kRunName;
    static const char *const kPromptName;

    QDockWidget *dock() const { return dock_; }
    bool visible() const;
    void set_visible(bool on);
    //   The panel's close: the title bar is answered by the window's own call, so the console is switched off through
    //   the View and not by Qt alone.
    void set_close_callback(std::function<void()> callback);
    void retranslate();
    void append(const QString &line);
    std::string output_text() const;
    void set_line_entered(std::function<void(const std::string &)> callback);
    void hand_the_typed_line_over();
    long long lines() const { return lines_; }
    QLineEdit *input_widget() const { return input_; }

  private:
    QDockWidget *dock_ = nullptr;
    QPlainTextEdit *output_ = nullptr;
    QLineEdit *input_ = nullptr;
    QToolButton *run_button_ = nullptr;
    std::function<void(const std::string &)> line_entered_;
    long long lines_ = 0;
};

}
}
