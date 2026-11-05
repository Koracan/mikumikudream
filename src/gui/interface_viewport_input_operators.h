#pragma once

#include <string>

#include "operators/registry.h"
#include "session/gizmo_session.h"

namespace mmdm {

struct InteractionContext;
struct ViewportSite;

namespace session {
struct ViewNavigationEvent;
class AppSession;
}

namespace gui {

class MainWindow;

//  一次真实的指针输入该走哪一条算子、带哪几个参数。参数由这里写：读这一份参数的就是下面那几条算子，
//  于是"手按的"与"探针驱动的"是同一串调用 —— 左键是拾取 / 手柄那一路，其余按钮与滚轮是导航那一路
//  （哪一类手势是导航由会话那张表说）。
struct ThePointerCall {
    const char *name;
    Params params;
};
ThePointerCall the_pointer_call_of(const session::ViewNavigationEvent &event);

//  视口那三条输入算子（把一次指针事件交给视口、把手柄上的一次指针事件交上去、按一个视口的键）的
//  参数面、拒词与实现。表仍旧只有 interface_input_operators() 一处，所以这里是"那三条怎么做"的半边。
std::string the_viewport_input_refusal(const std::string &name, const Params &values, const ReadingContext &ticket);
OperatorResult run_the_view_mouse(MainWindow &window, session::AppSession &session, const Params &values,
                                  const std::string &name, ViewportSite site);
OperatorResult run_the_gizmo_mouse(MainWindow &window, session::AppSession &session, const Params &values,
                                   const std::string &name, ViewportSite site);
OperatorResult run_the_viewport_key(MainWindow &window, session::AppSession &session, const Params &values,
                                    const std::string &name);

//  一步指针在受柄会话上的实现只有这一处：门里那三条算子带着窗口的会话进来，探针（自带一份会话的那条入口）
//  带着它自己的进来，于是"手按的、探针驱动的、脚本调的"走的是同一段。
session::GizmoOpResult the_pointer_presses(session::GizmoSession &gizmo, bool grab_armed, float px, float py,
                                           ViewportSite site, session::SelectMode mode);
session::GizmoOpResult the_pointer_drags(session::GizmoSession &gizmo, float px, float py, ViewportSite site);
session::GizmoOpResult the_pointer_lets_go(session::GizmoSession &gizmo, ViewportSite site);
//  控件那一对像素上的一次按下落在哪一处：测试注入的偏移（默认 0）也只有这一处读。
float the_pointer_offset();

}
}
