#pragma once

#include "session/edit_data.h"

#include <cstddef>
#include <optional>
#include <string>
#include <vector>

namespace mmdm {

struct MorphKeyDelta {
    std::size_t model = 0;
    std::string morph;
    FrameIndex frame = 0;
    bool track_created = false;
    bool had_key = false;
    bool has_key = false;
    MorphKeyframe before;
    MorphKeyframe after;
};

enum class EditDeltaKind {
    BoneKey,
    IkGraph,
    ControllerKeys,
    IkSwitch,
    MorphKey,
    ModelAppend,
    ModelRemove,
    ModelMove,
    CameraKey,
    MotionLoad,
    CameraTrackLoad,
    Project
};

//   A whole motion installed on one model (a load is one write, so it is one step): the file it came from and how
//   many keys of each kind landed.
struct MotionLoadDelta {
    std::size_t model = 0;
    std::string source;
    std::size_t bone_keys = 0;
    std::size_t morph_keys = 0;
};

//   A whole camera track installed on the value: the file it came from and how many keys landed.
struct CameraTrackLoadDelta {
    std::string source;
    std::size_t keys = 0;
};

//   The project cell of the document replaced whole (the span of the timeline, the resolved gravity): the two
//   versions of that cell, before and after.
struct ProjectDelta {
    Identity before;
    Identity after;
};

//   One key of the camera track: which frame, its place on the track, whether that frame held a key, and the two
//   records (the whole key, six curves). It has no model index — one camera track belongs to the value.
struct CameraKeyDelta {
    FrameIndex frame = 0;
    std::size_t index = 0;
    bool had_key = false;
    bool has_key = false;
    CameraKeyframe before;
    CameraKeyframe after;
};

struct BoneKeyDelta {
    std::size_t model = 0;
    std::string bone;
    FrameIndex frame = 0;
    bool track_created = false;
    bool had_key = false;
    bool has_key = false;
    BoneKeyframe before;
    BoneKeyframe after;
};

//   A controller key: whether the track is there at all (with the shape it captured in its parent bone's space) and
//   whether that frame held a key — both sides recorded. frame < 0 = this write only says the track exists.
struct ControllerKeyDelta {
    std::size_t model = 0;
    std::string name;
    bool had_track = false;
    bool has_track = true;
    std::string parent_bone_before;
    std::string parent_bone_after;
    Vec3 rest_before;
    Vec3 rest_after;
    FrameIndex frame = -1;
    bool had_key = false;
    bool has_key = false;
    ControllerKeyframe before;
    ControllerKeyframe after;
    //   The whole track dropped (a bone key took the name): the keys it carried go into this record too.
    std::vector<ControllerKeyframe> keys_before;
};

struct IkSwitchDelta {
    std::size_t model = 0;
    std::string bone;
    FrameIndex frame = 0;
    bool track_created = false;
    bool had_key = false;
    bool has_key = false;
    IkKeyframe before;
    IkKeyframe after;
};

//   A model coming into the value or going out of it: the position it lands on and the value it is. The asset half
//   is not in it (an asset is read from a file, not edited): a model coming back is put together again out of this
//   value and the asset the record's source path answers with.
struct ModelAppendDelta {
    std::size_t index = 0;
    //   A step that carries no model carries none: an empty one would name a model that is not there, and making
    //   one out of nothing is a whole identity per delta.
    std::optional<ModelValue> model;
};

struct ModelRemoveDelta {
    std::size_t index = 0;
    std::optional<ModelValue> model;
    bool had_project_record = false;
    bool had_graph_slot = false;
};

struct ModelMoveDelta {
    int identity = 0;
    std::size_t from = 0;
    std::size_t to = 0;
};

struct IkGraphDelta {
    std::size_t model = 0;
    std::string source_before;
    std::string source_after;
    std::string origin_before;
    std::string origin_after;
    std::string graph_before;
    std::string graph_after;
};

struct EditDelta {
    EditDeltaKind kind = EditDeltaKind::BoneKey;
    BoneKeyDelta bone;
    IkGraphDelta graph_image;
    ControllerKeyDelta controller;
    IkSwitchDelta ik_switch;
    MorphKeyDelta morph;
    ModelAppendDelta model_append;
    ModelRemoveDelta model_remove;
    ModelMoveDelta model_move;
    CameraKeyDelta camera;
    MotionLoadDelta motion_load;
    CameraTrackLoadDelta camera_track_load;
    ProjectDelta project;
};

}
