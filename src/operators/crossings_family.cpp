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
#include <cmath>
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
//   How many bone-pair records one list may carry. It bounds the answer, never the judgement: the aggregates count every
//   pair the candidate crosses with, and the part pairs are never cut at all.
constexpr long long kPairsAtMost = 16;

//   One row of the answer that stands for one pair of surfaces: the two names its sides carry, the reading the candidate
//   has there now and the one this frame as it stands has. Every difference the answer spells is the difference of those
//   two readings, so a sum is never laid against a sum. Depths are in model units; the answer converts them once, on its
//   way out.
struct NamedCrossings {
    std::string a;
    std::string b;
    CrossingsReading now;
    CrossingsReading before;
};

//   One row of the answer that stands for one ordered pair of the call's own groups: the two positions the groups
//   stand at, and the reading the candidate has there now and the one this frame as it stands has. A group has no name
//   here but the position the caller gave it, which is the only name the caller knows it by.
struct GroupCrossings {
    std::size_t point = 0;
    std::size_t surface = 0;
    CrossingsReading now;
    CrossingsReading before;
};

//   What one group of this call resolved to: how many bones of this skeleton it names, and how many vertices and
//   triangles those bones own - the two sides a crossing is read between. Zero on a side is refused before the call
//   runs, so a group that answers here is one that can be read.
struct GroupSummary {
    std::size_t bones = 0;
    std::size_t points = 0;
    std::size_t triangles = 0;
};

//   One bone a candidate turned that a key written on this frame would not leave where the candidate put it, with the
//   reason this frame gives: a chain this frame's own switch leaves on solves the bone, physics wrote the bone back, or
//   another model holds it. A chain's target is not one of them: the solve reads where that bone stands and never writes
//   it, so a key on it holds.
struct OverwrittenTurn {
    std::string bone;
    const char *why = "";
};

//   One candidate's answer: the index the call gave it, the bone pairs its own turn touched with their hits and their
//   deepest summed one pair at a time - a vertex two pairs both stand inside counts once for each of them, because a
//   pair's own reading is what a later candidate's reading of that pair is laid against - the signed difference of each
//   sum against what this frame reads for the same pairs, those pairs in the order they changed, the same reading summed
//   by part pair instead, and the bones whose turn a key would not hold. A candidate carrying no turn is this frame as it
//   stands, and it alone also answers this frame's own counts, where such a vertex is counted once.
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
    std::string pose_farthest_bone;
    std::vector<NamedCrossings> parts;
    std::vector<OverwrittenTurn> overwritten;
    std::vector<NamedCrossings> pairs;
    std::vector<GroupCrossings> groups;
    bool answers_the_frame = false;
    std::size_t frame_hits = 0;
    double frame_deepest = 0.0;
    std::vector<NamedCrossings> frame_pairs;
};

//   One call's answer about one frame of one model.
struct CrossingAnswer {
    FrameIndex frame = 0;
    std::string model;
    std::string preview;
    double reach_cm = 0.0;
    double min_depth_cm = 0.0;
    long long pairs_at_most = 0;
    std::vector<GroupSummary> groups;
    std::vector<CandidateCrossings> candidates;
};

//   The mean depth of one reading: the depth spread over the points that stand inside, and zero where none does.
double mean_of(const CrossingsReading &reading) {
    return reading.inside_points == 0 ? 0.0 : reading.depth / static_cast<double>(reading.inside_points);
}

NamedCrossings a_row(const std::string &a, const std::string &b, const CrossingsReading &now,
                     const CrossingsReading &before) {
    NamedCrossings row;
    row.a = a;
    row.b = b;
    row.now = now;
    row.before = before;
    return row;
}

//   One bone-pair record as the answer spells it: the two bone names and the two readings of one direction of one pair.
NamedCrossings pair_crossings_of(const ModelAsset &asset, const CrossingsPairRecord &record) {
    return a_row(asset.skeleton.bones[record.a].name, asset.skeleton.bones[record.b].name, record.reading,
                 record.before);
}

//   One part-pair record as the answer spells it: the part the points stand in and the part the surface stands in, each
//   named by the asset's own grouping.
NamedCrossings part_crossings_of(const CrossingsGeometry &geometry, const CrossingsPartPair &row) {
    const auto name_of = [&geometry](std::uint32_t part) {
        return part < geometry.part_names.size() ? geometry.part_names[part] : std::string(kUnframedPart);
    };
    return a_row(name_of(row.point), name_of(row.surface), row.now, row.before);
}

