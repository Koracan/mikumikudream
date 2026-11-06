#include "session/reading_operators.h"

#include "io/json_writer.h"
#include "operators/interaction_context.h"
#include "session/app_session.h"
#include "session/gizmo.h"
#include "session/reading_json.h"

#include <memory>
#include <string>
#include <utility>

namespace mmdm {
namespace session {
namespace {

//  借条上那一份会话：只读算子收的是它的只读视图，而这几格（姿势、形态、取景、手柄）在会话那一侧没有
//  只读重载 —— 读它们一个字节都不写。
AppSession &the_session_read(ReadingContext &ticket) {
    return const_cast<AppSession &>(static_cast<const AppSession &>(ticket.session));
}

OperatorResult run_timeline(ReadingContext &ticket, const Params &, const std::string &surface) {
    AppSession &session = the_session_read(ticket);
    AppTimeline reading;
    reading.generation = session.session_generation();
    reading.end_frame = static_cast<int>(session.timeline_session().timeline_end());
    OperatorResult result;
    result.ok = true;
    result.answer = OperatorAnswer::of_timeline(std::make_shared<const AppTimeline>(reading),
                                                [reading, surface]() { return timeline_json(surface, reading); });
    result.log.assign(
        1, log_line(LogLevel::Ok, "timeline: this session's timeline is project layer " +
                                      std::to_string(reading.generation) + "'s, and it is laid out to frame " +
                                      std::to_string(reading.end_frame) +
                                      " (the right edge the time view is drawn to); this is a reading: not one"
                                      " accounting line was written"));
    return result;
}

OperatorResult run_export_job(ReadingContext &ticket, const Params &, const std::string &surface) {
    AppSession &session = the_session_read(ticket);
    const bool running = session.export_in_progress();
    SwitchCells cells;
    cells.cells = {{"running", running}};
    OperatorResult result;
    result.ok = true;
    result.answer =
        OperatorAnswer::of_switches(std::make_shared<const SwitchCells>(std::move(cells)), [surface, running]() {
            return std::string("{\"surface\":") + json::quote(surface) +
                   ",\"running\":" + (running ? "true" : "false") + "}";
        });
    result.log.assign(1, log_line(LogLevel::Ok, std::string("export_job: ") +
                                                    (running ? "an export job is running on this session"
                                                             : "no export job is running on this session") +
                                                    "; this is a reading: not one accounting line was written"));
    return result;
}

OperatorResult run_handles(ReadingContext &ticket, const Params &, const std::string &surface) {
    AppSession &session = the_session_read(ticket);
    AppGizmoReading reading;
    reading.handles = session.gizmo().drawn_handles(ticket.viewport);
    reading.view = session.view_camera(ticket.viewport);
    reading.camera = session.camera_gizmo(ticket.viewport);
    reading.edit_digest = session.gizmo().timeline().edit_digest_now();
    const GizmoHandleDrawing &drawing = reading.handles;
    OperatorResult result;
    result.ok = true;
    result.answer = OperatorAnswer::of_handles(std::make_shared<const AppGizmoReading>(reading),
                                               [reading, surface]() { return handles_json(surface, reading); });
    result.log.assign(
        1, log_line(LogLevel::Ok, std::string("handles: ") + std::to_string(drawing.reading.families_drawn) +
                                      " handle family(ies) are drawn over the selection (" +
                                      std::to_string(drawing.reading.can_translate) + " bone(s) can translate, " +
                                      std::to_string(drawing.reading.can_rotate) + " can rotate) on a " +
                                      std::to_string(ticket.viewport.width) + "x" +
                                      std::to_string(ticket.viewport.height) +
                                      " viewport; this is a reading: not one accounting line was written"));
    return result;
}

OperatorResult run_properties(ReadingContext &ticket, const Params &, const std::string &surface) {
    AppSession &session = the_session_read(ticket);
    AppProperties reading;
    reading.pose = session.selected_pose();
    reading.computed = session.pose_if_computed();
    reading.morph = session.morph_weight();
    reading.camera = session.camera_framing();
    OperatorResult result;
    result.ok = true;
    result.answer = OperatorAnswer::of_properties(std::make_shared<const AppProperties>(reading),
                                                  [reading, surface]() { return properties_json(surface, reading); });
    result.log.assign(
        1, log_line(LogLevel::Ok,
                    std::string("properties: ") +
                        (reading.pose.ok ? "bone " + reading.pose.bone_name + " holds its seven cells"
                                         : "this frame answers no pose (" + one_line(reading.pose.problem) + ")") +
                        (reading.morph.selected ? "; the selected morph reads " + std::to_string(reading.morph.weight)
                                                : std::string()) +
                        (reading.camera.selected ? "; the scene camera's framing is selected" : std::string()) +
                        "; this is a reading: not one accounting line was written"));
    return result;
}

OperatorResult run_status(ReadingContext &ticket, const Params &, const std::string &surface) {
    AppSession &session = the_session_read(ticket);
    const AppCarriedEvidence &carried = session.carried_evidence();
    AppStatus reading;
    reading.status = carried.status;
    reading.message = carried.message;
    OperatorResult result;
    result.ok = true;
    result.answer = OperatorAnswer::of_status(std::make_shared<const AppStatus>(reading),
                                              [reading, surface]() { return status_json(surface, reading); });
    result.log.assign(
        1, log_line(LogLevel::Ok, std::string("status: the last verdict this session carries is '") +
                                      (reading.status.empty() ? std::string("-") : reading.status) +
                                      "', with the sentence the status line shows; this is a reading: not one"
                                      " accounting line was written"));
    return result;
}

//  这五条读的都是窗口每一拍要的那几格，所以它们是 Internal：有名字、有参数表（一个参数都没有）、有答案形状，
//  但不进承诺那一份清单。一条读数一个答案，一台"什么都答"的快照读数不存在。
Operator a_reading(const char *name, AnswerShape shape, const char *summary,
                   OperatorResult (*run)(ReadingContext &, const Params &, const std::string &)) {
    Operator op{name, {shape, OperatorVisibility::Internal}};
    op.summary = summary;
    op.set_reads([run](const Params &params, ReadingContext &ticket) { return run(ticket, params, ticket.surface); });
    return op;
}

}

std::vector<Operator> reading_operators() {
    return {
        a_reading("timeline", AnswerShape::Timeline,
                  "the timeline this session holds, read now: which project layer it belongs to (a new project is a"
                  " new layer, and a new layer is a new timeline) and the frame it has really been laid out to - the"
                  " right edge the time view is drawn to. The time view mounts on these two cells; nothing here"
                  " assembles a picture or moves the cursor",
                  &run_timeline),
        a_reading("export_job", AnswerShape::Switches,
                  "the export job this session runs, read now: whether one is running at all (the one cell the"
                  " window's progress row reads). The frames, the stage and the product of that job are the job's own"
                  " reading, not this one's",
                  &run_export_job),
        a_reading("handles", AnswerShape::Handles,
                  "the gizmo layer's whole reading of this call's viewport, read now: the handles it draws over the"
                  " selection (which families, the screen-space geometry of each family - its pivot, the viewport it"
                  " was laid out on, every candidate's two points and radius, and whether it is degenerate - and how"
                  " many bones of the selection can carry each family), the camera gizmo it draws over the scene"
                  " camera, the view those are laid out by (the editor camera's numbers, the assembly / picking /"
                  " scene camera digests and whether they agree), and the edit data that layer holds. Drawing them and"
                  " picking them read this same reading",
                  &run_handles),
        a_reading("properties", AnswerShape::Properties,
                  "the numbers the properties panel shows for the selection at this frame, read now: the selected"
                  " bone's seven cells (as they stand, and only if this frame has been computed), the selected morph's"
                  " weight, and the scene camera's framing. Reading them pushes no world: a frame that has not been"
                  " computed says so instead",
                  &run_properties),
        a_reading("status", AnswerShape::Status,
                  "the last verdict this session carries, read now: its status word and the sentence the status line"
                  " shows (that row reads these two cells instead of the evidence record)",
                  &run_status),
    };
}

}
}
