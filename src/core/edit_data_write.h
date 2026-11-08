#pragma once

#include "core/edit_delta.h"
#include "core/physics_profile.h"
#include "core/edit_data.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

//   A write door: a pure function from the old edit data and one edit to the new edit data, handing back this
//   edit's delta. There is no derived storage, no writable reference and no session in any of these signatures.
//   A write that cannot land (a position that names no model, a key to delete that is not there) returns the old
//   value unchanged and names the reason.

struct BoneKeyWrite {
    std::size_t model = 0;
    std::string bone;
    FrameIndex frame = 0;
    bool has_key = true;
    BoneKeyframe key;
};
EditData write_a_bone_key(const EditData &old, const BoneKeyWrite &write, EditDelta *out,
                          std::size_t *removed = nullptr, std::string *problem = nullptr);

struct MorphKeyWrite {
    std::size_t model = 0;
    std::string morph;
    FrameIndex frame = 0;
    bool has_key = true;
    MorphKeyframe key;
};
EditData write_a_morph_key(const EditData &old, const MorphKeyWrite &write, EditDelta *out,
                           std::size_t *removed = nullptr, std::string *problem = nullptr);

struct ControllerKeyWrite {
    std::size_t model = 0;
    std::string name;
    //   A controller that is not there yet comes with its shape: the parent bone it lives in and the rest position
    //   captured at its generation.
    bool has_track = true;
    std::string parent_bone;
    Vec3 rest;
    //   frame < 0 = this write only says the track exists and what shape it has; it writes no key.
    FrameIndex frame = -1;
    bool has_key = true;
    ControllerKeyframe key;
};
EditData write_a_controller_key(const EditData &old, const ControllerKeyWrite &write, EditDelta *out,
                                std::size_t *removed = nullptr, std::string *problem = nullptr);

//   A controller track going out because a bone key took its name: one bone has one source, so the track that
//   carried the same name leaves whole and the delta carries the keys it held. This is a write of its own, not a
//   flag on a controller key write.
struct ControllerTrackDrop {
    std::size_t model = 0;
    std::string name;
};
EditData drop_the_controller_track_named(const EditData &old, const ControllerTrackDrop &write, EditDelta *out,
                                         std::string *problem = nullptr);

struct IkSwitchWrite {
    std::size_t model = 0;
    std::string bone;
    FrameIndex frame = 0;
    bool has_key = true;
    IkKeyframe key;
};
EditData write_an_ik_switch(const EditData &old, const IkSwitchWrite &write, EditDelta *out,
                            std::size_t *removed = nullptr, std::string *problem = nullptr);

//   A whole action loaded from a file. The file it came from goes into the model's record in the same write: it
//   is the same fact.
struct MotionWrite {
    std::size_t model = 0;
    MotionValue motion;
    std::string motion_source;
};
EditData write_the_motion(const EditData &old, const MotionWrite &write, EditDelta *out,
                          std::string *problem = nullptr);

struct StaticWrite {
    std::size_t model = 0;
    InstanceTransform transform;
};
EditData write_the_model_static(const EditData &old, const StaticWrite &write, EditDelta *out,
                                std::string *problem = nullptr);

struct GraphWrite {
    std::size_t model = 0;
    bool present = true;
    std::string text;
    std::string source;
    std::string origin;
};
EditData write_the_graph(const EditData &old, const GraphWrite &write, EditDelta *out, std::string *problem = nullptr);

//   A model entering the value. The number comes from the pool's cursor unless the write carries one (a model
//   coming back from an undo has its own number and the cursor rises to meet it).
struct ModelAddWrite {
    ModelValue model;
    std::size_t at = 0;
    bool has_an_identity = false;
    int identity = 0;
};
EditData add_a_model(const EditData &old, const ModelAddWrite &write, EditDelta *out, std::string *problem = nullptr);

EditData remove_a_model(const EditData &old, std::size_t at, EditDelta *out, std::string *problem = nullptr);

EditData move_a_model(const EditData &old, std::size_t from, std::size_t to, EditDelta *out,
                      std::string *problem = nullptr);

//   Putting a model back where it was: the same write as adding one, except the number it carries is its own.
EditData restore_a_model(const EditData &old, const ModelAddWrite &write, EditDelta *out,
                         std::string *problem = nullptr);

EditData write_the_profile(const EditData &old, const PhysicsProfile &profile, EditDelta *out);

struct CameraKeyWrite {
    FrameIndex frame = 0;
    bool has_key = true;
    CameraKeyframe key;
};
EditData write_a_camera_key(const EditData &old, const CameraKeyWrite &write, EditDelta *out,
                            std::size_t *removed = nullptr, std::string *problem = nullptr);

struct CameraTrackWrite {
    PersistentVector<CameraKeyframe> keys;
    //   这一条轨从哪里读出来的：读者问"这帧镜头是谁说的"就是这一格。
    std::string source;
};
EditData write_the_camera_track(const EditData &old, const CameraTrackWrite &write, EditDelta *out);

//   The document's other segments: the number pool's cursor, the timeline span, gravity, the object list, and the
//   segments this version only writes back.
EditData write_the_project(const EditData &old, const ProjectValue &project, EditDelta *out);
}
