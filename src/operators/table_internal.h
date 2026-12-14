#pragma once

#include "operators/operator.h"

#include <vector>

namespace mmdm {
namespace operators {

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

}
}
