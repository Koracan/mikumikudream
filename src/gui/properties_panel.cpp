#include "gui/properties_panel.h"

#include "gui/language.h"
#include "gui/reading_text.h"

#include "core/math.h"

#include <QtCore/QString>
#include <QtWidgets/QCheckBox>
#include <QtWidgets/QDoubleSpinBox>
#include <QtWidgets/QLabel>
#include <QtWidgets/QLineEdit>
#include <QtWidgets/QSizePolicy>
#include <QtWidgets/QVBoxLayout>

#include <cstdlib>
#include <utility>

namespace mmdm {
namespace gui {
namespace {

const char *const kThePoseComponents[] = {"px", "py", "pz", "rx", "ry", "rz", "rw"};
const char *const kTheCameraComponents[] = {"camera_look_at_x", "camera_look_at_y", "camera_look_at_z",
                                            "camera_angle_x",   "camera_angle_y",   "camera_angle_z",
                                            "camera_distance",  "camera_fov"};

constexpr double kDegreesPerRadian = 180.0 / static_cast<double>(kPi);

//   Six decimals is the precision a cell shows: a bone's quaternion moves in the fourth place, so a shorter cell would
//   print the change away and the number would look as if the edit had not landed.
constexpr int kFieldDecimals = 6;
constexpr double kFieldLimit = 1.0e6;

double a_number(const std::string &text) {
    if (text.empty())
        return 0.0;
    return std::strtod(text.c_str(), nullptr);
}

//   The one conversion between the number a person reads and the number the data layer stores: an angle is stored in
//   radians and a camera distance is stored negated, because the data layer counts that distance towards its look-at
//   point. Nothing on the other side of the door converts anything, so this is the one place those two cells are told
//   apart from the other numbers of the same panel.
double as_shown(const std::string &component, double stored) {
    if (component == "camera_distance")
        return -stored;
    if (component.rfind("camera_angle_", 0) == 0)
        return stored * kDegreesPerRadian;
    return stored;
}

bool is_a_rotation(const std::string &component) {
    return component == "rx" || component == "ry" || component == "rz" || component == "rw";
}

}

const std::vector<std::string> &PropertiesPanel::the_components() {
    static const std::vector<std::string> names = [] {
        std::vector<std::string> out;
        for (const char *one : kThePoseComponents)
            out.push_back(one);
        out.push_back(the_morph_component());
        for (const char *one : kTheCameraComponents)
            out.push_back(one);
        out.push_back("camera_perspective");
        return out;
    }();
    return names;
}

std::string PropertiesPanel::the_field_object_name(const std::string &component) { return "mmdm_prop_" + component; }

bool PropertiesPanel::is_a_camera_component(const std::string &component) { return component.rfind("camera_", 0) == 0; }

double PropertiesPanel::as_stored(const std::string &component, double shown) {
    if (component == "camera_distance")
        return -shown;
    if (component.rfind("camera_angle_", 0) == 0)
        return shown / kDegreesPerRadian;
    return shown;
}

//   A turn of 360 degrees is the same turn: the fold takes any angle to the one spelling inside [-180, 180], leaving an
//   angle that is already spelled inside the range alone, so a hand that types 180 reads 180 back.
double PropertiesPanel::the_angle_folded(double degrees) {
    if (!(std::fabs(degrees) > 180.0))
        return degrees;
    double folded = std::fmod(degrees + 180.0, 360.0);
    if (folded < 0.0)
        folded += 360.0;
    return folded - 180.0;
}

std::string PropertiesPanel::the_morph_component() { return "morph"; }

PropertiesPanel::PropertiesPanel(QWidget *body) : body_(body) {
    if (body_ == nullptr)
        return;
    body_->setObjectName(QString::fromUtf8(body_object_name()));
    body_->setMinimumWidth(minimum_width());
    QVBoxLayout *column = new QVBoxLayout(body_);
    column->setContentsMargins(6, 4, 6, 4);
    column->setSpacing(4);

    state_label_ = new QLabel(body_);
    state_label_->setObjectName(QString::fromUtf8(state_label_name()));
    state_label_->setWordWrap(true);
    state_label_->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
    state_label_->setTextFormat(Qt::PlainText);
    column->addWidget(state_label_);

    //   The sentence a field's call refused with stands above the pages, because the page it was typed on is hidden in
    //   the very case a refusal comes from (no camera, no morph, no model) and would carry the sentence off with it.
    problem_label_ = new QLabel(body_);
    problem_label_->setObjectName(QString::fromUtf8("mmdm_prop_problem_line"));
    problem_label_->setWordWrap(true);
    problem_label_->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
    problem_label_->setTextFormat(Qt::PlainText);
    problem_label_->setVisible(false);
    column->addWidget(problem_label_);

    build_the_bone_page(column);
    build_the_transform_page(column);
    build_the_morph_page(column);
    build_the_camera_page(column);
    column->addStretch(1);
    //   A page nobody's selection stands on is not on the panel at all, so a fresh panel starts with all four closed:
    //   the first refresh is what decides which one opens.
    bone_page_->setVisible(false);
    transform_page_->setVisible(false);
    morph_page_->setVisible(false);
    camera_page_->setVisible(false);
    retranslate();
}

void PropertiesPanel::build_the_bone_page(QVBoxLayout *column) {
    bone_page_ = new QWidget(body_);
    bone_page_->setObjectName(QString::fromUtf8(bone_page_name()));
    QVBoxLayout *page = new QVBoxLayout(bone_page_);
    page->setContentsMargins(0, 0, 0, 0);
    page->setSpacing(4);
    pose_label_ = new QLabel(bone_page_);
    pose_label_->setObjectName(QString::fromUtf8(pose_label_name()));
    pose_label_->setWordWrap(true);
    pose_label_->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
    pose_label_->setTextFormat(Qt::PlainText);
    page->addWidget(pose_label_);
    column->addWidget(bone_page_);
}

//   One cell of the panel, laid out the way the old one was: the label takes a line of its own and the box takes the whole
//   width under it, so a number has room for its six decimals and the step arrows sit on the box's right edge.
QDoubleSpinBox *PropertiesPanel::make_a_field(QWidget *parent, const std::string &component, double low, double high) {
    QDoubleSpinBox *box = new QDoubleSpinBox(parent);
    box->setObjectName(QString::fromUtf8(the_field_object_name(component).c_str()));
    box->setDecimals(kFieldDecimals);
    box->setSingleStep(0.1);
    box->setRange(low, high);
    box->setKeyboardTracking(false);
    box->setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Fixed);
    if (QLineEdit *edit = box->findChild<QLineEdit *>()) {
        //   A cell has to be able to hold what is not a number: the box's own validator would rewrite the text on the
        //   spot, and the session's refusal would never be read.
        edit->setValidator(nullptr);
        QObject::connect(edit, &QLineEdit::textEdited, body_, [this, component](const QString &) {
            std::string problem;
            preview(component, a_number(field_text(component)), &problem);
        });
    }
    fields_.push_back(box);
    return box;
}

QDoubleSpinBox *PropertiesPanel::the_field(const std::string &component) const {
    if (component == the_morph_component())
        return morph_field_;
    for (QDoubleSpinBox *field : fields_) {
        if (field->objectName().toStdString() == the_field_object_name(component))
            return field;
    }
    return nullptr;
}

//   A refresh runs while a hand may be typing in one of these cells: the cell that holds the keyboard keeps the words
//   the hand put there, and takes the number on the refresh after the keyboard has left it.
void PropertiesPanel::show_a_number(const std::string &component, double value) {
    QDoubleSpinBox *box = the_field(component);
    if (box == nullptr || the_box_holds_the_keyboard(box))
        return;
    box->setValue(value);
}

//   The four rotation cells are one number, so the refresh asks after all of them: while the hand holds one, the other
//   three are part of what it is typing.
bool PropertiesPanel::a_rotation_cell_holds_the_keyboard() const {
    static const char *const kTheRotationCells[] = {"rx", "ry", "rz", "rw"};
    for (const char *one : kTheRotationCells) {
        const QDoubleSpinBox *field = the_field(one);
        if (field != nullptr && the_box_holds_the_keyboard(field))
            return true;
    }
    return false;
}

bool PropertiesPanel::the_box_holds_the_keyboard(const QDoubleSpinBox *box) {
    if (box->hasFocus())
        return true;
    const QLineEdit *edit = box->findChild<QLineEdit *>();
    return edit != nullptr && edit->hasFocus();
}

void PropertiesPanel::build_the_transform_page(QVBoxLayout *column) {
    transform_page_ = new QWidget(body_);
    transform_page_->setObjectName(QString::fromUtf8(transform_page_name()));
    QVBoxLayout *page = new QVBoxLayout(transform_page_);
    page->setContentsMargins(0, 0, 0, 0);
    page->setSpacing(2);
    for (const char *one : kThePoseComponents) {
        const std::string component = one;
        QLabel *row = new QLabel(transform_page_);
        row->setTextFormat(Qt::PlainText);
        row->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
        QDoubleSpinBox *field = make_a_field(transform_page_, component, -kFieldLimit, kFieldLimit);
        labels_.push_back({std::string("prop.component.") + component, row});
        page->addWidget(row);
        page->addWidget(field);
        page->addSpacing(4);
        QObject::connect(field, &QDoubleSpinBox::editingFinished, body_, [this, component] {
            std::string problem;
            commit(component, a_number(field_text(component)), &problem);
        });
    }
    column->addWidget(transform_page_);
}

void PropertiesPanel::build_the_morph_page(QVBoxLayout *column) {
    morph_page_ = new QWidget(body_);
    morph_page_->setObjectName(QString::fromUtf8(morph_page_name()));
    QVBoxLayout *page = new QVBoxLayout(morph_page_);
    page->setContentsMargins(0, 0, 0, 0);
    page->setSpacing(4);
    morph_label_ = new QLabel(morph_page_);
    morph_label_->setObjectName(QString::fromUtf8("mmdm_prop_morph_line"));
    morph_label_->setWordWrap(true);
    morph_label_->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
    page->addWidget(morph_label_);
    morph_field_ = new QDoubleSpinBox(morph_page_);
    morph_field_->setObjectName(QString::fromUtf8(the_field_object_name(the_morph_component()).c_str()));
    morph_field_->setDecimals(kFieldDecimals);
    morph_field_->setSingleStep(0.1);
    //   A weight lives in [0, 1], but the cell does not police it: an out-of-range number is one the door holds at the
    //   nearer end, and a cell whose own range rejected it would rewrite the hand's digits before the door ever read
    //   them, so the confirm would land the number the cell fell back to instead of the one that was typed.
    morph_field_->setRange(-kFieldLimit, kFieldLimit);
    morph_field_->setKeyboardTracking(false);
    morph_field_->setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Fixed);
    page->addWidget(morph_field_);
    //   The weight is previewed off the words the hand is typing, in the same shape the numbers of the two other pages
    //   are: the candidate follows the cell and the cell is never written back while it holds the keyboard.
    if (QLineEdit *edit = morph_field_->findChild<QLineEdit *>()) {
        edit->setValidator(nullptr);
        QObject::connect(edit, &QLineEdit::textEdited, body_, [this](const QString &) {
            std::string problem;
            preview(the_morph_component(), a_number(field_text(the_morph_component())), &problem);
        });
    }
    QObject::connect(morph_field_, &QDoubleSpinBox::editingFinished, body_, [this] {
        std::string problem;
        commit(the_morph_component(), a_number(field_text(the_morph_component())), &problem);
    });
    column->addWidget(morph_page_);
}

