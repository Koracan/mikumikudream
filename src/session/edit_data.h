#pragma once

#include "core/scene.h"
#include "physics/physics_profile.h"
#include "session/merkle.h"
#include "session/persistent_vector.h"
#include "session/project_file.h"

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace session {

//   The byte writer of every element a vector holds. An element that holds a container of its own writes that
//   container's identity, not its bytes: a track's identity is its name and its key list's identity.
template <> struct VectorElementBytes<int> {
    static void write(CanonicalBytes &out, const int &value);
};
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

//   One morph's weight on this instance. It is the instance's own weight, not a key on a curve.
struct MorphWeight {
    std::string morph;
    float weight = 0.0f;
};
template <> struct VectorElementBytes<MorphWeight> {
    static void write(CanonicalBytes &out, const MorphWeight &value);
};

struct BoneTrackValue {
    std::string bone_name;
    PersistentVector<BoneKeyframe> keyframes;
};
struct MorphTrackValue {
    std::string morph_name;
    PersistentVector<MorphKeyframe> keyframes;
};
struct IkTrackValue {
    std::string bone_name;
    PersistentVector<IkKeyframe> keyframes;
};
struct ControllerTrackValue {
    std::string name;
    std::string parent_bone;
    Vec3 rest;
    PersistentVector<ControllerKeyframe> keyframes;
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
    MotionValue(std::string target_model_name, float preferred_fps, std::vector<std::uint8_t> raw_model_name_field,
                PersistentVector<BoneTrackValue> bone_tracks, PersistentVector<MorphTrackValue> morph_tracks,
                PersistentVector<IkTrackValue> ik_tracks,
                PersistentVector<ControllerTrackValue> controller_tracks);

    const Identity &identity() const { return identity_; }
    const std::string &target_model_name() const { return target_model_name_; }
    float preferred_fps() const { return preferred_fps_; }
    const std::vector<std::uint8_t> &raw_model_name_field() const { return raw_model_name_field_; }
    const PersistentVector<BoneTrackValue> &bone_tracks() const { return bone_tracks_; }
    const PersistentVector<MorphTrackValue> &morph_tracks() const { return morph_tracks_; }
    const PersistentVector<IkTrackValue> &ik_tracks() const { return ik_tracks_; }
    const PersistentVector<ControllerTrackValue> &controller_tracks() const { return controller_tracks_; }
    bool empty() const;

  private:
    Identity compute() const;

    std::string target_model_name_;
    float preferred_fps_ = 0.0f;
    std::vector<std::uint8_t> raw_model_name_field_;
    PersistentVector<BoneTrackValue> bone_tracks_;
    PersistentVector<MorphTrackValue> morph_tracks_;
    PersistentVector<IkTrackValue> ik_tracks_;
    PersistentVector<ControllerTrackValue> controller_tracks_;
    Identity identity_;
};

//   The scene camera's track: its keys and the file they came from. One scene has one track.
class CameraTrackValue {
  public:
    CameraTrackValue();
    CameraTrackValue(std::string source, PersistentVector<CameraKeyframe> keys);

    const Identity &identity() const { return identity_; }
    const std::string &source() const { return source_; }
    const PersistentVector<CameraKeyframe> &keys() const { return keys_; }

  private:
    Identity compute() const;

    std::string source_;
    PersistentVector<CameraKeyframe> keys_;
    Identity identity_;
};

//   One model's static half: where the instance stands in the world, and the morph weights it holds of its own.
class StaticValue {
  public:
    StaticValue();
    StaticValue(InstanceTransform transform, PersistentVector<MorphWeight> morph_weights);

    const Identity &identity() const { return identity_; }
    const InstanceTransform &transform() const { return transform_; }
    const PersistentVector<MorphWeight> &morph_weights() const { return morph_weights_; }

  private:
    Identity compute() const;

    InstanceTransform transform_;
    PersistentVector<MorphWeight> morph_weights_;
    Identity identity_;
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

    bool present_ = false;
    std::string text_;
    std::string source_;
    std::string origin_;
    Identity identity_;
};

//   The part of the project file that talks about this model and nothing else: the reference it was loaded
//   through, the file its motion came from, and whatever this version does not read.
class ModelRecord {
  public:
    ModelRecord();
    ModelRecord(std::string reference, std::string motion_source, std::vector<ProjectUnknownMember> unknown);

    const Identity &identity() const { return identity_; }
    const std::string &reference() const { return reference_; }
    const std::string &motion_source() const { return motion_source_; }
    const std::vector<ProjectUnknownMember> &unknown() const { return unknown_; }

  private:
    Identity compute() const;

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
template <> struct VectorElementBytes<ModelValue> {
    static void write(CanonicalBytes &out, const ModelValue &value);
};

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
                 ProjectViewport viewport, ProjectSessionOptions session,
                 std::vector<ProjectUnknownMember> unknown, std::vector<ProjectUnknownMember> transform_unknown,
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
