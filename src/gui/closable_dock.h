#pragma once

#include <QtWidgets/QDockWidget>

#include <functional>
#include <utility>

namespace mmdm {
namespace gui {

//   A dock whose title-bar close is one write of the view: the close is answered by the callback the window gave it,
//   and that callback is the call the View menu row makes, so the View is written and a refresh keeps the dock closed.
class ClosableDock : public QDockWidget {
  public:
    explicit ClosableDock(const QString &title, QWidget *parent = nullptr);

    void set_close_callback(std::function<void()> callback) { close_the_panel_ = std::move(callback); }

    //   How many close events this dock has taken, and the same question put to a dock somebody else built (anything
    //   that is not one of these answers -1).
    long long closes() const { return closes_; }
    static long long the_closes_of(const QDockWidget *dock);

  protected:
    void closeEvent(QCloseEvent *event) override;

  private:
    std::function<void()> close_the_panel_;
    long long closes_ = 0;
};

}
}
