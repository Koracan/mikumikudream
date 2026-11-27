#include "gui/properties_panel.h"

#include "gui/curve_section.h"
#include "gui/language.h"
#include "gui/reading_text.h"

#include "core/math.h"
#include "core/text_builder.h"

#include <QtCore/QString>
#include <QtCore/QStringList>

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdlib>
#include <iterator>
#include <utility>

namespace mmdm {
namespace gui {
namespace {

const char *const kTheCurveComponents[] = {"curve_x1", "curve_y1", "curve_x2", "curve_y2"};

//   Six decimals is the precision a cell shows: a bone's quaternion moves in the fourth place, so a shorter cell would
//   print the change away and the number would look as if the edit had not landed.
constexpr int kFieldDecimals = 6;

double a_number(const std::string &text) {
    if (text.empty())
        return 0.0;
    return std::strtod(text.c_str(), nullptr);
}

std::string number_text(double value) { return QString::number(value, 'f', kFieldDecimals).toStdString(); }

//   The one conversion between the number a person reads and the number the data layer stores: a camera distance is
//   stored negated, because the data layer counts that distance towards its look-at point. Nothing on the other side of
//   the door converts anything, so this is the one place that cell is told apart from the other numbers of the panel,
//   and the conversion is its own inverse: the cell that fills and the call that writes read this one line.
double as_shown(PanelField field, double stored) {
    const bool the_distance = field.kind == PanelFieldKind::Camera && field.camera == CameraComponent::Distance;
    return the_distance ? -stored : stored;
}

bool is_a_curve_component(const std::string &component) {
    for (const char *one : kTheCurveComponents) {
        if (component == one)
            return true;
    }
    return false;
}

bool is_a_rotation(const std::string &component) {
    PanelField field;
    return panel_field_from(component, &field) && field.kind == PanelFieldKind::Pose &&
           pose_component_is_a_rotation(field.pose);
}

const char *page_of(const std::string &component) {
    if (is_a_curve_component(component))
        return "curve";
    PanelField field;
    if (!panel_field_from(component, &field))
        return "camera";
    if (field.kind == PanelFieldKind::Pose)
        return "transform";
    if (field.kind == PanelFieldKind::Morph)
        return "morph";
    return "camera";
}

//   The label a row prints: the pose cells and the camera's numbers are named by the catalog, and the morph cell has
//   none of its own because the line above it names the morph the number belongs to.
std::string label_of(const std::string &component) {
    PanelField field;
    if (panel_field_from(component, &field)) {
        if (field.kind == PanelFieldKind::Morph)
            return std::string();
        if (field.kind == PanelFieldKind::Pose)
            return mmdm::gui::tr(TextBuilder().literal("prop.component.").literal(component).take()).toStdString();
    }
    return mmdm::gui::tr(TextBuilder().literal("prop.").literal(component).take()).toStdString();
}

}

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
    case LabelRole:
        return QString::fromStdString(row.label);
    default:
        return QVariant();
    }
}

QHash<int, QByteArray> PropertiesModel::roleNames() const {
    return {{ComponentRole, "component"}, {ValueRole, "value"}, {TextRole, "text"},
            {EnabledRole, "enabled"},     {PageRole, "page"},   {LabelRole, "label"}};
}

void PropertiesModel::show_rows(std::vector<Row> rows) {
    beginResetModel();
    rows_ = std::move(rows);
    endResetModel();
}

const PropertiesModel::Row *PropertiesModel::row(int row) const {
    if (row < 0 || row >= static_cast<int>(rows_.size()))
        return nullptr;
    return &rows_[static_cast<std::size_t>(row)];
}

int PropertiesModel::row_of(const std::string &component) const {
    for (std::size_t at = 0; at < rows_.size(); ++at) {
        if (rows_[at].component == component)
            return static_cast<int>(at);
    }
    return -1;
}

void PropertiesModel::put_text(int at, const std::string &text) {
    const Row *cell = row(at);
    if (cell == nullptr || cell->text == text)
        return;
    rows_[static_cast<std::size_t>(at)].text = text;
    emit dataChanged(index(at), index(at), {TextRole});
}

void PropertiesModel::put_value(int at, double value) {
    const Row *cell = row(at);
    if (cell == nullptr || cell->value == value)
        return;
    rows_[static_cast<std::size_t>(at)].value = value;
    emit dataChanged(index(at), index(at), {ValueRole});
}

void PropertiesModel::put_enabled(int at, bool enabled) {
    const Row *cell = row(at);
    if (cell == nullptr || cell->enabled == enabled)
        return;
    rows_[static_cast<std::size_t>(at)].enabled = enabled;
    emit dataChanged(index(at), index(at), {EnabledRole});
}