//   The order a list of rows is cut in: what changed most first, because the reach bounds every depth and a deep loss
//   reads the same in every pair it stands in. A frame's own rows all changed by nothing, so their order is the crossing
//   itself: the deepest, then the most points.
template <class Row> void the_most_changed_first(std::vector<Row> *rows) {
    std::stable_sort(rows->begin(), rows->end(), [](const Row &left, const Row &right) {
        const float left_change = std::fabs(left.now.deepest - left.before.deepest);
        const float right_change = std::fabs(right.now.deepest - right.before.deepest);
        if (left_change != right_change)
            return left_change > right_change;
        if (left.now.deepest != right.now.deepest)
            return left.now.deepest > right.now.deepest;
        return left.now.inside_points > right.now.inside_points;
    });
}

void keep_the_most_changed(std::vector<NamedCrossings> *rows, long long at_most) {
    the_most_changed_first(rows);
    if (static_cast<long long>(rows->size()) > at_most)
        rows->resize(static_cast<std::size_t>(at_most));
}

//   This frame's own directions: every pair that reads a crossing in the frame as it stands, each laid against itself so
//   that its own difference is zero.
std::vector<CrossingsPairRecord> the_frames_directions(const CrossingsFixture &fixture) {
    std::vector<CrossingsPairRecord> pairs;
    for (const CrossingsNearPair &near : fixture.near_pairs) {
        if (near.a_to_b.inside_points != 0)
            pairs.push_back(CrossingsPairRecord{near.a, near.b, near.a_to_b, near.a_to_b});
        if (near.b_to_a.inside_points != 0)
            pairs.push_back(CrossingsPairRecord{near.b, near.a, near.b_to_a, near.b_to_a});
    }
    return pairs;
}

std::vector<NamedCrossings> the_named_rows(const ModelAsset &asset, const std::vector<CrossingsPairRecord> &pairs) {
    std::vector<NamedCrossings> rows;
    rows.reserve(pairs.size());
    for (const CrossingsPairRecord &record : pairs)
        rows.push_back(pair_crossings_of(asset, record));
    return rows;
}

//   The group pairs a list of bone-pair records falls in: every direction is folded under the two groups its two bones
//   stand in, so a group pair answers what every direction inside it answered, added up.
std::vector<GroupCrossings> the_group_rows(const std::vector<CrossingsPairRecord> &pairs,
                                           const std::vector<int> &bone_group) {
    std::vector<GroupCrossings> rows;
    for (const CrossingsPairRecord &record : pairs) {
        const std::size_t a = static_cast<std::size_t>(record.a);
        const std::size_t b = static_cast<std::size_t>(record.b);
        if (a >= bone_group.size() || b >= bone_group.size())
            continue;
        const int from = bone_group[a], to = bone_group[b];
        if (from < 0 || to < 0 || from == to)
            continue;
        GroupCrossings *row = nullptr;
        for (GroupCrossings &held : rows) {
            if (held.point == static_cast<std::size_t>(from) && held.surface == static_cast<std::size_t>(to)) {
                row = &held;
                break;
            }
        }
        if (row == nullptr) {
            rows.push_back(GroupCrossings{static_cast<std::size_t>(from), static_cast<std::size_t>(to), {}, {}});
            row = &rows.back();
        }
        row->now.inside_points += record.reading.inside_points;
        row->now.depth += record.reading.depth;
        row->now.deepest = std::max(row->now.deepest, record.reading.deepest);
        row->now.push = row->now.push + record.reading.push;
        row->now.at = row->now.at + record.reading.at;
        row->before.inside_points += record.before.inside_points;
        row->before.depth += record.before.depth;
        row->before.deepest = std::max(row->before.deepest, record.before.deepest);
        row->before.push = row->before.push + record.before.push;
        row->before.at = row->before.at + record.before.at;
    }
    return rows;
}

//   The groups a call names, resolved onto this model: the group each bone stands in (-1 for a bone in none) and what
//   each group carries. A name the skeleton does not have, a bone two groups both name, and a group whose bones carry no
//   vertex or no triangle are refused by name: a group the call cannot read is not a group that reads nothing.
struct TheGroupsOfOneCall {
    std::vector<int> bone_group;
    std::vector<GroupSummary> summary;
    std::string refusal;
};

