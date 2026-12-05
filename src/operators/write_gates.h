#pragma once

#include "session/edit_data.h"
#include "session/edit_data_write.h"
#include "operators/answer.h"

#include <cstddef>
#include <string>

namespace mmdm {
namespace operators {

//   What one write gate of the edit data hands back: the value after the write and the reason it could not land. A gate
//   is called here and nowhere else in this layer, so no write of the edit data can land without handing back its value.
struct WrittenEdit {
    EditData value;
    std::string problem;

    bool landed() const { return problem.empty(); }
};

WrittenEdit a_bone_key_written(const EditData &old, const BoneKeyWrite &write);
WrittenEdit a_morph_key_written(const EditData &old, const MorphKeyWrite &write);
WrittenEdit a_controller_key_written(const EditData &old, const ControllerKeyWrite &write);
WrittenEdit keys_of_a_track_removed(const EditData &old, const TrackKeysDelete &write);
WrittenEdit a_controller_track_dropped(const EditData &old, const ControllerTrackDrop &write);
WrittenEdit an_ik_switch_written(const EditData &old, const IkSwitchWrite &write);
WrittenEdit an_external_parent_written(const EditData &old, const ExternalParentWrite &write);
WrittenEdit a_motion_written(const EditData &old, const MotionWrite &write);
WrittenEdit a_motion_merged(const EditData &old, const MotionMergeWrite &write);
WrittenEdit a_camera_key_written(const EditData &old, const CameraKeyWrite &write);
WrittenEdit a_camera_track_merged(const EditData &old, const CameraTrackWrite &write);
WrittenEdit a_project_written(const EditData &old, const ProjectValue &project);
WrittenEdit a_model_added(const EditData &old, const ModelAddWrite &write);
WrittenEdit a_model_removed(const EditData &old, std::size_t at);
WrittenEdit a_model_moved(const EditData &old, std::size_t from, std::size_t to);

}
}
