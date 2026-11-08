#include "core/edit_values.h"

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

void VectorElementBytes<int>::write(CanonicalBytes &out, const int &value) { out.i64(value); }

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
    out.bytes(value.raw_name_field);
    out.bytes(value.raw_interpolation);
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

MotionValue::MotionValue(std::string target_model_name, float preferred_fps,
                         std::vector<std::uint8_t> raw_model_name_field, PersistentVector<BoneTrackValue> bone_tracks,
                         PersistentVector<MorphTrackValue> morph_tracks, PersistentVector<IkTrackValue> ik_tracks,
                         PersistentVector<ControllerTrackValue> controller_tracks)
    : target_model_name_(std::move(target_model_name)), preferred_fps_(preferred_fps),
      raw_model_name_field_(std::move(raw_model_name_field)), bone_tracks_(std::move(bone_tracks)),
      morph_tracks_(std::move(morph_tracks)), ik_tracks_(std::move(ik_tracks)),
      controller_tracks_(std::move(controller_tracks)) {
    identity_ = compute();
}

Identity MotionValue::compute() const {
    const Identity children[4] = {bone_tracks_.identity(), morph_tracks_.identity(), ik_tracks_.identity(),
                                  controller_tracks_.identity()};
    CanonicalBytes payload;
    payload.text(target_model_name_);
    payload.f32(preferred_fps_);
    payload.bytes(raw_model_name_field_);
    payload.size(bone_tracks_.size());
    payload.size(morph_tracks_.size());
    payload.size(ik_tracks_.size());
    payload.size(controller_tracks_.size());
    return merkle_identity("edit-data.motion", children, 4, payload.value());
}

bool MotionValue::empty() const {
    return bone_tracks_.empty() && morph_tracks_.empty() && ik_tracks_.empty() && controller_tracks_.empty();
}

const BoneTrackValue *the_bone_track_named(const MotionValue &motion, const std::string &bone) {
    const PersistentVector<BoneTrackValue> &tracks = motion.bone_tracks();
    for (std::size_t at = 0; at < tracks.size(); at++) {
        if (tracks.at(at).bone_name == bone)
            return &tracks.at(at);
    }
    return nullptr;
}

MotionValue the_motion_with_that_bone_track(const MotionValue &motion, BoneTrackValue track) {
    const PersistentVector<BoneTrackValue> &tracks = motion.bone_tracks();
    PersistentVector<BoneTrackValue> grown = tracks;
    bool replaced = false;
    for (std::size_t at = 0; at < tracks.size(); at++) {
        if (tracks.at(at).bone_name != track.bone_name)
            continue;
        grown = grown.set(at, track);
        replaced = true;
        break;
    }
    if (!replaced)
        grown = grown.push_back(track);
    return MotionValue(motion.target_model_name(), motion.preferred_fps(), motion.raw_model_name_field(), grown,
                       motion.morph_tracks(), motion.ik_tracks(), motion.controller_tracks());
}

MotionValue the_motion_with_a_bone_key(const MotionValue &old, const std::string &bone, FrameIndex frame,
                                       const BoneKeyframe &key, bool has_key, std::size_t *removed) {
    if (removed != nullptr)
        *removed = 0;
    const BoneTrackValue *held = the_bone_track_named(old, bone);
    if (!has_key) {
        if (held == nullptr)
            return old;
        BoneTrackValue track = *held;
        std::size_t gone = 0;
        track.keyframes = track.keyframes.erase(frame, &gone);
        if (removed != nullptr)
            *removed = gone;
        return gone == 0 ? old : the_motion_with_that_bone_track(old, std::move(track));
    }
    BoneTrackValue track = held != nullptr ? *held : BoneTrackValue{};
    track.bone_name = bone;
    track.keyframes = track.keyframes.set(frame, key);
    return the_motion_with_that_bone_track(old, std::move(track));
}

CameraTrackValue::CameraTrackValue() { identity_ = compute(); }

CameraTrackValue::CameraTrackValue(std::string source, PersistentKeyMap<CameraKeyframe> keys)
    : source_(std::move(source)), keys_(std::move(keys)) {
    identity_ = compute();
}

Identity CameraTrackValue::compute() const {
    const Identity children[1] = {keys_.identity()};
    CanonicalBytes payload;
    payload.text(source_);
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

Identity GraphValue::compute() const {
    CanonicalBytes payload;
    payload.flag(present_);
    payload.text(text_);
    payload.text(source_);
    payload.text(origin_);
    return merkle_identity("edit-data.graph", nullptr, 0, payload.value());
}

}