void PropertiesModel::put_label(int at, const std::string &label) {
    const Row *cell = row(at);
    if (cell == nullptr || cell->label == label)
        return;
    rows_[static_cast<std::size_t>(at)].label = label;
    emit dataChanged(index(at), index(at), {LabelRole});
}

const std::vector<std::string> &PropertiesPanel::components() {
    static const std::vector<std::string> names = [] {
        std::vector<std::string> out;
        for (std::size_t slot = 0; slot < kPanelFieldCount; slot++)
            out.push_back(panel_field_name(panel_field_at(slot)));
        for (const char *one :
             {ik_on_component(), ik_off_component(), ik_none_component(), external_parent_state_component(),
              external_parent_records_component(), external_parent_model_component(), external_parent_bone_component(),
              external_parent_bind_component(), external_parent_unbind_component()})
            out.push_back(one);
        return out;
    }();
    return names;
}

const std::vector<std::string> &PropertiesPanel::curve_components() {
    static const std::vector<std::string> names = [] {
        std::vector<std::string> out;
        for (const char *one : kTheCurveComponents)
            out.push_back(one);
        return out;
    }();
    return names;
}

bool PropertiesPanel::is_a_curve_component(const std::string &component) {
    return ::mmdm::gui::is_a_curve_component(component);
}

std::string PropertiesPanel::field_object_name(const std::string &component) {
    return TextBuilder().literal("mmdm_prop_").literal(component).take();
}

bool PropertiesPanel::is_a_camera_component(const std::string &component) {
    PanelField field;
    return panel_field_from(component, &field) && field.kind == PanelFieldKind::Camera;
}

double PropertiesPanel::as_stored(const std::string &component, double shown) {
    PanelField field;
    return panel_field_from(component, &field) ? as_shown(field, shown) : shown;
}

std::string PropertiesPanel::morph_component() { return kMorphFieldName; }

//   A number inside one unit (a translation, a weight, a quaternion component) is a count and steps by the hundredth; a
//   framing number that is a whole degree or a whole unit steps by one.
double PropertiesPanel::notch_of(const std::string &component) {
    PanelField field;
    if (!panel_field_from(component, &field) || field.kind != PanelFieldKind::Camera)
        return 0.01;
    if (field.camera == CameraComponent::Distance || field.camera == CameraComponent::Fov)
        return 1.0;
    return 0.01;
}

PropertiesPanel::PropertiesPanel(QObject *parent) : QObject(parent) {
    model_ = new PropertiesModel(this);
    std::vector<PropertiesModel::Row> rows;
    for (std::size_t slot = 0; slot < static_cast<std::size_t>(PoseComponent::kCount); slot++) {
        const std::string component = pose_component_name(static_cast<PoseComponent>(slot));
        rows.push_back(
            PropertiesModel::Row{component, page_of(component), 0.0, number_text(0.0), false, label_of(component)});
    }
    rows.push_back(PropertiesModel::Row{morph_component(), page_of(morph_component()), 0.0, number_text(0.0), false,
                                        label_of(morph_component())});
    for (std::size_t slot = 0; slot < static_cast<std::size_t>(CameraComponent::kCount); slot++) {
        const CameraComponent one = static_cast<CameraComponent>(slot);
        if (camera_component_is_a_switch(one))
            continue;
        const std::string component = camera_component_name(one);
        rows.push_back(
            PropertiesModel::Row{component, page_of(component), 0.0, number_text(0.0), true, label_of(component)});
    }
    for (const char *one : kTheCurveComponents) {
        const std::string component = one;
        rows.push_back(
            PropertiesModel::Row{component, page_of(component), 0.0, number_text(0.0), false, label_of(component)});
    }
    model_->show_rows(std::move(rows));

    curve_ = new CurveSection(this);
    connect(curve_, &CurveSection::changed, this, [this] { show_curve_numbers(); });

    const auto a_page = [this](const char *page) {
        QSortFilterProxyModel *filtered = new QSortFilterProxyModel(this);
        filtered->setSourceModel(model_);
        filtered->setFilterRole(PropertiesModel::PageRole);
        filtered->setFilterFixedString(QString::fromUtf8(page));
        return filtered;
    };
    pose_rows_ = a_page("transform");
    morph_rows_ = a_page("morph");
    camera_rows_ = a_page("camera");
}

void PropertiesPanel::set_preview_callback(std::function<bool(const std::string &, double, std::string *)> callback) {
    preview_ = std::move(callback);
}

void PropertiesPanel::set_commit_callback(
    std::function<bool(const std::string &, double, EditPhase, std::string *)> callback) {
    commit_ = std::move(callback);
}

