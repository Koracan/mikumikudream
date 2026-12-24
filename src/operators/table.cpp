module;
#include "core/project_value.h"
#include "core/gesture_override.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"

#include <algorithm>
#include <iterator>
#include <stdexcept>
#include <utility>
#include <optional>
#include <string>
#include <vector>
#include "io/data_sink_declaring.h"
#include "core/camera.h"
#include <array>
#include <cstddef>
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
#include <span>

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

//   One operator as it enters the table: a name, a summary a caller is told, the data its answer holds, and no channel
//   map wider than its value. A table that dropped one of these would answer a name it cannot describe, so this layer
//   throws instead of carrying on.
void check_one(const Operator &op) {
    const std::string_view name = name_of(op.id);
    if (name.empty())
        throw std::logic_error("an operator entered the table without a name");
    if (op.summary.empty())
        throw std::logic_error(
            TextBuilder().literal("operator '").literal(name).literal("' entered the table without a summary").take());
    for (const OperatorParam &param : op.params) {
        if (param.type == ParamType::ChannelCurves && param.values.size() > kChannelCurvesAtMost)
            throw std::logic_error(TextBuilder()
                                       .literal("operator '")
                                       .literal(name)
                                       .literal("' declares a channel map wider than its value")
                                       .take());
    }
}

std::vector<Operator> assembled() {
    std::vector<Operator> table;
#define MMDM_CALL(id, fields) table.push_back(op::id::describe());
#include "operators/catalog.inc"
#undef MMDM_CALL
    std::sort(table.begin(), table.end(),
              [](const Operator &left, const Operator &right) { return name_of(left.id) < name_of(right.id); });
    for (std::size_t at = 0; at < table.size(); at++) {
        check_one(table[at]);
        if (at > 0 && name_of(table[at - 1].id) == name_of(table[at].id))
            throw std::logic_error(TextBuilder()
                                       .literal("two operators entered the table under one name: ")
                                       .literal(name_of(table[at].id))
                                       .take());
    }
    return table;
}

}

const OperatorTable &OperatorTable::instance() {
    static const OperatorTable table;
    return table;
}

OperatorTable::OperatorTable() : operators_(assembled()) {
    for (std::size_t at = 0; at < operators_.size(); at++)
        by_id_[static_cast<std::size_t>(operators_[at].id)] = at;
}

const Operator *OperatorTable::find(std::string_view name) const {
    const auto at = std::lower_bound(operators_.begin(), operators_.end(), name,
                                     [](const Operator &op, std::string_view one) { return name_of(op.id) < one; });
    if (at == operators_.end() || name_of(at->id) != name)
        return nullptr;
    return &*at;
}

const Operator &OperatorTable::get(OperatorId id) const { return operators_[by_id_[static_cast<std::size_t>(id)]]; }

}
}
