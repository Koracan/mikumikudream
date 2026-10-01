// 票 03：属性面板的实现（纪律写在 gui/properties_panel.h 的文件头）。
#include "gui/properties_panel.h"

#include "gui/app_session.h"    // 命令面（edit_pose）+ 会话状态（state_text / selected_pose）

#include <QtCore/QObject>
#include <QtCore/QString>
#include <QtWidgets/QDoubleSpinBox>
#include <QtWidgets/QLabel>
#include <QtWidgets/QVBoxLayout>
#include <QtWidgets/QWidget>

#include <cstdio>

namespace mmdm {
namespace gui {

namespace {

// 数值 -> 文本（**唯一**一份格式；与 app_session.cpp 的 number_text 同一个 %.9g —— 于是
// "控件里的数"与"结论里的数"可以**逐字**比）。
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
    // ★ 票 01 的那一格（mmdm_properties_state）留在原处、名字不变 ★ —— 探针的 [PANEL] 行与
    // test_59 的"面板不再是占位"都读它。改的只是它下面多出来的东西。
    state_label_ = new QLabel(body_);
    state_label_->setObjectName(QString::fromUtf8(state_label_object_name()));
    state_label_->setAlignment(Qt::AlignTop | Qt::AlignLeft);
    state_label_->setWordWrap(true);
    state_label_->setTextFormat(Qt::PlainText);
    layout->addWidget(state_label_);

    pose_label_ = new QLabel(body_);
    pose_label_->setObjectName(QString::fromUtf8("mmdm_prop_pose_line"));
    pose_label_->setAlignment(Qt::AlignTop | Qt::AlignLeft);
    pose_label_->setWordWrap(true);
    pose_label_->setTextFormat(Qt::PlainText);
    layout->addWidget(pose_label_);