void PropertiesPanel::set_step_callback(std::function<bool(const std::string &, double, std::string *)> callback) {
    step_ = std::move(callback);
}

void PropertiesPanel::set_cancel_callback(std::function<void(const std::string &)> callback) {
    cancel_ = std::move(callback);
}

void PropertiesPanel::set_targets_callback(
    std::function<void(const std::string &, std::vector<std::string> *, std::string *)> callback) {
    targets_ = std::move(callback);
}

//   The summary names the model the session stands on with its bone count; a scene with no model says so instead of
//   naming an empty model or zero bones. The two lines of the pages name the bone, the morph and the camera the answers
//   stand on, and they are read here rather than kept, so a new language is the same answers read again.
void PropertiesPanel::refresh_lines() {
    const bool has_model = state_reading_.truth_cell("has_model");
    const QString model_cell =
        has_model ? QString::fromStdString(state_reading_.text_cell("model_name")) : mmdm::gui::tr("prop.none");
    const QString bones_cell =
        has_model ? QString::number(state_reading_.integer_cell("bones", 0)) : mmdm::gui::tr("prop.none");
    state_text_ = (mmdm::gui::tr("prop.state.model").arg(model_cell) + QChar('\n') +
                   mmdm::gui::tr("prop.state.bones").arg(bones_cell))
                      .toStdString();

    const Reading pose = properties_reading_.section("pose");
    const Reading morph = properties_reading_.section("morph");
    const Reading camera = properties_reading_.section("camera");
    const std::string pose_problem = pose.text_cell("problem");
    //   The one sentence over the seven cells: the name the numbers belong to and the frame they stand on. A bone row and
    //   a controller row are one sentence here, because the cells and the write behind them are one thing.
    pose_line_ = (pose.truth_cell("ok") ? mmdm::gui::tr("prop.pose_line")
                                              .arg(QString::fromStdString(pose.text_cell("bone_name")))
                                              .arg(pose.integer_cell("frame", -1))
                                        : (pose_problem.empty() ? mmdm::gui::tr("prop.pose_unreadable")
                                                                : QString::fromStdString(pose_problem)))
                     .toStdString();

    //   The morph this cell's weight belongs to is the one it was filled from, and it stays that one until the keyboard
    //   leaves the cell: a row clicked into while the weight is being typed does not move the number onto another morph,
    //   and the line names the morph the number will be keyed by.
    if (!cell_holds_keyboard(morph_component()))
        morph_cell_belongs_to_ = morph.text_cell("morph");
    morph_line_ = mmdm::gui::tr("prop.component.morph")
                      .arg(QString::fromStdString(morph_cell_belongs_to_.empty() ? "-" : morph_cell_belongs_to_))
                      .toStdString();

    perspective_label_ = mmdm::gui::tr("prop.camera_perspective").toStdString();
    ik_label_ = mmdm::gui::tr("prop.ik_switch").toStdString();
    ik_on_label_ = mmdm::gui::tr("prop.ik_on").toStdString();
    ik_off_label_ = mmdm::gui::tr("prop.ik_off").toStdString();
    ik_none_label_ = mmdm::gui::tr("prop.ik_none").toStdString();

    //   The IK switch cell's own line: which chain the selection is the goal of, and on which frames that chain carries
    //   a record. The box says this frame; the line says every frame, so the user sees which stretch is off.
    const Reading ik = properties_reading_.section("ik");
    ik_frames_.clear();
    for (const double frame : ik.numbers_cell("switch_keys"))
        ik_frames_.push_back(static_cast<FrameIndex>(frame));
    if (!ik.truth_cell("selected")) {
        ik_records_.clear();
    } else {
        const QString chain = QString::fromStdString(ik.text_cell("chain"));
        if (ik_frames_.empty()) {
            ik_records_ = mmdm::gui::tr("prop.ik_records_none").arg(chain).toStdString();
        } else {
            QStringList frames;
            for (const FrameIndex frame : ik_frames_)
                frames.push_back(QString::number(frame));
            ik_records_ =
                mmdm::gui::tr("prop.ik_records").arg(chain).arg(frames.join(QStringLiteral(", "))).toStdString();
        }
    }

    external_parent_label_ = mmdm::gui::tr("prop.external_parent").toStdString();
    external_parent_bind_label_ = mmdm::gui::tr("prop.external_parent_bind").toStdString();
    external_parent_unbind_label_ = mmdm::gui::tr("prop.external_parent_unbind").toStdString();
    //   The external parent cell's three states, the node it stands on and the frames that node's track carries records
    //   on: the third state is a record whose model or bone is gone, which is not the same fact as never bound, and the
    //   words say which one it is instead of reading as the first.
    const Reading external_parent = properties_reading_.section("external_parent");
    external_parent_shown_ = external_parent.truth_cell("selected");
    external_parent_node_ = external_parent.text_cell("node");
    external_parent_model_identity_ = external_parent.text_cell("model");
    external_parent_frame_ = static_cast<FrameIndex>(external_parent.integer_cell("frame", 0));
    external_parent_bound_ = external_parent.truth_cell("bound");
    external_parent_frames_.clear();
    for (const double frame : external_parent.numbers_cell("records"))
        external_parent_frames_.push_back(static_cast<FrameIndex>(frame));
    if (!external_parent_shown_) {
        external_parent_state_.clear();
        external_parent_text_.clear();
        external_parent_records_.clear();
    } else {
        const QString model = QString::fromStdString(external_parent.text_cell("target_model"));
        const QString bone = QString::fromStdString(external_parent.text_cell("target_bone"));
        if (!external_parent_bound_) {
            external_parent_state_ = "unbound";
            external_parent_text_ = mmdm::gui::tr("prop.external_parent_unbound").toStdString();
        } else if (external_parent.truth_cell("alive")) {
            external_parent_state_ = "bound";
            external_parent_text_ = mmdm::gui::tr("prop.external_parent_bound").arg(model, bone).toStdString();
        } else {
            external_parent_state_ = "dead";
            external_parent_text_ = mmdm::gui::tr("prop.external_parent_dead").arg(model, bone).toStdString();
        }
        const QString node = QString::fromStdString(external_parent_node_);
        if (external_parent_frames_.empty()) {
            external_parent_records_ = mmdm::gui::tr("prop.external_parent_records_none").arg(node).toStdString();
        } else {
            QStringList frames;
            for (const FrameIndex frame : external_parent_frames_)
                frames.push_back(QString::number(frame));
            external_parent_records_ = mmdm::gui::tr("prop.external_parent_records")
                                           .arg(node)
                                           .arg(frames.join(QStringLiteral(", ")))
                                           .toStdString();
        }
    }

    const std::string source = camera.text_cell("source");
    camera_line_ = camera.truth_cell("selected")
                       ? mmdm::gui::tr("prop.camera_line")
                             .arg(camera.integer_cell("frame", -1))
                             .arg(QString::fromStdString(source.empty() ? std::string("-") : source))
                             .arg(camera.truth_cell("perspective") ? mmdm::gui::tr("prop.camera.perspective_on")
                                                                   : mmdm::gui::tr("prop.camera.perspective_off"))
                             .toStdString()
                       : std::string();
}

