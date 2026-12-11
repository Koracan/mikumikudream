#pragma once

#include <QtCore/QObject>
#include <QtCore/QString>
#include <QtGui/QFont>

#include <cstddef>
#include <functional>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   The Python console's panel: one session, read from its beginning - every line under the prompt it was typed at
//   and every answer under the line it answered - with the line now being typed at the bottom of it.
class ConsolePanel : public QObject {
    Q_OBJECT
    Q_PROPERTY(QString outputText READ output_text_q NOTIFY output_changed)
    Q_PROPERTY(QString prompt READ prompt_text NOTIFY prompt_changed)
    Q_PROPERTY(bool waiting READ waiting NOTIFY prompt_changed)
    Q_PROPERTY(QFont font READ font CONSTANT)
    Q_PROPERTY(int lineCount READ line_count NOTIFY output_changed)

  public:
    explicit ConsolePanel(QObject *parent = nullptr);

    static const char *const kDockName;
    static const char *const kOutputName;
    static const char *const kInputName;
    static const char *const kPromptName;

    bool visible() const { return visible_; }
    void set_visible(bool on);
    //   One piece of the session: a line as it was typed, or what it answered. A piece starts on a line of its own
    //   unless the session already ends there.
    void append(const QString &piece);
    void echo(const QString &line);
    std::string output_text() const;
    void set_line_entered(std::function<void(const std::string &)> callback);
    Q_INVOKABLE void hand_typed_line_over(const QString &code);
    //   Whether the console holds the beginning of a block: the prompt then says the next line continues it, and that
    //   line starts at the indentation the block hands it.
    bool waiting() const { return waiting_; }
    void set_pending(bool more, const std::string &indent);
    Q_INVOKABLE QString indentation() const { return QString::fromStdString(indent_); }
    //   The history Up and Down walk, newest last: the line before the one being typed, or the empty line once a walk
    //   passes the newest one again.
    Q_INVOKABLE QString earlier_line();
    Q_INVOKABLE QString later_line();

    QFont font() const;
    long long lines() const { return lines_; }
    int line_count() const { return static_cast<int>(lines_); }

    QString output_text_q() const { return QString::fromStdString(output_text()); }
    QString prompt_text() const;

  signals:
    void output_changed();
    void prompt_changed();

  private:
    std::string output_;
    std::vector<std::string> history_;
    std::size_t history_at_ = 0;
    std::string indent_;
    bool visible_ = false;
    bool waiting_ = false;
    long long lines_ = 0;
    std::function<void(const std::string &)> line_entered_;
};

}
}
