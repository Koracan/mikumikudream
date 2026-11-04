#include "gui/properties_panel.h"

#include "eval/camera_components.h"
#include "eval/math.h"
#include "eval/pose_components.h"
#include "session/app_session.h"
#include "gui/i18n.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QEvent>
#include <QtCore/QObject>
#include <QtCore/QString>
#include <QtGui/QFocusEvent>
#include <QtGui/QKeyEvent>
#include <QtWidgets/QCheckBox>
#include <QtWidgets/QDoubleSpinBox>
#include <QtWidgets/QLabel>
#include <QtWidgets/QLineEdit>
#include <QtWidgets/QSizepolicy>
#include <QtWidgets/QVBoxLayout>
#include <QtWidgets/QWidget>

#include <cerrno>
#include <cmath>
#include <cstdio>
#include <cstdlib>

namespace mmdm {
namespace gui {

namespace {

constexpr double kFieldLimit = 1.0e6;

std::string number_text(double value) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.9g", value);
    return std::string(buffer);
}

//  步进（| 与箭头键）与"用户打的字"是两件事：控件自己在回车 / 失焦那一下解文本也会改数，那不是一次步进。
class SteppedSpinBox : public QDoubleSpinBox {
  public:
    explicit SteppedSpinBox(QWidget *parent) : QDoubleSpinBox(parent) {}
    std::function<void(double)> stepped;
    void take_steps(int steps) { stepBy(steps); }

