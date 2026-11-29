#include "eval/trial_candidates.h"

#include <algorithm>
#include <cstdlib>
#include <limits>

namespace mmdm {

namespace {

//   The judgement taken the slow way: one pair at a time, every triangle of the part, in the order the part's tree
//   visits them and with no bound tighter than the ceiling. Nothing here reads the grid, so a difference between this
//   and the grid is the grid's.
bool brute_crossing_of(const PenetrationFacts &facts, const PenetrationIndex &index, const PenetrationCells &cells,
                       const std::vector<Vec3> &positions, std::uint32_t part, std::uint32_t vertex,
                       PenetrationCrossing *out) {
    if (facts.parts.vertex_part[vertex] == part)
        return false;
    const PartMesh &mesh = facts.meshes[part];
    const PlacedSlot *slots = index.slots_of(part);
    const std::uint32_t *visit = cells.visit_order(part);
    double shallowest = std::nextafter(kPenetrationSearchRadius + rest_depth_on(facts, vertex, part),
                                       std::numeric_limits<double>::infinity());
    bool found = false;
    double depth = 0.0;
    std::uint32_t winner = 0;
    for (std::uint32_t step = 0; step < mesh.order.size(); step++) {
        double got = 0.0;
        if (!penetration_depth_of_slot(slots[visit[step]], positions[vertex], shallowest, &got))
            continue;
        shallowest = got;
        found = true;
        depth = got;
        winner = visit[step];
    }
    if (!found)
        return false;
    depth -= rest_depth_on(facts, vertex, part);
    if (!(depth > kPenetrationDepthFloor))
        return false;
    const bool vertex_soft = facts.parts.vertex_is_soft[vertex] != 0;
    const bool face_soft = mesh.soft[mesh.order[winner]] != 0;
    const PenetrationTier tier = vertex_soft ? PenetrationTier::SoftToSoft
                                             : (face_soft ? PenetrationTier::HardToSoft : PenetrationTier::HardToHard);
    *out = PenetrationCrossing{vertex, facts.parts.vertex_part[vertex], part, tier, depth};
    return true;
}

//   Which pairs the grid answered with a crossing, keyed by part and vertex.
std::vector<PenetrationCrossing> sorted_by_part_and_vertex(std::vector<PenetrationCrossing> one) {
    std::sort(one.begin(), one.end(), [](const PenetrationCrossing &left, const PenetrationCrossing &right) {
        return left.triangle_part != right.triangle_part ? left.triangle_part < right.triangle_part
                                                         : left.vertex < right.vertex;
    });
    return one;
}

}

namespace {

std::uint64_t packed(std::uint32_t part, std::uint32_t at) { return (static_cast<std::uint64_t>(part) << 32) | at; }

std::uint32_t slot_of(std::uint64_t entry) { return static_cast<std::uint32_t>(entry); }

std::uint32_t part_of(std::uint64_t entry) { return static_cast<std::uint32_t>(entry >> 32); }

}

void TrialOfCandidates::open(const ModelAsset &asset, const PenetrationFacts &facts, const std::vector<BonePose> &frame,
                             const std::vector<Vec3> &positions, const std::vector<Vec3> &normals,
                             const std::vector<float> &morph_weights, const std::vector<std::uint8_t> &hangs,
                             const std::vector<std::vector<TrialTurn>> &candidates, bool at_rest) {
    asset_ = &asset;
    facts_ = &facts;
    frame_ = &frame;
    morph_weights_ = &morph_weights;
    candidates_ = &candidates;
    vertices_.clear();
    parts_.clear();
    crossings_.clear();
    frame_crossings_.clear();
    moved_slots_.clear();
    overlay_cells_.clear();
    overlay_start_.clear();
    overlay_slots_.clear();
    affected_pairs_.clear();
    //   A skin that does not line up with the asset is no pose to judge: the call answers no crossing at all, which is what
    //   the judgement of two streams that disagree does on its own.
    vertices_the_call_reaches_.clear();
    if (positions.size() != asset.vertices.size() || normals.size() != positions.size()) {
        candidates_ = nullptr;
        return;
    }
    std::vector<std::uint8_t> turned(asset.skeleton.bones.size(), 0);
    for (const std::vector<TrialTurn> &one : candidates) {
        for (const TrialTurn &asked : one) {
            if (asked.bone < turned.size())
                turned[asked.bone] = 1;
        }
    }
    //   Which bones the world drives, read off the asset once for the whole call: a bone a rigid body writes back to
    //   stands where the export preview simulated it, so a call that moves a bone above it carries it rather than laying
    //   its parent's transform on it.
    std::vector<std::uint8_t> driven(asset.skeleton.bones.size(), 0);
    for (std::size_t bone = 0; bone < driven.size(); bone++)
        driven[bone] = bone_is_driven_by_physics(asset, static_cast<BoneIndex>(bone)) ? 1 : 0;
    reach_.open(asset.skeleton, turned, driven);
    pose_.open(frame, asset.skeleton, reach_, hangs);

    frame_positions_ = positions;
    frame_normals_ = normals;
    positions_ = positions;
    normals_ = normals;

    std::vector<Vec3> bind_origins;
    bind_origins.reserve(asset.skeleton.bones.size());
    for (const Bone &bone : asset.skeleton.bones)
        bind_origins.push_back(bone.origin);
    bind_worlds_ = bind_world_matrices(bind_origins);
    frame_stream_.assign(frame.size() + 1, Mat4{});
    for (std::size_t bone = 0; bone < frame.size(); bone++) {
        frame_stream_[bone] = bone < bind_worlds_.size()
                                  ? mat4_mul(frame[bone].world, mat4_inverse_rigid(bind_worlds_[bone]))
                                  : frame[bone].world;
    }
    frame_stream_[frame.size()] = Mat4{};
    if (at_rest) {
        //   The rest pose is the asset's bind pose: the identity rows over a zero morph weight are its one skin, and
        //   the normals are the asset's own declared vectors because that pose turns none. That is the pair the baseline is
        //   read on, so the two ends of the subtraction read one geometry bit for bit however far the IK solve carried
        //   the engine's own rest pose off the bind pose.
        frame_stream_.assign(frame.size() + 1, Mat4{});
        const std::vector<float> no_weights(asset.morphs.size(), 0.0f);
        skin_vertices(asset, frame_stream_, no_weights, frame_positions_, nullptr);
        frame_normals_.resize(asset.vertices.size());
        for (std::size_t vertex = 0; vertex < asset.vertices.size(); vertex++)
            frame_normals_[vertex] = asset.vertices[vertex].normal;
        positions_ = frame_positions_;
        normals_ = frame_normals_;
    }
    stream_ = frame_stream_;

    //   Which vertices the whole call can move, read out of the reverse index bone by bone: a vertex is filed under the
    //   bone carrying most of it, so the set is the runs of the reached bones and nothing else has to be searched.
    vertices_the_call_reaches_.assign(asset.vertices.size(), 0);
    vertices_reached_ = 0;
    for (const std::size_t bone : reach_.parent_first()) {
        if (bone + 1 >= facts.parts.bone_vertex_start.size())
            continue;
        for (std::uint32_t at = facts.parts.bone_vertex_start[bone]; at < facts.parts.bone_vertex_start[bone + 1];
             at++) {
            const std::uint32_t vertex = facts.parts.bone_vertices[at];
            if (vertex >= vertices_the_call_reaches_.size() || vertices_the_call_reaches_[vertex] != 0)
                continue;
            vertices_the_call_reaches_[vertex] = 1;
            vertices_reached_ += 1;
        }
    }
    name_the_vertex_parts();
    vertex_moved_.assign(asset.vertices.size(), 0);
    affected_.assign(static_cast<std::size_t>(facts.meshes.size()) * asset.vertices.size(), 0);
    affected_vertices_.assign(facts.meshes.size(), {});

    //   The frame's own skin, laid over the parts once, cut into cells once, and read for its own crossings once: every
    //   candidate of the call is one turn of its own bones away from this.
    index_.open(facts);
    index_.place_all(facts, frame_positions_, frame_normals_);
    frame_crossings_ =
        penetration_crossings_with_cells(facts, index_, cells_, frame_positions_, kPenetrationSearchRadius);
    //   The judgement above answers the depth a triangle holds a vertex at; a crossing is what is left of that depth
    //   once the rest pose's own depth on the same pair is taken off, and a pair that does not stay strictly above zero
    //   is no crossing at all.
    std::size_t standing = 0;
    for (std::size_t at = 0; at < frame_crossings_.size(); at++) {
        frame_crossings_[at].depth -=
            rest_depth_on(facts, frame_crossings_[at].vertex, frame_crossings_[at].triangle_part);
        if (!(frame_crossings_[at].depth > kPenetrationDepthFloor))
            continue;
        frame_crossings_[standing++] = frame_crossings_[at];
    }
    frame_crossings_.resize(standing);
    if (std::getenv("MMDM_BRUTE_CHECK") != nullptr) {
        std::vector<PenetrationCrossing> brute;
        for (std::uint32_t part = 0; part < facts.meshes.size(); part++) {
            for (std::uint32_t vertex = 0; vertex < frame_positions_.size(); vertex++) {
                PenetrationCrossing one;
                if (brute_crossing_of(facts, index_, cells_, frame_positions_, part, vertex, &one))
                    brute.push_back(one);
            }
        }
        //   Layer two: the two tables as multisets keyed by (part, vertex), so the order of either list says nothing.
        const auto key_of = [](const PenetrationCrossing &one) {
            return (static_cast<std::uint64_t>(one.triangle_part) << 32) | one.vertex;
        };
        std::vector<std::pair<std::uint64_t, std::size_t>> grid_at;
        grid_at.reserve(frame_crossings_.size());
        for (std::size_t at = 0; at < frame_crossings_.size(); at++)
            grid_at.emplace_back(key_of(frame_crossings_[at]), at);
        std::sort(grid_at.begin(), grid_at.end());
        std::size_t only_grid = 0;
        std::size_t only_brute = 0;
        std::size_t differ = 0;
        std::vector<std::pair<std::uint64_t, std::size_t>> marked = grid_at;
        for (const PenetrationCrossing &one : brute) {
            const std::uint64_t key = key_of(one);
            const auto found = std::lower_bound(marked.begin(), marked.end(), std::make_pair(key, std::size_t{0}));
            if (found != marked.end() && found->first == key) {
                const PenetrationCrossing &mine = frame_crossings_[found->second];
                if (mine.depth != one.depth || mine.tier != one.tier) {
                    differ += 1;
                    if (differ < 6)
                        std::fprintf(stderr, "[SET] same pair v=%u part=%u grid=(%.17g,%d) brute=(%.17g,%d)\n",
                                     one.vertex, one.triangle_part, mine.depth, (int)mine.tier, one.depth,
                                     (int)one.tier);
                }
                found->second = static_cast<std::size_t>(-1);
                continue;
            }
            only_brute += 1;
            if (only_brute < 6)
                std::fprintf(stderr, "[SET] only brute v=%u part=%u depth=%.17g tier=%d\n", one.vertex,
                             one.triangle_part, one.depth, (int)one.tier);
        }
        for (const auto &one : marked)
            if (one.second != static_cast<std::size_t>(-1)) {
                only_grid += 1;
                if (only_grid < 6)
                    std::fprintf(stderr, "[SET] only grid v=%u part=%u depth=%.17g tier=%d\n",
                                 frame_crossings_[one.second].vertex, frame_crossings_[one.second].triangle_part,
                                 frame_crossings_[one.second].depth, (int)frame_crossings_[one.second].tier);
            }
        std::fprintf(stderr, "[SET] frame grid=%zu brute=%zu only_grid=%zu only_brute=%zu value_differ=%zu\n",
                     frame_crossings_.size(), brute.size(), only_grid, only_brute, differ);
    }
    crossings_.clear();
}
void TrialOfCandidates::name_the_vertex_parts() {
    const std::size_t vertices = asset_->vertices.size();
    vertex_part_start_.assign(vertices + 1, 0);
    vertex_parts_.clear();
    if (vertices == 0)
        return;
    //   One drawer per vertex stamped with the part whose triangle read it last: a part counts a vertex once however many
    //   of its triangles meet there, and the row that comes out is in part order.
    std::vector<std::uint32_t> seen(vertices, 0);
    for (std::uint32_t part = 0; part < facts_->meshes.size(); part++) {
        for (const std::uint32_t vertex : facts_->meshes[part].triangles) {
            if (vertex >= vertices || vertices_the_call_reaches_[vertex] == 0 || seen[vertex] == part + 1)
                continue;
            seen[vertex] = part + 1;
            vertex_part_start_[vertex + 1] += 1;
        }
    }
    for (std::size_t vertex = 0; vertex < vertices; vertex++)
        vertex_part_start_[vertex + 1] += vertex_part_start_[vertex];
    vertex_parts_.assign(vertex_part_start_[vertices], 0);
    std::vector<std::uint32_t> cursor(vertex_part_start_.begin(), vertex_part_start_.end() - 1);
    std::fill(seen.begin(), seen.end(), 0);
    for (std::uint32_t part = 0; part < facts_->meshes.size(); part++) {
        for (const std::uint32_t vertex : facts_->meshes[part].triangles) {
            if (vertex >= vertices || vertices_the_call_reaches_[vertex] == 0 || seen[vertex] == part + 1)
                continue;
            seen[vertex] = part + 1;
            vertex_parts_[cursor[vertex]++] = part;
        }
    }
}

void TrialOfCandidates::name_the_vertices_of_this_candidate() {
    vertices_.clear();
    for (const std::size_t bone : pose_.reached_bones()) {
        if (bone + 1 >= facts_->parts.bone_vertex_start.size())
            continue;
        for (std::uint32_t at = facts_->parts.bone_vertex_start[bone]; at < facts_->parts.bone_vertex_start[bone + 1];
             at++) {
            vertices_.push_back(facts_->parts.bone_vertices[at]);
        }
    }
    //   One bone files a vertex once, so the runs cannot repeat one: the sort is only here to put them in vertex order.
    std::sort(vertices_.begin(), vertices_.end());
    for (const std::uint32_t vertex : vertices_)
        vertex_moved_[vertex] = 1;
}

//   The parts this candidate moved a corner of: the parts whose triangles the moved vertices are corners of. Only those
//   parts can hold a triangle that is not where the frame was judged on it.
void TrialOfCandidates::name_the_parts_of_this_candidate() {
    parts_.clear();
    for (const std::uint32_t vertex : vertices_) {
        for (std::uint32_t at = vertex_part_start_[vertex]; at < vertex_part_start_[vertex + 1]; at++) {
            const std::uint32_t part = vertex_parts_[at];
            if (std::find(parts_.begin(), parts_.end(), part) != parts_.end())
                continue;
            parts_.push_back(part);
        }
    }
    std::sort(parts_.begin(), parts_.end());
}

//   Which of those parts' triangles this candidate actually moved: a triangle is at the geometry the frame was judged
//   on unless one of its own three corners moved. They are gathered in the order the parts' trees visit them, so the
//   filing that follows names a tie the way the single walk over the tree named it.
void TrialOfCandidates::name_the_moved_slots() {
    moved_slots_.clear();
    for (const std::uint32_t part : parts_) {
        if (part >= facts_->meshes.size())
            continue;
        const PartMesh &mesh = facts_->meshes[part];
        const std::uint32_t *order = cells_.visit_order(part);
        for (std::uint32_t step = 0; step < mesh.order.size(); step++) {
            const std::uint32_t at = order[step];
            const std::uint32_t slot = mesh.order[at];
            const std::uint32_t a = mesh.triangles[static_cast<std::size_t>(slot) * 3];
            const std::uint32_t b = mesh.triangles[static_cast<std::size_t>(slot) * 3 + 1];
            const std::uint32_t c = mesh.triangles[static_cast<std::size_t>(slot) * 3 + 2];
            if (vertex_moved_[a] == 0 && vertex_moved_[b] == 0 && vertex_moved_[c] == 0)
                continue;
            frame_slots_.push_back(index_.slots_of(part)[at]);
            moved_slots_.push_back(packed(part, at));
            place_one_slot(*facts_, &index_, part, at, positions_, normals_);
        }
    }
}
//   Lay this candidate's moved triangles into the cells the pose they ask for presses into, and into the cells they
//   pressed into at the frame's pose as well: a pair whose triangle left a cell has an answer that can change just as
//   much as a pair whose triangle arrived in one, so both ends of the move are filed.
void TrialOfCandidates::file_the_moved_slots() {
    const PenetrationGrid &grid = cells_.grid();
    if (cell_counts_.size() != grid.cells)
        cell_counts_.assign(grid.cells, 0);
    entry_cell_.clear();
    overlay_slots_.clear();
    for (std::size_t step = 0; step < moved_slots_.size(); step++) {
        const std::uint32_t part = part_of(moved_slots_[step]);
        const std::uint32_t at = slot_of(moved_slots_[step]);
        const PlacedSlot &now = index_.slots_of(part)[at];
        cells_of_slot_.clear();
        prism_cells(grid, now.corner, now.along_ab, now.along_ac, now.side, cells_.reach_of(part), &cells_of_slot_);
        for (const std::uint32_t cell : cells_of_slot_) {
            entry_cell_.push_back(cell);
            overlay_slots_.push_back(static_cast<std::uint32_t>(step));
        }
        const PlacedSlot &was = frame_slots_[step];
        cells_of_slot_.clear();
        prism_cells(grid, was.corner, was.along_ab, was.along_ac, was.side, cells_.reach_of(part), &cells_of_slot_);
        for (const std::uint32_t cell : cells_of_slot_) {
            entry_cell_.push_back(cell);
            overlay_slots_.push_back(static_cast<std::uint32_t>(step));
        }
    }
    //   The cells the filing reached, in order, with the run each of them owns: a walk of the whole grid would pay for the
    //   empty cells of a model on every candidate, so the walk is over the cells that were reached.
    std::vector<std::uint32_t> touched = entry_cell_;
    std::sort(touched.begin(), touched.end());
    touched.erase(std::unique(touched.begin(), touched.end()), touched.end());
    for (const std::uint32_t cell : entry_cell_)
        cell_counts_[cell] += 1;
    overlay_cells_ = touched;
    overlay_start_.assign(1, 0);
    for (const std::uint32_t cell : overlay_cells_)
        overlay_start_.push_back(overlay_start_.back() + cell_counts_[cell]);
    std::vector<std::uint32_t> laid(overlay_start_.back(), 0);
    std::vector<std::uint32_t> cursor(overlay_cells_.size(), 0);
    for (std::size_t one = 0; one < cursor.size(); one++)
        cursor[one] = overlay_start_[one];
    for (std::size_t entry = 0; entry < entry_cell_.size(); entry++) {
        const std::size_t one = static_cast<std::size_t>(
            std::lower_bound(overlay_cells_.begin(), overlay_cells_.end(), entry_cell_[entry]) -
            overlay_cells_.begin());
        laid[cursor[one]++] = overlay_slots_[entry];
    }
    overlay_slots_.swap(laid);
    for (const std::uint32_t cell : overlay_cells_)
        cell_counts_[cell] = 0;
}

//   The (vertex, part) pairs this candidate has to judge again: a pair whose moved triangle holds it a depth under its
//   own bound, at the pose the candidate asks for or at the frame's, and the vertices the candidate moved against every
//   part. A moved triangle that holds such a pair nothing at either pose has left the min it stood in exactly as it was,
//   so the pair keeps the frame's answer - which is why the test is the same judgement and not a radius of its own.
void TrialOfCandidates::name_the_affected_pairs() {
    const std::size_t vertices = frame_positions_.size();
    const std::size_t part_count = facts_->meshes.size();
    affected_pairs_.clear();
    for (std::vector<std::uint32_t> &one : affected_vertices_)
        one.clear();
    const auto mark = [this, vertices](std::uint32_t part, std::uint32_t vertex) {
        if (vertex >= vertices || facts_->parts.vertex_part[vertex] == part)
            return;
        const std::size_t at = static_cast<std::size_t>(part) * vertices + vertex;
        if (affected_[at] != 0)
            return;
        affected_[at] = 1;
        affected_pairs_.push_back(packed(part, vertex));
        affected_vertices_[part].push_back(vertex);
    };
    for (std::size_t one = 0; one < overlay_cells_.size(); one++) {
        const std::uint32_t cell = overlay_cells_[one];
        std::uint32_t standing = 0;
        const std::uint32_t *holding = cells_.vertices_of(cell, &standing);
        if (standing == 0)
            continue;
        for (std::uint32_t entry = overlay_start_[one]; entry < overlay_start_[one + 1]; entry++) {
            const std::size_t step = overlay_slots_[entry];
            const std::uint32_t part = part_of(moved_slots_[step]);
            const std::uint32_t at = slot_of(moved_slots_[step]);
            const PlacedSlot &now = index_.slots_of(part)[at];
            const PlacedSlot &was = frame_slots_[step];
            for (std::uint32_t held = 0; held < standing; held++) {
                const std::uint32_t vertex = holding[held];
                if (facts_->parts.vertex_part[vertex] == part)
                    continue;
                const double bound = std::nextafter(kPenetrationSearchRadius + rest_depth_on(*facts_, vertex, part),
                                                    std::numeric_limits<double>::infinity());
                double depth = 0.0;
                if (penetration_depth_of_slot(now, positions_[vertex], bound, &depth) ||
                    penetration_depth_of_slot(was, frame_positions_[vertex], bound, &depth))
                    mark(part, vertex);
            }
        }
    }
    for (const std::uint32_t vertex : vertices_) {
        for (std::uint32_t part = 0; part < part_count; part++)
            mark(part, vertex);
    }
}
//   The crossing one vertex has into one part, read across the frame's own filing of that part and this candidate's
//   filing of the triangles it moved. The two are one list walked in the order the part's tree visits its slots, so
//   the triangle that wins a tie is the triangle the tree would have named, and every triangle the two filings hold
//   is taken a distance on - the ones that are only there because a cell is a box and not a point are rejected by
//   the same judgement that accepts the others.
bool TrialOfCandidates::one_pair(std::uint32_t vertex, std::uint32_t part, PenetrationCrossing *out) {
    if (part >= facts_->meshes.size() || vertex >= frame_positions_.size())
        return false;
    if (facts_->parts.vertex_part[vertex] == part)
        return false;
    const PartMesh &mesh = facts_->meshes[part];
    const PlacedSlot *slots = index_.slots_of(part);
    const Vec3 point = positions_[vertex];
    const std::uint32_t cell = cells_.grid().cell_of(point);
    const double rest = rest_depth_on(*facts_, vertex, part);
    double shallowest = std::nextafter(kPenetrationSearchRadius + rest, std::numeric_limits<double>::infinity());
    bool found = false;
    double depth = 0.0;
    std::uint32_t winner = 0;
    std::uint32_t count = 0;
    const std::uint32_t *ats = cells_.slots_of(cell, part, &count);
    //   This candidate's own filing of this cell and this part: the entries of one part sit together in a cell's run.
    const std::uint32_t *over = nullptr;
    std::size_t over_at = 0;
    std::size_t over_end = 0;
    if (!overlay_cells_.empty()) {
        const auto held = std::lower_bound(overlay_cells_.begin(), overlay_cells_.end(), cell);
        if (held != overlay_cells_.end() && *held == cell) {
            const std::size_t one = static_cast<std::size_t>(held - overlay_cells_.begin());
            over = overlay_slots_.data();
            over_at = overlay_start_[one];
            over_end = overlay_start_[one + 1];
        }
    }
    std::uint32_t at_frame = 0;
    std::size_t at_over = over_at;
    while (at_frame < count || at_over < over_end) {
        while (at_over < over_end && part_of(moved_slots_[over[at_over]]) != part)
            at_over += 1;
        if (at_frame >= count && at_over >= over_end)
            break;
        std::uint32_t at = 0;
        if (at_over >= over_end) {
            at = ats[at_frame++];
        } else if (at_frame >= count) {
            at = slot_of(moved_slots_[over[at_over++]]);
        } else if (cells_.visit_rank(part, ats[at_frame]) <=
                   cells_.visit_rank(part, slot_of(moved_slots_[over[at_over]]))) {
            at = ats[at_frame++];
        } else {
            at = slot_of(moved_slots_[over[at_over++]]);
        }
        double found_depth = 0.0;
        if (!penetration_depth_of_slot(slots[at], point, shallowest, &found_depth))
            continue;
        shallowest = found_depth;
        found = true;
        depth = found_depth;
        winner = mesh.order[at];
    }
    if (!found)
        return false;
    depth -= rest;
    if (!(depth > kPenetrationDepthFloor))
        return false;
    const bool vertex_soft = facts_->parts.vertex_is_soft[vertex] != 0;
    const bool face_soft = mesh.soft[winner] != 0;
    const PenetrationTier tier = vertex_soft ? PenetrationTier::SoftToSoft
                                             : (face_soft ? PenetrationTier::HardToSoft : PenetrationTier::HardToHard);
    *out = PenetrationCrossing{vertex, facts_->parts.vertex_part[vertex], part, tier, depth};
    return true;
}

//   The answer, in part order and then in vertex order: the frame's own crossings with the pairs this candidate
//   touched taken out, and the crossings those pairs were judged into, folded back in where they belong.
void TrialOfCandidates::judge() {
    crossings_.clear();
    const std::size_t vertices = frame_positions_.size();
    std::size_t kept_from = 0;
    for (std::uint32_t part = 0; part < facts_->meshes.size(); part++) {
        const std::size_t from = kept_from;
        while (kept_from < frame_crossings_.size() && frame_crossings_[kept_from].triangle_part == part)
            kept_from += 1;
        std::vector<std::uint32_t> &wanted = affected_vertices_[part];
        std::sort(wanted.begin(), wanted.end());
        fresh_.clear();
        for (const std::uint32_t vertex : wanted) {
            PenetrationCrossing one;
            if (one_pair(vertex, part, &one))
                fresh_.push_back(one);
        }
        std::size_t kept = from;
        std::size_t had = 0;
        while (kept < kept_from || had < fresh_.size()) {
            bool take_frame = true;
            if (kept < kept_from && had < fresh_.size())
                take_frame = frame_crossings_[kept].vertex < fresh_[had].vertex;
            else if (kept >= kept_from)
                take_frame = false;
            if (!take_frame) {
                crossings_.push_back(fresh_[had++]);
                continue;
            }
            const PenetrationCrossing &one = frame_crossings_[kept++];
            if (affected_[static_cast<std::size_t>(part) * vertices + one.vertex] != 0)
                continue;
            crossings_.push_back(one);
        }
    }
    if (std::getenv("MMDM_BRUTE_CHECK") != nullptr) {
        //   Every pair this candidate judged, and every twenty-fifth pair of the model beside them, answered again by the
        //   slow walk: a sample of the pairs the grid kept the frame's answer for is the only way to catch a pair it kept
        //   that it should have judged.
        const std::size_t part_count = facts_->meshes.size();
        const std::size_t model_vertices = frame_positions_.size();
        std::size_t checked = 0;
        std::size_t differ = 0;
        std::size_t cursor = 0;
        for (std::uint32_t part = 0; part < part_count; part++) {
            for (std::uint32_t vertex = 0; vertex < model_vertices; vertex++) {
                const bool affected = affected_[static_cast<std::size_t>(part) * vertices + vertex] != 0;
                if (!affected && (static_cast<std::size_t>(part) * model_vertices + vertex) % 25 != 0)
                    continue;
                while (cursor < crossings_.size() &&
                       (crossings_[cursor].triangle_part < part ||
                        (crossings_[cursor].triangle_part == part && crossings_[cursor].vertex < vertex)))
                    cursor += 1;
                const bool there = cursor < crossings_.size() && crossings_[cursor].triangle_part == part &&
                                   crossings_[cursor].vertex == vertex;
                PenetrationCrossing brute;
                const bool here = brute_crossing_of(*facts_, index_, cells_, positions_, part, vertex, &brute);
                checked += 1;
                if (here != there ||
                    (here && (brute.depth != crossings_[cursor].depth || brute.tier != crossings_[cursor].tier))) {
                    if (differ < 6)
                        std::fprintf(stderr, "[BRUTE] cand v=%u part=%u grid=%d(%.17g,%d) brute=%d(%.17g,%d)\n", vertex,
                                     part, there ? 1 : 0, there ? crossings_[cursor].depth : 0.0,
                                     there ? (int)crossings_[cursor].tier : -1, here ? 1 : 0, here ? brute.depth : 0.0,
                                     here ? (int)brute.tier : -1);
                    differ += 1;
                }
            }
        }
        std::fprintf(stderr, "[BRUTE] cand checked=%zu differ=%zu\n", checked, differ);
    }
}

void TrialOfCandidates::forget_the_last_candidate() {
    const std::size_t vertices = frame_positions_.size();
    for (const std::uint32_t vertex : vertices_) {
        positions_[vertex] = frame_positions_[vertex];
        normals_[vertex] = frame_normals_[vertex];
        vertex_moved_[vertex] = 0;
    }
    for (std::size_t step = 0; step < moved_slots_.size(); step++)
        index_.slots_to_place(part_of(moved_slots_[step]))[slot_of(moved_slots_[step])] = frame_slots_[step];
    for (const std::uint64_t pair : affected_pairs_)
        affected_[static_cast<std::size_t>(part_of(pair)) * vertices + slot_of(pair)] = 0;
    for (std::vector<std::uint32_t> &one : affected_vertices_)
        one.clear();
    for (const std::size_t bone : pose_.reached_bones()) {
        if (bone < stream_.size())
            stream_[bone] = frame_stream_[bone];
    }
    vertices_.clear();
    parts_.clear();
    moved_slots_.clear();
    frame_slots_.clear();
    overlay_cells_.clear();
    overlay_start_.clear();
    overlay_slots_.clear();
    affected_pairs_.clear();
}

//   The crossings of the pose this candidate left behind, read one pair at a time with no index and no pruning: the
//   definition the grid has to answer with, and nothing it can be checked against on its own terms.
void TrialOfCandidates::brute_crossings_of_this_pose(std::vector<PenetrationCrossing> *out) const {
    out->clear();
    for (std::uint32_t part = 0; part < facts_->meshes.size(); part++) {
        for (std::uint32_t vertex = 0; vertex < positions_.size(); vertex++) {
            PenetrationCrossing one;
            if (brute_crossing_of(*facts_, index_, cells_, positions_, part, vertex, &one))
                out->push_back(one);
        }
    }
}

const std::vector<PenetrationCrossing> &TrialOfCandidates::ask(std::size_t candidate) {
    forget_the_last_candidate();
    if (candidates_ == nullptr || candidate >= candidates_->size()) {
        crossings_.assign(frame_crossings_.begin(), frame_crossings_.end());
        return crossings_;
    }
    {
        pose_.apply((*candidates_)[candidate]);
    }
    {
        for (const std::size_t bone : pose_.reached_bones()) {
            if (bone < stream_.size() && bone < bind_worlds_.size())
                stream_[bone] = mat4_mul(pose_.worlds()[bone], mat4_inverse_rigid(bind_worlds_[bone]));
        }
        name_the_vertices_of_this_candidate();
        name_the_parts_of_this_candidate();
    }
    {
        if (!vertices_.empty())
            skin_vertices(*asset_, stream_, *morph_weights_, positions_, &normals_, &scratch_, &vertices_);
    }
    {
        name_the_moved_slots();
    }
    {
        file_the_moved_slots();

        name_the_affected_pairs();
    }
    {
        judge();
    }
    return crossings_;
}

}
