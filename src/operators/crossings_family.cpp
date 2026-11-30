#include "operators/crossings_family.h"

#include "core/text_builder.h"
#include "eval/crossings_frame.h"
#include "eval/crossings_kernel.h"
#include "eval/skinning.h"
#include "operators/answer.h"
#include "operators/crossings_candidate.h"
#include "operators/derived_store.h"
#include "operators/operator.h"
#include "operators/pose_table.h"
#include "operators/registry.h"
#include "operators/values.h"
#include "session/model_assets.h"

#include <algorithm>
#include <cstddef>
#include <span>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

//   The one conversion between the units the caller reads and the units the geometry is computed in. A model unit is a
//   fixed length of about eight centimetres, and every centimetre this operator touches - the reach coming in, every
//   depth going out - is this line.
constexpr double kCentimetresPerModelUnit = 8.0;

double centimetres_of(double model_units) { return model_units * kCentimetresPerModelUnit; }
double model_units_of(double centimetres) { return centimetres / kCentimetresPerModelUnit; }

constexpr double kDefaultReachCm = 2.0;
//   The floor is 0 by default: a reading counts every depth below the reach until a caller says otherwise, and a call that
//   names no floor reads the same numbers it always did.
constexpr double kDefaultMinDepthCm = 0.0;

//   How many bone-pair records one candidate may carry. It bounds the answer, never the judgement: the aggregates count
//   every pair the candidate crosses with.
constexpr long long kPairsAtMost = 16;

//   One bone pair's crossing: the two bones by name, how many points of A stand behind B's surface, and the two depths
//   the answer reads off them. The depths are in model units; the answer converts them once, on its way out.
struct PairCrossings {
    std::string a;
    std::string b;
    std::size_t hits = 0;
    double deepest = 0.0;
    double total = 0.0;
};

//   One candidate's answer: the index the call gave it, the bone pairs its own turn touched with their hits and their
//   deepest summed one pair at a time - a vertex two pairs both stand inside counts once for each of them, because a
//   pair's own reading is what a later candidate's reading of that pair is laid against - the signed difference of each
//   sum against what this frame reads for the same pairs, and the pairs, deepest first. A candidate carrying no turn is
//   this frame as it stands, and it alone also answers this frame's own counts, where such a vertex is counted once.
struct CandidateCrossings {
    std::size_t index = 0;
    std::size_t pairs_touched = 0;
    std::size_t touched_hits = 0;
    double touched_deepest = 0.0;
    long long delta_hits = 0;
    double delta_depth = 0.0;
    //   What this candidate's pose cost the frame, and the bone that paid the most of it: the number a caller trades
    //   against the crossings, so that "undo the overlap" and "throw the arm out" stop reading the same.
    CrossingsPoseCost pose;
    std::string pose_worst_bone;
    std::vector<PairCrossings> pairs;
    bool answers_the_frame = false;
    std::size_t frame_hits = 0;
    double frame_deepest = 0.0;
    std::vector<PairCrossings> frame_pairs;
};

//   One call's answer about one frame of one model.
struct CrossingsReading {
    FrameIndex frame = 0;
    std::string model;
    std::string preview;
    double reach_cm = 0.0;
    double min_depth_cm = 0.0;
    long long pairs_at_most = 0;
    std::vector<CandidateCrossings> candidates;
};

//   One pair record as the answer spells it: the two bone names and the three numbers one direction of one pair reads.
PairCrossings pair_crossings_of(const ModelAsset &asset, const CrossingsPairRecord &record) {
    PairCrossings pair;
    pair.a = asset.skeleton.bones[record.a].name;
    pair.b = asset.skeleton.bones[record.b].name;
    pair.hits = record.reading.inside_points;
    pair.deepest = record.reading.deepest;
    pair.total = record.reading.depth;
    return pair;
}

void deepest_first(std::vector<PairCrossings> *pairs) {
    std::stable_sort(pairs->begin(), pairs->end(), [](const PairCrossings &left, const PairCrossings &right) {
        return left.deepest > right.deepest;
    });
}

void keep_the_deepest(std::vector<PairCrossings> *pairs, long long at_most) {
    deepest_first(pairs);
    if (static_cast<long long>(pairs->size()) > at_most)
        pairs->resize(static_cast<std::size_t>(at_most));
}

