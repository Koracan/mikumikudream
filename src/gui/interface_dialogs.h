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

//   The two calls that ask a person something: one question with its answers, and one path through a file dialog.
void register_the_dialog_calls();

}
}
