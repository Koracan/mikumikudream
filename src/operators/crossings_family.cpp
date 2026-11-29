#include "operators/crossings_family.h"

#include "core/text_builder.h"
#include "eval/crossings_geometry.h"
#include "operators/answer.h"
#include "operators/crossings_pose.h"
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
    CrossingsMesh mesh;
    build_crossings_mesh(*asset, &mesh);
    std::vector<CrossingsSurface> surfaces(mesh.bones());
    std::vector<std::uint8_t> crossed(asset->vertices.size(), 0);
    const double reach = model_units_of(reach_cm);
    TheCandidatePoses poses(edit, view, frame, model, *asset, derived_store().pose_table.row_at(frame));
    const TurnGroups *candidates = param_turn_groups(params, "candidates");
    const std::size_t groups = candidates == nullptr ? 0 : candidates->groups;
    for (std::size_t group = 0; group < groups; group++) {
        const CrossingsCandidate wanted = the_turns_of_one_candidate(*asset, *candidates, group);
        if (!wanted.refusal.empty()) {
            answer.refuse(TextBuilder()
                              .literal(op)
                              .literal(": refusing: ")
                              .literal(wanted.refusal)
                              .literal("; nothing was done"));
            return answer;
        }
        poses.prepare(mesh, wanted.turns, reach);
        std::string refusal;
        if (!poses.skin(&refusal)) {
            answer.refuse(
                TextBuilder().literal(op).literal(": refusing: ").literal(refusal).literal("; nothing was done"));
            return answer;
        }
        for (std::size_t bone = 0; bone < mesh.bones(); bone++)
            place_the_surface(mesh, bone, poses.positions(), poses.normals(), &surfaces[bone]);
        CandidateCrossings candidate;
        candidate.index = group;
        std::fill(crossed.begin(), crossed.end(), 0);
        for (std::size_t a = 0; a < mesh.bones(); a++) {
            const std::span<const std::uint32_t> points = poses.points_of(a);
            if (points.empty())
                continue;
            for (std::size_t b = 0; b < mesh.bones(); b++) {
                if (b == a || surfaces[b].triangles.empty())
                    continue;
                const std::vector<CrossingPoint> one_way =
                    crossings_of_one_side(surfaces[b], poses.positions(), points, reach);
                if (one_way.empty())
                    continue;
                PairCrossings pair;
                pair.a = asset->skeleton.bones[a].name;
                pair.b = asset->skeleton.bones[b].name;
                pair.hits = one_way.size();
                for (const CrossingPoint &one : one_way) {
                    pair.deepest = std::max(pair.deepest, one.depth);
                    pair.total += one.depth;
                    if (one.point < crossed.size() && crossed[one.point] == 0) {
                        crossed[one.point] = 1;
                        candidate.hits += 1;
                    }
                }
                candidate.deepest = std::max(candidate.deepest, pair.deepest);
                candidate.pairs.push_back(std::move(pair));
            }
        }
        std::stable_sort(
            candidate.pairs.begin(), candidate.pairs.end(),
            [](const PairCrossings &left, const PairCrossings &right) { return left.deepest > right.deepest; });
        if (static_cast<long long>(candidate.pairs.size()) > pairs_at_most)
            candidate.pairs.resize(static_cast<std::size_t>(pairs_at_most));
        reading.candidates.push_back(std::move(candidate));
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
        "the crossing: how far the surface of one bone's vertices pokes into another bone's surface at one frame of the"
        " export preview, once per candidate pose the call names. A vertex belongs to the bone its largest skin weight"
        " names, and a pair is directional - A's vertices against B's surface and B's against A's are two pairs - so a"
        " bone never pairs with itself and two sides of one bone never pair at all. A depth is read only to the reach:"
        " past it a vertex reads as zero and is not counted. The answer is one record per candidate in call order - its"
        " index, how many of its vertices stand inside some other bone's surface (each vertex once, however many bones"
        " hold it) and the deepest of those in centimetres, then at most k bone-pair records, deepest first, each with"
        " the two bones, its own hits, its deepest and its mean - and a candidate that crosses nothing still answers its"
        " record. A candidate is a group of turns, a turn a bone name, the axis to turn about in the bone's parent space"
        " and an angle toward the same number a bone key is written at; several turns of one group apply together, and"
        " a group of no turns or a turn of no angle asks for the frame as it stands. Reach and depths are centimetres,"
        " one model unit being 8 of them. It reads the pose the export preview has already simulated at that frame - any"
        " frame the poses of this value cover - steps no world, writes nothing and keeps no answer of its own between"
        " calls. That pose comes out of this layer's table of the preview's settled frames: the first call on this"
        " value in a session walks the whole range it covers once, which is seconds of work on a real project because"
        " that preview's physics is path-dependent, and that walk is the preview's and not this reading's; every later"
        " call on the same value is answered out of the table, and any edit to this value drops the table, so the next"
        " call walks it again; crossings(frame, candidates, reach_cm, k)";
    crossings.params = {
        OperatorParam{
            "frame", false,
            "the frame this call answers: any frame from the one this value's timeline starts on to the last"
            " frame a key of it stands on, and a frame outside that range is refused by name. Left out (or"
            " None), it is the frame this session stands on. The pose answered is the one the export preview"
            " has already simulated there, out of this layer's table of that preview's settled frames: the"
            " first call on this value in a session walks the whole range once (seconds on a real project) and"
            " every edit to this value makes the next call walk it again",
            "", ParamType::Integer},
        OperatorParam{"candidates", false,
                      "the poses to judge beside the frame, as a list of groups: one group is one candidate and holds"
                      " its turns, and one turn is a list of a bone name, an axis of three numbers and an angle in"
                      " radians. Several turns of one group apply together; a group of no turns and a turn of no angle"
                      " both ask for the frame as it stands, so one call can give its own zero point. A bone name this"
                      " model's skeleton does not carry is refused by name, and so is an axis of no length. A call"
                      " carries at most 32 groups and 96 turns over all of them, and a call over either is refused"
                      " rather than cut short",
                      "", ParamType::TurnGroups},
        OperatorParam{"reach_cm", true,
                      "how far a crossing is read, in centimetres: a vertex standing deeper than this inside another"
                      " bone's surface is not counted, and reads as zero rather than as a very deep crossing. It has to"
                      " be given: one model unit is 8 cm, and this reading does not guess the scale",
                      "", ParamType::Number},
        OperatorParam{"k", false,
                      "how many bone-pair records each candidate carries, deepest first; 0 asks for the per-candidate"
                      " aggregates alone. At most 16: a call that names more is refused rather than given a shorter"
                      " answer than it asked for",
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
