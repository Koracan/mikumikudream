#pragma once

#include "core/key_types.h"
#include "core/merkle.h"
#include "core/persistent_key_map.h"
#include "core/model_asset.h"
#include "core/physics_profile.h"

#include <memory>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {

struct ProjectViewport {
    float camera_aspect = 1.6f;
    int frame = 0;
};

struct ProjectSessionOptions {
    std::string profile = "stable";
    int substeps = 2;
    bool physics = true;
};

//   The span of the timeline: where it starts and how fast it runs. Where its keys reach is derived from the keys
//   and the camera track, so it is not here.
class TimelineValue {
  public:
    TimelineValue();
    TimelineValue(FrameIndex start_frame, int fps);

    const Identity &identity() const { return identity_; }
    FrameIndex start_frame() const { return start_frame_; }
    int fps() const { return fps_; }

  private:
    Identity compute() const;

    Identity identity_;
    FrameIndex start_frame_ = 0;
    int fps_ = kTimelineFPS;
};

//   The gravity edit data starts from: MMD's units write -9.8 as -9.8 x 10 (one unit is about 8cm).
constexpr Vec3 kDefaultGravity{0.0f, -98.0f, 0.0f};

//   The rest of the edit data: the number pool's cursor, gravity, the object list, the viewport and the session
//   options. It is a value: every reader gets a handle to one written body, and a copy of the edit data copies the
//   handle, whatever the body holds.
class ProjectValue {
  public:
    ProjectValue();
    ProjectValue(TimelineValue timeline, int identity_cursor, Vec3 gravity, PrerollOverride preroll,
                 std::vector<SceneObject> objects, ProjectViewport viewport, ProjectSessionOptions session);

    const Identity &identity() const { return identity_; }
    const TimelineValue &timeline() const { return body_->timeline; }
    int identity_cursor() const { return body_->identity_cursor; }
    const Vec3 &gravity() const { return body_->gravity; }
    const PrerollOverride &preroll() const { return body_->preroll; }
    const std::vector<SceneObject> &objects() const { return body_->objects; }
    const ProjectViewport &viewport() const { return body_->viewport; }
    const ProjectSessionOptions &session() const { return body_->session; }

  private:
    struct Body {
        TimelineValue timeline;
        int identity_cursor = 0;
        Vec3 gravity = kDefaultGravity;
        PrerollOverride preroll;
        std::vector<SceneObject> objects;
        ProjectViewport viewport;
        ProjectSessionOptions session;
    };

    Identity compute() const;

    Identity identity_;
    std::shared_ptr<const Body> body_;
};

//   The same edit data with one of the cells a session writes on its own changed (the resolved gravity, the pre-roll
//   the edit data declares, and the span of the timeline a call names): a value is replaced, never edited in place.
ProjectValue project_with_gravity(const ProjectValue &value, Vec3 gravity);
ProjectValue project_with_preroll(const ProjectValue &value, PrerollOverride preroll);
ProjectValue project_with_timeline(const ProjectValue &value, TimelineValue timeline);
//   The run's own options land in the edit data's own two segments: the viewport (the aspect a call brings in) and
//   the session options (the profile the call named, the substeps it resolved and whether the stepper runs).
ProjectValue project_with_run_options(const ProjectValue &value, float camera_aspect, const std::string &profile,
                                      int substeps, bool physics);

}
