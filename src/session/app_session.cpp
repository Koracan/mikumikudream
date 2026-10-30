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
    //   没有当前模型时这三格读 "-"：0 不冒充"没有"。
    text += " model=" + (state.current_model.present ? quote(state.model_name) : std::string("-"));
    text +=
        " model_index=" + (state.current_model.present ? std::to_string(state.current_model.index) : std::string("-"));
    text += " model_identity=" + (state.model_identity.empty() ? std::string("-") : state.model_identity);
    text += " instances=" + std::to_string(state.instances);
    text += " from_project=" + yes_no(state.from_project);
    text += " project=" + quote(state.project_path);
    text += " profile=" + (state.profile.empty() ? "-" : state.profile);
    text += " profile_origin=" + (state.profile_origin.empty() ? "-" : state.profile_origin);
    text += " physics=" + std::string(state.physics ? "on" : "off");
    text += " substeps=" + std::to_string(state.substeps);
    text += " preview=" + (state.preview.empty() ? std::string("-") : state.preview);
    text += " candidate_poses=" + std::to_string(state.candidate_poses);
    text += " candidate_morphs=" + std::to_string(state.candidate_morphs);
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

GizmoSessionRequest gizmo_request_for(const TimelineSession &session, int viewport_width, int viewport_height) {
    GizmoSessionRequest request;
    request.start_frame = session.meta().start_frame;
    request.end_frame = -1;
    request.frame = session.display_frame() >= 0 ? session.display_frame() : session.meta().start_frame;
    request.profile = session.meta().profile;
    request.preview = session.meta().preview;
    request.substeps = session.meta().substeps;
    request.width = viewport_width;
    request.height = viewport_height;
    return request;
}

