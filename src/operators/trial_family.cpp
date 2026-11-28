#include "operators/trial_family.h"

#include "core/text_builder.h"
#include "eval/penetration_depth.h"
#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/values.h"
#include "operators/world.h"
#include "session/model_assets.h"
#include "session/view_write.h"

#include <algorithm>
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

//   One tier's three numbers, out of that tier's crossings: a vertex that crosses into two parts of the same tier is one
//   vertex at its deepest, because the number the reading calls vertices counts vertices and not the places they cross.
TierReading one_tier(std::vector<PenetrationCrossing> &crossings) {
    TierReading reading;
    std::sort(crossings.begin(), crossings.end(), [](const PenetrationCrossing &one, const PenetrationCrossing &other) {
        return one.vertex != other.vertex ? one.vertex < other.vertex : one.depth > other.depth;
    });
    for (std::size_t at = 0; at < crossings.size(); at++) {
        if (at != 0 && crossings[at].vertex == crossings[at - 1].vertex)
            continue;
        reading.vertices += 1;
        reading.deepest = std::max(reading.deepest, crossings[at].depth);
        reading.depth_squared_sum += crossings[at].depth * crossings[at].depth;
    }
    return reading;
}

//   What one candidate of one frame came to: the three tiers kept apart, and the deepest crossing of all of them, which is
//   one crossing and not one vertex.
CandidateReading one_candidate(const ModelAsset &asset, const std::vector<PenetrationCrossing> &crossings) {
    CandidateReading candidate;
    std::array<std::vector<PenetrationCrossing>, kTierCount> by_tier;
    for (const PenetrationCrossing &one : crossings) {
        by_tier[static_cast<std::size_t>(one.tier)].push_back(one);
        if (candidate.worst.holds && one.depth <= candidate.worst.depth)
            continue;
        candidate.worst.holds = true;
        candidate.worst.a = part_name(asset, one.vertex_part);
        candidate.worst.b = part_name(asset, one.triangle_part);
        candidate.worst.vertex = one.vertex;
        candidate.worst.depth = one.depth;
    }
    for (std::size_t tier = 0; tier < kTierCount; tier++)
        candidate.tiers[tier] = one_tier(by_tier[tier]);
    return candidate;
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
    const FrameIndex frame = frame_this_session_stands_on(edit, view);
    const long long asked = param_integer(params, "frame");
    if (asked != static_cast<long long>(frame)) {
        answer.refuse(TextBuilder()
                          .literal("try_poses: refusing: this call answers the frame the session stands on, so --frame"
                                   " has to name it (this session stands on ")
                          .integer(static_cast<long long>(frame))
                          .literal(", the call named ")
                          .integer(asked)
                          .literal("); nothing was done"));
        return answer;
    }
    const TurnGroups *candidates = param_turn_groups(params, "candidates");
    if (candidates != nullptr && candidates->groups > 0) {
        answer.refuse(
            TextBuilder()
                .literal("try_poses: refusing: this build answers the empty candidate set only, so --candidates"
                         " has to be left out or left empty (it named ")
                .integer(static_cast<long long>(candidates->groups))
                .literal(" group(s)); nothing was done"));
        return answer;
    }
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
    //   The base pose is the one the export preview has already simulated at this frame, read through the world the export
    //   rule walks: asking the store's own evaluation alone would hand out the animation the world has not settled yet.
    const session::View export_rule = session::write_preview(view, session::kPreviewExport);
    world_stands_on_frame(edit, export_rule, frame);
    const std::vector<ModelEvaluation> &poses = derived_store().pose_at(edit, export_rule, frame);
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
    const std::vector<Vec3> positions = skin.positions == nullptr ? std::vector<Vec3>() : *skin.positions;
    const std::vector<Vec3> normals = skin.normals == nullptr ? std::vector<Vec3>() : *skin.normals;
    TryPosesReading reading;
    reading.frame = static_cast<int>(frame);
    reading.model = model_identity_cell(edit, model);
    reading.preview = view.preview();
    reading.bone_groups = facts.parts.bone_groups;
    reading.vertex_groups = facts.parts.vertex_groups;
    //   No turn is applied in this build, so every bone stays at the value the export preview already simulated and no
    //   bone is carried rigidly by another.
    reading.rigidly_followed_bones = 0;
    reading.bones_kept_at_truth = asset->skeleton.bones.size();
    reading.candidates.push_back(one_candidate(*asset, penetration_crossings_of(facts, positions, normals)));
    write_try_poses_data(data, reading);
    return answer;
}

static_assert(writes_of_implementation<decltype(&trial_of_one_frame)>.empty());
static_assert(!touches_state_of_implementation<decltype(&trial_of_one_frame)>);

void register_trial_family() {
    Operator try_poses{"try_poses", OperatorVisibility::Visible};
    try_poses.set_implementation(trial_of_one_frame);
    try_poses.summary =
        "the trial: the frame this session stands on, judged against itself - every vertex that stays inside another"
        " part's surface once the depth its own rest pose already had there is taken off, kept apart by the three tiers"
        " its two ends add up to, with the deepest single crossing named. It reads the pose the export preview has"
        " already simulated at that frame and steps no physics, and it writes nothing; try_poses(frame, model,"
        " candidates)";
    try_poses.params = {
        OperatorParam{"frame", true,
                      "the frame this call answers: it has to be the frame this session stands on, and any other is"
                      " refused by name - a trial answers the pose the export preview has already simulated there and"
                      " builds no frame of its own",
                      "", ParamType::Integer},
        OperatorParam{"model", false,
                      "which model this call is about, by the identity the readings report (#3); left out (or None)"
                      " means the model this session is on",
                      "", ParamType::Text},
        OperatorParam{"candidates", false,
                      "the turns each candidate applies, as a list of groups: one turn is a list of a bone name, an"
                      " axis of three numbers and an angle, and one group is a list of turns. This build answers the"
                      " empty candidate set - the pose this frame already holds - so leaving it out and giving an empty"
                      " list are the same call, and a group is refused by name",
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
