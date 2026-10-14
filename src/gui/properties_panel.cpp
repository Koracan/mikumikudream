#include "gui/properties_panel.h"

#include "eval/pose_components.h"   // 那七个分量名：面板的字段名取自那一份唯一声明
#include "session/app_session.h"    // 命令面（edit_pose）+ 会话状态（state_text / selected_pose）
#include "gui/i18n.h"

#include <QtCore/QObject>
#include <QtCore/QString>
#include <QtWidgets/QDoubleSpinBox>
#include <QtWidgets/QLabel>
#include <QtWidgets/QSizepolicy>
#include <QtWidgets/QVBoxLayout>
#include <QtWidgets/QWidget>

#include <cstdio>

namespace mmdm {
namespace gui {

namespace {

// 面板宽度的定值：够放下最长的一句分量说明（中英都是），又不会把中央的视口挤太窄。
constexpr int kPropertiesMinWidth = 320;

std::string number_text(double value) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.9g", value);
    return std::string(buffer);
}

}  // namespace

std::string PropertiesPanel::field_object_name(const std::string &component) {
    return "mmdm_prop_" + component;
}

PropertiesPanel::PropertiesPanel(QWidget *body) : body_(body) {
    if (body_ == nullptr) return;
    QVBoxLayout *layout = new QVBoxLayout(body_);
    // 面板的宽度是**布局的决定**，不是文案的决定：中文一句与英文一句长度不同，面板一宽一窄，
    // 中央的视口就跟着变，于是「装配与拾取用同一批像素」那条契约会随语言漂。宽度钉在这里。
    body->setMinimumWidth(kPropertiesMinWidth);
    state_label_ = new QLabel(body_);
    state_label_->setObjectName(QString::fromUtf8(state_label_object_name()));
    state_label_->setAlignment(Qt::AlignTop | Qt::AlignLeft);
    state_label_->setWordWrap(true);
    state_label_->setTextFormat(Qt::PlainText);
    state_label_->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
    layout->addWidget(state_label_);

    pose_label_ = new QLabel(body_);
    pose_label_->setObjectName(QString::fromUtf8("mmdm_prop_pose_line"));
    pose_label_->setAlignment(Qt::AlignTop | Qt::AlignLeft);
    pose_label_->setWordWrap(true);
    pose_label_->setTextFormat(Qt::PlainText);
    pose_label_->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
    layout->addWidget(pose_label_);

    build_fields(body_);
    layout->addStretch(1);
}

PropertiesPanel::~PropertiesPanel() = default;

void PropertiesPanel::build_fields(QWidget *body) {
    for (const PoseComponentDecl &component : pose_component_decls()) {
        QLabel *label = new QLabel(i18n::tr(std::string("prop.component.") + component.name), body);
        label->setObjectName(QString::fromUtf8(("mmdm_prop_label_" + std::string(component.name)).c_str()));
        label->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);   // 同上：宽度不由文案定
        QDoubleSpinBox *box = new QDoubleSpinBox(body);
        box->setObjectName(QString::fromUtf8(field_object_name(component.name).c_str()));
        box->setRange(-1.0e6, 1.0e6);
        box->setDecimals(6);
        box->setSingleStep(0.1);
        box->setKeyboardTracking(false);
        const std::string name = component.name;
        // 为什么不是 valueChanged：refresh() 会程序化地设值 —— 接 valueChanged 会把"刷新"变成
        QObject::connect(box, &QDoubleSpinBox::editingFinished, body, [this, name, box]() {
            fire(name, box->value());
        });
        QVBoxLayout *layout = qobject_cast<QVBoxLayout *>(body->layout());
        if (layout != nullptr) {
            layout->addWidget(label);
            layout->addWidget(box);
        }
        fields_[name] = box;
        ++field_count_;
    }
}

void PropertiesPanel::fire(const std::string &component, double value) {
    if (refreshing_) return;
    if (callback_) callback_(component, value);
}

