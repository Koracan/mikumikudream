#pragma once

#include "core/merkle.h"
#include "session/app_state.h"
#include "session/gizmo.h"
#include "session/row_model.h"
#include "operators/scene_camera.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace operators {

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

//   The IK switch cell the selection stands on at one frame: the one chain whose goal the selection names, whether
//   this frame drives it, and the frames that carry that chain's record. The cell stands on the goal, and the record
//   lives on the switch bone, which is another bone for a chain this tool planned - so the switch bone is named beside
//   the chain and never instead of it. A selection that is no chain's goal answers selected=false and names no chain.
struct IkSwitchCellReading {
    bool selected = false;
    std::string chain;
    std::string switch_bone;
    std::vector<FrameIndex> switch_keys;
    int frame = 0;
    bool driven = true;
    std::string problem;
};

//   One model a node can hang on: the identity a record carries, the words the row above the dropdowns shows, and the
//   bones of it that already stand on that node this frame - hanging on one of those would close a ring.
struct ExternalParentTargetModelReading {
    std::string model;
    std::string label;
    std::vector<std::string> ring;
};

//   The external parent cell the selection stands on at one frame: whether the selected node is one a record can be
//   indexed by, where it hangs on at this frame, whether that target still stands, the frames it is bound on, and
//   whether this frame carries a record of its own. A binding is a record that names a target; the record that ends one
//   is a record of the track and not a frame the node hangs on, so the two lists are two facts. The models beside the
//   cell are the ones it could hang on here, which is every model of the scene this session parsed, its own included:
//   which bone of which model a target is, is this frame's graph's answer and not the model the node stands in.
struct ExternalParentCellReading {
    bool selected = false;
    std::string model;
    std::string node;
    int frame = 0;
    bool bound = false;
    std::string target_model;
    std::string target_bone;
    bool alive = false;
    bool has_record = false;
    std::vector<FrameIndex> bindings;
    std::vector<ExternalParentTargetModelReading> models;
    std::string problem;
};

//   The bones of one model a node of another can hang on: the skeleton this session parsed, named as the record names
//   them. The target side of the edge refuses only a model or a name nothing answers, so the list is that skeleton.
struct ExternalParentTargetsReading {
    std::string model;
    std::string name;
    std::vector<std::string> bones;
};

//   The scene camera's framing at one frame: which track answered, where it looks and how it is shaped.
struct CameraFramingReading {
    bool selected = false;
    int frame = 0;
    std::string source;
    Vec3 look_at;
    Quat rotation;
    double distance = 0.0;
    double fov_degrees = 0.0;
    bool perspective = true;
};

struct PropertiesReading {
    PoseReading pose;
    PoseReading computed;
    MorphWeightReading morph;
    CameraFramingReading camera;
    IkSwitchCellReading ik;
    ExternalParentCellReading external_parent;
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

//   One product a batch landed: the file, the manifest beside it, and the model it carries.
struct ExportProduct {
    std::string path;
    std::string manifest;
    long long bytes = 0;
    std::string sha256;
    std::string model_identity;
    std::string model_name;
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
    //   The products this flight was asked for, and the ones that landed: one call bakes as many models as it names,
    //   so the products are a list and the two counts are what a reader compares against it.
    long long products_wanted = 0;
    long long products_landed = 0;
    std::vector<ExportProduct> products;
    //   The models the call asked for, by the identities the readings write down.
    std::vector<std::string> models;
    std::string scratch;
    std::string problem;
    //   How wide the world this flight was walked in is: the models and the rigid bodies the bake's slice carried.
    long long world_models = 0;
    long long world_rigid_bodies = 0;

    //   A flight that has not finished may still be winding down after a cancel: this is the one place "is a bake
    //   running right now" is computed, and it is not the same question as "was it cancelled".
    bool running() const { return started && !finished; }
};

//   The segments that drawing of the handles is made of: the two families the reading says are drawn, one segment per
//   candidate (a ring for a handle that turns, the tip square for one that slides). A family the reading says is not
//   drawn contributes nothing.
std::vector<HandleWire> handle_wires(const HandlesReading &handles);

}
}