void PropertiesPanel::build_the_camera_page(QVBoxLayout *column) {
    camera_page_ = new QWidget(body_);
    camera_page_->setObjectName(QString::fromUtf8(camera_page_name()));
    QVBoxLayout *page = new QVBoxLayout(camera_page_);
    page->setContentsMargins(0, 0, 0, 0);
    page->setSpacing(4);
    camera_label_ = new QLabel(camera_page_);
    camera_label_->setObjectName(QString::fromUtf8("mmdm_prop_camera_line"));
    camera_label_->setWordWrap(true);
    camera_label_->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
    page->addWidget(camera_label_);
    for (const char *one : kTheCameraComponents) {
        const std::string component = one;
        QLabel *row = new QLabel(camera_page_);
        row->setTextFormat(Qt::PlainText);
        row->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
        QDoubleSpinBox *field = make_a_field(camera_page_, component, -kFieldLimit, kFieldLimit);
        labels_.push_back({std::string("prop.") + component, row});
        page->addWidget(row);
        page->addWidget(field);
        page->addSpacing(4);
        QObject::connect(field, &QDoubleSpinBox::editingFinished, body_, [this, component] {
            std::string problem;
            commit(component, a_number(field_text(component)), &problem);
        });
    }
    perspective_ = new QCheckBox(camera_page_);
    perspective_->setObjectName(QString::fromUtf8(the_field_object_name("camera_perspective").c_str()));
    page->addWidget(perspective_);
    //   This cell is a switch and not a number: a click hands the door the two numbers it takes for one (1 is on, 0 is
    //   off). The reading is what puts the box back, so a refusal leaves it showing the framing the frame still has.
    QObject::connect(perspective_, &QCheckBox::clicked, body_, [this](bool checked) {
        std::string problem;
        commit("camera_perspective", checked ? 1.0 : 0.0, &problem);
    });
    column->addWidget(camera_page_);
}

