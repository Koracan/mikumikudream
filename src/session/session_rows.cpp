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
namespace gui {
namespace {

std::string no_session(const char *name) { return mmdm::missing_context_reason(kNeedsSession, name); }

bool wants_a_live_session(const char *name) {
    const SessionDecl *row = find_session_decl(name);
    return row != nullptr && row->context == SessionDeclContext::Session;
}

std::string before_touching_the_session(const SessionMarker *session, const char *name) {
    if (session == nullptr)
        return no_session(name);
    if (wants_a_live_session(name) && !static_cast<const AppSession *>(session)->has_session()) {
        return no_session(name);
    }
    return {};
}

//   点名那一格：没写这一格就是没点名（落在当前模型上），写了（哪怕写的是空串）就交给会话按名认。
ModelAddress the_model_this_call_names(const Params &params, const char *param_name = "model") {
    ModelAddress address;
    address.written = mmdm::param_named(params, param_name);
    address.text = mmdm::param_text(params, param_name);
    return address;
}

AppSession &the_session(SessionMarker &marker) { return static_cast<AppSession &>(marker); }
const AppSession *the_session(const SessionMarker *marker) { return static_cast<const AppSession *>(marker); }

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

std::string refusal_state(const SessionMarker *session, const Params &, const std::string &) {
    return before_touching_the_session(session, "state");
}
OperatorResult run_state(SessionMarker &marker, const Params &, const std::string &surface) {
    const std::string early = refusal_state(&marker, Params(), surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    const SessionDecl *row = find_session_decl("state");
    AppOutcome outcome;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.command = "state";
    outcome.message = std::string("state") + ": " + (row != nullptr ? row->doc : std::string());
    return the_answer(session, "state", outcome, surface);
}

std::string refusal_log(const SessionMarker *session, const Params &, const std::string &) {
    return before_touching_the_session(session, "log");
}
OperatorResult run_log(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_log(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    return the_refusal("log: this row has no operator face (it is only that one count of the "
                       "session's own account); nothing was done");
}

std::string refusal_evidence(const SessionMarker *session, const Params &, const std::string &) {
    return before_touching_the_session(session, "evidence");
}
OperatorResult run_evidence(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_evidence(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    AppEvidence evidence;
    const AppOutcome outcome = session.evidence_command(&evidence, the_model_this_call_names(params));
    return the_answer(session, "evidence", outcome, surface, &evidence);
}

std::string refusal_appearance(const SessionMarker *session, const Params &, const std::string &) {
    return before_touching_the_session(session, "appearance");
}
OperatorResult run_appearance(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_appearance(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    AppAppearance appearance;
    const AppOutcome outcome = session.appearance_command(&appearance);
    return the_answer(session, "appearance", outcome, surface, nullptr, &appearance);
}

std::string refusal_model_usage(const SessionMarker *session, const Params &, const std::string &) {
    return before_touching_the_session(session, "model_usage");
}
//   The rows and the sentence come from session/model_usage_cells.h and from nowhere else: this row hands the
//   evaluator's own account to the script side instead of keeping a second copy of those counts.
OperatorResult run_model_usage(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_model_usage(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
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
                          " this one's; these are the rows timeline_dump writes into its report, read here on"
                          " this live session; this is a reading: not one accounting line was written)"));
    result.log.insert(result.log.end(), notes.begin(), notes.end());
    return result;
}

std::string refusal_digest(const SessionMarker *session, const Params &, const std::string &) {
    return before_touching_the_session(session, "digest");
}
OperatorResult run_digest(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_digest(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    AppDigest digest;
    const AppOutcome outcome =
        session.digest_command(mmdm::param_text(params, "scope"), mmdm::param_text(params, "frame"),
                               mmdm::param_text(params, "start_frame"), mmdm::param_text(params, "preview"), &digest);
    return the_answer(session, "digest", outcome, surface, nullptr, nullptr, &digest);
}

std::string refusal_ik_graph(const SessionMarker *session, const Params &, const std::string &) {
    return before_touching_the_session(session, "ik_graph");
}
OperatorResult run_ik_graph(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_ik_graph(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    AppIkGraph reading;
    const AppOutcome outcome = session.ik_graph_command(&reading, the_model_this_call_names(params));
    return the_answer(session, "ik_graph", outcome, surface, nullptr, nullptr, nullptr, &reading);
}

std::string refusal_controller_value(const SessionMarker *session, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(session, "controller_value"); !early.empty())
        return early;
    const std::string frame = mmdm::param_text(params, "frame");
    if (frame.empty() || frame == "None")
        return {};
    int number = 0;
    return mmdm::param_integer(params, "controller_value", "frame", &number);
}
OperatorResult run_controller_value(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_controller_value(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    AppControllerValue reading;
    const AppOutcome outcome =
        session.controller_value_command(&reading, mmdm::param_text(params, "name"), mmdm::param_text(params, "frame"),
                                         the_model_this_call_names(params));
    return the_answer(session, "controller_value", outcome, surface, nullptr, nullptr, nullptr, nullptr, &reading);
}

std::string refusal_new_project(const SessionMarker *session, const Params &, const std::string &) {
    return before_touching_the_session(session, "new_project");
}
OperatorResult run_new_project(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_new_project(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    return the_answer(session, "new_project", SessionLibraryDoor::new_project(session), surface);
}

std::string refusal_add_model(const SessionMarker *session, const Params &, const std::string &) {
    return before_touching_the_session(session, "add_model");
}
OperatorResult run_add_model(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_add_model(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    return the_answer(session, "add_model", SessionLibraryDoor::add_model(session, mmdm::param_text(params, "path")),
                      surface);
}

//   重排的寻址：一份模型的身份（#3）与一个位置。两个都写成数，但不是同一件事 —— 位置不是身份。
std::string refusal_move_model(const SessionMarker *session, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(session, "move_model"); !early.empty())
        return early;
    int to = 0;
    return mmdm::param_integer(params, "move_model", "to", &to);
}

OperatorResult run_move_model(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_move_model(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    int to = 0;
    (void)mmdm::param_integer(params, "move_model", "to", &to);
    AppSession &session = the_session(marker);
    return the_answer(session, "move_model",
                      SessionLibraryDoor::move_model(session, the_model_this_call_names(params, "identity"), to),
                      surface);
}

std::string refusal_open_motion(const SessionMarker *session, const Params &, const std::string &) {
    return before_touching_the_session(session, "open_motion");
}
OperatorResult run_open_motion(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_open_motion(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    return the_answer(session, "open_motion",
                      SessionLibraryDoor::open_motion(session, mmdm::param_text(params, "path")), surface);
}

std::string refusal_open_camera(const SessionMarker *session, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(session, "open_camera"); !early.empty())
        return early;
    if (mmdm::param_text(params, "path").empty()) {
        return "open_camera: refusing: it has to name the .vmd whose camera track this scene takes (an unnamed"
               " import would write nothing and a green exit code would then be read as a track that landed);"
               " nothing was done";
    }
    return {};
}
OperatorResult run_open_camera(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_open_camera(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    return the_answer(session, "open_camera",
                      SessionLibraryDoor::open_camera(session, mmdm::param_text(params, "path")), surface);
}

std::string refusal_open_project(const SessionMarker *session, const Params &, const std::string &) {
    return before_touching_the_session(session, "open_project");
}
OperatorResult run_open_project(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_open_project(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    return the_answer(session, "open_project",
                      SessionLibraryDoor::open_project(session, mmdm::param_text(params, "path")), surface);
}

std::string refusal_save_project(const SessionMarker *session, const Params &, const std::string &) {
    return before_touching_the_session(session, "save_project");
}
OperatorResult run_save_project(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_save_project(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    return the_answer(session, "save_project",
                      SessionLibraryDoor::save_project(session, mmdm::param_text(params, "path")), surface);
}

std::string refusal_export_baked_vmd(const SessionMarker *session, const Params &, const std::string &) {
    return before_touching_the_session(session, "export_baked_vmd");
}
OperatorResult run_export_baked_vmd(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_export_baked_vmd(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    return the_answer(session, "export_baked_vmd",
                      SessionLibraryDoor::export_baked_vmd(session, the_model_this_call_names(params),
                                                           mmdm::param_text(params, "path")),
                      surface);
}

std::string refusal_export_camera(const SessionMarker *session, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(session, "export_camera"); !early.empty())
        return early;
    if (mmdm::param_text(params, "path").empty()) {
        return "export_camera: refusing: this call names no path, and a camera track is written to a file - name the"
               " file to write it to; nothing was written";
    }
    return {};
}
OperatorResult run_export_camera(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_export_camera(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    return the_answer(session, "export_camera",
                      SessionLibraryDoor::export_camera(session, mmdm::param_text(params, "path")), surface);
}

std::string refusal_dump_bones(const SessionMarker *session, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(session, "dump_bones"); !early.empty()) {
        return early;
    }
    const std::string format = mmdm::param_text(params, "format");
    if (!format.empty() && format != "json") {
        return std::string("dump_bones: refusing: --format '") + format +
               "' is not one this entry writes (it writes json); '" + format +
               "' is the headless entry's other shape, and this entry writes the shape json writes"
               " - not one byte was written";
    }
    return {};
}
OperatorResult run_dump_bones(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_dump_bones(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    return the_answer(
        session, "dump_bones",
        SessionLibraryDoor::dump_bones(session, mmdm::param_text(params, "output"), mmdm::param_text(params, "model")),
        surface);
}

std::string refusal_set_frame(const SessionMarker *session, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(session, "set_frame"); !early.empty()) {
        return early;
    }
    int frame = 0;
    return mmdm::param_integer(params, "set_frame", "frame", &frame);
}
OperatorResult run_set_frame(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_set_frame(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    int frame = 0;
    (void)mmdm::param_integer(params, "set_frame", "frame", &frame);
    AppSession &session = the_session(marker);
    return the_answer(session, "set_frame", SessionLibraryDoor::set_frame(session, frame), surface);
}

std::string refusal_select_bone(const SessionMarker *session, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(session, "select_bone"); !early.empty()) {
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
OperatorResult run_select_bone(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_select_bone(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    int index = 0;
    (void)mmdm::param_integer(params, "select_bone", "index", &index);
    AppSession &session = the_session(marker);
    return the_answer(session, "select_bone",
                      SessionLibraryDoor::select_bone_on(session, index, the_model_this_call_names(params)), surface);
}

float pick_pixel_of(const Params &params, const char *name) {
    double value = 0.0;
    (void)mmdm::param_number(params, "pick", name, &value);
    return static_cast<float>(value);
}

std::string refusal_pick(const SessionMarker *session, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(session, "pick"); !early.empty()) {
        return early;
    }
    double x = 0.0;
    if (const std::string bad = mmdm::param_number(params, "pick", "x", &x); !bad.empty())
        return bad;
    double y = 0.0;
    return mmdm::param_number(params, "pick", "y", &y);
}
OperatorResult run_pick(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_pick(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    return the_answer(session, "pick",
                      SessionLibraryDoor::pick(session, pick_pixel_of(params, "x"), pick_pixel_of(params, "y")),
                      surface);
}

std::string refusal_select_model(const SessionMarker *session, const Params &, const std::string &) {
    return before_touching_the_session(session, "select_model");
}
OperatorResult run_select_model(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_select_model(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    return the_answer(session, "select_model", SessionLibraryDoor::select_model(session), surface);
}

std::string refusal_edit_pose(const SessionMarker *session, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(session, "edit_pose"); !early.empty()) {
        return early;
    }
    const std::string phase = mmdm::param_text(params, "phase");
    if (!phase.empty() && phase != "commit" && phase != "preview") {
        return "edit_pose: refusing: --phase must be one of commit / preview (got '" + phase + "'); nothing was done";
    }
    double value = 0.0;
    return mmdm::param_number(params, "edit_pose", "value", &value);
}
OperatorResult run_edit_pose(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_edit_pose(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    double value = 0.0;
    (void)mmdm::param_number(params, "edit_pose", "value", &value);
    AppSession &session = the_session(marker);
    if (mmdm::param_text(params, "phase") == "preview") {
        return the_answer(session, "edit_pose",
                          SessionLibraryDoor::preview_pose(session, mmdm::param_text(params, "component"), value),
                          surface);
    }
    return the_answer(session, "edit_pose",
                      SessionLibraryDoor::edit_pose(session, mmdm::param_text(params, "component"), value), surface);
}

std::string refusal_edit_morph(const SessionMarker *session, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(session, "edit_morph"); !early.empty()) {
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
OperatorResult run_edit_morph(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_edit_morph(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    double weight = 0.0;
    (void)mmdm::param_number(params, "edit_morph", "weight", &weight);
    AppSession &session = the_session(marker);
    const MorphPhase phase = mmdm::param_text(params, "phase") == "commit" ? MorphPhase::Commit : MorphPhase::Preview;
    return the_answer(session, "edit_morph",
                      SessionLibraryDoor::morph_weight(session, mmdm::param_text(params, "morph"), weight, phase,
                                                       the_model_this_call_names(params)),
                      surface);
}

std::string refusal_keypose(const SessionMarker *session, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(session, "keypose"); !early.empty()) {
        return early;
    }
    int frame = 0;
    return mmdm::param_integer(params, "keypose", "frame", &frame);
}
OperatorResult run_keypose(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_keypose(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    int frame = 0;
    (void)mmdm::param_integer(params, "keypose", "frame", &frame);
    AppSession &session = the_session(marker);
    const std::string bone = mmdm::param_text(params, "bone");
    return the_answer(session, "keypose",
                      SessionLibraryDoor::keypose(session, bone == "None" ? std::string() : bone, frame), surface);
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

std::string refusal_set_key_curve(const SessionMarker *session, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(session, "set_key_curve"); !early.empty())
        return early;
    CurveWriteRequest request;
    return parse_curve_write(params, &request);
}
OperatorResult run_set_key_curve(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_set_key_curve(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    CurveWriteRequest request;
    (void)parse_curve_write(params, &request);
    AppSession &session = the_session(marker);
    return the_answer(session, "set_key_curve",
                      SessionLibraryDoor::set_key_curve(session, request.bone, request.frame, request.channel,
                                                        request.curve, the_model_this_call_names(params)),
                      surface);
}

std::string refusal_undo(const SessionMarker *session, const Params &, const std::string &) {
    return before_touching_the_session(session, "undo");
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

std::string refusal_set_controller_value(const SessionMarker *session, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(session, "set_controller_value"); !early.empty())
        return early;
    ControllerWriteRequest request;
    return parse_controller_write(params, &request);
}
OperatorResult run_set_controller_value(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_set_controller_value(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    ControllerWriteRequest request;
    (void)parse_controller_write(params, &request);
    AppSession &session = the_session(marker);
    return the_answer(session, "set_controller_value",
                      SessionLibraryDoor::set_controller_value(
                          session, request.name, request.frame, request.has_position, request.position,
                          request.has_rotation, request.rotation, the_model_this_call_names(params)),
                      surface);
}

OperatorResult run_undo(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_undo(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    return the_answer(session, "undo", SessionLibraryDoor::undo(session), surface);
}

std::string refusal_redo(const SessionMarker *session, const Params &, const std::string &) {
    return before_touching_the_session(session, "redo");
}
OperatorResult run_redo(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_redo(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    return the_answer(session, "redo", SessionLibraryDoor::redo(session), surface);
}

std::string refusal_set_preview(const SessionMarker *session, const Params &, const std::string &) {
    return before_touching_the_session(session, "set_preview");
}
OperatorResult run_set_preview(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_set_preview(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    return the_answer(session, "set_preview",
                      SessionLibraryDoor::set_preview(session, mmdm::param_text(params, "name")), surface);
}

//   这一跑用哪个渲染器（设值，不是取反）：落不落得下去由会话那一侧问渲染器表，这一行只转名字。
std::string refusal_set_render_device(const SessionMarker *session, const Params &, const std::string &) {
    return before_touching_the_session(session, "set_render_device");
}
OperatorResult run_set_render_device(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_set_render_device(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    return the_answer(session, "set_render_device",
                      SessionLibraryDoor::set_render_device(session, mmdm::param_text(params, "device")), surface);
}

std::string refusal_reset_physics(const SessionMarker *session, const Params &, const std::string &) {
    return before_touching_the_session(session, "reset_physics");
}
OperatorResult run_reset_physics(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_reset_physics(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    return the_answer(session, "reset_physics", SessionLibraryDoor::reset_physics(session), surface);
}

std::string refusal_toggle_physics(const SessionMarker *session, const Params &, const std::string &) {
    return before_touching_the_session(session, "toggle_physics");
}
OperatorResult run_toggle_physics(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_toggle_physics(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    return the_answer(session, "toggle_physics", SessionLibraryDoor::toggle_physics(session), surface);
}

std::string refusal_cancel_export(const SessionMarker *session, const Params &, const std::string &) {
    return before_touching_the_session(session, "cancel_export");
}
OperatorResult run_cancel_export(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_cancel_export(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    return the_answer(session, "cancel_export", SessionLibraryDoor::cancel_export(session), surface);
}

std::string refusal_discard_candidate_pose(const SessionMarker *session, const Params &, const std::string &) {
    return before_touching_the_session(session, "discard_candidate_pose");
}
OperatorResult run_discard_candidate_pose(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_discard_candidate_pose(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    return the_answer(session, "discard_candidate_pose", SessionLibraryDoor::discard_candidate_pose(session), surface);
}

bool param_is_given(const Params &params, const char *name) { return params.find(name) != params.end(); }

std::string refusal_move_camera(const SessionMarker *session, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(session, "move_camera"); !early.empty()) {
        return early;
    }
    EditorCameraGesture gesture = EditorCameraGesture::Orbit;
    if (!editor_camera_gesture_from(mmdm::param_text(params, "gesture"), &gesture)) {
        return std::string("move_camera: refusing: --gesture '") + mmdm::param_text(params, "gesture") +
               "' is not one of " + editor_camera_gesture_names_text(" / ") + "; nothing was done";
    }
    const std::string which = editor_camera_gesture_name(gesture);
    const EditorCameraGestureNumbers wanted = editor_camera_gesture_numbers(gesture);
    const bool has_dx = param_is_given(params, "dx");
    const bool has_dy = param_is_given(params, "dy");
    const bool has_steps = param_is_given(params, "steps");
    if (!wanted.dx && has_dx) {
        return "move_camera: refusing: --dx belongs to orbit and to pan, and this is " + which + "; nothing was done";
    }
    if (!wanted.dy && has_dy) {
        return "move_camera: refusing: --dy belongs to orbit and to pan, and this is " + which + "; nothing was done";
    }
    if (!wanted.steps && has_steps) {
        return "move_camera: refusing: --steps belongs to zoom, and this is " + which + "; nothing was done";
    }
    if (wanted.dx && !has_dx) {
        return "move_camera: refusing: --gesture " + which +
               " needs --dx and --dy (the pixel delta that"
               " was dragged); nothing was done";
    }
    if (wanted.dy && !has_dy) {
        return "move_camera: refusing: --gesture " + which +
               " needs --dx and --dy (the pixel delta that"
               " was dragged); nothing was done";
    }
    if (wanted.steps && !has_steps) {
        return "move_camera: refusing: --gesture zoom needs --steps (the wheel notch count); nothing was"
               " done";
    }
    double number = 0.0;
    if (const std::string bad = mmdm::param_number(params, "move_camera", "dx", &number); !bad.empty()) {
        return bad;
    }
    if (const std::string bad = mmdm::param_number(params, "move_camera", "dy", &number); !bad.empty()) {
        return bad;
    }
    int steps = 0;
    if (const std::string bad = mmdm::param_integer(params, "move_camera", "steps", &steps); !bad.empty()) {
        return bad;
    }
    if (wanted.steps && steps == 0) {
        return "move_camera: refusing: --steps 0 scrolls nowhere (a zero notch count is not a dolly);"
               " nothing was done";
    }
    return {};
}

OperatorResult run_move_camera(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_move_camera(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    EditorCameraGesture gesture = EditorCameraGesture::Orbit;
    (void)editor_camera_gesture_from(mmdm::param_text(params, "gesture"), &gesture);
    double dx = 0.0;
    double dy = 0.0;
    int steps = 0;
    (void)mmdm::param_number(params, "move_camera", "dx", &dx);
    (void)mmdm::param_number(params, "move_camera", "dy", &dy);
    (void)mmdm::param_integer(params, "move_camera", "steps", &steps);
    return the_answer(
        session, "move_camera",
        SessionLibraryDoor::move_camera(session, gesture, static_cast<float>(dx), static_cast<float>(dy), steps),
        surface);
}

std::string refusal_toggle_panel(const SessionMarker *session, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(session, "toggle_panel"); !early.empty()) {
        return early;
    }
    AppPanel panel;
    if (!app_panel_from_name(mmdm::param_text(params, "panel"), &panel)) {
        return std::string("toggle_panel: refusing: --panel '") + mmdm::param_text(params, "panel") +
               "' is not one of " + app_panel_names_text(" / ") + "; nothing was done";
    }
    return {};
}

OperatorResult run_toggle_panel(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_toggle_panel(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    AppPanel panel = AppPanel::Viewport;
    (void)app_panel_from_name(mmdm::param_text(params, "panel"), &panel);
    return the_answer(session, "toggle_panel", SessionLibraryDoor::toggle_panel(session, panel), surface);
}

std::string refusal_build_ik_graph(const SessionMarker *session, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(session, "build_ik_graph"); !early.empty()) {
        return early;
    }
    mmdm::Switch value;
    const std::string text = mmdm::param_text(params, "force");
    if (!text.empty() && !mmdm::parse_switch(text, &value)) {
        return "build_ik_graph: refusing: --force takes " + mmdm::switch_expectation() + "; nothing was done";
    }
    return {};
}

OperatorResult run_build_ik_graph(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_build_ik_graph(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    mmdm::Switch value = mmdm::Switch::Off;
    const std::string text = mmdm::param_text(params, "force");
    if (!text.empty())
        (void)mmdm::parse_switch(text, &value);
    return the_answer(
        session, "build_ik_graph",
        SessionLibraryDoor::build_ik_graph(session, value == mmdm::Switch::On, the_model_this_call_names(params)),
        surface);
}

std::string refusal_build_controllers(const SessionMarker *session, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(session, "build_controllers"); !early.empty()) {
        return early;
    }
    mmdm::Switch value;
    const std::string text = mmdm::param_text(params, "force");
    if (!text.empty() && !mmdm::parse_switch(text, &value)) {
        return "build_controllers: refusing: --force takes " + mmdm::switch_expectation() + "; nothing was done";
    }
    return {};
}

OperatorResult run_build_controllers(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_build_controllers(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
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

std::string refusal_collapse_controllers(const SessionMarker *session, const Params &, const std::string &) {
    return before_touching_the_session(session, "collapse_controllers");
}

OperatorResult run_collapse_controllers(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_collapse_controllers(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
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

std::string refusal_render_display(const SessionMarker *session, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(session, "render_display"); !early.empty()) {
        return early;
    }
    mmdm::Switch value;
    if (!a_named_switch(params, "gizmo", &value) && !a_named_switch(params, "grid", &value) &&
        !a_named_switch(params, "axes", &value) && !a_named_switch(params, "bones", &value)) {
        return "render_display: refusing: it has to name at least one of --gizmo / --grid / --axes /"
               " --bones (a call that changes nothing is refused rather than counted as a press);"
               " nothing was done";
    }
    return {};
}

OperatorResult run_render_display(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_render_display(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    cpu_render::DisplayOptions wanted = session.display_options();
    bool bones = session.bones();
    mmdm::Switch value = mmdm::Switch::On;
    if (a_named_switch(params, "gizmo", &value))
        wanted.gizmo = value == mmdm::Switch::On;
    if (a_named_switch(params, "grid", &value))
        wanted.grid = value == mmdm::Switch::On;
    if (a_named_switch(params, "axes", &value))
        wanted.axes = value == mmdm::Switch::On;
    if (a_named_switch(params, "bones", &value))
        bones = value == mmdm::Switch::On;
    return the_answer(session, "render_display", SessionLibraryDoor::render_display(session, wanted, bones), surface);
}

//   一行一行的寻址：这一格收的是一串身份（row_model 给出的那一串），它说的是"哪一行"，不是"第可见几行"。
std::string refusal_select_row(const SessionMarker *session, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(session, "select_row"); !early.empty()) {
        return early;
    }
    gui::RowIdentity identity;
    const std::string text = mmdm::param_text(params, "row");
    if (!gui::parse_row_identity(text, &identity)) {
        return std::string("select_row: refusing: --row '") + text + "' is not a row identity (" +
               gui::row_identity_syntax_text() + "); nothing was done";
    }
    SelectMode mode = SelectMode::Replace;
    const std::string mode_text = mmdm::param_text(params, "mode");
    if (!mode_text.empty() && !parse_select_mode(mode_text, &mode)) {
        return std::string("select_row: refusing: --mode must be one of ") + select_mode_list() + " (got '" +
               mode_text + "'); nothing was done";
    }
    return {};
}

OperatorResult run_select_row(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_select_row(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    SelectMode mode = SelectMode::Replace;
    const std::string mode_text = mmdm::param_text(params, "mode");
    if (!mode_text.empty())
        (void)parse_select_mode(mode_text, &mode);
    AppSession &session = the_session(marker);
    return the_answer(session, "select_row",
                      SessionLibraryDoor::select_row(session, mmdm::param_text(params, "row"), mode), surface);
}

std::string refusal_delete_model(const SessionMarker *session, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(session, "delete_model"); !early.empty())
        return early;
    return {};
}

OperatorResult run_delete_model(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_delete_model(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    return the_answer(session, "delete_model",
                      SessionLibraryDoor::delete_model(session, the_model_this_call_names(params)), surface);
}

//   一个键的寻址：行身份 + 帧。它选的是"那一行在那一帧的那一个键"，不是"第几个键"。
std::string refusal_select_key(const SessionMarker *session, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(session, "select_key"); !early.empty()) {
        return early;
    }
    gui::RowIdentity identity;
    const std::string text = mmdm::param_text(params, "row");
    if (!gui::parse_row_identity(text, &identity)) {
        return std::string("select_key: refusing: --row '") + text + "' is not a row identity (" +
               gui::row_identity_syntax_text() + "); nothing was done";
    }
    int frame = 0;
    return mmdm::param_integer(params, "select_key", "frame", &frame);
}

OperatorResult run_select_key(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_select_key(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    int frame = 0;
    (void)mmdm::param_integer(params, "select_key", "frame", &frame);
    AppSession &session = the_session(marker);
    return the_answer(session, "select_key",
                      SessionLibraryDoor::select_key(session, mmdm::param_text(params, "row"), frame), surface);
}

std::string refusal_delete_key(const SessionMarker *session, const Params &, const std::string &) {
    return before_touching_the_session(session, "delete_key");
}

OperatorResult run_delete_key(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_delete_key(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    AppSession &session = the_session(marker);
    return the_answer(session, "delete_key", SessionLibraryDoor::delete_key(session), surface);
}

std::string refusal_step_frame(const SessionMarker *session, const Params &params, const std::string &) {
    if (const std::string early = before_touching_the_session(session, "step_frame"); !early.empty()) {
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

OperatorResult run_step_frame(SessionMarker &marker, const Params &params, const std::string &surface) {
    const std::string early = refusal_step_frame(&marker, params, surface);
    if (!early.empty())
        return the_refusal(early);
    int frames = 0;
    (void)mmdm::param_integer(params, "step_frame", "frames", &frames);
    AppSession &session = the_session(marker);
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
const SessionDeclImpl kKeyposeRow{run_keypose, refusal_keypose};
const SessionDeclImpl kSetControllerValueRow{run_set_controller_value, refusal_set_controller_value};
const SessionDeclImpl kSetKeyCurveRow{run_set_key_curve, refusal_set_key_curve};
const SessionDeclImpl kUndoRow{run_undo, refusal_undo};
const SessionDeclImpl kRedoRow{run_redo, refusal_redo};
const SessionDeclImpl kSetPreviewRow{run_set_preview, refusal_set_preview};
const SessionDeclImpl kSetRenderDeviceRow{run_set_render_device, refusal_set_render_device};
const SessionDeclImpl kResetPhysicsRow{run_reset_physics, refusal_reset_physics};
const SessionDeclImpl kTogglePhysicsRow{run_toggle_physics, refusal_toggle_physics};
const SessionDeclImpl kMoveCameraRow{run_move_camera, refusal_move_camera};
const SessionDeclImpl kTogglePanelRow{run_toggle_panel, refusal_toggle_panel};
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