TheGroupsOfOneCall the_groups_this_call_names(const TextGroups &named, const ModelAsset &asset,
                                              const CrossingsGeometry &geometry) {
    TheGroupsOfOneCall out;
    const std::size_t groups = named.groups;
    if (groups < 2) {
        out.refusal = TextBuilder()
                          .literal("crossings: refusing: --groups is read between two different groups, so a call"
                                   " names at least two of them (got ")
                          .integer(static_cast<long long>(groups))
                          .literal("); nothing was done")
                          .take();
        return out;
    }
    out.bone_group.assign(asset.skeleton.bones.size(), -1);
    out.summary.assign(groups, GroupSummary{});
    for (std::size_t group = 0; group < groups; group++) {
        GroupSummary &summary = out.summary[group];
        for (std::size_t at = named.begin_of(group); at < named.end_of(group); at++) {
            const std::string_view name = named.names[at];
            const BoneIndex bone = asset.skeleton.find(std::string(name));
            if (bone < 0) {
                out.refusal = TextBuilder()
                                  .literal("crossings: refusing: --groups names '")
                                  .literal(name)
                                  .literal("' in group ")
                                  .integer(static_cast<long long>(group + 1))
                                  .literal(", and this model's skeleton carries no bone of that name; nothing was done")
                                  .take();
                return out;
            }
            const std::size_t index = static_cast<std::size_t>(bone);
            if (out.bone_group[index] == static_cast<int>(group))
                continue;
            if (out.bone_group[index] >= 0) {
                out.refusal = TextBuilder()
                                  .literal("crossings: refusing: --groups names '")
                                  .literal(name)
                                  .literal("' in group ")
                                  .integer(static_cast<long long>(out.bone_group[index] + 1))
                                  .literal(" and again in group ")
                                  .integer(static_cast<long long>(group + 1))
                                  .literal(", and a bone stands in one group or in none; nothing was done")
                                  .take();
                return out;
            }
            out.bone_group[index] = static_cast<int>(group);
            summary.bones += 1;
            summary.points += geometry.solids[index].dominant_vertices.size();
            summary.triangles += geometry.solids[index].triangles.count;
        }
        if (summary.points == 0) {
            out.refusal = TextBuilder()
                              .literal("crossings: refusing: --groups names no bone of group ")
                              .integer(static_cast<long long>(group + 1))
                              .literal(" that carries a vertex of this model's surface, so this group can never stand"
                                       " where a crossing is read; nothing was done")
                              .take();
            return out;
        }
        if (summary.triangles == 0) {
            out.refusal = TextBuilder()
                              .literal("crossings: refusing: --groups names no bone of group ")
                              .integer(static_cast<long long>(group + 1))
                              .literal(" that carries a triangle of this model's surface, so this group can never be"
                                       " the surface a crossing is read against; nothing was done")
                              .take();
            return out;
        }
    }
    return out;
}

//   One vector a row carries, as the mean over the points the row counts: the sums are laid over those points in model
//   units, so the division and the conversion to centimetres happen here and nowhere else. A row that counts no point
//   answers a zero vector, which is the only direction a crossing that is not there can have.
void write_a_vector(OperatorData data, const char *name, const Vec3 &sum, std::uint32_t inside_points) {
    const double scale = inside_points == 0 ? 0.0 : kCentimetresPerModelUnit / static_cast<double>(inside_points);
    data.key(name).begin_array();
    data.number(sum.x * scale).number(sum.y * scale).number(sum.z * scale);
    data.end_array();
}

//   The reading every row spells: the three numbers this row answers now, the three its difference against this frame
//   answers, then the two directions the crossing leaves behind - the mean way out of the surface the points stand in,
//   and the mean place those points stand at, both in centimetres.
void write_a_reading(OperatorData data, const CrossingsReading &now, const CrossingsReading &before) {
    data.key("hits").integer(static_cast<long long>(now.inside_points));
    data.key("deepest_cm").number(centimetres_of(now.deepest));
    data.key("mean_cm").number(centimetres_of(mean_of(now)));
    data.key("delta_hits")
        .integer(static_cast<long long>(now.inside_points) - static_cast<long long>(before.inside_points));
    data.key("delta_deepest_cm").number(centimetres_of(now.deepest - before.deepest));
    data.key("delta_mean_cm").number(centimetres_of(mean_of(now) - mean_of(before)));
    write_a_vector(data, "push_cm", now.push, now.inside_points);
    write_a_vector(data, "at_cm", now.at, now.inside_points);
}