//   This frame's own pairs: every direction that reads a crossing in the frame as it stands, the deepest first.
std::vector<PairCrossings> the_frames_pairs(const ModelAsset &asset, const CrossingsFixture &fixture) {
    std::vector<PairCrossings> pairs;
    for (const CrossingsNearPair &near : fixture.near_pairs) {
        if (near.a_to_b.inside_points != 0)
            pairs.push_back(pair_crossings_of(asset, CrossingsPairRecord{near.a, near.b, near.a_to_b}));
        if (near.b_to_a.inside_points != 0)
            pairs.push_back(pair_crossings_of(asset, CrossingsPairRecord{near.b, near.a, near.b_to_a}));
    }
    return pairs;
}

void write_pairs(OperatorData data, const char *name, const std::vector<PairCrossings> &pairs) {
    data.key(name).begin_array();
    for (const PairCrossings &pair : pairs) {
        data.begin_object();
        data.key("a").text(pair.a);
        data.key("b").text(pair.b);
        data.key("hits").integer(static_cast<long long>(pair.hits));
        data.key("deepest_cm").number(centimetres_of(pair.deepest));
        data.key("mean_cm").number(centimetres_of(pair.hits == 0 ? 0.0 : pair.total / static_cast<double>(pair.hits)));
        data.end_object();
    }
    data.end_array();
}

void write_crossings_data(OperatorData data, const CrossingsReading &reading) {
    data.key("frame").integer(static_cast<long long>(reading.frame));
    data.key("model").text(reading.model);
    data.key("preview").text(reading.preview);
    data.key("reach_cm").number(reading.reach_cm);
    data.key("min_depth_cm").number(reading.min_depth_cm);
    data.key("k").integer(reading.pairs_at_most);
    data.key("candidates").begin_array();
    for (const CandidateCrossings &candidate : reading.candidates) {
        data.begin_object();
        data.key("index").integer(static_cast<long long>(candidate.index));
        data.key("pairs_touched").integer(static_cast<long long>(candidate.pairs_touched));
        data.key("touched_hits").integer(static_cast<long long>(candidate.touched_hits));
        data.key("touched_deepest_cm").number(centimetres_of(candidate.touched_deepest));
        data.key("delta_hits").integer(candidate.delta_hits);
        data.key("delta_depth").number(centimetres_of(candidate.delta_depth));
        data.key("pose_max_degrees").number(candidate.pose.max_degrees);
        data.key("pose_mean_degrees").number(candidate.pose.mean_degrees);
        data.key("pose_bones_turned").integer(static_cast<long long>(candidate.pose.turned_bones));
        data.key("pose_worst_bone").text(candidate.pose_worst_bone);
        write_pairs(data, "pairs", candidate.pairs);
        if (candidate.answers_the_frame) {
            data.key("frame_hits").integer(static_cast<long long>(candidate.frame_hits));
            data.key("frame_deepest_cm").number(centimetres_of(candidate.frame_deepest));
            write_pairs(data, "frame_pairs", candidate.frame_pairs);
        }
        data.end_object();
    }
    data.end_array();
}

//   The reach a call reads at: the one it names, else the default.
double reach_of(const Params &params) {
    return param_named(params, "reach_cm") ? param_number(params, "reach_cm") : kDefaultReachCm;
}

//   The floor a call reads at: the one it names, else the default.
double min_depth_of(const Params &params) {
    return param_named(params, "min_depth_cm") ? param_number(params, "min_depth_cm") : kDefaultMinDepthCm;
}

