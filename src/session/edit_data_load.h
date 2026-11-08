#pragma once

#include "core/edit_data.h"
#include "core/physics_profile.h"
#include "session/project_file.h"

#include <string>
#include <vector>

namespace mmdm {
namespace session {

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
