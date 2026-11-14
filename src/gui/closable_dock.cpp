#include "gui/closable_dock.h"

#include <QtCore/QString>
#include <QtGui/QCloseEvent>

#include <utility>

namespace mmdm {
namespace gui {

ClosableDock::ClosableDock(const QString &title, QWidget *parent) : QDockWidget(title, parent) {}

long long ClosableDock::the_closes_of(const QDockWidget *dock) {
    const ClosableDock *closable = dynamic_cast<const ClosableDock *>(dock);
    return closable != nullptr ? closable->closes() : -1;
}

void ClosableDock::closeEvent(QCloseEvent *event) {
    ++closes_;
    //   Only an explicit close arrives here. The View hides a panel with hide(), which sends a hide and no close, so
    //   the write that hides this dock is never read back as a second write; a dock the View already keeps hidden has
    //   nothing to write either, which is what a close of an already closed dock finds.
    if (close_the_panel_ != nullptr && isVisible())
        close_the_panel_();
    QDockWidget::closeEvent(event);
}

}
}
