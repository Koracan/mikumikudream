#include "operators/trial_family.h"

#include "core/text_builder.h"
#include "eval/penetration_depth.h"
#include "eval/trial_candidates.h"
#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/operator.h"
#include "operators/pose_table.h"
#include "operators/registry.h"
#include "operators/values.h"
#include "session/model_assets.h"

#include <algorithm>
#include <cstdio>
#include <array>
#include <cstddef>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

constexpr std::size_t kTierCount = static_cast<std::size_t>(PenetrationTier::kCount);

//   What one tier of one candidate came to: the vertices that stayed strictly above zero once the rest pose's own depth
//   was taken off them, the deepest of those, and the sum of their squares.
struct TierReading {
    std::size_t vertices = 0;
    double deepest = 0.0;
    double depth_squared_sum = 0.0;
};

//   The deepest single crossing of one candidate: the two parts it stands between, the vertex, and how deep.
struct WorstCrossing {
    bool holds = false;
    std::string a;
    std::string b;
    std::uint32_t vertex = 0;
    double depth = 0.0;
};

struct CandidateReading {
    std::size_t index = 0;
    std::array<TierReading, kTierCount> tiers{};
    WorstCrossing worst;
};

//   One part pair a call could not judge. A trial that judges every pair of the model answers none of these.
struct PartPair {
    std::string a;
    std::string b;
};

//   One trial's answer about one frame of one model.
struct TryPosesReading {
    int frame = -1;
    std::string model;
    std::string preview;
    std::size_t bone_groups = 0;
    std::size_t vertex_groups = 0;
    std::size_t rigidly_followed_bones = 0;
    std::size_t bones_kept_at_truth = 0;
    std::vector<PartPair> skipped_part_pairs;
    std::vector<CandidateReading> candidates;
};

void write_try_poses_data(OperatorData data, const TryPosesReading &reading) {
    data.key("frame").integer(reading.frame);
    data.key("model").text(reading.model);
    data.key("preview").text(reading.preview);
    data.key("parts").begin_object();
    data.key("bone_groups").integer(static_cast<long long>(reading.bone_groups));
    data.key("vertex_groups").integer(static_cast<long long>(reading.vertex_groups));
    data.end_object();
    data.key("approximation").begin_object();
    data.key("rigidly_followed_bones").integer(static_cast<long long>(reading.rigidly_followed_bones));
    data.key("bones_kept_at_truth").integer(static_cast<long long>(reading.bones_kept_at_truth));
    //   A trial never steps the world, so this line is the answer's own statement of that and not a cell a reading fills.
    data.key("physics_stepped").truth(false);
    data.key("skipped_part_pairs").begin_array();
    for (const PartPair &pair : reading.skipped_part_pairs) {
        data.begin_object().key("a").text(pair.a).key("b").text(pair.b).end_object();
    }
    data.end_array();
    data.end_object();
    data.key("candidates").begin_array();
    for (const CandidateReading &candidate : reading.candidates) {
        data.begin_object();
        data.key("index").integer(static_cast<long long>(candidate.index));
        data.key("tiers").begin_object();
        for (std::size_t tier = 0; tier < kTierCount; tier++) {
            data.key(penetration_tier_name(static_cast<PenetrationTier>(tier))).begin_object();
            data.key("vertices").integer(static_cast<long long>(candidate.tiers[tier].vertices));
            data.key("deepest").number(candidate.tiers[tier].deepest);
            data.key("depth_squared_sum").number(candidate.tiers[tier].depth_squared_sum);
            data.end_object();
        }
        data.end_object();
        data.key("worst");
        if (candidate.worst.holds) {
            data.begin_object();
            data.key("a").text(candidate.worst.a);
            data.key("b").text(candidate.worst.b);
            data.key("vertex").integer(static_cast<long long>(candidate.worst.vertex));
            data.key("depth").number(candidate.worst.depth);
            data.end_object();
        } else {
            data.null();
        }
        data.end_object();
    }
    data.end_array();
}

//   The name a part is written by: the material the asset itself spells, and nothing this layer invents.
const std::string &part_name(const ModelAsset &asset, std::size_t part) {
    static const std::string nothing;
    return part < asset.materials.size() ? asset.materials[part].name : nothing;
}

