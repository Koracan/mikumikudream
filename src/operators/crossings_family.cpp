module;
#include "core/project_value.h"
#include "core/gesture_override.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"
#include "operators/bind.inc"

#include <algorithm>
#include <cstddef>
#include <cmath>
#include <span>
#include <string>
#include <utility>
#include <vector>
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

//   The one conversion between the units the caller reads and the units the geometry is computed in. A model unit is a
//   fixed length of about eight centimetres, and every centimetre this operator touches - the reach coming in, every
//   depth going out - is this line.
constexpr double kCentimetresPerModelUnit = 8.0;

double centimetres_of(double model_units) { return model_units * kCentimetresPerModelUnit; }
double model_units_of(double centimetres) { return centimetres / kCentimetresPerModelUnit; }

constexpr double kDefaultReachCm = 2.0;
//   How many bone-pair records one list may carry. It bounds the answer, never the judgement: the aggregates count every
//   pair the candidate crosses with, and the group pairs are never cut at all.
constexpr long long kPairsAtMost = 16;

//   One row of the answer that stands for one ordered pair of the call's own groups: the two positions the groups
//   stand at, and the reading the candidate has there now and the one this frame as it stands has. A group has no name
//   here but the position the caller gave it, which is the only name the caller knows it by.
struct GroupCrossings {
    std::size_t point = 0;
    std::size_t surface = 0;
    CrossingsReading reading;
    CrossingsReading before;
};

//   The order a list of rows is cut in: what changed most first, because the reach bounds every depth and a deep loss
//   reads the same in every pair it stands in. A frame's own rows all changed by nothing, so their order is the crossing
//   itself: the deepest, then the most points.
template <class Row> void the_most_changed_first(std::vector<Row> *rows) {
    std::stable_sort(rows->begin(), rows->end(), [](const Row &left, const Row &right) {
        const float left_change = std::fabs(left.reading.deepest - left.before.deepest);
        const float right_change = std::fabs(right.reading.deepest - right.before.deepest);
        if (left_change != right_change)
            return left_change > right_change;
        if (left.reading.deepest != right.reading.deepest)
            return left.reading.deepest > right.reading.deepest;
        return left.reading.inside_points > right.reading.inside_points;
    });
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
        row->reading.inside_points += record.reading.inside_points;
        row->reading.deepest = std::max(row->reading.deepest, record.reading.deepest);
        row->reading.push = row->reading.push + record.reading.push;
        row->before.inside_points += record.before.inside_points;
        row->before.deepest = std::max(row->before.deepest, record.before.deepest);
    }
    return rows;
}

//   The groups a call names, resolved onto this model: the group each bone stands in (-1 for a bone in none) and what
//   each group carries. A name the skeleton does not have, a bone two groups both name, and a group whose bones carry no
//   vertex or no triangle are refused by name: a group the call cannot read is not a group that reads nothing.
struct TheGroupsOfOneCall {
    std::vector<int> bone_group;
    std::string refusal;
};