//   The numbers and the two lines come from the properties answer of the selection, and each page opens or closes on
//   its own subject: the bone's two pages on a bone being selected, the morph's on a morph, the camera's on the scene
//   camera being the selection.
void PropertiesPanel::refresh_cells(const Reading &properties_reading) {
    const Reading pose = properties_reading.section("pose");
    const Reading morph = properties_reading.section("morph");
    const Reading camera = properties_reading.section("camera");
    const bool pose_ok = pose.truth_cell("ok");
    const bool camera_selected = camera.truth_cell("selected");
    const bool morph_selected = morph.truth_cell("selected");

    const std::vector<double> translation = pose.numbers_cell("translation");
    const std::vector<double> rotation = pose.numbers_cell("rotation");
    const double pose_numbers[static_cast<std::size_t>(PoseComponent::kCount)] = {
        translation.size() == 3 ? translation[0] : 0.0, translation.size() == 3 ? translation[1] : 0.0,
        translation.size() == 3 ? translation[2] : 0.0, rotation.size() == 4 ? rotation[0] : 0.0,
        rotation.size() == 4 ? rotation[1] : 0.0,       rotation.size() == 4 ? rotation[2] : 0.0,
        rotation.size() == 4 ? rotation[3] : 1.0};
    //   A refresh never rewrites a number the hand is inside of, and the four rotation cells are one number: while one
    //   of them holds the keyboard the other three keep the values the hand found, and the confirm writes all four.
    const bool typing_a_rotation = a_rotation_cell_holds_keyboard();
    const bool can_translate = pose_ok && pose.truth_cell("can_translate");
    const bool can_rotate = pose_ok && pose.truth_cell("can_rotate");
    for (std::size_t at = 0; at < static_cast<std::size_t>(PoseComponent::kCount); ++at) {
        const PoseComponent one = static_cast<PoseComponent>(at);
        const std::string component = pose_component_name(one);
        const bool a_rotation = pose_component_is_a_rotation(one);
        if (!(typing_a_rotation && a_rotation))
            show_a_number(component, pose_ok ? pose_numbers[at] : 0.0);
        model_->put_enabled(model_->row_of(component), a_rotation ? can_rotate : can_translate);
    }

    const std::string morph_cell = morph_component();
    model_->put_enabled(model_->row_of(morph_cell), morph.truth_cell("ok"));
    show_a_number(morph_cell, morph.number_cell("weight"));

    const std::vector<double> look_at = camera.numbers_cell("look_at");
    const std::vector<double> camera_rotation_cells = camera.numbers_cell("rotation");
    //   One slot per cell of the camera's set, in that set's own order: the three look-at, the four rotation, the
    //   distance and the field of view. The switch is read on its own line below, because it is no number.
    std::array<double, static_cast<std::size_t>(CameraComponent::kCount)> camera_numbers{};
    const auto a_camera_number = [&camera_numbers](CameraComponent component, double value) {
        camera_numbers[static_cast<std::size_t>(component)] = value;
    };
    a_camera_number(CameraComponent::LookAtX, look_at.size() == 3 ? look_at[0] : 0.0);
    a_camera_number(CameraComponent::LookAtY, look_at.size() == 3 ? look_at[1] : 0.0);
    a_camera_number(CameraComponent::LookAtZ, look_at.size() == 3 ? look_at[2] : 0.0);
    a_camera_number(CameraComponent::RotationX, camera_rotation_cells.size() == 4 ? camera_rotation_cells[0] : 0.0);
    a_camera_number(CameraComponent::RotationY, camera_rotation_cells.size() == 4 ? camera_rotation_cells[1] : 0.0);
    a_camera_number(CameraComponent::RotationZ, camera_rotation_cells.size() == 4 ? camera_rotation_cells[2] : 0.0);
    a_camera_number(CameraComponent::RotationW, camera_rotation_cells.size() == 4 ? camera_rotation_cells[3] : 0.0);
    a_camera_number(CameraComponent::Distance, camera.number_cell("distance"));
    a_camera_number(CameraComponent::Fov, camera.number_cell("fov_degrees"));
    for (std::size_t at = 0; at < static_cast<std::size_t>(CameraComponent::kCount); ++at) {
        const CameraComponent one = static_cast<CameraComponent>(at);
        if (camera_component_is_a_switch(one))
            continue;
        const double stored = camera_selected ? camera_numbers[at] : 0.0;
        show_a_number(camera_component_name(one), as_shown(panel_field_of(one), stored));
    }
    perspective_ = camera_selected && camera.truth_cell("perspective");

    //   The IK switch stands under the bone page, on the one chain whose goal the selection is - the IK bone of a chain
    //   the model derives, the goal controller of a chain this tool planned - and a selection that is no chain's goal
    //   has no such cell, so the box is not on the panel at all rather than a box about nothing.
    const Reading ik = properties_reading.section("ik");
    ik_shown_ = ik.truth_cell("selected");
    ik_driven_ = ik.truth_cell("driven");
    ik_chain_ = ik.text_cell("chain");
    ik_bone_ = ik.text_cell("switch_bone");
    //   The three cells say which record this frame carries: a frame the line names holds the record the driven bit says,
    //   and a frame it does not name carries none - which reads on, but is not the same fact as a record that says on.
    ik_frame_ = static_cast<FrameIndex>(ik.integer_cell("frame", 0));
    const bool carries = ik_shown_ && std::find(ik_frames_.begin(), ik_frames_.end(), ik_frame_) != ik_frames_.end();
    ik_state_ = !carries ? ik_none_component() : (ik_driven_ ? ik_on_component() : ik_off_component());

    refresh_external_parent(properties_reading.section("external_parent"));

    visible_.bone = pose_ok;
    visible_.transform = pose_ok;
    visible_.morph = morph_selected;
    visible_.camera = camera_selected;
}

