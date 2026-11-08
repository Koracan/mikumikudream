#pragma once

#include "core/scene.h"
#include "physics/physics_profile.h"
#include "core/edit_values.h"
#include "core/merkle.h"
#include "core/persistent_key_map.h"
#include "core/persistent_vector.h"
#include "session/project_file.h"

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace session {

//   The part of the project file that talks about this model and nothing else, plus the file the model itself came
//   from: where a model stands is one fact, and the reference in a saved project is that same fact written down. A
//   model whose record carries no reference answers with its own source.
class ModelRecord {
  public:
    ModelRecord();
    ModelRecord(std::string source_path, std::string reference, std::string motion_source,
                std::vector<ProjectUnknownMember> unknown);

    const Identity &identity() const { return identity_; }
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
    Identity identity_;
};

//   One model of the edit data: its number in the pool, its static half, its action, its graph and its record.
class ModelValue {
  public:
    ModelValue();
    ModelValue(int model_identity, StaticValue static_half, MotionValue motion, GraphValue graph, ModelRecord record);

    const Identity &identity() const { return identity_; }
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
    Identity identity_;
};

//   A model inside the model vector: its identity is what the node above it composes, so the vector writes that
//   identity and not the model's bytes.
}

template <> struct VectorElementBytes<session::ModelValue> {
    static void write(CanonicalBytes &out, const session::ModelValue &value);
};

namespace session {

//   The span of the timeline: where it starts, how fast it runs, and whether its end was pinned. The end itself
//   is derived from the keys and the camera track, so it is not here.
class TimelineValue {
  public:
    TimelineValue();
    TimelineValue(FrameIndex start_frame, int fps, bool end_pinned, FrameIndex pinned_end);

    const Identity &identity() const { return identity_; }
    FrameIndex start_frame() const { return start_frame_; }
    int fps() const { return fps_; }
    bool end_pinned() const { return end_pinned_; }
    FrameIndex pinned_end() const { return pinned_end_; }

  private:
    Identity compute() const;

    FrameIndex start_frame_ = 0;
    int fps_ = kTimelineFPS;
    bool end_pinned_ = false;
    FrameIndex pinned_end_ = 0;
    Identity identity_;
};

//   The rest of the document: the number pool's cursor, gravity, the object list, and the segments of the project
//   file this version reads only to write them back.
class ProjectValue {
  public:
    ProjectValue();
    ProjectValue(TimelineValue timeline, int identity_cursor, Vec3 gravity, std::vector<SceneObject> objects,
                 ProjectViewport viewport, ProjectSessionOptions session, std::vector<ProjectUnknownMember> unknown,
                 std::vector<ProjectUnknownMember> transform_unknown,
                 std::vector<ProjectUnknownMember> timeline_unknown, std::vector<ProjectUnknownMember> scene_unknown);

    const Identity &identity() const { return identity_; }
    const TimelineValue &timeline() const { return timeline_; }
    int identity_cursor() const { return identity_cursor_; }
    const Vec3 &gravity() const { return gravity_; }
    const std::vector<SceneObject> &objects() const { return objects_; }
    const ProjectViewport &viewport() const { return viewport_; }
    const ProjectSessionOptions &session() const { return session_; }
    const std::vector<ProjectUnknownMember> &unknown() const { return unknown_; }
    const std::vector<ProjectUnknownMember> &transform_unknown() const { return transform_unknown_; }
    const std::vector<ProjectUnknownMember> &timeline_unknown() const { return timeline_unknown_; }
    const std::vector<ProjectUnknownMember> &scene_unknown() const { return scene_unknown_; }

  private:
    Identity compute() const;

    TimelineValue timeline_;
    int identity_cursor_ = 0;
    Vec3 gravity_{0.0f, -98.0f, 0.0f};
    std::vector<SceneObject> objects_;
    ProjectViewport viewport_;
    ProjectSessionOptions session_;
    std::vector<ProjectUnknownMember> unknown_;
    std::vector<ProjectUnknownMember> transform_unknown_;
    std::vector<ProjectUnknownMember> timeline_unknown_;
    std::vector<ProjectUnknownMember> scene_unknown_;
    Identity identity_;
};

//   The edit data: every fact an edit can change, and nothing an edit can only derive. Models are held in slot
//   order and order() is the permutation that says which slot stands where, so moving a model writes one leaf.
class EditData {
  public:
    EditData();
    EditData(PersistentVector<ModelValue> model_slots, PersistentVector<int> order, CameraTrackValue camera_track,
             PhysicsProfile profile, ProjectValue project);

    const Identity &identity() const { return identity_; }

    std::size_t models() const { return order_.size(); }
    //   Precondition: position < models(). Null means the position names no model.
    const ModelValue *model_at(std::size_t position) const;
    const MotionValue *motion_of(std::size_t position) const;
    const GraphValue *graph_of(std::size_t position) const;
    const PersistentKeyMap<CameraKeyframe> &camera_keys() const { return camera_track_.keys(); }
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
    Identity identity_;
};

//   One model value out of the instance the loading road already has. The asset half (skeleton, vertices,
//   materials) is not edit data: it is read from the file, not edited.
ModelValue model_value_of(const ModelInstance &instance, const GraphValue &graph, const ModelRecord &record);

//   What the loading road knows besides the scene and the document it read: the profile this run steps under,
//   the graphs it put on the models, where the camera track came from, and whether the end is pinned.
struct LoadFacts {
    PhysicsProfile profile;
    std::vector<GraphValue> graphs;
    std::string camera_source;
    bool end_pinned = false;
    FrameIndex pinned_end = 0;
};

//   The loading road: one scene plus the document it came from plus those facts. This is how a session gets its
//   edit data; it is not a second copy of anything the session already holds.
EditData from_the_scene(const Scene &scene, const ProjectDocument &project, const LoadFacts &facts);

}
}
