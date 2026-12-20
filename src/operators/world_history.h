#pragma once

#include "core/merkle.h"
#include "core/physics_profile.h"
#include "core/physics_snapshot.h"
#include "core/physics_report.h"
#include "eval/world_walk.h"
#include "session/edit_data.h"
#include "session/view.h"

#include <cstddef>
#include <memory>
#include <string>
#include <vector>

namespace mmdm {
namespace operators {

struct WorldFrameOutput {
    bool advanced = false;
    std::vector<WorldWrittenRow> written_back;

    long long bytes() const {
        return static_cast<long long>(sizeof(*this) + written_back.size() * sizeof(WorldWrittenRow));
    }
};

struct SettledFramePose {
    const std::vector<ModelEvaluation> *poses = nullptr;
    std::shared_ptr<const WorldFrameOutput> output;
    std::string refusal;
};

std::string the_export_rule_refusal(std::string_view op, const session::View &view);
SettledFramePose the_settled_pose_of_a_frame(const EditData &edit, const session::View &view, long long asked);

struct ExportWorldRead {
    std::shared_ptr<const WorldFrameOutput> output;
    bool hit = false;
    bool rebuilt = false;
    FrameIndex walked_from = -1;
    long long substeps_taken = 0;
    FrameIndex resumed_from = -1;
    long long replayed_frames = 0;
};

struct ExportWorldSummary {
    long long world_builds = 0;
    long long snapshot_restores = 0;
    long long replayed_frames = 0;
    bool hit = false;
    long long substeps = 0;
    long long steps = 0;
    long long moves = 0;
    double elapsed_ms = 0.0;
    bool has_world = false;
    PhysicsSettlingReport preroll;
};

struct ExportWorldIdentity {
    bool answered = false;
    FrameIndex frame = -1;
    Identity prefix;
    Identity state;
    bool has_state = false;
};

Identity identity_of_world_configuration(const EditData &edit, const PhysicsPrerollSettings &preroll);
ExportWorldRead export_world_frame(const EditData &edit, const GestureOverride &candidate, FrameIndex frame);
ExportWorldSummary export_world_summary();
ExportWorldIdentity export_world_identity();

struct WorldHistorySlot {
    struct Impl;
    std::unique_ptr<Impl> impl;

    WorldHistorySlot();
    ~WorldHistorySlot();
    WorldHistorySlot(const WorldHistorySlot &) = delete;
    WorldHistorySlot &operator=(const WorldHistorySlot &) = delete;

    long long bytes() const;
    bool let_it_go();
};

}
}
