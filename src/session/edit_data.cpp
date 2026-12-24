module;

#include <utility>
#include <vector>
#include "core/project_value.h"
#include <cstddef>
#include <cstdint>
#include <string>
#include "core/pose_set.h"
#include "io/pmx_reader.h"
#include <memory>
#include "core/evaluation_model_sources.h"
#include "core/physics_model_sources.h"
#include <type_traits>
#include "io/data_sink.h"
#include <string_view>
#include <chrono>
#include "core/display_options.h"
#include "core/gesture_override.h"
#include "core/editor_camera.h"
#include <optional>
#include <unordered_map>
#include <tuple>

module mmdm.session;

import mmdm.cpu_render;
import mmdm.edit;
import mmdm.gizmo;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.persistent;
import mmdm.types;

namespace mmdm {

namespace {}

void VectorElementBytes<Model>::write(CanonicalBytes &out, const Model &value) { out.identity(value.identity()); }

ModelRecord::ModelRecord() { identity_ = compute(); }

ModelRecord::ModelRecord(std::string source_path, std::string reference)
    : source_path_(std::move(source_path)), reference_(std::move(reference)) {
    identity_ = compute();
}

//   Where the model file stands is the fact; the reference the project file spells is the same path written down
//   twice (a save rewrites it from the source), so it stays out of the identity: hashing a spelling would make the
//   same project answer differently from another directory or after a save and an open.
Identity ModelRecord::compute() const {
    CanonicalBytes payload;
    payload.text(source_path_);
    return merkle_identity("edit-data.model-record", nullptr, 0, payload.value());
}

Model::Model() { identity_ = compute(); }

Model::Model(int model_identity, MotionValue motion, ModelRecord record)
    : model_identity_(model_identity), motion_(std::move(motion)), record_(std::move(record)) {
    identity_ = compute();
}

Identity Model::compute() const {
    const Identity children[2] = {motion_.identity(), record_.identity()};
    CanonicalBytes payload;
    payload.i64(model_identity_);
    return merkle_identity("edit-data.model", children, 2, payload.value());
}

EditData::EditData() : project_(ProjectValue()) { identity_ = compute(); }

EditData::EditData(PersistentVector<Model> model_slots, PersistentVector<int> order,
                   PersistentKeyMap<CameraKeyframe> camera_keys, ProjectValue project)
    : model_slots_(std::move(model_slots)), order_(std::move(order)), camera_keys_(std::move(camera_keys)),
      project_(std::move(project)) {
    identity_ = compute();
}

Identity EditData::compute() const {
    std::vector<Identity> children;
    children.reserve(model_slots_.size() + 3);
    model_slots_.for_each([&children](const Model &model) { children.push_back(model.identity()); });
    children.push_back(order_.identity());
    children.push_back(camera_keys_.identity());
    children.push_back(project_.identity());
    CanonicalBytes payload;
    payload.size(model_slots_.size());
    payload.size(order_.size());
    return merkle_identity("edit-data.root", children.data(), children.size(), payload.value());
}

EditData EditData::with_model_at(std::size_t slot, Model model) const {
    EditData next(*this);
    next.model_slots_ = model_slots_.set(slot, model);
    next.identity_ = next.compute();
    return next;
}

const Model *EditData::model_at(std::size_t position) const {
    if (position >= order_.size())
        return nullptr;
    const int slot = order_.at(position);
    if (slot < 0 || static_cast<std::size_t>(slot) >= model_slots_.size())
        return nullptr;
    return &model_slots_.at(static_cast<std::size_t>(slot));
}

const MotionValue *EditData::motion_of(std::size_t position) const {
    const Model *model = model_at(position);
    return model == nullptr ? nullptr : &model->motion();
}

}
