#pragma once

#include "gui/entries.h"
#include "session/gizmo_session.h"

#include <QString>

#include <string>

namespace mmdm {
namespace gui {

enum class GizmoMode { None, Probe, Window };

struct GizmoArgs {
    bool requested = false;
    bool error = false;
    int exit_code = 2;
    std::string message;
    GizmoMode mode = GizmoMode::None;
    QString shot_path;
    QString shot_before_path;
    //   这一跑要装进来的那两份文件：模型进池，动作与它的镜头轨各走各的门（它们不是拾取会话的事实）。
    SessionFiles files;
    GizmoSessionRequest session;
};

bool gizmo_request_from(const Entry &entry, const EntryArgs &args, GizmoArgs *out, std::string *message);

int run_gizmo_mode(const GizmoArgs &args, int argc, char **argv);

}
}
