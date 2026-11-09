#include "session/operator_list.h"

#include <cstdlib>
#include <memory>
#include <string>

#include "core/switch.h"
#include "io/json_writer.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"
#include "session/app_session.h"

namespace mmdm {
namespace session {
namespace {

const char *const kOpenSessionOperatorName = "open_session";
const char *const kSetProfileOperatorName = "set_profile";

AppSession &the_session(InteractionContext &ticket) { return static_cast<AppSession &>(ticket.writable_session); }

OperatorParam a_param(const char *name, bool required, const char *help, ParamType type, const char *values = "") {
    return OperatorParam{name, required, help, values, type};
}

//  这一跑点名的那一份声明：几个格子一一落到请求的同名格上，没写的格子沿用请求自己的缺省。
TimelineRequest the_request_this_call_names(const Params &params) {
    TimelineRequest request;
    request.empty_project = true;
    if (param_named(params, "profile"))
        request.profile = param_text(params, "profile");
    if (param_named(params, "preview"))
        request.preview = param_text(params, "preview");
    if (param_named(params, "ik_graph"))
        request.ik_graph_path = param_text(params, "ik_graph");
    if (param_named(params, "time_base"))
        request.time_base = param_text(params, "time_base");
    if (param_named(params, "start"))
        request.start_frame = std::atoi(param_text(params, "start").c_str());
    if (param_named(params, "end")) {
        request.end_frame = std::atoi(param_text(params, "end").c_str());
        request.end_pinned = true;
    }
    if (param_named(params, "substeps"))
        request.substeps = std::atoi(param_text(params, "substeps").c_str());
    if (param_named(params, "camera_aspect"))
        request.camera_aspect = static_cast<float>(std::atof(param_text(params, "camera_aspect").c_str()));
    if (param_named(params, "frame_cache")) {
        Switch value = Switch::On;
        if (parse_switch(param_text(params, "frame_cache"), &value))
            request.frame_cache = value == Switch::On;
    }
    return request;
}

OperatorResult the_answer_of(const char *name, const AppOutcome &outcome, const std::string &surface) {
    OperatorResult result;
    result.ok = outcome.ok;
    if (!outcome.ok) {
        result.refused = true;
        result.refusal = outcome.message;
    }
    result.log.assign(1, log_line(outcome.ok ? LogLevel::Ok : LogLevel::Fail, outcome.message));
    result.data_json = std::string("{\"surface\":") + json::quote(surface) + ",\"operator\":\"" + name +
                       "\",\"ok\":" + (outcome.ok ? "true" : "false") + "}";
    result.record = std::make_shared<const AppOutcome>(outcome);
    return result;
}

OperatorResult run_open_session(const Params &params, InteractionContext &ticket) {
    AppSession &session = the_session(ticket);
    return the_answer_of(kOpenSessionOperatorName, session.open_request(the_request_this_call_names(params)),
                         ticket.surface);
}

OperatorResult run_set_profile(const Params &params, InteractionContext &ticket) {
    AppSession &session = the_session(ticket);
    session.set_profile(param_text(params, "profile"));
    OperatorResult result;
    result.ok = true;
    result.log.assign(1, log_line(LogLevel::Ok, std::string(kSetProfileOperatorName) +
                                                    ": this run's profile selection"
                                                    " is '" +
                                                    session.profile_choice() +
                                                    "' (physics returns to it when it is switched on; the timeline"
                                                    " keeps its own profile until a project is opened on it)"));
    return result;
}

}

Operator make_open_session_operator() {
    Operator op{kOpenSessionOperatorName, {AnswerShape::Text, OperatorVisibility::Internal, kWritesTheDocument}};
    op.summary =
        "open the session this run's own declaration names: an empty project shaped by the profile / preview /"
        " start / end / substeps / ik graph / camera aspect / frame cache / time base cells, with no model in it"
        " (a model is added by its own operator afterwards). This is the door the command line opens through;"
        " left-out cells keep the request's own defaults";
    op.params.push_back(a_param("profile", false,
                                "the physics profile this session opens on: a profile name, a .json path, or 'none'"
                                " (plain FK/IK)",
                                ParamType::Text));
    op.params.push_back(a_param("preview", false,
                                "the preview this session opens in, spelled the way the preview switch spells it"
                                " (the two starting points of the world)",
                                ParamType::Text));
    op.params.push_back(
        a_param("start", false, "the start frame of the timeline this session opens", ParamType::Integer));
    op.params.push_back(a_param("end", false,
                                "the end frame of the timeline this session opens (a pinned end: the timeline owns"
                                " it)",
                                ParamType::Integer));
    op.params.push_back(a_param("substeps", false, "how many physics substeps one frame runs", ParamType::Integer));
    op.params.push_back(
        a_param("ik_graph", false, "the IK constraint graph file this session opens with", ParamType::Text));
    op.params.push_back(a_param("camera_aspect", false,
                                "the width over height the scene camera of this session is laid out by",
                                ParamType::Number));
    op.params.push_back(a_param("frame_cache", false,
                                "whether this session keeps the frames it has already"
                                " evaluated",
                                ParamType::Switch, "on,off"));
    op.params.push_back(a_param("time_base", false,
                                "which time base this session steps its world on (the two names the time base"
                                " declares)",
                                ParamType::Text));
    op.set_the_implementation(
        [](const Params &params, InteractionContext &ticket) { return run_open_session(params, ticket); });
    return op;
}

Operator make_set_profile_operator() {
    Operator op{kSetProfileOperatorName, {AnswerShape::Text, OperatorVisibility::Internal, kWritesTheDocument}};
    op.summary =
        "remember the profile this run names, so that switching the physics preview back on returns to it. The"
        " timeline keeps its own profile until a project is opened on this session (open_session / open_project"
        " carry it there); this call moves no scene and writes no accounting line";
    op.params.push_back(a_param("profile", false,
                                "the profile this run names: a profile name, a .json path, or 'none' (plain FK/IK);"
                                " an empty name is the default profile",
                                ParamType::Text));
    op.set_the_implementation(
        [](const Params &params, InteractionContext &ticket) { return run_set_profile(params, ticket); });
    return op;
}

} // namespace session
}
