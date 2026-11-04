#include "session/session_rows.h"

#include "core/switch.h"
#include "eval/ik_cli_text.h"
#include "eval/motion_edit.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"
#include "session/editor_camera.h"
#include "session/app_session.h"
#include "session/model_usage_cells.h"
#include "session/editor_camera.h"
#include "session/row_model.h"
#include "session/session_action_door_internal.h"
#include "session/session_state_json.h"

#include <string>

namespace mmdm {
namespace session {
namespace {

std::string no_session(const char *name) {
    return std::string(name) + ": refusing: this session holds no scene (no project is open yet), so there is"
                               " nothing to act on; nothing was done";
}

bool wants_a_live_session(const char *name) {
    const SessionDecl *row = find_session_decl(name);
    return row != nullptr && row->needs_a_live_session;
}

std::string before_touching_the_session(const Session &session, const char *name) {
    if (wants_a_live_session(name) && !static_cast<const AppSession &>(session).has_session())
        return no_session(name);
    return {};
}

//  一行算子收的是借条（这一次调用的现场在它上面），而它动的那份会话在借条里那一格。
std::string before_touching_the_session(const ReadingContext &ctx, const char *name) {
    return before_touching_the_session(ctx.session, name);
}

//   点名那一格：没写这一格就是没点名（落在当前模型上），写了（哪怕写的是空串）就交给会话按名认。
ModelAddress the_model_this_call_names(const Params &params, const char *param_name = "model") {
    ModelAddress address;
    address.written = mmdm::param_named(params, param_name);
    address.text = mmdm::param_text(params, param_name);
    return address;
}

AppSession &the_session(ReadingContext &ticket) { return static_cast<AppSession &>(ticket.session); }

OperatorResult the_answer(AppSession &session, const char *name, const AppOutcome &outcome, const std::string &surface,
                          const AppEvidence *evidence = nullptr, const AppAppearance *appearance = nullptr,
                          const AppDigest *digest = nullptr, const AppIkGraph *ik_graph = nullptr,
                          const AppControllerValue *controller = nullptr) {
    OperatorResult result;
    if (!outcome.ok) {
        result.refuse(outcome.message.empty() ? std::string(name) + ": the action on this session refused it (status " +
                                                    outcome.status + "); nothing was done"
                                              : mmdm::one_line(outcome.message));
    } else {
        result.ok = true;
        result.log.assign(1, mmdm::log_line(LogLevel::Ok, mmdm::one_line(outcome.message)));
    }
    result.data_json = session_state_json(session, surface, (evidence != nullptr && outcome.ok) ? evidence : nullptr,
                                          (appearance != nullptr && outcome.ok) ? appearance : nullptr,
                                          (digest != nullptr && outcome.ok) ? digest : nullptr,
                                          (ik_graph != nullptr && outcome.ok) ? ik_graph : nullptr,
                                          (controller != nullptr && outcome.ok) ? controller : nullptr);
    return result;
}

OperatorResult the_refusal(const std::string &why) {
    OperatorResult result;
    result.refuse(mmdm::one_line(why));
    return result;
}

std::string refusal_state(const ReadingContext &ticket, const Params &, const std::string &) {
    return before_touching_the_session(ticket, "state");
}
OperatorResult run_state(ReadingContext &ticket, const Params &, const std::string &surface) {
    const std::string early = refusal_state(ticket, Params(), surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    const SessionDecl *row = find_session_decl("state");
    AppOutcome outcome;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.command = "state";
    outcome.message = std::string("state") + ": " + (row != nullptr ? row->doc : std::string());
    return the_answer(session, "state", outcome, surface);
}

std::string refusal_log(const ReadingContext &ticket, const Params &, const std::string &) {
    return before_touching_the_session(ticket, "log");
}
OperatorResult run_log(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_log(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    return the_refusal("log: this row has no operator face (it is only that one count of the "
                       "session's own account); nothing was done");
}

std::string refusal_evidence(const ReadingContext &ticket, const Params &, const std::string &) {
    return before_touching_the_session(ticket, "evidence");
}
OperatorResult run_evidence(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_evidence(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    AppEvidence evidence;
    const AppOutcome outcome = session.evidence_command(&evidence, the_model_this_call_names(params));
    return the_answer(session, "evidence", outcome, surface, &evidence);
}

std::string refusal_appearance(const ReadingContext &ticket, const Params &, const std::string &) {
    return before_touching_the_session(ticket, "appearance");
}
OperatorResult run_appearance(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_appearance(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    AppAppearance appearance;
    const AppOutcome outcome = session.appearance_command(&appearance, ticket.viewport);
    return the_answer(session, "appearance", outcome, surface, nullptr, &appearance);
}

std::string refusal_model_usage(const ReadingContext &ticket, const Params &, const std::string &) {
    return before_touching_the_session(ticket, "model_usage");
}
//   The rows and the sentence come from session/model_usage_cells.h and from nowhere else: this row hands the
//   evaluator's own account to the script side instead of keeping a second copy of those counts.
OperatorResult run_model_usage(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_model_usage(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    const TimelineSession *timeline = session.timeline_session();
    std::vector<std::string> notes;
    const std::vector<ModelUsageRow> rows =
        model_usage_rows(timeline->evaluator(), timeline->model_edit_versions(), &notes);
    const ModelUsageTotals totals = model_usage_totals(timeline->evaluator());
    SessionModelUsage row_cells;
    row_cells.rows = model_usage_rebuild_json(rows);
    row_cells.columns = model_usage_rebuild_columns(rows, totals);
    OperatorResult result;
    result.ok = true;
    result.data_json = session_state_json(session, surface, nullptr, nullptr, nullptr, nullptr, nullptr, &row_cells);
    result.log.push_back(log_line(
        LogLevel::Ok, "model_usage: " + row_cells.columns +
                          " (what the rebuild of each model of this scene cost so far: the state it was built with"
                          " and the sampler bound to its motion - one row per model in scene order, with the"
                          " two batch sums of those rows; the skin count is the assembly's own reading, not"
                          " this one's; this is a reading: not one accounting line was written)"));
    result.log.insert(result.log.end(), notes.begin(), notes.end());
    return result;
}

std::string refusal_digest(const ReadingContext &ticket, const Params &, const std::string &) {
    return before_touching_the_session(ticket, "digest");
}
OperatorResult run_digest(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_digest(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    AppDigest digest;
    const AppOutcome outcome = session.digest_command(
        mmdm::param_text(params, "scope"), mmdm::param_text(params, "frame"), mmdm::param_text(params, "start_frame"),
        mmdm::param_text(params, "preview"), ticket.viewport, &digest);
    return the_answer(session, "digest", outcome, surface, nullptr, nullptr, &digest);
}

std::string refusal_ik_graph(const ReadingContext &ticket, const Params &, const std::string &) {
    return before_touching_the_session(ticket, "ik_graph");
}
OperatorResult run_ik_graph(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_ik_graph(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    AppIkGraph reading;
    const AppOutcome outcome = session.ik_graph_command(&reading, the_model_this_call_names(params));
    return the_answer(session, "ik_graph", outcome, surface, nullptr, nullptr, nullptr, &reading);
}

std::string refusal_controller_value(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(ticket, "controller_value"); !early.empty())
        return early;
    const std::string frame = mmdm::param_text(params, "frame");
    if (frame.empty() || frame == "None")
        return {};
    int number = 0;
    return mmdm::param_integer(params, "controller_value", "frame", &number);
}
OperatorResult run_controller_value(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_controller_value(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    AppControllerValue reading;
    const AppOutcome outcome =
        session.controller_value_command(&reading, mmdm::param_text(params, "name"), mmdm::param_text(params, "frame"),
                                         the_model_this_call_names(params));
    return the_answer(session, "controller_value", outcome, surface, nullptr, nullptr, nullptr, nullptr, &reading);
}

std::string refusal_new_project(const ReadingContext &ticket, const Params &, const std::string &) {
    return before_touching_the_session(ticket, "new_project");
}
OperatorResult run_new_project(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_new_project(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    return the_answer(session, "new_project", SessionLibraryDoor::new_project(session), surface);
}

std::string refusal_add_model(const ReadingContext &ticket, const Params &, const std::string &) {
    return before_touching_the_session(ticket, "add_model");
}
OperatorResult run_add_model(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_add_model(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    return the_answer(session, "add_model", SessionLibraryDoor::add_model(session, mmdm::param_text(params, "path")),
                      surface);
}

//   重排的寻址：一份模型的身份（#3）与一个位置。两个都写成数，但不是同一件事 —— 位置不是身份。
std::string refusal_move_model(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(ticket, "move_model"); !early.empty())
        return early;
    int to = 0;
    return mmdm::param_integer(params, "move_model", "to", &to);
}

OperatorResult run_move_model(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_move_model(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    int to = 0;
    (void)mmdm::param_integer(params, "move_model", "to", &to);
    AppSession &session = the_session(ticket);
    return the_answer(session, "move_model",
                      SessionLibraryDoor::move_model(session, the_model_this_call_names(params, "identity"), to),
                      surface);
}

std::string refusal_open_motion(const ReadingContext &ticket, const Params &, const std::string &) {
    return before_touching_the_session(ticket, "open_motion");
}
OperatorResult run_open_motion(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_open_motion(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    return the_answer(session, "open_motion",
                      SessionLibraryDoor::open_motion(session, mmdm::param_text(params, "path")), surface);
}

std::string refusal_open_camera(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(ticket, "open_camera"); !early.empty())
        return early;
    if (mmdm::param_text(params, "path").empty()) {
        return "open_camera: refusing: it has to name the .vmd whose camera track this scene takes (an unnamed"
               " import would write nothing and a green exit code would then be read as a track that landed);"
               " nothing was done";
    }
    return {};
}
OperatorResult run_open_camera(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_open_camera(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    return the_answer(session, "open_camera",
                      SessionLibraryDoor::open_camera(session, mmdm::param_text(params, "path")), surface);
}

std::string refusal_open_project(const ReadingContext &ticket, const Params &, const std::string &) {
    return before_touching_the_session(ticket, "open_project");
}
OperatorResult run_open_project(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_open_project(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    return the_answer(session, "open_project",
                      SessionLibraryDoor::open_project(session, mmdm::param_text(params, "path")), surface);
}

std::string refusal_save_project(const ReadingContext &ticket, const Params &, const std::string &) {
    return before_touching_the_session(ticket, "save_project");
}
OperatorResult run_save_project(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_save_project(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    return the_answer(session, "save_project",
                      SessionLibraryDoor::save_project(session, mmdm::param_text(params, "path")), surface);
}

std::string refusal_export_baked_vmd(const ReadingContext &ticket, const Params &, const std::string &) {
    return before_touching_the_session(ticket, "export_baked_vmd");
}
OperatorResult run_export_baked_vmd(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_export_baked_vmd(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    return the_answer(session, "export_baked_vmd",
                      SessionLibraryDoor::export_baked_vmd(session, the_model_this_call_names(params),
                                                           mmdm::param_text(params, "path")),
                      surface);
}

std::string refusal_export_camera(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(ticket, "export_camera"); !early.empty())
        return early;
    if (mmdm::param_text(params, "path").empty()) {
        return "export_camera: refusing: this call names no path, and a camera track is written to a file - name the"
               " file to write it to; nothing was written";
    }
    return {};
}
OperatorResult run_export_camera(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_export_camera(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    return the_answer(session, "export_camera",
                      SessionLibraryDoor::export_camera(session, mmdm::param_text(params, "path")), surface);
}

std::string refusal_dump_bones(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(ticket, "dump_bones"); !early.empty()) {
        return early;
    }
    const std::string format = mmdm::param_text(params, "format");
    if (!format.empty() && format != "json") {
        return std::string("dump_bones: refusing: --format '") + format +
               "' is not one this entry writes (it writes json) - not one byte was written";
    }
    return {};
}
OperatorResult run_dump_bones(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_dump_bones(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    return the_answer(
        session, "dump_bones",
        SessionLibraryDoor::dump_bones(session, mmdm::param_text(params, "output"), mmdm::param_text(params, "model")),
        surface);
}

std::string refusal_set_frame(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(ticket, "set_frame"); !early.empty()) {
        return early;
    }
    int frame = 0;
    return mmdm::param_integer(params, "set_frame", "frame", &frame);
}
OperatorResult run_set_frame(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_set_frame(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    int frame = 0;
    (void)mmdm::param_integer(params, "set_frame", "frame", &frame);
    AppSession &session = the_session(ticket);
    return the_answer(session, "set_frame", SessionLibraryDoor::set_frame(session, frame), surface);
}

std::string refusal_select_bone(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(ticket, "select_bone"); !early.empty()) {
        return early;
    }
    int index = 0;
    if (const std::string bad = mmdm::param_integer(params, "select_bone", "index", &index); !bad.empty()) {
        return bad;
    }
    if (index < 0) {
        return std::string("operator 'select_bone': refusing: --index must be a non-negative integer"
                           " (got '") +
               mmdm::param_text(params, "index") + "'); nothing was done";
    }
    return {};
}
OperatorResult run_select_bone(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_select_bone(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    int index = 0;
    (void)mmdm::param_integer(params, "select_bone", "index", &index);
    AppSession &session = the_session(ticket);
    return the_answer(session, "select_bone",
                      SessionLibraryDoor::select_bone_on(session, index, the_model_this_call_names(params)), surface);
}

float pick_pixel_of(const Params &params, const char *name) {
    double value = 0.0;
    (void)mmdm::param_number(params, "pick", name, &value);
    return static_cast<float>(value);
}

std::string refusal_pick(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(ticket, "pick"); !early.empty()) {
        return early;
    }
    double x = 0.0;
    if (const std::string bad = mmdm::param_number(params, "pick", "x", &x); !bad.empty())
        return bad;
    double y = 0.0;
    return mmdm::param_number(params, "pick", "y", &y);
}
OperatorResult run_pick(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_pick(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    return the_answer(
        session, "pick",
        SessionLibraryDoor::pick(session, pick_pixel_of(params, "x"), pick_pixel_of(params, "y"), ticket.viewport),
        surface);
}

std::string refusal_select_model(const ReadingContext &ticket, const Params &, const std::string &) {
    return before_touching_the_session(ticket, "select_model");
}
OperatorResult run_select_model(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_select_model(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    return the_answer(session, "select_model", SessionLibraryDoor::select_model(session), surface);
}

std::string refusal_edit_pose(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(ticket, "edit_pose"); !early.empty()) {
        return early;
    }
    const std::string phase = mmdm::param_text(params, "phase");
    if (!phase.empty() && phase != "commit" && phase != "preview") {
        return "edit_pose: refusing: --phase must be one of commit / preview (got '" + phase + "'); nothing was done";
    }
    double value = 0.0;
    return mmdm::param_number(params, "edit_pose", "value", &value);
}
OperatorResult run_edit_pose(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_edit_pose(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    double value = 0.0;
    (void)mmdm::param_number(params, "edit_pose", "value", &value);
    AppSession &session = the_session(ticket);
    if (mmdm::param_text(params, "phase") == "preview") {
        return the_answer(session, "edit_pose",
                          SessionLibraryDoor::preview_pose(session, mmdm::param_text(params, "component"), value),
                          surface);
    }
    return the_answer(session, "edit_pose",
                      SessionLibraryDoor::edit_pose(session, mmdm::param_text(params, "component"), value), surface);
}

std::string refusal_edit_morph(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(ticket, "edit_morph"); !early.empty()) {
        return early;
    }
    const std::string morph = mmdm::param_text(params, "morph");
    if (morph.empty() || morph == "None") {
        return "edit_morph: refusing: --morph is required (it is the name this model wrote down); nothing was done";
    }
    const std::string phase = mmdm::param_text(params, "phase");
    if (!phase.empty() && phase != "commit" && phase != "preview") {
        return "edit_morph: refusing: --phase must be one of preview / commit (got '" + phase + "'); nothing was done";
    }
    double weight = 0.0;
    return mmdm::param_number(params, "edit_morph", "weight", &weight);
}
OperatorResult run_edit_morph(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_edit_morph(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    double weight = 0.0;
    (void)mmdm::param_number(params, "edit_morph", "weight", &weight);
    AppSession &session = the_session(ticket);
    const MorphPhase phase = mmdm::param_text(params, "phase") == "commit" ? MorphPhase::Commit : MorphPhase::Preview;
    return the_answer(session, "edit_morph",
                      SessionLibraryDoor::morph_weight(session, mmdm::param_text(params, "morph"), weight, phase,
                                                       the_model_this_call_names(params)),
                      surface);
}

std::string refusal_edit_camera(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(ticket, "edit_camera"); !early.empty()) {
        return early;
    }
    const std::string phase = mmdm::param_text(params, "phase");
    if (!phase.empty() && phase != "commit" && phase != "preview") {
        return "edit_camera: refusing: --phase must be one of commit / preview (got '" + phase + "'); nothing was done";
    }
    double value = 0.0;
    return mmdm::param_number(params, "edit_camera", "value", &value);
}
OperatorResult run_edit_camera(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_edit_camera(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    double value = 0.0;
    (void)mmdm::param_number(params, "edit_camera", "value", &value);
    AppSession &session = the_session(ticket);
    if (mmdm::param_text(params, "phase") == "preview") {
        return the_answer(session, "edit_camera",
                          SessionLibraryDoor::preview_camera(session, mmdm::param_text(params, "component"), value),
                          surface);
    }
    return the_answer(session, "edit_camera",
                      SessionLibraryDoor::camera_number(session, mmdm::param_text(params, "component"), value),
                      surface);
}

std::string refusal_keypose(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(ticket, "keypose"); !early.empty()) {
        return early;
    }
    int frame = 0;
    return mmdm::param_integer(params, "keypose", "frame", &frame);
}
OperatorResult run_keypose(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_keypose(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    int frame = 0;
    (void)mmdm::param_integer(params, "keypose", "frame", &frame);
    AppSession &session = the_session(ticket);
    const std::string bone = mmdm::param_text(params, "bone");
    return the_answer(session, "keypose",
                      SessionLibraryDoor::keypose(session, bone == "None" ? std::string() : bone, frame), surface);
}

namespace {

//   一条镜头键的六个数：哪一帧、注视点、角度、距离、视场角、透视。缺一个就按名拒绝（缺的那一个会被静默改写）。
struct CameraKeyWriteRequest {
    int frame = 0;
    Vec3 look_at;
    Vec3 angle;
    float distance = 0.0f;
    float fov_degrees = 30.0f;
    bool perspective = true;
};

std::string parse_camera_key_write(const Params &params, CameraKeyWriteRequest *out) {
    if (const std::string bad = mmdm::param_integer(params, "camera_set_key", "frame", &out->frame); !bad.empty())
        return bad;
    if (out->frame < 0) {
        return std::string("camera_set_key: refusing: --frame must be a non-negative whole number (got '") +
               mmdm::param_text(params, "frame") + "'); nothing was done";
    }
    for (const char *name : {"look_at", "angle", "distance", "fov"}) {
        if (!mmdm::param_named(params, name)) {
            return std::string("camera_set_key: refusing: --") + name +
                   " is required: one camera key is the whole framing (six numbers), and a write that left one of"
                   " them out would rewrite that number with something nobody named; nothing was done";
        }
    }
    std::string why;
    if (!mmdm::ik_parse_triple(mmdm::param_text(params, "look_at"), out->look_at, why)) {
        return "camera_set_key: refusing: --look_at needs x,y,z (" + why + "); nothing was written";
    }
    if (!mmdm::ik_parse_triple(mmdm::param_text(params, "angle"), out->angle, why)) {
        return "camera_set_key: refusing: --angle needs x,y,z in radians (" + why + "); nothing was written";
    }
    double distance = 0.0;
    if (const std::string bad = mmdm::param_number(params, "camera_set_key", "distance", &distance); !bad.empty())
        return bad;
    double fov = 0.0;
    if (const std::string bad = mmdm::param_number(params, "camera_set_key", "fov", &fov); !bad.empty())
        return bad;
    out->distance = static_cast<float>(distance);
    out->fov_degrees = static_cast<float>(fov);
    const std::string perspective = mmdm::param_text(params, "perspective");
    if (!perspective.empty() && perspective != "on" && perspective != "off") {
        return "camera_set_key: refusing: --perspective must be on or off (got '" + perspective +
               "'); nothing was done";
    }
    out->perspective = perspective != "off";
    return {};
}

}

std::string refusal_camera_set_key(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(ticket, "camera_set_key"); !early.empty())
        return early;
    CameraKeyWriteRequest request;
    return parse_camera_key_write(params, &request);
}
OperatorResult run_camera_set_key(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_camera_set_key(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    CameraKeyWriteRequest request;
    (void)parse_camera_key_write(params, &request);
    AppSession &session = the_session(ticket);
    return the_answer(session, "camera_set_key",
                      SessionLibraryDoor::camera_set_key(session, request.frame, request.look_at, request.angle,
                                                         request.distance, request.fov_degrees, request.perspective),
                      surface);
}

namespace {

//   set_key_curve 的参数：哪一条通道、那四条数。闭集与范围都在这里拒绝（参数表把它们再声明一次给读者）。
struct CurveWriteRequest {
    std::string bone;
    int frame = 0;
    std::string channel;
    InterpolationCurve curve;
};

std::string parse_curve_write(const Params &params, CurveWriteRequest *out) {
    out->bone = mmdm::param_text(params, "bone");
    if (out->bone.empty() || out->bone == "None") {
        return "set_key_curve: refusing: it has to name the bone whose key is rewritten -- a curve belongs to one"
               " bone's own key, and an unnamed write would have no target; nothing was done";
    }
    if (const std::string bad = mmdm::param_integer(params, "set_key_curve", "frame", &out->frame); !bad.empty())
        return bad;
    out->channel = mmdm::param_text(params, "channel");
    BoneCurveChannel channel = BoneCurveChannel::TranslationX;
    if (!mmdm::bone_curve_channel_from_name(out->channel, &channel)) {
        return "set_key_curve: refusing: '" + out->channel + "' is not one of the four channels (" +
               std::string(mmdm::kBoneCurveChannelNames) +
               ") - one channel one curve, and a key has no fifth one;"
               " nothing was done";
    }
    const std::string curve = mmdm::param_text(params, "curve");
    const std::vector<std::string> parts = mmdm::ik_split(curve, ',');
    if (parts.size() != 4) {
        return "set_key_curve: refusing: the curve needs four comma separated whole numbers (x1,y1,x2,y2), got '" +
               curve + "'; nothing was done";
    }
    std::uint8_t values[4] = {0, 0, 0, 0};
    for (std::size_t i = 0; i < 4; i++) {
        long long number = 0;
        if (!mmdm::ik_parse_int(parts[i], number) || number < 0 || number > 255) {
            return "set_key_curve: refusing: the curve's numbers are whole numbers in 0..255 (the VMD format's"
                   " quantisation), and '" +
                   mmdm::ik_trim(parts[i]) + "' is not one of them (in '" + curve + "'); nothing was done";
        }
        values[i] = static_cast<std::uint8_t>(number);
    }
    out->curve = InterpolationCurve{values[0], values[1], values[2], values[3]};
    return {};
}

}

std::string refusal_set_key_curve(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(ticket, "set_key_curve"); !early.empty())
        return early;
    CurveWriteRequest request;
    return parse_curve_write(params, &request);
}
OperatorResult run_set_key_curve(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_set_key_curve(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    CurveWriteRequest request;
    (void)parse_curve_write(params, &request);
    AppSession &session = the_session(ticket);
    return the_answer(session, "set_key_curve",
                      SessionLibraryDoor::set_key_curve(session, request.bone, request.frame, request.channel,
                                                        request.curve, the_model_this_call_names(params)),
                      surface);
}

std::string refusal_undo(const ReadingContext &ticket, const Params &, const std::string &) {
    return before_touching_the_session(ticket, "undo");
}
namespace {

struct ControllerWriteRequest {
    std::string name;
    int frame = 0;
    bool has_position = false;
    Vec3 position;
    bool has_rotation = false;
    Vec4 rotation;
};

std::string parse_controller_write(const Params &params, ControllerWriteRequest *out) {
    out->name = mmdm::param_text(params, "name");
    if (out->name.empty() || out->name == "None") {
        return "set_controller_value: refusing: it has to name the controller (or the bone) whose value is written"
               " -- an unnamed write would have no target; nothing was done";
    }
    if (const std::string bad = mmdm::param_integer(params, "set_controller_value", "frame", &out->frame); !bad.empty())
        return bad;
    const std::string position = mmdm::param_text(params, "position");
    if (!position.empty() && position != "None") {
        std::string why;
        if (!mmdm::ik_parse_triple(position, out->position, why)) {
            return "set_controller_value: refusing: the position needs x,y,z in MMD units (" + why +
                   "); nothing"
                   " was written";
        }
        out->has_position = true;
    }
    const std::string rotation = mmdm::param_text(params, "rotation");
    if (!rotation.empty() && rotation != "None") {
        const std::vector<std::string> parts = mmdm::ik_split(rotation, ',');
        if (parts.size() != 4) {
            return "set_controller_value: refusing: the rotation needs four comma separated numbers (x,y,z,w), got '" +
                   rotation + "'; nothing was written";
        }
        double values[4] = {0.0, 0.0, 0.0, 0.0};
        for (int i = 0; i < 4; i++) {
            if (!mmdm::ik_parse_float(parts[static_cast<std::size_t>(i)], values[i])) {
                return "set_controller_value: refusing: the rotation expects a number, got '" +
                       mmdm::ik_trim(parts[static_cast<std::size_t>(i)]) + "' (in '" + rotation +
                       "'); nothing was written";
            }
        }
        out->rotation = Vec4{static_cast<float>(values[0]), static_cast<float>(values[1]),
                             static_cast<float>(values[2]), static_cast<float>(values[3])};
        out->has_rotation = true;
    }
    if (!out->has_position && !out->has_rotation) {
        return "set_controller_value: refusing: name the position and/or the rotation to write -- a call that names"
               " neither would write no value at all and a green exit code would then be read as an edit that never"
               " happened; nothing was written";
    }
    return {};
}

}

std::string refusal_set_controller_value(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(ticket, "set_controller_value"); !early.empty())
        return early;
    ControllerWriteRequest request;
    return parse_controller_write(params, &request);
}
OperatorResult run_set_controller_value(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_set_controller_value(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    ControllerWriteRequest request;
    (void)parse_controller_write(params, &request);
    AppSession &session = the_session(ticket);
    return the_answer(session, "set_controller_value",
                      SessionLibraryDoor::set_controller_value(
                          session, request.name, request.frame, request.has_position, request.position,
                          request.has_rotation, request.rotation, the_model_this_call_names(params)),
                      surface);
}

OperatorResult run_undo(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_undo(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    return the_answer(session, "undo", SessionLibraryDoor::undo(session), surface);
}

std::string refusal_redo(const ReadingContext &ticket, const Params &, const std::string &) {
    return before_touching_the_session(ticket, "redo");
}
OperatorResult run_redo(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_redo(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    return the_answer(session, "redo", SessionLibraryDoor::redo(session), surface);
}

std::string refusal_set_preview(const ReadingContext &ticket, const Params &, const std::string &) {
    return before_touching_the_session(ticket, "set_preview");
}
OperatorResult run_set_preview(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_set_preview(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    return the_answer(session, "set_preview",
                      SessionLibraryDoor::set_preview(session, mmdm::param_text(params, "name")), surface);
}

//   这一跑用哪个渲染器（设值，不是取反）：落不落得下去由会话那一侧问渲染器表，这一行只转名字。
std::string refusal_set_render_device(const ReadingContext &ticket, const Params &, const std::string &) {
    return before_touching_the_session(ticket, "set_render_device");
}
OperatorResult run_set_render_device(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_set_render_device(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    return the_answer(session, "set_render_device",
                      SessionLibraryDoor::set_render_device(session, mmdm::param_text(params, "device")), surface);
}

std::string refusal_reset_physics(const ReadingContext &ticket, const Params &, const std::string &) {
    return before_touching_the_session(ticket, "reset_physics");
}
OperatorResult run_reset_physics(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_reset_physics(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    return the_answer(session, "reset_physics", SessionLibraryDoor::reset_physics(session), surface);
}

std::string refusal_switch_physics(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(ticket, "switch_physics"); !early.empty()) {
        return early;
    }
    mmdm::Switch value;
    if (!mmdm::parse_switch(mmdm::param_text(params, "on"), &value)) {
        return "switch_physics: refusing: --on takes " + mmdm::switch_expectation() + " (got '" +
               mmdm::param_text(params, "on") + "'); nothing was done";
    }
    return {};
}
OperatorResult run_switch_physics(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_switch_physics(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    mmdm::Switch value = mmdm::Switch::Off;
    (void)mmdm::parse_switch(mmdm::param_text(params, "on"), &value);
    return the_answer(session, "switch_physics", SessionLibraryDoor::switch_physics(session, value == mmdm::Switch::On),
                      surface);
}

std::string refusal_cancel_export(const ReadingContext &ticket, const Params &, const std::string &) {
    return before_touching_the_session(ticket, "cancel_export");
}
OperatorResult run_cancel_export(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_cancel_export(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    return the_answer(session, "cancel_export", SessionLibraryDoor::cancel_export(session), surface);
}

std::string refusal_discard_candidate_pose(const ReadingContext &ticket, const Params &, const std::string &) {
    return before_touching_the_session(ticket, "discard_candidate_pose");
}
OperatorResult run_discard_candidate_pose(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_discard_candidate_pose(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    return the_answer(session, "discard_candidate_pose", SessionLibraryDoor::discard_candidate_pose(session), surface);
}

bool param_is_given(const Params &params, const char *name) { return params.find(name) != params.end(); }

std::string refusal_move_view(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(ticket, "move_view"); !early.empty()) {
        return early;
    }
    EditorCameraGesture gesture = EditorCameraGesture::Orbit;
    if (!editor_camera_gesture_from(mmdm::param_text(params, "gesture"), &gesture)) {
        return std::string("move_view: refusing: --gesture '") + mmdm::param_text(params, "gesture") +
               "' is not one of " + editor_camera_gesture_names_text(" / ") + "; nothing was done";
    }
    const std::string which = editor_camera_gesture_name(gesture);
    const EditorCameraGestureNumbers wanted = editor_camera_gesture_numbers(gesture);
    const bool has_dx = param_is_given(params, "dx");
    const bool has_dy = param_is_given(params, "dy");
    const bool has_steps = param_is_given(params, "steps");
    if (!wanted.dx && has_dx) {
        return "move_view: refusing: --dx belongs to orbit and to pan, and this is " + which + "; nothing was done";
    }
    if (!wanted.dy && has_dy) {
        return "move_view: refusing: --dy belongs to orbit and to pan, and this is " + which + "; nothing was done";
    }
    if (!wanted.steps && has_steps) {
        return "move_view: refusing: --steps belongs to zoom, and this is " + which + "; nothing was done";
    }
    if (wanted.dx && !has_dx) {
        return "move_view: refusing: --gesture " + which +
               " needs --dx and --dy (the pixel delta that"
               " was dragged); nothing was done";
    }
    if (wanted.dy && !has_dy) {
        return "move_view: refusing: --gesture " + which +
               " needs --dx and --dy (the pixel delta that"
               " was dragged); nothing was done";
    }
    if (wanted.steps && !has_steps) {
        return "move_view: refusing: --gesture zoom needs --steps (the wheel notch count); nothing was"
               " done";
    }
    double number = 0.0;
    if (const std::string bad = mmdm::param_number(params, "move_view", "dx", &number); !bad.empty()) {
        return bad;
    }
    if (const std::string bad = mmdm::param_number(params, "move_view", "dy", &number); !bad.empty()) {
        return bad;
    }
    int steps = 0;
    if (const std::string bad = mmdm::param_integer(params, "move_view", "steps", &steps); !bad.empty()) {
        return bad;
    }
    if (wanted.steps && steps == 0) {
        return "move_view: refusing: --steps 0 scrolls nowhere (a zero notch count is not a dolly);"
               " nothing was done";
    }
    return {};
}

OperatorResult run_move_view(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_move_view(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    EditorCameraGesture gesture = EditorCameraGesture::Orbit;
    (void)editor_camera_gesture_from(mmdm::param_text(params, "gesture"), &gesture);
    double dx = 0.0;
    double dy = 0.0;
    int steps = 0;
    (void)mmdm::param_number(params, "move_view", "dx", &dx);
    (void)mmdm::param_number(params, "move_view", "dy", &dy);
    (void)mmdm::param_integer(params, "move_view", "steps", &steps);
    return the_answer(session, "move_view",
                      SessionLibraryDoor::move_view(session, gesture, static_cast<float>(dx), static_cast<float>(dy),
                                                    steps, ticket.viewport),
                      surface);
}

std::string refusal_attach_view(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(ticket, "attach_view"); !early.empty()) {
        return early;
    }
    const std::string text = mmdm::param_text(params, "attached");
    if (text.empty())
        return {};
    mmdm::Switch value;
    if (!mmdm::parse_switch(text, &value)) {
        return "attach_view: refusing: --attached takes " + mmdm::switch_expectation() + " (got '" + text +
               "'); nothing was done";
    }
    return {};
}

OperatorResult run_attach_view(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_attach_view(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    const std::string text = mmdm::param_text(params, "attached");
    const bool named = mmdm::param_named(params, "attached");
    mmdm::Switch value = mmdm::Switch::Off;
    if (!text.empty())
        (void)mmdm::parse_switch(text, &value);
    return the_answer(session, "attach_view",
                      SessionLibraryDoor::attach_view(session, value == mmdm::Switch::On, named), surface);
}

std::string refusal_switch_panel(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(ticket, "switch_panel"); !early.empty()) {
        return early;
    }
    AppPanel panel;
    if (!app_panel_from_name(mmdm::param_text(params, "panel"), &panel)) {
        return std::string("switch_panel: refusing: --panel '") + mmdm::param_text(params, "panel") +
               "' is not one of " + app_panel_names_text(" / ") + "; nothing was done";
    }
    mmdm::Switch value;
    if (!mmdm::parse_switch(mmdm::param_text(params, "on"), &value)) {
        return "switch_panel: refusing: --on takes " + mmdm::switch_expectation() + " (got '" +
               mmdm::param_text(params, "on") + "'); nothing was done";
    }
    return {};
}

OperatorResult run_switch_panel(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_switch_panel(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    AppPanel panel = AppPanel::Viewport;
    (void)app_panel_from_name(mmdm::param_text(params, "panel"), &panel);
    mmdm::Switch value = mmdm::Switch::Off;
    (void)mmdm::parse_switch(mmdm::param_text(params, "on"), &value);
    return the_answer(session, "switch_panel",
                      SessionLibraryDoor::switch_panel(session, panel, value == mmdm::Switch::On), surface);
}

std::string refusal_build_ik_graph(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(ticket, "build_ik_graph"); !early.empty()) {
        return early;
    }
    mmdm::Switch value;
    const std::string text = mmdm::param_text(params, "force");
    if (!text.empty() && !mmdm::parse_switch(text, &value)) {
        return "build_ik_graph: refusing: --force takes " + mmdm::switch_expectation() + "; nothing was done";
    }
    return {};
}

OperatorResult run_build_ik_graph(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_build_ik_graph(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    mmdm::Switch value = mmdm::Switch::Off;
    const std::string text = mmdm::param_text(params, "force");
    if (!text.empty())
        (void)mmdm::parse_switch(text, &value);
    return the_answer(
        session, "build_ik_graph",
        SessionLibraryDoor::build_ik_graph(session, value == mmdm::Switch::On, the_model_this_call_names(params)),
        surface);
}

std::string refusal_build_controllers(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(ticket, "build_controllers"); !early.empty()) {
        return early;
    }
    mmdm::Switch value;
    const std::string text = mmdm::param_text(params, "force");
    if (!text.empty() && !mmdm::parse_switch(text, &value)) {
        return "build_controllers: refusing: --force takes " + mmdm::switch_expectation() + "; nothing was done";
    }
    return {};
}

OperatorResult run_build_controllers(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_build_controllers(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    mmdm::Switch value = mmdm::Switch::Off;
    const std::string text = mmdm::param_text(params, "force");
    if (!text.empty())
        (void)mmdm::parse_switch(text, &value);
    const ModelAddress address = the_model_this_call_names(params);
    const AppOutcome outcome = SessionLibraryDoor::build_controllers(session, value == mmdm::Switch::On, address);
    std::size_t named = 0;
    const AppIkGraph reading = session.model_index_of(address, &named) ? session.ik_graph(named) : AppIkGraph{};
    return the_answer(session, "build_controllers", outcome, surface, nullptr, nullptr, nullptr, &reading);
}

std::string refusal_collapse_controllers(const ReadingContext &ticket, const Params &, const std::string &) {
    return before_touching_the_session(ticket, "collapse_controllers");
}

OperatorResult run_collapse_controllers(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_collapse_controllers(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    const ModelAddress address = the_model_this_call_names(params);
    const AppOutcome outcome = SessionLibraryDoor::collapse_controllers(session, address);
    std::size_t named = 0;
    const AppIkGraph reading = session.model_index_of(address, &named) ? session.ik_graph(named) : AppIkGraph{};
    return the_answer(session, "collapse_controllers", outcome, surface, nullptr, nullptr, nullptr, &reading);
}

//   给了、而且读得出来才算点名（--grid 后面没跟值时读成空串，与"没给"同一支）。
bool a_named_switch(const Params &params, const char *name, mmdm::Switch *value) {
    const std::string text = mmdm::param_text(params, name);
    if (text.empty())
        return false;
    return mmdm::parse_switch(text, value);
}

std::string refusal_render_display(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(ticket, "render_display"); !early.empty()) {
        return early;
    }
    mmdm::Switch value;
    if (!a_named_switch(params, "gizmo", &value) && !a_named_switch(params, "grid", &value) &&
        !a_named_switch(params, "axes", &value) && !a_named_switch(params, "overlay", &value)) {
        return "render_display: refusing: it has to name at least one of --gizmo / --grid / --axes /"
               " --overlay (a call that changes nothing is refused rather than counted as a press);"
               " nothing was done";
    }
    return {};
}

OperatorResult run_render_display(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_render_display(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    cpu_render::DisplayOptions wanted = session.display_options();
    bool overlay = session.overlay();
    mmdm::Switch value = mmdm::Switch::On;
    if (a_named_switch(params, "gizmo", &value))
        wanted.gizmo = value == mmdm::Switch::On;
    if (a_named_switch(params, "grid", &value))
        wanted.grid = value == mmdm::Switch::On;
    if (a_named_switch(params, "axes", &value))
        wanted.axes = value == mmdm::Switch::On;
    if (a_named_switch(params, "overlay", &value))
        overlay = value == mmdm::Switch::On;
    return the_answer(session, "render_display", SessionLibraryDoor::render_display(session, wanted, overlay), surface);
}

//   一行一行的寻址：这一格收的是一串身份（row_model 给出的那一串），它说的是"哪一行"，不是"第可见几行"。
std::string refusal_select_row(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(ticket, "select_row"); !early.empty()) {
        return early;
    }
    session::RowIdentity identity;
    const std::string text = mmdm::param_text(params, "row");
    if (!session::parse_row_identity(text, &identity)) {
        return std::string("select_row: refusing: --row '") + text + "' is not a row identity (" +
               session::row_identity_syntax_text() + "); nothing was done";
    }
    SelectMode mode = SelectMode::Replace;
    const std::string mode_text = mmdm::param_text(params, "mode");
    if (!mode_text.empty() && !parse_select_mode(mode_text, &mode)) {
        return std::string("select_row: refusing: --mode must be one of ") + select_mode_list() + " (got '" +
               mode_text + "'); nothing was done";
    }
    return {};
}

OperatorResult run_select_row(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_select_row(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    SelectMode mode = SelectMode::Replace;
    const std::string mode_text = mmdm::param_text(params, "mode");
    if (!mode_text.empty())
        (void)parse_select_mode(mode_text, &mode);
    AppSession &session = the_session(ticket);
    return the_answer(session, "select_row",
                      SessionLibraryDoor::select_row(session, mmdm::param_text(params, "row"), mode), surface);
}

std::string refusal_delete_model(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(ticket, "delete_model"); !early.empty())
        return early;
    return {};
}

OperatorResult run_delete_model(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_delete_model(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    return the_answer(session, "delete_model",
                      SessionLibraryDoor::delete_model(session, the_model_this_call_names(params)), surface);
}

//   一个键的寻址：行身份 + 帧。它选的是"那一行在那一帧的那一个键"，不是"第几个键"。
std::string refusal_select_key(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(ticket, "select_key"); !early.empty()) {
        return early;
    }
    session::RowIdentity identity;
    const std::string text = mmdm::param_text(params, "row");
    if (!session::parse_row_identity(text, &identity)) {
        return std::string("select_key: refusing: --row '") + text + "' is not a row identity (" +
               session::row_identity_syntax_text() + "); nothing was done";
    }
    int frame = 0;
    return mmdm::param_integer(params, "select_key", "frame", &frame);
}

OperatorResult run_select_key(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_select_key(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    int frame = 0;
    (void)mmdm::param_integer(params, "select_key", "frame", &frame);
    AppSession &session = the_session(ticket);
    return the_answer(session, "select_key",
                      SessionLibraryDoor::select_key(session, mmdm::param_text(params, "row"), frame), surface);
}

std::string refusal_delete_key(const ReadingContext &ticket, const Params &, const std::string &) {
    return before_touching_the_session(ticket, "delete_key");
}

OperatorResult run_delete_key(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_delete_key(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(ticket);
    return the_answer(session, "delete_key", SessionLibraryDoor::delete_key(session), surface);
}

std::string refusal_step_frame(const ReadingContext &ticket, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(ticket, "step_frame"); !early.empty()) {
        return early;
    }
    int frames = 0;
    if (const std::string bad = mmdm::param_integer(params, "step_frame", "frames", &frames); !bad.empty()) {
        return bad;
    }
    if (frames == 0) {
        return std::string("step_frame: refusing: --frames 0 walks nowhere (a press that changes nothing is"
                           " refused rather than counted as a step); nothing was done");
    }
    return {};
}

OperatorResult run_step_frame(ReadingContext &ticket, const Params &params, const std::string &surface) {
    const std::string early = refusal_step_frame(ticket, params, surface);
    if (!early.empty())
        return the_refusal(early);
    int frames = 0;
    (void)mmdm::param_integer(params, "step_frame", "frames", &frames);
    AppSession &session = the_session(ticket);
    return the_answer(session, "step_frame", SessionLibraryDoor::step_frame(session, frames), surface);
}

} // namespace

const SessionDeclImpl kStateRow{run_state, refusal_state};
const SessionDeclImpl kLogRow{run_log, refusal_log};
const SessionDeclImpl kEvidenceRow{run_evidence, refusal_evidence};
const SessionDeclImpl kAppearanceRow{run_appearance, refusal_appearance};
const SessionDeclImpl kModelUsageRow{run_model_usage, refusal_model_usage};
const SessionDeclImpl kDigestRow{run_digest, refusal_digest};
const SessionDeclImpl kNewProjectRow{run_new_project, refusal_new_project};
const SessionDeclImpl kAddModelRow{run_add_model, refusal_add_model};
const SessionDeclImpl kMoveModelRow{run_move_model, refusal_move_model};
const SessionDeclImpl kOpenMotionRow{run_open_motion, refusal_open_motion};
const SessionDeclImpl kOpenCameraRow{run_open_camera, refusal_open_camera};
const SessionDeclImpl kOpenProjectRow{run_open_project, refusal_open_project};
const SessionDeclImpl kSaveProjectRow{run_save_project, refusal_save_project};
const SessionDeclImpl kExportBakedVmdRow{run_export_baked_vmd, refusal_export_baked_vmd};
const SessionDeclImpl kExportCameraRow{run_export_camera, refusal_export_camera};
const SessionDeclImpl kDumpBonesRow{run_dump_bones, refusal_dump_bones};
const SessionDeclImpl kSetFrameRow{run_set_frame, refusal_set_frame};
const SessionDeclImpl kSelectBoneRow{run_select_bone, refusal_select_bone};
const SessionDeclImpl kPickRow{run_pick, refusal_pick};
const SessionDeclImpl kSelectModelRow{run_select_model, refusal_select_model};
const SessionDeclImpl kDeleteModelRow{run_delete_model, refusal_delete_model};
const SessionDeclImpl kEditPoseRow{run_edit_pose, refusal_edit_pose};
const SessionDeclImpl kEditMorphRow{run_edit_morph, refusal_edit_morph};
const SessionDeclImpl kEditCameraRow{run_edit_camera, refusal_edit_camera};
const SessionDeclImpl kKeyposeRow{run_keypose, refusal_keypose};
const SessionDeclImpl kCameraSetKeyRow{run_camera_set_key, refusal_camera_set_key};
const SessionDeclImpl kSetControllerValueRow{run_set_controller_value, refusal_set_controller_value};
const SessionDeclImpl kSetKeyCurveRow{run_set_key_curve, refusal_set_key_curve};
const SessionDeclImpl kUndoRow{run_undo, refusal_undo};
const SessionDeclImpl kRedoRow{run_redo, refusal_redo};
const SessionDeclImpl kSetPreviewRow{run_set_preview, refusal_set_preview};
const SessionDeclImpl kSetRenderDeviceRow{run_set_render_device, refusal_set_render_device};
const SessionDeclImpl kResetPhysicsRow{run_reset_physics, refusal_reset_physics};
const SessionDeclImpl kSwitchPhysicsRow{run_switch_physics, refusal_switch_physics};
const SessionDeclImpl kMoveViewRow{run_move_view, refusal_move_view};
const SessionDeclImpl kAttachViewRow{run_attach_view, refusal_attach_view};
const SessionDeclImpl kSwitchPanelRow{run_switch_panel, refusal_switch_panel};
const SessionDeclImpl kRenderDisplayRow{run_render_display, refusal_render_display};
const SessionDeclImpl kSelectRowRow{run_select_row, refusal_select_row};
const SessionDeclImpl kIkGraphRow{run_ik_graph, refusal_ik_graph};
const SessionDeclImpl kControllerValueRow{run_controller_value, refusal_controller_value};
const SessionDeclImpl kBuildIkGraphRow{run_build_ik_graph, refusal_build_ik_graph};
const SessionDeclImpl kBuildControllersRow{run_build_controllers, refusal_build_controllers};
const SessionDeclImpl kCollapseControllersRow{run_collapse_controllers, refusal_collapse_controllers};
const SessionDeclImpl kSelectKeyRow{run_select_key, refusal_select_key};
const SessionDeclImpl kDeleteKeyRow{run_delete_key, refusal_delete_key};
const SessionDeclImpl kStepFrameRow{run_step_frame, refusal_step_frame};
const SessionDeclImpl kCancelExportRow{run_cancel_export, refusal_cancel_export};
const SessionDeclImpl kDiscardCandidatePoseRow{run_discard_candidate_pose, refusal_discard_candidate_pose};

}
}
