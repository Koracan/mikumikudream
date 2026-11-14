#pragma once

#include "session/edit_data.h"
#include "session/edit_data_write.h"
#include "operators/answer.h"

#include <cstddef>
#include <string>

namespace mmdm {
namespace operators {

//   What one write gate of the edit data hands back: the value after the write, the delta that says what it changed,
//   and the reason it could not land. A gate is called here and nowhere else in this layer, so no write of the edit data
//   can be made without the account of it travelling beside the value.
struct WrittenEdit {
    EditData value;
    EditDelta delta;
    std::string problem;

    bool landed() const { return problem.empty(); }
};

WrittenEdit a_bone_key_written(const EditData &old, const BoneKeyWrite &write);
WrittenEdit a_morph_key_written(const EditData &old, const MorphKeyWrite &write);
WrittenEdit a_controller_key_written(const EditData &old, const ControllerKeyWrite &write);
WrittenEdit a_controller_track_dropped(const EditData &old, const ControllerTrackDrop &write);
WrittenEdit an_ik_switch_written(const EditData &old, const IkSwitchWrite &write);
WrittenEdit a_motion_written(const EditData &old, const MotionWrite &write);
WrittenEdit a_graph_written(const EditData &old, const GraphWrite &write);
WrittenEdit a_camera_key_written(const EditData &old, const CameraKeyWrite &write);
WrittenEdit a_camera_track_written(const EditData &old, const CameraTrackWrite &write);
WrittenEdit a_project_written(const EditData &old, const ProjectValue &project);
WrittenEdit a_model_added(const EditData &old, const ModelAddWrite &write);
WrittenEdit a_model_removed(const EditData &old, std::size_t at);
WrittenEdit a_model_moved(const EditData &old, std::size_t from, std::size_t to);

//   The one road a gate's delta takes: the account the call carries grows by the delta that write left, and the value
//   the write left stays where the caller holds it.
void note_the_write(WriteAccount &account, WrittenEdit &written);

}
}
