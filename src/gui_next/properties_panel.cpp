#include "gui_next/properties_panel.h"

namespace mmdm {
namespace gui {

PropertiesModel::PropertiesModel(QObject *parent) : QAbstractListModel(parent) {}

int PropertiesModel::rowCount(const QModelIndex &parent) const {
    return parent.isValid() ? 0 : static_cast<int>(rows_.size());
}

QVariant PropertiesModel::data(const QModelIndex &index, int role) const {
    if (!index.isValid() || index.row() < 0 || index.row() >= static_cast<int>(rows_.size()))
        return QVariant();
    const Row &row = rows_[static_cast<std::size_t>(index.row())];
    switch (role) {
    case ComponentRole:
        return QString::fromStdString(row.component);
    case ValueRole:
        return row.value;
    case TextRole:
        return QString::fromStdString(row.text);
    case EnabledRole:
        return row.enabled;
    case PageRole:
        return QString::fromStdString(row.page);
    default:
        return QVariant();
    }
}

QHash<int, QByteArray> PropertiesModel::roleNames() const {
    return {{ComponentRole, "component"},
            {ValueRole, "value"},
            {TextRole, "text"},
            {EnabledRole, "enabled"},
            {PageRole, "page"}};
}

void PropertiesModel::show_rows(std::vector<Row> rows) {
    beginResetModel();
    rows_ = std::move(rows);
    endResetModel();
}

const std::vector<std::string> &PropertiesPanel::the_components() {
    static const std::vector<std::string> components = {
        "px", "py", "pz", "rx", "ry", "rz", "rw",
    };
    return components;
}

std::string PropertiesPanel::the_field_object_name(const std::string &component) { return "mmdm_prop_" + component; }

bool PropertiesPanel::is_a_camera_component(const std::string &component) { return component.rfind("camera_", 0) == 0; }

std::string PropertiesPanel::the_morph_component() { return "morph_weight"; }

double PropertiesPanel::as_stored(const std::string &component, double shown) {
    if (component == "distance")
        return -shown;
    if (component.rfind("camera_angle_", 0) == 0)
        return shown * 3.14159265358979323846 / 180.0;
    return shown;
}

double PropertiesPanel::the_angle_folded(double degrees) {
    double folded = degrees - 360.0 * static_cast<double>(static_cast<long long>(degrees / 360.0));
    if (folded > 180.0)
        folded -= 360.0;
    if (folded < -180.0)
        folded += 360.0;
    return folded;
}

PropertiesPanel::PropertiesPanel(QObject *parent) : QObject(parent) { model_ = new PropertiesModel(this); }

void PropertiesPanel::set_preview_callback(std::function<bool(const std::string &, double, std::string *)> callback) {
    preview_ = std::move(callback);
}

void PropertiesPanel::set_commit_callback(std::function<bool(const std::string &, double, std::string *)> callback) {
    commit_ = std::move(callback);
}

void PropertiesPanel::set_cancel_callback(std::function<void()> callback) { cancel_ = std::move(callback); }

void PropertiesPanel::refresh(const std::string &the_state_reading, const std::string &the_properties_reading) {
    //   The two answers are read into the panel's cells by the panel's own ticket; this window only hands them over, so
    //   nothing of them is kept here in the meantime.
    (void)the_state_reading;
    (void)the_properties_reading;
    emit changed();
}

void PropertiesPanel::retranslate() { emit changed(); }

PropertiesPanel::LiveFields PropertiesPanel::live_fields() const {
    LiveFields live;
    live.pose_line = pose_line_;
    live.problem = problem_;
    return live;
}

std::string PropertiesPanel::selected_morph() const { return std::string(); }

std::string PropertiesPanel::field_text(const std::string &component) const {
    (void)component;
    return std::string();
}

void PropertiesPanel::type_into(const std::string &component, const std::string &text) {
    (void)component;
    pose_line_ = text;
    emit changed();
}

void PropertiesPanel::show_the_confirmed(const std::string &component, double value) {
    (void)component;
    (void)value;
}

bool PropertiesPanel::commit(const std::string &component, double value, std::string *problem) {
    return commit_ != nullptr ? commit_(component, value, problem) : false;
}

bool PropertiesPanel::preview(const std::string &component, double value, std::string *problem) {
    return preview_ != nullptr ? preview_(component, value, problem) : false;
}

void PropertiesPanel::cancel() {
    if (cancel_)
        cancel_();
}

QObject *PropertiesPanel::model() { return model_; }

}
}
