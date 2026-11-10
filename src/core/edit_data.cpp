#include "core/edit_data.h"

#include <utility>
#include <vector>

namespace mmdm {

namespace {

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

void write_unknown(CanonicalBytes &out, const std::vector<ProjectUnknownMember> &members) {
    out.size(members.size());
    for (const ProjectUnknownMember &member : members)
        out.text(member.text);
}

}

void VectorElementBytes<ModelValue>::write(CanonicalBytes &out, const ModelValue &value) {
    out.identity(value.identity());
}

ModelRecord::ModelRecord() { identity_ = compute(); }

ModelRecord::ModelRecord(std::string source_path, std::string reference, std::string motion_source,
                         std::vector<ProjectUnknownMember> unknown)
    : source_path_(std::move(source_path)), reference_(std::move(reference)), motion_source_(std::move(motion_source)),
      unknown_(std::move(unknown)) {
    identity_ = compute();
}

//   Where the model file stands is the fact; the reference the project file spells and the motion's source are the
//   same path written down twice (a save rewrites both from the source), so they stay out of the identity: hashing a
//   spelling would make the same project answer differently from another directory or after a save and an open.
Identity ModelRecord::compute() const {
    CanonicalBytes payload;
    payload.text(source_path_);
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

EditData EditData::with_the_model_at(std::size_t slot, ModelValue model) const {
    EditData next(*this);
    next.model_slots_ = model_slots_.set(slot, model);
    next.identity_ = next.compute();
    return next;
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

}
