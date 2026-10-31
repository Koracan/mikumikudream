#include "control/control_port_declaration.h"

#include "control/control_port_interface.h"
#include "io/json_writer.h"
#include "operators/registry.h"
#include "session/phase_ledger.h"

#include <string>
#include <vector>

namespace mmdm {
namespace {

std::string op_names_joined(const char *separator) {
    std::string out;
    for (const ControlPortOpDecl &op : control_port_ops()) {
        if (!out.empty())
            out += separator;
        out += op.op;
    }
    return out;
}

}

//  这一格是那条读数算子的第二个入口：两处答的必须是同一次读数，所以这里只问算子，不自己拼一份。
std::string read_the_phases(HostView *view, const ControlPortHostReadings &readings) {
    (void)view;
    (void)readings;
    OperatorResult answer;
    if (call_operator(kPhasesOperatorName, Params(), answer, Way::Execute) != CallStatus::Ran || answer.refused ||
        !answer.ok)
        return std::string();
    return answer.data_json;
}

const ControlPortOpBlock kPhasesOnDemand = {&control_port_phases_block(), &read_the_phases};

const std::vector<ControlPortOpDecl> &control_port_shared_ops() {
    static const std::vector<ControlPortOpDecl> kOps = {
        {"status",
         "answer with what this port is (protocol, limits, port number, pid, address, the requests "
         "this host serves) without running anything",
         "", true,
         "its own summary already says it runs nothing: the answer is the port's own account "
         "(protocol, limits, port number, pid, address, the requests this host serves, the wire "
         "thread's counters), so it is assembled on the wire thread and is still there to be read "
         "while the host's thread is stuck",
         nullptr},
        {"run_operator",
         "run one registry operator in this host's session, through the one operator call the "
         "command line uses",
         "operator,params,context", false, "", nullptr},
        {"run_script",
         "run Python code in this host's session, through the one executor the console and the "
         "command line's script entry share",
         "script,script_path,namespace,context", false, "", nullptr},
        {"phases",
         "answer with how long each phase of this session's work has taken so far (a call count and a "
         "total in milliseconds per phase: the edit data digest, the whole-motion encode, the viewport "
         "assembly, the evaluation replay, the state and log line, the row model, the live range, the "
         "resident beat of the real-time preview, the hand-over of that beat to the window and the "
         "upload-and-draw that follows it) "
         "without running anything",
         "", false, "", &kPhasesOnDemand},
        {"kill",
         "kill the request that is running and clear the queue that is waiting for the host's "
         "thread",
         "", true,
         "it has to answer while the host's thread is stuck: queued behind the very thing it is "
         "supposed to kill, it would be the same as not doing it at all",
         nullptr},
        {"quit",
         "ask this host to go down: if this host owns its own life it answers, clears the queue that is "
         "waiting (each one refused by name), interrupts what is running, and then it exits; if its life "
         "belongs to the window in front of it, it refuses by name instead (the port cannot end that host)",
         "", true,
         "it is the one request that ends the thing answering it, so it must not be queued behind "
         "whatever the host's thread is doing: a host whose port is still there but whose thread is "
         "stuck would otherwise be a host nobody can stop (and the requests waiting behind that stuck "
         "one would have nobody left to answer them). Its answer carries no session readings (nothing "
         "on that thread takes part in it). A host whose life belongs to the window it shows answers "
         "the same request with a refusal by name — the port cannot end that one, and an answer that "
         "said it would go down would be a lie",
         nullptr},
    };
    return kOps;
}

namespace {

std::vector<ControlPortOpDecl> composed_ops() {
    std::vector<ControlPortOpDecl> ops = control_port_shared_ops();
    const ControlPortInterfaceHalf *half = control_port_interface_half();
    if (half != nullptr && half->ops != nullptr) {
        for (const ControlPortInterfaceOpDecl &row : *half->ops) {
            ops.push_back(ControlPortOpDecl{row.op, row.summary, row.takes, false, "", row.block});
        }
    }
    return ops;
}

}

const std::vector<ControlPortOpDecl> &control_port_ops() {
    static const std::vector<ControlPortOpDecl> kOps = composed_ops();
    return kOps;
}

const char *control_port_life_refusal() {
    const ControlPortInterfaceHalf *half = control_port_interface_half();
    if (half == nullptr || half->life == nullptr || half->life->the_host_owns_it)
        return nullptr;
    return half->life->refusal;
}

const std::vector<ControlPortControlRequest> &control_port_control_requests() {
    static const std::vector<ControlPortControlRequest> kRequests = [] {
        std::vector<ControlPortControlRequest> requests;
        for (const ControlPortOpDecl &op : control_port_ops()) {
            if (!op.control)
                continue;
            requests.push_back(ControlPortControlRequest{op.op, op.takes, op.summary, op.why});
        }
        return requests;
    }();
    return kRequests;
}

const std::vector<ControlPortField> &control_port_request_fields() {
    static const std::string kOpMeaning = "which request this is: " + op_names_joined(" / ");
    static const std::vector<ControlPortField> kFields = {
        {"op", true, kOpMeaning.c_str()},
        {"operator", false, "run_operator: the operator name, the registry's (not an entry's)"},
        {"params", false,
         "run_operator: its parameters, named without the -- prefix; "
         "an undeclared one is refused by the operator's own parameter table"},
        {"context", false,
         "execute (default, needs no interactive context) or invoke "
         "(the session, selection and timeline cursor in this window)"},
        {"script", false, "run_script: the code to run, inline (exactly one of script / script_path)"},
        {"script_path", false, "run_script: a Python file to run instead of an inline code string"},
        {"namespace", false,
         "run_script: fresh (default; a new namespace per request) or "
         "reuse (keep this port's namespace between requests)"},
    };
    return kFields;
}

const std::vector<ControlPortField> &control_port_response_fields() {
    static const std::vector<ControlPortField> kFields = {
        {"protocol", false, "the wire protocol this response comes from"},
        {"op", false, "the request op this response answers"},
        {"context", false, "the execution context this run used"},
        {"ok", false, "it ran and judged yes"},
        {"refused", false, "it was refused: nothing was done"},
        {"exit_code", false, "the one exit-code mapping (0 judged yes / 1 judged no / 2 refused)"},
        {"status", false, "the status bits, reserved for deferred completion (see status fields)"},
        {"duration_ms", false,
         "how long this run took: on the host's thread, or on the wire "
         "thread when a control-class request answered it"},
        {"text", false, "what this run printed: the operator's log lines, or the script's output"},
        {"traceback", false, "the Python traceback, when the script itself raised"},
        {"log", false,
         "the lines this run added, one array element each: an operator's own log lines,"
         " or the **session account** lines a script's run appended (the account is what the"
         " session records about itself: one line per action that really acted on it)"},
        {"outputs", false, "the products this run wrote: role / path / bytes / sha256"},
        {"state", false,
         "the session state read after the run (the session's own readings: a front end with a window displays these)"},
        {"ops", false,
         "the requests this host serves, by name, in the order this port declares them:"
         " the same table the dispatch uses, so a name in it is a name this host answers."
         " Only the status answer carries this cell"},
        {"refusal", false, "the one refusal line, verbatim; empty when the run was not refused"},
        {"queue", false,
         "the wire thread's own counters, so 'was the port still moving while the "
         "host's thread was busy' is a reading and not a sentence"},
        {"limits", false, "the three limits in force right now"},
        {"port", false,
         "the port number (also on the startup line of stdout and in the port file; a "
         "host with a window shows it on the status bar as well)"},
        {"pid", false,
         "the process id of the process that holds this port (the host: the window when "
         "the window is the host, the background process otherwise; the same number the "
         "port file and the startup line already report)"},
        {"address", false, "the address this port is bound to"},
        {"authentication", false, "always none: this port has no authentication at all"},
    };
    return kFields;
}

const std::vector<ControlPortField> &control_port_widget_fields() {
    static const std::vector<ControlPortField> kFields = {
        {"handovers", true,
         "how many times a request that named the appearance handed these widgets the "
         "session's current appearance"},
        {"geometry_handovers", true,
         "how many times the batch was handed over again because the viewport "
         "widget's own pixel pair had moved (the same session state assembled "
         "for another width/height ratio; these are not naming requests)"},
        {"viewport", true,
         "the scene the viewport widget itself holds right now: frame / identity "
         "(the batch's IDENTITY) / batch_sha256 (that batch's content digest, computed "
         "here because this request named it) / instances / camera_matrix_sha256 / "
         "pixel_width and pixel_height (the widget's own pixel pair right now) / "
         "batch_width and batch_height (the pair that batch was assembled for: the two "
         "pairs are equal exactly when the batch matches its own pixels)"},
        {"time_view", true,
         "the time view's own readings: has_session / frame (the cursor the current-frame "
         "line stands on) / start_frame / end_frame / rows (how many rows the row filter "
         "leaves) / zoom (pixels per whole frame) / scroll (the leftmost frame column) / "
         "filter_all / line_x (the pixel the cursor line is drawn at), plus the beat "
         "clock's own three numbers: interval_ms (the nominal beat period in "
         "milliseconds, not how long one beat waited), beat_count (how many beats that "
         "clock has walked since it was armed) and schedule_lag_ms (how far behind its "
         "own schedule it is right now, never more than one period)"},
        //   这一块还带上活控件那四族：它们是加法（上面那四格一格没变，协议也不换号），而且只有
        //   一处实现——它们就是 widgets 那条算子的答案，端口那一面不另算一份。
        {"properties", true,
         "the properties panel's own readings: has_bone / bone / bone_name / frame (the "
         "frame that panel shows) / fields (how many component fields it holds) / "
         "pose_line and values (each component with the number in its own box)"},
        {"help", true,
         "the help panel's own text: bytes / lines / sha256 (of the text in that widget) / "
         "panel_visible / display (which arm of the display decision the last payload took)"},
        {"console", true,
         "the console panel's own readings: visible / executions (how many times that "
         "panel ran code) / text_sha256 (of the text it shows)"},
        {"pixels", true,
         "the pixel evidence: widget_width and widget_height (the viewport widget's own "
         "pair) against assembly_width / assembly_height (the pair the batch was assembled "
         "for) and picking_width / picking_height (the pair the picking matrix was built "
         "for), plus matched (all three pairs are the same one)"},
    };
    return kFields;
}

const std::vector<ControlPortField> &control_port_phase_fields() {
    static const std::vector<ControlPortField> kFields = {
        {"edit_digest", true,
         "every edit-data digest of the whole scene (the source bytes, the vertices "
         "and the motion keys it walks are all inside it), computed only when a "
         "request names the digest and only once per version of the edit data: a "
         "version this session has already answered charges this cell nothing"},
        {"motion_encode", true,
         "the write-back seam's whole-motion encode into VMD bytes together with "
         "the sha256 of those bytes (both halves are one charge, computed only "
         "when a request names the product, and only once per version of the edit "
         "data that model carries: a version this session has already handed over "
         "charges this cell nothing)"},
        {"viewport_assembly", true,
         "the full-vertex assembly and the IDENTITY of the batch it produces, "
         "including the replay it triggers when the session is not standing on "
         "that frame yet (no content digest is computed here)"},
        {"evaluation_replay", true,
         "the evaluator replay that runs continuously to a frame, together "
         "with the digest of the frame that replay lands on. That digest "
         "exists only when this request really replays: a request that finds "
         "the world already standing on the frame computes no digest at all"},
        {"state_and_log", true,
         "the session state snapshot and the accounting line a command composes"
         " (the session's own account when the action really acted, the front-end"
         " record otherwise). One snapshot is made per version of what the state is"
         " made from, so a command that finds it already made for the version it is"
         " in charges this cell nothing: a reading costs no snapshot at all"},
        {"row_model", true,
         "one assembled row model: the rows of one model - its display-frame groups, its bones, its morph"
         " categories and morphs, its camera row, its ik rows and its controllers - with the frames each of them"
         " has a key on. The structure view, the time view and the row_model operator ask for the same one, and it"
         " is remembered per session, per model and per that model's own edit version: an ask that finds the one"
         " this version already assembled charges this cell nothing, and an edit that names another model does"
         " not throw this model's rows away"},
        {"outline_and_live_range", true, "the live-range recompute"},
        {"real_time_world_advance", true,
         "one beat of the resident advancement of the real-time preview: "
         "the world takes one more frame's worth of physics on the frame it "
         "already stands on, and this frame's result is recomputed. It is "
         "NOT a replay (the cursor does not move and the world is not "
         "rebuilt), so it has its own name. This beat computes NO content "
         "digest: the identity it advances is a few numbers"},
        {"viewport_beat_hand_over", true,
         "the hand-over half of one beat of the resident real-time preview: the "
         "assembled batch is handed to the window's viewport widget. This cell "
         "is that hand-over and nothing else - it does not carry the upload of "
         "the batch into the device nor the drawing of it (that half has its own "
         "cell), so one beat charges this cell once"},
        {"viewport_beat_upload_and_draw", true,
         "the upload-and-draw half of one beat of the resident real-time "
         "preview: the batch is uploaded into the device (when the bytes really "
         "changed) and drawn, in the event loop turn that follows the hand-over. "
         "This cell is the upload and the drawing and nothing else - it does not "
         "carry the hand-over itself (that half has its own cell). Nothing is "
         "charged when the viewport draws nothing at all (no device, no "
         "resources), and the drawing is measured where it really happens - not "
         "as an empty call that only asks for a repaint"},
    };
    return kFields;
}

const std::vector<ControlPortField> &control_port_window_fields() {
    static const std::vector<ControlPortField> kFields = {
        {"width", true, "the window's width right now"},
        {"height", true, "the window's height right now"},
        {"event_polls", true,
         "how many turns of the host thread's own pick-up loop have run: it keeps "
         "ticking while the port is idle, so a stuck thread is visible here"},
        {"served", true, "how many requests that thread has assembled an answer for"},
        {"dropped", true,
         "how many connections were dropped without executing (too many clients, a "
         "request over the limit, a client that never finished sending, or an answer "
         "that could not be written)"},
        {"modal", true, "whether a modal dialog is up right now, read off the live widget tree"},
        {"statusbar", true, "what the status bar holds right now (the live widget reading)"},
        {"statusbar_port", true,
         "what the status bar holds right now about this port: one of the three "
         "places the port number is reported"},
    };
    return kFields;
}

const ControlPortBlockDecl kWidgetsBlock = {"widgets", "widget_fields", &control_port_widget_fields()};
const ControlPortBlockDecl kPhasesBlock = {"phases", "phase_fields", &control_port_phase_fields()};
const ControlPortBlockDecl kWindowBlock = {"window", "window_fields", &control_port_window_fields()};

const ControlPortBlockDecl &control_port_widgets_block() { return kWidgetsBlock; }
const ControlPortBlockDecl &control_port_phases_block() { return kPhasesBlock; }
const ControlPortBlockDecl &control_port_window_block() { return kWindowBlock; }

const std::vector<ControlPortBlockDecl> &control_port_blocks() {
    static const std::vector<ControlPortBlockDecl> kBlocks = {kWidgetsBlock, kPhasesBlock, kWindowBlock};
    return kBlocks;
}

const std::vector<ControlPortField> &control_port_status_fields() {
    static const std::vector<ControlPortField> kFields = {
        {"state", true,
         "finished or running: an answer only goes out once its request has run, so "
         "finished"},
        {"complete", true, "the result in this response is the whole result"},
        {"deferred", true,
         "reserved: true when the work continues after this response "
         "(deferred completion is not implemented in this version)"},
    };
    return kFields;
}

const std::vector<ControlPortField> &control_port_limit_fields() {
    static const std::vector<ControlPortField> kFields = {
        {"max_request_bytes", true, "a request larger than this is refused by name"},
        {"client_timeout_ms", true, "how long a connected client has to deliver its whole request"},
        {"send_timeout_ms", true, "how long a response has to go out before the connection is dropped"},
    };
    return kFields;
}

const std::vector<ControlPortField> &control_port_control_absent_fields() {
    static const std::vector<ControlPortField> kFields = {
        {"state", false,
         "the session state read now: a control-class answer never reads the "
         "session, so it carries none of it (absent, not a stale copy)"},
        {"window", false,
         "the live window readings: nothing on the host's thread took part in this "
         "answer, and these readings are an on-demand block of a request of their own "
         "(absent, not a stale copy)"},
        {"log", false, "the session account lines a run appended: nothing ran, so there are none"},
        {"outputs", false, "the products a run wrote: nothing ran, so there are none"},
        {"traceback", false,
         "the traceback of a script this very request raised: a control-class "
         "request runs no script"},
    };
    return kFields;
}

const std::vector<ControlPortField> &control_port_control_block_fields() {
    static const std::vector<ControlPortField> kFields = {
        {"killed", false,
         "the request this kill killed: op / connection / peer / running_ms; null "
         "when nothing was running (null is none, never the previous answer's value)"},
        {"cleared", false,
         "how many queued requests this kill answered itself with a named refusal "
         "(nothing was done for them)"},
        {"abandoned", false,
         "how many requests nobody is waiting for right now: their caller closed "
         "its half of the connection, so no one will read the answer (they are "
         "running or still queued). A separate number from a response that could "
         "not be written and one nobody collected"},
        {"running", false,
         "the request the host's thread is running right now: op / connection / "
         "peer / running_ms; null when none is running (the same reading kill "
         "names its victim from, not a second mechanism)"},
    };
    return kFields;
}

// 协议号是这条线读法的故事：格子意思变了必须换号，旧号的意思不许被悄悄改写。

const char *control_port_protocol() { return "mmdm.control/7"; }
const char *control_port_preference_file_name() { return "control-port"; }
const char *control_port_published_file_name() { return "control-port.json"; }
const char *control_port_loopback_address() { return "127.0.0.1"; }

constexpr std::size_t kMaxRequestBytes = 1024 * 1024;
constexpr int kClientTimeoutMs = 1000;
constexpr int kSendTimeoutMs = 10000;
constexpr int kPollIntervalMs = 50;
constexpr std::size_t kMaxClients = 32;

std::size_t control_port_max_request_bytes() { return kMaxRequestBytes; }
int control_port_client_timeout_ms() { return kClientTimeoutMs; }
int control_port_send_timeout_ms() { return kSendTimeoutMs; }
int control_port_poll_interval_ms() { return kPollIntervalMs; }
std::size_t control_port_max_clients() { return kMaxClients; }

namespace {

std::string limits_json() {
    std::string out = "{";
    out += "\"max_request_bytes\":" + json::integer(static_cast<long long>(kMaxRequestBytes));
    out += ",\"client_timeout_ms\":" + json::integer(kClientTimeoutMs);
    out += ",\"send_timeout_ms\":" + json::integer(kSendTimeoutMs);
    out += "}";
    return out;
}

}

std::string control_port_limits_json() { return limits_json(); }

std::string control_port_limits_text() {
    return "max_request_bytes=" + std::to_string(kMaxRequestBytes) +
           " client_timeout_ms=" + std::to_string(kClientTimeoutMs) +
           " send_timeout_ms=" + std::to_string(kSendTimeoutMs);
}

}
