#include "operators/ik_chains_family.h"

#include "core/edit_values.h"
#include "core/gesture_override.h"
#include "core/model_asset.h"
#include "eval/ik_apply.h"
#include "eval/ik_chains.h"
#include "eval/internal_ik.h"
#include "eval/motion_sampler.h"
#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/values.h"
#include "session/view_write.h"

#include <cstddef>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

constexpr const char *kTheChainComesFromTheModel = "derived";
constexpr const char *kTheChainIsGenerated = "generated";

//   The frames this track carries a key on, ascending: a file that repeated a frame is one frame here.
template <class Key> void note_key_frames(const PersistentKeyMap<Key> &keys, std::vector<FrameIndex> &out) {
    out.clear();
    keys.for_each([&out](const Key &key) {
        if (out.empty() || out.back() != key.frame)
            out.push_back(key.frame);
    });
}

void write_a_point(OperatorData data, const Vec3 &point) {
    data.begin_array().number(point.x).number(point.y).number(point.z).end_array();
}

//   One chain: the facts the plan spells, and the answers this frame gives - the frames that carry the goal's keys, the
//   switch's keys, whether this frame drives the chain, and where the goal and the pole stand now (a chain with no pole
//   answers the zero point, which its empty pole name says is no point at all). The switch is the motion's own IK track
//   for the bone the plan names, and a track that carries nothing at all says on, which is what a motion that never wrote
//   that switch means. A chain driven here is one whose value stands on this frame and whose switch is on: a bone's value
//   stands on every frame, a controller's only while its own track carries a key, its ends extrapolated the way a PMX IK
//   bone's position is.
void write_one_chain(OperatorData data, const IkChain &chain, const MotionValue &motion, FrameIndex frame,
                     const Vec3 &goal_world, const Vec3 &pole_world, const IkApplyEntry *solved) {
    std::vector<FrameIndex> goal_keys;
    if (chain.goal_home == IkGoalKind::kBone) {
        if (const BoneTrackValue *track = bone_track_named(motion, chain.goal))
            note_key_frames(track->keyframes, goal_keys);
    } else if (const ControllerTrackValue *track = controller_track_named(motion, chain.goal)) {
        note_key_frames(track->keyframes, goal_keys);
    }
    const IkTrackValue *switches = ik_track_named(motion, chain.switch_bone);
    std::vector<FrameIndex> switch_keys;
    if (switches != nullptr)
        note_key_frames(switches->keyframes, switch_keys);
    const bool switch_says_on = switches == nullptr || ik_switch_at(*switches, frame);
    const bool has_a_value = chain.goal_home == IkGoalKind::kBone || (solved != nullptr && solved->has_value);
    const bool driven = switch_says_on && has_a_value;
    const bool was_solved = solved != nullptr ? solved->applied : driven;

    data.begin_object();
    data.key("name").text(chain.name);
    data.key("constraint").text(chain.constraint);
    data.key("kind").text(chain.from_the_model ? kTheChainComesFromTheModel : kTheChainIsGenerated);
    data.key("end_bone").text(chain.end_bone);
    data.key("goal").text(chain.goal);
    data.key("goal_home").text(ik_goal_kind_name(chain.goal_home));
    data.key("pole").text(chain.pole);
    data.key("switch_bone").text(chain.switch_bone);
    data.key("capture_bone").text(chain.capture_bone);
    data.key("goal_rest");
    write_a_point(data, chain.goal_rest);
    data.key("pole_rest");
    write_a_point(data, chain.pole_rest);
    data.key("goal_world");
    write_a_point(data, goal_world);
    data.key("pole_world");
    write_a_point(data, pole_world);
    data.key("bones").begin_array();
    for (const std::string &bone : chain.bones)
        data.text(bone);
    data.end_array();
    data.key("twists").begin_array();
    for (const std::string &bone : chain.twists)
        data.text(bone);
    data.end_array();
    data.key("driven").truth(driven);
    data.key("solved").truth(was_solved);
    data.key("outcome").text(solved != nullptr ? solved->outcome : std::string());
    data.key("residual").number(solved != nullptr ? solved->residual : 0.0f);
    data.key("requested_distance").number(solved != nullptr ? solved->requested_distance : 0.0f);
    data.key("requested_goal");
    write_a_point(data, solved != nullptr ? solved->requested_goal : Vec3{});
    data.key("problem").text(solved != nullptr ? solved->problem : std::string());
    data.key("goal_keys").begin_array();
    for (const FrameIndex key : goal_keys)
        data.integer(static_cast<long long>(key));
    data.end_array();
    data.key("switch_keys").begin_array();
    for (const FrameIndex key : switch_keys)
        data.integer(static_cast<long long>(key));
    data.end_array();
    data.end_object();
}

