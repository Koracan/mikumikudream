#pragma once

#include "core/key_types.h"
#include "core/persistent_key_map.h"

#include <string>
#include <vector>

namespace mmdm {

//   One record of an external parent track: from this frame on, the node the track is named by hangs on that model at
//   that bone. A record holds until the next one, and a record that names no target says the node hangs on nothing from
//   its frame on.
struct ExternalParentKeyframe {
    FrameIndex frame = 0;
    int target_model = 0;
    std::string target_bone;

    //   A record whose two cells disagree about whether there is a target - a number with no bone, or a bone with no
    //   number - names no target: a reader asking where the node hangs on would otherwise need two answers to one
    //   question.
    bool has_a_target() const { return target_model > 0 && !target_bone.empty(); }
};

//   The records of one node: the name it is indexed by, which is a bone of one model or a controller that model's chain
//   plan names, and the frames it says something at. The name is the index and no record carries it again.
struct ExternalParentTrackValue {
    std::string node_name;
    PersistentKeyMap<ExternalParentKeyframe> keyframes;
};

//   The same track as the file shape carries it: a sequence of records, so a value and a file are the two shapes one
//   track has.
struct ExternalParentTrack {
    std::string node_name;
    std::vector<ExternalParentKeyframe> keyframes;
};

template <> struct VectorElementBytes<ExternalParentKeyframe> {
    static void write(CanonicalBytes &out, const ExternalParentKeyframe &value);
};
template <> struct VectorElementBytes<ExternalParentTrackValue> {
    static void write(CanonicalBytes &out, const ExternalParentTrackValue &value);
};

//   Where one node hangs on at one frame: the record that stands at or before the frame, and nothing before the first
//   record a track carries.
struct ExternalParentReading {
    bool bound = false;
    int target_model = 0;
    std::string target_bone;
};

ExternalParentReading external_parent_at(const ExternalParentTrackValue &track, FrameIndex frame);

}