    build_fields(body_);
    layout->addStretch(1);
}

PropertiesPanel::~PropertiesPanel() = default;

// 七个数值框（名单 = gui/gizmo_session.h 的 pose_components()；**不**在 key_widgets() 里 ——
// 它们是既有 mmdm_properties_body 内部的控件，票 13 的 13 条契约一个字都没动）。
void PropertiesPanel::build_fields(QWidget *body) {
    for (const PoseComponent &component : pose_components()) {
        QLabel *label = new QLabel(QString::fromUtf8(component.what), body);
        label->setObjectName(QString::fromUtf8(("mmdm_prop_label_" + std::string(component.name)).c_str()));
        QDoubleSpinBox *box = new QDoubleSpinBox(body);
        box->setObjectName(QString::fromUtf8(field_object_name(component.name).c_str()));
        // 位姿的数是 MMD 单位 / 四元数分量：范围与小数位**写在这里**（不是藏在默认值里 ——
        // Qt 的默认是 [0, 99.99] + 2 位小数，那会把负的位移与四元数夹掉，看起来像"控件坏了"）。
        box->setRange(-1.0e6, 1.0e6);
        box->setDecimals(6);
        box->setSingleStep(0.1);
        box->setKeyboardTracking(false);
        const std::string name = component.name;
        // ★ 控件这条线 ★：用户在框里敲完（回车 / 离开焦点）= 一次编辑请求 -> 回调 -> 一条命令。
        // 为什么不是 valueChanged：refresh() 会程序化地设值 —— 接 valueChanged 会把"刷新"变成
        // "又发一条命令"（环）。editingFinished 只由**人**触发；探针走 commit_field()（同一个出口）。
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
    // ★ 票 09 ★：refresh() 程序化设值/禁用控件期间**一条命令都不发**（见 properties_panel.h 的 refreshing_）。
    //   探针走 commit_field()：它是在 refresh() 之外调的，所以"探针真的能发一条编辑"这条判据不受影响。
    if (refreshing_) return;
    if (callback_) callback_(component, value);
}

bool PropertiesPanel::commit_field(const std::string &component, double value) {
    const auto it = fields_.find(component);
    if (it != fields_.end() && it->second != nullptr) {
        // **真的**把控件里那个数改掉 —— 判据读的是活控件（不是本类记的账）。
        it->second->setValue(value);
    }
    // 不管有没有那个框，都把请求交给**同一条**线（命令会点名拒绝不认识的分量名）。
    fire(component, value);
    return it != fields_.end();
}

void PropertiesPanel::refresh(AppSession &session) {
    // ★ 票 09 ★：这一次刷新是**程序化**的 —— 期间控件的 editingFinished（含"被禁用而失去焦点"那一种）
    //   一律不许变成命令。作用域 = 整个 refresh()（见下面那一行复位）。
    refreshing_ = true;
    const AppState state = session.state();
    // ① 状态标签：票 01 的契约（"会话此刻的状态"，不是占位文本）。
    if (state_label_ != nullptr) {
        QString text;
        if (!state.has_session) {
            text = QString::fromUtf8("还没有会话：File → 新建工程 / 导入 PMX · VMD");
        } else {
            const QString selected =
                state.selected_bone >= 0
                    ? QString::fromUtf8("选中骨 #%1 '%2'")
                          .arg(state.selected_bone)
                          .arg(QString::fromStdString(state.selected_bone_name))
                    : QString::fromUtf8("未选中骨");
            text = QString::fromUtf8("model '%1'\n第 %2 帧 / 末帧 %3（装载记录 %4）\n撤销 %5/%6；%7\n%8 根骨")
                       .arg(QString::fromStdString(state.model_name))
                       .arg(state.frame)
                       .arg(state.end_frame)
                       .arg(state.load_end_frame)
                       .arg(static_cast<qulonglong>(state.undo_cursor))
                       .arg(static_cast<qulonglong>(state.undo_depth))
                       .arg(selected)
                       .arg(static_cast<qulonglong>(state.bones));
        }
        state_label_->setText(text);
    }
    // ② 位姿那一行 + 七个数值框：**现读**会话（selected_pose() = 求值器 + 键空间换算）。
    const AppPose pose = session.selected_pose();
    shown_bone_ = pose.ok ? pose.bone : -1;
    shown_bone_name_ = pose.ok ? pose.bone_name : std::string();
    shown_frame_ = pose.frame;
    for (const PoseComponent &component : pose_components()) {
        const auto it = fields_.find(component.name);
        if (it == fields_.end() || it->second == nullptr) continue;
        it->second->setEnabled(pose.ok);
    }
    if (pose.ok) {
        std::string line = "骨 #" + std::to_string(pose.bone) + " '" + pose.bone_name + "' 第 " +
                           std::to_string(pose.frame) + " 帧的位置 / 旋转（键空间：写回去的就是这些数）";
        if (pose_label_ != nullptr) pose_label_->setText(QString::fromStdString(line));
        const std::vector<std::pair<std::string, double>> values = pose.components();
        for (const std::pair<std::string, double> &value : values) {
            const auto it = fields_.find(value.first);
            if (it == fields_.end() || it->second == nullptr) continue;
            // 程序化设值不触发 editingFinished（键盘跟踪已关、也没人来敲）—— 于是不构成环。
            it->second->setValue(value.second);
        }
    } else {
        // ★ 票 07：没有骨可显示（没有会话 / 没选中骨）⇒ 七个框**一起**归零 ★
        //   为什么：`新建工程` 之后会话空了，面板不该还复述**上一次那根骨**的七个数
        //   （票 04 §7 登记的是时间轴那一半，面板这一半同一形状）。它们同时是**禁用**的
        //   （上面那一行按 pose.ok 设的），所以"这里现在没有数"这件事在控件上看得见。
        for (const PoseComponent &component : pose_components()) {
            const auto it = fields_.find(component.name);
            if (it != fields_.end() && it->second != nullptr) it->second->setValue(0.0);
        }
        if (pose_label_ != nullptr) {
            pose_label_->setText(QString::fromStdString(pose.problem.empty()
                                                           ? std::string("位姿读不出来")
                                                           : pose.problem));
        }
    }
    refreshing_ = false;   // ★ 票 09：刷新结束（之后人来敲框还是照常发命令）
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
    for (const PoseComponent &component : pose_components()) {
        const auto it = fields_.find(component.name);
        const double value = (it == fields_.end() || it->second == nullptr) ? 0.0 : it->second->value();
        live.values.push_back({component.name, value});
    }
    if (pose_label_ != nullptr) {
        live.pose_line = pose_label_->text().toStdString();
        live.problem = live.pose_line;
    }
    // "有骨可显示"这件事在控件上的**可见事实**是：数值框 enabled（refresh() 按 pose.ok 设的）。
    if (!fields_.empty()) {
        const auto first = fields_.begin();
        live.has_bone = first->second != nullptr && first->second->isEnabled();
    }
    return live;
}

}  // namespace gui
}  // namespace mmdm