//   What this reading answers: the model, the frame the driven flags are about, whether the store's cell answered this
//   call (and how many times it planned those chains), the two counts, the sides the arm plan could not recognize, and
//   one row per chain.
struct IkChainsReading {
    std::string model;
    std::string model_name;
    FrameIndex frame = 0;
    bool hit = false;
    long long builds = 0;
    IkChainList list;
    //   一条链一格：这一帧目标与极向量各自站在世界的哪一点。
    std::vector<Vec3> goal_world;
    std::vector<Vec3> pole_world;
    //   一条链一格：控制器半这一帧给它的结算在读数里的第几条（-1 = 这一半没解这条链）。
    std::vector<long long> solve_of_chain;
};

void write_ik_chains_data(OperatorData data, const IkChainsReading &reading, const MotionValue &motion,
                          const IkApplyReadings &half) {
    std::size_t derived = 0;
    for (const IkChain &chain : reading.list.chains)
        derived += chain.from_the_model ? 1 : 0;
    data.key("model").text(reading.model);
    data.key("model_name").text(reading.model_name);
    data.key("frame").integer(static_cast<long long>(reading.frame));
    data.key("hit").truth(reading.hit);
    data.key("builds").integer(reading.builds);
    data.key("derived").integer(static_cast<long long>(derived));
    data.key("generated").integer(static_cast<long long>(reading.list.chains.size() - derived));
    data.key("refused").begin_array();
    for (const std::string &line : reading.list.refused)
        data.text(line);
    data.end_array();
    data.key("chains").begin_array();
    for (std::size_t i = 0; i < reading.list.chains.size(); i++) {
        const Vec3 goal = i < reading.goal_world.size() ? reading.goal_world[i] : Vec3{};
        const Vec3 pole = i < reading.pole_world.size() ? reading.pole_world[i] : Vec3{};
        const long long at = i < reading.solve_of_chain.size() ? reading.solve_of_chain[i] : -1;
        const IkApplyEntry *solved = at >= 0 && static_cast<std::size_t>(at) < half.entries.size()
                                         ? &half.entries[static_cast<std::size_t>(at)]
                                         : nullptr;
        write_one_chain(data, reading.list.chains[i], motion, reading.frame, goal, pole, solved);
    }
    data.end_array();
}