//   The two dropdowns of the external parent cell: the models the node could hang on stand in the cell's own reading,
//   and the bones of the model the first box was left on are asked for once and held - a skeleton does not follow the
//   action, so the list is answered when the box moves and not on every publish. A choice the scene no longer offers goes
//   back to the first one it does.
void PropertiesPanel::refresh_external_parent(const Reading &cell) {
    std::vector<TargetCandidate> models;
    for (const Reading &one : cell.sections_cell("models"))
        models.push_back(TargetCandidate{one.text_cell("model"), one.text_cell("label")});
    external_parent_models_ = std::move(models);
    const bool chosen_stands =
        std::any_of(external_parent_models_.begin(), external_parent_models_.end(),
                    [this](const TargetCandidate &one) { return one.model == external_parent_model_; });
    if (!chosen_stands)
        external_parent_model_ =
            external_parent_models_.empty() ? std::string() : external_parent_models_.front().model;
    if (!external_parent_shown_ || external_parent_model_.empty()) {
        external_parent_bones_.clear();
        external_parent_bones_for_.clear();
        external_parent_bone_.clear();
        return;
    }
    if (external_parent_bones_for_ != external_parent_model_)
        ask_for_the_bones();
    if (std::find(external_parent_bones_.begin(), external_parent_bones_.end(), external_parent_bone_) ==
        external_parent_bones_.end())
        external_parent_bone_ = external_parent_bones_.empty() ? std::string() : external_parent_bones_.front();
}

