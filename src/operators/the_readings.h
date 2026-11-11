#pragma once

#include "core/viewport_site.h"
#include "session/app_export.h"
#include "session/app_session.h"

#include <cstddef>

namespace mmdm {
namespace session {

class AppSession;
struct GizmoGesture;

//  第二批读数各只有一处实现，住在算子层这一侧：它们的答案由三份值与宿主持有的派生存储算出来，会话上不再有
//  同名的方法。其中导出进度要读会话自己的作业表、属性要读会话自己算出的选中形态，这两格是仅有的两处仍要
//  会话上那几格的事实，逐格声明在 app_session.h 的 friend 那一处。
AppExportProgressReport the_export_progress(const AppSession &session);
//  只答手里那一张（最近一次装配落进宿主那一格的那一份），一格都不重新装配。
AppAppearance the_appearance(const AppSession &session, ViewportSite site);
//  点名那一份模型的产物：它动作的那一份字节、字节数与它们的 sha256。
AppEvidence the_evidence(const AppSession &session, std::size_t model);
//  相机图形在这一对像素上的读数：画不画、注视点落在哪个像素、圆点画多大。
AppCameraGizmo the_camera_gizmo(const AppSession &session, const GizmoGesture &gesture, ViewportSite site);
//  手柄那一层在这一次调用的那一对像素上的整份读数：它画的手柄、相机图形、按哪一份取景布局、手上那一份编辑数据。
AppGizmoReading the_handles(AppSession &session, GizmoGesture &gesture, ViewportSite site);
//  属性面板这一帧的几格：选中那根骨的七格、选中那条形态的权重、场景相机这一帧的取景。
AppProperties the_properties(AppSession &session, GizmoGesture &gesture);

}
}