void PropertiesPanel::set_preview_callback(std::function<bool(const std::string &, double, std::string *)> callback) {
    preview_ = std::move(callback);
}

void PropertiesPanel::set_commit_callback(std::function<bool(const std::string &, double, std::string *)> callback) {
    commit_ = std::move(callback);
}

void PropertiesPanel::set_cancel_callback(std::function<void()> callback) { cancel_ = std::move(callback); }

std::string PropertiesPanel::selected_morph() const {
    return morph_label_ != nullptr ? morph_label_->toolTip().toStdString() : std::string();
}

std::string PropertiesPanel::field_text(const std::string &component) const {
    const QDoubleSpinBox *field = the_field(component);
    return field != nullptr ? field->text().toStdString() : std::string();
}

void PropertiesPanel::type_into(const std::string &component, const std::string &text) {
    QDoubleSpinBox *field = the_field(component);
    if (field == nullptr)
        return;
    //   The typed words land on the box's own edit: a box asked for a value would round them into a number first, and the
    //   session would then judge a number nobody typed.
    if (QLineEdit *edit = field->findChild<QLineEdit *>())
        edit->setText(QString::fromStdString(text));
}

//   What a field's call refused with is a cell of this panel like any other: it stands until a field call lands, so a
//   number that did not land is never a silence. A preview is answered the same way, because a weight or a framing the
//   candidate could not hold leaves the picture standing where it was.
bool PropertiesPanel::commit(const std::string &component, double value, std::string *problem) {
    std::string refused;
    const bool landed = commit_ ? commit_(component, value, problem != nullptr ? problem : &refused) : false;
    say_the_problem(landed ? std::string() : (problem != nullptr ? *problem : refused));
    return landed;
}

