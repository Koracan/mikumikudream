#include "session/model_usage_cells.h"

#include "core/env.h"
#include "io/json_writer.h"

#include <cstring>

namespace mmdm {
namespace gui {
namespace {

constexpr const char *kCountsFromTheBatchEnv = "MMDM_MODEL_COUNTS_FROM_THE_BATCH";

bool the_counts_are_taken_from_the_batch() {
    const char *text = mmdm::environment(kCountsFromTheBatchEnv);
    return text != nullptr && std::strcmp(text, "1") == 0;
}

}

ModelUsageTotals model_usage_totals(const SkeletonEvaluator &evaluator) {
    ModelUsageTotals totals;
    totals.runtime_builds = evaluator.runtime_builds();
    totals.sampler_builds = evaluator.sampler_builds();
    totals.skins = evaluator.skins();
    return totals;
}

std::vector<ModelUsageRow> model_usage_rows(const SkeletonEvaluator &evaluator, std::vector<std::string> *log) {
    const bool from_the_batch = the_counts_are_taken_from_the_batch();
    const ModelUsageTotals totals = model_usage_totals(evaluator);
    std::vector<ModelUsageRow> rows;
    const std::vector<SkeletonEvaluator::ModelUsage> &usage = evaluator.model_usage();
    for (std::size_t index = 0; index < usage.size(); index++) {
        ModelUsageRow row;
        row.index = index;
        row.runtime_builds = from_the_batch ? totals.runtime_builds : usage[index].runtime_builds;
        row.sampler_builds = from_the_batch ? totals.sampler_builds : usage[index].sampler_builds;
        row.skins = from_the_batch ? totals.skins : usage[index].skins;
        rows.push_back(row);
    }
    if (from_the_batch && log != nullptr) {
        log->push_back(std::string("[WARN] timeline: $") + kCountsFromTheBatchEnv +
                       "=1 is injected: every model reports the BATCH count instead of its own, so the per-model"
                       " rows cannot tell one model from another. This is a TEST INJECTION (counter-proof: one"
                       " count for the whole batch must not pass as one per model), not a normal path.");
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
        out += ", \"skins\": " + json::integer(rows[at].skins) + "}";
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
        out += ", \"sampler_builds\": " + json::integer(rows[at].sampler_builds) + "}";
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
    for (std::size_t at = 0; at < rows.size(); at++) {
        const std::string separator = at == 0 ? std::string() : ",";
        runtime += separator + std::to_string(rows[at].runtime_builds);
        sampler += separator + std::to_string(rows[at].sampler_builds);
        skins += separator + std::to_string(rows[at].skins);
    }
    return "models=" + std::to_string(rows.size()) + " runtime_builds=" + std::to_string(totals.runtime_builds) +
           " sampler_builds=" + std::to_string(totals.sampler_builds) + " skins=" + std::to_string(totals.skins) +
           " runtime_builds_per_model=" + (runtime.empty() ? std::string("-") : runtime) +
           " sampler_builds_per_model=" + (sampler.empty() ? std::string("-") : sampler) +
           " skins_per_model=" + (skins.empty() ? std::string("-") : skins);
}

}
}
