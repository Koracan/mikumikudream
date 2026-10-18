//   这一份只给会话库自己的翻译单元看：MMDM_SESSION_LIBRARY 只在 mmdm_session 这个目标编译时
//   定义（见 src/session/CMakeLists.txt）。库外的人 include 它就编译不过，错误里点出是哪一层。
#if !defined(MMDM_SESSION_LIBRARY)
#error "session/gizmo_session_internal.h is internal to the session library: only the session library may include it"
#endif
#ifndef MMDM_SESSION_GIZMO_SESSION_INTERNAL_H
#define MMDM_SESSION_GIZMO_SESSION_INTERNAL_H

//   抓手会话那一族**内部**的接口：跨文件用到的那些助手（读法与写法各只有一处定义，
//   别处只读这里的声明）。

#include "session/gizmo_session.h"

#include "eval/ik_pose.h"
#include "eval/ik_takeover.h"
#include "eval/motion_sampler.h"
#include "eval/pose_components.h"
#include "session/digest_sources.h"     // 点名要一份编辑数据摘要（经摘要算子：本仓唯一按请求算内容摘要的地方）
#include "session/viewport_scene.h"
#include "io/json_writer.h"
#include "operators/registry.h"     // log_line（日志前缀的唯一实现）

#include <cmath>
#include <cstdlib>
#include <cstring>


namespace mmdm {
namespace gui {


namespace gizmo_session_detail {

Vec3 camera_forward(const CameraParameters &camera, float aspect);
const std::vector<ModelEvaluation> &edit_pose_pass(TimelineSession &session);
bool env_bool(const char *name, bool *out);
std::string float_text(float value);
Quat key_space_rotation(const BonePose &pose);
Vec3 key_space_translation(const BonePose &pose);
std::string matrix_json(const Mat4 &matrix);
Vec3 rest_local_translation(const DeformSkeleton &skeleton, BoneIndex index);
std::string rotate_handle_refusal_text(const DeformSkeleton &skeleton, BoneIndex bone, FrameIndex frame);
std::vector<std::string> split(const std::string &text, char separator);
std::string upload_evidence_json(const GizmoUploadEvidence &evidence);
std::string vec3_values_to_text(const Vec3 &value);
Vec3 world_translation(const Mat4 &matrix);

}  // namespace gizmo_session_detail
}  // namespace gui
}  // namespace mmdm

#endif