void PropertiesPanel::ask_for_the_bones() {
    std::vector<std::string> bones;
    std::string problem;
    external_parent_bones_for_ = external_parent_model_;
    external_parent_bones_.clear();
    external_parent_bone_.clear();
    if (targets_)
        targets_(external_parent_model_, &bones, &problem);
    external_parent_bones_ = std::move(bones);
    if (!external_parent_bones_.empty())
        external_parent_bone_ = external_parent_bones_.front();
}

void PropertiesPanel::external_parent_model_chosen(int index) {
    if (index < 0 || static_cast<std::size_t>(index) >= external_parent_models_.size())
        return;
    const std::string model = external_parent_models_[static_cast<std::size_t>(index)].model;
    if (model == external_parent_model_)
        return;
    external_parent_model_ = model;
    ask_for_the_bones();
    emit changed();
}

void PropertiesPanel::external_parent_bone_chosen(int index) {
    if (index < 0 || static_cast<std::size_t>(index) >= external_parent_bones_.size())
        return;
    const std::string bone = external_parent_bones_[static_cast<std::size_t>(index)];
    if (bone == external_parent_bone_)
        return;
    external_parent_bone_ = bone;
    emit changed();
}

QStringList PropertiesPanel::external_parent_model_labels_q() const {
    QStringList out;
    for (const TargetCandidate &one : external_parent_models_)
        out.push_back(QString::fromStdString(one.label));
    return out;
}

int PropertiesPanel::external_parent_model_index() const {
    for (std::size_t at = 0; at < external_parent_models_.size(); ++at) {
        if (external_parent_models_[at].model == external_parent_model_)
            return static_cast<int>(at);
    }
    return -1;
}

QStringList PropertiesPanel::external_parent_bones_q() const {
    QStringList out;
    for (const std::string &one : external_parent_bones_)
        out.push_back(QString::fromStdString(one));
    return out;
}

int PropertiesPanel::external_parent_bone_index() const {
    for (std::size_t at = 0; at < external_parent_bones_.size(); ++at) {
        if (external_parent_bones_[at] == external_parent_bone_)
            return static_cast<int>(at);
    }
    return -1;
}

bool PropertiesPanel::external_parent_can_bind() const {
    return external_parent_shown_ && !external_parent_model_.empty() && !external_parent_bone_.empty();
}

void PropertiesPanel::refresh(const std::string &state_reading, const std::string &properties_reading) {
    state_reading_ = Reading(state_reading);
    properties_reading_ = Reading(properties_reading);
    refresh_lines();
    refresh_cells(properties_reading_);
    emit changed();
}

void PropertiesPanel::retranslate() {
    if (curve_ != nullptr)
        curve_->retranslate();
    for (int row = 0; row < model_->rows(); ++row) {
        const PropertiesModel::Row *one = model_->row(row);
        if (one != nullptr)
            model_->put_label(row, label_of(one->component));
    }
    refresh_lines();
    emit changed();
}

