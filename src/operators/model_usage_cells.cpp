module;
#include "core/display_options.h"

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
#include "core/gesture_override.h"
#include "core/camera.h"
#include "core/editor_camera.h"
#include <iterator>
#include "core/evaluation_model_sources.h"
#include "core/physics_profile.h"
#include "core/pose_set.h"
#include "core/project_value.h"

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
namespace values {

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
                                            const std::vector<Identity> &model_identities) {
    const ModelUsageTotals totals = model_usage_totals(evaluator);
    std::vector<ModelUsageRow> rows;
    const std::vector<SkeletonEvaluator::ModelUsage> &usage = evaluator.model_usage();
    const std::vector<ModelEvaluation> &results = evaluator.results();
    for (std::size_t index = 0; index < usage.size(); index++) {
        ModelUsageRow row;
        row.index = index;
        row.runtime_builds = usage[index].runtime_builds;
        row.sampler_builds = usage[index].sampler_builds;
        row.skins = usage[index].skins;
        row.world_matrix_updates = usage[index].world_matrix_updates;
        row.after_physics_world_matrix_updates = usage[index].after_physics_world_matrix_updates;
        row.edit_version = index < model_identities.size() ? model_identities[index].hex() : std::string();
        if (index < results.size()) {
            row.pose_serial = results[index].pose_serial;
        }
        rows.push_back(row);
    }
    return rows;
}

std::string model_usage_rebuild_json(const std::vector<ModelUsageRow> &rows) {
    TextBuilder out;
    out.literal("[");
    for (std::size_t at = 0; at < rows.size(); at++) {
        if (at != 0)
            out.literal(",");
        out.literal("{\"index\": ")
            .integer(static_cast<long long>(rows[at].index))
            .literal(", \"runtime_builds\": ")
            .integer(rows[at].runtime_builds)
            .literal(", \"sampler_builds\": ")
            .integer(rows[at].sampler_builds)
            .literal(", \"edit_version\": ")
            .text(rows[at].edit_version)
            .literal(", \"pose_serial\": ")
            .integer(rows[at].pose_serial)
            .literal("}");
    }
    out.literal("]");
    return out.take();
}

std::string model_usage_rebuild_columns(const std::vector<ModelUsageRow> &rows, const ModelUsageTotals &totals) {
    TextBuilder runtime;
    TextBuilder sampler;
    for (std::size_t at = 0; at < rows.size(); at++) {
        if (at != 0) {
            runtime.literal(",");
            sampler.literal(",");
        }
        runtime.integer(rows[at].runtime_builds);
        sampler.integer(rows[at].sampler_builds);
    }
    TextBuilder out;
    out.literal("models=")
        .integer(static_cast<long long>(rows.size()))
        .literal(" runtime_builds=")
        .integer(totals.runtime_builds)
        .literal(" sampler_builds=")
        .integer(totals.sampler_builds)
        .literal(" runtime_builds_per_model=")
        .literal(rows.empty() ? std::string_view("-") : runtime.value())
        .literal(" sampler_builds_per_model=")
        .literal(rows.empty() ? std::string_view("-") : sampler.value());
    return out.take();
}

}
}
