import mmdm.gizmo;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;

import mmdm.text;
#include "gui/window.h"

#include "gui/curve_section.h"
#include "gui/panel_fields.h"

#include "io/data_sink.h"
import mmdm.operators;

#include <algorithm>
#include <array>
#include <string>
#include <string_view>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

//   A morph weight lives in [0, 1], which is the morph-key door's domain: the cell lets any number be typed and this
//   layer names the same two ends the door does.
constexpr double kTheWeightLow = 0.0;
constexpr double kTheWeightHigh = 1.0;

class PoseHeldSink : public io::NullSink {
  public:
    const std::array<double, 4> *rotation() const { return rotation_count_ == 4 ? &rotation_ : nullptr; }

    void key(std::string_view name) override { key_ = name; }

    void begin_array() override {
        if (key_ == "rotation")
            rotation_count_ = 0;
    }

    void number(double value) override {
        if (key_ == "rotation" && rotation_count_ < 4)
            rotation_[static_cast<std::size_t>(rotation_count_++)] = value;
    }

  private:
    std::string_view key_;
    std::array<double, 4> rotation_{};
    int rotation_count_ = 0;
};

bool a_call_landed(const operators::Error &error, std::string *problem) {
    if (!error)
        return true;
    if (problem != nullptr)
        *problem = *error;
    return false;
}

}

//   The cells a pose confirm writes back: a rotation is one number in four cells, and making it unit (or projecting it
//   onto the fixed axis) moves all four, so the whole quaternion the answer carries is shown and not only the cell that
//   was typed. A translation cell is its own number and shows the one it landed.
void show_confirmed_pose(PropertiesPanel &panel, const std::string &component, double typed,
                         const std::array<double, 4> *rotation) {
    PanelField field;
    const bool a_rotation = panel_field_from(component, &field) && field.kind == PanelFieldKind::Pose &&
                            pose_component_is_a_rotation(field.pose);
    if (!a_rotation || rotation == nullptr) {
        panel.show_confirmed(component, typed);
        return;
    }
    panel.show_confirmed(pose_component_name(PoseComponent::Rx), (*rotation)[0]);
    panel.show_confirmed(pose_component_name(PoseComponent::Ry), (*rotation)[1]);
    panel.show_confirmed(pose_component_name(PoseComponent::Rz), (*rotation)[2]);
    panel.show_confirmed(pose_component_name(PoseComponent::Rw), (*rotation)[3]);
}

bool MainWindow::land_a_field(const std::string &component, double value, EditPhase phase, std::string *problem) {
    const bool typing = phase == EditPhase::Typing;
    if (component == PropertiesPanel::morph_component()) {
        const std::string morph = properties_ != nullptr ? properties_->selected_morph() : std::string();
        const double confirmed = std::clamp(value, kTheWeightLow, kTheWeightHigh);
        const auto result = call(operators::op::_edit_morph{.morph = morph, .weight = confirmed});
        if (!a_call_landed(result, problem))
            return false;
        if (!typing && properties_ != nullptr)
            properties_->show_confirmed(component, confirmed);
        return true;
    }
    if (PropertiesPanel::is_a_camera_component(component)) {
        const auto result = call(
            operators::op::_edit_camera{.component = component, .value = PropertiesPanel::as_stored(component, value)});
        if (!a_call_landed(result, problem))
            return false;
        if (!typing && properties_ != nullptr)
            properties_->show_confirmed(component, value);
        return true;
    }
    if (properties_ == nullptr) {
        if (problem != nullptr)
            *problem = "this run has no properties panel, so there are no pose cells to hold";
        return false;
    }
    const auto cells = properties_->pose_cell_numbers();
    const bool confirming = phase == EditPhase::Commit || phase == EditPhase::Blur;
    PoseHeldSink sink;
    const auto result = call_into(sink, operators::op::_hold_pose{
                                            .px = cells[static_cast<std::size_t>(PoseComponent::Px)],
                                            .py = cells[static_cast<std::size_t>(PoseComponent::Py)],
                                            .pz = cells[static_cast<std::size_t>(PoseComponent::Pz)],
                                            .rx = cells[static_cast<std::size_t>(PoseComponent::Rx)],
                                            .ry = cells[static_cast<std::size_t>(PoseComponent::Ry)],
                                            .rz = cells[static_cast<std::size_t>(PoseComponent::Rz)],
                                            .rw = cells[static_cast<std::size_t>(PoseComponent::Rw)],
                                            .confirming = confirming,
                                        });
    if (!a_call_landed(result, problem))
        return false;
    if (confirming)
        show_confirmed_pose(*properties_, component, value, sink.rotation());
    return true;
}

//   A step lands on the door the cell already has: the panel adds the notches, and the number it landed on is held by
//   the door that holds that cell.
bool MainWindow::step_a_field(const std::string &component, double notches, std::string *problem) {
    if (PropertiesPanel::is_a_curve_component(component))
        return curve() != nullptr && curve()->step_a_number(component, notches, problem);
    double landed = 0.0;
    if (properties_ == nullptr || !properties_->step_cell(component, notches, &landed)) {
        if (problem != nullptr)
            *problem = TextBuilder()
                           .literal("the cell '")
                           .literal(component)
                           .literal("' holds no number a step could move")
                           .take();
        return false;
    }
    return land_a_field(component, landed, EditPhase::Step, problem);
}

}
}
