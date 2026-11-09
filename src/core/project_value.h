#pragma once

#include "core/key_types.h"
#include "core/merkle.h"
#include "core/persistent_key_map.h"
#include "core/model_asset.h"

#include <string>
#include <vector>

namespace mmdm {

struct ProjectUnknownMember {
    std::string text;
};

struct ProjectViewport {
    float camera_aspect = 1.6f;
    int frame = 0;
    std::vector<ProjectUnknownMember> unknown;
};

struct ProjectSessionOptions {
    std::string profile = "stable";
    int substeps = 2;
    bool frame_cache = true;
    std::vector<ProjectUnknownMember> unknown;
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

    Identity identity_;
    FrameIndex start_frame_ = 0;
    int fps_ = kTimelineFPS;
    bool end_pinned_ = false;
    FrameIndex pinned_end_ = 0;
};

//   The gravity a document starts from: MMD's units write -9.8 as -9.8 x 10 (one unit is about 8cm).
constexpr Vec3 kDefaultGravity{0.0f, -98.0f, 0.0f};

//   The rest of the document: the number pool's cursor, gravity, the object list, and the segments of the project
//   file this version reads only to write them back.
class ProjectValue {
  public:
    ProjectValue();
    ProjectValue(TimelineValue timeline, int identity_cursor, Vec3 gravity, std::vector<SceneObject> objects,
                 ProjectViewport viewport, ProjectSessionOptions session, std::vector<ProjectUnknownMember> unknown,
                 std::vector<ProjectUnknownMember> transform_unknown,
                 std::vector<ProjectUnknownMember> timeline_unknown, std::vector<ProjectUnknownMember> scene_unknown,
                 std::string format, int end_record, int end_live);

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
    //   The file this session was opened from said it was written in this format, and its two end-of-timeline
    //   records: the numbers a save writes back are the ones that were read, not a recomputation of them.
    const std::string &format() const { return format_; }
    int end_record() const { return end_record_; }
    int end_live() const { return end_live_; }

  private:
    Identity compute() const;

    Identity identity_;
    TimelineValue timeline_;
    int identity_cursor_ = 0;
    Vec3 gravity_ = kDefaultGravity;
    std::vector<SceneObject> objects_;
    ProjectViewport viewport_;
    ProjectSessionOptions session_;
    std::vector<ProjectUnknownMember> unknown_;
    std::vector<ProjectUnknownMember> transform_unknown_;
    std::vector<ProjectUnknownMember> timeline_unknown_;
    std::vector<ProjectUnknownMember> scene_unknown_;
    std::string format_;
    int end_record_ = 0;
    int end_live_ = 0;
};

//   The same document with one of the two cells a session writes on its own changed (the resolved gravity and the
//   span of the timeline the load measured): a value is replaced, never edited in place.
ProjectValue the_project_with_gravity(const ProjectValue &value, Vec3 gravity);
ProjectValue the_project_with_the_timeline(const ProjectValue &value, TimelineValue timeline);
//   The run's own options land in the document's own two segments: the viewport (the aspect a call brings in) and
//   the session options (the profile the call named, the substeps it resolved and the frame cache switch). None of
//   them is part of the document's identity, so a write that only moves these cells is still the same document.
ProjectValue the_project_with_the_run_options(const ProjectValue &value, float camera_aspect,
                                              const std::string &profile, int substeps, bool frame_cache);

}