//   The deepest crossing each vertex has in each tier. A vertex that crosses into two parts of the same tier is one
//   vertex at its deepest, so a tier's numbers are read off these cells and not off the crossings: the count is the
//   vertices that have one, the deepest is the largest of them, and the sum of squares is added up in vertex order -
//   the order that sum was added up in when it was read off a sort by vertex, so its last bit is the same bit.
class TierTotals {
  public:
    void open(std::size_t vertices) {
        if (deepest_.size() != vertices * kTierCount)
            deepest_.assign(vertices * kTierCount, -1.0);
        vertices_ = vertices;
    }
    void note(const PenetrationCrossing &one) {
        const std::size_t at = static_cast<std::size_t>(one.tier) * vertices_ + one.vertex;
        if (one.depth > deepest_[at])
            deepest_[at] = one.depth;
    }
    void read(std::array<TierReading, kTierCount> *out) {
        for (std::size_t tier = 0; tier < kTierCount; tier++)
            (*out)[tier] = TierReading{};
        for (std::size_t vertex = 0; vertex < vertices_; vertex++) {
            for (std::size_t tier = 0; tier < kTierCount; tier++) {
                const std::size_t at = tier * vertices_ + vertex;
                const double depth = deepest_[at];
                if (!(depth > 0.0))
                    continue;
                TierReading &reading = (*out)[tier];
                reading.vertices += 1;
                reading.deepest = std::max(reading.deepest, depth);
                reading.depth_squared_sum += depth * depth;
                deepest_[at] = -1.0;
            }
        }
    }

  private:
    std::vector<double> deepest_;
    std::size_t vertices_ = 0;
};

//   What one candidate of one frame came to: the three tiers kept apart, and the deepest crossing of all of them, which is
//   one crossing and not one vertex.
CandidateReading one_candidate(const ModelAsset &asset, const std::vector<PenetrationCrossing> &crossings,
                               TierTotals *totals) {
    CandidateReading candidate;
    for (const PenetrationCrossing &one : crossings) {
        totals->note(one);
        if (candidate.worst.holds && one.depth <= candidate.worst.depth)
            continue;
        candidate.worst.holds = true;
        candidate.worst.a = part_name(asset, one.vertex_part);
        candidate.worst.b = part_name(asset, one.triangle_part);
        candidate.worst.vertex = one.vertex;
        candidate.worst.depth = one.depth;
    }
    totals->read(&candidate.tiers);
    return candidate;
}
//   Whether this frame presents the asset's own rest pose: nothing of the pose is animated, no morph weight is anything
//   but zero, and no rigid body wrote a row back here. The judgement's baseline is that same pose, so this is the frame
//   the two ends of the subtraction read one geometry on, and it reads zero however far the engine's own rest pose
//   (the IK solve's residual on it) carried the model off the bind pose.
bool the_frame_is_the_rest_pose(const ModelEvaluation &pose, const PoseTableRow *row) {
    if (row != nullptr && !row->written_back.empty())
        return false;
    for (const BonePose &bone : pose.bones) {
        const Quat &animated = bone.anim_rotate;
        const Quat &appended = bone.append_rotate;
        if (animated.x != 0.0f || animated.y != 0.0f || animated.z != 0.0f || animated.w != 1.0f)
            return false;
        if (appended.x != 0.0f || appended.y != 0.0f || appended.z != 0.0f || appended.w != 1.0f)
            return false;
        if (bone.anim_translate.x != 0.0f || bone.anim_translate.y != 0.0f || bone.anim_translate.z != 0.0f)
            return false;
        if (bone.append_translate.x != 0.0f || bone.append_translate.y != 0.0f || bone.append_translate.z != 0.0f)
            return false;
    }
    for (const float weight : pose.morph_weights) {
        if (weight != 0.0f)
            return false;
    }
    return true;
}

