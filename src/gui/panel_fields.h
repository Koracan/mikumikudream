#pragma once

#include "eval/camera_components.h"
#include "eval/pose_components.h"

#include "io/text_builder.h"
#include "operators/text_lists.h"

#include <cstddef>
#include <iterator>
#include <string>
#include <string_view>

namespace mmdm {
namespace gui {

//   One cell the properties panel drives. The three sets are closed sets of their own, and this is the union a field
//   call names: a pose cell, the morph weight, or one of the scene camera's numbers.
enum class PanelFieldKind { Pose, Morph, Camera };

struct PanelField {
    PanelFieldKind kind = PanelFieldKind::Pose;
    PoseComponent pose = PoseComponent::Px;
    CameraComponent camera = CameraComponent::LookAtX;
};

inline constexpr const char *kMorphFieldName = "morph";

inline constexpr PanelField kTheMorphField{PanelFieldKind::Morph, PoseComponent::Px, CameraComponent::LookAtX};

inline constexpr PanelField panel_field_of(PoseComponent component) {
    return PanelField{PanelFieldKind::Pose, component, CameraComponent::LookAtX};
}

inline constexpr PanelField panel_field_of(CameraComponent component) {
    return PanelField{PanelFieldKind::Camera, PoseComponent::Px, component};
}

inline constexpr std::size_t kPanelFieldCount =
    static_cast<std::size_t>(PoseComponent::kCount) + 1 + static_cast<std::size_t>(CameraComponent::kCount);

//   The field one slot of a declaration's value list names, in the order it lists them: the pose cells, the weight, the
//   camera's numbers.
inline constexpr PanelField panel_field_at(std::size_t slot) {
    const std::size_t poses = static_cast<std::size_t>(PoseComponent::kCount);
    if (slot < poses)
        return panel_field_of(static_cast<PoseComponent>(slot));
    if (slot == poses)
        return kTheMorphField;
    return panel_field_of(static_cast<CameraComponent>(slot - poses - 1));
}

inline const char *panel_field_name(PanelField field) {
    if (field.kind == PanelFieldKind::Pose)
        return pose_component_name(field.pose);
    if (field.kind == PanelFieldKind::Camera)
        return camera_component_name(field.camera);
    return kMorphFieldName;
}

//   The field a name stands for: the one reading of the words a call hands in.
inline bool panel_field_from(std::string_view text, PanelField *out) {
    for (std::size_t slot = 0; slot < kPanelFieldCount; slot++) {
        const PanelField field = panel_field_at(slot);
        if (text != panel_field_name(field))
            continue;
        *out = field;
        return true;
    }
    return false;
}

//   The value list a parameter declaration spells for this set.
inline std::string panel_field_values(std::string_view separator) {
    io::TextBuilder out;
    for (std::size_t slot = 0; slot < kPanelFieldCount; slot++) {
        if (slot != 0)
            out.literal(separator);
        out.literal(panel_field_name(panel_field_at(slot)));
    }
    return out.take();
}

//   The parts of editing one field call drives: the keyboard inside a cell, one notch of a step key, the Return a cell
//   takes, the keyboard leaving it, and the cancel that drops what the hand never closed. The middle two close the
//   number alike and differ in what closed the cell.
enum class EditPhase { Typing, Step, Commit, Blur, Cancel, kCount };

inline constexpr const char *kEditPhaseNames[] = {"typing", "step", "commit", "blur", "cancel"};
static_assert(std::size(kEditPhaseNames) == static_cast<std::size_t>(EditPhase::kCount));

inline const char *edit_phase_name(EditPhase phase) { return kEditPhaseNames[static_cast<std::size_t>(phase)]; }

inline bool edit_phase_from(std::string_view text, EditPhase *out) {
    for (std::size_t slot = 0; slot < static_cast<std::size_t>(EditPhase::kCount); slot++) {
        if (text != kEditPhaseNames[slot])
            continue;
        *out = static_cast<EditPhase>(slot);
        return true;
    }
    return false;
}

inline std::string edit_phase_values(std::string_view separator) {
    io::TextBuilder out;
    operators::write_joined(out, kEditPhaseNames, std::size(kEditPhaseNames), separator);
    return out.take();
}

//   The two phases a curve gesture has: hold puts a draft curve into the view, drop takes it out again and leaves every
//   other candidate where it is.
enum class CurvePhase { Hold, Drop, kCount };

inline constexpr const char *kCurvePhaseNames[] = {"hold", "drop"};
static_assert(std::size(kCurvePhaseNames) == static_cast<std::size_t>(CurvePhase::kCount));

inline const char *curve_phase_name(CurvePhase phase) { return kCurvePhaseNames[static_cast<std::size_t>(phase)]; }

inline bool curve_phase_from(std::string_view text, CurvePhase *out) {
    for (std::size_t slot = 0; slot < static_cast<std::size_t>(CurvePhase::kCount); slot++) {
        if (text != kCurvePhaseNames[slot])
            continue;
        *out = static_cast<CurvePhase>(slot);
        return true;
    }
    return false;
}

inline std::string curve_phase_values(std::string_view separator) {
    io::TextBuilder out;
    operators::write_joined(out, kCurvePhaseNames, std::size(kCurvePhaseNames), separator);
    return out.take();
}

}
}
