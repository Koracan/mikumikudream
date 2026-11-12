#pragma once

#include "core/merkle.h"
#include "session/app_state.h"
#include "session/gizmo.h"
#include "session/scene_camera.h"

#include <cstddef>
#include <string>

namespace mmdm {
namespace operators {

//   What the state reading answers: the cells the three values decide, plus the save point the layer's own state
//   carries beside them (the value at which the document on disk stands, and what makes the answer dirty or not).
struct TheState {
    session::AppState value;
    Identity save_point;
};

//   What the evidence reading answers: the product one model's motion encodes to right now, named by this request.
struct TheEvidence {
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
struct TheAppearance {
    int frame = -1;
    std::string edit_identity;
    std::string view_key;
    std::string pose_sha256;
    bool physics_advanced = false;
};

//   One bone's seven cells at one frame, as the properties panel shows them: the translation and the rotation the keys
//   carry, and the two permission bits that bone holds. A frame nobody computed is not this shape's answer.
struct ThePose {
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
struct TheMorphWeight {
    bool ok = false;
    bool selected = false;
    int index = -1;
    std::string morph;
    int frame = 0;
    double weight = 0.0;
    std::string problem;
};

//   The scene camera's framing at one frame: which track answered, where it looks and how it is shaped.
struct TheCameraFraming {
    bool selected = false;
    int frame = 0;
    std::string source;
    Vec3 look_at;
    Vec3 angle;
    double distance = 0.0;
    double fov_degrees = 0.0;
    bool perspective = true;
};

struct TheProperties {
    ThePose pose;
    ThePose computed;
    TheMorphWeight morph;
    TheCameraFraming camera;
};

//   The camera this viewport lays a frame out by: the editor camera when that is the one looking, the scene camera's
//   framing otherwise. The three digests are the assembly's, the picking's and the scene camera's own.
struct TheViewCamera {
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
struct TheCameraGizmo {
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

//   The handles over the selection: which families are drawn and the screen geometry of each of them.
struct TheHandles {
    session::GizmoHandleFamilyReading reading;
    session::GizmoHandleGeometry translate;
    session::GizmoHandleGeometry rotate;
    TheViewCamera view;
    TheCameraGizmo camera;
    std::string edit_digest;
    bool dragging = false;
};

//   What a name is and where its value lives at one frame: a bone, a controller, or nothing at all.
struct TheControllerValue {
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
struct TheIkGraph {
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
struct TheModelUsage {
    std::string rows;
    std::string columns;
    long long runtime_builds = 0;
    long long sampler_builds = 0;
    long long skins = 0;
    long long world_matrix_updates = 0;
    long long after_physics_world_matrix_updates = 0;
};

//   The bones of one frame handed over as a product: what was written, where, and the digest of those bytes.
struct TheBones {
    bool ok = false;
    int frame = 0;
    std::size_t bones = 0;
    std::size_t bytes = 0;
    std::string sha256;
    std::string path;
    std::string problem;
};

std::string the_state_text(const TheState &state);
std::string the_evidence_text(const TheEvidence &evidence);
std::string the_appearance_text(const TheAppearance &appearance);
std::string the_properties_text(const TheProperties &properties);
std::string the_handles_text(const TheHandles &handles);
std::string the_controller_value_text(const TheControllerValue &value);
std::string the_ik_graph_text(const TheIkGraph &graph);
std::string the_model_usage_text(const TheModelUsage &usage);
std::string the_bones_text(const TheBones &bones);

}
}