//   One candidate's turns, resolved against this model's skeleton: the bone each one names and the rotation it asks for.
//   A turn of no angle, and a turn about an axis of no length, ask for no rotation at all and are dropped here, so a
//   candidate that asks for nothing leaves the frame's own pose standing bit for bit.
std::vector<TrialTurn> the_turns_of_one_candidate(const ModelAsset &asset, const TurnGroups &candidates,
                                                  std::size_t group, std::string *refusal) {
    std::vector<TrialTurn> turns;
    for (std::size_t at = candidates.begin_of(group); at < candidates.end_of(group); at++) {
        const Turn &turn = candidates.turns[at];
        const BoneIndex bone = asset.skeleton.find(std::string(turn.bone));
        if (bone < 0 || static_cast<std::size_t>(bone) >= asset.skeleton.bones.size()) {
            *refusal = TextBuilder()
                           .literal("candidate ")
                           .integer(static_cast<long long>(group))
                           .literal(" names a bone this model's skeleton does not carry (")
                           .literal(turn.bone)
                           .literal(")")
                           .take();
            return turns;
        }
        const Vec3 axis{static_cast<float>(turn.axis_x), static_cast<float>(turn.axis_y),
                        static_cast<float>(turn.axis_z)};
        const float axis_length = length(axis);
        if (!(axis_length > 0.0f) || !(turn.angle != 0.0))
            continue;
        turns.push_back(TrialTurn{static_cast<std::size_t>(bone),
                                  quat_from_axis_angle(axis * (1.0f / axis_length), static_cast<float>(turn.angle))});
    }
    return turns;
}

}