//   The cells a call brings that are judged before it runs: a reach is a distance, the floor is a depth inside it and a
//   k is a count, and a value outside its own range is refused by name. The floor is judged against the reach too: a
//   band with nothing in it answers zero for every candidate and would read as "no crossing".
std::string the_call_this_names(const Params &params) {
    const double reach_cm = reach_of(params);
    if (!(reach_cm > 0.0))
        return TextBuilder()
            .literal("crossings: refusing: --reach_cm is the distance past which a depth reads as zero, so it has to be"
                     " greater than zero (got ")
            .number(reach_cm)
            .literal("); nothing was done")
            .take();
    const double min_depth_cm = min_depth_of(params);
    if (!(min_depth_cm >= 0.0))
        return TextBuilder()
            .literal("crossings: refusing: --min_depth_cm is the depth below which a point does not read as a"
                     " crossing, so it is not negative (got ")
            .number(min_depth_cm)
            .literal("); nothing was done")
            .take();
    if (!(min_depth_cm < reach_cm))
        return TextBuilder()
            .literal("crossings: refusing: --min_depth_cm is the depth below which a point does not read as a"
                     " crossing and --reach_cm is the depth at or past which it reads as zero, so the band a"
                     " crossing stands in holds nothing (min_depth_cm ")
            .number(min_depth_cm)
            .literal(" against reach_cm ")
            .number(reach_cm)
            .literal("); nothing was done")
            .take();
    const long long pairs_at_most = param_integer(params, "k");
    if (pairs_at_most < 0)
        return TextBuilder()
            .literal("crossings: refusing: --k is how many bone-pair records one pair list carries, so it is not"
                     " negative (got ")
            .integer(pairs_at_most)
            .literal("); nothing was done")
            .take();
    if (pairs_at_most > kPairsAtMost)
        return TextBuilder()
            .literal("crossings: refusing: --k carries at most ")
            .integer(kPairsAtMost)
            .literal(" bone-pair records per list (got ")
            .integer(pairs_at_most)
            .literal("); nothing was done")
            .take();
    return {};
}