PropertiesPanel::LiveFields PropertiesPanel::live_fields() const {
    LiveFields live;
    live.pose_line = pose_line_;
    live.visible = visible_;
    const auto a_cell = [this](const std::string &component) {
        Cell cell;
        cell.component = component;
        if (const PropertiesModel::Row *one = model_->row(model_->row_of(component))) {
            cell.value = a_number(one->text);
            cell.enabled = one->enabled;
            cell.text = one->text;
        }
        return cell;
    };
    for (std::size_t slot = 0; slot < static_cast<std::size_t>(PoseComponent::kCount); slot++)
        live.values.push_back(a_cell(pose_component_name(static_cast<PoseComponent>(slot))));
    live.morph = selected_morph();
    if (const PropertiesModel::Row *one = model_->row(model_->row_of(morph_component()))) {
        live.morph_weight = a_number(one->text);
        live.morph_enabled = one->enabled;
        live.morph_text = one->text;
    }
    live.camera_line = camera_line_;
    live.camera_perspective = perspective_;
    live.ik_shown = ik_shown_;
    live.ik_chain = ik_chain_;
    live.ik_bone = ik_bone_;
    live.ik_driven = ik_driven_;
    live.ik_frames = ik_frames_;
    live.ik_records = ik_records_;
    live.ik_frame = ik_frame_;
    live.ik_state = ik_state_;
    live.external_parent_shown = external_parent_shown_;
    live.external_parent_node = external_parent_node_;
    live.external_parent_model_identity = external_parent_model_identity_;
    live.external_parent_frame = external_parent_frame_;
    live.external_parent_state = external_parent_state_;
    live.external_parent_text = external_parent_text_;
    live.external_parent_frames = external_parent_frames_;
    live.external_parent_records = external_parent_records_;
    live.external_parent_models = external_parent_models_;
    live.external_parent_model = external_parent_model_;
    live.external_parent_bones = external_parent_bones_;
    live.external_parent_bone = external_parent_bone_;
    for (std::size_t slot = 0; slot < static_cast<std::size_t>(CameraComponent::kCount); slot++) {
        const CameraComponent one = static_cast<CameraComponent>(slot);
        if (camera_component_is_a_switch(one))
            continue;
        Cell cell = a_cell(camera_component_name(one));
        cell.enabled = visible_.camera;
        live.camera_values.push_back(cell);
    }
    live.problem = problem_;
    return live;
}

std::string PropertiesPanel::selected_morph() const { return morph_cell_belongs_to_; }

std::string PropertiesPanel::field_text(const std::string &component) const {
    const PropertiesModel::Row *one = model_->row(model_->row_of(component));
    return one != nullptr ? one->text : std::string();
}

//   One cell's words land in the cell's own row and nowhere else: the scene is told when something other than the hand
//   wrote them, because a cell holding the keyboard keeps what the hand put there.
void PropertiesPanel::put_text(int row, const std::string &text, bool tell_scene) {
    const PropertiesModel::Row *cell = model_->row(row);
    if (cell == nullptr)
        return;
    const std::string component = cell->component;
    if (cell->text == text)
        return;
    model_->put_text(row, text);
    model_->put_value(row, a_number(text));
    if (tell_scene)
        emit cell_was_written(QString::fromStdString(component), QString::fromStdString(text));
}

void PropertiesPanel::show_a_number(const std::string &component, double value) {
    if (cell_holds_keyboard(component))
        return;
    //   The curve's four cells hold whole bytes, so a refresh writes them whole: six decimals would print a number
    //   nobody can type back into the same cell.
    const std::string text = is_a_curve_component(component)
                                 ? QString::number(static_cast<long long>(std::llround(value))).toStdString()
                                 : number_text(value);
    put_text(model_->row_of(component), text, true);
}

//   One of the four numbers the curve's active channel carries. A refresh leaves a cell that holds the keyboard alone;
//   the confirm is the one write that goes past that gate, because it is the hand closing the cell and not a refresh.
void PropertiesPanel::put_curve_number(const std::string &component, bool past_the_keyboard) {
    const CurveChannel *active = curve_ != nullptr ? curve_->active() : nullptr;
    if (active == nullptr)
        return;
    const InterpolationCurve &curve = curve_->shown_curve();
    int value = curve.y2;
    if (component == kTheCurveComponents[0])
        value = curve.x1;
    else if (component == kTheCurveComponents[1])
        value = curve.y1;
    else if (component == kTheCurveComponents[2])
        value = curve.x2;
    const std::string text = QString::number(value).toStdString();
    if (past_the_keyboard)
        put_text(model_->row_of(component), text, true);
    else
        show_a_number(component, value);
}

void PropertiesPanel::show_curve_numbers() {
    const bool a_curve_stands = curve_ != nullptr && curve_->reading().editable;
    for (const char *one : kTheCurveComponents) {
        model_->put_enabled(model_->row_of(one), a_curve_stands);
        if (a_curve_stands)
            put_curve_number(one, false);
    }
}

void PropertiesPanel::show_curve(const CurveReading &reading) {
    if (curve_ == nullptr)
        return;
    curve_->show_reading(reading);
    show_curve_numbers();
}

void PropertiesPanel::type_into(const std::string &component, const std::string &text) {
    put_text(model_->row_of(component), text, true);
}

void PropertiesPanel::show_confirmed(const std::string &component, double value) {
    put_text(model_->row_of(component), number_text(value), true);
}

void PropertiesPanel::note_focus(const QString &component, bool holds) {
    const std::string name = component.toStdString();
    if (holds)
        focused_ = name;
    else if (focused_ == name)
        focused_.clear();
}

