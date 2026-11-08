#pragma once

#include "core/scene.h"

#include <cstddef>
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
    CameraKey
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

struct ModelAppendDelta {
    std::size_t index = 0;
    ModelInstance model;
};

struct ModelRemoveDelta {
    std::size_t index = 0;
    ModelInstance model;
    bool had_project_record = false;
    bool had_graph_slot = false;
    std::string reference;
    std::string motion_source;
    std::string graph_text;
    std::string graph_source;
    std::string graph_origin;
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
};

}
