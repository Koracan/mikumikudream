#include "session/app_session.h"
#include "core/env.h"

#include "core/file_ops.h"
#include "cpu_render/renderer.h"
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

#include "session/app_session_internal.h"

using namespace mmdm::gui::app_session_detail;

namespace mmdm {
namespace gui {

const char *const kAppSessionProfileDefault = "stable";

namespace app_session_detail {

std::string yes_no(bool value) { return value ? "1" : "0"; }

std::string the_injected_save_point() {
    const char *value = mmdm::environment("MMDM_SESSION_DIRTY");
    if (value == nullptr || *value == '\0')
        return std::string();
    static bool warned = false;
    if (!warned) {
        warned = true;
        std::fprintf(stderr,
                     "[WARN] $MMDM_SESSION_DIRTY=%s is injected: the save point cell of this run is pinned to"
                     " that value (a TEST INJECTION, not a normal path).\n",
                     value);
        std::fflush(stderr);
    }
    return std::string(value);
}

std::string quote(const std::string &text) { return std::string("'") + text + "'"; }

std::string describe_state(const AppState &state) {
    std::string text;
    text += "has_session=" + yes_no(state.has_session);
    text += " has_model=" + yes_no(state.has_model);
    text += " has_motion=" + yes_no(state.has_motion);
    text += " frame=" + std::to_string(state.frame);
    text += " start=" + std::to_string(state.start_frame);
    text += " end=" + std::to_string(state.end_frame);
    text += " load_end=" + std::to_string(state.load_end_frame);
    text += " undo_depth=" + std::to_string(state.undo_depth);
    text += " undo_cursor=" + std::to_string(state.undo_cursor);
    text += " selected_bone=" + std::to_string(state.selected_bone);
    text += " selected_name=" + quote(state.selected_bone_name);
    text += " bones=" + std::to_string(state.bones);
    text += " account_lines=" + std::to_string(state.account_lines);
    text += " model=" + quote(state.model_name);
    text += " from_project=" + yes_no(state.from_project);
    text += " project=" + quote(state.project_path);
    text += " profile=" + (state.profile.empty() ? "-" : state.profile);
    text += " profile_origin=" + (state.profile_origin.empty() ? "-" : state.profile_origin);
    text += " physics=" + std::string(state.physics ? "on" : "off");
    text += " substeps=" + std::to_string(state.substeps);
    text += " preview=" + (state.preview.empty() ? std::string("-") : state.preview);
    text += " dirty=" + yes_no(state.dirty);
    return text;
}

std::string start_frame_hint(const AppState &state) {
    if (state.preview != kPreviewRealTime)
        return std::string();
    return " | start_frame_hint=timeline.start_frame_does_not_decide_the_copy start_frame=" +
           std::to_string(state.start_frame) + " world_start=" + world_start_point_text(WorldStartPoint::CurrentState) +
           " (in the real-time preview the start frame does not decide the copy you are looking at right now:"
           " the world keeps the state it has and is not replayed from it; the start frame is the low end of"
           " the range and the seed of this session's first world)";
}

std::string without_fail_prefix(const std::string &text) {
    const std::string prefix = "[FAIL] ";
    if (text.compare(0, prefix.size(), prefix) == 0)
        return text.substr(prefix.size());
    return text;
}

std::string one_line_verdict_text(const std::vector<std::string> &lines) {
    for (const std::string &line : lines) {
        if (line.compare(0, 7, "[FAIL] ") == 0)
            return line.substr(7);
    }
    if (lines.empty())
        return std::string();
    const std::string &line = lines.back();
    for (const char *marker : {"[OK] ", "[INFO] ", "[WARN] "}) {
        const std::string prefix(marker);
        if (line.compare(0, prefix.size(), prefix) == 0)
            return line.substr(prefix.size());
    }
    return line;
}

std::vector<std::string> dialog_notes(const FileDialogResult &answer) {
    std::vector<std::string> notes;
    if (!answer.report.empty())
        notes.push_back(answer.report);
    for (const std::string &note : answer.notes)
        notes.push_back(note);
    return notes;
}

GizmoSessionRequest gizmo_request_for(const TimelineSession &session, const std::string &model_path, int viewport_width,
                                      int viewport_height) {
    GizmoSessionRequest request;
    request.model_path = model_path;
    request.motion_path = session.meta().motion_path;
    request.start_frame = session.meta().start_frame;
    request.end_frame = -1;
    request.frame = session.display_frame() >= 0 ? session.display_frame() : session.meta().start_frame;
    request.profile = session.meta().profile;
    request.preview = session.meta().preview;
    request.substeps = session.meta().substeps;
    request.width = viewport_width;
    request.height = viewport_height;
    request.radius = kBonePickRadius;
    return request;
}

std::string number_text(double value) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.9g", value);
    return std::string(buffer);
}

std::string vec3_text(const Vec3 &value) {
    return number_text(value.x) + ", " + number_text(value.y) + ", " + number_text(value.z);
}

bool parse_float_text(const std::string &text, float *out) {
    if (text.empty())
        return false;
    char *end = nullptr;
    const double value = std::strtod(text.c_str(), &end);
    if (end == nullptr || *end != '\0')
        return false;
    *out = static_cast<float>(value);
    return true;
}

bool window_no_frame_cache() {
    const char *text = mmdm::environment("MMDM_WINDOW_NO_FRAME_CACHE");
    return text != nullptr && *text != '\0' && std::string(text) != "0";
}

bool the_model_pin_is_live() {
    static const bool live = [] {
        const char *text = mmdm::environment("MMDM_SESSION_MODEL_NAIL");
        return text == nullptr || std::string(text) != "off";
    }();
    return live;
}

bool write_binary_bytes(const std::string &path, const void *data, std::size_t size, std::string *error) {
    std::ofstream stream(std::filesystem::u8path(path), std::ios::binary | std::ios::trunc);
    if (!stream) {
        if (error != nullptr)
            *error = "cannot open the output file " + quote(path) + " (cannot write into it)";
        return false;
    }
    if (size != 0)
        stream.write(static_cast<const char *>(data), static_cast<std::streamsize>(size));
    stream.flush();
    if (!stream) {
        if (error != nullptr)
            *error = "writing " + quote(path) + " failed (disk full / read-only?)";
        return false;
    }
    return true;
}

std::string unnamed_operator_failure(const OperatorResult &result) {
    std::string last_fail;
    for (const std::string &line : result.log) {
        if (line.compare(0, 6, "[FAIL]") == 0)
            last_fail = line;
    }
    std::string text =
        "the operator named no reason (problem is empty) = it broke the contract that a failure must name itself";
    if (!last_fail.empty()) {
        text += "; the last failure line in the operator's own log is:" + last_fail;
    } else {
        text += "; its log (" + std::to_string(result.log.size()) + " lines) does not contain a single [FAIL] line";
    }
    return text;
}

std::string file_stem(const std::string &path) {
    const std::size_t slash = path.find_last_of("/\\");
    std::string name = slash == std::string::npos ? path : path.substr(slash + 1);
    const std::size_t dot = name.find_last_of('.');
    if (dot != std::string::npos && dot > 0)
        name = name.substr(0, dot);
    return name.empty() ? std::string("model") : name;
}

bool parse_double_text(const std::string &text, double *out) {
    if (text.empty())
        return false;
    char *end = nullptr;
    const double value = std::strtod(text.c_str(), &end);
    if (end == nullptr || *end != '\0')
        return false;
    *out = value;
    return true;
}

bool parse_int_text(const std::string &text, int *out) {
    if (text.empty())
        return false;
    char *end = nullptr;
    const long long value = std::strtoll(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0')
        return false;
    if (value < 0 || value > 1000000000LL)
        return false;
    *out = static_cast<int>(value);
    return true;
}

bool parse_signed_int_text(const std::string &text, int *out) {
    if (text.empty())
        return false;
    char *end = nullptr;
    const long long value = std::strtoll(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0')
        return false;
    if (value < -1000000000LL || value > 1000000000LL)
        return false;
    *out = static_cast<int>(value);
    return true;
}

std::vector<std::string> split_text(const std::string &text, char separator) {
    std::vector<std::string> parts;
    std::string current;
    for (char piece : text) {
        if (piece == separator) {
            parts.push_back(current);
            current.clear();
        } else {
            current.push_back(piece);
        }
    }
    parts.push_back(current);
    return parts;
}

}

using namespace mmdm::gui::app_session_detail;

std::string one_line_verdict(const std::vector<std::string> &lines) { return one_line_verdict_text(lines); }

const std::vector<AppAction> &app_actions() {
    static const std::vector<AppAction> actions = {
        {"mmdm_action_new_project",
         "mmdm_menu_file",
         "新建工程",
         AppActionLanding::Operator,
         "new_project",
         0,
         false,
         "File：新建工程（把会话、撤销栈、选择都清回空）",
         {}},
        {"mmdm_action_import_pmx",
         "mmdm_menu_file",
         "导入 PMX 模型",
         AppActionLanding::Operator,
         "open_model",
         0,
         false,
         "File：导入 PMX 模型（一个对话框，过滤器只要 *.pmx；要点的是一个模型）",
         {{"path", AppArgFrom::Path, ""}}},
        {"mmdm_action_import_vmd",
         "mmdm_menu_file",
         "导入 VMD 动作",
         AppActionLanding::Operator,
         "open_motion",
         0,
         false,
         "File：导入 VMD 动作（一个对话框，过滤器只要 *.vmd；要点的是一个动作）",
         {{"path", AppArgFrom::Path, ""}}},
        {"mmdm_action_open_project",
         "mmdm_menu_file",
         "Open Project",
         AppActionLanding::Operator,
         "open_project",
         0,
         false,
         "File：打开工程文件（走既有的工程文件实现；模型引用按相对工程文件解析、动作内嵌在文件里）",
         {{"path", AppArgFrom::Path, ""}}},
        {"mmdm_action_save_project",
         "mmdm_menu_file",
         "Save Project",
         AppActionLanding::Script,
         "save_project",
         0,
         false,
         "File：保存工程文件（走既有的工程文件实现；存盘不是可撤销动作）",
         {}},
        {"mmdm_action_export_baked_vmd",
         "mmdm_menu_file",
         "Export Baked VMD",
         AppActionLanding::Operator,
         "export_baked_vmd",
         0,
         false,
         "File：导出烘焙 VMD（把这个会话的动作经**算子入口**跑 bake 塌陷成纯 FK；产物与 CLI 那条命令"
         "**逐字节相同**）",
         {{"path", AppArgFrom::Path, ""}}},
        {"mmdm_action_quit",
         "mmdm_menu_file",
         "退出",
         AppActionLanding::Window,
         "quit",
         0,
         true,
         "File：退出（有未保存的改动时先问一次：保存 / 不保存 / 取消）",
         {}},
        {"mmdm_action_undo",
         "mmdm_menu_edit",
         "撤销",
         AppActionLanding::Operator,
         "undo",
         0,
         false,
         "Edit：撤销（一次手势 = 一步）",
         {}},
        {"mmdm_action_redo", "mmdm_menu_edit", "重做", AppActionLanding::Operator, "redo", 0, false, "Edit：重做", {}},
        {"mmdm_action_keypose",
         "mmdm_menu_edit",
         "打关键帧",
         AppActionLanding::Operator,
         "keypose",
         0,
         false,
         "Edit：打关键帧（把这一帧看见的姿态写成键）",
         {{"bone", AppArgFrom::Literal, "None"}, {"frame", AppArgFrom::Frame, ""}}},
        //   菜单项只是把一个面板名字写成参数，跑的还是那条算子。
        {"mmdm_action_view_viewport",
         "mmdm_menu_view",
         "视口",
         AppActionLanding::Operator,
         "toggle_panel",
         0,
         false,
         "View：视口的显隐",
         {{"panel", AppArgFrom::Literal, "viewport"}}},
        {"mmdm_action_view_timeline",
         "mmdm_menu_view",
         "时间轴",
         AppActionLanding::Operator,
         "toggle_panel",
         0,
         false,
         "View：时间轴的显隐",
         {{"panel", AppArgFrom::Literal, "timeline"}}},
        {"mmdm_action_view_panels",
         "mmdm_menu_view",
         "面板",
         AppActionLanding::Operator,
         "toggle_panel",
         0,
         false,
         "View：面板（结构视图 + 属性两个 dock）的显隐",
         {{"panel", AppArgFrom::Literal, "panels"}}},
        {"mmdm_action_view_physics",
         "mmdm_menu_view",
         "物理预览",
         AppActionLanding::Operator,
         "toggle_physics",
         0,
         false,
         "View：物理预览（开/关）。切的是**会话的** profile：开 = stable（kAppSessionProfileDefault，"
         "真的推进物理）；关 = none（纯 FK/IK）。当前状态见状态栏那一行的 profile= / physics= 两格，"
         "以及 Help → 关于。",
         {}},
        //   视角归窗口：会话状态那一份里没有相机这一格；菜单这一行点的是那条算子的 align 手势。
        {"mmdm_action_view_align_camera",
         "mmdm_menu_view",
         "对齐会话相机",
         AppActionLanding::Operator,
         "move_camera",
         0,
         false,
         "View：把视口的相机对齐到**会话相机**（动作里的相机轨 / 默认相机）—— 用鼠标转过/推过视图"
         "（中键轨道 / Shift+中键平移 / 滚轮推拉）之后，按一下它就回到会话相机",
         {{"gesture", AppArgFrom::Literal, "align"}}},
        {"mmdm_action_view_preview_export",
         "mmdm_menu_view",
         "Export Preview",
         AppActionLanding::Operator,
         "set_preview",
         0,
         false,
         "View: export preview - the world runs continuously from the start frame to the frame you stand on,"
         " bit-for-bit reproducible; delivery and criteria read this one. The live cell is in the preview="
         " field of the status bar line.",
         {{"name", AppArgFrom::Literal, kPreviewExport}}},
        {"mmdm_action_view_preview_real_time",
         "mmdm_menu_view",
         "Real-time Preview",
         AppActionLanding::Operator,
         "set_preview",
         0,
         false,
         "View: real-time preview - the world keeps going with the state it has and is not reproducible;"
         " editing is what looks at this one. The live cell is in the preview= field of the status bar line.",
         {{"name", AppArgFrom::Literal, kPreviewRealTime}}},
        //   显示开关（网格 / 坐标轴 / 手柄 / 骨骼叠加层）都是会话的一格（render_display 那条算子改它），菜单这一行只把那一格翻个面：
        //   参数的值由会话此刻那一份算出来（AppArgFrom::DisplaySwitch），不是写死的 on / off。
        {"mmdm_action_view_gizmo",
         "mmdm_menu_view",
         "Gizmo",
         AppActionLanding::Operator,
         "render_display",
         0,
         true,
         "View: the three handles over the selected bone - the display switch the viewport draws"
         " them by; it changes what is drawn, not the edit data",
         {{"gizmo", AppArgFrom::DisplaySwitch, ""}}},
        {"mmdm_action_view_grid",
         "mmdm_menu_view",
         "Grid",
         AppActionLanding::Operator,
         "render_display",
         0,
         false,
         "View: the world grid on the ground - the display switch the viewport draws it by;"
         " it changes what is drawn, not the edit data",
         {{"grid", AppArgFrom::DisplaySwitch, ""}}},
        {"mmdm_action_view_axes",
         "mmdm_menu_view",
         "Axes",
         AppActionLanding::Operator,
         "render_display",
         0,
         false,
         "View: the three world axes (red x, green y, blue z) - the display switch the viewport"
         " draws them by; it changes what is drawn, not the edit data",
         {{"axes", AppArgFrom::DisplaySwitch, ""}}},
        {"mmdm_action_view_reset_physics",
         "mmdm_menu_view",
         "Reset Physics",
         AppActionLanding::Operator,
         "reset_physics",
         0,
         false,
         "View: reset physics - discard the world's history and reseed it on the frame the session stands on"
         " (the frame number does not move, the motion is untouched, and this is not an edit). It only does"
         " anything in the real-time preview: the export preview replays from the start frame on every read,"
         " so it has no history to discard there.",
         {}},
        {"mmdm_action_help_usage",
         "mmdm_menu_help",
         "用法",
         AppActionLanding::Window,
         "help_usage",
         0,
         false,
         "Help：用法",
         {}},
        {"mmdm_action_help_about",
         "mmdm_menu_help",
         "关于",
         AppActionLanding::Window,
         "help_about",
         0,
         false,
         "Help：关于（版本与平台）",
         {}},
        {"mmdm_action_build_ik_graph",
         "mmdm_menu_edit",
         "从模型生成 IK 约束",
         AppActionLanding::Operator,
         "build_ik_graph",
         0,
         true,
         "Edit：从当前模型的 PMX IK 派生约束图装进会话（模型里每一根带 IK 的骨成为一条约束），"
         "抓 IK 骨就能接管某一帧。工程文件里带的图优先，显式生成会覆盖它并成为新的来源；"
         "接管账非空时点名拒绝，除非显式强制。它说的是这张图从哪来，不声称 IK 解算的顺序已经与 MMD 一致",
         {}},
        {"mmdm_action_play_pause",
         "mmdm_menu_view",
         "Play / Pause",
         AppActionLanding::Operator,
         "play_pause",
         0,
         true,
         "View: start or stop the resident playback beat (the same thing the timeline's play button does; it"
         " changes nothing in the edit data, so it is not an undo entry)",
         {}},
        {"mmdm_action_view_bones",
         "mmdm_menu_view",
         "Bone Overlay",
         AppActionLanding::Operator,
         "render_display",
         0,
         false,
         "View: the bone overlay of the selected model - a cross on each joint, the parent-child links, the"
         " IK targets and the selected bone - the display switch the viewport draws it by; it is off unless"
         " somebody names it, and it changes what is drawn, not the edit data",
         {{"bones", AppArgFrom::DisplaySwitch, ""}}},
        {"mmdm_action_step_back_one",
         "mmdm_menu_view",
         "Previous Frame",
         AppActionLanding::Operator,
         "step_frame",
         0,
         true,
         "View: move the cursor back one frame (clamped to the first frame); the world is not run",
         {{"frames", AppArgFrom::Literal, "-1"}}},
        {"mmdm_action_step_forward_one",
         "mmdm_menu_view",
         "Next Frame",
         AppActionLanding::Operator,
         "step_frame",
         0,
         false,
         "View: move the cursor forward one frame (clamped to the last frame); the world is not run",
         {{"frames", AppArgFrom::Literal, "1"}}},
        {"mmdm_action_step_back_ten",
         "mmdm_menu_view",
         "Back 10 Frames",
         AppActionLanding::Operator,
         "step_frame",
         0,
         false,
         "View: move the cursor back ten frames (clamped to the first frame); the world is not run",
         {{"frames", AppArgFrom::Literal, "-10"}}},
        {"mmdm_action_step_forward_ten",
         "mmdm_menu_view",
         "Forward 10 Frames",
         AppActionLanding::Operator,
         "step_frame",
         0,
         false,
         "View: move the cursor forward ten frames (clamped to the last frame); the world is not run",
         {{"frames", AppArgFrom::Literal, "10"}}},
    };
    return actions;
}

const AppAction *find_app_action(const std::string &name) {
    for (const AppAction &action : app_actions()) {
        if (name == action.name)
            return &action;
    }
    return nullptr;
}

const std::vector<PanelToggle> &panel_toggles() {
    static const std::vector<PanelToggle> table = {
        {"mmdm_action_view_console", "mmdm_menu_view"},
    };
    return table;
}

const PanelToggle *find_panel_toggle(const std::string &name) {
    for (const PanelToggle &toggle : panel_toggles()) {
        if (name == toggle.name)
            return &toggle;
    }
    return nullptr;
}

FileDialogAnswers::FileDialogAnswers() {
    const char *value = mmdm::environment("MMDM_FILE_DIALOG_ANSWERS");
    if (value == nullptr || *value == '\0')
        return;
    armed_ = true;
    raw_ = value;
    std::size_t begin = 0;
    while (begin <= raw_.size()) {
        const std::size_t separator = raw_.find(';', begin);
        const std::string piece =
            raw_.substr(begin, separator == std::string::npos ? std::string::npos : separator - begin);
        if (!piece.empty())
            queue_.push_back(piece);
        if (separator == std::string::npos)
            break;
        begin = separator + 1;
    }
}

bool FileDialogAnswers::next_answer(const std::string &label, const std::string &what, std::string *answer,
                                    std::string *note, std::string *error) {
    if (!armed_) {
        if (error != nullptr) {
            *error =
                "[FAIL] " + what +
                ": nobody performed this step - without $MMDM_FILE_DIALOG_ANSWERS injected (armed=false) "
                "no answer can be taken from the answer queue. To drive this path: set "
                "$MMDM_FILE_DIALOG_ANSWERS=<answer>[;<answer>...] to inject the answers"
                " (the only entry point is FileDialogAnswers; under a real window gui/file_dialogs.cpp asks the person).";
        }
        return false;
    }
    if (taken_ >= queue_.size()) {
        if (error != nullptr) {
            *error = "[FAIL] " + what + ": the answer queue of $MMDM_FILE_DIALOG_ANSWERS=" + quote(raw_) +
                     " is EMPTY (" + std::to_string(taken_) + " already taken, the queue holds " +
                     std::to_string(queue_.size()) +
                     " in total) - an empty queue is a NAMED REFUSAL,"
                     " it must not be silently taken for the user cancelling or for the user answering"
                     " nothing (a button that does nothing, or a question that nothing answers, looks green).";
        }
        return false;
    }
    *answer = queue_[taken_++];
    if (note != nullptr) {
        *note = "[INFO] " + label + ":" + what + " -> " + quote(*answer) + " (answer " + std::to_string(taken_) + "/" +
                std::to_string(queue_.size()) + " of $MMDM_FILE_DIALOG_ANSWERS)";
    }
    return true;
}

AppSession::AppSession(HostFacts host)
    : host_(std::move(host)), profile_choice_(kAppSessionProfileDefault), physics_profile_(kAppSessionProfileDefault),
      preview_(kPreviewExport), render_device_(cpu_render::kCpuRendererName), default_preview_(kPreviewExport) {}
AppSession::~AppSession() = default;

void AppSession::the_host_starts_the_session_in(const std::string &preview) {
    if (preview != kPreviewExport && preview != kPreviewRealTime)
        return;
    default_preview_ = preview;
    preview_ = preview;
}

void AppSession::use_the_host(mmdm::HostMarker *host, std::string surface) {
    host_marker_ = host;
    surface_ = std::move(surface);
    borrow_.reset();
}

void AppSession::borrow_interaction_context(const std::string &operator_name, mmdm::InteractionContext *context) {
    if (context == nullptr)
        return;
    if (borrow_ == nullptr)
        borrow_.reset(new SessionBorrow(this, host_marker_, surface_));
    *context = borrow_->borrow(operator_name);
}

void AppSession::set_profile(const std::string &name) {
    profile_choice_ = name.empty() ? std::string(kAppSessionProfileDefault) : name;
    physics_profile_ = profile_choice_ == "none" ? std::string(kAppSessionProfileDefault) : profile_choice_;
}

AppOutcome AppSession::begin(const char *command, const std::string &action) const {
    AppOutcome outcome;
    outcome.command = command;
    outcome.action = action.empty() ? std::string(command) : action;
    return outcome;
}

AppState AppSession::state() const {
    PhaseTimer timer(Phase::StateAndLog);
    AppState state;
    state.account_lines = account_.size();
    state.selected_bone = selected_bone_index();
    state.selected_bone_name = selected_bone_name();
    state.selected_bones = selected_bone_names();
    state.selected_bone_indices = selected_bone_indices();
    state.preview = preview_;
    //   它与"装载过什么"无关，所以在没有会话对象的那次早退之前。
    state.render_device = render_device_;
    if (session_ == nullptr)
        return state;

    const TimelineRun &meta = session_->meta();
    const Scene &scene = session_->scene();
    state.has_session = true;
    state.has_model = !scene.models.empty();
    state.has_motion = !meta.motion_path.empty() || session_->from_project();
    state.from_project = session_->from_project();
    state.project_path = project_path_;
    state.model_path = meta.model_path;
    state.motion_path = meta.motion_path;
    state.model_name = meta.model_name;
    state.start_frame = meta.start_frame;
    state.end_frame = static_cast<int>(session_->timeline_end());
    state.load_end_frame = meta.end_frame;
    state.frame = session_->display_frame();
    state.world_frame = session_->world_frame();
    state.gesture_bones = candidate_bone_names();
    state.undo_depth = session_->undo_depth();
    state.undo_cursor = session_->undo_cursor();
    state.bones = scene.models.empty() ? 0 : scene.models[0].skeleton.bones.size();
    state.profile = meta.profile;
    state.profile_origin = meta.profile_origin;
    state.substeps = meta.substeps;
    state.step_seconds = meta.step_seconds;
    state.physics = meta.physics_advanced;
    state.dirty = session_->edit_version() != save_point_edit_version_;
    const std::string injected_dirty = the_injected_save_point();
    if (injected_dirty == "off")
        state.dirty = false;
    else if (injected_dirty == "on")
        state.dirty = true;
    return state;
}

std::vector<std::string> AppSession::candidate_bone_names() const {
    std::vector<std::string> names;
    if (session_ == nullptr || session_->scene().models.empty())
        return names;
    const GestureOverride &candidate = session_->gesture_override();
    const DeformSkeleton &skeleton = session_->scene().models[0].skeleton;
    for (const GestureOverrideBone &entry : candidate.bones) {
        if (!entry.holds() || static_cast<std::size_t>(entry.bone) >= skeleton.bones.size())
            continue;
        names.push_back(skeleton.bones[static_cast<std::size_t>(entry.bone)].name);
    }
    return names;
}

std::string AppSession::state_text() const { return describe_state(state()); }

namespace {

bool the_session_is_the_one_it_acts_on(const AppOutcome &outcome) {
    if (!outcome.ok)
        return false;
    const mmdm::SessionDecl *row = mmdm::find_session_decl(outcome.command);
    if (row != nullptr) {
        return row->kind == mmdm::SessionDeclKind::Action;
    }
    static const char *const kAlsoOnTheSession[] = {"grab_viewport", "drag_viewport", "open_request"};
    for (const char *command : kAlsoOnTheSession) {
        if (outcome.command == command)
            return true;
    }
    return false;
}

}

namespace {

//   反证用的一格：让一条算子这一次一行账都不落。它是"违规是拒绝"那条判据唯一能造出的坏法，
//   所以它自己那一声警告要说清这一句。
const std::string &the_operator_that_loses_its_line() {
    static const std::string name = [] {
        const char *text = mmdm::environment("MMDM_OPERATOR_NO_ACCOUNTING");
        if (text == nullptr || *text == '\0')
            return std::string();
        std::fprintf(stderr,
                     "[WARN] $MMDM_OPERATOR_NO_ACCOUNTING=%s is injected: this is a TEST INJECTION (the"
                     " counter-proof of 'one call is one accounting line'), not a normal path - it deliberately"
                     " makes one operator write no accounting line at all.\n",
                     text);
        std::fflush(stderr);
        return std::string(text);
    }();
    return name;
}

}

void AppSession::let_this_call_lose_its_line(const std::string &the_operator_name) {
    const std::string &injected = the_operator_that_loses_its_line();
    this_call_loses_its_line_ = !injected.empty() && injected == the_operator_name;
}

AppOutcome AppSession::finish(AppOutcome outcome, TheCallWrites it_writes) {
    const auto compose = [&outcome]() {
        return std::string(outcome.ok ? "[OK]" : "[FAIL]") + " " + outcome.command + ": " + outcome.message + " | " +
               describe_state(outcome.state);
    };
    //   候选姿态待落笔：它不是一次编辑（不脏、不进撤销栈），但读了状态行的人要能看见它。
    const std::vector<std::string> candidates = candidate_bone_names();
    if (!candidates.empty()) {
        const std::string sentence =
            std::to_string(candidates.size()) +
            (candidates.size() == 1 ? " bone holds a candidate pose" : " bones hold candidate poses") +
            " that waits to be keyed: Return writes it, Esc drops it";
        outcome.product_summary =
            outcome.product_summary.empty() ? sentence : outcome.product_summary + "; " + sentence;
    }
    outcome.state = state();
    {
        PhaseTimer timer(Phase::StateAndLog);
        outcome.state = state();
        outcome.log_line = compose();
        if (it_writes == TheCallWrites::OneLine && !this_call_loses_its_line_ &&
            outcome.command != the_operator_that_loses_its_line())
            (the_session_is_the_one_it_acts_on(outcome) ? account_ : record_).push_back(outcome.log_line);
        carried_.generation += 1;
        carried_.notes = outcome.notes;
        carried_.product_summary = outcome.product_summary;
        carried_.export_progress = outcome.export_progress;
        carried_.file_path = outcome.file_path;
        carried_.file_source = outcome.file_source;
        carried_.file_from_queue = outcome.file_from_queue;
        carried_.log_line = outcome.log_line;
        carried_.status = outcome.status;
        carried_.view_nav = outcome.view_nav;
        carried_.cursor_only = outcome.cursor_only;
    }
    outcome.views = views_;
    return outcome;
}
void AppSession::note_what_this_call_did(const std::string &command, const mmdm::OperatorResult &answer) {
    AppOutcome outcome = begin(command.c_str(), std::string());
    outcome.ok = answer.ok;
    outcome.status = answer.ok ? "ok" : "refused";
    const std::string said = one_line_verdict_text(answer.log);
    outcome.message = said.empty() ? command + ": it ran and its answer carries no line" : said;
    finish(std::move(outcome));
}

AppOutcome AppSession::note_help_usage(const std::string &action) {
    if (!host_.usage_text) {
        AppOutcome refused = begin("help_usage", action);
        refused.status = "refused";
        refused.message = missing_interface_layer_reason("Help -> Usage");
        last_error_ = refused.message;
        return finish(std::move(refused));
    }
    AppOutcome outcome = begin("help_usage", action);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.help_kind = "usage";
    outcome.help_payload = host_.usage_text();
    outcome.message =
        "Help -> Usage: the usage text = usage_text() (it is the SAME one that mmdm_gui --help prints;" +
        std::to_string(outcome.help_payload.size()) +
        " bytes) - the full text goes into the Help panel and the status bar line (under a headless platform no panel is shown, it is only logged).";
    return finish(std::move(outcome));
}

std::string AppSession::physics_state_text() {
    const AppState now = state();
    const AppPhysics physical = physics();
    return "physics preview: " + (now.has_session
                                      ? ("profile='" + now.profile + "' (source " + now.profile_origin +
                                         ") physics=" + std::string(now.physics ? "on" : "off") + " substeps=" +
                                         std::to_string(now.substeps) + "; frame " + std::to_string(physical.frame) +
                                         " frames really advanced substep=" + (physical.advanced ? "1" : "0"))
                                      : std::string("there is no session yet; the default one is '" +
                                                    std::string(kAppSessionProfileDefault) + "'"));
}

std::string AppSession::about_text() {
    std::string text;
    text += "about MikuMikuDream (the session shell of the default window)\n";
    text += "  version:" + std::string(MMDM_VERSION) + " (the same one mmdm_gui --version reports)\n";
    if (host_.about_environment_lines)
        text += host_.about_environment_lines();
    text += "  " + physics_state_text() +
            " (View -> Physics Preview can switch it in place; the preview and the export use the same profile)\n";
    text +=
        "  licence: this project is MIT (licenses/LICENSE); the third party notices and the full licence texts are in licenses/THIRD_PARTY_NOTICES\n";
    text += "        Qt 6 is an LGPLv3 library (LGPLv3 is layered on GPLv3 and both texts have to be obtainable):"
            " licenses/Qt-LGPL-3.0.txt + licenses/Qt-GPL-3.0.txt\n";
    text +=
        "  where to get the source: licenses/Qt-SOURCE-OFFER.txt (the LGPLv3 route of a replaceable library plus obtaining the matching source;"
        " the official release page and the code.qt.io git tags are both recorded in it)\n";
    text += "  the session state is in the status bar line.\n";
    return text;
}

AppOutcome AppSession::note_help_about(const std::string &action) {
    AppOutcome outcome = begin("help_about", action);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.help_kind = "about";
    outcome.help_payload = about_text();
    outcome.message =
        "Help -> About: version / Qt (build+runtime) / platform / licence and where to get the source + " +
        physics_state_text() +
        " - the full text goes into the Help panel and the status bar line (under a headless platform no panel is shown, it is only logged;" +
        std::to_string(outcome.help_payload.size()) + " bytes).";
    return finish(std::move(outcome));
}

AppOutcome AppSession::note_quit(bool closes, const std::string &note, const std::string &action) {
    AppOutcome outcome = begin("quit", action);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.window_closes = closes;
    outcome.message = "quit: " + note;
    return finish(std::move(outcome));
}

}
}
