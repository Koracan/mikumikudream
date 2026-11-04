#include "session/app_session.h"
#include "core/env.h"

#include "core/file_ops.h"
#include "cpu_render/renderer.h"
#include "cpu_render/renderer_registry.h"
#include "eval/pose_components.h"
#include "session/digest_sources.h"
#include "session/edit_seam.h"
#include "session/file_dialogs.h"
#include "session/phase_ledger.h"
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
#include <cstdio>
#include <cstdlib>
#include <deque>
#include <filesystem>
#include <fstream>
#include <memory>
#include <mutex>
#include <thread>
#include <utility>

#include "session/app_session_internal.h"

using namespace mmdm::session::app_session_detail;

namespace mmdm {
namespace session {

const char *const kAppSessionProfileDefault = "stable";
const char *const kAppSessionProfileNone = "none";

namespace app_session_detail {

std::string yes_no(bool value) { return value ? "1" : "0"; }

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
    text += " selected_camera=" + yes_no(state.selected_camera);
    text += " bones=" + std::to_string(state.bones);
    text += " changes=" + std::to_string(state.changes);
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

GizmoSessionRequest gizmo_request_for(const TimelineSession &session) {
    GizmoSessionRequest request;
    request.start_frame = session.meta().start_frame;
    request.end_frame = -1;
    request.frame = session.display_frame() >= 0 ? session.display_frame() : session.meta().start_frame;
    request.profile = session.meta().profile;
    request.preview = session.meta().preview;
    request.substeps = session.meta().substeps;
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

std::string unnamed_bake_failure(const std::string &problem, const std::vector<std::string> &log) {
    if (!problem.empty())
        return problem;
    std::string last_fail;
    for (const std::string &line : log) {
        if (line.compare(0, 6, "[FAIL]") == 0)
            last_fail = line;
    }
    std::string text = "the bake named no reason = it broke the contract that a failure must name itself";
    if (!last_fail.empty()) {
        text += "; the last failure line in the bake's own log is:" + last_fail;
    } else {
        text += "; its log (" + std::to_string(log.size()) + " lines) does not contain a single [FAIL] line";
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

using namespace mmdm::session::app_session_detail;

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
         "switch_panel",
         0,
         false,
         {{"panel", AppArgFrom::Literal, "viewport"}, {"on", AppArgFrom::PanelSwitch, ""}}},
        {"mmdm_action_view_timeline",
         "mmdm_menu_view",
         AppActionLanding::Operator,
         "switch_panel",
         0,
         false,
         {{"panel", AppArgFrom::Literal, "timeline"}, {"on", AppArgFrom::PanelSwitch, ""}}},
        {"mmdm_action_view_panels",
         "mmdm_menu_view",
         AppActionLanding::Operator,
         "switch_panel",
         0,
         false,
         {{"panel", AppArgFrom::Literal, "panels"}, {"on", AppArgFrom::PanelSwitch, ""}}},
        {"mmdm_action_view_attach", "mmdm_menu_view", AppActionLanding::Operator, "attach_view", 0, false, {}},
        {"mmdm_action_view_physics",
         "mmdm_menu_view",
         AppActionLanding::Operator,
         "switch_physics",
         0,
         false,
         {{"on", AppArgFrom::PhysicsSwitch, ""}}},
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
         {{"overlay", AppArgFrom::DisplaySwitch, ""}}},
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

AppSession::AppSession(HostFacts host) : host_(std::move(host)), the_project_(new ProjectLayer()) {
    take_the_run_mode(the_run_mode_of_this_host());
    //   播放这一格住在会话里，拾取会话只是它的读者：一条手势要在播放中起的时候，问的是这一格（唯一的来源）。
    gizmo_.set_the_playback_runs([this] { return playing_; });
    gizmo_.set_the_overlay_switch([this] { return overlay_; });
    //   拾取会话那一层写控制器值时借的是这一份会话：那一次写走的是算子自己的口（口只认会话）。
    gizmo_.set_the_operator_session(*this);
    //   程序一起来就有一份空工程：启动窗口之后的读数立刻是"有会话、模型数 0"，不是"还没有会话"。
    std::string why;
    if (!open_an_empty_project(&why))
        last_error_ = "the empty project this session starts on cannot be opened:" + why;
}
AppSession::~AppSession() = default;

//   运行方式那三格由这一台宿主的形状推导：没有真窗口的一跑是离屏那一形（物理关、导出预览），没有窗的一跑
//   连设备也不问（它自己的画布只兑现得了 cpu）。它是三格唯一的来源：出生与新建项目都问这一处，谁都不记
//   一份出生值。
AppSession::RunMode AppSession::the_run_mode_of_this_host() const {
    RunMode mode;
    mode.profile = host_.real_window ? std::string(kAppSessionProfileDefault) : std::string(kAppSessionProfileNone);
    mode.on_profile = kAppSessionProfileDefault;
    mode.preview = host_.real_window ? std::string(kPreviewRealTime) : std::string(kPreviewExport);
    mode.render_device =
        host_.has_a_window ? std::string(cpu_render::kGpuRendererName) : std::string(cpu_render::kCpuRendererName);
    return mode;
}

AppSession::RunMode AppSession::the_run_mode_cells() const {
    return RunMode{profile_choice_, physics_profile_, preview_, render_device_};
}

void AppSession::take_the_run_mode(const RunMode &mode) {
    profile_choice_ = mode.profile;
    physics_profile_ = mode.on_profile;
    preview_ = mode.preview;
    render_device_ = mode.render_device;
    the_device_was_asked_ = false;
}

const std::string &AppSession::the_render_device() const {
    if (!the_device_was_asked_) {
        the_device_was_asked_ = true;
        const std::string why = cpu_render::RendererRegistry::instance().why_not_available(render_device_);
        if (!why.empty()) {
            //   形状要的那个设备这一版兑现不了：点名说出来，并留在这个宿主兑现得了的那一个上。
            std::fprintf(stderr,
                         "[WARN] the host asked for the renderer '%s' and cannot honour it: %s; the session keeps"
                         " drawing with '%s'\n",
                         render_device_.c_str(), why.c_str(), cpu_render::kCpuRendererName);
            std::fflush(stderr);
            render_device_ = cpu_render::kCpuRendererName;
        }
    }
    return render_device_;
}

void AppSession::listen_for_the_project_changed(std::function<void()> listener) {
    the_project_changed_ = std::move(listener);
}

void AppSession::swap_the_project(std::unique_ptr<ProjectLayer> next) {
    //   先建后换：走到这里时新层已经建好。旧层留到新层与机器层那几格都落定之后才析构。
    std::unique_ptr<ProjectLayer> going = std::move(the_project_);
    the_project_ = std::move(next);
    if (TimelineSession *live = timeline_session()) {
        gizmo_.adopt(*live, gizmo_request_for(*live));
        if (borrow_ != nullptr)
            borrow_->the_project_is_now(*live);
    }
    going.reset();
    note_the_project_changed();
}

void AppSession::note_the_project_changed() {
    //   项目换了：机器层手里那一份画面说的是旧项目，标成过期；旧层那一侧的账与手势层数都回到地板；
    //   这是一声单向通知，听见的人清他们自己手里那一份。
    the_picture_version_is_held_ = false;
    picture_version_ = AppPictureVersion();
    cache_.assembly.forget_the_batch();
    phase_totals_reset();
    edit_gestures_ = 0;
    the_gesture_is_ours_ = false;
    if (the_project_changed_)
        the_project_changed_();
}

bool AppSession::the_preview_is_now(const std::string &name, PreviewSwitchReadings *moved, std::string *problem) {
    WorldStartPoint point = WorldStartPoint::StartFrame;
    if (!world_start_point_for(name, &point)) {
        if (problem != nullptr)
            *problem = "'" + name + "' is not one of the two previews ('" + kPreviewExport + "' / '" +
                       kPreviewRealTime + "') (an unknown name is refused by name; it never falls back to the default)";
        return false;
    }
    if (timeline_session() != nullptr) {
        const PreviewSwitchReadings switched = timeline_session()->switch_preview(point);
        if (moved != nullptr)
            *moved = switched;
        if (!switched.ok) {
            if (problem != nullptr)
                *problem = "the session cannot move the world to the '" + name + "' preview:" + switched.problem;
            return false;
        }
    }
    preview_ = name;
    return true;
}

void AppSession::use_the_surface(std::string surface) {
    surface_ = std::move(surface);
    borrow_.reset();
}

mmdm::InteractionContext &AppSession::borrow_interaction_context(const std::string &operator_name, ViewportSite site) {
    if (borrow_ == nullptr)
        borrow_.reset(new SessionBorrow(*this, surface_));
    return borrow_->borrow(operator_name, site);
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
    cell.present = timeline_session() != nullptr && index < timeline_session()->scene().models.size();
    cell.index = index;
    return cell;
}

std::size_t AppSession::the_standing_model_or_none() const {
    const CurrentModel standing = current_model();
    return standing.present ? standing.index : timeline_session()->scene().models.size();
}

bool AppSession::model_index_of(const ModelAddress &address, std::size_t *index) const {
    if (timeline_session() == nullptr || index == nullptr)
        return false;
    std::string refusal;
    return resolve_model_address(*timeline_session(), address, the_standing_model_or_none(), index, &refusal);
}

bool AppSession::the_model_this_call_names(const ModelAddress &address, const char *command, AppOutcome *outcome,
                                           std::size_t *index) {
    if (timeline_session() == nullptr || outcome == nullptr || index == nullptr)
        return false;
    std::string refusal;
    if (resolve_model_address(*timeline_session(), address, the_standing_model_or_none(), index, &refusal))
        return true;
    outcome->status = "refused";
    outcome->message = std::string(command) + ": refusing: " + refusal + "; nothing was done";
    last_error_ = outcome->message;
    return false;
}

std::string AppSession::current_model_reference() const {
    const CurrentModel standing = current_model();
    if (timeline_session() == nullptr || !standing.present)
        return std::string();
    return timeline_session()->model_reference(standing.index);
}

std::string AppSession::source_of_the_current_model() const {
    const CurrentModel standing = current_model();
    if (timeline_session() == nullptr || !standing.present ||
        standing.index >= timeline_session()->scene().models.size())
        return std::string();
    return timeline_session()->scene().models[standing.index].source_path;
}

namespace {}
AppStateStamp AppSession::the_state_stamp() const {
    AppStateStamp stamp;
    stamp.has_session = timeline_session() != nullptr;
    stamp.session_generation = session_generation_;
    stamp.save_point = save_point_edit_version_;
    if (timeline_session() != nullptr) {
        const TimelineSession &live = *timeline_session();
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
    stamp.selected_controller = gizmo_.selection().controller;
    stamp.selected_camera = gizmo_.selection().camera;
    stamp.view_attached = timeline_session() != nullptr && timeline_session()->the_view_is_attached();
    stamp.preview = preview_;
    stamp.render_device = the_render_device();
    stamp.project_path = project_path_;
    return stamp;
}

AppState AppSession::state() const {
    const AppStateStamp now = the_state_stamp();
    if (cache_.the_state_still_answers(now))
        return cache_.the_held_state();
    {
        PhaseTimer timer(Phase::State);
        cache_.hold_the_state(now, make_the_state());
    }
    return cache_.the_held_state();
}

AppState AppSession::make_the_state() const {
    AppState state;
    state.selected_bone = selected_bone_index();
    state.selected_bone_name = selected_bone_name();
    state.selected_bones = selected_bone_names();
    state.selected_bone_indices = selected_bone_indices();
    state.selected_morph_indices = selected_morph_indices();
    state.selected_morphs = the_morph_names_of(state.selected_morph_indices);
    state.selected_morph = state.selected_morphs.empty() ? std::string() : state.selected_morphs.back();
    state.selected_controller = gizmo_.selection().controller;
    state.selected_camera = gizmo_.selection().camera;
    state.view_attached = timeline_session() != nullptr && timeline_session()->the_view_is_attached();
    state.preview = preview_;
    state.current_model = current_model();
    //   它与"装载过什么"无关，所以在没有会话对象的那次早退之前。
    state.render_device = the_render_device();
    if (timeline_session() == nullptr)
        return state;

    const TimelineRun &meta = timeline_session()->meta();
    const Scene &scene = timeline_session()->scene();
    state.has_session = true;
    state.instances = scene.models.size();
    state.from_project = timeline_session()->from_project();
    state.project_path = project_path_;
    //   顺序与"这第几份是谁"读的是会话的同一处：模型的向量只有一处，身份那一格只有一种拼法。
    state.model_order = timeline_session()->model_order();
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
        state.model_identity = timeline_session()->model_identity_cell(standing.index);
        state.model_reference = timeline_session()->model_reference(standing.index);
        state.bones = model.skeleton().bones.size();
    }
    state.start_frame = meta.start_frame;
    state.end_frame = static_cast<int>(timeline_session()->timeline_end());
    state.load_end_frame = meta.end_frame;
    state.frame = timeline_session()->display_frame();
    state.world_frame = timeline_session()->world_frame();
    state.world_results_stale = timeline_session()->world_results_are_stale();
    state.gesture_bones = candidate_bone_names();
    state.candidate_poses = static_cast<int>(state.gesture_bones.size());
    state.gesture_morphs = candidate_morph_names();
    state.candidate_morphs = static_cast<int>(state.gesture_morphs.size());
    state.undo_depth = timeline_session()->undo_depth();
    state.undo_cursor = timeline_session()->undo_cursor();
    state.profile = meta.profile;
    state.profile_origin = meta.profile_origin;
    state.substeps = meta.substeps;
    state.step_seconds = meta.step_seconds;
    state.physics = meta.physics_advanced;
    state.dirty = timeline_session()->edit_version() != save_point_edit_version_;
    return state;
}

std::vector<std::string> AppSession::candidate_bone_names() const {
    std::vector<std::string> names;
    if (timeline_session() == nullptr)
        return names;
    const CurrentModel standing = current_model();
    if (!standing.present)
        return names;
    const Scene &scene = timeline_session()->scene();
    const GestureOverride &candidate = timeline_session()->gesture_override();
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
    if (timeline_session() == nullptr)
        return names;
    const CurrentModel standing = current_model();
    if (!standing.present)
        return names;
    const GestureOverride &candidate = timeline_session()->gesture_override();
    if (!candidate.belongs_to(standing.index))
        return names;
    for (const GestureOverrideMorph &entry : candidate.morphs) {
        if (entry.holds())
            names.push_back(entry.name);
    }
    return names;
}

std::string AppSession::state_text() const { return describe_state(state()); }

void AppSession::begin_an_edit_gesture(const std::string &operator_name) {
    ++edit_gestures_;
    if (edit_gestures_ > 1)
        return;
    session::TimelineSession *timeline = timeline_session();
    //  外面已经开着一层事务（一次拖拽、会话自己那一处写）时，这一次调用并进它，不再开第二层。
    if (timeline == nullptr || timeline->undo_stack().in_gesture()) {
        the_gesture_is_ours_ = false;
        return;
    }
    timeline->undo_stack().begin_gesture(operator_name);
    the_gesture_is_ours_ = true;
}

void AppSession::end_an_edit_gesture() {
    if (edit_gestures_ == 0)
        return;
    const bool the_outermost = edit_gestures_ == 1;
    --edit_gestures_;
    if (!the_outermost || !the_gesture_is_ours_)
        return;
    the_gesture_is_ours_ = false;
    //  一次调用可以把整份会话换掉：收的时候问的是现在这一份。
    if (session::TimelineSession *timeline = timeline_session())
        timeline->undo_stack().end_gesture();
}

void AppSession::note_the_camera_track_edit(FrameIndex frame) {
    if (timeline_session() != nullptr)
        timeline_session()->note_the_camera_track_edit(frame);
}

void AppSession::note_the_scope_closed(const mmdm::OperatorScopeReport &the_scope) {
    //  一段脚本自己不说它干了什么：这一段收尾时派生格重算一次。一条算子自己那一半已经刷过，不替它再来一遍；
    //  这一笔改的是派生量，编辑数据本身没动（写的那一条调用自己记过那一笔）。
    if (the_scope.it_was_one_call || timeline_session() == nullptr)
        return;
    //  这一段改的是派生量：编辑数据本身没动（写的那一条调用自己记过那一笔），所以这里不另记一次改动。
    timeline_session()->refresh_after_edit(current_model().index, false);
}

AppOutcome AppSession::finish(AppOutcome outcome) {
    //  一条命令的答案在这里画出来：它那一笔撤销也在这里落定，于是答案里那几格读的是落定之后的那一份。
    end_an_edit_gesture();
    outcome.state = state();
    outcome.log_line = std::string(outcome.ok ? "[OK]" : "[FAIL]") + " " + outcome.command + ": " + outcome.message +
                       " | " + describe_state(outcome.state);
    carried_.generation += 1;
    carried_.door_scope = mmdm::OperatorDoor::instance().the_scope_of_this_call();
    carried_.notes = outcome.notes;
    carried_.product_summary = outcome.product_summary;
    carried_.export_progress = outcome.export_progress;
    carried_.file_path = outcome.file_path;
    carried_.file_source = outcome.file_source;
    carried_.file_from_queue = outcome.file_from_queue;
    carried_.log_line = outcome.log_line;
    carried_.status = outcome.status;
    carried_.message = outcome.message;
    carried_.view_nav = outcome.view_nav;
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
