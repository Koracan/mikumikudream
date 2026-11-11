#include "session/the_answer.h"

#include "session/app_session.h"
#include "session/gizmo.h"

#include <cstdio>

#include "session/app_session_internal.h"

namespace mmdm {
namespace session {

std::string number_text(double value) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.9g", value);
    return std::string(buffer);
}

std::string vec3_text(const Vec3 &value) {
    return number_text(value.x) + ", " + number_text(value.y) + ", " + number_text(value.z);
}

std::string quote(const std::string &text) { return std::string("'") + text + "'"; }

AppOutcome begin(const char *command, const std::string &action) {
    AppOutcome outcome;
    outcome.command = command;
    outcome.action = action.empty() ? std::string(command) : action;
    return outcome;
}

void fill_edit(AppOutcome *outcome, const GizmoOpResult &result) {
    outcome->edit_attempted = result.edit.attempted;
    outcome->edit_ok = result.edit.ok;
    outcome->edit_wrote = result.edit.wrote_edit;
    outcome->edit_bone = result.bone_name;
    outcome->edit_bone_index = result.bone;
    outcome->edit_frame = result.frame;
    outcome->edit_operator = result.edit.operator_name;
    outcome->edit_status = result.edit.status;
    outcome->edit_problem = result.edit.problem.empty() ? result.error : result.edit.problem;
    outcome->edit_has_translation = result.edit_has_translation;
    outcome->edit_has_rotation = result.edit_has_rotation;
    outcome->edit_projection = result.projection;
    outcome->edit_pose_before_sha256 = result.pose_before_sha256;
    outcome->edit_pose_after_sha256 = result.pose_after_sha256;
    outcome->edit_upload_changed = result.upload_changed;
}

AppOutcome finish(AppOutcome outcome, const AppState &state, AppVerdict *verdict) {
    //  一条命令的答案在这里画出来：这一次的读数、那一行日志，最后是宿主那一格"上一句判词"。
    outcome.state = state;
    outcome.log_line = std::string(outcome.ok ? "[OK]" : "[FAIL]") + " " + outcome.command + ": " + outcome.message +
                       " | " + app_session_detail::describe_state(outcome.state);
    if (verdict == nullptr)
        return outcome;
    verdict->generation += 1;
    verdict->notes = outcome.notes;
    verdict->product_summary = outcome.product_summary;
    verdict->export_progress = outcome.export_progress;
    verdict->file_path = outcome.file_path;
    verdict->file_source = outcome.file_source;
    verdict->file_from_queue = outcome.file_from_queue;
    verdict->log_line = outcome.log_line;
    verdict->status = outcome.status;
    verdict->message = outcome.message;
    verdict->help_kind = outcome.help_kind;
    verdict->help_payload = outcome.help_payload;
    verdict->view_nav = outcome.view_nav;
    return outcome;
}

}
}
