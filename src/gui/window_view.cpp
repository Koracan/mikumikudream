#include "gui/shell.h"

#include "gui/session_executor.h"

#include <QtWidgets/QApplication>
#include <QtWidgets/QWidget>

#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

//  有没有模态挡着从活控件树现算，不能只问 activeModalWidget()（offscreen 下它答错）。
bool live_modal_up() {
    for (QWidget *widget : QApplication::topLevelWidgets()) {
        if (widget == nullptr || !widget->isVisible())
            continue;
        if (widget->isModal() || widget->testAttribute(Qt::WA_ShowModal) || widget->windowModality() != Qt::NonModal) {
            return true;
        }
    }
    return QApplication::activeModalWidget() != nullptr || QApplication::activePopupWidget() != nullptr;
}

} // namespace

bool MainWindow::modal_is_up() { return live_modal_up(); }

void MainWindow::ask_choice(const std::string &question, const std::vector<std::string> &options,
                            mmdm::UiAskAnswer *answer) {
    if (answer == nullptr || console_binding_ == nullptr)
        return;
    *answer = console_binding_->ask_choice(question, options);
}

void MainWindow::ask_path(const std::string &kind, mmdm::UiAskAnswer *answer) {
    if (answer == nullptr || console_binding_ == nullptr)
        return;
    *answer = console_binding_->ask_path(kind);
}

}
}
