#include "session/edit_data.h"

#include <algorithm>
#include <utility>

namespace mmdm {
namespace session {

namespace {

void write_curve(CanonicalBytes &out, const InterpolationCurve &curve) {
    out.i64(curve.x1);
    out.i64(curve.y1);
    out.i64(curve.x2);
    out.i64(curve.y2);
}

void write_unknown(CanonicalBytes &out, const std::vector<ProjectUnknownMember> &members) {
    out.size(members.size());
    for (const ProjectUnknownMember &member : members)
        out.text(member.text);
}

//   Canonical order inside one track: frame ascending, and two records at one frame decided by the record they came
//   from (a key an edit wrote carries no record, and comes after the ones a file carried). The same keys therefore
//   give the same value however they were reached.
template <class Key> bool the_canonical_order(const Key &a, const Key &b) {
    if (a.frame != b.frame)
        return a.frame < b.frame;
    const bool a_from_a_file = a.file_record >= 0;
    const bool b_from_a_file = b.file_record >= 0;
    if (a_from_a_file != b_from_a_file)
        return a_from_a_file;
    return a.file_record < b.file_record;
}

//   The keys that carry no record of their own are ordered by frame alone.
template <class Key> bool the_frame_order(const Key &a, const Key &b) { return a.frame < b.frame; }

void write_objects(CanonicalBytes &out, const std::vector<SceneObject> &objects) {
    out.size(objects.size());
    for (const SceneObject &object : objects) {
        out.i64(static_cast<long long>(object.kind));
        out.size(object.index);
        out.text(object.name);
    }
}

//   The profile file's own bytes, plus the three fields that text leaves out: two profiles that differ only in
//   one of those are two different physics inputs, so they must not share an identity.
void write_profile(CanonicalBytes &out, const PhysicsProfile &profile) {
    out.text(builtin_profile_canonical_text(profile));
    out.i64(static_cast<long long>(profile.origin));
    out.text(profile.source_path);
    out.size(profile.allowed_substeps.size());
    for (int substeps : profile.allowed_substeps)
        out.i64(substeps);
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

void VectorElementBytes<ModelValue>::write(CanonicalBytes &out, const ModelValue &value) {
    out.identity(value.identity());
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

ModelRecord::ModelRecord() { identity_ = compute(); }

ModelRecord::ModelRecord(std::string source_path, std::string reference, std::string motion_source,
                         std::vector<ProjectUnknownMember> unknown)
    : source_path_(std::move(source_path)), reference_(std::move(reference)), motion_source_(std::move(motion_source)),
      unknown_(std::move(unknown)) {
    identity_ = compute();
}

Identity ModelRecord::compute() const {
    CanonicalBytes payload;
    payload.text(source_path_);
    payload.text(reference_);
    payload.text(motion_source_);
    write_unknown(payload, unknown_);
    return merkle_identity("edit-data.model-record", nullptr, 0, payload.value());
}

ModelValue::ModelValue() { identity_ = compute(); }

ModelValue::ModelValue(int model_identity, StaticValue static_half, MotionValue motion, GraphValue graph,
                       ModelRecord record)
    : model_identity_(model_identity), static_half_(std::move(static_half)), motion_(std::move(motion)),
      graph_(std::move(graph)), record_(std::move(record)) {
    identity_ = compute();
}

Identity ModelValue::compute() const {
    const Identity children[4] = {static_half_.identity(), motion_.identity(), graph_.identity(), record_.identity()};
    CanonicalBytes payload;
    payload.i64(model_identity_);
    return merkle_identity("edit-data.model", children, 4, payload.value());
}

TimelineValue::TimelineValue() { identity_ = compute(); }

TimelineValue::TimelineValue(FrameIndex start_frame, int fps, bool end_pinned, FrameIndex pinned_end)
    : start_frame_(start_frame), fps_(fps), end_pinned_(end_pinned), pinned_end_(pinned_end) {
    identity_ = compute();
}

Identity TimelineValue::compute() const {
    CanonicalBytes payload;
    payload.i64(start_frame_);
    payload.i64(fps_);
    payload.flag(end_pinned_);
    payload.i64(pinned_end_);
    return merkle_identity("edit-data.timeline", nullptr, 0, payload.value());
}

ProjectValue::ProjectValue() { identity_ = compute(); }

ProjectValue::ProjectValue(TimelineValue timeline, int identity_cursor, Vec3 gravity, std::vector<SceneObject> objects,
                           ProjectViewport viewport, ProjectSessionOptions session,
                           std::vector<ProjectUnknownMember> unknown,
                           std::vector<ProjectUnknownMember> transform_unknown,
                           std::vector<ProjectUnknownMember> timeline_unknown,
                           std::vector<ProjectUnknownMember> scene_unknown)
    : timeline_(std::move(timeline)), identity_cursor_(identity_cursor), gravity_(gravity),
      objects_(std::move(objects)), viewport_(std::move(viewport)), session_(std::move(session)),
      unknown_(std::move(unknown)), transform_unknown_(std::move(transform_unknown)),
      timeline_unknown_(std::move(timeline_unknown)), scene_unknown_(std::move(scene_unknown)) {
    identity_ = compute();
}

Identity ProjectValue::compute() const {
    const Identity children[1] = {timeline_.identity()};
    CanonicalBytes payload;
    payload.i64(identity_cursor_);
    payload.vec3(gravity_);
    write_objects(payload, objects_);
    //   The document's viewport carries the frame the cursor stands on and the aspect the call brings in; neither
    //   is an input of the document, so only what this version does not read goes in here.
    write_unknown(payload, viewport_.unknown);
    write_unknown(payload, session_.unknown);
    write_unknown(payload, unknown_);
    write_unknown(payload, transform_unknown_);
    write_unknown(payload, timeline_unknown_);
    write_unknown(payload, scene_unknown_);
    return merkle_identity("edit-data.project", children, 1, payload.value());
}

EditData::EditData() : profile_(builtin_physics_profile()), project_(ProjectValue()) {
    CanonicalBytes payload;
    write_profile(payload, profile_);
    profile_identity_ = merkle_identity("edit-data.profile", nullptr, 0, payload.value());
    identity_ = compute();
}

EditData::EditData(PersistentVector<ModelValue> model_slots, PersistentVector<int> order, CameraTrackValue camera_track,
                   PhysicsProfile profile, ProjectValue project)
    : model_slots_(std::move(model_slots)), order_(std::move(order)), camera_track_(std::move(camera_track)),
      profile_(std::move(profile)), project_(std::move(project)) {
    CanonicalBytes payload;
    write_profile(payload, profile_);
    profile_identity_ = merkle_identity("edit-data.profile", nullptr, 0, payload.value());
    identity_ = compute();
}

Identity EditData::compute() const {
    std::vector<Identity> children;
    children.reserve(model_slots_.size() + 4);
    model_slots_.for_each([&children](const ModelValue &model) { children.push_back(model.identity()); });
    children.push_back(order_.identity());
    children.push_back(camera_track_.identity());
    children.push_back(profile_identity_);
    children.push_back(project_.identity());
    CanonicalBytes payload;
    payload.size(model_slots_.size());
    payload.size(order_.size());
    return merkle_identity("edit-data.root", children.data(), children.size(), payload.value());
}

const ModelValue *EditData::model_at(std::size_t position) const {
    if (position >= order_.size())
        return nullptr;
    const int slot = order_.at(position);
    if (slot < 0 || static_cast<std::size_t>(slot) >= model_slots_.size())
        return nullptr;
    return &model_slots_.at(static_cast<std::size_t>(slot));
}

const MotionValue *EditData::motion_of(std::size_t position) const {
    const ModelValue *model = model_at(position);
    return model == nullptr ? nullptr : &model->motion();
}

const GraphValue *EditData::graph_of(std::size_t position) const {
    const ModelValue *model = model_at(position);
    return model == nullptr ? nullptr : &model->graph();
}

ModelValue model_value_of(const ModelInstance &instance, const GraphValue &graph, const ModelRecord &record) {
    std::vector<BoneTrackValue> bone_tracks;
    bone_tracks.reserve(instance.motion.bone_tracks.size());
    for (const BoneTrack &track : instance.motion.bone_tracks)
        bone_tracks.push_back(BoneTrackValue{track.bone_name, PersistentKeyMap<BoneKeyframe>::from_a_sequence(
                                                                  track.keyframes, the_canonical_order<BoneKeyframe>)});
    std::vector<MorphTrackValue> morph_tracks;
    morph_tracks.reserve(instance.motion.morph_tracks.size());
    for (const MorphTrack &track : instance.motion.morph_tracks)
        morph_tracks.push_back(MorphTrackValue{
            track.morph_name,
            PersistentKeyMap<MorphKeyframe>::from_a_sequence(track.keyframes, the_canonical_order<MorphKeyframe>)});
    std::vector<IkTrackValue> ik_tracks;
    ik_tracks.reserve(instance.motion.ik_tracks.size());
    for (const IkTrack &track : instance.motion.ik_tracks)
        ik_tracks.push_back(IkTrackValue{track.bone_name, PersistentKeyMap<IkKeyframe>::from_a_sequence(
                                                              track.keyframes, the_frame_order<IkKeyframe>)});
    std::vector<ControllerTrackValue> controller_tracks;
    controller_tracks.reserve(instance.motion.controller_tracks.size());
    for (const ControllerTrack &track : instance.motion.controller_tracks)
        controller_tracks.push_back(ControllerTrackValue{track.name, track.parent_bone, track.rest,
                                                         PersistentKeyMap<ControllerKeyframe>::from_a_sequence(
                                                             track.keyframes, the_frame_order<ControllerKeyframe>)});
    MotionValue motion(instance.motion.target_model_name, instance.motion.preferred_fps,
                       instance.motion.raw_model_name_field,
                       PersistentVector<BoneTrackValue>::from_a_sequence(bone_tracks),
                       PersistentVector<MorphTrackValue>::from_a_sequence(morph_tracks),
                       PersistentVector<IkTrackValue>::from_a_sequence(ik_tracks),
                       PersistentVector<ControllerTrackValue>::from_a_sequence(controller_tracks));
    const StaticValue static_half(instance.transform);
    return ModelValue(instance.identity, std::move(static_half), std::move(motion), graph, record);
}

EditData from_the_scene(const Scene &scene, const ProjectDocument &project, const LoadFacts &facts) {
    std::vector<ModelValue> slots;
    slots.reserve(scene.models.size());
    int identity_cursor = 0;
    for (std::size_t i = 0; i < scene.models.size(); i++) {
        const ModelInstance &instance = scene.models[i];
        const GraphValue graph = i < facts.graphs.size() ? facts.graphs[i] : GraphValue();
        const ModelRecord record = i < project.models.size()
                                       ? ModelRecord(instance.source_path, project.models[i].reference,
                                                     project.models[i].motion_source, project.models[i].unknown)
                                       : ModelRecord(instance.source_path, std::string(), instance.motion_source,
                                                     std::vector<ProjectUnknownMember>());
        slots.push_back(model_value_of(instance, graph, record));
        identity_cursor = std::max(identity_cursor, instance.identity);
    }
    std::vector<int> order;
    order.reserve(slots.size());
    for (std::size_t i = 0; i < slots.size(); i++)
        order.push_back(static_cast<int>(i));
    const TimelineValue timeline(static_cast<FrameIndex>(project.start_frame), project.fps, facts.end_pinned,
                                 facts.pinned_end);
    const ProjectValue document(timeline, identity_cursor, project.gravity, project.objects, project.viewport,
                                project.session, project.unknown, project.transform_unknown, project.timeline_unknown,
                                project.scene_unknown);
    const CameraTrackValue camera_track(
        facts.camera_source,
        PersistentKeyMap<CameraKeyframe>::from_a_sequence(scene.camera_keyframes, the_frame_order<CameraKeyframe>));
    return EditData(PersistentVector<ModelValue>::from_a_sequence(slots), PersistentVector<int>::from_a_sequence(order),
                    camera_track, facts.profile, document);
}

}
}
