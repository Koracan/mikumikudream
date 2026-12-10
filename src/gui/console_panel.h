#pragma once

#include <QtCore/QObject>
#include <QtCore/QString>

#include <functional>
#include <string>

namespace mmdm {
namespace gui {

//   The Python console's panel: one line at a time and the output above it. The line comes in from the QML input, and
//   what it produced is written back as one text cell.
class ConsolePanel : public QObject {
    Q_OBJECT
    Q_PROPERTY(QString outputText READ output_text_q NOTIFY output_changed)
    Q_PROPERTY(QString prompt READ prompt_text NOTIFY language_changed)
    Q_PROPERTY(QString hint READ hint_text NOTIFY language_changed)
    Q_PROPERTY(QString runLabel READ run_label NOTIFY language_changed)
    Q_PROPERTY(int lineCount READ line_count NOTIFY output_changed)

  public:
    explicit ConsolePanel(QObject *parent = nullptr);

    static const char *const kDockName;
    static const char *const kOutputName;
    static const char *const kInputName;
    static const char *const kRunName;
    static const char *const kPromptName;

    bool visible() const { return visible_; }
    void set_visible(bool on);
    void retranslate();
    void append(const QString &line);
    std::string output_text() const;
    void set_line_entered(std::function<void(const std::string &)> callback);
    Q_INVOKABLE void hand_typed_line_over(const QString &code);
    long long lines() const { return lines_; }
    int line_count() const { return static_cast<int>(lines_); }

    QString output_text_q() const { return QString::fromStdString(output_text()); }
    QString prompt_text() const;
    QString hint_text() const;
    QString run_label() const;

  signals:
    void output_changed();
    void language_changed();

  private:
    std::string output_;
    bool visible_ = false;
    long long lines_ = 0;
    std::function<void(const std::string &)> line_entered_;
};

}
}
