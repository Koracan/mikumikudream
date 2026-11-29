#include "eval/penetration_cells.h"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <limits>
#include <vector>

namespace mmdm {

namespace {

//   How many cells the longest edge of the box is cut into. A cell holds, per part, the triangles whose prism
//   meets it, so a finer cut reads fewer triangles per query and files each triangle into more cells: this is
//   where the two meet on the assets this layer is measured on, and it is not a parameter of the judgement.
constexpr std::size_t kCellsAlongTheLongestEdge = 40;

//   The cells a box of world coordinates covers along one axis, clamped into the grid: a box that reaches
//   outside is filed under the border cells it reaches through.
void cells_along(const PenetrationGrid &grid, int axis, float lo, float hi, std::int32_t *from, std::int32_t *to) {
    const float origin = axis == 0 ? grid.origin.x : (axis == 1 ? grid.origin.y : grid.origin.z);
    const float low = std::min(lo, hi);
    const float high = std::max(lo, hi);
    const std::int32_t first = static_cast<std::int32_t>(std::floor((low - origin) * grid.inverse_side));
    const std::int32_t last = static_cast<std::int32_t>(std::floor((high - origin) * grid.inverse_side));
    *from = std::max<std::int32_t>(0, std::min<std::int32_t>(grid.count[axis] - 1, first));
    *to = std::max<std::int32_t>(0, std::min<std::int32_t>(grid.count[axis] - 1, last));
}

//   The order a part's tree visits its slots in: a stack holding both children hands the second one back
//   first, and a leaf's own slots are walked in the order they lie in.
void note_the_visit_order(const PartMesh &mesh, std::uint32_t node, std::vector<std::uint32_t> *out) {
    if (node >= mesh.nodes.size())
        return;
    const PartMesh::Node &row = mesh.nodes[node];
    if (row.count != 0) {
        for (std::uint32_t at = row.first; at < row.first + row.count; at++)
            out->push_back(at);
        return;
    }
    note_the_visit_order(mesh, row.second, out);
    note_the_visit_order(mesh, row.first, out);
}

}

std::uint32_t PenetrationGrid::cell_of(const Vec3 &point) const {
    const float scaled[3] = {(point.x - origin.x) * inverse_side, (point.y - origin.y) * inverse_side,
                             (point.z - origin.z) * inverse_side};
    std::int32_t at[3] = {0, 0, 0};
    for (int axis = 0; axis < 3; axis++) {
        const std::int32_t cell = static_cast<std::int32_t>(std::floor(scaled[axis]));
        at[axis] = std::max<std::int32_t>(0, std::min<std::int32_t>(count[axis] - 1, cell));
    }
    return static_cast<std::uint32_t>((at[0] * count[1] + at[1]) * count[2] + at[2]);
}

void prism_cells(const PenetrationGrid &grid, const Vec3 &corner, const Vec3 &along_ab, const Vec3 &along_ac,
                 const Vec3 &side, float reach, const float *caps, std::vector<std::uint32_t> *out) {
    if (grid.cells == 0 || !(reach > 0.0f))
        return;
    const Vec3 corners[3] = {corner, corner + along_ab, corner + along_ac};
    float lo[3] = {corner.x, corner.y, corner.z};
    float hi[3] = {corner.x, corner.y, corner.z};
    for (std::size_t at = 1; at < 3; at++) {
        const float held[3] = {corners[at].x, corners[at].y, corners[at].z};
        for (int axis = 0; axis < 3; axis++) {
            lo[axis] = std::min(lo[axis], held[axis]);
            hi[axis] = std::max(hi[axis], held[axis]);
        }
    }
    const float direction[3] = {side.x, side.y, side.z};
    int axis = 0;
    for (int other = 1; other < 3; other++) {
        if (std::fabs(direction[other]) > std::fabs(direction[axis]))
            axis = other;
    }
    if (!(std::fabs(direction[axis]) > 0.0f))
        return;
    const int across[2] = {(axis + 1) % 3, (axis + 2) % 3};
    //   The walk steps along the axis the side leans on most, one slab of the grid at a time. A slab the prism
    //   cannot reach is skipped, and inside a slab the prism is a box: the triangle's own extent carried by the
    //   depths that land in that slab, which is a superset of the slab's part of the prism and never a part of it
    //   left out.
    float carried_lo[3] = {0.0f, 0.0f, 0.0f};
    float carried_hi[3] = {0.0f, 0.0f, 0.0f};
    for (int one = 0; one < 3; one++) {
        const float swept = direction[one] * reach;
        carried_lo[one] = lo[one] - std::max(0.0f, swept);
        carried_hi[one] = hi[one] - std::min(0.0f, swept);
    }
    std::int32_t slab_from = 0;
    std::int32_t slab_to = 0;
    cells_along(grid, axis, carried_lo[axis], carried_hi[axis], &slab_from, &slab_to);
    //   One cell of slack on every side: a box and a prism that share only a face are both "meeting" here, and a cell
    //   that is named but not met costs one distance a query takes and rejects.
    slab_from = std::max<std::int32_t>(0, slab_from - 1);
    slab_to = std::min<std::int32_t>(grid.count[axis] - 1, slab_to + 1);
    const float origin = axis == 0 ? grid.origin.x : (axis == 1 ? grid.origin.y : grid.origin.z);
    std::uint32_t last = grid.cells;
    for (std::int32_t slab = slab_from; slab <= slab_to; slab++) {
        const float slab_lo = origin + static_cast<float>(slab) * grid.side;
        const float slab_hi = slab_lo + grid.side;
        //   The depths that land in this slab: a point of the triangle at parameter t stands at its own coordinate
        //   less t times the side's, so the slab is reached from the whole extent of the triangle and the two ends of
        //   the range pair the slab's near edge with the far corner and its far edge with the near one - either way
        //   round, the side decides which of the two is the shallower.
        const float low_depth =
            direction[axis] > 0.0f ? (lo[axis] - slab_hi) / direction[axis] : (hi[axis] - slab_lo) / direction[axis];
        const float high_depth =
            direction[axis] > 0.0f ? (hi[axis] - slab_lo) / direction[axis] : (lo[axis] - slab_hi) / direction[axis];
        const float from = std::max(0.0f, std::min(low_depth, high_depth));
        const float to = std::min(reach, std::max(low_depth, high_depth));
        if (!(from <= to))
            continue;
        std::int32_t cell_from[2] = {0, 0};
        std::int32_t cell_to[2] = {0, 0};
        for (int one = 0; one < 2; one++) {
            const int other = across[one];
            const float swept_from = direction[other] * from;
            const float swept_to = direction[other] * to;
            cells_along(grid, other, lo[other] - std::max(swept_from, swept_to),
                        hi[other] - std::min(swept_from, swept_to), &cell_from[one], &cell_to[one]);
            cell_from[one] = std::max<std::int32_t>(0, cell_from[one] - 1);
            cell_to[one] = std::min<std::int32_t>(grid.count[other] - 1, cell_to[one] + 1);
        }
        for (std::int32_t at_a = cell_from[0]; at_a <= cell_to[0]; at_a++) {
            for (std::int32_t at_b = cell_from[1]; at_b <= cell_to[1]; at_b++) {
                std::int32_t at[3] = {0, 0, 0};
                at[axis] = slab;
                at[across[0]] = at_a;
                at[across[1]] = at_b;
                const std::uint32_t cell =
                    static_cast<std::uint32_t>((at[0] * grid.count[1] + at[1]) * grid.count[2] + at[2]);
                if (cell == last)
                    continue;
                //   The slab's shallowest depth is the shallowest this cell is reached at, so a cell whose cap is under
                //   it holds no vertex that could be judged this deep. Filing it would be an entry every query of the
                //   cell walks and the judgement rejects.
                if (caps != nullptr && !(from <= caps[cell]))
                    continue;
                out->push_back(cell);
                last = cell;
            }
        }
    }
}
void PenetrationCells::build(const PenetrationFacts &facts, const PenetrationIndex &placed,
                             const std::vector<Vec3> &positions, const double radius,
                             const std::vector<std::uint8_t> *may_move) {
    parts_ = static_cast<std::uint32_t>(facts.meshes.size());
    //   How far one part's triangles reach: the radius over the deepest rest depth that part already has on a vertex,
    //   which is the furthest any crossing of it is ever counted from. A reading with no radius over it reaches as
    //   far as the box does, and no further reading can.
    const float reach_base = static_cast<float>(radius);
    reach_.assign(parts_, reach_base);
    for (std::size_t vertex = 0; vertex + 1 < facts.rest_start.size(); vertex++) {
        for (std::uint32_t at = facts.rest_start[vertex]; at < facts.rest_start[vertex + 1]; at++) {
            const RestDepth &one = facts.rest[at];
            if (one.part < parts_)
                reach_[one.part] = std::max(reach_[one.part], static_cast<float>(one.depth) + reach_base);
        }
    }
    //   The box is the pose's own, opened by two cells on each side: every surface of the pose is inside it, and
    //   whatever a pose carries past it is judged through the border cell that position falls into.
    Vec3 lo{};
    Vec3 hi{};
    if (!positions.empty()) {
        lo = positions[0];
        hi = positions[0];
        for (const Vec3 &point : positions) {
            lo.x = std::min(lo.x, point.x);
            lo.y = std::min(lo.y, point.y);
            lo.z = std::min(lo.z, point.z);
            hi.x = std::max(hi.x, point.x);
            hi.y = std::max(hi.y, point.y);
            hi.z = std::max(hi.z, point.z);
        }
    }
    const float longest = std::max(std::max(hi.x - lo.x, hi.y - lo.y), hi.z - lo.z);
    grid_.side = longest > 0.0f ? std::max(longest / static_cast<float>(kCellsAlongTheLongestEdge), 1.0e-4f) : 1.0f;
    grid_.inverse_side = 1.0f / grid_.side;
    const float margin = 2.0f * grid_.side;
    grid_.origin = Vec3{lo.x - margin, lo.y - margin, lo.z - margin};
    const float extent[3] = {hi.x - lo.x + 2.0f * margin, hi.y - lo.y + 2.0f * margin, hi.z - lo.z + 2.0f * margin};
    for (int axis = 0; axis < 3; axis++)
        grid_.count[axis] = static_cast<std::int32_t>(std::ceil(extent[axis] * grid_.inverse_side)) + 1;
    grid_.cells = static_cast<std::uint32_t>(grid_.count[0]) * static_cast<std::uint32_t>(grid_.count[1]) *
                  static_cast<std::uint32_t>(grid_.count[2]);
    //   No prism reaches past the box: a vertex outside it is judged through the border cell it falls into, and a
    //   triangle whose prism leaves the box is filed under the border cells it leaves through.
    const float diagonal = std::sqrt(extent[0] * extent[0] + extent[1] * extent[1] + extent[2] * extent[2]);
    for (float &one : reach_)
        one = std::min(one, diagonal);

    //   The order each part's tree visits its slots in, and where each slot sits in that order: a candidate's own
    //   filing is laid beside this pose's and the two are walked as one list in this order, so that two equally
    //   shallow triangles are told apart the way the single walk told them apart.
    order_start_.assign(parts_ + 1, 0);
    order_.clear();
    for (std::uint32_t part = 0; part < parts_; part++) {
        order_start_[part] = static_cast<std::uint32_t>(order_.size());
        const PartMesh &mesh = facts.meshes[part];
        if (!mesh.nodes.empty())
            note_the_visit_order(mesh, 0, &order_);
        order_start_[part + 1] = static_cast<std::uint32_t>(order_.size());
    }
    rank_start_ = order_start_;
    rank_.assign(order_.size(), 0);
    for (std::uint32_t part = 0; part < parts_; part++) {
        for (std::uint32_t step = order_start_[part]; step < order_start_[part + 1]; step++)
            rank_[rank_start_[part] + order_[step]] = step - order_start_[part];
    }

    //   Every part's slots filed into the cells their prisms meet. The entries are gathered part by part, so the
    //   slot each of them belongs to is the order they were gathered in, and then counted into one run per cell.
    const std::size_t stride = static_cast<std::size_t>(grid_.cells) + 1;
    //   How deep each cell is worth filing at all: a crossing is counted against a vertex standing in the cell and
    //   under that pair's own bound, so a part's triangles are filed into a cell no deeper than the radius over the
    //   deepest rest depth that part has on a vertex the cell can be judged through - the ones standing in it at this
    //   pose, and the ones the call can carry into it.
    cap_.assign(static_cast<std::size_t>(parts_) * stride, 0.0f);
    {
        std::vector<std::uint8_t> holds(static_cast<std::size_t>(grid_.cells), 0);
        for (const Vec3 &point : positions)
            holds[grid_.cell_of(point)] = 1;
        //   Each bound is rounded up one bit because the bound a query reads is this same sum in double: filing a
        //   crossing exactly at its own bound costs one test the judgement rejects, and not filing it loses a crossing.
        std::vector<float> carried(parts_, 0.0f);
        const auto asked = [reach_base](double depth) {
            return std::nextafter(reach_base + static_cast<float>(depth), std::numeric_limits<float>::infinity());
        };
        for (std::size_t vertex = 0;
             may_move != nullptr && vertex < may_move->size() && vertex + 1 < facts.rest_start.size(); vertex++) {
            if ((*may_move)[vertex] == 0)
                continue;
            for (std::uint32_t at = facts.rest_start[vertex]; at < facts.rest_start[vertex + 1]; at++) {
                const RestDepth &one = facts.rest[at];
                if (one.part < parts_)
                    carried[one.part] = std::max(carried[one.part], asked(one.depth));
            }
        }
        for (std::uint32_t part = 0; part < parts_; part++) {
            float *row = cap_.data() + static_cast<std::size_t>(part) * stride;
            const float floor_here = may_move != nullptr ? reach_base : 0.0f;
            for (std::size_t cell = 0; cell < grid_.cells; cell++)
                row[cell] = std::max(carried[part], holds[cell] != 0 ? reach_base : floor_here);
        }
        for (std::size_t vertex = 0; vertex + 1 < facts.rest_start.size() && vertex < positions.size(); vertex++) {
            const std::size_t cell = grid_.cell_of(positions[vertex]);
            for (std::uint32_t at = facts.rest_start[vertex]; at < facts.rest_start[vertex + 1]; at++) {
                const RestDepth &one = facts.rest[at];
                if (one.part >= parts_)
                    continue;
                float &held = cap_[static_cast<std::size_t>(one.part) * stride + cell];
                held = std::max(held, asked(one.depth));
            }
        }
    }
    std::vector<std::uint32_t> entry_cell;
    std::vector<std::uint32_t> entry_at;
    std::vector<std::uint32_t> entry_start(parts_ + 1, 0);
    std::vector<std::uint32_t> cells_of_slot;
    for (std::uint32_t part = 0; part < parts_; part++) {
        entry_start[part] = static_cast<std::uint32_t>(entry_cell.size());
        const PlacedSlot *placed_slots = placed.slots_of(part);
        if (placed_slots == nullptr)
            continue;
        for (std::uint32_t step = order_start_[part]; step < order_start_[part + 1]; step++) {
            const std::uint32_t at = order_[step];
            const PlacedSlot &one = placed_slots[at];
            cells_of_slot.clear();
            prism_cells(grid_, one.corner, one.along_ab, one.along_ac, one.side, reach_[part],
                        cap_.data() + static_cast<std::size_t>(part) * stride, &cells_of_slot);
            for (const std::uint32_t cell : cells_of_slot) {
                entry_cell.push_back(cell);
                entry_at.push_back(at);
            }
        }
    }
    entry_start[parts_] = static_cast<std::uint32_t>(entry_cell.size());

    slot_start_.assign(static_cast<std::size_t>(parts_) * stride, 0);
    std::vector<std::uint32_t> counts(static_cast<std::size_t>(grid_.cells), 0);
    std::uint32_t base = 0;
    for (std::uint32_t part = 0; part < parts_; part++) {
        std::fill(counts.begin(), counts.end(), 0);
        for (std::uint32_t entry = entry_start[part]; entry < entry_start[part + 1]; entry++)
            counts[entry_cell[entry]] += 1;
        std::uint32_t running = base;
        for (std::size_t cell = 0; cell < grid_.cells; cell++) {
            slot_start_[static_cast<std::size_t>(part) * stride + cell] = running;
            running += counts[cell];
        }
        slot_start_[static_cast<std::size_t>(part) * stride + grid_.cells] = running;
        base = running;
    }
    slot_at_.assign(base, 0);
    std::vector<std::uint32_t> cursor = slot_start_;
    for (std::uint32_t part = 0; part < parts_; part++) {
        for (std::uint32_t entry = entry_start[part]; entry < entry_start[part + 1]; entry++)
            slot_at_[cursor[static_cast<std::size_t>(part) * stride + entry_cell[entry]]++] = entry_at[entry];
    }

    //   The vertices standing in each cell.
    vertex_start_.assign(stride, 0);
    std::fill(counts.begin(), counts.end(), 0);
    for (std::size_t vertex = 0; vertex < positions.size(); vertex++)
        counts[grid_.cell_of(positions[vertex])] += 1;
    std::uint32_t running = 0;
    for (std::size_t cell = 0; cell < grid_.cells; cell++) {
        vertex_start_[cell] = running;
        running += counts[cell];
    }
    vertex_start_[grid_.cells] = running;
    cell_vertices_.assign(running, 0);
    cursor.assign(vertex_start_.begin(), vertex_start_.end() - 1);
    for (std::size_t vertex = 0; vertex < positions.size(); vertex++)
        cell_vertices_[cursor[grid_.cell_of(positions[vertex])]++] = static_cast<std::uint32_t>(vertex);

    //   Which parts each cell holds at least one slot of.
    parts_start_.assign(stride, 0);
    std::fill(counts.begin(), counts.end(), 0);
    for (std::uint32_t part = 0; part < parts_; part++) {
        for (std::size_t cell = 0; cell < grid_.cells; cell++) {
            if (slot_start_[static_cast<std::size_t>(part) * stride + cell + 1] !=
                slot_start_[static_cast<std::size_t>(part) * stride + cell])
                counts[cell] += 1;
        }
    }
    running = 0;
    for (std::size_t cell = 0; cell < grid_.cells; cell++) {
        parts_start_[cell] = running;
        running += counts[cell];
    }
    parts_start_[grid_.cells] = running;
    cell_parts_.assign(running, 0);
    cursor.assign(parts_start_.begin(), parts_start_.end() - 1);
    for (std::uint32_t part = 0; part < parts_; part++) {
        for (std::size_t cell = 0; cell < grid_.cells; cell++) {
            if (slot_start_[static_cast<std::size_t>(part) * stride + cell + 1] !=
                slot_start_[static_cast<std::size_t>(part) * stride + cell])
                cell_parts_[cursor[cell]++] = part;
        }
    }
}

const std::uint32_t *PenetrationCells::slots_of(std::uint32_t cell, std::uint32_t part, std::uint32_t *count) const {
    const std::size_t stride = static_cast<std::size_t>(grid_.cells) + 1;
    if (part >= parts_ || cell >= grid_.cells) {
        *count = 0;
        return nullptr;
    }
    const std::size_t at = static_cast<std::size_t>(part) * stride + cell;
    *count = slot_start_[at + 1] - slot_start_[at];
    return slot_at_.data() + slot_start_[at];
}

const std::uint32_t *PenetrationCells::parts_of(std::uint32_t cell, std::uint32_t *count) const {
    if (cell >= grid_.cells) {
        *count = 0;
        return nullptr;
    }
    *count = parts_start_[cell + 1] - parts_start_[cell];
    return cell_parts_.data() + parts_start_[cell];
}

const std::uint32_t *PenetrationCells::vertices_of(std::uint32_t cell, std::uint32_t *count) const {
    if (cell >= grid_.cells) {
        *count = 0;
        return nullptr;
    }
    *count = vertex_start_[cell + 1] - vertex_start_[cell];
    return cell_vertices_.data() + vertex_start_[cell];
}

}
