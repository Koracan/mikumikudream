#pragma once

#include "core/edit_values.h"
#include "core/key_types.h"
#include "core/merkle.h"
#include "core/persistent_key_map.h"
#include "core/persistent_vector.h"
#include "core/physics_profile.h"
#include "core/project_value.h"

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {

//   The part of the project file that talks about this model and nothing else, plus the file the model itself came
//   from: where a model stands is one fact, and the reference in a saved project is that same fact written down. A
//   model whose record carries no reference answers with its own source.
class ModelRecord {
  public:
    ModelRecord();
    ModelRecord(std::string source_path, std::string reference, std::string motion_source,
                std::vector<ProjectUnknownMember> unknown);

    const Identity &identity() const {
        if (identity_.empty())
            identity_ = compute();
        return identity_;
    }
    const std::string &source_path() const { return source_path_; }
    const std::string &reference() const { return reference_; }
    const std::string &motion_source() const { return motion_source_; }
    const std::vector<ProjectUnknownMember> &unknown() const { return unknown_; }

  private:
    Identity compute() const;

    std::string source_path_;
    std::string reference_;
    std::string motion_source_;
    std::vector<ProjectUnknownMember> unknown_;
    mutable Identity identity_;
};

//   One model of the edit data: its number in the pool, its static half, its action, its graph and its record.
class ModelValue {
  public:
    ModelValue();
    ModelValue(int model_identity, StaticValue static_half, MotionValue motion, GraphValue graph, ModelRecord record);

    const Identity &identity() const {
        if (identity_.empty())
            identity_ = compute();
        return identity_;
    }
    int model_identity() const { return model_identity_; }
    const StaticValue &static_half() const { return static_half_; }
    const MotionValue &motion() const { return motion_; }
    const GraphValue &graph() const { return graph_; }
    const ModelRecord &record() const { return record_; }

  private:
    Identity compute() const;

    int model_identity_ = 0;
    StaticValue static_half_;
    MotionValue motion_;
    GraphValue graph_;
    ModelRecord record_;
    mutable Identity identity_;
};

//   The edit data: every fact an edit can change, and nothing an edit can only derive. Models are held in slot
//   order and order() is the permutation that says which slot stands where, so moving a model writes one leaf.
class EditData {
  public:
    EditData();
    EditData(PersistentVector<ModelValue> model_slots, PersistentVector<int> order, CameraTrackValue camera_track,
             PhysicsProfile profile, ProjectValue project);

    const Identity &identity() const {
        if (identity_.empty())
            identity_ = compute();
        return identity_;
    }
    //   它算过了没有：问一句不引起算。
    bool identity_is_computed() const { return !identity_.empty(); }

    std::size_t models() const { return order_.size(); }
    //   Precondition: position < models(). Null means the position names no model.
    const ModelValue *model_at(std::size_t position) const;
    const MotionValue *motion_of(std::size_t position) const;
    const GraphValue *graph_of(std::size_t position) const;
    const PersistentVector<CameraKeyframe> &camera_keys() const { return camera_track_.keys(); }
    const std::string &camera_source() const { return camera_track_.source(); }
    const PhysicsProfile &profile() const { return profile_; }
    const Identity &profile_identity() const { return profile_identity_; }
    const ProjectValue &project() const { return project_; }
    FrameIndex start_frame() const { return project_.timeline().start_frame(); }
    int fps() const { return project_.timeline().fps(); }
    const PersistentVector<int> &order() const { return order_; }
    const PersistentVector<ModelValue> &model_slots() const { return model_slots_; }

  private:
    Identity compute() const;

    PersistentVector<ModelValue> model_slots_;
    PersistentVector<int> order_;
    CameraTrackValue camera_track_;
    PhysicsProfile profile_;
    Identity profile_identity_;
    ProjectValue project_;
    mutable Identity identity_;
};

template <> struct VectorElementBytes<ModelValue> {
    static void write(CanonicalBytes &out, const ModelValue &value);
};

}
