#pragma once

#include "core/key_types.h"
#include "core/merkle.h"
#include "core/persistent_key_map.h"
#include "core/scene.h"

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

}
