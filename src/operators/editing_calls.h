#pragma once

#include "core/key_types.h"
#include "core/physics_profile.h"
#include "eval/camera_components.h"
#include "eval/motion_edit.h"
#include "eval/pose_components.h"
#include "operators/answer.h"
#include "operators/gesture_writes.h"
#include "operators/text_lists.h"
#include "session/selection.h"

#include <array>
#include <cstddef>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

namespace mmdm {
namespace operators {

std::string editing_draft_curve_help();
std::string editing_preroll_curve_help();
std::vector<std::string> editing_preroll_seeds();

struct BoneCurves {
    std::array<std::optional<std::array<double, 4>>, kBoneCurveChannelCount> channels;
    auto &operator[](BoneCurveChannel channel) { return channels[static_cast<std::size_t>(channel)]; }
    const auto &operator[](BoneCurveChannel channel) const { return channels[static_cast<std::size_t>(channel)]; }
};

struct KeySetReport {
    std::string name;
    BoneKeyframe key;
    bool changed = false;
    bool inserted = false;
    void write(OperatorData data) const;
};

struct DeletedKeyReport {
    std::string name;
    FrameIndex frame = 0;
    std::size_t keys_left = 0;
    void write(OperatorData data) const;
};

struct RowWritten {
    std::string kind;
    std::string name;
    FrameIndex frame = -1;
    bool held = false;
};

struct PinnedRowsReport {
    std::vector<RowWritten> rows;
    bool changed = false;
    void write(OperatorData data) const;
};

struct DeletedMorphKeyReport {
    std::string morph;
    FrameIndex frame = 0;
    std::size_t keys_left = 0;
    void write(OperatorData data) const;
};

struct DeletedKeysReport {
    std::size_t keys = 0;
    void write(OperatorData data) const;
};

struct MorphKeyReport {
    std::string morph;
    FrameIndex frame = 0;
    double weight = 0.0;
    bool changed = false;
    bool inserted = false;
    void write(OperatorData data) const;
};

struct FoldCounts {
    std::size_t bone_frames = 0;
    std::size_t morph_frames = 0;
    std::size_t ik_frames = 0;
    std::size_t controller_frames = 0;
    std::size_t camera_frames = 0;
    std::size_t records_removed = 0;

    bool folded() const { return bone_frames + morph_frames + ik_frames + controller_frames + camera_frames != 0; }
};

struct FoldRecordsReport {
    FoldCounts counts;
    void write(OperatorData data) const;
};

struct DeletedCameraKeyReport {
    FrameIndex frame = 0;
    std::size_t keys_left = 0;
    void write(OperatorData data) const;
};

struct ProfileReport {
    std::string profile;
    bool stepper = false;
    int substeps = 0;
    bool changed = false;
    void write(OperatorData data) const;
};

struct PhysicsReport {
    bool on = false;
    std::string profile;
    int substeps = 0;
    bool changed = false;
    void write(OperatorData data) const;
};

struct PrerollReport {
    ResolvedPreroll preroll;
    bool changed = false;
    void write(OperatorData data) const;
};

struct IkKeyReport {
    std::string model;
    std::string model_name;
    std::string chain;
    std::string constraint;
    FrameIndex frame = 0;
    bool driven = true;
    std::string switch_bone;
    bool cleared = false;
    bool written = false;
    void write(OperatorData data) const;
};

struct KeyReadReport {
    std::string name;
    FrameIndex frame = 0;
    std::optional<BoneKeyframe> key;
    std::size_t records = 0;
    bool found() const { return records >= 1; }
    bool interpolation_from_file() const { return key.has_value() && key->file_record >= 0; }
    void write(OperatorData data) const;
};

struct MorphKeyReadReport {
    std::string morph;
    FrameIndex frame = 0;
    std::optional<MorphKeyframe> key;
    std::size_t records = 0;
    bool found() const { return records >= 1; }
    void write(OperatorData data) const;
};

struct CameraKeyReadReport {
    FrameIndex frame = 0;
    std::optional<CameraKeyframe> key;
    std::size_t records = 0;
    bool found() const { return records >= 1; }
    void write(OperatorData data) const;
};

struct KeySelectionReport {
    std::vector<session::SelectedKey> held;
    session::SelectedKey anchor;
    session::SelectedKey main;
    void write(OperatorData data) const;
};

struct ExternalParentBindingReport {
    std::string model;
    std::string model_name;
    std::string node;
    FrameIndex frame = 0;
    bool bound = false;
    std::string target_model;
    std::string target_bone;
    bool written = false;
    bool deleted = false;
    void write(OperatorData data) const;
};

struct ExternalParentNodeReport {
    std::string node;
    bool bound = false;
    std::string target_model;
    std::string target_bone;
    bool alive = false;
    std::vector<FrameIndex> records;
};

struct ExternalParentsReport {
    std::string model;
    std::string model_name;
    FrameIndex frame = 0;
    std::vector<ExternalParentNodeReport> rows;
    void write(OperatorData data) const;
};

struct ExternalParentTargetsReport {
    std::string model;
    std::string name;
    std::vector<std::string> bones;
    void write(OperatorData data) const;
};

struct PoseComponentReport {
    std::string bone;
    FrameIndex frame = 0;
    std::string component;
    double value = 0.0;
    session::FixedAxisProjection projection;
    void write(OperatorData data) const;
};

struct HeldCameraReport {
    std::string component;
    FrameIndex frame = 0;
    double value = 0.0;
    void write(OperatorData data) const;
};

struct HeldMorphReport {
    std::string morph;
    FrameIndex frame = 0;
    double weight = 0.0;
    bool clamped = false;
    void write(OperatorData data) const;
};

struct CurveHeldReport {
    bool held = false;
    CurvePhase phase = CurvePhase::Hold;
    FrameIndex frame = 0;
    std::string name;
    std::vector<std::string> channels;
    void write(OperatorData data) const;
};

struct PrerollCurveHeldReport {
    bool held = false;
    CurvePhase phase = CurvePhase::Hold;
    InterpolationCurve curve;
    void write(OperatorData data) const;
};

}
}
