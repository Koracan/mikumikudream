module;

#include <cstddef>
#include <initializer_list>
#include <vector>

module mmdm.operator_base;

import mmdm.gizmo;
import mmdm.session;
import mmdm.types;

namespace mmdm {
namespace operators {

std::size_t HandleOverlay::bytes() const {
    std::size_t total = feedback.numeric.size() + feedback.problem.size();
    for (const auto *family : {&translate, &rotate}) {
        total += family->error.size() + family->candidates.size() * sizeof(values::GizmoHitCandidate);
        for (const auto &c : family->candidates)
            total += c.name.size() + c.path.size() * sizeof(Vec2);
    }
    return total;
}

}
}
