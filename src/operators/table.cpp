#include "operators/table.h"

#include "core/text_builder.h"

#include <algorithm>
#include <iterator>
#include <stdexcept>
#include <utility>

namespace mmdm {
namespace operators {

namespace {

//   One operator as it enters the table: a name, a summary a caller is told, and the data its answer holds, and no
//   more parameters or channels than a call can carry. A table that dropped one of these would answer a name it cannot
//   describe, so this layer throws instead of carrying on.
void check_one(const Operator &op) {
    if (op.name.empty())
        throw std::logic_error("an operator entered the table without a name");
    if (op.summary.empty())
        throw std::logic_error(TextBuilder()
                                   .literal("operator '")
                                   .literal(op.name)
                                   .literal("' entered the table without a summary")
                                   .take());
    if (!op.declares_data)
        throw std::logic_error(TextBuilder()
                                   .literal("operator '")
                                   .literal(op.name)
                                   .literal("' entered the table without declaring its data")
                                   .take());
    if (op.params.size() > kParamsAtMost)
        throw std::logic_error(TextBuilder()
                                   .literal("operator '")
                                   .literal(op.name)
                                   .literal("' declares more parameters than a call can carry")
                                   .take());
    for (const OperatorParam &param : op.params) {
        if (param.type == ParamType::ChannelCurves && param.values.size() > kChannelCurvesAtMost)
            throw std::logic_error(TextBuilder()
                                       .literal("operator '")
                                       .literal(op.name)
                                       .literal("' declares a channel map wider than its value")
                                       .take());
    }
}

//   The assembly: every business file of this layer answers its own operators, this is the one place that says which
//   files there are and in what order they are asked.
std::vector<Operator> assembled() {
    std::vector<Operator> table;
    const auto add = [&table](std::vector<Operator> from) {
        std::move(from.begin(), from.end(), std::back_inserter(table));
    };
    add(state_operators());
    add(row_model_operators());
    add(rig_operators());
    add(digest_operators());
    add(ledger_operators());
    add(history_operators());
    add(ik_chains_operators());
    add(ik_driving_operators());
    add(writing_operators());
    add(loaders_operators());
    add(scene_operators());
    add(edit_writes_operators());
    add(key_reads_operators());
    add(curve_plot_operators());
    add(camera_operators());
    add(frame_operators());
    add(view_writes_operators());
    add(view_reads_operators());
    add(picture_operators());
    add(gesture_writes_operators());
    add(pose_cells_operators());
    add(ik_writes_operators());
    add(external_parents_operators());
    add(ik_snapshot_operators());
    add(ik_solve_operators());
    add(export_operators());
    add(crossings_operators());
    add(bone_world_operators());
    add(json_echo_operators());
    add(viewport_steps_operators());
    std::sort(table.begin(), table.end(),
              [](const Operator &left, const Operator &right) { return left.name < right.name; });
    for (std::size_t at = 0; at < table.size(); at++) {
        check_one(table[at]);
        if (at > 0 && table[at - 1].name == table[at].name)
            throw std::logic_error(TextBuilder()
                                       .literal("two operators entered the table under one name: ")
                                       .literal(table[at].name)
                                       .take());
    }
    return table;
}

}

const OperatorTable &OperatorTable::instance() {
    static const OperatorTable table;
    return table;
}

OperatorTable::OperatorTable() : operators_(assembled()) {}

const Operator *OperatorTable::find(std::string_view name) const {
    for (const Operator &op : operators_) {
        if (op.name == name)
            return &op;
    }
    return nullptr;
}

const Operator *operator_named(std::string_view name) { return OperatorTable::instance().find(name); }

}
}