Answer trial_of_one_frame(const Params &params, OperatorData data, const EditData &edit, const session::View &view,
                          const session::EditStack &) {
    Answer answer;
    if (view.preview() != session::kPreviewExport) {
        answer.refuse(
            TextBuilder()
                .literal("try_poses: refusing: a trial reads the pose the export preview has already simulated"
                         " at this frame, and this session is in the '")
                .literal(view.preview())
                .literal("' preview (set_preview('")
                .literal(session::kPreviewExport)
                .literal("') puts it in the one a trial answers); nothing was done"));
        return answer;
    }
    const long long asked = param_integer(params, "frame");
    const TurnGroups *candidates = param_turn_groups(params, "candidates");
    std::size_t model = 0;
    std::string refusal;
    if (!model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model, &refusal)) {
        answer.refuse(TextBuilder().literal("try_poses: refusing: ").literal(refusal).literal("; nothing was done"));
        return answer;
    }
    bind_assets(edit);
    const ModelAsset *asset = asset_of(edit, model);
    if (asset == nullptr) {
        answer.refuse(TextBuilder().literal("try_poses: refusing: the model this call names names no file this session"
                                            " parsed, so there is no surface to judge; nothing was done"));
        return answer;
    }
    //   The base pose is the one the export preview has already simulated at this frame, taken out of this layer's table of
    //   poses: the table is walked once for the whole range, and a frame it does not cover is refused by name.
    const SettledFramePose settled = the_settled_pose_of_a_frame(edit, view, asked);
    if (settled.poses == nullptr) {
        answer.refuse(
            TextBuilder().literal("try_poses: refusing: ").literal(settled.refusal).literal("; nothing was done"));
        return answer;
    }
    const FrameIndex frame = static_cast<FrameIndex>(asked);
    const std::vector<ModelEvaluation> &poses = *settled.poses;
    if (model >= poses.size() || poses[model].bones.size() != asset->skeleton.bones.size()) {
        answer.refuse(TextBuilder()
                          .literal("try_poses: refusing: the pose this frame answers does not line up with the skeleton"
                                   " of ")
                          .literal(model_cell(edit, asset, model))
                          .literal(" (")
                          .integer(static_cast<long long>(model < poses.size() ? poses[model].bones.size() : 0))
                          .literal(" bone(s) against ")
                          .integer(static_cast<long long>(asset->skeleton.bones.size()))
                          .literal("): a misaligned pose is worse than no answer at all; nothing was done"));
        return answer;
    }
    const PenetrationFacts &facts = penetration_facts_of(*asset);
    const SkeletonEvaluator::SkinnedModel skin = derived_store().skinned_of(model, *asset);
    static const std::vector<Vec3> nothing;
    const std::vector<Vec3> &positions = skin.positions == nullptr ? nothing : *skin.positions;
    const std::vector<Vec3> &normals = skin.normals == nullptr ? nothing : *skin.normals;
    //   Which bones hang on a bone of another model at this frame, read off the plan the pose was laid out by: a turned
    //   bone's parent world is not in this model's skeleton when it does, and the pass that lays it out again is told so.
    const std::vector<int> no_hanging;
    const SkeletonEvaluator *machine = derived_store().rig_machine();
    const std::vector<int> &hanging =
        machine == nullptr ? no_hanging : machine->external_parent_plan().hanging_of_bone(model);
    std::vector<std::uint8_t> hangs(asset->skeleton.bones.size(), 0);
    for (std::size_t bone = 0; bone < hangs.size() && bone < hanging.size(); bone++)
        hangs[bone] = hanging[bone] >= 0 ? 1 : 0;
    std::vector<std::vector<TrialTurn>> turns;
    turns.reserve(candidates == nullptr ? 0 : candidates->groups);
    for (std::size_t group = 0; candidates != nullptr && group < candidates->groups; group++) {
        std::string refusal;
        turns.push_back(the_turns_of_one_candidate(*asset, *candidates, group, &refusal));
        if (!refusal.empty()) {
            answer.refuse(
                TextBuilder().literal("try_poses: refusing: ").literal(refusal).literal("; nothing was done"));
            return answer;
        }
    }
    //   One call, every candidate of it: the frame's pose, its skin and the index over its parts are taken once here and
    //   each candidate is one turn of its own bones away from them.
    const PoseTableRow *settled_row = derived_store().pose_table.row_at(frame);
    TrialOfCandidates trial;
    trial.open(*asset, facts, poses[model].bones, positions, normals, poses[model].morph_weights, hangs, turns,
               the_frame_is_the_rest_pose(poses[model], settled_row));
    TryPosesReading reading;
    reading.frame = static_cast<int>(frame);
    reading.model = model_identity_cell(edit, model);
    reading.preview = view.preview();
    reading.bone_groups = facts.parts.bone_groups;
    reading.vertex_groups = facts.parts.vertex_groups;
    //   The bones a rigid body drives and no candidate of this call turns are carried with the turned bone above them.
    //   bones_kept_at_truth is the bones no candidate reaches at all - a bone below a turned one moves with it whether or
    //   not this layer carries anything, so it is not one of them - and no physics was stepped for any of them.
    reading.rigidly_followed_bones = trial.bones_carried();
    reading.bones_kept_at_truth = asset->skeleton.bones.size() - trial.bones_reached();
    //   A call that names no candidate answers one candidate: the frame as it stands, which is the zero point every other
    //   answer of that call is read against.
    const std::size_t answers = turns.empty() ? 1 : turns.size();
    TierTotals totals;
    totals.open(asset->vertices.size());
    for (std::size_t group = 0; group < answers; group++) {
        CandidateReading candidate;
        candidate = one_candidate(*asset, trial.ask(group), &totals);
        if (std::getenv("MMDM_BRUTE_CHECK") != nullptr) {
            std::vector<PenetrationCrossing> brute;
            trial.brute_crossings_of_this_pose(&brute);
            TierTotals brute_totals;
            brute_totals.open(asset->vertices.size());
            const CandidateReading wanted = one_candidate(*asset, brute, &brute_totals);
            std::size_t differ = 0;
            for (std::size_t tier = 0; tier < kTierCount; tier++) {
                if (candidate.tiers[tier].vertices != wanted.tiers[tier].vertices ||
                    candidate.tiers[tier].deepest != wanted.tiers[tier].deepest ||
                    candidate.tiers[tier].depth_squared_sum != wanted.tiers[tier].depth_squared_sum) {
                    differ += 1;
                    std::fprintf(stderr, "[LAYER1] group=%zu tier=%zu grid=(%d,%.17g,%.17g) brute=(%d,%.17g,%.17g)\n",
                                 group, tier, candidate.tiers[tier].vertices, candidate.tiers[tier].deepest,
                                 candidate.tiers[tier].depth_squared_sum, wanted.tiers[tier].vertices,
                                 wanted.tiers[tier].deepest, wanted.tiers[tier].depth_squared_sum);
                }
            }
            if (candidate.worst.holds != wanted.worst.holds || candidate.worst.vertex != wanted.worst.vertex ||
                candidate.worst.depth != wanted.worst.depth || candidate.worst.a != wanted.worst.a ||
                candidate.worst.b != wanted.worst.b) {
                differ += 1;
                std::fprintf(stderr, "[LAYER1] group=%zu worst grid=(%d,%d,%d,%.17g) brute=(%d,%d,%d,%.17g)\n", group,
                             candidate.worst.holds ? 1 : 0, static_cast<int>(candidate.worst.vertex),
                             static_cast<int>(candidate.worst.depth != 0.0), candidate.worst.depth,
                             wanted.worst.holds ? 1 : 0, static_cast<int>(wanted.worst.vertex),
                             static_cast<int>(wanted.worst.depth != 0.0), wanted.worst.depth);
            }
            std::fprintf(stderr, "[LAYER1] group=%zu differ=%zu crossings grid=%zu brute=%zu\n", group, differ,
                         trial.ask(group).size(), brute.size());
        }
        candidate.index = group;
        reading.candidates.push_back(std::move(candidate));
    }
    write_try_poses_data(data, reading);
    return answer;
}

