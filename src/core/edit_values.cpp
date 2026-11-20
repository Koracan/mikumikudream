#include "core/edit_values.h"

#include <algorithm>
#include <limits>
#include <optional>
#include <utility>

namespace mmdm {

namespace {

void write_curve(CanonicalBytes &out, const InterpolationCurve &curve) {
    out.i64(curve.x1);
    out.i64(curve.y1);
    out.i64(curve.x2);
    out.i64(curve.y2);
}

}

void VectorElementBytes<BoneKeyframe>::write(CanonicalBytes &out, const BoneKeyframe &value) {
    out.i64(value.frame);
    out.vec3(value.translation);
    out.vec4(value.rotation);
    write_curve(out, value.ix);
    write_curve(out, value.iy);
    write_curve(out, value.iz);
    write_curve(out, value.irotation);
    out.flag(value.physics_simulation_enabled);
    out.i64(value.file_record);
    out.bytes(value.raw_name_field.view());
    out.bytes(value.raw_interpolation.view());
}

void VectorElementBytes<MorphKeyframe>::write(CanonicalBytes &out, const MorphKeyframe &value) {
    out.i64(value.frame);
    out.f32(value.weight);
    out.i64(value.file_record);
    out.bytes(value.raw_name_field);
}

void VectorElementBytes<IkKeyframe>::write(CanonicalBytes &out, const IkKeyframe &value) {
    out.i64(value.frame);
    out.flag(value.enabled);
}

void VectorElementBytes<ControllerKeyframe>::write(CanonicalBytes &out, const ControllerKeyframe &value) {
    out.i64(value.frame);
    out.vec3(value.position);
    out.vec4(value.rotation);
}

void VectorElementBytes<CameraKeyframe>::write(CanonicalBytes &out, const CameraKeyframe &value) {
    out.i64(value.frame);
    out.vec3(value.look_at);
    out.vec3(value.angle);
    out.f32(value.distance);
    out.i64(value.fov);
    out.flag(value.perspective);
    write_curve(out, value.ix);
    write_curve(out, value.iy);
    write_curve(out, value.iz);
    write_curve(out, value.irotation);
    write_curve(out, value.idistance);
    write_curve(out, value.ifov);
}

namespace {

bool camera_key_order(const CameraKeyframe &a, const CameraKeyframe &b) {
    if (a.frame != b.frame)
        return a.frame < b.frame;
    CanonicalBytes left;
    CanonicalBytes right;
    VectorElementBytes<CameraKeyframe>::write(left, a);
    VectorElementBytes<CameraKeyframe>::write(right, b);
    const std::span<const char> left_bytes = left.value();
    const std::span<const char> right_bytes = right.value();
    return std::lexicographical_compare(
        left_bytes.begin(), left_bytes.end(), right_bytes.begin(), right_bytes.end(),
        [](char one, char other) { return static_cast<unsigned char>(one) < static_cast<unsigned char>(other); });
}

}

PersistentKeyMap<CameraKeyframe> camera_key_map_of(std::vector<CameraKeyframe> keys) {
    return PersistentKeyMap<CameraKeyframe>::from_a_sequence(std::move(keys), camera_key_order);
}

void VectorElementBytes<BoneTrackValue>::write(CanonicalBytes &out, const BoneTrackValue &value) {
    out.text(value.bone_name);
    out.identity(value.keyframes.identity());
}

void VectorElementBytes<MorphTrackValue>::write(CanonicalBytes &out, const MorphTrackValue &value) {
    out.text(value.morph_name);
    out.identity(value.keyframes.identity());
}

void VectorElementBytes<IkTrackValue>::write(CanonicalBytes &out, const IkTrackValue &value) {
    out.text(value.bone_name);
    out.identity(value.keyframes.identity());
}

void VectorElementBytes<ControllerTrackValue>::write(CanonicalBytes &out, const ControllerTrackValue &value) {
    out.text(value.name);
    out.text(value.parent_bone);
    out.vec3(value.rest);
    out.identity(value.keyframes.identity());
}

MotionValue::MotionValue() { identity_ = compute(); }

MotionValue::MotionValue(PersistentVector<BoneTrackValue> bone_tracks, PersistentVector<MorphTrackValue> morph_tracks,
                         PersistentVector<IkTrackValue> ik_tracks,
                         PersistentVector<ControllerTrackValue> controller_tracks)
    : bone_tracks_(std::move(bone_tracks)), morph_tracks_(std::move(morph_tracks)), ik_tracks_(std::move(ik_tracks)),
      controller_tracks_(std::move(controller_tracks)) {
    identity_ = compute();
}

Identity MotionValue::compute() const {
    const Identity children[4] = {bone_tracks_.identity(), morph_tracks_.identity(), ik_tracks_.identity(),
                                  controller_tracks_.identity()};
    CanonicalBytes payload;
    payload.size(bone_tracks_.size());
    payload.size(morph_tracks_.size());
    payload.size(ik_tracks_.size());
    payload.size(controller_tracks_.size());
    return merkle_identity("edit-data.motion", children, 4, payload.value());
}

bool MotionValue::empty() const {
    return bone_tracks_.empty() && morph_tracks_.empty() && ik_tracks_.empty() && controller_tracks_.empty();
}

namespace {

template <class Track> FrameIndex last_frame_of(const PersistentVector<Track> &tracks) {
    FrameIndex last = 0;
    for (std::size_t at = 0; at < tracks.size(); at++) {
        const std::optional<FrameIndex> here = tracks.at(at).keyframes.last_frame();
        if (here.has_value() && *here > last)
            last = *here;
    }
    return last;
}

template <class Track> std::size_t key_count_of(const PersistentVector<Track> &tracks) {
    std::size_t count = 0;
    for (std::size_t at = 0; at < tracks.size(); at++)
        count += tracks.at(at).keyframes.size();
    return count;
}

}

FrameIndex MotionValue::max_frame() const {
    FrameIndex last = last_frame_of(bone_tracks_);
    const FrameIndex morph = last_frame_of(morph_tracks_);
    const FrameIndex ik = last_frame_of(ik_tracks_);
    const FrameIndex controllers = last_frame_of(controller_tracks_);
    last = morph > last ? morph : last;
    last = ik > last ? ik : last;
    return controllers > last ? controllers : last;
}

std::size_t MotionValue::bone_keyframe_count() const { return key_count_of(bone_tracks_); }

std::size_t MotionValue::morph_keyframe_count() const { return key_count_of(morph_tracks_); }

std::size_t MotionValue::controller_keyframe_count() const { return key_count_of(controller_tracks_); }

namespace {

const std::string &name_of(const BoneTrackValue &track) { return track.bone_name; }
const std::string &name_of(const MorphTrackValue &track) { return track.morph_name; }
const std::string &name_of(const IkTrackValue &track) { return track.bone_name; }
const std::string &name_of(const ControllerTrackValue &track) { return track.name; }

template <class Track> const Track *track_named(const PersistentVector<Track> &tracks, const std::string &name) {
    for (std::size_t at = 0; at < tracks.size(); at++) {
        if (name_of(tracks.at(at)) == name)
            return &tracks.at(at);
    }
    return nullptr;
}

template <class Track>
PersistentVector<Track> tracks_with_that_one(const PersistentVector<Track> &tracks, const Track &track) {
    for (std::size_t at = 0; at < tracks.size(); at++) {
        if (name_of(tracks.at(at)) == name_of(track))
            return tracks.set(at, track);
    }
    return tracks.push_back(track);
}

template <class Track>
PersistentVector<Track> tracks_without_that_one(const PersistentVector<Track> &tracks, const std::string &name) {
    for (std::size_t at = 0; at < tracks.size(); at++) {
        if (name_of(tracks.at(at)) == name)
            return tracks.erase(at);
    }
    return tracks;
}

}

const BoneTrackValue *bone_track_named(const MotionValue &motion, const std::string &bone) {
    return track_named(motion.bone_tracks(), bone);
}

std::size_t bone_track_position(const MotionValue &motion, const std::string &bone) {
    const PersistentVector<BoneTrackValue> &tracks = motion.bone_tracks();
    for (std::size_t at = 0; at < tracks.size(); at++) {
        if (tracks.at(at).bone_name == bone)
            return at;
    }
    return kNoSuchTrack;
}

const MorphTrackValue *morph_track_named(const MotionValue &motion, const std::string &morph) {
    return track_named(motion.morph_tracks(), morph);
}

const IkTrackValue *ik_track_named(const MotionValue &motion, const std::string &bone) {
    return track_named(motion.ik_tracks(), bone);
}

const ControllerTrackValue *controller_track_named(const MotionValue &motion, const std::string &name) {
    return track_named(motion.controller_tracks(), name);
}

MotionValue motion_with_that_bone_track(const MotionValue &motion, BoneTrackValue track) {
    return MotionValue(tracks_with_that_one(motion.bone_tracks(), track), motion.morph_tracks(), motion.ik_tracks(),
                       motion.controller_tracks());
}

MotionValue motion_with_the_bone_track_at(const MotionValue &motion, std::size_t at, BoneTrackValue track) {
    const PersistentVector<BoneTrackValue> &tracks = motion.bone_tracks();
    return MotionValue(at < tracks.size() ? tracks.set(at, track) : tracks.push_back(track), motion.morph_tracks(),
                       motion.ik_tracks(), motion.controller_tracks());
}

MotionValue motion_with_that_morph_track(const MotionValue &motion, MorphTrackValue track) {
    return MotionValue(motion.bone_tracks(), tracks_with_that_one(motion.morph_tracks(), track), motion.ik_tracks(),
                       motion.controller_tracks());
}

MotionValue motion_with_that_ik_track(const MotionValue &motion, IkTrackValue track) {
    return MotionValue(motion.bone_tracks(), motion.morph_tracks(), tracks_with_that_one(motion.ik_tracks(), track),
                       motion.controller_tracks());
}

MotionValue motion_with_that_controller_track(const MotionValue &motion, ControllerTrackValue track) {
    return MotionValue(motion.bone_tracks(), motion.morph_tracks(), motion.ik_tracks(),
                       tracks_with_that_one(motion.controller_tracks(), track));
}

MotionValue motion_without_the_bone_track_named(const MotionValue &motion, const std::string &bone) {
    return MotionValue(tracks_without_that_one(motion.bone_tracks(), bone), motion.morph_tracks(), motion.ik_tracks(),
                       motion.controller_tracks());
}

MotionValue motion_without_the_morph_track_named(const MotionValue &motion, const std::string &morph) {
    return MotionValue(motion.bone_tracks(), tracks_without_that_one(motion.morph_tracks(), morph), motion.ik_tracks(),
                       motion.controller_tracks());
}

MotionValue motion_without_the_ik_track_named(const MotionValue &motion, const std::string &bone) {
    return MotionValue(motion.bone_tracks(), motion.morph_tracks(), tracks_without_that_one(motion.ik_tracks(), bone),
                       motion.controller_tracks());
}

MotionValue motion_without_the_controller_track_named(const MotionValue &motion, const std::string &name) {
    return MotionValue(motion.bone_tracks(), motion.morph_tracks(), motion.ik_tracks(),
                       tracks_without_that_one(motion.controller_tracks(), name));
}

namespace {

bool the_sum_is_a_frame(FrameIndex frame, FrameIndex shift) {
    const long long moved = static_cast<long long>(frame) + static_cast<long long>(shift);
    return moved >= static_cast<long long>(std::numeric_limits<FrameIndex>::min()) &&
           moved <= static_cast<long long>(std::numeric_limits<FrameIndex>::max());
}

FrameIndex the_frame_shifted(FrameIndex frame, FrameIndex shift) {
    return static_cast<FrameIndex>(static_cast<long long>(frame) + static_cast<long long>(shift));
}

template <class Track, class Key> Track track_shifted(const Track &from, FrameIndex shift) {
    std::vector<Key> keys = from.keyframes.to_a_sequence();
    for (Key &key : keys)
        key.frame = the_frame_shifted(key.frame, shift);
    Track moved = from;
    moved.keyframes = PersistentKeyMap<Key>::from_a_sequence(std::move(keys), frame_key_order<Key>);
    return moved;
}

//   The records of a frame the incoming action also lands on are dropped whole, and every other record the old track
//   carries keeps the place it already had: the sort is by frame alone, so a frame's records stay in the order the
//   track already held them in.
template <class Track, class Key>
PersistentVector<Track> tracks_merged(const PersistentVector<Track> &onto, const PersistentVector<Track> &from,
                                      FrameIndex shift) {
    std::vector<Track> tracks = onto.to_a_sequence();
    from.for_each([&](const Track &incoming) {
        const Track moved = track_shifted<Track, Key>(incoming, shift);
        const std::string name = name_of(moved);
        auto held =
            std::find_if(tracks.begin(), tracks.end(), [&name](const Track &track) { return name_of(track) == name; });
        if (held == tracks.end()) {
            tracks.push_back(moved);
            return;
        }
        const PersistentKeyMap<Key> &landing = moved.keyframes;
        std::vector<Key> keys;
        keys.reserve(held->keyframes.size() + landing.size());
        held->keyframes.for_each([&](const Key &key) {
            if (landing.find(key.frame) == nullptr)
                keys.push_back(key);
        });
        landing.for_each([&](const Key &key) { keys.push_back(key); });
        held->keyframes = PersistentKeyMap<Key>::from_a_sequence(std::move(keys), frame_key_order<Key>);
    });
    return PersistentVector<Track>::from_a_sequence(tracks);
}

template <class Key, class Track>
std::optional<FrameIndex> a_key_out_of_range(const PersistentVector<Track> &tracks, FrameIndex shift) {
    std::optional<FrameIndex> out;
    for (std::size_t at = 0; at < tracks.size() && !out.has_value(); at++) {
        tracks.at(at).keyframes.for_each([&](const Key &key) {
            if (!out.has_value() && !the_sum_is_a_frame(key.frame, shift))
                out = key.frame;
        });
    }
    return out;
}

}

MotionValue motion_merged_at_the_shift(const MotionValue &onto, const MotionValue &from, FrameIndex shift) {
    return MotionValue(tracks_merged<BoneTrackValue, BoneKeyframe>(onto.bone_tracks(), from.bone_tracks(), shift),
                       tracks_merged<MorphTrackValue, MorphKeyframe>(onto.morph_tracks(), from.morph_tracks(), shift),
                       tracks_merged<IkTrackValue, IkKeyframe>(onto.ik_tracks(), from.ik_tracks(), shift),
                       tracks_merged<ControllerTrackValue, ControllerKeyframe>(onto.controller_tracks(),
                                                                               from.controller_tracks(), shift));
}

PersistentKeyMap<CameraKeyframe> camera_keys_merged_at_the_shift(const PersistentKeyMap<CameraKeyframe> &onto,
                                                                 const std::vector<CameraKeyframe> &from,
                                                                 FrameIndex shift) {
    std::vector<CameraKeyframe> moved = from;
    for (CameraKeyframe &key : moved)
        key.frame = the_frame_shifted(key.frame, shift);
    const PersistentKeyMap<CameraKeyframe> landing = camera_key_map_of(moved);
    std::vector<CameraKeyframe> keys;
    keys.reserve(onto.size() + landing.size());
    onto.for_each([&](const CameraKeyframe &key) {
        if (landing.find(key.frame) == nullptr)
            keys.push_back(key);
    });
    landing.for_each([&](const CameraKeyframe &key) { keys.push_back(key); });
    return camera_key_map_of(std::move(keys));
}

std::optional<FrameIndex> the_shift_pushing_a_key_out_of_range(const MotionValue &from, FrameIndex shift) {
    if (const std::optional<FrameIndex> bone = a_key_out_of_range<BoneKeyframe>(from.bone_tracks(), shift);
        bone.has_value())
        return bone;
    if (const std::optional<FrameIndex> morph = a_key_out_of_range<MorphKeyframe>(from.morph_tracks(), shift);
        morph.has_value())
        return morph;
    if (const std::optional<FrameIndex> ik = a_key_out_of_range<IkKeyframe>(from.ik_tracks(), shift); ik.has_value())
        return ik;
    return a_key_out_of_range<ControllerKeyframe>(from.controller_tracks(), shift);
}

std::optional<FrameIndex> the_shift_pushing_a_camera_key_out_of_range(const std::vector<CameraKeyframe> &from,
                                                                      FrameIndex shift) {
    for (const CameraKeyframe &key : from) {
        if (!the_sum_is_a_frame(key.frame, shift))
            return key.frame;
    }
    return std::nullopt;
}

MotionValue motion_with_a_bone_key(const MotionValue &old, const std::string &bone, FrameIndex frame,
                                   const BoneKeyframe &key, bool has_key, std::size_t *removed) {
    return motion_with_a_bone_key_at(old, bone_track_position(old, bone), bone, frame, key, has_key, removed);
}

MotionValue motion_with_a_bone_key_at(const MotionValue &old, std::size_t at, const std::string &bone, FrameIndex frame,
                                      const BoneKeyframe &key, bool has_key, std::size_t *removed) {
    if (removed != nullptr)
        *removed = 0;
    const PersistentVector<BoneTrackValue> &tracks = old.bone_tracks();
    const bool held = at < tracks.size();
    if (!has_key) {
        if (!held)
            return old;
        BoneTrackValue track = tracks.at(at);
        std::size_t gone = 0;
        track.keyframes = track.keyframes.erase(frame, &gone);
        if (removed != nullptr)
            *removed = gone;
        return gone == 0 ? old : motion_with_the_bone_track_at(old, at, std::move(track));
    }
    BoneTrackValue track = held ? tracks.at(at) : BoneTrackValue{};
    track.bone_name = bone;
    track.keyframes = track.keyframes.set(frame, key);
    return motion_with_the_bone_track_at(old, at, std::move(track));
}

MotionValue motion_with_a_morph_key(const MotionValue &old, const std::string &morph, FrameIndex frame,
                                    const MorphKeyframe &key, bool has_key, std::size_t *removed) {
    if (removed != nullptr)
        *removed = 0;
    const MorphTrackValue *held = morph_track_named(old, morph);
    if (!has_key) {
        if (held == nullptr)
            return old;
        MorphTrackValue track = *held;
        std::size_t gone = 0;
        track.keyframes = track.keyframes.erase(frame, &gone);
        if (removed != nullptr)
            *removed = gone;
        return gone == 0 ? old : motion_with_that_morph_track(old, std::move(track));
    }
    MorphTrackValue track = held != nullptr ? *held : MorphTrackValue{};
    track.morph_name = morph;
    track.keyframes = track.keyframes.set(frame, key);
    return motion_with_that_morph_track(old, std::move(track));
}

MotionValue motion_with_an_ik_key(const MotionValue &old, const std::string &bone, FrameIndex frame,
                                  const IkKeyframe &key, bool has_key, std::size_t *removed) {
    if (removed != nullptr)
        *removed = 0;
    const IkTrackValue *held = ik_track_named(old, bone);
    if (!has_key) {
        if (held == nullptr)
            return old;
        IkTrackValue track = *held;
        std::size_t gone = 0;
        track.keyframes = track.keyframes.erase(frame, &gone);
        if (removed != nullptr)
            *removed = gone;
        return gone == 0 ? old : motion_with_that_ik_track(old, std::move(track));
    }
    IkTrackValue track = held != nullptr ? *held : IkTrackValue{};
    track.bone_name = bone;
    track.keyframes = track.keyframes.set(frame, key);
    return motion_with_that_ik_track(old, std::move(track));
}

MotionValue motion_with_a_controller_key(const MotionValue &old, const std::string &name, FrameIndex frame,
                                         const ControllerKeyframe &key, bool has_key, std::size_t *removed) {
    if (removed != nullptr)
        *removed = 0;
    const ControllerTrackValue *held = controller_track_named(old, name);
    if (!has_key) {
        if (held == nullptr)
            return old;
        ControllerTrackValue track = *held;
        std::size_t gone = 0;
        track.keyframes = track.keyframes.erase(frame, &gone);
        if (removed != nullptr)
            *removed = gone;
        return gone == 0 ? old : motion_with_that_controller_track(old, std::move(track));
    }
    ControllerTrackValue track = held != nullptr ? *held : ControllerTrackValue{};
    track.name = name;
    track.keyframes = track.keyframes.set(frame, key);
    return motion_with_that_controller_track(old, std::move(track));
}

CameraTrackValue::CameraTrackValue() { identity_ = compute(); }

CameraTrackValue::CameraTrackValue(std::string source, PersistentKeyMap<CameraKeyframe> keys)
    : source_(std::move(source)), keys_(std::move(keys)) {
    identity_ = compute();
}

//   The keys are the content; the source says which file they came from (this project, or the motion file they were
//   read out of), a spelling that a save and an open rewrites.
Identity CameraTrackValue::compute() const {
    const Identity children[1] = {keys_.identity()};
    CanonicalBytes payload;
    payload.size(keys_.size());
    return merkle_identity("edit-data.camera-track", children, 1, payload.value());
}

StaticValue::StaticValue() { identity_ = compute(); }

StaticValue::StaticValue(InstanceTransform transform) : transform_(transform) { identity_ = compute(); }

Identity StaticValue::compute() const {
    CanonicalBytes payload;
    payload.vec3(transform_.translation);
    payload.vec4(transform_.rotation);
    return merkle_identity("edit-data.static", nullptr, 0, payload.value());
}

GraphValue::GraphValue() { identity_ = compute(); }

GraphValue::GraphValue(std::string text, std::string source, std::string origin)
    : present_(true), text_(std::move(text)), source_(std::move(source)), origin_(std::move(origin)) {
    identity_ = compute();
}

//   The constraints' text is the content; the source and the origin say where that text came from (a file, the
//   model's own IK, this project file), which a save and an open rewrites.
Identity GraphValue::compute() const {
    CanonicalBytes payload;
    payload.flag(present_);
    payload.text(text_);
    return merkle_identity("edit-data.graph", nullptr, 0, payload.value());
}

}
