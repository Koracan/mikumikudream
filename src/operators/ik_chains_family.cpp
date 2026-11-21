#include "operators/ik_chains_family.h"

#include "core/edit_values.h"
#include "core/model_asset.h"
#include "eval/ik_chains.h"
#include "eval/internal_ik.h"
#include "eval/motion_sampler.h"
#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/values.h"

#include <cstddef>
#include <memory>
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

//   One chain: the facts the plan spells, and the two answers this frame gives - the frames that carry the goal's keys
//   and the switch's keys, and whether the switch drives the chain here. The switch is the motion's own IK track for the
//   bone the plan names, and a track that carries nothing at all says on, which is what a motion that never wrote that
//   switch means.
void write_one_chain(OperatorData data, const IkChain &chain, const MotionValue &motion, FrameIndex frame) {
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
    const bool driven = switches == nullptr || ik_switch_at(*switches, frame);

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
    data.key("bones").begin_array();
    for (const std::string &bone : chain.bones)
        data.text(bone);
    data.end_array();
    data.key("twists").begin_array();
    for (const std::string &bone : chain.twists)
        data.text(bone);
    data.end_array();
    data.key("driven").truth(driven);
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
};

void write_ik_chains_data(OperatorData data, const IkChainsReading &reading, const MotionValue &motion) {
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
    for (const IkChain &chain : reading.list.chains)
        write_one_chain(data, chain, motion, reading.frame);
    data.end_array();
}

Answer chains_of_one_model(const Params &params, OperatorData data, const EditData &edit, const session::View &view,
                           const session::EditStack &) {
    Answer answer;
    const std::string op = "ik_chains";
    std::size_t model = 0;
    std::string refusal;
    if (!model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model, &refusal)) {
        answer.refuse(op + ": refusing: " + refusal + "; nothing was done");
        return answer;
    }
    bind_assets(edit);
    const ModelAsset *asset = asset_of(edit, model);
    const ModelValue *held = edit.model_at(model);
    if (asset == nullptr || held == nullptr) {
        answer.refuse(op + ": refusing: the model this call names names no file this session parsed, so there is no"
                           " skeleton to read a chain from; nothing was written");
        return answer;
    }
    DerivedStore &store = derived_store();
    const std::string key = asset->key.text();
    const DerivedStore::ChainPlanSlot *cell = store.chain_plan_for(key);
    const bool hit = cell != nullptr && cell->plan != nullptr;
    if (!hit) {
        auto plan = std::make_shared<IkChainPlan>();
        std::string problem;
        if (!ik_plan_chains(asset->skeleton, *plan, problem)) {
            answer.refuse(op + ": refusing: this model's own PMX IK cannot be read as a chain: " + problem +
                          "; nothing was written");
            return answer;
        }
        store.note_chain_plan(key, std::move(plan));
        cell = store.chain_plan_for(key);
        if (cell == nullptr || cell->plan == nullptr) {
            answer.refuse(op + ": refusing: the chains could not be held in this layer's store; nothing was written");
            return answer;
        }
    }
    IkChainsReading reading;
    reading.model = model_identity_cell(edit, model);
    reading.model_name = asset->name;
    reading.frame = frame_this_session_stands_on(edit, view);
    reading.hit = hit;
    reading.builds = cell->builds;
    ik_chains_of(*cell->plan, reading.list);
    write_ik_chains_data(data, reading, held->motion());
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
        " twists beside them, the bone whose motion IK switch says whether this frame drives it, the frames that carry"
        " the goal's keys and the switch's keys, and whether this frame drives the chain; plus how many chains each kind"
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
        write_ik_chains_data(data, sample, MotionValue{});
    };
    add_operator(chains);
}

}
}
