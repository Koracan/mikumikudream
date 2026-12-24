module;

#include <cstddef>
#include <cstdint>
#include <iterator>
#include <memory>
#include <optional>
#include <string>
#include <vector>

export module mmdm.edit;

import mmdm.types;
import mmdm.merkle;
import mmdm.persistent;

export namespace mmdm {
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

enum class BoneKeyEditKind { Set, Delete };

// 一个形态键的一笔：这一次写下去的是哪一个形态、哪一帧，以及这一帧原来有没有键、值是多少。
struct MorphKeyEdit {
    std::size_t model = 0;
    std::string morph;
    FrameIndex frame = 0;
    float weight = 0.0f;
};

struct MorphKeyRestore {
    std::size_t model = 0;
    std::string morph;
    FrameIndex frame = 0;
    bool record_present = false;
    MorphKeyframe record;
    bool drop_track_if_empty = false;
};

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
//   A controller's key is a bone key: one record, the same four curves. What makes it a controller's is the track it
//   stands in and the plan that names that track's capture, not the record.
struct ControllerTrackValue {
    std::string name;
    PersistentKeyMap<BoneKeyframe> keyframes;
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

//   Where a name stands in each of the five track lists. It is derived from the lists and never part of a value's
//   bytes or identity: a name names at most one track, so this is the lists' own fact, read without walking them.
struct TrackNames;

//   One model's action: five track lists, each of them a vector of its own, so one key write rebuilds one path in
//   one track and one path in the track list. The motion's own last frame is derived from the keys, so it is not
//   here.
class MotionValue {
  public:
    MotionValue();
    MotionValue(PersistentVector<BoneTrackValue> bone_tracks, PersistentVector<MorphTrackValue> morph_tracks,
                PersistentVector<IkTrackValue> ik_tracks, PersistentVector<ControllerTrackValue> controller_tracks,
                PersistentVector<ExternalParentTrackValue> external_parent_tracks);

    const Identity &identity() const { return identity_; }
    const PersistentVector<BoneTrackValue> &bone_tracks() const { return bone_tracks_; }
    const PersistentVector<MorphTrackValue> &morph_tracks() const { return morph_tracks_; }
    const PersistentVector<IkTrackValue> &ik_tracks() const { return ik_tracks_; }
    const PersistentVector<ControllerTrackValue> &controller_tracks() const { return controller_tracks_; }
    const PersistentVector<ExternalParentTrackValue> &external_parent_tracks() const { return external_parent_tracks_; }
    bool empty() const;
    //   The last frame any of the four lists of keys carries: one last-frame query per track, so its cost is the track
    //   count and not the key count. A binding record is not a key and reaches no frame here. The two counts below are
    //   readings (they are the size the track already knows).
    FrameIndex max_frame() const;
    std::size_t bone_keyframe_count() const;
    std::size_t morph_keyframe_count() const;
    std::size_t ik_keyframe_count() const;

    //   That track written at the position it already stands at (a position past the end appends it). The index comes
    //   along with it: one entry is added, or one is moved, and no other track is reordered.
    MotionValue with_bone_track_at(std::size_t at, BoneTrackValue track) const;
    //   That track replaced by name, or appended when the motion carries none: a write never reorders another track.
    MotionValue with_morph_track(MorphTrackValue track) const;
    MotionValue with_ik_track(IkTrackValue track) const;
    MotionValue with_controller_track(ControllerTrackValue track) const;
    MotionValue with_external_parent_track(ExternalParentTrackValue track) const;
    //   One track's own frames gone in one write, named as a write names it: the value the same deletions one key at a
    //   time would leave, at the price of the track's surviving keys instead of one rebuilt path per key. A track that
    //   keeps no key keeps its place in the list, and a name the motion does not carry is not a write.
    MotionValue with_bone_keys_erased(const std::string &bone, std::vector<FrameIndex> frames) const;
    MotionValue with_morph_keys_erased(const std::string &morph, std::vector<FrameIndex> frames) const;
    MotionValue with_controller_keys_erased(const std::string &name, std::vector<FrameIndex> frames) const;

