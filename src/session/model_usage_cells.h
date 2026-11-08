#pragma once

#include "core/merkle.h"

#include "eval/skeleton_evaluator.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace session {

//   What one model of a run cost -- the state it was built with, the sampler bound to its motion, and how many
//   times the skin path ran for it -- together with the two numbers that are that model's own: which version its
//   edit data is at, and which of its poses it published last. One row per model, in scene order.
struct ModelUsageRow {
    std::size_t index = 0;
    long long runtime_builds = 0;
    long long sampler_builds = 0;
    long long skins = 0;
    //   \u8fd9\u4e00\u4efd\u6a21\u578b\u81ea\u5df1\u90a3\u4efd\u7f16\u8f91\u6570\u636e\u7684\u8eab\u4efd\uff1a\u90a3\u4efd\u503c\u7684\u5b57\u8282\u3002
    std::string edit_version;
    long long pose_serial = 0;
    //   The world matrices this model's beats wrote, and the share the trip after the physics write-back wrote.
    long long world_matrix_updates = 0;
    long long after_physics_world_matrix_updates = 0;
};

struct ModelUsageTotals {
    long long runtime_builds = 0;
    long long sampler_builds = 0;
    long long skins = 0;
    long long world_matrix_updates = 0;
    long long after_physics_world_matrix_updates = 0;
};

//   The rows are this model's own counts, never the batch's: one count for the whole batch passed off as one
//   per model is the defect these rows exist to refuse. The edit versions are the session's own per-model
//   numbers, in scene order.
std::vector<ModelUsageRow> model_usage_rows(const SkeletonEvaluator &evaluator,
                                            const std::vector<Identity> &model_identities,
                                            std::vector<std::string> *log);

//   The batch counts, each the sum of the rows above (there is no second count of the same thing).
ModelUsageTotals model_usage_totals(const SkeletonEvaluator &evaluator);

//   The rows as one JSON array.
std::string model_usage_json(const std::vector<ModelUsageRow> &rows);

//   The same rows as report columns: one total per kind and one comma separated row per model.
std::string model_usage_columns(const std::vector<ModelUsageRow> &rows, const ModelUsageTotals &totals);

//   The two rebuild cells of each row, as the session reading answers them. The skin count is not one of them: the
//   same pass that skins also bumps it, so it belongs to the assembly's own reading (and a count that another
//   request can move is not this row's fact).
std::string model_usage_rebuild_json(const std::vector<ModelUsageRow> &rows);
std::string model_usage_rebuild_columns(const std::vector<ModelUsageRow> &rows, const ModelUsageTotals &totals);

}
}
