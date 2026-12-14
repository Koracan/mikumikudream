#include "gui/window.h"

#include "gui/curve_section.h"
#include "gui/panel_fields.h"
#include "gui/reading_text.h"

#include "core/text_builder.h"
#include "operators/param.h"
#include "operators/table.h"

#include <algorithm>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

//   A morph weight lives in [0, 1], which is the morph-key door's domain: the cell lets any number be typed and this
//   layer names the same two ends the door does.
constexpr double kTheWeightLow = 0.0;
constexpr double kTheWeightHigh = 1.0;

}

//   The cells a pose confirm writes back: a rotation is one number in four cells, and making it unit (or projecting it
//   onto the fixed axis) moves all four, so the whole quaternion the answer carries is shown and not only the cell that
//   was typed. A translation cell is its own number and shows the one it landed.
void show_confirmed_pose(PropertiesPanel &panel, const std::string &component, double typed,
                         const std::string &answer) {
    PanelField field;
    const bool a_rotation = panel_field_from(component, &field) && field.kind == PanelFieldKind::Pose &&
                            pose_component_is_a_rotation(field.pose);
    const std::vector<double> rotation = a_rotation ? Reading(answer).numbers_cell("rotation") : std::vector<double>();
    if (rotation.size() != 4) {
        panel.show_confirmed(component, typed);
        return;
    }
    panel.show_confirmed(pose_component_name(PoseComponent::Rx), rotation[0]);
    panel.show_confirmed(pose_component_name(PoseComponent::Ry), rotation[1]);
    panel.show_confirmed(pose_component_name(PoseComponent::Rz), rotation[2]);
    panel.show_confirmed(pose_component_name(PoseComponent::Rw), rotation[3]);
}

bool MainWindow::land_a_field(const std::string &component, double value, EditPhase phase, std::string *problem) {
    const bool typing = phase == EditPhase::Typing;
    operators::Params params;
    const char *entry = "_hold_pose";
    double confirmed = value;
    bool show_it = false;
    bool a_pose_held = false;
    //   A parameter's text is a view of what this call wrote, so the text below has to outlive the call itself.
    std::string morph;
    if (component == PropertiesPanel::morph_component()) {
        entry = "_edit_morph";
        morph = properties_ != nullptr ? properties_->selected_morph() : std::string();
        operators::put_param(params, entry, operators::kMorph, morph);
        confirmed = std::clamp(value, kTheWeightLow, kTheWeightHigh);
        operators::put_param(params, entry, operators::kWeight, confirmed);
        show_it = !typing;
    } else if (PropertiesPanel::is_a_camera_component(component)) {
        entry = "_edit_camera";
        show_it = !typing;
        operators::put_param(params, entry, operators::kComponent, component);
        operators::put_param(params, entry, operators::kValue, PropertiesPanel::as_stored(component, confirmed));
    } else {
        if (properties_ == nullptr) {
            if (problem != nullptr)
                *problem = "this run has no properties panel, so there are no pose cells to hold";
            return false;
        }
        const auto cells = properties_->pose_cell_numbers();
        for (std::size_t at = 0; at < cells.size(); at++)
            operators::put_param(params, entry, pose_component_name(static_cast<PoseComponent>(at)), cells[at]);
        const bool confirming = phase == EditPhase::Commit || phase == EditPhase::Blur;
        operators::put_param(params, entry, operators::kConfirming, confirming);
        a_pose_held = confirming;
    }
    operators::OperatorResult answer;
    std::string answer_text;
    const operators::CallStatus status = call(entry, params, answer, &answer_text);
    if (status != operators::CallStatus::Ran || !answer.ok) {
        if (problem != nullptr)
            *problem = answer.error.empty() ? operators::call_status_text(status, answer.ok) : answer.error;
        return false;
    }
    if (a_pose_held && properties_ != nullptr)
        show_confirmed_pose(*properties_, component, value, answer_text);
    else if (show_it && properties_ != nullptr)
        properties_->show_confirmed(component, confirmed);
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
