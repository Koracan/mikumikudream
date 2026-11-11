#pragma once

#include "session/app_session.h"
#include "session/edit_seam.h"

#include <string>

namespace mmdm {
namespace session {

class TimelineSession;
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

EditOutcome apply_camera_key_request(TimelineSession &session, const CameraKeyRequest &request);

EditOutcome apply_takeover_request(TimelineSession &session, const IkTakeoverRequest &request);

EditOutcome apply_edit_request(TimelineSession &session, const EditRequest &request,
                               const CarrierVerdict *carrier = nullptr);

EditOutcome apply_morph_edit_request(TimelineSession &session, const MorphEditRequest &request,
                                     const CarrierVerdict *carrier = nullptr);

//   场景镜头轨上的一帧：这一笔走 motion_delete_camera_key，一条键一条撤销项（撤销项由那一次算子写进撤销栈）。
EditOutcome apply_camera_delete_request(TimelineSession &session, int frame);

//   形态键的"拿掉一条记录"与撤销共用这一处实现：an_edit=true 时这一笔记到撤销栈上（删一个键是一次编辑），
//   false 时它什么都不记（撤销 / 重做自己那一趟不能再记一次）。
EditOutcome apply_morph_restore_request(TimelineSession &session, const MorphKeyRestore &restore,
                                        const CarrierVerdict *carrier = nullptr, bool an_edit = false);

}
}
