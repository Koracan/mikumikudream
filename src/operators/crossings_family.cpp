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

//   One candidate's answer: the index the call gave it, how many of its vertices stand inside another bone's surface,
//   its deepest crossing, and the pairs it names, deepest first.
struct CandidateCrossings {
    std::size_t index = 0;
    std::size_t hits = 0;
    double deepest = 0.0;
    std::vector<PairCrossings> pairs;
};

//   One call's answer about one frame of one model.
struct CrossingsReading {
    FrameIndex frame = 0;
    std::string model;
    std::string preview;
    double reach_cm = 0.0;
    long long pairs_at_most = 0;
    std::vector<CandidateCrossings> candidates;
};

void write_crossings_data(OperatorData data, const CrossingsReading &reading) {
    data.key("frame").integer(static_cast<long long>(reading.frame));
    data.key("model").text(reading.model);
    data.key("preview").text(reading.preview);
    data.key("reach_cm").number(reading.reach_cm);
    data.key("k").integer(reading.pairs_at_most);
    data.key("candidates").begin_array();
    for (const CandidateCrossings &candidate : reading.candidates) {
        data.begin_object();
        data.key("index").integer(static_cast<long long>(candidate.index));
        data.key("hits").integer(static_cast<long long>(candidate.hits));
        data.key("deepest_cm").number(centimetres_of(candidate.deepest));
        data.key("pairs").begin_array();
        for (const PairCrossings &pair : candidate.pairs) {
            data.begin_object();
            data.key("a").text(pair.a);
            data.key("b").text(pair.b);
            data.key("hits").integer(static_cast<long long>(pair.hits));
            data.key("deepest_cm").number(centimetres_of(pair.deepest));
            data.key("mean_cm").number(
                centimetres_of(pair.hits == 0 ? 0.0 : pair.total / static_cast<double>(pair.hits)));
            data.end_object();
        }
        data.end_array();
        data.end_object();
    }
    data.end_array();
}