Answer crossings_of_one_frame(const Params &params, OperatorData data, const EditData &edit, const session::View &view,
                              const session::EditStack &) {
    const char *op = "crossings";
    Answer answer;
    if (view.preview() != session::kPreviewExport) {
        answer.refuse(
            TextBuilder()
                .literal(op)
                .literal(": refusing: a reading of the crossing answers the pose the export preview has already"
                         " simulated at this frame, and this session is in the '")
                .literal(view.preview())
                .literal("' preview (set_preview('")
                .literal(session::kPreviewExport)
                .literal("') puts it in the one this call answers); nothing was done"));
        return answer;
    }
    //   The frame is the one this call names, or the one this session stands on: the table's own door refuses a frame
    //   outside the range its poses cover, and names both ends of that range while doing it.
    const long long asked =
        param_named(params, "frame") ? param_integer(params, "frame") : frame_this_session_stands_on(edit, view);
    const SettledFramePose settled = the_settled_pose_of_a_frame(edit, view, asked);
    if (settled.poses == nullptr) {
        answer.refuse(
            TextBuilder().literal(op).literal(": refusing: ").literal(settled.refusal).literal("; nothing was done"));
        return answer;
    }
    const FrameIndex frame = static_cast<FrameIndex>(asked);
    const std::size_t model = current_model(edit, view).index;
    bind_assets(edit);
    const ModelAsset *asset = asset_of(edit, model);
    if (asset == nullptr) {
        answer.refuse(TextBuilder().literal(op).literal(
            ": refusing: the model this session stands on names no file this session parsed,"
            " so there is no surface to judge; nothing was done"));
        return answer;
    }
    const double reach_cm = reach_of(params);
    const double min_depth_cm = min_depth_of(params);
    const long long pairs_at_most = param_integer(params, "k");
    CrossingsReading reading;
    reading.frame = frame;
    reading.model = model_identity_cell(edit, model);
    reading.preview = view.preview();
    reading.reach_cm = reach_cm;
    reading.min_depth_cm = min_depth_cm;
    reading.pairs_at_most = pairs_at_most;
    const CrossingsGeometry &geometry = crossings_geometry_of(*asset);
    const double reach = model_units_of(reach_cm);
    const double min_depth = model_units_of(min_depth_cm);
    const TurnGroups *candidates = param_turn_groups(params, "candidates");
    const std::size_t groups = candidates == nullptr ? 0 : candidates->groups;
    std::vector<std::vector<CrossingsTurn>> turns(groups);
    for (std::size_t group = 0; group < groups; group++) {
        CrossingsCandidate wanted = the_turns_of_one_candidate(*asset, *candidates, group);
        if (!wanted.refusal.empty()) {
            answer.refuse(TextBuilder()
                              .literal(op)
                              .literal(": refusing: ")
                              .literal(wanted.refusal)
                              .literal("; nothing was done"));
            return answer;
        }
        turns[group] = std::move(wanted.turns);
    }
    if (groups != 0) {
        TheCandidatesOfOneFrame poses(edit, view, frame, model, *asset, derived_store().pose_table.row_at(frame));
        std::string refusal;
        if (!poses.settle(*settled.poses, &refusal)) {
            answer.refuse(
                TextBuilder().literal(op).literal(": refusing: ").literal(refusal).literal("; nothing was done"));
            return answer;
        }
        //   The frame's skin is laid once per call: every candidate is a rigid move of these points, and the frame's own
        //   reading is read off them as they stand, whenever a candidate asks for it.
        std::vector<Vec3> points;
        std::vector<Vec3> normals;
        skin_vertices(geometry.skin, poses.settled().bone_matrix, poses.settled().morph_weights, points, normals);
        CrossingsFixture fixture;
        prepare_crossings_frame(geometry, points, poses.settled().bone_matrix, &fixture);
        //   Every candidate is posed before the pair table is built, because the table's shell is read off their own
        //   moves: the widest box travel of the call decides how far apart a pair may stand and still come within the
        //   reach of some candidate. The frame's own reading is read at the reach itself and is not touched by this.
        std::vector<CrossingsDelta> deltas(groups);
        std::vector<CrossingsPoseCost> costs(groups);
        float widest = 0.0f;
        for (std::size_t group = 0; group < groups; group++) {
            CrossingsPose posed;
            if (!poses.pose_of(geometry, turns[group], &posed, &refusal)) {
                answer.refuse(
                    TextBuilder().literal(op).literal(": refusing: ").literal(refusal).literal("; nothing was done"));
                return answer;
            }
            prepare_candidate(fixture, poses.settled(), posed, &deltas[group]);
            costs[group] = the_pose_cost_of(poses.settled(), posed);
            widest = std::max(widest, deltas[group].displacement);
        }
        build_crossings_pairs(static_cast<float>(reach), static_cast<float>(min_depth),
                              static_cast<float>(reach) + 2.0f * widest, &fixture);
        //   This frame's own reading is only laid when a candidate asks for it, and laid once for the call.
        CrossingsFrameReading frames_own;
        bool the_frame_was_asked = false;
        for (std::size_t group = 0; group < groups; group++) {
            CrossingsCandidateReading outcome;
            measure_candidate(fixture, geometry, deltas[group], static_cast<float>(reach),
                              static_cast<float>(min_depth), &outcome);
            CandidateCrossings candidate;
            candidate.index = group;
            candidate.pose = costs[group];
            if (costs[group].worst_bone >= 0 &&
                static_cast<std::size_t>(costs[group].worst_bone) < asset->skeleton.bones.size())
                candidate.pose_worst_bone =
                    asset->skeleton.bones[static_cast<std::size_t>(costs[group].worst_bone)].name;
            candidate.pairs_touched = outcome.pairs_touched;
            candidate.touched_hits = outcome.touched_hits;
            candidate.touched_deepest = outcome.touched_deepest;
            candidate.delta_hits = outcome.delta_hits;
            candidate.delta_depth = outcome.delta_depth;
            candidate.pairs.reserve(outcome.pairs.size());
            for (const CrossingsPairRecord &record : outcome.pairs)
                candidate.pairs.push_back(pair_crossings_of(*asset, record));
            keep_the_deepest(&candidate.pairs, pairs_at_most);
            //   A candidate of no turns is the frame as it stands, and asking it is how the frame's own reading is asked
            //   for; an empty list of candidates is no candidates at all and asks nothing.
            if (turns[group].empty()) {
                if (!the_frame_was_asked) {
                    frames_own = read_the_frame(fixture, geometry);
                    the_frame_was_asked = true;
                }
                candidate.answers_the_frame = true;
                candidate.frame_hits = frames_own.hits;
                candidate.frame_deepest = frames_own.deepest;
                candidate.frame_pairs = the_frames_pairs(*asset, fixture);
                keep_the_deepest(&candidate.frame_pairs, pairs_at_most);
            }
            reading.candidates.push_back(std::move(candidate));
        }
    }
    write_crossings_data(data, reading);
    return answer;
}

using CrossingsCall = decltype(&crossings_of_one_frame);

