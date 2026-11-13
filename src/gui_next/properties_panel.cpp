#include "gui_next/properties_panel.h"

#include "gui_next/language.h"
#include "gui_next/reading_text.h"

#include <QtCore/QString>
#include <QtWidgets/QCheckBox>
#include <QtWidgets/QFormLayout>
#include <QtWidgets/QLabel>
#include <QtWidgets/QLineEdit>
#include <QtWidgets/QVBoxLayout>

#include <algorithm>
#include <cstdlib>

namespace mmdm {
namespace gui {
namespace {

const char *const kThePoseComponents[] = {"px", "py", "pz", "rx", "ry", "rz", "rw"};
const char *const kTheCameraComponents[] = {"camera_look_at_x", "camera_look_at_y", "camera_look_at_z",
                                            "camera_angle_x",   "camera_angle_y",   "camera_angle_z",
                                            "camera_distance",  "camera_fov"};

double a_number(const std::string &text) {
    if (text.empty())
        return 0.0;
    return std::strtod(text.c_str(), nullptr);
}

std::string a_shown_number(double value) {
    std::string text = std::to_string(value);
    while (text.size() > 1 && text.back() == '0')
        text.pop_back();
    if (!text.empty() && text.back() == '.')
        text.pop_back();
    return text;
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
    column->addWidget(state_label_);

    pose_label_ = new QLabel(body_);
    pose_label_->setObjectName(QString::fromUtf8(pose_label_name()));
    pose_label_->setWordWrap(true);
    column->addWidget(pose_label_);

    QFormLayout *pose_form = new QFormLayout();
    for (const char *one : kThePoseComponents) {
        QLineEdit *field = new QLineEdit(body_);
        field->setObjectName(QString::fromUtf8(the_field_object_name(one).c_str()));
        field->setAlignment(Qt::AlignRight | Qt::AlignVCenter);
        fields_.push_back(field);
        pose_form->addRow(QString::fromStdString(one), field);
        const std::string component = one;
        QObject::connect(field, &QLineEdit::editingFinished, body_, [this, component] {
            std::string problem;
            commit(component, a_number(field_text(component)), &problem);
        });
        QObject::connect(field, &QLineEdit::textEdited, body_, [this, component](const QString &) {
            std::string problem;
            preview(component, a_number(field_text(component)), &problem);
        });
    }
    column->addLayout(pose_form);

    morph_label_ = new QLabel(body_);
    morph_label_->setObjectName(QString::fromUtf8("mmdm_prop_morph_line"));
    morph_label_->setWordWrap(true);
    column->addWidget(morph_label_);
    morph_field_ = new QLineEdit(body_);
    morph_field_->setObjectName(QString::fromUtf8(the_field_object_name(the_morph_component()).c_str()));
    morph_field_->setAlignment(Qt::AlignRight | Qt::AlignVCenter);
    column->addWidget(morph_field_);
    QObject::connect(morph_field_, &QLineEdit::editingFinished, body_, [this] {
        std::string problem;
        commit(the_morph_component(), a_number(field_text(the_morph_component())), &problem);
    });

    camera_label_ = new QLabel(body_);
    camera_label_->setObjectName(QString::fromUtf8("mmdm_prop_camera_line"));
    camera_label_->setWordWrap(true);
    column->addWidget(camera_label_);
    QFormLayout *camera_form = new QFormLayout();
    for (const char *one : kTheCameraComponents) {
        QLineEdit *field = new QLineEdit(body_);
        field->setObjectName(QString::fromUtf8(the_field_object_name(one).c_str()));
        field->setAlignment(Qt::AlignRight | Qt::AlignVCenter);
        fields_.push_back(field);
        camera_form->addRow(QString::fromStdString(one), field);
        const std::string component = one;
        QObject::connect(field, &QLineEdit::editingFinished, body_, [this, component] {
            std::string problem;
            commit(component, a_number(field_text(component)), &problem);
        });
    }
    column->addLayout(camera_form);
    perspective_ = new QCheckBox(body_);
    perspective_->setObjectName(QString::fromUtf8(the_field_object_name("camera_perspective").c_str()));
    column->addWidget(perspective_);
    column->addStretch(1);
    retranslate();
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
    for (QLineEdit *field : fields_) {
        if (field->objectName().toStdString() == the_field_object_name(component))
            return field->text().toStdString();
    }
    if (component == the_morph_component() && morph_field_ != nullptr)
        return morph_field_->text().toStdString();
    return std::string();
}

void PropertiesPanel::type_into(const std::string &component, const std::string &text) {
    for (QLineEdit *field : fields_) {
        if (field->objectName().toStdString() != the_field_object_name(component))
            continue;
        field->setText(QString::fromStdString(text));
        return;
    }
    if (component == the_morph_component() && morph_field_ != nullptr)
        morph_field_->setText(QString::fromStdString(text));
}

bool PropertiesPanel::commit(const std::string &component, double value, std::string *problem) {
    return commit_ ? commit_(component, value, problem) : false;
}

bool PropertiesPanel::preview(const std::string &component, double value, std::string *problem) {
    return preview_ ? preview_(component, value, problem) : false;
}

void PropertiesPanel::cancel() {
    if (cancel_)
        cancel_();
}

void PropertiesPanel::refresh(const std::string &the_reading) {
    const std::string pose = the_section(the_reading, "pose");
    const std::string morph = the_section(the_reading, "morph");
    const std::string camera = the_section(the_reading, "camera");
    const std::vector<double> translation = numbers_cell(pose, "translation");
    const std::vector<double> rotation = numbers_cell(pose, "rotation");
    if (translation.size() == 3) {
        type_into("px", a_shown_number(translation[0]));
        type_into("py", a_shown_number(translation[1]));
        type_into("pz", a_shown_number(translation[2]));
    }
    if (rotation.size() == 4) {
        type_into("rx", a_shown_number(rotation[0]));
        type_into("ry", a_shown_number(rotation[1]));
        type_into("rz", a_shown_number(rotation[2]));
        type_into("rw", a_shown_number(rotation[3]));
    }
    if (state_label_ != nullptr) {
        const bool ok = truth_cell(pose, "ok");
        const std::string bone = text_cell(pose, "bone_name");
        const std::string problem = text_cell(pose, "problem");
        state_label_->setText(ok ? mmdm::gui::tr("properties.pose_of").arg(QString::fromStdString(bone))
                                 : mmdm::gui::tr("properties.no_pose").arg(QString::fromStdString(problem)));
    }
    if (pose_label_ != nullptr) {
        pose_label_->setText(QString::fromUtf8("frame %1 / bone %2")
                                 .arg(static_cast<qlonglong>(integer_cell(pose, "frame", -1)))
                                 .arg(QString::fromStdString(text_cell(pose, "bone_name"))));
    }
    if (morph_label_ != nullptr) {
        const bool selected = truth_cell(morph, "selected");
        morph_label_->setToolTip(QString::fromStdString(text_cell(morph, "morph")));
        morph_label_->setText(
            selected ? mmdm::gui::tr("properties.morph_weight").arg(QString::fromStdString(text_cell(morph, "morph")))
                     : mmdm::gui::tr("properties.no_morph"));
    }
    if (morph_field_ != nullptr)
        morph_field_->setText(QString::fromStdString(a_shown_number(a_number(number_cell(morph, "weight")))));
    const std::vector<double> look_at = numbers_cell(camera, "look_at");
    const std::vector<double> angle = numbers_cell(camera, "angle");
    if (look_at.size() == 3) {
        type_into("camera_look_at_x", a_shown_number(look_at[0]));
        type_into("camera_look_at_y", a_shown_number(look_at[1]));
        type_into("camera_look_at_z", a_shown_number(look_at[2]));
    }
    if (angle.size() == 3) {
        type_into("camera_angle_x", a_shown_number(angle[0]));
        type_into("camera_angle_y", a_shown_number(angle[1]));
        type_into("camera_angle_z", a_shown_number(angle[2]));
    }
    type_into("camera_distance", a_shown_number(a_number(number_cell(camera, "distance"))));
    type_into("camera_fov", a_shown_number(a_number(number_cell(camera, "fov_degrees"))));
    if (perspective_ != nullptr)
        perspective_->setChecked(truth_cell(camera, "perspective"));
    if (camera_label_ != nullptr) {
        camera_label_->setText(truth_cell(camera, "selected") ? mmdm::gui::tr("properties.camera_selected")
                                                              : mmdm::gui::tr("properties.no_camera"));
    }
}

void PropertiesPanel::retranslate() {
    if (perspective_ != nullptr)
        perspective_->setText(mmdm::gui::tr("prop.camera_perspective"));
}

}
}