static_assert(writes_of_implementation<decltype(&trial_of_one_frame)>.empty());
static_assert(!touches_state_of_implementation<decltype(&trial_of_one_frame)>);

void register_trial_family() {
    Operator try_poses{"try_poses", OperatorVisibility::Visible};
    try_poses.set_implementation(trial_of_one_frame);
    try_poses.summary =
        "the trial: one frame of the export preview, judged against itself and against every candidate pose the call"
        " names - every vertex that stays inside another part's surface once the depth its own rest pose already had"
        " there is taken off, kept apart by the three tiers its two ends add up to, with the deepest single crossing"
        " named, once per candidate. A depth is reported at no more than two model units, and a vertex further inside a"
        " part than that reads as exactly two: the number says how far in a vertex is, not how large the part it is in."
        " A crossing has to stay more than a millionth of a model unit below that rest depth to count at all: a hair"
        " that thin is no pose, and a count that turned on the last bit of it would not be a measurement of one."
        " A candidate is a list of turns, and a turn is a bone name, an axis and an angle laid"
        " onto that bone's own rotation in its parent's space, so the angle a candidate is chosen at is the angle a bone"
        " key is written at. The bones of a call - every bone its candidates name and every bone below each of them - are"
        " the only bones it moves, and the frame's own skin and the index over its parts are read once for all of them. A"
        " bone a rigid body drives and no candidate names is carried with the turned bone above it, and the answer says"
        " how many bones that came to. It reads the pose the export preview has already simulated at that frame - any"
        " frame of the range this value's keys cover - and steps no physics, and it writes nothing;"
        " try_poses(frame, model, candidates)";
    try_poses.params = {
        OperatorParam{"frame", true,
                      "the frame this call answers: any frame from the one this value's timeline starts on to the last"
                      " frame a key of it stands on, and a frame outside that range is refused by name. A trial answers"
                      " the pose the export preview has already simulated there, and the layer walks that preview's"
                      " world once for the whole range and keeps every frame of it",
                      "", ParamType::Integer},
        OperatorParam{"model", false,
                      "which model this call is about, by the identity the readings report (#3); left out (or None)"
                      " means the model this session is on",
                      "", ParamType::Text},
        OperatorParam{"candidates", false,
                      "the poses to judge beside the frame, as a list of groups: one group is one candidate and holds"
                      " its turns, and one turn is a list of a bone name, an axis of three numbers and an angle in"
                      " radians. A group of no turns and a turn of no angle both ask for the frame as it stands, so"
                      " leaving this out is the one candidate that is the frame itself. A bone name this model's"
                      " skeleton does not carry is refused by name: the bones a call names are what says which vertices"
                      " and which part pairs it has to read again",
                      "", ParamType::TurnGroups}};
    //   The declaration is the answer's own writer run over a reading that names one candidate and one skipped pair,
    //   because an empty list declares no entry and an entry is what a reader has to be told about.
    try_poses.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        TryPosesReading shape;
        CandidateReading candidate;
        candidate.worst.holds = true;
        shape.candidates.push_back(std::move(candidate));
        shape.skipped_part_pairs.push_back(PartPair{});
        write_try_poses_data(data, shape);
    };
    add_operator(try_poses);
}

}
}
