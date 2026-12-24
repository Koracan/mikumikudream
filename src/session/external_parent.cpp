module;

#include "core/project_value.h"
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>
#include "core/pose_set.h"
#include "io/pmx_reader.h"
#include <memory>
#include "core/evaluation_model_sources.h"
#include "core/physics_model_sources.h"
#include <type_traits>
#include "io/data_sink.h"
#include <string_view>
#include <chrono>
#include "core/display_options.h"
#include "core/gesture_override.h"
#include "core/editor_camera.h"
#include <optional>
#include <unordered_map>
#include <tuple>
#include <utility>

module mmdm.session;

import mmdm.cpu_render;
import mmdm.edit;
import mmdm.gizmo;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.persistent;
import mmdm.types;

namespace mmdm {

NodeLocalWriter node_local_writer(const ModelAsset &asset, const PlannedControllers &planned, const std::string &name) {
    const ControllerPlace place = locate_controller(asset.skeleton, planned, name);
    if (place.kind == ControllerKind::Controller)
        return NodeLocalWriter::ItsControllerTrack;
    if (place.kind != ControllerKind::Bone)
        return NodeLocalWriter::Missing;
    //   A record holds from its frame to the next one, so a chain that writes this bone at any frame is enough: every
    //   switch of the model is handed over as on, and the walk answers whether any chain of it owns this bone's rotation.
    SampledIk every_switch_on;
    every_switch_on.resize(asset);
    if (ik_bone_driving(asset.skeleton, every_switch_on, place.bone) >= 0)
        return NodeLocalWriter::AnIkChain;
    if (bone_is_driven_by_physics(asset, place.bone))
        return NodeLocalWriter::ThePhysicsWriteBack;
    return NodeLocalWriter::TheNodeItself;
}

}