Answer chains_of_one_model(const Params &params, OperatorData data, const EditData &edit, const session::View &view,
                           const session::EditStack &) {
    Answer answer;
    const std::string op = "ik_chains";
    std::size_t model = 0;
    std::string refusal;
    if (!model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model, &refusal)) {
        answer.refuse(TextBuilder()
                          .literal(op)
                          .literal(": refusing: ")
                          .literal(refusal)
                          .literal("; nothing was"
                                   " done"));
        return answer;
    }
    bind_assets(edit);
    const ModelAsset *asset = asset_of(edit, model);
    const ModelValue *held = edit.model_at(model);
    if (asset == nullptr || held == nullptr) {
        answer.refuse(TextBuilder().literal(op).literal(
            ": refusing: the model this call names names no file this session parsed, so there"
            " is no skeleton to read a chain from; nothing was written"));
        return answer;
    }
    const ChainPlanLookup planned = chains_planned_for(*asset);
    if (planned.plan == nullptr) {
        answer.refuse(TextBuilder()
                          .literal(op)
                          .literal(": refusing: this model's own PMX IK cannot be read as a chain: ")
                          .literal(planned.problem)
                          .literal("; nothing was written"));
        return answer;
    }
    IkChainsReading reading;
    reading.model = model_identity_cell(edit, model);
    reading.model_name = asset->name;
    reading.frame = frame_this_session_stands_on(edit, view);
    reading.hit = planned.hit;
    reading.builds = planned.builds;
    ik_chains_of(*planned.plan, reading.list);
    //   这一帧的两个点与驱动格是同一帧：按文档的求值读一次，每个住处按它自己的空间搬到世界。手势候选不在答案里，
    //   它是屏幕上的那一份，不是文档的那一份。
    const session::View document_view = session::write_candidate(view, GestureOverride{});
    const std::vector<ModelEvaluation> &poses = derived_store().pose_at(edit, document_view, reading.frame);
    if (model < poses.size()) {
        const ModelEvaluation &pose = poses[model];
        PlannedControllers controllers;
        planned_controllers(*planned.plan, controllers);
        //   A controller that hangs on a bone of another model stands there: the point below is where the pose this call
        //   just read was solved towards, not where that controller's own capture bone would put it.
        const SkeletonEvaluator *machine = derived_store().rig_machine();
        const HangingControllerWorld hanging{&poses, machine == nullptr ? nullptr : &machine->external_parent_plan(),
                                             model};
        const HangingControllerWorld *binding = machine == nullptr ? nullptr : &hanging;
        reading.goal_world.reserve(reading.list.chains.size());
        reading.pole_world.reserve(reading.list.chains.size());
        for (const IkChain &chain : reading.list.chains) {
            Vec3 goal;
            if (!controller_world_position(held->model_identity(), *asset, held->motion(), controllers, pose,
                                           reading.frame, GestureOverride{}, chain.goal, &goal, nullptr, binding))
                goal = Vec3{};
            reading.goal_world.push_back(goal);
            Vec3 pole;
            if (!chain.pole.empty()) {
                if (!controller_world_position(held->model_identity(), *asset, held->motion(), controllers, pose,
                                               reading.frame, GestureOverride{}, chain.pole, &pole, nullptr, binding))
                    pole = Vec3{};
            }
            reading.pole_world.push_back(pole);
        }
    }
    //   这一帧的结算来自求值的那一步：姿态是这一帧算出来的，读数就带着算出它的那一次控制器半。
    const IkApplyReadings &half = derived_store().ik_half();
    reading.solve_of_chain.assign(reading.list.chains.size(), -1);
    for (std::size_t at = 0; at < reading.list.chains.size(); at++) {
        for (std::size_t entry = 0; entry < half.entries.size(); entry++) {
            if (half.entries[entry].model != model ||
                half.entries[entry].constraint != reading.list.chains[at].constraint)
                continue;
            reading.solve_of_chain[at] = static_cast<long long>(entry);
            break;
        }
    }
    write_ik_chains_data(data, reading, held->motion(), half);
    return answer;
}

using IkChainsRead = decltype(&chains_of_one_model);

//   The face and the purity are read off the implementation, never written in a declaration: this reading writes none of
//   the three values and touches no cell of this layer's state.
static_assert(writes_of_implementation<IkChainsRead>.empty());
static_assert(!touches_state_of_implementation<IkChainsRead>);

template <class Implementation> Operator a_chain_reading(const char *name, Implementation run) {
    Operator op{name, OperatorVisibility::Visible};
    op.set_implementation(run);
    return op;
}

}

void register_ik_chains_family() {
    Operator chains = a_chain_reading("ik_chains", chains_of_one_model);
    chains.summary =
        "the IK chains the model this call names carries, read now: per chain its name, the constraint behind it, whether"
        " it comes from the model's own PMX IK or was generated for one arm, the bone it moves, the goal (an IK bone or"
        " a controller name) and where that value lives (the bone's own key or the controller's own track), its pole"
        " controller, the space the controllers are captured in with both captured positions, the bones it drives, the"
        " twists beside them, the bone whose motion IK switch says whether this frame drives it - the switch cell stands"
        " on the chain's goal, which is that bone only for a chain the model derives - the point the goal and"
        " the pole stand on in the world now (the zero point for a chain with no pole), the frames that carry the goal's"
        " keys and the switch's keys, whether this frame drives the chain (its value stands here and its switch is on),"
        " and what the controller half made of it this frame - solved, the solver's outcome, the residual, the authored"
        " goal with the distance the end stands short of it, and the reason a solve was refused; plus how many chains"
        " each kind"
        " has, the sides the arm plan could not recognize, and whether this call was answered by the store's cell (hit)"
        " or planned those chains now (builds). Nothing is written: ik_chains(model)";
    chains.params = {
        OperatorParam{"model", false,
                      "which model this call is about, by the identity the readings report (#3); left out (or None)"
                      " means the model this session is on. A position is not an identity, and a name no model of this"
                      " scene carries is refused by name",
                      "", ParamType::Text}};
    chains.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        IkChainsReading sample;
        sample.list.chains.push_back(IkChain{});
        sample.list.refused.push_back(std::string());
        sample.goal_world.push_back(Vec3{});
        sample.pole_world.push_back(Vec3{});
        sample.solve_of_chain.push_back(0);
        const IkApplyReadings half;
        write_ik_chains_data(data, sample, MotionValue{}, half);
    };
    add_operator(chains);
}

}
}
