#include "gui/window.h"

#include "gui/keymap.h"
#include "gui/language.h"

#include "core/model_asset.h"
#include "core/text_builder.h"

#include "operators/param.h"
#include "operators/table.h"
#include "operators/values.h"

#include <cstdio>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

const char *const kDeleteModelName = "delete_model";
const char *const kAttachRowName = "mmdm_action_view_attach";

}

//   A row the scene writes is an Action of the menu bar, and its name is the one a click and a key both give it: a
//   checkable row toggles its own tick and then says it was triggered, so both roads reach one handler. A greyed row is
//   one neither road can act on.
std::string MainWindow::run_menu_row(const std::string &name, std::string *problem) {
    QObject *row = menu_row_of_the_scene(window_, name);
    if (row == nullptr) {
        const KeyRow *key = find_a_key_row_of_a_menu_row(name);
        const std::string said = key != nullptr ? a_key_with_no_row_text(key_combination_text(*key), name)
                                                : TextBuilder()
                                                      .literal("this scene writes no row named '")
                                                      .literal(name)
                                                      .literal("'; nothing was done")
                                                      .take();
        std::fprintf(stderr, "[FAIL] mmdm_gui: %s\n", said.c_str());
        std::fflush(stderr);
        if (problem != nullptr)
            *problem = said;
        say(key != nullptr
                ? mmdm::gui::tr("toast.problem.key_without_a_row")
                      .arg(QString::fromStdString(key_combination_text(*key)), QString::fromStdString(name))
                      .toStdString()
                : mmdm::gui::tr("toast.problem.menu_row_missing").arg(QString::fromStdString(name)).toStdString(),
            ToastKind::Failure);
        return std::string();
    }
    if (row->property("enabled").toBool())
        QMetaObject::invokeMethod(row, "trigger", Q_ARG(QObject *, nullptr));
    return last_answer_text();
}

std::vector<RowMenuItem> MainWindow::menu_of_row(const values::RowIdentity &row) const {
    std::vector<RowMenuItem> items;
    if (row.kind == values::RowKind::Model) {
        if (row.index < 0 || static_cast<std::size_t>(row.index) >= host_.session().edit().models())
            return items;
        items.push_back(RowMenuItem{kDeleteModelName, mmdm::gui::tr("structure.menu.delete_model").toStdString(), true,
                                    false, false});
        return items;
    }
    if (row.kind != values::RowKind::Camera)
        return items;
    items.push_back(RowMenuItem{kAttachRowName, an_action_label(kAttachRowName).toStdString(), true, true,
                                host_.session().view().attached()});
    return items;
}

std::string MainWindow::run_row_menu_item(const std::string &name, const values::RowIdentity &row) {
    //   The camera row's attach item is this window's own call: it hands setAttached the state the view is not in.
    if (name == kAttachRowName) {
        setAttached(!host_.session().view().attached());
        return last_answer_command();
    }
    if (name == kDeleteModelName) {
        const Model *model = host_.session().edit().model_at(static_cast<std::size_t>(row.index));
        if (model == nullptr)
            return std::string();
        operators::Params params;
        const std::string identity = model_identity_text(model->model_identity());
        operators::put_param(params, kDeleteModelName, operators::kModel, identity);
        operators::OperatorResult answer;
        call(kDeleteModelName, params, answer);
        return last_answer_command_;
    }
    return std::string();
}

}
}
