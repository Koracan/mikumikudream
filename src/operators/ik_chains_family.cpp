module;
#include "core/project_value.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"
#include "operators/bind.inc"

#include "core/gesture_override.h"
#include <cstddef>
#include <optional>
#include <string>
#include <utility>
#include <vector>
#include <algorithm>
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

namespace {

constexpr const char *kTheChainComesFromTheModel = "derived";
constexpr const char *kTheChainIsGenerated = "generated";

//   The frames this track carries a key on, ascending: a file that repeated a frame is one frame here.
template <class Track> void write_key_frames(OperatorData data, const Track *track) {
    data.begin_array();
    if (data.declaring())
        data.integer(0);
    else if (track) {
        std::optional<FrameIndex> last;
        track->keyframes.for_each([&](const auto &key) {
            if (last != key.frame)
                data.integer(key.frame);
            last = key.frame;
        });
    }
    data.end_array();
}

void write_a_point(OperatorData data, const Vec3 &point) {
    data.begin_array().number(point.x).number(point.y).number(point.z).end_array();
}

void write_one_chain(OperatorData data, const IkChain &chain, const MotionValue &motion, FrameIndex frame,
                     const std::optional<Vec3> &goal_world, const std::optional<Vec3> &pole_world,
                     const IkApplyEntry *solved) {
    const bool driven = ik_chain_driven_at(chain, motion, frame);

    data.begin_object();
    data.key("name").text(chain.name);
    data.key("constraint").text(chain.constraint);
    data.key("kind").text(chain.from_the_model ? kTheChainComesFromTheModel : kTheChainIsGenerated);
    data.key("end_bone").text(chain.end_bone);
    data.key("goal").text(chain.goal);
    data.key("goal_home").text(ik_goal_kind_name(chain.goal_home));
    data.key("pole").nullable(!chain.pole.empty()).text(chain.pole);
    data.key("switch_bone").text(chain.switch_bone);
    data.key("capture_bone").nullable(!chain.capture_bone.empty()).text(chain.capture_bone);
    write_a_point(data.key("goal_rest").nullable(chain.goal_home == IkGoalKind::kController), chain.goal_rest);
    write_a_point(data.key("pole_rest").nullable(!chain.pole.empty()), chain.pole_rest);
    write_a_point(data.key("goal_world").nullable(goal_world.has_value()), goal_world.value_or(Vec3{}));
    write_a_point(data.key("pole_world").nullable(pole_world.has_value()), pole_world.value_or(Vec3{}));
    data.key("bones").begin_array();
    for (const std::string &bone : data.each(chain.bones))
        data.text(bone);
    data.end_array();
    data.key("twists").begin_array();
    for (const std::string &bone : data.each(chain.twists))
        data.text(bone);
    data.end_array();
    data.key("driven").truth(driven);
    const bool applied = solved != nullptr && solved->applied;
    data.key("outcome").nullable(applied).text(applied ? std::string_view(solved->outcome) : std::string_view{});
    data.key("residual").nullable(applied).number(applied ? solved->residual : 0.0f);
    const bool has_problem = solved != nullptr && !solved->problem.empty();
    data.key("problem")
        .nullable(has_problem)
        .text(has_problem ? std::string_view(solved->problem) : std::string_view{});
    data.key("goal_keys");
    if (chain.goal_home == IkGoalKind::kBone)
        write_key_frames(data, bone_track_named(motion, chain.goal));
    else
        write_key_frames(data, controller_track_named(motion, chain.goal));
    write_key_frames(data.key("switch_keys"), ik_track_named(motion, chain.switch_bone));
    data.end_object();
}

void declare_ik_chains_data(io::DataSink &sink) {
    sink.begin_array();
    write_one_chain(OperatorData(sink), {}, MotionValue{}, 0, {}, {}, nullptr);
    sink.end_array();
}

Verdict chains_of_one_model(const op::ik_chains &args, OperatorData data, const EditData &edit,
                            const session::View &view, const session::EditStack &) {
    Verdict answer;
    const OperatorId op = args.operator_id;
    std::size_t model = 0;
    std::string refusal;
    if (!model_a_call_names(edit, view, static_cast<bool>(args.model), args.model.value_or({}), &model, &refusal)) {
        answer.refuse(TextBuilder()
                          .literal(name_of(op))
                          .literal(": refusing: ")
                          .literal(refusal)
                          .literal("; nothing was"
                                   " done"));
        return answer;
    }
    bind_assets(edit);
    const ModelAsset *asset = asset_of(edit, model);
    const Model *held = edit.model_at(model);
    if (asset == nullptr || held == nullptr) {
        answer.refuse(TextBuilder()
                          .literal(name_of(op))
                          .literal(": refusing: the model this call names names no file this session parsed, so there"
                                   " is no skeleton to read a chain from; nothing was written"));
        return answer;
    }
    const ChainPlanLookup planned = chains_planned_for(*asset);
    if (planned.plan == nullptr) {
        answer.refuse(TextBuilder()
                          .literal(name_of(op))
                          .literal(": refusing: this model's own PMX IK cannot be read as a chain: ")
                          .literal(planned.problem)
                          .literal("; nothing was written"));
        return answer;
    }
    IkChainList list;
    const auto frame = frame_this_session_stands_on(edit, view);
    ik_chains_of(*planned.plan, list);
    //   这一帧的两个点与驱动格是同一帧：按编辑数据的求值读一次，每个住处按它自己的空间搬到世界。手势候选不在答案里，
    //   它是屏幕上的那一份，不是编辑数据的那一份。
    const session::View candidate_view = session::write_candidate(view, GestureOverride{});
    const std::vector<ModelEvaluation> &poses = derived_store().pose_at(edit, candidate_view, frame);
    PlannedControllers controllers;
    if (model < poses.size())
        planned_controllers(*planned.plan, controllers);
    const auto *machine = derived_store().rig_machine();
    const HangingWorld hanging{&poses, machine ? &machine->bindings() : nullptr, model};
    const auto position = [&](const std::string &name) -> std::optional<Vec3> {
        Vec3 point;
        if (model < poses.size() && !name.empty() &&
            controller_world_position(held->model_identity(), *asset, held->motion(), controllers, poses[model], frame,
                                      GestureOverride{}, name, &point, nullptr, machine ? &hanging : nullptr))
            return point;
        return std::nullopt;
    };
    const auto &half = derived_store().ik_half();
    data.begin_array();
    for (const auto &chain : list.chains) {
        const IkApplyEntry *solved = nullptr;
        for (const auto &entry : half.entries) {
            if (entry.model == model && entry.constraint == chain.constraint) {
                solved = &entry;
                break;
            }
        }
        write_one_chain(data, chain, held->motion(), frame, position(chain.goal), position(chain.pole), solved);
    }
    data.end_array();
    return answer;
}

}

MMDM_BIND(ik_chains, chains_of_one_model, nullptr, declare_ik_chains_data,
          "the IK chains the named model carries, as a list: per chain its name, constraint, whether it comes from "
          "the model's own PMX IK or was generated for one arm, the bone it moves, the goal and where that value "
          "lives, its pole controller, the space the controllers are captured in with both captured positions, "
          "the bones it drives and the twists beside them, the bone whose motion IK switch says whether this "
          "frame drives it, this frame's solve outcome, residual and problem, the frames carrying the goal's and "
          "switch's keys, and where the goal and pole stand in the world now")

}
}
