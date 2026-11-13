#pragma once

#include "core/merkle.h"
#include "session_next/app_state.h"
#include "session_next/gizmo.h"
#include "session_next/row_model.h"
#include "operators_next/scene_camera.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace operators {

//   What the state reading answers: the cells the three values decide, plus the save point the layer's own state
//   carries beside them (the value at which the document on disk stands, and what makes the answer dirty or not).
struct StateReading {
    values::AppState value;
    Identity save_point;
};

//   What the evidence reading answers: the product one model's motion encodes to right now, named by this request.
struct EvidenceReading {
    std::size_t model = 0;
    std::string model_identity;
    std::size_t bones = 0;
    bool product_ok = false;
    std::size_t product_bytes = 0;
    std::string product_sha256;
    std::size_t bone_keys = 0;
    std::size_t morph_keys = 0;
    std::size_t camera_keys = 0;
    std::string problem;
};

//   What the appearance reading answers: the version this session's picture is at, computed now from the three values
//   (the value, the view's picture key, and the notebook's pose watermark of that frame). Which batch the widget holds
//   and whether that batch is this version are the interface layer's own cells: this reading answers no batch.
struct AppearanceReading {
    int frame = -1;
    std::string edit_identity;
    std::string view_key;
    std::string pose_sha256;
    bool physics_advanced = false;
};

//   One bone's seven cells at one frame, as the properties panel shows them: the translation and the rotation the keys
//   carry, and the two permission bits that bone holds. A frame nobody computed is not this shape's answer.
struct PoseReading {
    bool ok = false;
    int frame = 0;
    int bone = -1;
    std::string bone_name;
    double tx = 0.0, ty = 0.0, tz = 0.0;
    double rx = 0.0, ry = 0.0, rz = 0.0, rw = 1.0;
    bool can_translate = false;
    bool can_rotate = false;
    std::string problem;
};

//   One morph's weight at one frame: the number the picture reads, so the evaluation of that frame answers it and never
//   a second sampling of the motion.
struct MorphWeightReading {
    bool ok = false;
    bool selected = false;
    int index = -1;
    std::string morph;
    int frame = 0;
    double weight = 0.0;
    std::string problem;
};

//   The scene camera's framing at one frame: which track answered, where it looks and how it is shaped.
struct CameraFramingReading {
    bool selected = false;
    int frame = 0;
    std::string source;
    Vec3 look_at;
    Vec3 angle;
    double distance = 0.0;
    double fov_degrees = 0.0;
    bool perspective = true;
};

struct PropertiesReading {
    PoseReading pose;
    PoseReading computed;
    MorphWeightReading morph;
    CameraFramingReading camera;
};

//   The camera this viewport lays a frame out by: the editor camera when that is the one looking, the scene camera's
//   framing otherwise. The three digests are the assembly's, the picking's and the scene camera's own.
struct ViewCameraReading {
    int width = 0;
    int height = 0;
    int frame = -1;
    bool editor_camera = false;
    bool view_attached = false;
    Vec3 pivot;
    float yaw = 0.0f;
    float pitch = 0.0f;
    float distance = 0.0f;
    std::string camera_source;
    std::string scene_camera_source;
    std::string assembly_camera_sha256;
    std::string picking_camera_sha256;
    std::string scene_camera_sha256;
    bool cameras_matched = false;
};

//   The scene camera drawn as a gizmo: where its eye is, whether it is drawn at all, and the one pixel the gaze dot
//   stands on. It is a pixel and a radius, so a call that carries no pixel pair is answered with a problem.
struct CameraGizmoReading {
    bool selected = false;
    bool drawn = false;
    int frame = -1;
    bool ok = false;
    std::string camera_source;
    Vec3 eye;
    Vec3 look_at;
    int width = 0;
    int height = 0;
    float radius = 0.0f;
    Vec2 pixel;
    std::string problem;
};

//   画一支手柄的那几段线：视口像素上的两端与这一段自己的颜色。画它的地方与点得中的地方读同一份候选，
//   于是"画在哪"与"点在哪"仍是同一处（与骨骼叠加层同一条判据）。
struct HandleWire {
    Vec3 from;
    Vec3 to;
    float colour[3] = {1.0f, 1.0f, 1.0f};
};

//   The handles over the selection: which families are drawn and the screen geometry of each of them.
struct HandlesReading {
    values::GizmoHandleFamilyReading reading;
    values::GizmoHandleGeometry translate;
    values::GizmoHandleGeometry rotate;
    ViewCameraReading view;
    CameraGizmoReading camera;
    std::string edit_digest;
    bool dragging = false;
};