TheGroupsOfOneCall the_groups_this_call_names(const TextGroups &named, const ModelAsset &asset,
                                              const CrossingsGeometry &geometry) {
    const OperatorId op = operators::op::crossings::operator_id;
    TheGroupsOfOneCall out;
    const std::size_t groups = named.groups;
    if (groups < 2) {
        out.refusal = TextBuilder()
                          .literal(name_of(op))
                          .literal(": refusing: groups is read between two different groups, so a call"
                                   " names at least two of them (got ")
                          .integer(static_cast<long long>(groups))
                          .literal("); nothing was done")
                          .take();
        return out;
    }
    out.bone_group.assign(asset.skeleton.bones.size(), -1);
    for (std::size_t group = 0; group < groups; group++) {
        std::size_t points = 0;
        std::size_t triangles = 0;
        for (std::size_t at = named.begin_of(group); at < named.end_of(group); at++) {
            const std::string_view name = named.names[at];
            const BoneIndex bone = asset.skeleton.find(std::string(name));
            if (bone < 0) {
                out.refusal = TextBuilder()
                                  .literal(name_of(op))
                                  .literal(": refusing: groups names '")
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
                                  .literal(name_of(op))
                                  .literal(": refusing: groups names '")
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
            points += geometry.solids[index].dominant_vertices.size();
            triangles += geometry.solids[index].triangles.count;
        }
        if (points == 0) {
            out.refusal = TextBuilder()
                              .literal(name_of(op))
                              .literal(": refusing: groups names no bone of group ")
                              .integer(static_cast<long long>(group + 1))
                              .literal(" that carries a vertex of this model's surface, so this group can never stand"
                                       " where a crossing is read; nothing was done")
                              .take();
            return out;
        }
        if (triangles == 0) {
            out.refusal = TextBuilder()
                              .literal(name_of(op))
                              .literal(": refusing: groups names no bone of group ")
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

//   The reading every row spells: the hits and the deepest this row answers now, the signed difference of its hits
//   against this frame, and the one direction the crossing leaves behind - the mean way out of the surface the points
//   stand in, in centimetres.
void write_a_reading(OperatorData data, const CrossingsReading &now, const CrossingsReading &before) {
    data.key("hits").integer(static_cast<long long>(now.inside_points));
    data.key("deepest_cm").number(centimetres_of(now.deepest));
    data.key("delta_hits")
        .integer(static_cast<long long>(now.inside_points) - static_cast<long long>(before.inside_points));
    write_a_vector(data, "push_cm", now.push, now.inside_points);
}

//   One list of group rows as the answer spells it: the two positions the groups stand at in the call's own list, then
//   the reading. A pair of groups is read in one direction only where the points of one stand inside the other, so the
//   same two positions can carry two rows, one for each way.
void write_group_rows(OperatorData data, const std::vector<GroupCrossings> &rows) {
    data.key("groups").begin_array();
    for (const GroupCrossings &row : data.each(rows)) {
        data.begin_object();
        data.key("point").integer(static_cast<long long>(row.point));
        data.key("surface").integer(static_cast<long long>(row.surface));
        write_a_reading(data, row.reading, row.before);
        data.end_object();
    }
    data.end_array();
}

void write_candidate(OperatorData data, std::span<const Bone> bones, const CrossingsCandidateReading &candidate,
                     const CrossingsPoseCost &pose, const std::vector<GroupCrossings> &groups,
                     const std::vector<CrossingsTurn> &turns, std::span<const CrossingsDependency> deps,
                     const CrossingsFrameReading *frame) {
    auto name = [bones](BoneIndex index) -> std::string_view {
        if (index < 0 || static_cast<std::size_t>(index) >= bones.size())
            return {};
        return bones[static_cast<std::size_t>(index)].name;
    };
    data.begin_object();
    data.key("pairs_touched").integer(static_cast<long long>(candidate.pairs_touched));
    data.key("touched_hits").integer(static_cast<long long>(candidate.touched_hits));
    data.key("touched_deepest_cm").number(centimetres_of(candidate.touched_deepest));
    data.key("delta_hits").integer(candidate.delta_hits);
    data.key("delta_depth").number(centimetres_of(candidate.delta_depth));
    data.key("pose_max_degrees").number(pose.max_degrees);
    data.key("pose_mean_degrees").number(pose.mean_degrees);
    data.key("pose_bones_turned").integer(static_cast<long long>(pose.turned_bones));
    data.key("pose_worst_bone").text(name(pose.worst_bone));
    data.key("pose_farthest_cm").number(centimetres_of(pose.farthest));
    data.key("pose_mean_travel_cm").number(centimetres_of(pose.mean_travel));
    data.key("pose_travelled_bones").integer(static_cast<long long>(pose.travelled_bones));
    data.key("pose_farthest_bone").text(name(pose.farthest_bone));
    write_group_rows(data, groups);
    data.key("overwritten").begin_array();
    auto overwritten = [data](std::string_view bone, std::string_view why) {
        data.begin_object();
        data.key("bone").text(bone);
        data.key("why").text(why);
        data.end_object();
    };
    if (data.declaring())
        overwritten({}, {});
    for (const auto &turn : turns) {
        const auto bone = static_cast<std::size_t>(turn.bone);
        if (bone >= deps.size() || bone >= bones.size())
            continue;
        if (deps[bone].ik_link)
            overwritten(bones[bone].name, "ik_link");
        if (deps[bone].physics)
            overwritten(bones[bone].name, "physics");
        if (deps[bone].hangs)
            overwritten(bones[bone].name, "external_parent");
    }
    data.end_array();
    data.key("pairs").begin_array();
    for (const auto &pair : data.each(candidate.pairs)) {
        data.begin_object();
        data.key("a").text(name(pair.a));
        data.key("b").text(name(pair.b));
        write_a_reading(data, pair.reading, pair.before);
        data.end_object();
    }
    data.end_array();
    data.key("frame_hits").nullable(frame != nullptr).integer(frame ? frame->hits : 0);
    data.key("frame_deepest_cm").nullable(frame != nullptr).number(frame ? centimetres_of(frame->deepest) : 0);
    data.end_object();
}

void declare_crossings_data(io::DataSink &sink) {
    sink.begin_array();
    write_candidate(OperatorData(sink), {}, {}, {}, {}, {}, {}, nullptr);
    sink.end_array();
}

//   The reach a call reads at: the one it names, else the default.
double reach_of(const op::crossings &args) { return args.reach_cm.value_or(kDefaultReachCm); }

//   The cells a call brings that are judged before it runs: a reach is a distance, the floor is a depth inside it and a
//   k is a count, and a value outside its own range is refused by name. The floor is judged against the reach too: a
//   band with nothing in it answers zero for every candidate and would read as "no crossing".
std::string the_call_this_names(const op::crossings &args) {
    const OperatorId op = args.operator_id;
    const double reach_cm = reach_of(args);
    if (!(reach_cm > 0.0))
        return TextBuilder()
            .literal(name_of(op))
            .literal(": refusing: reach_cm is the distance past which a depth reads as zero, so it has to be"
                     " greater than zero (got ")
            .number(reach_cm)
            .literal("); nothing was done")
            .take();
    const double min_depth_cm = *args.min_depth_cm;
    if (!(min_depth_cm >= 0.0))
        return TextBuilder()
            .literal(name_of(op))
            .literal(": refusing: min_depth_cm is the depth below which a point does not read as a"
                     " crossing, so it is not negative (got ")
            .number(min_depth_cm)
            .literal("); nothing was done")
            .take();
    if (!(min_depth_cm < reach_cm))
        return TextBuilder()
            .literal(name_of(op))
            .literal(": refusing: min_depth_cm is the depth below which a point does not read as a"
                     " crossing and reach_cm is the depth at or past which it reads as zero, so the band a"
                     " crossing stands in holds nothing (min_depth_cm ")
            .number(min_depth_cm)
            .literal(" against reach_cm ")
            .number(reach_cm)
            .literal("); nothing was done")
            .take();
    const long long pairs_at_most = args.k.value_or(0);
    if (pairs_at_most < 0)
        return TextBuilder()
            .literal(name_of(op))
            .literal(": refusing: k is how many bone-pair records one pair list carries, so it is not"
                     " negative (got ")
            .integer(pairs_at_most)
            .literal("); nothing was done")
            .take();
    if (pairs_at_most > kPairsAtMost)
        return TextBuilder()
            .literal(name_of(op))
            .literal(": refusing: k carries at most ")
            .integer(kPairsAtMost)
            .literal(" bone-pair records per list (got ")
            .integer(pairs_at_most)
            .literal("); nothing was done")
            .take();
    if (args.groups &&
        !bounded_groups(args.groups->ends, args.groups->groups, args.groups->count, args.groups->names.size(), false))
        return TextBuilder()
            .literal(name_of(op))
            .literal(": refusing: groups has invalid bounds; nothing was done")
            .take();
    if (args.candidates && !bounded_groups(args.candidates->ends, args.candidates->groups, args.candidates->count,
                                           args.candidates->turns.size(), true))
        return TextBuilder()
            .literal(name_of(op))
            .literal(": refusing: candidates has invalid bounds; nothing was done")
            .take();
    return {};
}

Verdict crossings_of_one_frame(const op::crossings &args, OperatorData data, const EditData &edit,
                               const session::View &view, const session::EditStack &) {
    const OperatorId op = args.operator_id;
    Verdict answer;
    if (const std::string preview_refusal = the_export_rule_refusal(op, view); !preview_refusal.empty()) {
        answer.refuse(preview_refusal);
        return answer;
    }
    const long long asked = *args.frame;
    const SettledFramePose settled = the_settled_pose_of_a_frame(edit, view, asked);
    if (settled.poses == nullptr) {
        answer.refuse(TextBuilder()
                          .literal(name_of(op))
                          .literal(": refusing: ")
                          .literal(settled.refusal)
                          .literal("; nothing was done"));
        return answer;
    }
    const FrameIndex frame = static_cast<FrameIndex>(asked);
    const std::size_t model = current_model(edit, view).index;
    bind_assets(edit);
    const ModelAsset *asset = asset_of(edit, model);
    if (asset == nullptr) {
        answer.refuse(TextBuilder()
                          .literal(name_of(op))
                          .literal(": refusing: the model this session stands on names no file this session parsed,"
                                   " so there is no surface to judge; nothing was done"));
        return answer;
    }
    const double reach_cm = reach_of(args);
    const double min_depth_cm = *args.min_depth_cm;
    const long long pairs_at_most = args.k.value_or(0);
    const CrossingsGeometry &geometry = crossings_geometry_of(*asset);
    const double reach = model_units_of(reach_cm);
    const double min_depth = model_units_of(min_depth_cm);
    //   The groups this call reads: naming them narrows every reading below - the frame's own, every candidate's, and
    //   the pairs the pair table holds - to the pairs between them, which is what buys a reach deep enough to see a
    //   limb buried inside another surface. No groups reads every pair, the whole model against itself.
    const TextGroups *named_groups = args.groups ? &*args.groups : nullptr;
    std::vector<int> bone_group;
    if (named_groups != nullptr && named_groups->groups != 0) {
        TheGroupsOfOneCall resolved = the_groups_this_call_names(*named_groups, *asset, geometry);
        if (!resolved.refusal.empty()) {
            answer.refuse(TextBuilder().literal(resolved.refusal));
            return answer;
        }
        bone_group = std::move(resolved.bone_group);
    }
    const PoseGroups *candidates = args.candidates ? &*args.candidates : nullptr;
    const std::size_t groups = candidates == nullptr ? 0 : candidates->groups;
    if (groups != 0) {
        TheCandidatesOfOneFrame poses(edit, view, frame, model, *asset,
                                      settled.output == nullptr
                                          ? std::span<const WorldWrittenRow>{}
                                          : std::span<const WorldWrittenRow>(settled.output->written_back));
        std::string refusal;
        if (!poses.settle(*settled.poses, &refusal)) {
            answer.refuse(TextBuilder()
                              .literal(name_of(op))
                              .literal(": refusing: ")
                              .literal(refusal)
                              .literal("; nothing was done"));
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
                                  .literal(name_of(op))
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
                answer.refuse(TextBuilder()
                                  .literal(name_of(op))
                                  .literal(": refusing: ")
                                  .literal(refusal)
                                  .literal("; nothing was done"));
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
        data.begin_array();
        for (std::size_t group = 0; group < groups; group++) {
            CrossingsCandidateReading outcome;
            measure_candidate(fixture, geometry, deltas[group], static_cast<float>(reach),
                              static_cast<float>(min_depth), &outcome);
            //   A candidate of no turns is the frame as it stands, and asking it is how the frame's own reading is asked
            //   for; an empty list of candidates is no candidates at all and asks nothing.
            if (turns[group].empty()) {
                if (!the_frame_was_asked) {
                    frames_own = read_the_frame(fixture, geometry);
                    the_frame_was_asked = true;
                }
                outcome.pairs = the_frames_directions(fixture);
            }
            std::vector<GroupCrossings> grouped;
            if (!bone_group.empty()) {
                grouped = the_group_rows(outcome.pairs, bone_group);
                the_most_changed_first(&grouped);
            }
            if (pairs_at_most != 0)
                the_most_changed_first(&outcome.pairs);
            if (outcome.pairs.size() > static_cast<std::size_t>(pairs_at_most))
                outcome.pairs.resize(static_cast<std::size_t>(pairs_at_most));
            write_candidate(data, asset->skeleton.bones, outcome, costs[group], grouped, turns[group],
                            poses.dependencies(), turns[group].empty() ? &frames_own : nullptr);
        }
    } else {
        data.begin_array();
    }
    data.end_array();
    return answer;
}

}

MMDM_BIND(crossings, crossings_of_one_frame, the_call_this_names, declare_crossings_data,
          "measure self-intersections of the current model at one export preview frame: one object per "
          "candidate in the call's order, with the pairs touched, hits and depths, pose cost, results by group "
          "pair, bones whose key would be overwritten and up to the requested number of bone pairs. A candidate "
          "with no effective turn also reports frame_hits, frame_deepest_cm and the frame's own crossing "
          "directions. A point stands inside a face only where its perpendicular foot falls on the face and it "
          "stands no deeper than twice the room behind that face; a sheet has no inside. Each row includes "
          "push_cm, the mean displacement out of the surface. Distances are in centimetres (8 cm per model unit)")

}
}