    //   These five lists with the fifth one taken from another action: an action's keys come from a file and its
    //   bindings are an edge an author drew, so replacing or folding keys leaves the bindings where they stand.
    MotionValue with_bindings_of(const MotionValue &other) const;

    //   That track gone; a name the motion does not carry is not a write (the value comes back).
    MotionValue without_morph_track(const std::string &morph) const;
    MotionValue without_controller_track(const std::string &name) const;

  private:
    //   These six readings ask this value where a name stands out of its own index, and nothing else reads it.
    friend const BoneTrackValue *bone_track_named(const MotionValue &motion, const std::string &bone);
    friend std::size_t bone_track_position(const MotionValue &motion, const std::string &bone);
    friend const MorphTrackValue *morph_track_named(const MotionValue &motion, const std::string &morph);
    friend const IkTrackValue *ik_track_named(const MotionValue &motion, const std::string &bone);
    friend const ControllerTrackValue *controller_track_named(const MotionValue &motion, const std::string &name);
    friend const ExternalParentTrackValue *external_parent_track_named(const MotionValue &motion,
                                                                       const std::string &name);

    //   These five lists with the index they come with: the one way a write hands over lists it changed, because the
    //   index is what tells the reader where a name stands.
    MotionValue(PersistentVector<BoneTrackValue> bone_tracks, PersistentVector<MorphTrackValue> morph_tracks,
                PersistentVector<IkTrackValue> ik_tracks, PersistentVector<ControllerTrackValue> controller_tracks,
                PersistentVector<ExternalParentTrackValue> external_parent_tracks,
                std::shared_ptr<const TrackNames> names);

    Identity compute() const;

    Identity identity_;
    PersistentVector<BoneTrackValue> bone_tracks_;
    PersistentVector<MorphTrackValue> morph_tracks_;
    PersistentVector<IkTrackValue> ik_tracks_;
    PersistentVector<ControllerTrackValue> controller_tracks_;
    PersistentVector<ExternalParentTrackValue> external_parent_tracks_;
    std::shared_ptr<const TrackNames> names_;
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
const ExternalParentTrackValue *external_parent_track_named(const MotionValue &motion, const std::string &name);

//   The same write into the track at a position the caller has already read.
MotionValue motion_with_a_bone_key_at(const MotionValue &old, std::size_t at, const std::string &bone, FrameIndex frame,
                                      const BoneKeyframe &key, bool has_key, std::size_t *removed);

//   One file's action folded into the one a model already carries: every track is matched by its name, every key moves
//   by the same amount, and a key that lands at a frame an old key stands on replaces that record whole. A track the
//   motion does not carry is appended as it comes, and a key that lands before the start frame stays: where a key is
//   visible is the start frame's business. The caller asks the range question below first.
MotionValue motion_merged_at_shift(const MotionValue &onto, const MotionValue &from, FrameIndex shift);
PersistentKeyMap<CameraKeyframe> camera_keys_merged_at_shift(const PersistentKeyMap<CameraKeyframe> &onto,
                                                             const std::vector<CameraKeyframe> &from, FrameIndex shift);

//   The first frame of that file the shift would carry past the highest frame a frame number holds; nothing when every
//   key of it lands inside the range. A frame is a signed thirty-two bit number and a shift is never negative, so a
//   shift can only carry a key up and out.
std::optional<FrameIndex> shift_pushing_a_key_out_of_range(const MotionValue &from, FrameIndex shift);
std::optional<FrameIndex> shift_pushing_a_camera_key_out_of_range(const std::vector<CameraKeyframe> &from,
                                                                  FrameIndex shift);

//   The camera track a sequence of records names: the frame is the path, and two records at one frame are decided by
//   the bytes they carry, so the same records are the same track whatever order they arrived in.
PersistentKeyMap<CameraKeyframe> camera_key_map_of(std::vector<CameraKeyframe> keys);
}
