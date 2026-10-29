#if !defined(MMDM_SESSION_LIBRARY)
#error "session/app_session_internal.h is internal to the session library: only the session library may include it"
#endif
#ifndef MMDM_SESSION_APP_SESSION_INTERNAL_H
#define MMDM_SESSION_APP_SESSION_INTERNAL_H

#include "session/app_session.h"

#include "core/file_ops.h"
#include "eval/pose_components.h"
#include "session/digest_sources.h"
#include "session/edit_seam.h"
#include "session/file_dialogs.h"
#include "session/phase_ledger.h"
#include "session/preview_modes.h"
#include "session/session_borrow.h"
#include "io/json_writer.h"
#include "io/nanoem_support.h"
#include "session/content_digest.h"
#include "session/session_decls.h"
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

constexpr float kAppSessionAspect = 1.6f;
//   宿主还没交像素时那一对宽高里的宽度：高度按会话自己的相机宽高比算出来，所以这一格只是一个尺度。
constexpr int kTheWidthWhenNoPixelsWereHandedIn = 1280;

std::string yes_no(bool value);
std::string the_injected_save_point();
std::string quote(const std::string &text);
std::string describe_state(const AppState &state);
std::string start_frame_hint(const AppState &state);
std::string without_fail_prefix(const std::string &text);
std::string one_line_verdict_text(const std::vector<std::string> &lines);
std::vector<std::string> dialog_notes(const FileDialogResult &answer);
GizmoSessionRequest gizmo_request_for(const TimelineSession &session, int viewport_width, int viewport_height);
GizmoSessionRequest gizmo_request_for_an_empty_scene(const TimelineSession &session, int viewport_width,
                                                     int viewport_height);
std::string number_text(double value);
std::string vec3_text(const Vec3 &value);
bool parse_float_text(const std::string &text, float *out);
bool window_no_frame_cache();
bool the_model_pin_is_live();
bool write_binary_bytes(const std::string &path, const void *data, std::size_t size, std::string *error);
std::string unnamed_operator_failure(const OperatorResult &result);
std::string file_stem(const std::string &path);
bool parse_double_text(const std::string &text, double *out);
bool parse_int_text(const std::string &text, int *out);
bool parse_signed_int_text(const std::string &text, int *out);
std::vector<std::string> split_text(const std::string &text, char separator);

}
}
}

#endif