void PropertiesPanel::cell_edited(const QString &component, const QString &text) {
    const std::string name = component.toStdString();
    const std::string typed = text.toStdString();
    put_text(model_->row_of(name), typed, false);
    if (is_a_curve_component(name)) {
        if (curve_ != nullptr)
            curve_->type_into(name, typed);
        return;
    }
    std::string problem;
    preview(name, a_number(typed), &problem);
}

void PropertiesPanel::cell_confirmed(const QString &component) {
    const std::string name = component.toStdString();
    std::string problem;
    if (commit(name, a_number(field_text(name)), EditPhase::Commit, &problem))
        closed_ = name;
}

//   The keyboard left a cell without a Return: what can be confirmed is, and what cannot is cancelled. A number the
//   door refuses (four rotation cells holding the zero quaternion, a scene with no bone under the cells) is one the
//   hand cannot close at all, so the candidate is dropped and the picture stands on the keys it had; the sentence the
//   refusal came with is what the panel says above its pages. The cell has already let the keyboard go by the time this
//   arrives, so a refresh puts the number the keys hold back into it.
void PropertiesPanel::cell_left(const QString &component) {
    const std::string name = component.toStdString();
    if (focused_ == name)
        focused_.clear();
    if (closed_ == name) {
        closed_.clear();
        return;
    }
    std::string problem;
    if (commit(name, a_number(field_text(name)), EditPhase::Blur, &problem))
        return;
    cancel(name);
}

//   A step is one arrow or one notch of a drag: the panel is the one place the notches are added, and the window is
//   what turns the number it landed on into a call. A step writes no key of its own, so it needs no phase of its own
//   here: the number stands as the candidate until a Return or a click elsewhere closes it.
void PropertiesPanel::cell_stepped(const QString &component, double notches) {
    std::string refused;
    const bool landed = step_ ? step_(component.toStdString(), notches, &refused) : false;
    //   A curve's refusals stand beside its plot, where the section keeps them until a gesture lands.
    if (is_a_curve_component(component.toStdString()))
        return;
    say_problem(landed ? std::string() : refused);
}

QString PropertiesPanel::curve_cell_label(const QString &component) const {
    return mmdm::gui::tr(TextBuilder().literal("prop.component.").literal(component.toStdString()).take());
}

void PropertiesPanel::perspective_toggled(bool checked) {
    std::string problem;
    commit(camera_component_name(CameraComponent::Perspective), checked ? 1.0 : 0.0, EditPhase::Commit, &problem);
}

bool PropertiesPanel::step_cell(const std::string &component, double notches, double *landed) {
    const int row = model_->row_of(component);
    const PropertiesModel::Row *cell = model_->row(row);
    if (cell == nullptr || !cell->enabled)
        return false;
    const double next = a_number(cell->text) + notches * notch_of(component);
    put_text(row, number_text(next), true);
    if (landed != nullptr)
        *landed = next;
    return true;
}

bool PropertiesPanel::cell_holds_keyboard(const std::string &component) const {
    return !focused_.empty() && focused_ == component;
}

bool PropertiesPanel::a_rotation_cell_holds_keyboard() const { return is_a_rotation(focused_); }

//   What a field's call refused with is a cell of this panel like any other: it stands until a field call lands, so a
//   number that did not land is never a silence. A preview is answered the same way, because a weight or a framing the
//   candidate could not hold leaves the picture standing where it was.
void PropertiesPanel::show_problem(const std::string &problem) {
    say_problem(problem);
    emit changed();
}

bool PropertiesPanel::commit(const std::string &component, double value, EditPhase phase, std::string *problem) {
    if (is_a_curve_component(component)) {
        if (curve_ == nullptr)
            return false;
        curve_->land_cell(component, field_text(component), problem);
        put_curve_number(component, true);
        return true;
    }
    std::string refused;
    const bool landed = commit_ ? commit_(component, value, phase, problem != nullptr ? problem : &refused) : false;
    say_problem(landed ? std::string() : (problem != nullptr ? *problem : refused));
    return landed;
}

bool PropertiesPanel::preview(const std::string &component, double value, std::string *problem) {
    std::string refused;
    const bool held = preview_ ? preview_(component, value, problem != nullptr ? problem : &refused) : false;
    say_problem(held ? std::string() : (problem != nullptr ? *problem : refused));
    return held;
}

void PropertiesPanel::say_problem(const std::string &problem) {
    if (problem_ == problem)
        return;
    problem_ = problem;
    emit changed();
}

void PropertiesPanel::cancel(const std::string &component) {
    if (cancel_)
        cancel_(component);
}

}
}
