#include "operators/reading_operators.h"
#include "core/log_line.h"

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

//  借条上那一份会话：只读算子收的是它的只读视图，于是它读到的每一格都是会话的 const 重载。
const AppSession &the_session_read(const ReadingContext &ticket) {
    return static_cast<const AppSession &>(ticket.session);
}

OperatorResult run_timeline(const ReadingContext &ticket, const Params &, const std::string &surface) {
    const AppSession &session = the_session_read(ticket);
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

OperatorResult run_export_progress(const ReadingContext &ticket, const Params &, const std::string &surface) {
    const AppSession &session = the_session_read(ticket);
    const AppExportProgressReport progress = session.export_progress();
    OperatorResult result;
    if (!progress.started) {
        result.refuse("export_progress: refusing: no export has been started in this session, so there is no"
                      " progress of one to read; nothing was read and nothing was written");
        return result;
    }
    result.ok = true;
    result.answer =
        OperatorAnswer::of_export_progress(std::make_shared<const AppExportProgressReport>(progress),
                                           [progress, surface]() { return export_progress_json(surface, progress); });
    result.log.assign(1, log_line(LogLevel::Ok, std::string("export_progress: ") + export_progress_text(progress) +
                                                    "; this is a reading: not one accounting line was written"));
    return result;
}

//  手柄那一条读的是会话自己的现场（这一对像素落进手柄那一格），而它一个字节的输入都不写：它收可写的那一份，
//  声明仍然是空集。
OperatorResult run_handles(WritingContext &ticket, const Params &, const std::string &surface) {
    AppSession &session = static_cast<AppSession &>(ticket.session);
    AppGizmoReading reading;
    reading.handles = session.gizmo().drawn_handles(*ticket.read.gesture, ticket.read.viewport);
    reading.view = session.view_camera(*ticket.read.gesture, ticket.read.viewport);
    reading.camera = session.camera_gizmo(*ticket.read.gesture, ticket.read.viewport);
    reading.edit_digest = session.gizmo().timeline().edit_digest_now();
    reading.dragging = session.gizmo().dragging(*ticket.read.gesture);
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
                                      std::to_string(ticket.read.viewport.width) + "x" +
                                      std::to_string(ticket.read.viewport.height) +
                                      " viewport; this is a reading: not one accounting line was written"));
    return result;
}

//  属性那一条读的是这一帧的姿态与取景，两者在会话那一侧都落在缓存上（还不是 const 的）：它同样收可写的那一份，
//  声明是空集。
OperatorResult run_properties(WritingContext &ticket, const Params &, const std::string &surface) {
    AppSession &session = static_cast<AppSession &>(ticket.session);
    AppProperties reading;
    reading.pose = session.selected_pose(*ticket.read.gesture);
    reading.computed = session.pose_if_computed(*ticket.read.gesture);
    reading.morph = session.morph_weight(*ticket.read.gesture);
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

OperatorResult run_status(const ReadingContext &ticket, const Params &, const std::string &surface) {
    const AppSession &session = the_session_read(ticket);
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

//  这几条读的都是窗口每一拍要的那几格，所以它们是 Internal：有名字、有参数表（一个参数都没有）、有答案形状，
//  但不进承诺那一份清单。一条读数一个答案，一台"什么都答"的快照读数不存在。
Operator a_reading(const char *name, Writes writes, AnswerShape shape, const char *summary,
                   OperatorResult (*run)(const ReadingContext &, const Params &, const std::string &)) {
    Operator op{name, {shape, OperatorVisibility::Internal, writes}};
    op.summary = summary;
    op.set_the_implementation(
        [run](const Params &params, const ReadingContext &ticket) { return run(ticket, params, ticket.surface); });
    return op;
}

//  另外两条读的是会话自己那几格（手柄的现场、这一帧的姿态与取景），它们在会话那一侧还不是 const 的：
//  于是它们收可写的那一半，声明仍旧是空集 —— 可写面说的是输入，不是"手里有没有会话"。
Operator a_reading_of_the_session_own_cells(const char *name, Writes writes, AnswerShape shape, const char *summary,
                                            OperatorResult (*run)(WritingContext &, const Params &,
                                                                  const std::string &)) {
    Operator op{name, {shape, OperatorVisibility::Internal, writes}};
    op.summary = summary;
    op.set_the_implementation(
        [run](const Params &params, WritingContext &ticket) { return run(ticket, params, ticket.read.surface); });
    return op;
}

}

std::vector<Operator> reading_operators() {
    return {
        a_reading("timeline", kWritesNothing, AnswerShape::Timeline,
                  "the timeline this session holds, read now: which project layer it belongs to (a new project is a"
                  " new layer, and a new layer is a new timeline) and the frame it has really been laid out to - the"
                  " right edge the time view is drawn to. The time view mounts on these two cells; nothing here"
                  " assembles a picture or moves the cursor",
                  &run_timeline),
        a_reading("export_progress", kWritesNothing, AnswerShape::ExportProgress,
                  "where the export this session is running (or the one it ran last) stands, read now: whether one is"
                  " running at all, the frames delivered (+1 per frame, monotonically non-decreasing), the stage it is"
                  " inside, whether it has finished, was cancelled or failed, the product path with its byte count and"
                  " sha256 once one landed, the temporary directory, and the problem when it did not. It writes"
                  " nothing, and the window's progress row is written from this one answer. With no export started in"
                  " this session it is refused by name",
                  &run_export_progress),
        a_reading_of_the_session_own_cells(
            "handles", kWritesNothing, AnswerShape::Handles,
            "the gizmo layer's whole reading of this call's viewport, read now: the handles it draws over the"
            " selection (which families, the screen-space geometry of each family - its pivot, the viewport it"
            " was laid out on, every candidate's two points and radius, and whether it is degenerate - and how"
            " many bones of the selection can carry each family), the camera gizmo it draws over the scene"
            " camera, the view those are laid out by (the editor camera's numbers, the assembly / picking /"
            " scene camera digests and whether they agree), and the edit data that layer holds. Drawing them and"
            " picking them read this same reading",
            &run_handles),
        a_reading_of_the_session_own_cells(
            "properties", kWritesNothing, AnswerShape::Properties,
            "the numbers the properties panel shows for the selection at this frame, read now: the selected"
            " bone's seven cells (as they stand, and only if this frame has been computed), the selected morph's"
            " weight, and the scene camera's framing. Reading them pushes no world: a frame that has not been"
            " computed says so instead",
            &run_properties),
        a_reading("status", kWritesNothing, AnswerShape::Status,
                  "the last verdict this session carries, read now: its status word and the sentence the status line"
                  " shows (that row reads these two cells instead of the evidence record)",
                  &run_status),
    };
}

}
}
