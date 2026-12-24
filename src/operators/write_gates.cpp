module;
#include "core/display_options.h"

#include "io/data_sink.h"
#include <concepts>
#include <optional>
#include <span>
#include <string>
#include <string_view>
#include <tuple>
#include <utility>
#include <vector>
#include <cstdint>
#include <cstddef>
#include "core/gesture_override.h"
#include "core/camera.h"
#include "core/editor_camera.h"
#include <iterator>
#include "core/evaluation_model_sources.h"
#include "core/physics_profile.h"
#include "core/pose_set.h"
#include "core/project_value.h"

module mmdm.operator_base;

import mmdm.cpu_render;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.persistent;
import mmdm.session;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace operators {

WrittenEdit a_bone_key_written(const EditData &old, const BoneKeyWrite &write) {
    WrittenEdit written;
    written.value = write_a_bone_key(old, write, nullptr, &written.problem);
    return written;
}

WrittenEdit a_morph_key_written(const EditData &old, const MorphKeyWrite &write) {
    WrittenEdit written;
    written.value = write_a_morph_key(old, write, nullptr, &written.problem);
    return written;
}

WrittenEdit a_controller_key_written(const EditData &old, const ControllerKeyWrite &write) {
    WrittenEdit written;
    written.value = write_a_controller_key(old, write, nullptr, &written.problem);
    return written;
}

WrittenEdit keys_of_a_track_removed(const EditData &old, const TrackKeysDelete &write) {
    WrittenEdit written;
    written.value = delete_keys_of_a_track(old, write, &written.problem);
    return written;
}

WrittenEdit a_controller_track_dropped(const EditData &old, const ControllerTrackDrop &write) {
    WrittenEdit written;
    written.value = drop_controller_track_named(old, write, &written.problem);
    return written;
}

WrittenEdit an_ik_switch_written(const EditData &old, const IkSwitchWrite &write) {
    WrittenEdit written;
    written.value = write_an_ik_switch(old, write, nullptr, &written.problem);
    return written;
}

WrittenEdit an_external_parent_written(const EditData &old, const ExternalParentWrite &write) {
    WrittenEdit written;
    written.value = write_an_external_parent(old, write, &written.problem);
    return written;
}

WrittenEdit a_motion_written(const EditData &old, const MotionWrite &write) {
    WrittenEdit written;
    written.value = write_motion(old, write, &written.problem);
    return written;
}

WrittenEdit a_motion_merged(const EditData &old, const MotionMergeWrite &write) {
    WrittenEdit written;
    written.value = merge_motion(old, write, &written.problem);
    return written;
}

WrittenEdit a_camera_key_written(const EditData &old, const CameraKeyWrite &write) {
    WrittenEdit written;
    written.value = write_a_camera_key(old, write, nullptr, &written.problem);
    return written;
}

WrittenEdit a_camera_track_merged(const EditData &old, const CameraTrackWrite &write) {
    WrittenEdit written;
    written.value = merge_camera_track(old, write, &written.problem);
    return written;
}

WrittenEdit a_project_written(const EditData &old, const ProjectValue &project) {
    WrittenEdit written;
    written.value = write_project(old, project);
    return written;
}

WrittenEdit a_model_added(const EditData &old, const ModelAddWrite &write) {
    WrittenEdit written;
    written.value = add_a_model(old, write, &written.problem);
    return written;
}

WrittenEdit a_model_removed(const EditData &old, std::size_t at) {
    WrittenEdit written;
    written.value = remove_a_model(old, at, &written.problem);
    return written;
}

WrittenEdit a_model_moved(const EditData &old, std::size_t from, std::size_t to) {
    WrittenEdit written;
    written.value = move_a_model(old, from, to, &written.problem);
    return written;
}

}
}
