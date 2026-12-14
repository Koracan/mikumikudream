#pragma once

#include "operators/operator.h"

#include <string_view>
#include <vector>

namespace mmdm {
namespace operators {

//   The one table of operators a call can name: assembled once out of this layer's business files, ordered by name, and
//   read-only from then on. Nothing adds an operator after it stands, so two operators cannot carry one name.
class OperatorTable {
  public:
    static const OperatorTable &instance();

    //   The operator a name stands for, or nothing: the table not carrying the name is the whole of what "no such
    //   operator" means here.
    const Operator *find(std::string_view name) const;

    const std::vector<Operator> &operators() const { return operators_; }

  private:
    OperatorTable();

    std::vector<Operator> operators_;
};

//   One declaration per business file of this layer: the operators that file puts in the table, in the order it names
//   them.
std::vector<Operator> state_operators();
std::vector<Operator> row_model_operators();
std::vector<Operator> rig_operators();
std::vector<Operator> digest_operators();
std::vector<Operator> ledger_operators();
std::vector<Operator> history_operators();
std::vector<Operator> ik_chains_operators();
std::vector<Operator> ik_driving_operators();
std::vector<Operator> writing_operators();
std::vector<Operator> loaders_operators();
std::vector<Operator> scene_operators();
std::vector<Operator> edit_writes_operators();
std::vector<Operator> key_reads_operators();
std::vector<Operator> curve_plot_operators();
std::vector<Operator> camera_operators();
std::vector<Operator> frame_operators();
std::vector<Operator> view_writes_operators();
std::vector<Operator> view_reads_operators();
std::vector<Operator> picture_operators();
std::vector<Operator> gesture_writes_operators();
std::vector<Operator> pose_cells_operators();
std::vector<Operator> ik_writes_operators();
std::vector<Operator> external_parents_operators();
std::vector<Operator> ik_snapshot_operators();
std::vector<Operator> ik_solve_operators();
std::vector<Operator> export_operators();
std::vector<Operator> crossings_operators();
std::vector<Operator> bone_world_operators();
std::vector<Operator> json_echo_operators();
std::vector<Operator> viewport_steps_operators();

//   The declaration a name stands for: the one source every front fills a call against, and the reason a Params never
//   spells a name of its own. A name the table does not carry answers nothing, so what it fills is refused by the door
//   as the unknown operator it is.
const Operator *operator_named(std::string_view name);

//   The same fill for a front that knows the call by its name: the declaration is resolved here, and a name the table
//   does not carry fills nothing, so the door refuses the unknown call it always refused.
template <class Value>
void put_param(Params &params, std::string_view operator_name, std::string_view param_name, const Value &value) {
    if (const Operator *op = operator_named(operator_name))
        put_param(params, *op, param_name, value);
}

}
}