  protected:
    void stepBy(int steps) override {
        QDoubleSpinBox::stepBy(steps);
        if (stepped)
            stepped(value());
    }
};

}

std::string PropertiesPanel::field_object_name(const std::string &component) { return "mmdm_prop_" + component; }

namespace {

constexpr double kDegreesPerRadian = 180.0 / static_cast<double>(kPi);

const CameraComponentDecl *the_camera_declaration(const std::string &component) {
    const int slot = camera_component_slot(component);
    if (slot < 0)
        return nullptr;
    return &camera_component_decls()[static_cast<std::size_t>(slot)];
}

//  面板给人看的那一套（度、正的距离）与数据层那一套（弧度、负的距离）之间只有这一步换算，两个方向都走这里：
//  算子里一格都没有，这里也只有一处。
double converted(const CameraComponentDecl &component, double value, bool to_the_data_layer) {
    switch (component.component) {
    case CameraComponent::AngleX:
    case CameraComponent::AngleY:
    case CameraComponent::AngleZ:
        return to_the_data_layer ? value / kDegreesPerRadian : value * kDegreesPerRadian;
    case CameraComponent::Distance:
        return -value;
    default:
        return value;
    }
}

//  这一帧的取景里，那一格是哪个数（数据层的语言：弧度、负数、整数度、开关的一与零）。
double the_framing_number(const session::AppCameraFraming &framing, const CameraComponentDecl &component) {
    switch (component.component) {
    case CameraComponent::LookAtX:
        return static_cast<double>(framing.look_at.x);
    case CameraComponent::LookAtY:
        return static_cast<double>(framing.look_at.y);
    case CameraComponent::LookAtZ:
        return static_cast<double>(framing.look_at.z);
    case CameraComponent::AngleX:
        return static_cast<double>(framing.angle.x);
    case CameraComponent::AngleY:
        return static_cast<double>(framing.angle.y);
    case CameraComponent::AngleZ:
        return static_cast<double>(framing.angle.z);
    case CameraComponent::Distance:
        return static_cast<double>(framing.distance);
    case CameraComponent::Fov:
        return static_cast<double>(framing.fov_degrees);
    case CameraComponent::Perspective:
        return framing.perspective ? 1.0 : 0.0;
    }
    return 0.0;
}

//  一页藏起来时，它里面那一格拒绝时说的是会话事实（选择站在谁身上），不是某个控件此刻什么颜色。
std::string the_page_that_is_not_here(const std::string &component) {
    if (PropertiesPanel::is_camera_component(component))
        return "the scene camera is not what the selection stands on";
    if (component == PropertiesPanel::morph_field_component())
        return "a morph is not what the selection stands on";
    return "a bone is not what the selection stands on";
}

QVBoxLayout *the_section_layout(QWidget *section) {
    QVBoxLayout *layout = qobject_cast<QVBoxLayout *>(section->layout());
    if (layout == nullptr) {
        layout = new QVBoxLayout(section);
        layout->setContentsMargins(0, 0, 0, 0);
    }
    return layout;
}

} // namespace

bool PropertiesPanel::is_camera_component(const std::string &component) {
    return camera_component_slot(component) >= 0;
}

double PropertiesPanel::the_displayed_number(const std::string &component, double data_layer) const {
    const CameraComponentDecl *declaration = the_camera_declaration(component);
    return declaration == nullptr ? data_layer : converted(*declaration, data_layer, false);
}

double PropertiesPanel::the_data_layer_number(const std::string &component, double displayed) const {
    const CameraComponentDecl *declaration = the_camera_declaration(component);
    return declaration == nullptr ? displayed : converted(*declaration, displayed, true);
}

PropertiesPanel::PropertiesPanel(QWidget *body) : QObject(nullptr), body_(body) {
    if (body_ == nullptr)
        return;
    QVBoxLayout *layout = new QVBoxLayout(body_);
    body->setMinimumWidth(minimum_width());
    state_label_ = new QLabel(body_);
    state_label_->setObjectName(QString::fromUtf8(state_label_object_name()));
    state_label_->setAlignment(Qt::AlignTop | Qt::AlignLeft);
    state_label_->setWordWrap(true);
    state_label_->setTextFormat(Qt::PlainText);
    state_label_->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
    layout->addWidget(state_label_);

    problem_label_ = new QLabel(body_);
    problem_label_->setObjectName(QString::fromUtf8(problem_label_object_name()));
    problem_label_->setAlignment(Qt::AlignTop | Qt::AlignLeft);
    problem_label_->setWordWrap(true);
    problem_label_->setTextFormat(Qt::PlainText);
    problem_label_->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
    layout->addWidget(problem_label_);

    bone_section_ = new QWidget(body_);
    bone_section_->setObjectName(QString::fromUtf8(bone_section_object_name()));
    QVBoxLayout *bone_layout = new QVBoxLayout(bone_section_);
    bone_layout->setContentsMargins(0, 0, 0, 0);
    layout->addWidget(bone_section_);

    pose_label_ = new QLabel(bone_section_);
    pose_label_->setObjectName(QString::fromUtf8("mmdm_prop_pose_line"));
    pose_label_->setAlignment(Qt::AlignTop | Qt::AlignLeft);
    pose_label_->setWordWrap(true);
    pose_label_->setTextFormat(Qt::PlainText);
    pose_label_->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
    bone_layout->addWidget(pose_label_);

    transform_section_ = new QWidget(bone_section_);
    transform_section_->setObjectName(QString::fromUtf8(transform_section_object_name()));
    bone_layout->addWidget(transform_section_);

    morph_section_ = new QWidget(body_);
    morph_section_->setObjectName(QString::fromUtf8(morph_section_object_name()));
    layout->addWidget(morph_section_);

    camera_section_ = new QWidget(body_);
    camera_section_->setObjectName(QString::fromUtf8(camera_section_object_name()));
    layout->addWidget(camera_section_);

    build_fields(transform_section_);
    build_morph_field(morph_section_);
    build_camera_fields(camera_section_);
    layout->addStretch(1);
    //   一页都没有主语时面板上只剩那几格标题：建的时候不先藏起来，第一帧刷新之前会先亮一下空页。
    bone_section_->setVisible(false);
    transform_section_->setVisible(false);
    morph_section_->setVisible(false);
    camera_section_->setVisible(false);
}

PropertiesPanel::~PropertiesPanel() {
    for (auto &entry : fields_) {
        if (SteppedSpinBox *box = static_cast<SteppedSpinBox *>(entry.second))
            box->stepped = std::function<void(double)>();
    }
}

void PropertiesPanel::build_fields(QWidget *body) {
    for (const PoseComponentDecl &component : pose_component_decls()) {
        QLabel *label = new QLabel(i18n::tr(std::string("prop.component.") + component.name), body);
        label->setObjectName(QString::fromUtf8(("mmdm_prop_label_" + std::string(component.name)).c_str()));
        label->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
        SteppedSpinBox *box = new SteppedSpinBox(body);
        box->setObjectName(QString::fromUtf8(field_object_name(component.name).c_str()));
        box->setRange(-kFieldLimit, kFieldLimit);
        box->setDecimals(6);
        box->setSingleStep(0.1);
        box->setKeyboardTracking(false);
        const std::string name = component.name;
        QObject::connect(box, &QDoubleSpinBox::editingFinished, this, [this, name]() { finished(name); });
        //  步进改的是这一格的数：它同样是一拍预览，落笔仍在回车 / 失焦那一下。
        box->stepped = [this, name](double value) { stepped(name, value); };
        if (QLineEdit *edit = box->findChild<QLineEdit *>()) {
            //  这一格要接住"不是数字"的那一下：控件自己的校验器会当场把它改回数字，判词就没有人看得见了。
            edit->setValidator(nullptr);
            QObject::connect(edit, &QLineEdit::textEdited, this,
                             [this, name](const QString &text) { typed(name, text); });
        }
        QVBoxLayout *layout = the_section_layout(body);
        layout->addWidget(label);
        layout->addWidget(box);
        fields_[name] = box;
        typed_[name] = std::string();
        shown_[name] = 0.0;
        dirty_[name] = false;
        ++field_count_;
    }
}

//   形态那一格：与骨那七格走同一条路（打字出候选、回车落笔、失焦与 Esc 与步进都在同一处），只是它的
//   主语是选中的那一条形态，数的范围是 [0, 1]（越界的拒绝由会话点名）。
void PropertiesPanel::build_morph_field(QWidget *body) {
    const std::string component = morph_field_component();
    morph_label_ = new QLabel(i18n::tr("prop.component.morph"), body);
    morph_label_->setObjectName(QString::fromUtf8(("mmdm_prop_label_" + component).c_str()));
    morph_label_->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
    SteppedSpinBox *box = new SteppedSpinBox(body);
    box->setObjectName(QString::fromUtf8(field_object_name(component).c_str()));
    box->setRange(0.0, 1.0);
    box->setDecimals(6);
    box->setSingleStep(0.1);
    box->setKeyboardTracking(false);
    box->setEnabled(false);
    QObject::connect(box, &QDoubleSpinBox::editingFinished, this, [this, component]() { finished(component); });
    box->stepped = [this, component](double value) { stepped(component, value); };
    if (QLineEdit *edit = box->findChild<QLineEdit *>()) {
        edit->setValidator(nullptr);
        QObject::connect(edit, &QLineEdit::textEdited, this,
                         [this, component](const QString &text) { typed(component, text); });
    }
    QVBoxLayout *layout = the_section_layout(body);
    layout->addWidget(morph_label_);
    layout->addWidget(box);
    fields_[component] = box;
    typed_[component] = std::string();
    shown_[component] = 0.0;
    dirty_[component] = false;
    ++field_count_;
}

//   相机那一页：一张标签（这一帧、这一份镜头来源、透视那一位）加九格数。它们与骨那七格走同一条路
//   （打字出候选、回车落笔、失焦与步进也都在同一处），只是这一页的主语是场景相机这一帧的取景。
void PropertiesPanel::build_camera_fields(QWidget *body) {
    camera_label_ = new QLabel(i18n::tr("prop.camera_line"), body);
    camera_label_->setObjectName(QString::fromUtf8("mmdm_prop_camera_line"));
    camera_label_->setAlignment(Qt::AlignTop | Qt::AlignLeft);
    camera_label_->setWordWrap(true);
    camera_label_->setTextFormat(Qt::PlainText);
    camera_label_->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
    QVBoxLayout *layout = the_section_layout(body);
    layout->addWidget(camera_label_);
    for (const CameraComponentDecl &component : camera_component_decls()) {
        const std::string name = component.name;
        QLabel *label = new QLabel(i18n::tr(std::string("prop.") + name), body);
        label->setObjectName(QString::fromUtf8(("mmdm_prop_label_" + name).c_str()));
        label->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
        if (component.component == CameraComponent::Perspective) {
            camera_perspective_ = new QCheckBox(body);
            camera_perspective_->setObjectName(QString::fromUtf8(field_object_name(name).c_str()));
            layout->addWidget(label);
            layout->addWidget(camera_perspective_);
            QObject::connect(camera_perspective_, &QCheckBox::clicked, this,
                             [this, name](bool checked) { switched(name, checked); });
            typed_[name] = std::string();
            shown_[name] = 0.0;
            dirty_[name] = false;
            ++field_count_;
            continue;
        }
        SteppedSpinBox *box = new SteppedSpinBox(body);
        box->setObjectName(QString::fromUtf8(field_object_name(name).c_str()));
        box->setRange(-kFieldLimit, kFieldLimit);
        box->setDecimals(6);
        box->setSingleStep(0.1);
        box->setKeyboardTracking(false);
        QObject::connect(box, &QDoubleSpinBox::editingFinished, this, [this, name]() { finished(name); });
        box->stepped = [this, name](double value) { stepped(name, value); };
        if (QLineEdit *edit = box->findChild<QLineEdit *>()) {
            edit->setValidator(nullptr);
            QObject::connect(edit, &QLineEdit::textEdited, this,
                             [this, name](const QString &text) { typed(name, text); });
        }
        layout->addWidget(label);
        layout->addWidget(box);
        fields_[name] = box;
        typed_[name] = std::string();
        shown_[name] = 0.0;
        dirty_[name] = false;
        ++field_count_;
    }
}

void PropertiesPanel::switched(const std::string &component, bool checked) {
    if (refreshing_)
        return;
    active_ = component;
    std::string why;
    const bool ok = commit_ && commit_(component, checked ? 1.0 : 0.0, &why);
    active_.clear();
    if (!ok) {
        //  这一位没有被写下去：控件自己也翻回去（一次被拒绝的调用不刷新控件，它不该停在用户翻的那一边）。
        if (camera_perspective_ != nullptr)
            camera_perspective_->setChecked(!checked);
        set_problem(why.empty() ? ("the switch cell '" + component + "' refused this press and wrote nothing") : why);
        return;
    }
    set_problem(std::string());
}

QDoubleSpinBox *the_box(std::map<std::string, QDoubleSpinBox *> &fields, const std::string &component) {
    const auto it = fields.find(component);
    return it == fields.end() ? nullptr : it->second;
}

bool PropertiesPanel::parse(const std::string &component, const std::string &text, double *value,
                            std::string *problem) const {
    const std::string what = "the properties field '" + component + "' with the text '" + text + "'";
    const auto miss = [&problem, &what](const std::string &why) {
        if (problem != nullptr)
            *problem = what + ": " + why +
                       " - NOTHING was written (no key, no undo entry), and the picture is back"
                       " on the number this frame has";
        return false;
    };
    if (text.empty())
        return miss("the field is empty, and an empty field is not a number");
    errno = 0;
    char *end = nullptr;
    const double parsed = std::strtod(text.c_str(), &end);
    if (end == nullptr || end == text.c_str() || *end != '\0' || !std::isfinite(parsed))
        return miss("that is not a number");
    if (parsed < -kFieldLimit || parsed > kFieldLimit)
        return miss("that is outside the range this field accepts (" + number_text(-kFieldLimit) + " .. " +
                    number_text(kFieldLimit) + ")");
    if (value != nullptr)
        *value = parsed;
    return true;
}

void PropertiesPanel::typed(const std::string &component, const QString &text) {
    if (refreshing_)
        return;
    typed_[component] = text.toStdString();
    dirty_[component] = true;
    double value = 0.0;
    if (!parse(component, typed_[component], &value, nullptr)) {
        //  打到一半的 "-" / "1e" 不是一次拒绝：预览停在上一格，落笔那一下才点名。
        return;
    }
    if (!preview_)
        return;
    //  这一格归用户：预览那一下会在它自己里面把这个窗口的面板刷新一遍（每一条算子之后刷新一次），所以"正在
    //  打字的这一格不抢"必须在问预览之前就成立 —— 否则预览折算出来的数会把用户打的那串字换掉，回车落下的
    //  就不是他打的数。预览被拒绝时这一格交还给刷新。
    active_ = component;
    std::string why;
    if (!preview_(component, the_data_layer_number(component, value), &why)) {
        set_problem(why);
        active_.clear();
        return;
    }
    set_problem(std::string());
}

void PropertiesPanel::stepped(const std::string &component, double value) {
    if (refreshing_)
        return;
    typed_[component] = number_text(value);
    dirty_[component] = true;
    if (!preview_)
        return;
    active_ = component;
    std::string why;
    if (!preview_(component, the_data_layer_number(component, value), &why)) {
        set_problem(why);
        active_.clear();
        return;
    }
    set_problem(std::string());
}

void PropertiesPanel::finished(const std::string &component) {
    if (refreshing_)
        return;
    if (!dirty_[component])
        return; // 回车与失焦是同一个出口：这一次编辑只落一笔，第二个信号不再写一次
    double value = 0.0;
    std::string why;
    if (!parse(component, typed_[component], &value, &why)) {
        dirty_[component] = false;
        active_.clear();
        if (cancel_)
            cancel_();
        restore_the_field(component);
        set_problem(why);
        return;
    }
    dirty_[component] = false;
    //  落笔之前这一格不再"拿着"候选姿态：写回缝读的是编辑数据，画面由这一次事务自己交出去。
    active_.clear();
    if (commit_) {
        std::string problem;
        if (!commit_(component, the_data_layer_number(component, value), &problem)) {
            restore_the_field(component);
            set_problem(problem);
            return;
        }
    }
    set_problem(std::string());
}

void PropertiesPanel::restore_the_field(const std::string &component) {
    QDoubleSpinBox *box = the_box(fields_, component);
    if (box == nullptr)
        return;
    const auto shown = shown_.find(component);
    const double value = shown == shown_.end() ? 0.0 : shown->second;
    refreshing_ = true;
    box->setValue(value);
    refreshing_ = false;
    typed_[component] = box->text().toStdString();
}

void PropertiesPanel::set_problem(const std::string &problem) {
    problem_ = problem;
    if (problem_label_ == nullptr)
        return;
    problem_label_->setText(QString::fromStdString(problem));
}

bool PropertiesPanel::the_cell_is_closed(const std::string &component, std::string *problem) {
    //   只有"这根骨自己说这一门手势不成立"才在这里拒绝。面板还没拿到这一帧的数时那几格也是灰的，但那是
    //   "还没算"，不是"做不到"：那一下仍旧交给会话，由会话自己算、自己答（无头驱动因此不被一次刷新挡掉）。
    if (!pose_ok_)
        return false;
    const auto it = closed_.find(component);
    if (it == closed_.end() || it->second.empty())
        return false;
    const std::string said =
        "the properties field '" + component + "' of " + it->second + " - this cell is closed, so NOTHING was written";
    set_problem(said);
    if (problem != nullptr)
        *problem = said;
    return true;
}

QWidget *PropertiesPanel::the_section_of(const std::string &component) const {
    if (is_camera_component(component))
        return camera_section_;
    if (component == morph_field_component())
        return morph_section_;
    return transform_section_;
}

bool PropertiesPanel::the_field_is_off_the_panel(const std::string &component, std::string *problem) {
    QWidget *section = the_section_of(component);
    if (section == nullptr || !section->isHidden())
        return false;
    const std::string said = "the properties field '" + component + "': " + the_page_that_is_not_here(component) +
                             ", so NOTHING was written";
    set_problem(said);
    if (problem != nullptr)
        *problem = said;
    return true;
}

bool PropertiesPanel::type_into(const std::string &component, const std::string &text, std::string *problem) {
    QDoubleSpinBox *box = the_box(fields_, component);
    QLineEdit *edit = box == nullptr ? nullptr : box->findChild<QLineEdit *>();
    const auto miss = [problem, &component](const std::string &why) {
        if (problem != nullptr)
            *problem = "the properties field '" + component + "': " + why;
        return false;
    };
    if (box == nullptr)
        return miss("this panel has no such field (only " + pose_component_names_text(" / ") + ")");
    if (edit == nullptr)
        return miss("the field holds no text input, so there is nowhere to type");
    if (the_field_is_off_the_panel(component, problem))
        return false;
    if (the_cell_is_closed(component, problem))
        return false;
    //  这条路口不碰焦点：焦点是窗口前台的事（一扇不在前台的窗口会因为别人的窗口抢走前台账而收到离开事件），
    //  而这里要的是"这一格现在拿着这些字"，它由控件自己的编辑信号给。
    edit->selectAll();
    edit->insert(QString::fromStdString(text));
    if (!problem_.empty()) {
        if (problem != nullptr)
            *problem = problem_;
        return false;
    }
    return true;
}

bool PropertiesPanel::commit(const std::string &component, std::string *problem) {
    QDoubleSpinBox *box = the_box(fields_, component);
    QLineEdit *edit = box == nullptr ? nullptr : box->findChild<QLineEdit *>();
    if (box == nullptr || edit == nullptr) {
        if (problem != nullptr)
            *problem = "the properties field '" + component + "' does not exist in this panel";
        return false;
    }
    if (the_field_is_off_the_panel(component, problem))
        return false;
    if (the_cell_is_closed(component, problem))
        return false;
    //  落笔那一下是"在这一格里按回车"，所以键盘先得在这一格上：焦点在别处时窗口会先把回车收下（它现在在
    //  键位表里，属于手势那几行），这一格根本收不到那一下 —— 那就不是用户走的那一条路了。
    box->setFocus(Qt::OtherFocusReason);
    QKeyEvent press(QEvent::KeyPress, Qt::Key_Return, Qt::NoModifier);
    QCoreApplication::sendEvent(edit, &press);
    if (!problem_.empty()) {
        if (problem != nullptr)
            *problem = problem_;
        return false;
    }
    return true;
}

bool PropertiesPanel::blur(const std::string &component, std::string *problem) {
    QDoubleSpinBox *box = the_box(fields_, component);
    QLineEdit *edit = box == nullptr ? nullptr : box->findChild<QLineEdit *>();
    if (box == nullptr || edit == nullptr) {
        if (problem != nullptr)
            *problem = "the properties field '" + component + "' does not exist in this panel";
        return false;
    }
    if (the_field_is_off_the_panel(component, problem))
        return false;
    if (the_cell_is_closed(component, problem))
        return false;
    //  焦点离开这一格：真的那一下由 Qt 交给握着焦点的那一格，这里把同一个离开事件交给控件自己 —— 同一个槽。
    QFocusEvent leave(QEvent::FocusOut, Qt::OtherFocusReason);
    QCoreApplication::sendEvent(box, &leave);
    if (!problem_.empty()) {
        if (problem != nullptr)
            *problem = problem_;
        return false;
    }
    return true;
}

bool PropertiesPanel::cancel(const std::string &component, std::string *problem) {
    if (the_box(fields_, component) == nullptr) {
        if (problem != nullptr)
            *problem = "the properties field '" + component + "' does not exist in this panel";
        return false;
    }
    if (the_field_is_off_the_panel(component, problem))
        return false;
    active_.clear();
    dirty_[component] = false;
    if (cancel_)
        cancel_();
    restore_the_field(component);
    set_problem(std::string());
    return true;
}

bool PropertiesPanel::toggle(const std::string &component, std::string *problem) {
    const CameraComponentDecl *declaration = the_camera_declaration(component);
    if (declaration == nullptr || declaration->component != CameraComponent::Perspective ||
        camera_perspective_ == nullptr) {
        if (problem != nullptr)
            *problem = "the properties field '" + component +
                       "' is not a switch cell (the only one this panel has is"
                       " the camera's perspective)";
        return false;
    }
    if (the_field_is_off_the_panel(component, problem))
        return false;
    //  与用户真的点一下同一条路：控件自己先翻过来，再把这一位落笔。
    camera_perspective_->click();
    if (!problem_.empty()) {
        if (problem != nullptr)
            *problem = problem_;
        return false;
    }
    return true;
}

bool PropertiesPanel::step(const std::string &component, int steps, std::string *problem) {
    QDoubleSpinBox *box = the_box(fields_, component);
    if (box == nullptr) {
        if (problem != nullptr)
            *problem = "the properties field '" + component + "' does not exist in this panel";
        return false;
    }
    if (the_field_is_off_the_panel(component, problem))
        return false;
    if (the_cell_is_closed(component, problem))
        return false;
    static_cast<SteppedSpinBox *>(box)->take_steps(steps);
    if (!problem_.empty()) {
        if (problem != nullptr)
            *problem = problem_;
        return false;
    }
    return true;
}

std::string PropertiesPanel::field_text(const std::string &component) const {
    const auto it = fields_.find(component);
    if (it == fields_.end() || it->second == nullptr)
        return std::string();
    const QLineEdit *edit = it->second->findChild<QLineEdit *>();
    return edit == nullptr ? std::string() : edit->text().toStdString();
}

bool PropertiesPanel::commit_field(const std::string &component, double value) {
    QDoubleSpinBox *box = the_box(fields_, component);
    if (box == nullptr)
        return false;
    refreshing_ = true;
    box->setValue(value);
    refreshing_ = false;
    typed_[component] = number_text(value);
    dirty_[component] = true;
    finished(component);
    return true;
}

void PropertiesPanel::refresh(session::AppSession &session) {
    refreshing_ = true;
    const session::AppState state = session.state();
    if (state_label_ != nullptr) {
        QString text;
        if (!state.has_session) {
            text = i18n::tr("prop.no_session");
        } else {
            const QString selected = state.selected_bone >= 0
                                         ? i18n::tr("prop.selected_bone")
                                               .arg(state.selected_bone)
                                               .arg(QString::fromStdString(state.selected_bone_name))
                                         : i18n::tr("prop.no_bone");
            //   这两个格子的值是当前那一份模型：场景里没有模型时它说"没有"，不是一份叫 '' 的模型、也不是 0
            //   （0 是"有一份模型，它一根骨都没有"）。
            QString model_cell = QString::fromStdString(state.model_name);
            QString bones_cell = QString::number(static_cast<qulonglong>(state.bones));
            if (!state.has_model) {
                model_cell = i18n::tr("prop.none");
                bones_cell = i18n::tr("prop.none");
            }
            text = i18n::tr("prop.state.model").arg(model_cell) + QChar('\n') +
                   i18n::tr("prop.state.frame").arg(state.frame).arg(state.end_frame).arg(state.load_end_frame) +
                   QChar('\n') +
                   i18n::tr("prop.state.undo")
                       .arg(static_cast<qulonglong>(state.undo_cursor))
                       .arg(static_cast<qulonglong>(state.undo_depth))
                       .arg(selected) +
                   QChar('\n') + i18n::tr("prop.state.bones").arg(bones_cell);
        }
        state_label_->setText(text);
    }
    //   这里走"只读已经算好的姿势"：刷新控件不许把世界推一帧（缝里那一步就是它）。
    const session::AppPose pose = session.pose_if_computed();
    //   选中哪根骨不靠求值：会话自己那条读数就够，所以未算的那一帧里骨骼那几格照样跟上。
    const int next_frame = pose.frame >= 0 ? pose.frame : state.frame;
    if (state.selected_bone != shown_bone_ || next_frame != shown_frame_) {
        //  换帧 / 换骨：会话已经把候选姿态清掉了，这一格不再拿着它，光标里的字也不再算一次编辑。
        active_.clear();
        for (auto &dirty : dirty_)
            dirty.second = false;
    }
    shown_bone_ = state.selected_bone;
    shown_bone_name_ = state.selected_bone_name;
    shown_frame_ = next_frame;
    //   相机那一页：选中场景相机时它显示这一帧的取景（同一台相机装配与拾取读的那一台）。
    const session::AppCameraFraming framing = session.camera_framing();
    shown_camera_ = framing.selected;
    if (camera_label_ != nullptr) {
        camera_label_->setText(
            framing.selected
                ? i18n::tr("prop.camera_line")
                      .arg(framing.frame)
                      .arg(QString::fromStdString(framing.source.empty() ? std::string("-") : framing.source))
                      .arg(framing.perspective ? i18n::tr("prop.camera.perspective_on")
                                               : i18n::tr("prop.camera.perspective_off"))
                : QString());
    }
    if (camera_perspective_ != nullptr)
        camera_perspective_->setChecked(framing.selected && framing.perspective);
    //  相机那一页与骨那七格同一条路：正在打字的那一格归用户，刷新不抢它的字。
    for (const CameraComponentDecl &component : camera_component_decls()) {
        const std::string name = component.name;
        if (component.component == CameraComponent::Perspective)
            continue;
        QDoubleSpinBox *box = the_box(fields_, name);
        if (box == nullptr)
            continue;
        const double value =
            framing.selected ? the_displayed_number(name, the_framing_number(framing, component)) : 0.0;
        shown_[name] = value;
        if (name == active_)
            continue;
        box->setValue(value);
        typed_[name] = number_text(value);
    }
    //   形态那一格：选中的是哪一条、它这一帧的权重是多少都由会话回答（与画面读的是同一份求值）。
    const session::AppMorphWeight morph = session.morph_weight();
    const std::string morph_component = morph_field_component();
    if (morph.morph != shown_morph_) {
        //   换形态：这一格不再拿着上一条形态的候选，光标里的字也不再算一次编辑。
        if (active_ == morph_component)
            active_.clear();
        dirty_[morph_component] = false;
        shown_morph_ = morph.morph;
    }
    if (morph_label_ != nullptr) {
        morph_label_->setText(
            i18n::tr("prop.component.morph").arg(QString::fromStdString(morph.morph.empty() ? "-" : morph.morph)));
    }
    if (QDoubleSpinBox *morph_box = the_box(fields_, morph_component)) {
        morph_box->setEnabled(morph.ok);
        if (morph.ok && active_ != morph_component) {
            shown_[morph_component] = morph.weight;
            morph_box->setValue(morph.weight);
            typed_[morph_component] = morph_box->text().toStdString();
        }
    }
    //  三页各自要不要摆在面板上：主语由会话回答，页跟着它走。没有主语的那一页整页收起来，标题一起走。
    const bool bone_page = state.selected_bone >= 0;
    const bool morph_page = morph.selected;
    const bool camera_page = framing.selected;
    if (bone_section_ != nullptr)
        bone_section_->setVisible(bone_page);
    if (transform_section_ != nullptr)
        transform_section_->setVisible(bone_page);
    if (morph_section_ != nullptr)
        morph_section_->setVisible(morph_page);
    if (camera_section_ != nullptr)
        camera_section_->setVisible(camera_page);
    pose_ok_ = pose.ok;
    //  一格的开合读的就是这一门手势成不成立：位置三格读"能平移"、旋转四格读"能旋转"（与按 g / r 那条手势
    //  同一个判定）。关掉的那一格的说明也在这里现算，于是答案与开关读的是同一句话。
    for (const PoseComponentDecl &component : pose_component_decls()) {
        const auto it = fields_.find(component.name);
        if (it == fields_.end() || it->second == nullptr)
            continue;
        const bool open = pose.ok && (component.rotation ? pose.can_rotate : pose.can_translate);
        it->second->setEnabled(open);
        if (open) {
            closed_[component.name].clear();
        } else if (pose.ok) {
            closed_[component.name] = "bone #" + std::to_string(pose.bone) + " '" + pose.bone_name +
                                      "': this bone's own bits say it cannot be " +
                                      (component.rotation ? "rotated" : "moved");
        } else {
            //  还没拿到这一帧的数：格子是灰的，但不是这根骨说做不到（见 the_cell_is_closed）。
            closed_[component.name].clear();
        }
    }
    if (pose.ok) {
        const QString line =
            i18n::tr("prop.pose_line").arg(pose.bone).arg(QString::fromStdString(pose.bone_name)).arg(pose.frame);
        if (pose_label_ != nullptr)
            pose_label_->setText(line);
        const std::vector<std::pair<std::string, double>> values = pose.components();
        for (const std::pair<std::string, double> &value : values) {
            const auto it = fields_.find(value.first);
            if (it == fields_.end() || it->second == nullptr)
                continue;
            shown_[value.first] = value.second;
            if (value.first == active_)
                continue; // 正在打字的这一格归用户：刷新不抢它的字
            it->second->setValue(value.second);
            typed_[value.first] = it->second->text().toStdString();
        }
    } else {
        for (const PoseComponentDecl &component : pose_component_decls()) {
            const auto it = fields_.find(component.name);
            if (it != fields_.end() && it->second != nullptr) {
                if (component.name == active_)
                    continue;
                it->second->setValue(0.0);
                shown_[component.name] = 0.0;
                typed_[component.name] = it->second->text().toStdString();
            }
        }
        if (pose_label_ != nullptr) {
            pose_label_->setText(pose.problem.empty() ? i18n::tr("prop.pose_unreadable")
                                                      : QString::fromStdString(pose.problem));
        }
    }
    refreshing_ = false;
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
        double reported = value;
        double parsed = 0.0;
        if (component.name == active_) {
            const auto typed = typed_.find(component.name);
            if (typed != typed_.end() && parse(component.name, typed->second, &parsed, nullptr))
                reported = parsed;
        }
        live.values.push_back({component.name, reported});
        live.enabled.push_back(it != fields_.end() && it->second != nullptr && it->second->isEnabled());
    }
    if (pose_label_ != nullptr)
        live.pose_line = pose_label_->text().toStdString();
    live.problem = problem_;
    //   一页在不在面板上读它自己那个容器：与"这一格有没有数"（has_bone 那几格）是两件事。
    live.visible.bone = bone_section_ != nullptr && bone_section_->isVisible();
    live.visible.transform = transform_section_ != nullptr && transform_section_->isVisible();
    live.visible.morph = morph_section_ != nullptr && morph_section_->isVisible();
    live.visible.camera = camera_section_ != nullptr && camera_section_->isVisible();
    //   "骨那七格现在有没有数"读的是姿势那一格（有没有一根骨、这一帧算过没有），不读某一格的开关：
    //   一根只能转的骨没有关闭它的那七格里的数。
    live.has_bone = pose_ok_;
    live.has_camera = shown_camera_;
    //  相机那一页读它手上那些控件（与骨那七格读同一条路：读数说的是控件此刻拿着什么）。
    for (const CameraComponentDecl &component : camera_component_decls()) {
        const std::string name = component.name;
        if (component.component == CameraComponent::Perspective)
            continue;
        const auto it = fields_.find(name);
        double value = (it == fields_.end() || it->second == nullptr) ? 0.0 : it->second->value();
        const auto typed = typed_.find(name);
        double parsed = 0.0;
        if (name == active_ && typed != typed_.end() && parse(name, typed->second, &parsed, nullptr))
            value = parsed;
        live.camera_values.push_back({name, value});
    }
    live.camera_perspective = camera_perspective_ != nullptr && camera_perspective_->isChecked();
    if (camera_label_ != nullptr)
        live.camera_line = camera_label_->text().toStdString();
    live.morph = shown_morph_;
    const auto morph_box = fields_.find(morph_field_component());
    if (morph_box != fields_.end() && morph_box->second != nullptr) {
        live.has_morph = morph_box->second->isEnabled();
        live.morph_weight = morph_box->second->value();
        const auto typed = typed_.find(morph_field_component());
        double parsed = 0.0;
        if (active_ == morph_field_component() && typed != typed_.end() &&
            parse(morph_field_component(), typed->second, &parsed, nullptr))
            live.morph_weight = parsed;
    }
    return live;
}

}
}
