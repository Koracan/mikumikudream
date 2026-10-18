//   这一份只给会话库自己的翻译单元看：MMDM_SESSION_LIBRARY 只在 mmdm_session 这个目标编译时
//   定义（见 src/session/CMakeLists.txt）。库外的人 include 它就编译不过，错误里点出是哪一层。
#if !defined(MMDM_SESSION_LIBRARY)
#error "session/app_session_internal.h is internal to the session library: only the session library may include it"
#endif
#ifndef MMDM_SESSION_APP_SESSION_INTERNAL_H
#define MMDM_SESSION_APP_SESSION_INTERNAL_H

//   会话本体那一份**内部**的接口：跨文件用到的那些助手与那一格常量（定义各自仍只有一处 —— 都住
//   会话本体那一份里，别处只读这里的声明）。

#include "session/app_session.h"

#include "core/file_ops.h"
#include "eval/pose_components.h"   // 那七个分量名 -> 字段按槽位取（唯一那一份声明）
#include "session/digest_sources.h"    // 摘要算子的宿主视图（三个作用域各自由谁喂字节）
#include "session/edit_seam.h"          // 点名要来的产物读数（product_evidence：那**一个**编码器）
#include "session/file_dialogs.h"      // 对话框那一族的两个类型 + "问人"那一半的签名（实现在界面层）
#include "session/phase_ledger.h"   // 分相累计：状态与日志那一相，以及会话换上来时的清零
// 预览模式那一格的缺省：会话自己那一格（初值 = 导出预览，见 AppSession）。
#include "session/preview_modes.h"
#include "session/session_borrow.h"   // 借哪一份场景由算子自己的声明决定（读的人只拿只读视图）
#include "io/json_writer.h"
#include "io/nanoem_support.h"
#include "session/content_digest.h"   // 摘要算子的名字与作用域闭集（声明与实现读同一份）
#include "session/session_decls.h"    // 会话上那些动作的唯一声明表：会话账与前端记录那条分界读它
#include "operators/progress.h"
#include "operators/registry.h"
#include "report/digest.h"

#include <cctype>
#include <chrono>
#include <cstdlib>
#include <deque>
#include <filesystem>
#include <fstream>
#include <memory>
#include <mutex>
#include <thread>
#include <utility>

namespace mmdm {
namespace gui {


namespace app_session_detail {


// 窗口**不点名**子步数 N：那一个数由 profile 决定（timeline.cpp 取 profile 自己的默认）——
// 「GUI 的 2」会让同一份 profile 在窗口与命令行上变成两个物理离散化。
//
//
constexpr float kAppSessionAspect = 1.6f;   // 会话相机默认 aspect（1.6 = 1280/800）；不是装配的 aspect——那个来自真实控件像素，只有命令行那两条路用它

std::string yes_no(bool value);
std::string the_injected_save_point();
std::string quote(const std::string &text);
std::string describe_state(const AppState &state);
std::string start_frame_hint(const AppState &state);
std::string without_fail_prefix(const std::string &text);
std::string one_line_verdict_text(const std::vector<std::string> &lines);
std::vector<std::string> dialog_notes(const FileDialogResult &answer);
GizmoSessionRequest gizmo_request_for(const TimelineSession &session, const std::string &model_path,
                                      int viewport_width, int viewport_height);
std::string number_text(double value);
std::string vec3_text(const Vec3 &value);
bool parse_float_text(const std::string &text, float *out);
bool window_no_frame_cache();
bool the_model_pin_is_live();
bool write_binary_bytes(const std::string &path, const void *data, std::size_t size,
                        std::string *error);
std::string unnamed_operator_failure(const OperatorResult &result);
std::string file_stem(const std::string &path);
bool parse_double_text(const std::string &text, double *out);
bool parse_int_text(const std::string &text, int *out);
bool parse_signed_int_text(const std::string &text, int *out);
std::vector<std::string> split_text(const std::string &text, char separator);

}  // namespace app_session_detail
}  // namespace gui
}  // namespace mmdm

#endif