bool PropertiesPanel::preview(const std::string &component, double value, std::string *problem) {
    std::string refused;
    const bool held = preview_ ? preview_(component, value, problem != nullptr ? problem : &refused) : false;
    say_the_problem(held ? std::string() : (problem != nullptr ? *problem : refused));
    return held;
}

//   The cell a confirm was typed in shows what it landed, even while it still holds the keyboard: the box rounds to its
//   own six decimals, so the hand reads the number the keys carry from here on.
void PropertiesPanel::show_the_confirmed(const std::string &component, double value) {
    QDoubleSpinBox *box = the_field(component);
    if (box == nullptr)
        return;
    box->setValue(value);
}

void PropertiesPanel::say_the_problem(const std::string &problem) {
    if (problem_label_ == nullptr)
        return;
    problem_label_->setText(QString::fromStdString(problem));
    problem_label_->setVisible(!problem.empty());
}

void PropertiesPanel::cancel() {
    if (cancel_)
        cancel_();
}

void PropertiesPanel::refresh(const std::string &the_state_reading, const std::string &the_properties_reading) {
    refresh_the_summary(the_state_reading);
    refresh_the_pages(the_properties_reading);
}

//   The summary is four cells of the state answer: which model the session stands on with its bone count, the frame it
//   stands on against the last frame, the undo cursor against the depth with the selection beside it, and the bone count
//   on its own. A scene with no model says so instead of naming an empty model or zero bones.
void PropertiesPanel::refresh_the_summary(const std::string &the_state_reading) {
    if (state_label_ == nullptr)
        return;
    const bool has_model = truth_cell(the_state_reading, "has_model");
    const QString model_cell =
        has_model ? QString::fromStdString(text_cell(the_state_reading, "model_name")) : tr("prop.none");
    const QString bones_cell =
        has_model ? QString::number(integer_cell(the_state_reading, "bones", 0)) : tr("prop.none");
    const long long frame = integer_cell(the_state_reading, "frame", -1);
    const long long end = integer_cell(the_state_reading, "end_frame", -1);
    const long long cursor = integer_cell(the_state_reading, "undo_cursor", 0);
    const long long depth = integer_cell(the_state_reading, "undo_depth", 0);
    const long long bone = integer_cell(the_state_reading, "selected_bone", -1);
    const QString selected = bone < 0
                                 ? tr("prop.no_bone")
                                 : tr("prop.selected_bone")
                                       .arg(bone)
                                       .arg(QString::fromStdString(text_cell(the_state_reading, "selected_bone_name")));
    state_label_->setText(tr("prop.state.model").arg(model_cell) + QChar('\n') +
                          tr("prop.state.frame").arg(frame).arg(end) + QChar('\n') +
                          tr("prop.state.undo").arg(cursor).arg(depth).arg(selected) + QChar('\n') +
                          tr("prop.state.bones").arg(bones_cell));
}

