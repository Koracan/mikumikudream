#pragma once

#include "session/edit_data.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

//   A write door: a pure function from the old edit data and one edit to the new edit data. There is no derived storage,
//   no writable reference and no session in any of these signatures. A write that cannot land (a position that names no
//   model, a key to delete that is not there) returns the old value unchanged and names the reason.

struct BoneKeyWrite {
    std::size_t model = 0;
    std::string bone;
    FrameIndex frame = 0;
    bool has_key = true;
    //   Where this bone's own track already stands in the motion's list, when the caller has read it: the write then
    //   keys that track in place instead of walking the list to find it again.
    std::size_t track = kNoSuchTrack;
    BoneKeyframe key;
};
EditData write_a_bone_key(const EditData &old, const BoneKeyWrite &write, std::size_t *removed = nullptr,
                          std::string *problem = nullptr);

struct MorphKeyWrite {
    std::size_t model = 0;
    std::string morph;
    FrameIndex frame = 0;
    bool has_key = true;
    MorphKeyframe key;
};
EditData write_a_morph_key(const EditData &old, const MorphKeyWrite &write, std::size_t *removed = nullptr,
                           std::string *problem = nullptr);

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
EditData write_a_controller_key(const EditData &old, const ControllerKeyWrite &write, std::size_t *removed = nullptr,
                                std::string *problem = nullptr);

//   A controller track going out because a bone key took its name: one bone has one source, so the track that
//   carried the same name leaves whole. This is a write of its own, not a flag on a controller key write.
struct ControllerTrackDrop {
    std::size_t model = 0;
    std::string name;
};
EditData drop_controller_track_named(const EditData &old, const ControllerTrackDrop &write,
                                     std::string *problem = nullptr);

struct IkSwitchWrite {
    std::size_t model = 0;
    std::string bone;
    FrameIndex frame = 0;
    bool has_key = true;
    IkKeyframe key;
};
EditData write_an_ik_switch(const EditData &old, const IkSwitchWrite &write, std::size_t *removed = nullptr,
                            std::string *problem = nullptr);

//   A whole action replacing the one a model carries: the keys alone, because the action does not remember the file.
struct MotionWrite {
    std::size_t model = 0;
    MotionValue motion;
};
EditData write_motion(const EditData &old, const MotionWrite &write, std::string *problem = nullptr);

//   A whole action folded into the one a model carries: every key moves by the same amount, and a track is matched by
//   its name, so a key that lands where an old key stands replaces that record. A shift that would carry a key past the
//   highest frame a frame number holds refuses the whole action: not one key of it lands.
struct MotionMergeWrite {
    std::size_t model = 0;
    MotionValue motion;
    FrameIndex shift = 0;
};
EditData merge_motion(const EditData &old, const MotionMergeWrite &write, std::string *problem = nullptr);

//   A model entering the value. The number comes from the pool's cursor unless the write carries one (a model
//   coming back from an undo has its own number and the cursor rises to meet it).
struct ModelAddWrite {
    ModelValue model;
    std::size_t at = 0;
    bool has_an_identity = false;
    int identity = 0;
};
EditData add_a_model(const EditData &old, const ModelAddWrite &write, std::string *problem = nullptr);

EditData remove_a_model(const EditData &old, std::size_t at, std::string *problem = nullptr);

EditData move_a_model(const EditData &old, std::size_t from, std::size_t to, std::string *problem = nullptr);

//   Putting a model back where it was: the same write as adding one, except the number it carries is its own.
EditData restore_a_model(const EditData &old, const ModelAddWrite &write, std::string *problem = nullptr);

//   Where one model instance stands: its static half replaced whole, with the number, the action and the record the
//   model already carries left as they are.
struct ModelTransformWrite {
    std::size_t model = 0;
    InstanceTransform transform;
};
EditData write_a_model_transform(const EditData &old, const ModelTransformWrite &write, std::string *problem = nullptr);

struct CameraKeyWrite {
    FrameIndex frame = 0;
    bool has_key = true;
    CameraKeyframe key;
};
EditData write_a_camera_key(const EditData &old, const CameraKeyWrite &write, std::size_t *removed = nullptr,
                            std::string *problem = nullptr);

//   A file's camera keys folded onto the track the scene carries, by the same rules the models' actions are folded by:
//   every key moves by the same amount and a key that lands at a frame the track already has replaces that record.
struct CameraTrackWrite {
    std::vector<CameraKeyframe> keys;
    //   这一条轨从哪里读出来的：读者问"这帧镜头是谁说的"就是这一格。
    std::string source;
    FrameIndex shift = 0;
};
EditData write_camera_track(const EditData &old, const CameraTrackWrite &write);
EditData merge_camera_track(const EditData &old, const CameraTrackWrite &write, std::string *problem = nullptr);

//   The document's other segments: the number pool's cursor, the timeline span, gravity, the object list, and the
//   segments this version only writes back.
EditData write_project(const EditData &old, const ProjectValue &project);
}
