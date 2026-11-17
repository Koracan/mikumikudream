#pragma once

#include "core/key_types.h"
#include "core/merkle.h"
#include "core/persistent_key_map.h"
#include "core/model_asset.h"

#include <memory>
#include <string>
#include <utility>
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
    bool physics = true;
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
//   file this version reads only to write them back. It is a value: every reader gets a handle to one written body,
//   and a copy of the document copies the handle, whatever the body holds.
class ProjectValue {
  public:
    ProjectValue();
    ProjectValue(TimelineValue timeline, int identity_cursor, Vec3 gravity, std::vector<SceneObject> objects,
                 ProjectViewport viewport, ProjectSessionOptions session, std::vector<ProjectUnknownMember> unknown,
                 std::vector<ProjectUnknownMember> transform_unknown,
                 std::vector<ProjectUnknownMember> timeline_unknown, std::vector<ProjectUnknownMember> scene_unknown,
                 std::string format, int end_record, int end_live);

    const Identity &identity() const { return identity_; }
    const TimelineValue &timeline() const { return body_->timeline; }
    int identity_cursor() const { return body_->identity_cursor; }
    const Vec3 &gravity() const { return body_->gravity; }
    const std::vector<SceneObject> &objects() const { return body_->objects; }
    const ProjectViewport &viewport() const { return body_->viewport; }
    const ProjectSessionOptions &session() const { return body_->session; }
    const std::vector<ProjectUnknownMember> &unknown() const { return body_->unknown; }
    const std::vector<ProjectUnknownMember> &transform_unknown() const { return body_->transform_unknown; }
    const std::vector<ProjectUnknownMember> &timeline_unknown() const { return body_->timeline_unknown; }
    const std::vector<ProjectUnknownMember> &scene_unknown() const { return body_->scene_unknown; }
    //   The file this session was opened from said it was written in this format, and its two end-of-timeline
    //   records: the numbers a save writes back are the ones that were read, not a recomputation of them.
    const std::string &format() const { return body_->format; }
    int end_record() const { return body_->end_record; }
    int end_live() const { return body_->end_live; }

  private:
    struct Body {
        TimelineValue timeline;
        int identity_cursor = 0;
        Vec3 gravity = kDefaultGravity;
        std::vector<SceneObject> objects;
        ProjectViewport viewport;
        ProjectSessionOptions session;
        std::vector<ProjectUnknownMember> unknown;
        std::vector<ProjectUnknownMember> transform_unknown;
        std::vector<ProjectUnknownMember> timeline_unknown;
        std::vector<ProjectUnknownMember> scene_unknown;
        std::string format;
        int end_record = 0;
        int end_live = 0;
    };

    Identity compute() const;

    Identity identity_;
    std::shared_ptr<const Body> body_;
};

//   The same document with one of the two cells a session writes on its own changed (the resolved gravity and the
//   span of the timeline the load measured): a value is replaced, never edited in place.
ProjectValue the_project_with_gravity(const ProjectValue &value, Vec3 gravity);
ProjectValue the_project_with_the_timeline(const ProjectValue &value, TimelineValue timeline);
//   The run's own options land in the document's own two segments: the viewport (the aspect a call brings in) and
//   the session options (the profile the call named, the substeps it resolved and whether the stepper runs).
ProjectValue the_project_with_the_run_options(const ProjectValue &value, float camera_aspect,
                                              const std::string &profile, int substeps, bool physics);

}
