#pragma once

#include "core/persistent_key_map.h"
#include "core/persistent_vector.h"
#include "core/key_types.h"

#include <cstddef>
#include <cstdint>
#include <optional>
#include <string>
#include <vector>

namespace mmdm {

//   The byte writer of every element a vector holds. An element that holds a container of its own writes that
//   container's identity, not its bytes: a track's identity is its name and its key list's identity.
template <> struct VectorElementBytes<BoneKeyframe> {
    static void write(CanonicalBytes &out, const BoneKeyframe &value);
};
template <> struct VectorElementBytes<MorphKeyframe> {
    static void write(CanonicalBytes &out, const MorphKeyframe &value);
};
template <> struct VectorElementBytes<IkKeyframe> {
    static void write(CanonicalBytes &out, const IkKeyframe &value);
};
template <> struct VectorElementBytes<ControllerKeyframe> {
    static void write(CanonicalBytes &out, const ControllerKeyframe &value);
};
template <> struct VectorElementBytes<CameraKeyframe> {
    static void write(CanonicalBytes &out, const CameraKeyframe &value);
};

struct BoneTrackValue {
    std::string bone_name;
    PersistentKeyMap<BoneKeyframe> keyframes;
};
struct MorphTrackValue {
    std::string morph_name;
    PersistentKeyMap<MorphKeyframe> keyframes;
};
struct IkTrackValue {
    std::string bone_name;
    PersistentKeyMap<IkKeyframe> keyframes;
};
struct ControllerTrackValue {
    std::string name;
    std::string parent_bone;
    Vec3 rest;
    PersistentKeyMap<ControllerKeyframe> keyframes;
};
template <> struct VectorElementBytes<BoneTrackValue> {
    static void write(CanonicalBytes &out, const BoneTrackValue &value);
};
template <> struct VectorElementBytes<MorphTrackValue> {
    static void write(CanonicalBytes &out, const MorphTrackValue &value);
};
template <> struct VectorElementBytes<IkTrackValue> {
    static void write(CanonicalBytes &out, const IkTrackValue &value);
};
template <> struct VectorElementBytes<ControllerTrackValue> {
    static void write(CanonicalBytes &out, const ControllerTrackValue &value);
};

//   One model's action: four track lists, each of them a vector of its own, so one key write rebuilds one path in
//   one track and one path in the track list. The motion's own last frame is derived from the keys, so it is not
//   here.
class MotionValue {
  public:
    MotionValue();
    MotionValue(PersistentVector<BoneTrackValue> bone_tracks, PersistentVector<MorphTrackValue> morph_tracks,
                PersistentVector<IkTrackValue> ik_tracks, PersistentVector<ControllerTrackValue> controller_tracks);

    const Identity &identity() const { return identity_; }
    const PersistentVector<BoneTrackValue> &bone_tracks() const { return bone_tracks_; }
    const PersistentVector<MorphTrackValue> &morph_tracks() const { return morph_tracks_; }
    const PersistentVector<IkTrackValue> &ik_tracks() const { return ik_tracks_; }
    const PersistentVector<ControllerTrackValue> &controller_tracks() const { return controller_tracks_; }
    bool empty() const;
    //   The last frame any of the four track lists carries: one last-frame query per track, so its cost is the track
    //   count and not the key count. The two counts below are readings (they are the size the track already knows).
    FrameIndex max_frame() const;
    std::size_t bone_keyframe_count() const;
    std::size_t morph_keyframe_count() const;
    std::size_t controller_keyframe_count() const;

  private:
    Identity compute() const;