//   One list of named rows as the answer spells it: the two names one side of a row carries, then the reading.
void write_rows(OperatorData data, const char *name, const char *first, const char *second,
                const std::vector<NamedCrossings> &rows) {
    data.key(name).begin_array();
    for (const NamedCrossings &row : rows) {
        data.begin_object();
        data.key(first).text(row.a);
        data.key(second).text(row.b);
        write_a_reading(data, row.now, row.before);
        data.end_object();
    }
    data.end_array();
}

//   One list of group rows as the answer spells it: the two positions the groups stand at in the call's own list, then
//   the reading. A pair of groups is read in one direction only where the points of one stand inside the other, so the
//   same two positions can carry two rows, one for each way.
void write_group_rows(OperatorData data, const std::vector<GroupCrossings> &rows) {
    data.key("groups").begin_array();
    for (const GroupCrossings &row : rows) {
        data.begin_object();
        data.key("point").integer(static_cast<long long>(row.point));
        data.key("surface").integer(static_cast<long long>(row.surface));
        write_a_reading(data, row.now, row.before);
        data.end_object();
    }
    data.end_array();
}

void write_crossings_data(OperatorData data, const CrossingAnswer &reading) {
    data.key("frame").integer(static_cast<long long>(reading.frame));
    data.key("model").text(reading.model);
    data.key("preview").text(reading.preview);
    data.key("reach_cm").number(reading.reach_cm);
    data.key("min_depth_cm").number(reading.min_depth_cm);
    data.key("k").integer(reading.pairs_at_most);
    if (!reading.groups.empty()) {
        data.key("groups").begin_array();
        for (const GroupSummary &group : reading.groups) {
            data.begin_object();
            data.key("bones").integer(static_cast<long long>(group.bones));
            data.key("points").integer(static_cast<long long>(group.points));
            data.key("triangles").integer(static_cast<long long>(group.triangles));
            data.end_object();
        }
        data.end_array();
    }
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
        data.key("pose_farthest_cm").number(centimetres_of(candidate.pose.farthest));
        data.key("pose_mean_travel_cm").number(centimetres_of(candidate.pose.mean_travel));
        data.key("pose_travelled_bones").integer(static_cast<long long>(candidate.pose.travelled_bones));
        data.key("pose_farthest_bone").text(candidate.pose_farthest_bone);
        if (!candidate.groups.empty())
            write_group_rows(data, candidate.groups);
        write_rows(data, "parts", "point", "surface", candidate.parts);
        data.key("overwritten").begin_array();
        for (const OverwrittenTurn &turn : candidate.overwritten) {
            data.begin_object();
            data.key("bone").text(turn.bone);
            data.key("why").text(turn.why);
            data.end_object();
        }
        data.end_array();
        write_rows(data, "pairs", "a", "b", candidate.pairs);
        if (candidate.answers_the_frame) {
            data.key("frame_hits").integer(static_cast<long long>(candidate.frame_hits));
            data.key("frame_deepest_cm").number(centimetres_of(candidate.frame_deepest));
            write_rows(data, "frame_pairs", "a", "b", candidate.frame_pairs);
        }
        data.end_object();
    }
    data.end_array();
}

//   The reach a call reads at: the one it names, else the default.
double reach_of(const Params &params) {
    return param_named(params, "reach_cm") ? param_number(params, "reach_cm") : kDefaultReachCm;
}

//   The floor a call reads at: the one it names, which every call has to name, because the band a crossing stands in is
//   the reading and its scale belongs to the crossing the caller chases.
double min_depth_of(const Params &params) { return param_number(params, "min_depth_cm"); }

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

