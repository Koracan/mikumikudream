#pragma once

#include "operators/answer.h"
#include "operators/picture.h"
#include "operators/reading_text.h"
#include "session/view.h"

#include <string>
#include <string_view>
#include <vector>

namespace mmdm {
namespace operators {

struct SelectionFields {
    std::string model;
    std::vector<std::string> bones;
    long long main_bone = -1;
    std::string main_bone_name;
    std::vector<std::string> morphs;
    std::string main_morph;
    std::string controller;
    bool camera = false;
    long long keys = 0;
};

struct PreviewReport {
    std::string preview;
    bool changed = false;
    void write(OperatorData data) const;
};

struct DeviceReport {
    std::string device;
    bool changed = false;
    void write(OperatorData data) const;
};

struct AttachmentReport {
    bool attached = false;
    FrameIndex frame = 0;
    std::string source;
    bool changed = false;
    void write(OperatorData data) const;
};

struct CandidateDiscardedReport {
    long long bones = 0;
    long long morphs = 0;
    bool camera = false;
    void write(OperatorData data) const;
};

struct ViewMovementReport {
    std::string gesture;
    bool attached = false;
    double dx = 0.0;
    double dy = 0.0;
    int steps = 0;
    bool changed = false;
    void write(OperatorData data) const;
};

struct PlaybackReport {
    bool playing = false;
    FrameIndex frame = 0;
    bool changed = false;
    void write(OperatorData data) const;
};

struct RowSelectedReport {
    std::string row;
    values::RowKind kind = values::RowKind::Bone;
    values::SelectMode mode = values::SelectMode::Replace;
    std::string bone;
    int bone_index = -1;
    std::string morph;
    SelectionFields selection;
    bool changed = false;
    void write(OperatorData data) const;
};

struct KeySelectedReport {
    std::string row;
    FrameIndex frame = 0;
    values::SelectMode mode = values::SelectMode::Replace;
    long long keys = 0;
    bool changed = false;
    void write(OperatorData data) const;
};

struct KeySelectionEmptiedReport {
    long long keys = 0;
    long long keys_cleared = 0;
    void write(OperatorData data) const;
};

struct KeyBlockSelectedReport {
    std::string row;
    values::SelectMode mode = values::SelectMode::Replace;
    long long frames = 0;
    long long keys = 0;
    bool changed = false;
    void write(OperatorData data) const;
};

struct SelectionReport {
    SelectionFields selection;
    bool changed = false;
    void write(OperatorData data) const;
};

struct PanelReport {
    session::AppPanel panel = session::AppPanel::Viewport;
    session::AppViewFlags panels;
    bool changed = false;
    void write(OperatorData data) const;
};

struct DisplayReport {
    bool gizmo = false;
    bool grid = false;
    bool axes = false;
    bool overlay = false;
    bool changed = false;
    void write(OperatorData data) const;
};

struct PickReport {
    PickReading reading;
    void write(OperatorData data) const;
};

struct RenderedPartColour {
    long long group = 0;
    std::string material;
    long long red = 0;
    long long green = 0;
    long long blue = 0;
};

struct RenderedFrameReport {
    std::string path;
    long long bytes = 0;
    std::string sha256;
    long long width = 0;
    long long height = 0;
    long long frame = 0;
    long long models = 0;
    std::string camera;
    std::string renderer;
    std::string backend;
    std::string adapter;
    long long devices = 0;
    long long targets = 0;
    long long pipelines = 0;
    long long static_geometry_uploads = 0;
    long long created_beat_buffers = 0;
    long long uploaded_bone_matrix_bytes = 0;
    long long bone_overlay_beats = 0;
    long long bone_overlay_rebuilds = 0;
    long long bone_overlay_capacity_bytes = 0;
    bool has_part_colours = true;
    std::vector<RenderedPartColour> part_colours{RenderedPartColour{}};
    std::vector<std::string> notes;
    void write(OperatorData data) const;
};

struct PixelOfReport {
    BonePixel where;
    void write(OperatorData data) const;
};

struct PropertiesReport {
    PropertiesReading reading;
    void write(OperatorData data) const;
};

struct HandlesReport {
    HandlesReading handles;
    void write(OperatorData data) const;
};

struct ModelUsageReport {
    ModelUsageReading usage;
    std::vector<std::string> notes;
    void write(OperatorData data) const;
};

struct BonesReport {
    BonesReading bones;
    void write(OperatorData data) const;
};

struct BeatReport {
    std::string beat;
    bool playing = false;
    bool world_advanced = false;
    bool world_carried = false;
    long long world_moves = 0;
    bool assembled = false;
    long long frame = 0;
    std::string pixels;
    std::string batch_key;
    void write(OperatorData data) const;
};

struct PointerStepReport {
    std::string phase;
    bool camera = true;
    bool store_hit = false;
    long long moved_bones = 0;
    std::string axis;
    double amount = 0.0;
    bool snapped = false;
    std::string controller;
    bool moved_camera = true;
    values::GizmoFeedback feedback;
    void write(OperatorData data) const;
};

struct DragKeyReport {
    std::string key;
    bool drag = false;
    bool axis_letter = false;
    bool locked = true;
    bool cancelled = false;
    bool candidate = false;
    bool playing = false;
    bool playing_now = false;
    bool ok = false;
    std::string gesture;
    std::string axis;
    values::GizmoFeedback feedback;
    void write(OperatorData data) const;
};

std::vector<std::string> preview_choices();
std::string render_device_parameter_help();
std::vector<std::string> render_device_choices();
std::vector<std::string> editor_camera_gesture_choices();
std::string key_row_parameter_help();
std::string row_selection_parameter_help();
std::vector<std::string> select_mode_choices();
std::vector<std::string> panel_choices();
std::vector<std::string> render_frame_device_choices();
std::string dump_bones_format_help();
std::vector<std::string> dump_bones_format_choices();
std::vector<std::string> viewport_key_choices();
std::vector<std::string> view_pointer_phase_choices();
std::vector<std::string> view_pointer_button_choices();

}
}