    Identity identity_;
    PersistentVector<BoneTrackValue> bone_tracks_;
    PersistentVector<MorphTrackValue> morph_tracks_;
    PersistentVector<IkTrackValue> ik_tracks_;
    PersistentVector<ControllerTrackValue> controller_tracks_;
};

//   The position a track a caller has already looked up stands at, and what a caller that has not looked passes: a
//   write that is handed the position keys the track in place instead of walking the list to find it again.
constexpr std::size_t kNoSuchTrack = static_cast<std::size_t>(-1);

//   The track that names this bone, morph or controller; null when the motion carries none.
const BoneTrackValue *bone_track_named(const MotionValue &motion, const std::string &bone);
//   Where the track that names this bone stands in the motion's bone list, or kNoSuchTrack.
std::size_t bone_track_position(const MotionValue &motion, const std::string &bone);
const MorphTrackValue *morph_track_named(const MotionValue &motion, const std::string &morph);
const IkTrackValue *ik_track_named(const MotionValue &motion, const std::string &bone);
const ControllerTrackValue *controller_track_named(const MotionValue &motion, const std::string &name);

//   That track replaced, or appended when the motion carries none: a write never reorders another track.
MotionValue motion_with_that_bone_track(const MotionValue &motion, BoneTrackValue track);
//   That track written at the position it already stands at (a position past the end appends it).
MotionValue motion_with_the_bone_track_at(const MotionValue &motion, std::size_t at, BoneTrackValue track);
MotionValue motion_with_that_morph_track(const MotionValue &motion, MorphTrackValue track);
MotionValue motion_with_that_ik_track(const MotionValue &motion, IkTrackValue track);
MotionValue motion_with_that_controller_track(const MotionValue &motion, ControllerTrackValue track);

//   That track gone; a name the motion does not carry is not a write (the value comes back).
MotionValue motion_without_the_bone_track_named(const MotionValue &motion, const std::string &bone);
MotionValue motion_without_the_morph_track_named(const MotionValue &motion, const std::string &morph);
MotionValue motion_without_the_ik_track_named(const MotionValue &motion, const std::string &bone);
MotionValue motion_without_the_controller_track_named(const MotionValue &motion, const std::string &name);

//   One key written into a motion: the same old value and the same edit give the same value, and the old value keeps
//   every byte it had. A frame the file repeated comes back as that frame's one record; removing a key a frame does
//   not carry is not a write (the value comes back, and removed says nothing went).
MotionValue motion_with_a_bone_key(const MotionValue &old, const std::string &bone, FrameIndex frame,
                                   const BoneKeyframe &key, bool has_key, std::size_t *removed);
//   The same write into the track at a position the caller has already read.
MotionValue motion_with_a_bone_key_at(const MotionValue &old, std::size_t at, const std::string &bone, FrameIndex frame,
                                      const BoneKeyframe &key, bool has_key, std::size_t *removed);
MotionValue motion_with_a_morph_key(const MotionValue &old, const std::string &morph, FrameIndex frame,
                                    const MorphKeyframe &key, bool has_key, std::size_t *removed);
MotionValue motion_with_an_ik_key(const MotionValue &old, const std::string &bone, FrameIndex frame,
                                  const IkKeyframe &key, bool has_key, std::size_t *removed);
MotionValue motion_with_a_controller_key(const MotionValue &old, const std::string &name, FrameIndex frame,
                                         const ControllerKeyframe &key, bool has_key, std::size_t *removed);

//   One file's action folded into the one a model already carries: every track is matched by its name, every key moves
//   by the same amount, and a key that lands at a frame an old key stands on replaces that record whole. A track the
//   motion does not carry is appended as it comes, and a key that lands before the start frame stays: where a key is
//   visible is the start frame's business. The caller asks the range question below first.
MotionValue motion_merged_at_the_shift(const MotionValue &onto, const MotionValue &from, FrameIndex shift);
PersistentKeyMap<CameraKeyframe> camera_keys_merged_at_the_shift(const PersistentKeyMap<CameraKeyframe> &onto,
                                                                 const std::vector<CameraKeyframe> &from,
                                                                 FrameIndex shift);

//   The first frame of that file the shift would carry past the highest frame a frame number holds; nothing when every
//   key of it lands inside the range. A frame is a signed thirty-two bit number and a shift is never negative, so a
//   shift can only carry a key up and out.
std::optional<FrameIndex> the_shift_pushing_a_key_out_of_range(const MotionValue &from, FrameIndex shift);
std::optional<FrameIndex> the_shift_pushing_a_camera_key_out_of_range(const std::vector<CameraKeyframe> &from,
                                                                      FrameIndex shift);

//   The scene's own camera track: its keys by frame and the file they came from. One scene has one track.
class CameraTrackValue {
  public:
    CameraTrackValue();
    CameraTrackValue(std::string source, PersistentKeyMap<CameraKeyframe> keys);

    const Identity &identity() const { return identity_; }
    const std::string &source() const { return source_; }
    const PersistentKeyMap<CameraKeyframe> &keys() const { return keys_; }

  private:
    Identity compute() const;

    Identity identity_;
    std::string source_;
    PersistentKeyMap<CameraKeyframe> keys_;
};

//   The camera track a sequence of records names: the frame is the path, and two records at one frame are decided by
//   the bytes they carry, so the same records are the same track whatever order they arrived in.
PersistentKeyMap<CameraKeyframe> camera_key_map_of(std::vector<CameraKeyframe> keys);

//   One model's static half: where the instance stands in the world.
class StaticValue {
  public:
    StaticValue();
    explicit StaticValue(InstanceTransform transform);

    const Identity &identity() const { return identity_; }
    const InstanceTransform &transform() const { return transform_; }

  private:
    Identity compute() const;

    Identity identity_;
    InstanceTransform transform_;
};

//   One model's constraint graph: the text it was read from, where it came from, and which road put it there.
//   The parsed graph is a derived value of that text, so it is not stored here.
class GraphValue {
  public:
    GraphValue();
    GraphValue(std::string text, std::string source, std::string origin);

    const Identity &identity() const { return identity_; }
    bool present() const { return present_; }
    const std::string &text() const { return text_; }
    const std::string &source() const { return source_; }
    const std::string &origin() const { return origin_; }

  private:
    Identity compute() const;

    Identity identity_;
    bool present_ = false;
    std::string text_;
    std::string source_;
    std::string origin_;
};

}