//   The turns of one candidate a key written on this frame would not leave where the candidate put it: an enabled IK
//   chain solves its links and ends on its target, physics wrote its bones back, and another model holds the bones that
//   hang. Every one of those is this frame's own fact, so the same bone can hold at another frame.
std::vector<OverwrittenTurn> the_turns_that_do_not_hold(const ModelAsset &asset,
                                                        const std::vector<CrossingsDependency> &deps,
                                                        const std::vector<CrossingsTurn> &turns) {
    std::vector<OverwrittenTurn> out;
    for (const CrossingsTurn &turn : turns) {
        if (turn.bone < 0)
            continue;
        const std::size_t bone = static_cast<std::size_t>(turn.bone);
        if (bone >= deps.size() || bone >= asset.skeleton.bones.size())
            continue;
        const CrossingsDependency &dep = deps[bone];
        if (dep.ik_link)
            out.push_back(OverwrittenTurn{asset.skeleton.bones[bone].name, "ik_link"});
        if (dep.physics)
            out.push_back(OverwrittenTurn{asset.skeleton.bones[bone].name, "physics"});
        if (dep.hangs)
            out.push_back(OverwrittenTurn{asset.skeleton.bones[bone].name, "external_parent"});
    }
    return out;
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
    CrossingAnswer reading;
    reading.frame = frame;
    reading.model = model_identity_cell(edit, model);
    reading.preview = view.preview();
    reading.reach_cm = reach_cm;
    reading.min_depth_cm = min_depth_cm;
    reading.pairs_at_most = pairs_at_most;
    const CrossingsGeometry &geometry = crossings_geometry_of(*asset);
    const double reach = model_units_of(reach_cm);
    const double min_depth = model_units_of(min_depth_cm);
    //   The groups this call reads: naming them narrows every reading below - the frame's own, every candidate's, and
    //   the pairs the pair table holds - to the pairs between them, which is what buys a reach deep enough to see a
    //   limb buried inside another surface. No groups reads every pair, the whole model against itself.
    const TextGroups *named_groups = param_text_groups(params, "groups");
    std::vector<int> bone_group;
    if (named_groups != nullptr && named_groups->groups != 0) {
        TheGroupsOfOneCall resolved = the_groups_this_call_names(*named_groups, *asset, geometry);
        if (!resolved.refusal.empty()) {
            answer.refuse(TextBuilder().literal(resolved.refusal));
            return answer;
        }
        bone_group = std::move(resolved.bone_group);
        reading.groups = std::move(resolved.summary);
    }
    const PoseGroups *candidates = param_pose_groups(params, "candidates");
    const std::size_t groups = candidates == nullptr ? 0 : candidates->groups;
    if (groups != 0) {
        TheCandidatesOfOneFrame poses(edit, view, frame, model, *asset, derived_store().pose_table.row_at(frame));
        std::string refusal;
        if (!poses.settle(*settled.poses, &refusal)) {
            answer.refuse(
                TextBuilder().literal(op).literal(": refusing: ").literal(refusal).literal("; nothing was done"));
            return answer;
        }
        //   A candidate's turns are read against this frame as well as this skeleton: a turn that asks for the rotation
        //   the frame already reads is not a turn, so a caller handing over the pose it is about to write still gets the
        //   frame's own reading for the candidate that changes nothing.
        std::vector<std::vector<CrossingsTurn>> turns(groups);
        for (std::size_t group = 0; group < groups; group++) {
            CrossingsCandidate wanted = poses.turns_of(*candidates, group);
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
        //   The frame's skin is laid once per call: every candidate is a rigid move of these points, and the frame's own
        //   reading is read off them as they stand, whenever a candidate asks for it.
        std::vector<Vec3> points;
        std::vector<Vec3> normals;
        skin_vertices(geometry.skin, poses.settled().bone_matrix, poses.settled().morph_weights, points, normals);
        CrossingsFixture fixture;
        prepare_crossings_frame(geometry, points, poses.settled().bone_matrix, bone_group, &fixture);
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
                              static_cast<float>(reach) + 2.0f * widest, bone_group, &fixture);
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
            if (costs[group].farthest_bone >= 0 &&
                static_cast<std::size_t>(costs[group].farthest_bone) < asset->skeleton.bones.size())
                candidate.pose_farthest_bone =
                    asset->skeleton.bones[static_cast<std::size_t>(costs[group].farthest_bone)].name;
            candidate.pairs_touched = outcome.pairs_touched;
            candidate.touched_hits = outcome.touched_hits;
            candidate.touched_deepest = outcome.touched_deepest;
            candidate.delta_hits = outcome.delta_hits;
            candidate.delta_depth = outcome.delta_depth;
            if (bone_group.empty()) {
                candidate.parts.reserve(outcome.parts.size());
                for (const CrossingsPartPair &row : outcome.parts)
                    candidate.parts.push_back(part_crossings_of(geometry, row));
            } else {
                candidate.groups = the_group_rows(outcome.pairs, bone_group);
            }
            candidate.overwritten = the_turns_that_do_not_hold(*asset, poses.dependencies(), turns[group]);
            candidate.pairs.reserve(outcome.pairs.size());
            for (const CrossingsPairRecord &record : outcome.pairs)
                candidate.pairs.push_back(pair_crossings_of(*asset, record));
            keep_the_most_changed(&candidate.pairs, pairs_at_most);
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
                const std::vector<CrossingsPairRecord> frames_directions = the_frames_directions(fixture);
                candidate.frame_pairs = the_named_rows(*asset, frames_directions);
                keep_the_most_changed(&candidate.frame_pairs, pairs_at_most);
                if (bone_group.empty()) {
                    for (const CrossingsPartPair &row : the_frames_parts(fixture, geometry))
                        candidate.parts.push_back(part_crossings_of(geometry, row));
                } else {
                    candidate.groups = the_group_rows(frames_directions, bone_group);
                }
            }
            the_most_changed_first(&candidate.parts);
            the_most_changed_first(&candidate.groups);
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
        "the crossing one candidate pose leaves at one frame of the export preview. A crossing is read "
        "between two bones, as two directions (A's vertices against B's surface, and the reverse); a vertex "
        "belongs to the bone its largest weight names, so a bone never pairs with itself. A depth counts "
        "only inside (min_depth_cm, reach_cm): deeper reads zero, shallower does not count. Naming groups "
        "reads only the pairs between them, which is what makes a deep reach affordable; without groups, 2 "
        "cm is what a whole-model read buys. Candidates compare poses; {} is the frame as it stands and the "
        "only shape that answers frame_hits, frame_deepest_cm and frame_pairs. Each candidate answers its "
        "pairs touched, its hits and depths, the pose it cost, the same crossing by group pair (by part pair "
        "without groups), the bones a key would not hold, and at most k bone pairs; every row also carries "
        "push_cm, the mean way out of the surface, and at_cm, the mean place the points stand at. Reach, "
        "depths and both directions are centimetres, a model unit being 8. It writes nothing; the first call "
        "walks the preview's world once. crossings(frame, candidates, reach_cm, groups, min_depth_cm, k)";
    crossings.params = {
        OperatorParam{"frame", false,
                      "the frame to answer: any frame the value's keys cover, else refused by name; left out, the "
                      "frame this session stands on. The first call per value pays the world walk over the whole range",
                      "", ParamType::Integer},
        OperatorParam{
            "candidates", false,
            "one entry per candidate: a dict of bone name to the x,y,z,w rotation a key on that bone carries, "
            "e.g. candidates=[{\"foot\": [0, 0, 0, 1]}, {}]. A bone already reading that rotation is not a "
            "turn; {} is the frame as it stands. At most 32 entries, 96 turns",
            "", ParamType::PoseGroups},
        OperatorParam{"reach_cm", false,
                      "how deep a crossing is read, in centimetres: deeper reads zero, so a crossing buried deeper "
                      "than this is invisible - read at or past the depth you chase. 2 is what a whole-model call "
                      "affords; name groups to buy a deep reach",
                      "", ParamType::Number},
        OperatorParam{"groups", false,
                      "the bone groups this call reads, e.g. groups=[[\"arm\"], [\"torso\", \"chest\"]]: a crossing "
                      "is read only between two bones of two different groups. An unknown bone, a bone in two groups, "
                      "and a group with no vertex or triangle are refused. At most 8 groups, 128 names",
                      "", ParamType::TextGroups},
        OperatorParam{"min_depth_cm", true,
                      "how shallow a crossing still counts, in centimetres: the band a crossing stands in is "
                      "(min_depth_cm, reach_cm), so shallow contacts do not count and \"no crossing left\" becomes a "
                      "pose a call can reach. No default: 0 is every seam. Must be below reach_cm",
                      "", ParamType::Number},
        OperatorParam{"k", false,
                      "how many bone-pair records each pair list carries, the one that changed most first. 0, the "
                      "default, keeps the sums alone; group and part pairs are never cut. At most 16, refused rather "
                      "than given a shorter answer",
                      "", ParamType::Integer},
    };
    crossings.rules_of_call = the_call_this_names;
    crossings.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        CrossingAnswer shape;
        shape.groups.push_back(GroupSummary{});
        CandidateCrossings turning;
        turning.parts.push_back(NamedCrossings{});
        turning.groups.push_back(GroupCrossings{});
        turning.overwritten.push_back(OverwrittenTurn{});
        turning.pairs.push_back(NamedCrossings{});
        shape.candidates.push_back(std::move(turning));
        CandidateCrossings asking;
        asking.parts.push_back(NamedCrossings{});
        asking.groups.push_back(GroupCrossings{});
        asking.answers_the_frame = true;
        asking.frame_pairs.push_back(NamedCrossings{});
        shape.candidates.push_back(std::move(asking));
        write_crossings_data(data, shape);
    };
    add_operator(crossings);
}

}
}
