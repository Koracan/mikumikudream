#pragma once

#include "session/app_session.h"

#include <string>

namespace mmdm {
namespace session {

struct GizmoGesture;

//  四条编辑动作的实现，住在会话之上：它们只读会话的公开读数与它那一半时间线，并把这一次调用的答案写好
//  （收尾那一下写的是宿主那一格"上一句判词"）。声明表里 delete_key / camera_set_key / edit_camera /
//  edit_pose 四行指着的就是这里。
AppOutcome delete_key(AppSession &session, AppVerdict *verdict, const std::string &action);
AppOutcome camera_set_key(AppSession &session, AppVerdict *verdict, int frame, const Vec3 &look_at, const Vec3 &angle,
                          float distance, float fov_degrees, bool perspective, const std::string &action);
AppOutcome edit_camera(AppSession &session, AppVerdict *verdict, const std::string &component, double value,
                       const std::string &action);
AppOutcome preview_camera_component(AppSession &session, AppVerdict *verdict, const std::string &component,
                                    double value, const std::string &action);
AppOutcome edit_pose(AppSession &session, AppVerdict *verdict, GizmoGesture &gesture, const std::string &component,
                     double value, const std::string &action);
AppOutcome preview_pose_component(AppSession &session, AppVerdict *verdict, const std::string &component, double value,
                                  const std::string &action);

}
}