void PropertiesPanel::enable_the_pose_cells(bool can_translate, bool can_rotate) {
    for (QDoubleSpinBox *field : fields_) {
        const std::string name = field->objectName().toStdString();
        if (name.rfind(the_field_object_name(std::string()), 0) != 0)
            continue;
        const std::string component = name.substr(the_field_object_name(std::string()).size());
        if (is_a_camera_component(component) || component == the_morph_component())
            continue;
        field->setEnabled(is_a_rotation(component) ? can_rotate : can_translate);
    }
}

//   The numbers and the two lines come from the properties answer of the selection, and each page opens or closes on
//   its own subject: the bone's two pages on a bone being selected, the morph's on a morph, the camera's on the scene
//   camera being the selection.
void PropertiesPanel::refresh_the_pages(const std::string &the_properties_reading) {
    const std::string pose = the_section(the_properties_reading, "pose");
    const std::string morph = the_section(the_properties_reading, "morph");
    const std::string camera = the_section(the_properties_reading, "camera");
    const bool pose_ok = truth_cell(pose, "ok");
    const bool camera_selected = truth_cell(camera, "selected");
    const bool morph_selected = truth_cell(morph, "selected");

    const std::vector<double> translation = numbers_cell(pose, "translation");
    const std::vector<double> rotation = numbers_cell(pose, "rotation");
    const double pose_numbers[7] = {
        translation.size() == 3 ? translation[0] : 0.0, translation.size() == 3 ? translation[1] : 0.0,
        translation.size() == 3 ? translation[2] : 0.0, rotation.size() == 4 ? rotation[0] : 0.0,
        rotation.size() == 4 ? rotation[1] : 0.0,       rotation.size() == 4 ? rotation[2] : 0.0,
        rotation.size() == 4 ? rotation[3] : 1.0};
    //   A refresh never rewrites a number the hand is inside of, and the four rotation cells are one number: while one
    //   of them holds the keyboard the other three keep the values the hand found, and the confirm writes all four.
    const bool typing_a_rotation = a_rotation_cell_holds_the_keyboard();
    for (std::size_t at = 0; at < std::size(kThePoseComponents); ++at) {
        const std::string component = kThePoseComponents[at];
        if (typing_a_rotation && is_a_rotation(component))
            continue;
        show_a_number(component, pose_ok ? pose_numbers[at] : 0.0);
    }
    enable_the_pose_cells(pose_ok && truth_cell(pose, "can_translate"), pose_ok && truth_cell(pose, "can_rotate"));
    if (pose_label_ != nullptr) {
        const std::string problem = text_cell(pose, "problem");
        pose_label_->setText(pose_ok
                                 ? tr("prop.pose_line")
                                       .arg(integer_cell(pose, "bone", -1))
                                       .arg(QString::fromStdString(text_cell(pose, "bone_name")))
                                       .arg(integer_cell(pose, "frame", -1))
                                 : (problem.empty() ? tr("prop.pose_unreadable") : QString::fromStdString(problem)));
    }

    if (morph_label_ != nullptr) {
        const std::string name = text_cell(morph, "morph");
        //   The morph this cell's weight belongs to is the one it was filled from, and it stays that one until the
        //   keyboard leaves the cell: a row clicked into while the weight is being typed does not move the number onto
        //   another morph, and the line names the morph the number will be keyed by.
        const bool typing_the_weight = morph_field_ != nullptr && the_box_holds_the_keyboard(morph_field_);
        const std::string subject = typing_the_weight ? morph_label_->toolTip().toStdString() : name;
        morph_label_->setToolTip(QString::fromStdString(subject));
        morph_label_->setText(tr("prop.component.morph").arg(QString::fromStdString(subject.empty() ? "-" : subject)));
    }
    if (morph_field_ != nullptr) {
        morph_field_->setEnabled(truth_cell(morph, "ok"));
        show_a_number(the_morph_component(), a_number(number_cell(morph, "weight")));
    }

    if (camera_label_ != nullptr) {
        const std::string source = text_cell(camera, "source");
        camera_label_->setText(camera_selected
                                   ? tr("prop.camera_line")
                                         .arg(integer_cell(camera, "frame", -1))
                                         .arg(QString::fromStdString(source.empty() ? std::string("-") : source))
                                         .arg(truth_cell(camera, "perspective") ? tr("prop.camera.perspective_on")
                                                                                : tr("prop.camera.perspective_off"))
                                   : QString());
    }
    const std::vector<double> look_at = numbers_cell(camera, "look_at");
    const std::vector<double> angle = numbers_cell(camera, "angle");
    const double camera_numbers[8] = {
        look_at.size() == 3 ? look_at[0] : 0.0,    look_at.size() == 3 ? look_at[1] : 0.0,
        look_at.size() == 3 ? look_at[2] : 0.0,    angle.size() == 3 ? angle[0] : 0.0,
        angle.size() == 3 ? angle[1] : 0.0,        angle.size() == 3 ? angle[2] : 0.0,
        a_number(number_cell(camera, "distance")), a_number(number_cell(camera, "fov_degrees"))};
    for (std::size_t at = 0; at < std::size(kTheCameraComponents); ++at) {
        const double stored = camera_selected ? camera_numbers[at] : 0.0;
        show_a_number(kTheCameraComponents[at], as_shown(kTheCameraComponents[at], stored));
    }
    if (perspective_ != nullptr)
        perspective_->setChecked(camera_selected && truth_cell(camera, "perspective"));

    bone_page_->setVisible(pose_ok);
    transform_page_->setVisible(pose_ok);
    morph_page_->setVisible(morph_selected);
    camera_page_->setVisible(camera_selected);
}

