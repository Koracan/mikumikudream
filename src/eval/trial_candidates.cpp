#include "eval/trial_candidates.h"

#include <algorithm>

namespace mmdm {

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
        //   The rest pose is the asset's bind pose: the identity rows over a zero morph weight are its one skin, and the
        //   normals are the asset's own declared vectors because that pose turns none. That is the pair the baseline is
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
    part_moved_.assign(facts.meshes.size(), 0);
    //   The crossings the frame itself has are the answer of every pair no candidate touches, so they are read once for
    //   the whole call and the index they are read through is the one a candidate places its own parts in.
    frame_crossings_ = penetration_crossings_of(facts, frame_positions_, frame_normals_, &index_);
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
}

void TrialOfCandidates::name_the_parts_of_this_candidate() {
    for (const std::uint32_t part : parts_)
        part_moved_[part] = 0;
    parts_.clear();
    for (const std::uint32_t vertex : vertices_) {
        for (std::uint32_t at = vertex_part_start_[vertex]; at < vertex_part_start_[vertex + 1]; at++) {
            const std::uint32_t part = vertex_parts_[at];
            if (part_moved_[part] != 0)
                continue;
            part_moved_[part] = 1;
            parts_.push_back(part);
        }
    }
    std::sort(parts_.begin(), parts_.end());
}

void TrialOfCandidates::judge() {
    crossings_.clear();
    //   A pair this candidate did not move either end of keeps the crossing the frame had there. Keeping it is not a
    //   shortcut: the vertex is where the frame had it and the surface is where the frame had it, so the same judgement
    //   reads the same number.
    for (const PenetrationCrossing &one : frame_crossings_) {
        if (one.triangle_part < part_moved_.size() && part_moved_[one.triangle_part] != 0)
            continue;
        if (std::binary_search(vertices_.begin(), vertices_.end(), one.vertex))
            continue;
        crossings_.push_back(one);
    }
    const std::uint32_t vertices = static_cast<std::uint32_t>(asset_->vertices.size());
    //   The parts whose corners this candidate moved: every vertex of the model against them, because a vertex that stood
    //   still can still end up inside a surface that moved under it.
    for (const std::uint32_t part : parts_) {
        for (std::uint32_t vertex = 0; vertex < vertices; vertex++) {
            PenetrationCrossing one;
            if (penetration_crossing_between(*facts_, index_, vertex, part, positions_, normals_, &one))
                crossings_.push_back(one);
        }
    }
    //   The vertices this candidate moved: every part it has not read already, because a vertex that moved can end up
    //   inside a surface that stood still.
    for (const std::uint32_t vertex : vertices_) {
        for (std::uint32_t part = 0; part < facts_->meshes.size(); part++) {
            if (part_moved_[part] != 0)
                continue;
            PenetrationCrossing one;
            if (penetration_crossing_between(*facts_, index_, vertex, part, positions_, normals_, &one))
                crossings_.push_back(one);
        }
    }
    std::sort(crossings_.begin(), crossings_.end(),
              [](const PenetrationCrossing &one, const PenetrationCrossing &other) {
                  return one.triangle_part != other.triangle_part ? one.triangle_part < other.triangle_part
                                                                  : one.vertex < other.vertex;
              });
}

void TrialOfCandidates::forget_the_last_candidate() {
    for (const std::uint32_t vertex : vertices_) {
        positions_[vertex] = frame_positions_[vertex];
        normals_[vertex] = frame_normals_[vertex];
    }
    for (const std::uint32_t part : parts_) {
        index_.place(*facts_, part, frame_positions_, frame_normals_);
        part_moved_[part] = 0;
    }
    for (const std::size_t bone : pose_.reached_bones()) {
        if (bone < stream_.size())
            stream_[bone] = frame_stream_[bone];
    }
    vertices_.clear();
    parts_.clear();
}

const std::vector<PenetrationCrossing> &TrialOfCandidates::ask(std::size_t candidate) {
    forget_the_last_candidate();
    if (candidates_ == nullptr || candidate >= candidates_->size()) {
        crossings_.assign(frame_crossings_.begin(), frame_crossings_.end());
        return crossings_;
    }
    pose_.apply((*candidates_)[candidate]);
    for (const std::size_t bone : pose_.reached_bones()) {
        if (bone < stream_.size() && bone < bind_worlds_.size())
            stream_[bone] = mat4_mul(pose_.worlds()[bone], mat4_inverse_rigid(bind_worlds_[bone]));
    }
    name_the_vertices_of_this_candidate();
    name_the_parts_of_this_candidate();
    if (!vertices_.empty())
        skin_vertices(*asset_, stream_, *morph_weights_, positions_, &normals_, &scratch_, &vertices_);
    for (const std::uint32_t part : parts_)
        index_.place(*facts_, part, positions_, normals_);
    judge();
    return crossings_;
}

}
