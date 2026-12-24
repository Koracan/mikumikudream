module;
#include "core/project_value.h"
#include "core/gesture_override.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"
#include "operators/bind.inc"

#include <cstddef>
#include <string>
#include <string_view>
#include <utility>
#include <vector>
#include <algorithm>
#include <optional>
#include "io/data_sink_declaring.h"
#include "core/camera.h"
#include <array>
#include <cstdint>
#include "core/physics_profile.h"
#include "io/declared_shape.h"
#include <concepts>
#include <type_traits>
#include "core/viewport_site.h"
#include <atomic>
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>
#include <span>

module mmdm.operators;

import mmdm.crossings;
import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace operators {

namespace {

void write_ik_driving_data(OperatorData data, std::string_view model, std::string_view model_name, FrameIndex frame,
                           std::string_view name, const IkDrivingChain &chain) {
    data.key("model").text(model);
    data.key("model_name").text(model_name);
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("name").text(name);
    data.key("driven").truth(chain.driving);
    data.key("from_the_model").nullable(chain.driving).truth(chain.from_the_model);
    data.key("chain").nullable(!chain.chain.empty()).text(chain.chain);
    data.key("constraint").nullable(!chain.constraint.empty()).text(chain.constraint);
    data.key("goal").nullable(!chain.goal.empty()).text(chain.goal);
    data.key("switch_bone").nullable(!chain.switch_bone.empty()).text(chain.switch_bone);
}

void declare_ik_driving_data(io::DataSink &sink) {
    write_ik_driving_data(OperatorData(sink), std::string_view{}, std::string_view{}, 0, std::string_view{},
                          IkDrivingChain{});
}

//   One bone of one model on one frame, read through the one judgement the write gate reads too: the chains are the
//   plan the evaluator solves with, so the answer this call gives and the refusal a rotation key would get are the same
//   sentence about the same chain.
Verdict which_chain_drives_one_bone(const op::_ik_driving &args, OperatorData data, const EditData &edit,
                                    const session::View &view, const session::EditStack &) {
    const OperatorId op = args.operator_id;
    Verdict answer;
    std::size_t model = 0;
    std::string refusal;
    if (!model_a_call_names(edit, view, static_cast<bool>(args.model), args.model.value_or({}), &model, &refusal)) {
        answer.refuse(TextBuilder()
                          .literal(name_of(op))
                          .literal(": refusing: ")
                          .literal(refusal)
                          .literal("; nothing was"
                                   " read"));
        return answer;
    }
    bind_assets(edit);
    const std::string name{*args.name};
    const ModelAsset *asset = asset_of(edit, model);
    const Model *held = edit.model_at(model);
    if (asset == nullptr || held == nullptr) {
        answer.refuse(TextBuilder()
                          .literal(name_of(op))
                          .literal(": refusing: the model this call names names no file this session parsed, so there"
                                   " is no skeleton to read a chain from; nothing was read"));
        return answer;
    }
    if (const std::string outside = frame_refused(op, *args.frame); !outside.empty()) {
        answer.refuse(outside);
        return answer;
    }
    const BoneIndex bone = asset->skeleton.find(name);
    if (bone < 0) {
        TextBuilder why;
        why.literal(name_of(op))
            .literal(": refusing: '")
            .literal(name)
            .literal("' is not a bone of model '")
            .literal(asset->name)
            .literal("' (")
            .integer(static_cast<long long>(asset->skeleton.bones.size()))
            .literal(" bones: ");
        write_bone_name_list(why, asset->skeleton);
        answer.refuse(why.literal("); a chain produces the local rotation of a bone, and this name names no bone;"
                                  " nothing was read"));
        return answer;
    }
    const ChainPlanLookup planned = chains_planned_for(*asset);
    const FrameIndex frame = static_cast<FrameIndex>(*args.frame);
    const IkDrivingChain chain = ik_chain_driving_at(*asset, planned.plan, held->motion(), frame, bone);
    write_ik_driving_data(data, model_identity_cell(edit, model), asset->name, frame, name, chain);
    return answer;
}

}

MMDM_BIND(_ik_driving, which_chain_drives_one_bone, nullptr, declare_ik_driving_data,
          "the chain that produces one bone's local rotation on one frame, if one is switched on there and "
          "carries a goal value: whether a chain drives that bone (driven), which source it comes from, the chain "
          "name and constraint, the goal it pulls to, and the bone whose IK track carries its switch. A bone no "
          "chain drives answers driven=false and empty names")

}
}