//   0 份模型的会话也有拾取会话，而宿主可能还没交像素：那一对宽高这时取自会话自己的相机宽高比，
//   宿主之后交真实像素时从 set_viewport_size 进来。这一对不决定画面（空场景没有东西可画）。
GizmoSessionRequest gizmo_request_for_an_empty_scene(const TimelineSession &session, int viewport_width,
                                                     int viewport_height) {
    GizmoSessionRequest request = gizmo_request_for(session, viewport_width, viewport_height);
    if (request.width > 0 && request.height > 0)
        return request;
    const float aspect = session.camera_aspect() > 0.0f ? session.camera_aspect() : kAppSessionAspect;
    request.width = kTheWidthWhenNoPixelsWereHandedIn;
    const int height = static_cast<int>(static_cast<float>(request.width) / aspect + 0.5f);
    request.height = height > 0 ? height : 1;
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
        {"mmdm_action_new_project", "mmdm_menu_file", AppActionLanding::Operator, "new_project", 0, false, {}},
        {"mmdm_action_import_pmx", "mmdm_menu_file", AppActionLanding::Script, "add_model", 0, false, {}},
        {"mmdm_action_import_vmd",
         "mmdm_menu_file",
         AppActionLanding::Operator,
         "open_motion",
         0,
         false,
         {{"path", AppArgFrom::Path, ""}}},
        {"mmdm_action_open_project",
         "mmdm_menu_file",
         AppActionLanding::Operator,
         "open_project",
         0,
         false,
         {{"path", AppArgFrom::Path, ""}}},
        {"mmdm_action_save_project", "mmdm_menu_file", AppActionLanding::Script, "save_project", 0, false, {}},
        {"mmdm_action_export_baked_vmd",
         "mmdm_menu_file",
         AppActionLanding::Operator,
         "export_baked_vmd",
         0,
         false,
         {{"path", AppArgFrom::Path, ""}}},
        {"mmdm_action_quit", "mmdm_menu_file", AppActionLanding::Window, "quit", 0, true, {}},
        {"mmdm_action_undo", "mmdm_menu_edit", AppActionLanding::Operator, "undo", 0, false, {}},
        {"mmdm_action_redo", "mmdm_menu_edit", AppActionLanding::Operator, "redo", 0, false, {}},
        {"mmdm_action_keypose",
         "mmdm_menu_edit",
         AppActionLanding::Operator,
         "keypose",
         0,
         false,
         {{"bone", AppArgFrom::Literal, "None"}, {"frame", AppArgFrom::Frame, ""}}},
        {"mmdm_action_view_viewport",
         "mmdm_menu_view",
         AppActionLanding::Operator,
         "toggle_panel",
         0,
         false,
         {{"panel", AppArgFrom::Literal, "viewport"}}},
        {"mmdm_action_view_timeline",
         "mmdm_menu_view",
         AppActionLanding::Operator,
         "toggle_panel",
         0,
         false,
         {{"panel", AppArgFrom::Literal, "timeline"}}},
        {"mmdm_action_view_panels",
         "mmdm_menu_view",
         AppActionLanding::Operator,
         "toggle_panel",
         0,
         false,
         {{"panel", AppArgFrom::Literal, "panels"}}},
        {"mmdm_action_view_physics", "mmdm_menu_view", AppActionLanding::Operator, "toggle_physics", 0, false, {}},
        {"mmdm_action_view_align_camera",
         "mmdm_menu_view",
         AppActionLanding::Operator,
         "move_camera",
         0,
         false,
         {{"gesture", AppArgFrom::Literal, "align"}}},
        {"mmdm_action_view_preview_export",
         "mmdm_menu_view",
         AppActionLanding::Operator,
         "set_preview",
         0,
         false,
         {{"name", AppArgFrom::Literal, kPreviewExport}}},
        {"mmdm_action_view_preview_real_time",
         "mmdm_menu_view",
         AppActionLanding::Operator,
         "set_preview",
         0,
         false,
         {{"name", AppArgFrom::Literal, kPreviewRealTime}}},
        {"mmdm_action_view_gizmo",
         "mmdm_menu_view",
         AppActionLanding::Operator,
         "render_display",
         0,
         true,
         {{"gizmo", AppArgFrom::DisplaySwitch, ""}}},
        {"mmdm_action_view_grid",
         "mmdm_menu_view",
         AppActionLanding::Operator,
         "render_display",
         0,
         false,
         {{"grid", AppArgFrom::DisplaySwitch, ""}}},
        {"mmdm_action_view_axes",
         "mmdm_menu_view",
         AppActionLanding::Operator,
         "render_display",
         0,
         false,
         {{"axes", AppArgFrom::DisplaySwitch, ""}}},
        {"mmdm_action_view_reset_physics", "mmdm_menu_view", AppActionLanding::Operator, "reset_physics", 0, false, {}},
        {"mmdm_action_help_usage", "mmdm_menu_help", AppActionLanding::Window, "help_usage", 0, false, {}},
        {"mmdm_action_help_about", "mmdm_menu_help", AppActionLanding::Window, "help_about", 0, false, {}},
        {"mmdm_action_build_controllers",
         "mmdm_menu_edit",
         AppActionLanding::Operator,
         "build_controllers",
         0,
         true,
         {}},
        {"mmdm_action_play_pause", "mmdm_menu_view", AppActionLanding::Operator, "play_pause", 0, true, {}},
        {"mmdm_action_view_bones",
         "mmdm_menu_view",
         AppActionLanding::Operator,
         "render_display",
         0,
         false,
         {{"bones", AppArgFrom::DisplaySwitch, ""}}},
        {"mmdm_action_step_back_one",
         "mmdm_menu_view",
         AppActionLanding::Operator,
         "step_frame",
         0,
         true,
         {{"frames", AppArgFrom::Literal, "-1"}}},
        {"mmdm_action_step_forward_one",
         "mmdm_menu_view",
         AppActionLanding::Operator,
         "step_frame",
         0,
         false,
         {{"frames", AppArgFrom::Literal, "1"}}},
        {"mmdm_action_step_back_ten",
         "mmdm_menu_view",
         AppActionLanding::Operator,
         "step_frame",
         0,
         false,
         {{"frames", AppArgFrom::Literal, "-10"}}},
        {"mmdm_action_step_forward_ten",
         "mmdm_menu_view",
         AppActionLanding::Operator,
         "step_frame",
         0,
         false,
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
      preview_(kPreviewExport), render_device_(cpu_render::kCpuRendererName), default_preview_(kPreviewExport) {
    //   程序一起来就有一份空工程：启动窗口之后的读数立刻是"有会话、模型数 0"，不是"还没有会话"。
    std::string why;
    if (!open_an_empty_project(&why))
        last_error_ = "the empty project this session starts on cannot be opened:" + why;
}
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

CurrentModel AppSession::current_model() const {
    //   整个会话里"现在没有当前模型"只在这里说：没有会话、或者那个下标上没有模型，就是 present=false
    //   （0 份模型的会话正是后者：拾取会话在，而它站在一个空的下标上）。
    const std::size_t index = gizmo_.has_session() ? gizmo_.model_index() : 0;
    CurrentModel cell;
    cell.present = session_ != nullptr && index < session_->scene().models.size();
    cell.index = index;
    return cell;
}

std::size_t AppSession::the_standing_model_or_none() const {
    const CurrentModel standing = current_model();
    return standing.present ? standing.index : session_->scene().models.size();
}

bool AppSession::model_index_of(const ModelAddress &address, std::size_t *index) const {
    if (session_ == nullptr || index == nullptr)
        return false;
    std::string refusal;
    return resolve_model_address(*session_, address, the_standing_model_or_none(), index, &refusal);
}

bool AppSession::the_model_this_call_names(const ModelAddress &address, const char *command, AppOutcome *outcome,
                                           std::size_t *index) {
    if (session_ == nullptr || outcome == nullptr || index == nullptr)
        return false;
    std::string refusal;
    if (resolve_model_address(*session_, address, the_standing_model_or_none(), index, &refusal))
        return true;
    outcome->status = "refused";
    outcome->message = std::string(command) + ": refusing: " + refusal + "; nothing was done";
    last_error_ = outcome->message;
    return false;
}

std::string AppSession::current_model_reference() const {
    const CurrentModel standing = current_model();
    if (session_ == nullptr || !standing.present)
        return std::string();
    return session_->model_reference(standing.index);
}

std::string AppSession::source_of_the_current_model() const {
    const CurrentModel standing = current_model();
    if (session_ == nullptr || !standing.present || standing.index >= session_->scene().models.size())
        return std::string();
    return session_->scene().models[standing.index].source_path;
}

namespace {

//   反证用的一格：账行数与保存点这两个写点不再动版本号，于是它们之后那一次取状态拿到的还是它们之前那一份。
//   它只冻这一件事，其余每一格仍是这一份产品本来会给的那一个值。
bool the_version_is_stuck_on_the_writes() {
    static const bool stuck = [] {
        const char *text = mmdm::environment("MMDM_STATE_VERSION_STUCK_ON_WRITES");
        if (text == nullptr || std::string(text) != "1")
            return false;
        std::fprintf(stderr,
                     "[WARN] $MMDM_STATE_VERSION_STUCK_ON_WRITES=1 is injected: this is a TEST INJECTION (the"
                     " counter-proof of 'an accounting line and the save point are part of what the state is made"
                     " from'), not a normal path - those two writes leave the version where it was, so every read"
                     " after them answers with the snapshot from before them.\n");
        std::fflush(stderr);
        return true;
    }();
    return stuck;
}

}

AppSession::AppStateStamp AppSession::the_state_stamp() const {
    AppStateStamp stamp;
    stamp.has_session = session_ != nullptr;
    stamp.session_generation = session_generation_;
    stamp.save_point = save_point_edit_version_;
    stamp.account_lines = account_.size();
    if (session_ != nullptr) {
        const TimelineSession &live = *session_;
        stamp.models = live.scene().models.size();
        stamp.edit_version = live.edit_version();
        stamp.session_sequence = live.session_sequence();
        stamp.gesture_version = live.gesture_version();
        stamp.display_frame = live.display_frame();
        stamp.world_frame = live.world_frame();
        stamp.world_results_stale = live.world_results_are_stale();
        stamp.undo_depth = live.undo_depth();
        stamp.undo_cursor = live.undo_cursor();
    }
    stamp.gizmo_has_session = gizmo_.has_session();
    stamp.gizmo_model = gizmo_.model_index();
    stamp.selected_bones = gizmo_.selected_bones();
    stamp.selected_morphs = gizmo_.selection().morphs;
    stamp.preview = preview_;
    stamp.render_device = render_device_;
    stamp.project_path = project_path_;
    return stamp;
}

bool AppSession::the_held_state_still_answers() const {
    const AppStateStamp &held = held_state_stamp_;
    if (!the_version_is_stuck_on_the_writes() &&
        (held.account_lines != account_.size() || held.save_point != save_point_edit_version_))
        return false;
    if (held.session_generation != session_generation_ || held.preview != preview_ ||
        held.render_device != render_device_ || held.project_path != project_path_ ||
        held.has_session != (session_ != nullptr))
        return false;
    if (session_ != nullptr) {
        const TimelineSession &live = *session_;
        if (held.models != live.scene().models.size() || held.edit_version != live.edit_version() ||
            held.session_sequence != live.session_sequence() || held.gesture_version != live.gesture_version() ||
            held.display_frame != live.display_frame() || held.world_frame != live.world_frame() ||
            held.world_results_stale != live.world_results_are_stale() || held.undo_depth != live.undo_depth() ||
            held.undo_cursor != live.undo_cursor())
            return false;
    }
    return held.gizmo_has_session == gizmo_.has_session() && held.gizmo_model == gizmo_.model_index() &&
           held.selected_bones == gizmo_.selected_bones() && held.selected_morphs == gizmo_.selection().morphs;
}

void AppSession::hold_the_state(AppState snapshot) const {
    held_state_stamp_ = the_state_stamp();
    held_state_ = std::move(snapshot);
    held_state_holds_ = true;
}

void AppSession::note_the_account_line_this_call_wrote() const {
    if (!held_state_holds_ || the_version_is_stuck_on_the_writes())
        return;
    held_state_stamp_.account_lines = account_.size();
    held_state_.account_lines = account_.size();
}

AppState AppSession::state() const {
    if (held_state_holds_ && the_held_state_still_answers())
        return held_state_;
    {
        PhaseTimer timer(Phase::StateAndLog);
        hold_the_state(make_the_state());
    }
    return held_state_;
}

AppState AppSession::make_the_state() const {
    AppState state;
    state.account_lines = account_.size();
    state.selected_bone = selected_bone_index();
    state.selected_bone_name = selected_bone_name();
    state.selected_bones = selected_bone_names();
    state.selected_bone_indices = selected_bone_indices();
    state.selected_morph_indices = selected_morph_indices();
    state.selected_morphs = the_morph_names_of(state.selected_morph_indices);
    state.selected_morph = state.selected_morphs.empty() ? std::string() : state.selected_morphs.back();
    state.preview = preview_;
    state.current_model = current_model();
    //   它与"装载过什么"无关，所以在没有会话对象的那次早退之前。
    state.render_device = render_device_;
    if (session_ == nullptr)
        return state;

    const TimelineRun &meta = session_->meta();
    const Scene &scene = session_->scene();
    state.has_session = true;
    state.instances = scene.models.size();
    state.from_project = session_->from_project();
    state.project_path = project_path_;
    //   顺序与"这第几份是谁"读的是会话的同一处：模型的向量只有一处，身份那一格只有一种拼法。
    state.model_order = session_->model_order();
    //   有模型没有 / 有动作没有 / 模型路径 / 动作路径 / 模型名这五格说的是当前那一份模型：它们读的是
    //   实例自己身上的来源与动作，会话不替任何一份说话，所以换一份当前模型它们就跟着换。
    const CurrentModel &standing = state.current_model;
    state.has_model = standing.present;
    if (standing.present) {
        const ModelInstance &model = scene.models[standing.index];
        state.has_motion = !model.motion_source.empty() || !model.motion.empty();
        state.model_path = model.source_path;
        state.motion_path = model.motion_source;
        state.model_name = model.name;
        state.model_identity = session_->model_identity_cell(standing.index);
        state.model_reference = session_->model_reference(standing.index);
        state.bones = model.skeleton().bones.size();
    }
    state.start_frame = meta.start_frame;
    state.end_frame = static_cast<int>(session_->timeline_end());
    state.load_end_frame = meta.end_frame;
    state.frame = session_->display_frame();
    state.world_frame = session_->world_frame();
    state.world_results_stale = session_->world_results_are_stale();
    state.gesture_bones = candidate_bone_names();
    state.candidate_poses = static_cast<int>(state.gesture_bones.size());
    state.gesture_morphs = candidate_morph_names();
    state.candidate_morphs = static_cast<int>(state.gesture_morphs.size());
    state.undo_depth = session_->undo_depth();
    state.undo_cursor = session_->undo_cursor();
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
    if (session_ == nullptr)
        return names;
    const CurrentModel standing = current_model();
    if (!standing.present)
        return names;
    const Scene &scene = session_->scene();
    const GestureOverride &candidate = session_->gesture_override();
    const DeformSkeleton &skeleton = scene.models[standing.index].skeleton();
    //   候选属于一个模型：当前模型读的是自己那一份，别的模型的候选一格都不算（同号骨不是同一根骨）。
    for (const GestureOverrideBone &entry : candidate.bones) {
        if (!candidate.belongs_to(standing.index) || !entry.holds() ||
            static_cast<std::size_t>(entry.bone) >= skeleton.bones.size())
            continue;
        names.push_back(skeleton.bones[static_cast<std::size_t>(entry.bone)].name);
    }
    return names;
}

std::vector<std::string> AppSession::candidate_morph_names() const {
    std::vector<std::string> names;
    if (session_ == nullptr)
        return names;
    const CurrentModel standing = current_model();
    if (!standing.present)
        return names;
    const GestureOverride &candidate = session_->gesture_override();
    if (!candidate.belongs_to(standing.index))
        return names;
    for (const GestureOverrideMorph &entry : candidate.morphs) {
        if (entry.holds())
            names.push_back(entry.name);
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
    outcome.state = state();
    outcome.log_line = compose();
    if (it_writes == TheCallWrites::OneLine && !this_call_loses_its_line_ &&
        outcome.command != the_operator_that_loses_its_line())
        (the_session_is_the_one_it_acts_on(outcome) ? account_ : record_).push_back(outcome.log_line);
    note_the_account_line_this_call_wrote();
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
