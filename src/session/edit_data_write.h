#pragma once

import mmdm.types;
#include "session/edit_data.h"
#include "session/external_parent.h"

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
    //   A controller the motion does not carry yet grows a track here; where it is captured is the plan's fact, not
    //   this write's.
    bool has_track = true;
    //   frame < 0 = this write only says the track exists; it writes no key.
    FrameIndex frame = -1;
    bool has_key = true;
    BoneKeyframe key;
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

//   Whether the target a record names still stands: the model the number names, and the bone of that model's skeleton. A
//   value holds neither, so the two answers are read off the scene and arrive together, and one enum says which of them
//   is missing.
enum class ExternalParentTarget { Stands = 0, NoSuchModel, NoSuchBone, Unreadable };

//   One node's record at one frame. A record naming no target says the node hangs on nothing from that frame on, which is
//   the write that ends a binding, and taking the frame's record out whole is a write of its own: it hands the frame back
//   to the record before it, so it names no target either. The two facts below are read by the caller, because a value
//   holds no skeleton.
struct ExternalParentWrite {
    std::size_t model = 0;
    std::string node;
    FrameIndex frame = 0;
    bool has_a_target = false;
    bool delete_the_record = false;
    int target_model = 0;
    std::string target_bone;
    NodeLocalWriter writer = NodeLocalWriter::Missing;
    ExternalParentTarget target = ExternalParentTarget::Stands;
    //   Whether this frame's dependency graph already carries the target above the node, so this one more edge would make
    //   the two read each other. The caller computes it on the scene, where the skeletons are.
    bool closes_a_ring = false;
};
EditData write_an_external_parent(const EditData &old, const ExternalParentWrite &write,
                                  std::string *problem = nullptr);

//   A run of one track's keys gone at once: which model, which of the motion's track lists the name stands in, and the
//   frames that go. The value is what the same deletions one key at a time would leave - a track that keeps no key keeps
//   its place in the list, so whether an empty one leaves is the caller's own write, made on the value this one hands
//   back.
enum class TrackKeys { Bone, Morph, Controller };
struct TrackKeysDelete {
    std::size_t model = 0;
    TrackKeys track = TrackKeys::Bone;
    std::string name;
    std::vector<FrameIndex> frames;
};
EditData delete_keys_of_a_track(const EditData &old, const TrackKeysDelete &write, std::string *problem = nullptr);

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
    Model model;
    std::size_t at = 0;
    bool has_an_identity = false;
    int identity = 0;
};
EditData add_a_model(const EditData &old, const ModelAddWrite &write, std::string *problem = nullptr);

EditData remove_a_model(const EditData &old, std::size_t at, std::string *problem = nullptr);

EditData move_a_model(const EditData &old, std::size_t from, std::size_t to, std::string *problem = nullptr);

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
    FrameIndex shift = 0;
};
EditData write_camera_track(const EditData &old, const CameraTrackWrite &write);
EditData merge_camera_track(const EditData &old, const CameraTrackWrite &write, std::string *problem = nullptr);

//   The edit data's other segments: the number pool's cursor, the timeline span, gravity, the object list, and the
//   segments this version only writes back.
EditData write_project(const EditData &old, const ProjectValue &project);
}
