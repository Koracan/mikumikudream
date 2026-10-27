#include "gui/shell.h"

#include "gui/i18n.h"
#include "gui/parameter_text.h"
#include "gui/properties_panel.h"
#include "session/app_session.h"

#include <QtCore/QString>
#include <QtWidgets/QDockWidget>
#include <QtWidgets/QScrollArea>
#include <QtWidgets/QWidget>

namespace mmdm::gui {

namespace {

//   面板里一格数落笔 / 预览时交给哪条算子：形态那一格是它自己的算子（edit_morph，主语是选中的形态），
//   骨那七格是 edit_pose。两条都由这一处派发，面板只报"哪一格、什么数"。
mmdm::Params the_field_params(const AppState &state, const std::string &component, double value, bool preview) {
    mmdm::Params params;
    if (component == PropertiesPanel::morph_field_component()) {
        params["morph"] = state.selected_morph;
        params["weight"] = parameter_number_text(value);
        params["phase"] = preview ? "preview" : "commit";
        return params;
    }
    params["component"] = component;
    params["value"] = parameter_number_text(value);
    if (preview)
        params["phase"] = "preview";
    return params;
}

}

void MainWindow::build_the_properties_dock() {
    QDockWidget *dock = new QDockWidget(i18n::tr("dock.properties"), this);
    dock->setObjectName(QString::fromUtf8("mmdm_dock_properties"));
    //   面板的内容比它这一格高的时候由面板自己滚动：这一格里有几格数不许决定别的面板（底下那一条控制台）
    //   能拿到多少像素 —— 这一格的最小高度因此是滚动区的最小高度，不是它内容的。
    QScrollArea *scroll = new QScrollArea(dock);
    scroll->setObjectName(QString::fromUtf8("mmdm_properties_scroll"));
    scroll->setWidgetResizable(true);
    scroll->setFrameShape(QFrame::NoFrame);
    scroll->setMinimumWidth(PropertiesPanel::minimum_width());
    QWidget *body = new QWidget();
    body->setObjectName(QString::fromUtf8(PropertiesPanel::body_object_name()));
    scroll->setWidget(body);
    dock->setWidget(scroll);
    addDockWidget(Qt::RightDockWidgetArea, dock);
    dock_properties_ = dock;
    properties_.reset(new PropertiesPanel(body));

    const auto land_the_field = [this](const std::string &component, double value, bool preview, std::string *problem) {
        sync_viewport_size();
        const bool a_morph = component == PropertiesPanel::morph_field_component();
        mmdm::Params params = the_field_params(session_.state(), component, value, preview);
        const AppOutcome &outcome =
            run_the_session_operator(a_morph ? "edit_morph" : "edit_pose", params, std::string("mmdm_properties_body"));
        if (!outcome.ok) {
            if (problem != nullptr)
                *problem = outcome.message;
            return false;
        }
        return true;
    };
    properties_->set_preview_callback(
        [land_the_field](const std::string &component, double value, std::string *problem) {
            return land_the_field(component, value, true, problem);
        });
    properties_->set_commit_callback(
        [land_the_field](const std::string &component, double value, std::string *problem) {
            return land_the_field(component, value, false, problem);
        });
    properties_->set_cancel_callback([this]() {
        if (TimelineSession *live = session_.timeline_session()) {
            //  取消：覆盖交还给编辑数据，这一帧照着编辑数据再算一遍，再交一次画面（与拖动取消同一个形状）。
            live->clear_gesture_override();
            hand_over_the_beat();
        }
        refresh_panels();
    });
}

}
