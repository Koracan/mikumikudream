#pragma once

#include "core/key_types.h"
#include "core/model_asset.h"
#include "core/project_value.h"

#include <string>
#include <vector>

namespace mmdm {
namespace format {

//   One model of the document: the identity every reading names it by, the file it comes from, and the motion that
//   came with it. Where the model stands is a key of that motion, on its root bone.
struct ProjectModel {
    int identity = 0;
    std::string reference;
    Motion motion;
};

//   The span of the timeline: the frame it starts on and the frame rate its numbers are read at.
struct ProjectTimeline {
    int fps = kTimelineFPS;
    FrameIndex start = 0;
};

//   The gravity a document starts from, in MMD's units (one unit is about 8cm).
struct ProjectPhysics {
    Vec3 gravity = kDefaultGravity;
};

struct ProjectScene {
    std::vector<ProjectModel> models;
    std::vector<SceneObject> objects;
    std::vector<CameraKeyframe> camera_keys;
    ProjectTimeline timeline;
    ProjectPhysics physics;
};

//   A project file's document: the scene, the viewport a call opens it with, and the session options a run takes.
struct ProjectDocument {
    ProjectScene scene;
    ProjectViewport viewport;
    ProjectSessionOptions session;
};

}
}
