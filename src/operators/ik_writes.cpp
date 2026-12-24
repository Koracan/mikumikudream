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
#include <utility>
#include <vector>
#include <algorithm>
#include <optional>
#include "io/data_sink_declaring.h"
#include "core/camera.h"
#include <array>
#include <cstdint>
#include <string_view>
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

//   One chain on one frame: a call that names driven writes this frame's switch record, and one that asks for the state
//   the frame already reads writes nothing; a call that names nothing takes the record out, so the chain reads on from
//   that frame the way a track with no record does. The record is the motion's own IK track for the bone the chain
//   reports as its switch bone.
VerdictWith<EditData> ik_key_written(const op::ik_set_key &params, const EditData &edit, const session::View &view,
                                     const session::EditStack &) {
    const OperatorId op = params.operator_id;
    std::size_t model = 0;
    std::string why;
    const bool named_model = static_cast<bool>(params.model);
    const std::string_view model_text = named_model ? *params.model : std::string_view{};
    if (!model_a_call_names(edit, view, named_model, model_text, &model, &why))
        return a_refusal(edit, TextBuilder()
                                   .literal(name_of(op))
                                   .literal(": refusing: ")
                                   .literal(why)
                                   .literal("; nothing was written")
                                   .take());
    const long long frame_number = *params.frame;
    if (const std::string outside = frame_refused(op, frame_number); !outside.empty())
        return a_refusal(edit, outside);
    const std::string token{*params.chain};
    if (token.empty())
        return a_refusal(edit, TextBuilder()
                                   .literal(name_of(op))
                                   .literal(": refusing: no chain was named: chain wants the name a reading lists,"
                                            " or that chain's constraint when two chains share one name; nothing was"
                                            " written")
                                   .take());
    bind_assets(edit);
    const ModelAsset *asset = asset_of(edit, model);
    const Model *held = edit.model_at(model);
    if (asset == nullptr || held == nullptr)
        return a_refusal(edit, TextBuilder()
                                   .literal(name_of(op))
                                   .literal(": refusing: the model this call names names no file this session parsed,"
                                            " so there is no chain to write; nothing was written")
                                   .take());
    const ChainPlanLookup planned = chains_planned_for(*asset);
    if (planned.plan == nullptr)
        return a_refusal(edit, TextBuilder()
                                   .literal(name_of(op))
                                   .literal(": refusing: this model's own PMX IK cannot be read as a chain: ")
                                   .literal(planned.problem)
                                   .literal("; nothing was written")
                                   .take());
    IkChainList chains;
    ik_chains_of(*planned.plan, chains);
    std::size_t which = 0;
    std::string error;
    if (!ik_resolve_chain(chains, token, which, error))
        return a_refusal(edit, TextBuilder()
                                   .literal(name_of(op))
                                   .literal(": refusing: ")
                                   .literal(error)
                                   .literal("; nothing was written")
                                   .take());
    const IkChain &chain = chains.chains[which];
    const FrameIndex frame = static_cast<FrameIndex>(frame_number);
    const bool names_driven = static_cast<bool>(params.driven);
    const bool now = read_ik_switch(*asset, held->motion(), chain.switch_bone, frame).enabled;

    EditData next = edit;
    bool changed = false;
    if (!names_driven) {
        IkSwitchWrite write;
        write.model = model;
        write.bone = chain.switch_bone;
        write.frame = frame;
        write.has_key = false;
        WrittenEdit written = an_ik_switch_written(next, write);
        if (!written.landed())
            return a_refusal(edit, TextBuilder()
                                       .literal(name_of(op))
                                       .literal(": refusing: this frame's switch record on '")
                                       .literal(chain.switch_bone)
                                       .literal("' could not be cleared: ")
                                       .literal(written.problem)
                                       .literal("; nothing was written")
                                       .take());
        next = std::move(written.value);
        changed = true;
    } else if (*params.driven != now) {
        IkSwitchWrite write;
        write.model = model;
        write.bone = chain.switch_bone;
        write.frame = frame;
        write.has_key = true;
        write.key.frame = frame;
        write.key.enabled = *params.driven;
        WrittenEdit written = an_ik_switch_written(next, write);
        if (!written.landed())
            return a_refusal(edit, TextBuilder()
                                       .literal(name_of(op))
                                       .literal(": refusing: the switch of '")
                                       .literal(chain.switch_bone)
                                       .literal("' at frame ")
                                       .integer(frame)
                                       .literal(" could not be written: ")
                                       .literal(written.problem)
                                       .literal("; nothing was written")
                                       .take());
        next = std::move(written.value);
        changed = true;
    }
    if (!changed)
        return an_answer_that_moved_nothing(edit);
    return an_answer(std::move(next));
}

MMDM_BIND(ik_set_key, ik_key_written, nullptr, declare_nothing,
          "write this frame's switch of one IK chain. The switch is the motion's IK track for the chain's switch "
          "bone; a record holds until the next one, and a frame with no record is driven. Asking for the state "
          "the frame already has writes nothing. A chain's goal and pole are not written by this call")
}
}
