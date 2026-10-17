#pragma once

#include "gui/entries.h"        // Entry / EntryArgs：这一族的参数是**声明**出来的，不是手抄的
#include "session/gizmo_session.h"

#include <QString>

#include <string>

namespace mmdm {
namespace gui {

enum class GizmoMode { None, Probe, Window };

struct GizmoArgs {
    bool requested = false;      // 命令行里真的点了这一族的那一个入口
    bool error = false;          // 值层面的校验没过（message 点名是哪一条）
    int exit_code = 2;
    std::string message;
    GizmoMode mode = GizmoMode::None;
    QString shot_path;           // --shot <png>：跑完所有 op 之后那张
    QString shot_before_path;    // --shot-before <png>：第一个 op 之前那张
    GizmoSessionRequest session;
};

//   入口的参数（已经按**声明**收好了）-> 这一族要跑的那一次。值层面的校验、以及那条
//   「探针与真窗口不接数据路径的操作器」的判决都在这里，于是拒绝 = 什么都没做（退出码问
//   注册表那一份映射要）。数据路径那条操作器不属于这个程序：它是命令行那个程序的算子 gizmo_dump。
bool gizmo_request_from(const Entry &entry, const EntryArgs &args, GizmoArgs *out, std::string *message);

int run_gizmo_mode(const GizmoArgs &args, int argc, char **argv);

}  // namespace gui
}  // namespace mmdm