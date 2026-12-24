module;

#include <algorithm>
#include <stdexcept>
#include <vector>
#include <cstddef>
#include <string_view>

module mmdm.operators;

import mmdm.operator_base;
import mmdm.text;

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
