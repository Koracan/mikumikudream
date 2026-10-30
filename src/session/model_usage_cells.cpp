#include "session/model_usage_cells.h"

#include "core/env.h"
#include "io/json_writer.h"

#include <cstring>

namespace mmdm {
namespace gui {
namespace {

constexpr const char *kCountsFromTheBatchEnv = "MMDM_MODEL_COUNTS_FROM_THE_BATCH";
constexpr const char *kPoseSerialFromTheBatchEnv = "MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH";

bool an_injection_is_on(const char *name) {
    const char *text = mmdm::environment(name);
    return text != nullptr && std::strcmp(text, "1") == 0;
}

}

ModelUsageTotals model_usage_totals(const SkeletonEvaluator &evaluator) {
    ModelUsageTotals totals;
    totals.runtime_builds = evaluator.runtime_builds();
    totals.sampler_builds = evaluator.sampler_builds();
    totals.skins = evaluator.skins();
    totals.world_matrix_updates = evaluator.world_matrix_updates();
    totals.after_physics_world_matrix_updates = evaluator.after_physics_world_matrix_updates();
    return totals;
}

std::vector<ModelUsageRow> model_usage_rows(const SkeletonEvaluator &evaluator,
                                            const std::vector<long long> &model_edit_versions,
                                            std::vector<std::string> *log) {
    const bool counts_from_the_batch = an_injection_is_on(kCountsFromTheBatchEnv);
    const bool pose_serial_from_the_batch = an_injection_is_on(kPoseSerialFromTheBatchEnv);
    const ModelUsageTotals totals = model_usage_totals(evaluator);
    std::vector<ModelUsageRow> rows;
    const std::vector<SkeletonEvaluator::ModelUsage> &usage = evaluator.model_usage();
    const std::vector<ModelEvaluation> &results = evaluator.results();
    for (std::size_t index = 0; index < usage.size(); index++) {
        ModelUsageRow row;
        row.index = index;
        row.runtime_builds = counts_from_the_batch ? totals.runtime_builds : usage[index].runtime_builds;
        row.sampler_builds = counts_from_the_batch ? totals.sampler_builds : usage[index].sampler_builds;
        row.skins = counts_from_the_batch ? totals.skins : usage[index].skins;
        row.world_matrix_updates = usage[index].world_matrix_updates;
        row.after_physics_world_matrix_updates = usage[index].after_physics_world_matrix_updates;
        row.edit_version = index < model_edit_versions.size() ? model_edit_versions[index] : 0;
        if (index < results.size()) {
            row.pose_serial = pose_serial_from_the_batch ? evaluator.pose_serial() : results[index].pose_serial;
        }
        rows.push_back(row);
    }
    if (log != nullptr && counts_from_the_batch) {
        log->push_back(std::string("[WARN] timeline: $") + kCountsFromTheBatchEnv +
                       "=1 is injected: every model reports the BATCH count instead of its own, so the per-model"
                       " rows cannot tell one model from another. This is a TEST INJECTION (counter-proof: one"
                       " count for the whole batch must not pass as one per model), not a normal path.");
    }
    if (log != nullptr && pose_serial_from_the_batch) {
        log->push_back(std::string("[WARN] timeline: $") + kPoseSerialFromTheBatchEnv +
                       "=1 is injected: every model reports the MERGED pose number instead of its own, so a row"
                       " cannot say which model's pose moved. This is a TEST INJECTION (counter-proof: one pose"
                       " number for the whole batch must not pass as one per model), not a normal path.");
    }
    return rows;
}

std::string model_usage_json(const std::vector<ModelUsageRow> &rows) {
    std::string out = "[";
    for (std::size_t at = 0; at < rows.size(); at++) {
        if (at != 0)
            out += ",";
        out += "{\"index\": " + json::integer(static_cast<long long>(rows[at].index));
        out += ", \"runtime_builds\": " + json::integer(rows[at].runtime_builds);
        out += ", \"sampler_builds\": " + json::integer(rows[at].sampler_builds);
        out += ", \"skins\": " + json::integer(rows[at].skins);
        out += ", \"world_matrix_updates\": " + json::integer(rows[at].world_matrix_updates);
        out +=
            ", \"after_physics_world_matrix_updates\": " + json::integer(rows[at].after_physics_world_matrix_updates);
        out += ", \"edit_version\": " + json::integer(rows[at].edit_version);
        out += ", \"pose_serial\": " + json::integer(rows[at].pose_serial) + "}";
    }
    return out + "]";
}

std::string model_usage_rebuild_json(const std::vector<ModelUsageRow> &rows) {
    std::string out = "[";
    for (std::size_t at = 0; at < rows.size(); at++) {
        if (at != 0)
            out += ",";
        out += "{\"index\": " + json::integer(static_cast<long long>(rows[at].index));
        out += ", \"runtime_builds\": " + json::integer(rows[at].runtime_builds);
        out += ", \"sampler_builds\": " + json::integer(rows[at].sampler_builds);
        out += ", \"edit_version\": " + json::integer(rows[at].edit_version);
        out += ", \"pose_serial\": " + json::integer(rows[at].pose_serial) + "}";
    }
    return out + "]";
}

std::string model_usage_rebuild_columns(const std::vector<ModelUsageRow> &rows, const ModelUsageTotals &totals) {
    std::string runtime;
    std::string sampler;
    for (std::size_t at = 0; at < rows.size(); at++) {
        const std::string separator = at == 0 ? std::string() : ",";
        runtime += separator + std::to_string(rows[at].runtime_builds);
        sampler += separator + std::to_string(rows[at].sampler_builds);
    }
    return "models=" + std::to_string(rows.size()) + " runtime_builds=" + std::to_string(totals.runtime_builds) +
           " sampler_builds=" + std::to_string(totals.sampler_builds) +
           " runtime_builds_per_model=" + (runtime.empty() ? std::string("-") : runtime) +
           " sampler_builds_per_model=" + (sampler.empty() ? std::string("-") : sampler);
}

std::string model_usage_columns(const std::vector<ModelUsageRow> &rows, const ModelUsageTotals &totals) {
    std::string runtime;
    std::string sampler;
    std::string skins;
    std::string world;
    std::string after_physics;
    for (std::size_t at = 0; at < rows.size(); at++) {
        const std::string separator = at == 0 ? std::string() : ",";
        runtime += separator + std::to_string(rows[at].runtime_builds);
        sampler += separator + std::to_string(rows[at].sampler_builds);
        skins += separator + std::to_string(rows[at].skins);
        world += separator + std::to_string(rows[at].world_matrix_updates);
        after_physics += separator + std::to_string(rows[at].after_physics_world_matrix_updates);
    }
    return "models=" + std::to_string(rows.size()) + " runtime_builds=" + std::to_string(totals.runtime_builds) +
           " sampler_builds=" + std::to_string(totals.sampler_builds) + " skins=" + std::to_string(totals.skins) +
           " runtime_builds_per_model=" + (runtime.empty() ? std::string("-") : runtime) +
           " sampler_builds_per_model=" + (sampler.empty() ? std::string("-") : sampler) +
           " skins_per_model=" + (skins.empty() ? std::string("-") : skins) +
           " world_matrix_updates=" + std::to_string(totals.world_matrix_updates) +
           " after_physics_world_matrix_updates=" + std::to_string(totals.after_physics_world_matrix_updates) +
           " world_matrix_updates_per_model=" + (world.empty() ? std::string("-") : world) +
           " after_physics_world_matrix_updates_per_model=" +
           (after_physics.empty() ? std::string("-") : after_physics);
}

}
}
