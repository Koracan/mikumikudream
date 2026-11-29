#pragma once

#include "core/math.h"
#include "eval/penetration_depth.h"

#include <cstdint>
#include <vector>

namespace mmdm {

//   The box a pose is cut into, and the one number that says how fine the cut is: the longest edge of the box
//   is cut into kCellsAlongTheLongestEdge cells. That number changes nothing an answer says - it is the trade
//   between the triangles a cell holds and the cells one triangle's prism meets - so it is a constant of the
//   structure and not a knob of the judgement.
struct PenetrationGrid {
    Vec3 origin{};
    float side = 1.0f;
    float inverse_side = 1.0f;
    std::int32_t count[3] = {0, 0, 0};
    std::uint32_t cells = 0;

    //   The cell a point falls in, clamped into the box: a pose that carries a limb outside the box is judged
    //   through the border cell that position falls into, which holds more triangles than it needs to and never
    //   one fewer.
    std::uint32_t cell_of(const Vec3 &point) const;
};

//   The rule every line below implements: a cell is filed under a triangle when some point of that cell stands
//   behind the triangle's side with its foot inside it at a depth in (0, reach] - that point is what the judgement
//   accepts through this triangle, so a cell such a point stands in and the structure does not name is a crossing
//   the traversal would never offer. A cell filed without such a point costs one test the judgement rejects and no
//   answer, which is why every bound here runs wide and none of them narrow.
//
//   Every cell such a point can stand in, appended to out. caps is the deepest a vertex standing in a cell can
//   be counted at, per cell, and a cell whose cap is shallower than the slab being walked is not filed at all:
//   no vertex of it could be judged at that depth, and the entry would be walked by every query of the cell.
void prism_cells(const PenetrationGrid &grid, const Vec3 &corner, const Vec3 &along_ab, const Vec3 &along_ac,
                 const Vec3 &side, float reach, const float *caps, std::vector<std::uint32_t> *out);

//   One pose cut into cells, twice over: the cells each part's triangles can press into, and the cells its
//   vertices stand in. The first turns one (vertex, part) query into the few triangles of a single cell
//   instead of the whole part; the second turns one part into the vertices it has to be judged against.
class PenetrationCells {
  public:
    //   Cut this pose into cells. The reach of a part is the radius asked for over the deepest rest depth that part
    //   already has on a vertex, because that is the furthest any of its triangles can be counted from - and it is
    //   the radius and not a constant, so the reading of the rest depths themselves, which has no radius over it,
    //   fills the same cells from the same rule.
    //   may_move marks the vertices the call can carry, or is null for a call that moves none: a vertex carried into
    //   a cell is judged there under its own bound, so those bounds reach the cells it can be carried into and not
    //   only the one it stands in.
    void build(const PenetrationFacts &facts, const PenetrationIndex &placed, const std::vector<Vec3> &positions,
               double radius, const std::vector<std::uint8_t> *may_move = nullptr);
    const PenetrationGrid &grid() const { return grid_; }
    std::uint32_t parts() const { return parts_; }
    float reach_of(std::uint32_t part) const { return part < reach_.size() ? reach_[part] : 0.0f; }
    //   The deepest a vertex standing in a cell can be counted at, per part: the radius over the deepest rest depth
    //   that part has on a vertex the cell can be judged through.
    const float *caps_of(std::uint32_t part) const {
        return cap_.data() +
               static_cast<std::size_t>(part < parts_ ? part : 0) * (static_cast<std::size_t>(grid_.cells) + 1);
    }
    //   The slots of one part a vertex standing in this cell is judged against, in the order the part's tree
    //   visits them; the parts this cell holds at least one slot of; and the vertices standing in it.
    const std::uint32_t *slots_of(std::uint32_t cell, std::uint32_t part, std::uint32_t *count) const;
    const std::uint32_t *parts_of(std::uint32_t cell, std::uint32_t *count) const;
    const std::uint32_t *vertices_of(std::uint32_t cell, std::uint32_t *count) const;
    //   Where one slot sits in that order. Two equally shallow triangles are told apart by the order the tree
    //   visited them in, so a walk that has to name the triangle the tree named walks in this order.
    std::uint32_t visit_rank(std::uint32_t part, std::uint32_t at) const { return rank_[rank_start_[part] + at]; }
    const std::uint32_t *visit_order(std::uint32_t part) const { return order_.data() + order_start_[part]; }

  private:
    PenetrationGrid grid_;
    std::uint32_t parts_ = 0;
    std::vector<float> reach_;
    std::vector<float> cap_;
    std::vector<std::uint32_t> slot_start_;
    std::vector<std::uint32_t> slot_at_;
    std::vector<std::uint32_t> parts_start_;
    std::vector<std::uint32_t> cell_parts_;
    std::vector<std::uint32_t> vertex_start_;
    std::vector<std::uint32_t> cell_vertices_;
    std::vector<std::uint32_t> order_start_;
    std::vector<std::uint32_t> order_;
    std::vector<std::uint32_t> rank_start_;
    std::vector<std::uint32_t> rank_;
};

}
