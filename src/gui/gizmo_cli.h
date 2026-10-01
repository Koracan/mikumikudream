#pragma once

#include "gui/gizmo_session.h"

#include <QString>

#include <string>

namespace mmdm {
namespace gui {

enum class GizmoMode { None, Dump, Probe, Window };

struct GizmoArgs {
    bool requested = false;      // 命令行里真的出现了它的模式开关之一
    bool help = false;           // --help 优先
    bool error = false;          // 解析失败（message + exit_code）
    int exit_code = 2;
    std::string message;
    GizmoMode mode = GizmoMode::None;
    QString dump_path;
    QString shot_path;           // --gizmo-shot <png>：跑完所有 op 之后那张
    QString shot_before_path;    // --gizmo-shot-before <png>：第一个 op 之前那张
    QString ik_graph_out;        // --ik-graph-out <path.ikgraph>
    GizmoSessionRequest session;
};

GizmoArgs parse_gizmo_args(int argc, char **argv);

std::string gizmo_usage_text();

int run_gizmo_mode(const GizmoArgs &args, int argc, char **argv);

}  // namespace gui
}  // namespace mmdm