bool PropertiesPanel::commit_field(const std::string &component, double value) {
    const auto it = fields_.find(component);
    if (it != fields_.end() && it->second != nullptr) {
        it->second->setValue(value);
    }
    fire(component, value);
    return it != fields_.end();
}

void PropertiesPanel::refresh(AppSession &session) {
    refreshing_ = true;
    const AppState state = session.state();
    if (state_label_ != nullptr) {
        QString text;
        if (!state.has_session) {
            text = i18n::tr("prop.no_session");
        } else {
            const QString selected =
                state.selected_bone >= 0
                    ? i18n::tr("prop.selected_bone")
                          .arg(state.selected_bone)
                          .arg(QString::fromStdString(state.selected_bone_name))
                    : i18n::tr("prop.no_bone");
            // 四行各自一条 key：目录是**逐行**的那种文本文件，换行不能编进值里。
            text = i18n::tr("prop.state.model").arg(QString::fromStdString(state.model_name))
                       + QChar('\n')
                       + i18n::tr("prop.state.frame")
                             .arg(state.frame)
                             .arg(state.end_frame)
                             .arg(state.load_end_frame)
                       + QChar('\n')
                       + i18n::tr("prop.state.undo")
                             .arg(static_cast<qulonglong>(state.undo_cursor))
                             .arg(static_cast<qulonglong>(state.undo_depth))
                             .arg(selected)
                       + QChar('\n')
                       + i18n::tr("prop.state.bones").arg(static_cast<qulonglong>(state.bones));
        }
        state_label_->setText(text);
    }
    const AppPose pose = session.selected_pose();
    shown_bone_ = pose.ok ? pose.bone : -1;
    shown_bone_name_ = pose.ok ? pose.bone_name : std::string();
    shown_frame_ = pose.frame;
    for (const PoseComponentDecl &component : pose_component_decls()) {
        const auto it = fields_.find(component.name);
        if (it == fields_.end() || it->second == nullptr) continue;
        it->second->setEnabled(pose.ok);
    }
    if (pose.ok) {
        const QString line = i18n::tr("prop.pose_line")
                                 .arg(pose.bone)
                                 .arg(QString::fromStdString(pose.bone_name))
                                 .arg(pose.frame);
        if (pose_label_ != nullptr) pose_label_->setText(line);
        const std::vector<std::pair<std::string, double>> values = pose.components();
        for (const std::pair<std::string, double> &value : values) {
            const auto it = fields_.find(value.first);
            if (it == fields_.end() || it->second == nullptr) continue;
            it->second->setValue(value.second);
        }
    } else {
        for (const PoseComponentDecl &component : pose_component_decls()) {
            const auto it = fields_.find(component.name);
            if (it != fields_.end() && it->second != nullptr) it->second->setValue(0.0);
        }
        if (pose_label_ != nullptr) {
            pose_label_->setText(pose.problem.empty()
                                     ? i18n::tr("prop.pose_unreadable")
                                     : QString::fromStdString(pose.problem));
        }
    }
    refreshing_ = false;   // 刷新结束；之后人来改数还是照常发命令
}

void PropertiesPanel::set_state_text(const QString &text) {
    if (state_label_ != nullptr) state_label_->setText(text);
}

PropertiesPanel::LiveFields PropertiesPanel::live_fields() const {
    LiveFields live;
    live.fields = field_count_;
    live.bone = shown_bone_;
    live.bone_name = shown_bone_name_;
    live.frame = shown_frame_;
    for (const PoseComponentDecl &component : pose_component_decls()) {
        const auto it = fields_.find(component.name);
        const double value = (it == fields_.end() || it->second == nullptr) ? 0.0 : it->second->value();
        live.values.push_back({component.name, value});
    }
    if (pose_label_ != nullptr) {
        live.pose_line = pose_label_->text().toStdString();
        live.problem = live.pose_line;
    }
    if (!fields_.empty()) {
        const auto first = fields_.begin();
        live.has_bone = first->second != nullptr && first->second->isEnabled();
    }
    return live;
}

}  // namespace gui
}  // namespace mmdm