//   What a name is and where its value lives at one frame: a bone, a controller, or nothing at all.
struct ControllerValueReading {
    bool has_model = false;
    std::size_t model = 0;
    std::string model_identity;
    std::string kind;
    std::string name;
    int frame = 0;
    bool key = false;
    Vec3 value;
    Vec4 rotation{0.0f, 0.0f, 0.0f, 1.0f};
    std::string parent;
    Vec3 rest;
    bool shadowed = false;
    bool motion_empty = false;
};

//   The constraint graph of one model: how many constraints it has, where each of them came from, how many frames of
//   that motion drive it, and whether it still matches the model it stands on.
struct IkGraphReading {
    bool has_model = false;
    std::size_t model = 0;
    std::string model_identity;
    std::string model_name;
    std::string model_reference;
    std::string source;
    bool has_graph = false;
    std::size_t constraints = 0;
    std::size_t derived = 0;
    std::size_t generated = 0;
    std::size_t driven_frames = 0;
    std::string sha256;
    bool matches_model = false;
    std::string mismatch;
};

//   What rebuilding each model of this scene cost so far: the machine's own rows, in scene order, and the sums of those
//   rows. There is no second count of the same thing.
struct ModelUsageReading {
    std::string rows;
    std::string columns;
    long long runtime_builds = 0;
    long long sampler_builds = 0;
    long long skins = 0;
    long long world_matrix_updates = 0;
    long long after_physics_world_matrix_updates = 0;
};

//   The bones of one frame handed over as a product: what was written, where, and the digest of those bytes.
struct BonesReading {
    bool ok = false;
    int frame = 0;
    std::size_t bones = 0;
    std::size_t bytes = 0;
    std::string sha256;
    std::string path;
    std::string problem;
};

//   What an export answers: the flight this run holds (the one in flight, or the one it ran last), folded into one
//   record by its worker and read here on every call. Nothing in it is a snapshot of the three values.
struct ExportProgress {
    bool started = false;
    bool finished = false;
    bool ok = false;
    bool cancelled = false;
    long long frames = 0;
    long long frame_first = 0;
    long long frame_last = 0;
    long long frame_total = 0;
    bool per_frame = true;
    bool monotone = true;
    long long stages = 0;
    std::string stage;
    long long stage_step = 0;
    long long stage_steps = 0;
    long long cancel_frame = 0;
    std::string product_path;
    long long product_bytes = 0;
    std::string product_sha256;
    std::string scratch;
    std::string problem;

    //   A flight that has not finished may still be winding down after a cancel: this is the one place "is a bake
    //   running right now" is computed, and it is not the same question as "was it cancelled".
    bool running() const { return started && !finished; }
};

//   What a render device call answers: the device this run is asked to draw its frames with. The cell itself is the
//   front end's, so the answer is where the name goes and this layer keeps no copy of it.
struct RenderDeviceChoice {
    std::string device;
};

//   What the two digest readings answer: one scope of this session's bytes reduced to the 64 hex digits of its
//   sha256, and the frame the answer is about.
struct DigestReading {
    std::string scope;
    std::string value;
    int frame = -1;
};

//   What the timeline reading answers: the span the document's own cell carries and the end derived from the keys of
//   every motion and the camera track, beside where the camera track itself ends.
struct TimelineReading {
    int start_frame = 0;
    int end_frame = 0;
    int fps = 0;
    bool end_pinned = false;
    int pinned_end = 0;
    std::size_t camera_keys = 0;
    int camera_end = -1;
};

std::string the_state_text(const StateReading &state);
std::string the_evidence_text(const EvidenceReading &evidence);
std::string the_appearance_text(const AppearanceReading &appearance);
std::string the_properties_text(const PropertiesReading &properties);
std::string the_handles_text(const HandlesReading &handles);
//   The segments that drawing of the handles is made of: the two families the reading says are drawn, one segment per
//   candidate (a ring for a handle that turns, the tip square for one that slides). A family the reading says is not
//   drawn contributes nothing.
std::vector<HandleWire> the_handle_wires(const HandlesReading &handles);
std::string the_controller_value_text(const ControllerValueReading &value);
std::string the_ik_graph_text(const IkGraphReading &graph);
std::string the_model_usage_text(const ModelUsageReading &usage);
std::string the_bones_text(const BonesReading &bones);
std::string the_export_progress_text(const ExportProgress &progress);
//   The one sentence a log line and a refusal both read: the cells of the answer in prose, said once.
std::string the_export_progress_line(const ExportProgress &progress);
std::string the_render_device_text(const RenderDeviceChoice &device);
std::string the_digest_text(const DigestReading &digest);
std::string the_timeline_text(const TimelineReading &timeline);
//   What the row model answers: the panel's rows in the order it shows them, each with its identity, its level, its
//   parent, the frames it holds a key on, and (for a morph row) whether a weight on it changes the picture.
std::string the_rows_text(const values::RowModel &rows);

}
}