PropertiesPanel::LiveFields PropertiesPanel::live_fields() const {
    LiveFields live;
    if (pose_label_ != nullptr)
        live.pose_line = pose_label_->text().toStdString();
    live.visible.bone = bone_page_ != nullptr && bone_page_->isVisible();
    live.visible.transform = transform_page_ != nullptr && transform_page_->isVisible();
    live.visible.morph = morph_page_ != nullptr && morph_page_->isVisible();
    live.visible.camera = camera_page_ != nullptr && camera_page_->isVisible();
    for (const char *one : kThePoseComponents) {
        double value = 0.0;
        bool enabled = false;
        std::string text;
        for (const QDoubleSpinBox *field : fields_) {
            if (field->objectName().toStdString() != the_field_object_name(one))
                continue;
            value = a_number(field->text().toStdString());
            enabled = field->isEnabled();
            text = field->text().toStdString();
        }
        live.values.push_back(Cell{one, value, enabled, text});
    }
    if (morph_label_ != nullptr)
        live.morph = morph_label_->toolTip().toStdString();
    if (morph_field_ != nullptr) {
        live.morph_weight = a_number(morph_field_->text().toStdString());
        live.morph_enabled = morph_field_->isEnabled();
        live.morph_text = morph_field_->text().toStdString();
    }
    if (camera_label_ != nullptr)
        live.camera_line = camera_label_->text().toStdString();
    live.camera_perspective = perspective_ != nullptr && perspective_->isChecked();
    if (problem_label_ != nullptr)
        live.problem = problem_label_->text().toStdString();
    for (const char *one : kTheCameraComponents) {
        double value = 0.0;
        std::string text;
        for (const QDoubleSpinBox *field : fields_) {
            if (field->objectName().toStdString() == the_field_object_name(one)) {
                value = a_number(field->text().toStdString());
                text = field->text().toStdString();
            }
        }
        live.camera_values.push_back(Cell{one, value, camera_page_ != nullptr && camera_page_->isVisible(), text});
    }
    return live;
}

void PropertiesPanel::retranslate() {
    if (perspective_ != nullptr)
        perspective_->setText(tr("prop.camera_perspective"));
    for (const std::pair<std::string, QLabel *> &row : labels_) {
        if (row.second != nullptr)
            row.second->setText(tr(row.first));
    }
}

}
}
