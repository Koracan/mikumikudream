// 票 16：选择与操作器的命令行外壳（--gizmo-dump / --gizmo-probe）。
//
// 两个模式（与票 14/15 同一条形状：**数据路径**与**控件路径**各有一条无头可验的缝）：
//
//   * --gizmo-dump <file.json> —— **数据路径**：不建任何 Qt 对象，把 --gizmo-op 里的脚本
//     （拾取 / 选择 / 拖拽）喂给 GizmoSession，逐条打出"命中了哪根骨、走的是哪个判据、
//     拖拽输出变换的指纹、写回缝的结论"，并把整串结果写成 JSON。
//
//   * --gizmo-probe —— **控件路径**（无头）：建起与 --smoke-test **同一棵**骨架（shell.h 的
//     MainWindow），把会话挂到视口控件（gui/viewport.h）上，然后用**真的 QMouseEvent**
//     （QApplication::sendEvent）把同一串 op 跑一遍 —— 走的就是 mousePressEvent / mouseMoveEvent /
//     mouseReleaseEvent。跑完它再用同一组像素跑一次无头孪生（同一个 GizmoSession 实现），
//     把两边的变换指纹**逐位**比较，并同形地打出两串结果。
//
//     ★ 这一条就是本票的头号验收（"无头 == GUI"）★：它不是"我们保证一样"，而是两条路各自的
//     指纹在这里被逐个对照；不一致时逐条点名（第几个 op、哪个字段、两边各是什么）。
//
// 视口像素（宽高）：--gizmo-dump 用 --viewport-size 给的那两个数；--gizmo-probe 用**控件自己的**
// 尺寸（Qt 布局给的），并把它显式打在报告里 —— 于是"两条路喂的是同一组像素"在探针里是**可读**的，
// 而不是靠假设。
#pragma once

#include "gui/gizmo_session.h"

#include <QString>

#include <string>

namespace mmdm {
namespace gui {

// 本文件的模式选择（票 18 加了 Window；名字与 gui/gizmo.h 的 GizmoHandleMode（平移/旋转手柄）
// **不是**一回事：这个是"跑哪一个子命令"）。
enum class GizmoMode { None, Dump, Probe, Window };

struct GizmoArgs {
    bool requested = false;      // 命令行里真的有本票的模式开关之一
    bool help = false;           // --help 优先
    bool error = false;          // 解析失败（message + exit_code）
    int exit_code = 2;
    std::string message;
    GizmoMode mode = GizmoMode::None;
    QString dump_path;
    // ★ 票 18：真窗口那条路的两张图（**给眼睛用的**，不是判据；判据是上传字节的 sha256）★
    QString shot_path;           // --gizmo-shot <png>：跑完所有 op 之后那张
    QString shot_before_path;    // --gizmo-shot-before <png>：第一个 op 之前那张
    // ★ 票 40：跑完之后把会话持有的那份**约束图文本**写到这里（宿主保存产物；空 = 不写）★
    // 为什么是宿主写：与动作字节同一条口径（算子的 invoke 不写文件，产物是宿主的）。
    QString ik_graph_out;        // --ik-graph-out <path.ikgraph>
    GizmoSessionRequest session;
};

// 三条纪律（与票 14/15/28 的解析**同一条**）：
//   * 两个模式开关一个都不在命令行里时，它**完全不管**命令行（既有形状一个字都没变）；
//   * 接管之后与别的模式互斥 ⇒ rc=1 并点名；
//   * 未知参数 ⇒ rc=2（与主循环同码）。
GizmoArgs parse_gizmo_args(int argc, char **argv);

// --help 里那一段（与 main.cpp 的用法文本拼在一起）。
std::string gizmo_usage_text();

// 执行（按 mode 分派；probe 自己建 QApplication）。返回值就是进程退出码。
int run_gizmo_mode(const GizmoArgs &args, int argc, char **argv);

}  // namespace gui
}  // namespace mmdm
