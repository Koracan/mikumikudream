#pragma once

#include <QtCore/QObject>
#include <QtCore/QString>
#include <QtCore/QStringList>

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   The one question of this window that takes a handful of answers: the scene's dialog reads the question, the
//   answers and whether it stands open, and the call that asked waits for one of the answers to be chosen.
class ChoiceDialog : public QObject {
    Q_OBJECT
    Q_PROPERTY(QString question READ question_q NOTIFY changed)
    Q_PROPERTY(QStringList options READ options_q NOTIFY changed)
    Q_PROPERTY(bool up READ is_up NOTIFY changed)

  public:
    explicit ChoiceDialog(QObject *parent = nullptr);

    bool is_up() const { return up_; }
    QString question_q() const { return QString::fromStdString(question_); }
    QStringList options_q() const;

    //   Put one question to the person and come back with the answer they chose: an empty answer with no problem says
    //   they dismissed the question, which is what the widget tree's box answered to a dismissal as well.
    std::string ask(const std::string &question, const std::vector<std::string> &options);
    Q_INVOKABLE void choose(int index);
    Q_INVOKABLE void dismiss();

  signals:
    void changed();
    void answered();

  private:
    std::string question_;
    std::vector<std::string> options_;
    bool up_ = false;
    int chosen_ = -1;
};

//   The one box of this window that takes a number: the scene reads the question, the words it starts on and whether
//   the box stands open, and the call that asked waits for the person to accept the words or dismiss them.
class NumberDialog : public QObject {
    Q_OBJECT
    Q_PROPERTY(QString question READ question_q NOTIFY changed)
    Q_PROPERTY(QString value READ value_q NOTIFY changed)
    Q_PROPERTY(bool up READ is_up NOTIFY changed)
    Q_PROPERTY(QString acceptLabel READ accept_label NOTIFY changed)
    Q_PROPERTY(QString dismissLabel READ dismiss_label NOTIFY changed)

  public:
    explicit NumberDialog(QObject *parent = nullptr);

    bool is_up() const { return up_; }
    QString question_q() const { return QString::fromStdString(question_); }
    QString value_q() const { return QString::fromStdString(value_); }
    QString accept_label() const;
    QString dismiss_label() const;

    //   Put one question to the person and come back with the words they accepted: an empty answer says they dismissed
    //   the box, which is what the widget tree's box answered to a dismissal as well.
    std::string ask(const std::string &question, const std::string &value);
    Q_INVOKABLE void accept(const QString &text);
    Q_INVOKABLE void dismiss();

  signals:
    void changed();
    void answered();

  private:
    std::string question_;
    std::string value_;
    std::string answer_;
    bool up_ = false;
};

//   The two calls that ask a person something: one question with its answers, and one path through a file dialog.
void register_dialog_calls();

}
}
