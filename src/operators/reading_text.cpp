module;

#include "io/data_sink.h"
#include <concepts>
#include <optional>
#include <span>
#include <string>
#include <string_view>
#include <tuple>
#include <utility>
#include <vector>
#include <cstdint>
#include <cstddef>
#include <iterator>

module mmdm.operator_base;

import mmdm.cpu_render;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.persistent;
import mmdm.session;
import mmdm.text;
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
