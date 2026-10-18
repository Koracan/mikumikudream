#pragma once

//   窗口探针那条命令行自己的**方言**：--op 的每一个词、它的形状，以及印出来的那一段语法。
//
//   它住界面层，因为它说的是**窗口怎么被驱动**：那条 op 串里的每一种形状都指名"窗口里的哪一件
//   事"（点亮一行菜单、点一个像素、擦到第几帧、喂一次鼠标）—— 会话库不认识这些词，也没有一个是
//   它会话语义的一部分。定义、解析与渲染三样因此都在这一份里（一处事实一处来源）。
//
//   只有 drag: / grab: 那两条读**别人家**的语法：手柄那一族自己那套（session/gizmo_session.h 的
//   parse_gizmo_op 与 session/gizmo.h 的 gizmo_drag_grab_syntax_text），窗口这一门只是把它的两个
//   词接进来 —— 那一份留给会话库，本文件不抄第二份。
#include "session/editor_camera.h"   // ViewNavigationEvent / ViewPointerPhase / ViewPointerButton
#include "session/gizmo_session.h"   // GizmoOp + parse_gizmo_op（drag: / grab: 那两条）

#include <string>

namespace mmdm {
namespace gui {

enum class WindowOpKind {
    Trigger, OpenModel, OpenMotion, OpenProject, SaveProject, SetFrame, Undo, Redo, SelectBone,
    Pick, OutlineRow, Pose, KeyPose, Mouse,
    Assemble, ViewportLedger, Play,
    ExportBakedVmd,
    DumpBones,
    CloseWindow,   // 关窗那条路（真的发一个 Qt 关闭事件：closeEvent 里的流程就是用户按那个 X 时走的那一条）
    Console,   // console:<python 代码>：把代码交给窗口里那个控制台（同一个执行器）
    Orbit, Pan, Zoom, AlignCamera, PixelOf, ViewMouse
};

struct WindowOp {
    WindowOpKind kind = WindowOpKind::Trigger;
    std::string text;        // 原样（报告里点名用）
    std::string name;        // Trigger：动作稳定名 / KeyPose：骨名（空 = 选中的那根）
    std::string path;        // OpenModel / OpenMotion / OpenProject / SaveProject / ExportBakedVmd：
    int frame = 0;           // SetFrame / KeyPose（-1 = 用会话当前那一帧）
    int bone = -1;           // SelectBone
    float px = 0.0f, py = 0.0f;   // Pick：像素（与视口控件的坐标同一套：左上角原点、y 向下）
    int row = -1;            // OutlineRow：大纲的行号
    int count = 0;           // Play：滴答数（控件那一侧 tick 几次）
    std::string component;   // Pose：分量名（唯一那一份住在 eval/pose_components.h）
    double value = 0.0;      // Pose：那个分量要改成的新值
    GizmoOp gizmo;           // Mouse：drag / grab（与手柄那三个入口的 --op 同一套解析；语法文字也是同一份：gizmo_drag_grab_syntax_text）
    std::string code;        // Console：一段 Python（原样；报告与命令日志里点名用）
    float dx = 0.0f;         // Orbit / Pan：鼠标拖了几个像素（可以是负数）
    float dy = 0.0f;
    int steps = 0;           // Zoom：滚轮格数（正 = 上滚 = 推近；0 在解析期被拒绝）
    ViewNavigationEvent view_mouse;
};

//   一条 op 文本 -> 这一条请求。认不出来时 error 里是**完整**那段语法（帮助与拒绝读的是同一份：
//   window_op_grammar），于是"这条 op 登记了没有"只有一个答案。
bool parse_window_op(const std::string& text, WindowOp* op, std::string* error);
//   这门方言的**唯一**一份文本：窗口探针 --help 里那一段与拒绝文本的尾巴都印它。
std::string window_op_grammar();

}  // namespace gui
}  // namespace mmdm