//   The face and the purity are read off the implementation, never written in a declaration: this reading writes none of
//   the three values and touches no cell of this layer's state.
static_assert(writes_of_implementation<CrossingsCall>.empty());
static_assert(!touches_state_of_implementation<CrossingsCall>);

}

void register_crossings_family() {
    Operator crossings{"crossings", OperatorVisibility::Visible};
    crossings.set_implementation(crossings_of_one_frame);
    crossings.summary =
        "the crossing one turn of a bone causes at one frame of the export preview, answered per candidate pose: the"
        " bone pairs that turn touched, their hits and their deepest summed pair by pair (a vertex inside two pairs"
        " counts twice), and its signed difference from this frame's reading of them. A vertex belongs"
        " to the bone its largest weight names; a pair is directional (A's vertices against B's surface, and the"
        " reverse, are two), so a bone never pairs with itself; a depth reads only to the reach (deeper reading as"
        " zero) and has to stand past the floor (shallower reading as no crossing at all)."
        " One record per candidate in call order: index, pairs touched, the two sums in centimetres, each"
        " difference, the pose it cost - the largest joint angle it turned through in degrees, the mean"
        " over the joints that turned, how many those were, and which one turned most (the number that keeps"
        " \"undo the overlap\" and \"throw the arm out\" from reading the same) - then at most k pair records deepest"
        " first (two bones, hits, deepest, mean). A candidate carrying"
        " no turn is the frame as it stands, and it alone answers frame_hits (each vertex once), frame_deepest_cm and"
        " frame_pairs, its list cut at k too; only that call walks every pair. Reach and"
        " depths are centimetres, a model unit being 8; the floor is 0 by default, so a call that names none counts"
        " every depth the reach allows. It writes nothing; a value's first call walks the preview's"
        " world over the whole range (seconds on a real project), later calls read the table, any edit drops it."
        " crossings(frame, candidates, reach_cm, min_depth_cm, k)";
    crossings.params = {
        OperatorParam{
            "frame", false,
            "the frame to answer: any frame the value's keys cover, else refused by name; left out, the frame this"
            " session stands on. The first call on a value pays the preview's world walk over the whole range"
            " (seconds), and every edit makes the next call pay it again",
            "", ParamType::Integer},
        OperatorParam{"candidates", false,
                      "one entry per candidate, each a list of turns [bone name, x, y, z, angle in rad], the axis in"
                      " the bone's parent space; turns of one entry apply together; [] is the frame as it stands and"
                      " alone answers that frame's own reading. At most 32 entries, 96 turns",
                      "", ParamType::TurnGroups},
        OperatorParam{
            "reach_cm", false,
            "how deep a crossing is read, in centimetres: a vertex standing deeper than this inside another"
            " bone's surface is not counted and reads as zero. 2, the default, is a quarter of the 8 cm a model"
            " unit spans; a depth far past what the crossing you chase needs costs a severe loss of"
            " performance, so keep it as small as the reading allows",
            "", ParamType::Number},
        OperatorParam{
            "min_depth_cm", false,
            "how shallow a crossing still counts, in centimetres: a vertex standing at or below this depth inside"
            " another bone's surface is not counted, so the band a crossing stands in is (min_depth_cm, reach_cm)"
            " and \"this frame has no crossing left\" becomes a target a pose can reach instead of a floor nothing"
            " gets under. 0, the default, counts every depth the reach allows. Must be below reach_cm",
            "", ParamType::Number},
        OperatorParam{
            "k", false,
            "how many bone-pair records each pair list carries, deepest first: a candidate's own and the frame's own"
            " reading alike; 0, the default, keeps the sums alone and lists no pair at all. At most 16, refused rather"
            " than given a shorter answer",
            "", ParamType::Integer}};
    crossings.rules_of_call = the_call_this_names;
    crossings.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        CrossingsReading shape;
        CandidateCrossings turning;
        turning.pairs.push_back(PairCrossings{});
        shape.candidates.push_back(std::move(turning));
        CandidateCrossings asking;
        asking.pairs.push_back(PairCrossings{});
        asking.answers_the_frame = true;
        asking.frame_pairs.push_back(PairCrossings{});
        shape.candidates.push_back(std::move(asking));
        write_crossings_data(data, shape);
    };
    add_operator(crossings);
}

}
}