//   The two cells a call brings that are judged before it runs: a reach is a distance and a k is a count, and neither of
//   the two has an answer below its own floor.
std::string the_call_this_names(const Params &params) {
    const double reach_cm = param_number(params, "reach_cm");
    if (!(reach_cm > 0.0))
        return TextBuilder()
            .literal("crossings: refusing: --reach_cm is the distance past which a depth reads as zero, so it has to be"
                     " greater than zero (got ")
            .number(reach_cm)
            .literal("); nothing was done")
            .take();
    const long long pairs_at_most = param_integer(params, "k");
    if (pairs_at_most < 0)
        return TextBuilder()
            .literal("crossings: refusing: --k is how many bone-pair records one candidate carries, so it is not"
                     " negative (got ")
            .integer(pairs_at_most)
            .literal("); nothing was done")
            .take();
    if (pairs_at_most > kPairsAtMost)
        return TextBuilder()
            .literal("crossings: refusing: --k carries at most ")
            .integer(kPairsAtMost)
            .literal(" bone-pair records per candidate (got ")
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
    const double reach_cm = param_number(params, "reach_cm");
    const long long pairs_at_most = param_integer(params, "k");
    CrossingsReading reading;
    reading.frame = frame;
    reading.model = model_identity_cell(edit, model);
    reading.preview = view.preview();
    reading.reach_cm = reach_cm;
    reading.pairs_at_most = pairs_at_most;
    const CrossingsGeometry &geometry = crossings_geometry_of(*asset);
    const double reach = model_units_of(reach_cm);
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
        if (!poses.settle(&refusal)) {
            answer.refuse(
                TextBuilder().literal(op).literal(": refusing: ").literal(refusal).literal("; nothing was done"));
            return answer;
        }
        //   The frame's skin is laid once per call: every candidate is a rigid move of these points, and the frame's own
        //   reading is read off them as they stand.
        std::vector<Vec3> points;
        SkinScratch scratch;
        skin_vertices(*asset, poses.settled().bone_matrix, poses.settled().morph_weights, points, nullptr, &scratch);
        CrossingsFixture fixture;
        prepare_crossings_frame(geometry, points, poses.settled().bone_matrix, &fixture);
        //   Every candidate is posed before the pair table is built, because the table's shell is read off their own
        //   moves: the widest box travel of the call decides how far apart a pair may stand and still come within the
        //   reach of some candidate. The frame's own reading is read at the reach itself and is not touched by this.
        std::vector<CrossingsDelta> deltas(groups);
        float widest = 0.0f;
        for (std::size_t group = 0; group < groups; group++) {
            CrossingsPose posed;
            if (!poses.pose_of(geometry, turns[group], &posed, &refusal)) {
                answer.refuse(
                    TextBuilder().literal(op).literal(": refusing: ").literal(refusal).literal("; nothing was done"));
                return answer;
            }
            prepare_candidate(fixture, poses.settled(), posed, &deltas[group]);
            widest = std::max(widest, deltas[group].displacement);
        }
        build_crossings_pairs(geometry, static_cast<float>(reach), static_cast<float>(reach) + 2.0f * widest, &fixture);
        std::vector<std::uint8_t> crossed(asset->vertices.size(), 0);
        for (std::size_t group = 0; group < groups; group++) {
            CrossingsCandidateReading outcome;
            measure_candidate(fixture, geometry, deltas[group], static_cast<float>(reach), crossed, &outcome);
            CandidateCrossings candidate;
            candidate.index = group;
            candidate.hits = outcome.hits;
            candidate.pairs.reserve(outcome.pairs.size());
            for (const CrossingsPairRecord &record : outcome.pairs) {
                PairCrossings pair;
                pair.a = asset->skeleton.bones[record.a].name;
                pair.b = asset->skeleton.bones[record.b].name;
                pair.hits = record.reading.inside_points;
                pair.deepest = record.reading.deepest;
                pair.total = record.reading.depth;
                candidate.deepest = std::max(candidate.deepest, pair.deepest);
                candidate.pairs.push_back(std::move(pair));
            }
            std::stable_sort(
                candidate.pairs.begin(), candidate.pairs.end(),
                [](const PairCrossings &left, const PairCrossings &right) { return left.deepest > right.deepest; });
            if (static_cast<long long>(candidate.pairs.size()) > pairs_at_most)
                candidate.pairs.resize(static_cast<std::size_t>(pairs_at_most));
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
        "the crossing, per candidate pose, how far the surface of one bone's vertices pokes into another bone's surface"
        " at one frame of the export preview. A vertex belongs to the bone its largest skin weight names, and a pair is"
        " directional - A's vertices against B's surface and B's against A's are two pairs - so a bone never pairs with"
        " itself. A depth is read only to the reach: deeper than that reads as zero and is not counted. One record per"
        " candidate, in call order: its index, how many of its vertices stand inside some other bone's surface (each"
        " vertex once), the deepest of those in centimetres, then at most k bone-pair records, deepest first, each with"
        " the two bones, its hits, its deepest and its mean. Reach and depths are centimetres, one model unit being 8."
        " It steps no world and writes nothing; the first call on a value in a session walks the export preview's world"
        " once over the whole range (seconds on a real project - that preview's physics is path-dependent), every later"
        " call on that value is answered out of the table, and any edit drops it."
        " crossings(frame, candidates, reach_cm, k)";
    crossings.params = {
        OperatorParam{
            "frame", false,
            "the frame to answer: any frame the value's keys cover, else refused by name; left out, the frame this"
            " session stands on. The first call on a value pays the preview's world walk over the whole range"
            " (seconds), and every edit makes the next call pay it again",
            "", ParamType::Integer},
        OperatorParam{"candidates", false,
                      "one entry per candidate, each a list of turns, each turn [bone name, x, y, z, angle in rad],"
                      " the axis in the bone's parent space: [[['bone', 1, 0, 0, 0.14]], []] is a 0.14 rad turn beside"
                      " the frame itself. Turns of one entry apply together; [] is the frame's zero point. At most 32"
                      " entries, 96 turns",
                      "", ParamType::TurnGroups},
        OperatorParam{"reach_cm", true,
                      "how deep a crossing is read, in centimetres: a vertex standing deeper than this inside another"
                      " bone's surface is not counted and reads as zero. Required, because one model unit is 8 cm and"
                      " this reading does not guess the scale",
                      "", ParamType::Number},
        OperatorParam{"k", false,
                      "how many bone-pair records each candidate carries, deepest first; 0, the default, keeps the"
                      " per-candidate totals alone. At most 16, refused rather than given a shorter answer",
                      "", ParamType::Integer}};
    crossings.rules_of_call = the_call_this_names;
    crossings.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        CrossingsReading shape;
        CandidateCrossings candidate;
        candidate.pairs.push_back(PairCrossings{});
        shape.candidates.push_back(std::move(candidate));
        write_crossings_data(data, shape);
    };
    add_operator(crossings);
}

}
}
