#include "control/control_port_declaration.h"

#include "io/json_writer.h"   // 那三条限额的 JSON 形态（端口文件与 status 响应读的就是它）

#include <string>
#include <vector>

namespace mmdm {
namespace {

//   op 名按声明顺序用 separator 拼回一串：请求字段里 op 那一格的说明用它，所以那份名单不手抄
//   第二份（加一条 op 只改逐 op 表）。
std::string op_names_joined(const char* separator)
{
    std::string out;
    for (const ControlPortOpDecl& op : control_port_ops()) {
        if (!out.empty()) out += separator;
        out += op.op;
    }
    return out;
}

}  // namespace

// ============================ 逐 op 表 ============================
//
//   这个端口收哪几条请求、每条收哪几个字段、哪几条是**控制类**：五格都住在这一处。列在这里的
//   顺序就是出口报出来的顺序，也是文档那几节的顺序（status / run_operator / run_script /
//   widgets / phases / kill / quit）—— 与派发那一处的判断顺序一致。
//
//   takes 一格里写的是**请求字段**的名字（逗号分隔；空 = 一个都不收），与
//   ControlPortControlRequest::takes 是同一份文字：控制类那一张表就是从这张表里过滤出来的。
//   why 只有控制类的行有话说：非控制类留空串（它们本来就要排队等窗口线程）。

const std::vector<ControlPortOpDecl>& control_port_ops()
{
    static const std::vector<ControlPortOpDecl> kOps = {
        {"status",
         "answer with what this port is (protocol, limits, port number, pid, address) without "
         "running anything",
         "", true,
         "its own summary already says it runs nothing: the answer is the port's own account "
         "(protocol, limits, port number, pid, address, the wire thread's counters), so it is "
         "assembled on the wire thread and is still there to be read while the window's thread is "
         "stuck"},
        {"run_operator",
         "run one registry operator in this window's session, through the one operator call the "
         "command line uses",
         "operator,params,context", false, ""},
        {"run_script",
         "run Python code in this window's session, through the one executor the console and the "
         "command line's script entry share",
         "script,script_path,namespace,context", false, ""},
        {"widgets",
         "answer with the window's live widget readings (the viewport's own scene and the timeline "
         "panel's own frame / live range / slider) without running anything",
         "", false, ""},
        {"phases",
         "answer with how long each phase of this session's work has taken so far (a call count and a "
         "total in milliseconds per phase: the edit data digest, the whole-motion encode, the viewport "
         "assembly, the evaluation replay, the state and log line, the outliner and the live range, "
         "the resident beat of the real-time preview and the half of that beat that hands it over and "
         "draws it) without running anything",
         "", false, ""},
        {"kill",
         "kill the request that is running and clear the queue that is waiting for the window",
         "", true,
         "it has to answer while the window's thread is stuck: queued behind the very thing it is "
         "supposed to kill, it would be the same as not doing it at all"},
        //   宿主的生死住端口 —— 这是"让它退"那一条。一条**控制类**请求（答案不带会话读数）：没有
        //   窗口的那台宿主与窗口那一台答的是同一个结局（进程按 rc=0 收摊）。谁发起它、父进程怎么
        //   有界等它，住在命令行那一侧（cli/session_host.cpp 的 --session start / stop）。
        {"quit",
         "ask this host to go down: it answers, and then it exits",
         "", true,
         "it is the one request that ends the thing answering it, so it must not be queued behind "
         "whatever the host's thread is doing: a host whose port is still there but whose thread is "
         "stuck would otherwise be a host nobody can stop. Its answer carries no session readings "
         "(nothing on that thread takes part in it)"},
    };
    return kOps;
}

//   控制类那一张表：逐 op 表里 control == true 的那几行原样搬过来（连字符串指针都是同一份）——
//   「哪几条在控制类里、它们收什么、为什么」只有一个答案。
const std::vector<ControlPortControlRequest>& control_port_control_requests()
{
    static const std::vector<ControlPortControlRequest> kRequests = [] {
        std::vector<ControlPortControlRequest> requests;
        for (const ControlPortOpDecl& op : control_port_ops()) {
            if (!op.control) continue;
            requests.push_back(ControlPortControlRequest{op.op, op.takes, op.summary, op.why});
        }
        return requests;
    }();
    return kRequests;
}

// ============================ 请求 / 响应的字段 ============================

const std::vector<ControlPortField>& control_port_request_fields()
{
    //   请求字段就是**协议的全部词汇**：出现表外的字段一律点名拒绝（不静默忽略）。
    //   op 那一格的说明里那份名单是从逐 op 表**生成**的（kOpMeaning 必须先初始化，所以它声明在
    //   这张表之前：块内的静态对象按声明顺序初始化）。
    static const std::string kOpMeaning = "which request this is: " + op_names_joined(" / ");
    static const std::vector<ControlPortField> kFields = {
        {"op", true, kOpMeaning.c_str()},
        {"operator", false, "run_operator: the operator name, the registry's (not an entry's)"},
        {"params", false, "run_operator: its parameters, named without the -- prefix; "
                         "an undeclared one is refused by the operator's own parameter table"},
        {"context", false, "execute (default, needs no interactive context) or invoke "
                           "(the session, selection and timeline cursor in this window)"},
        {"script", false, "run_script: the code to run, inline (exactly one of script / script_path)"},
        {"script_path", false, "run_script: a Python file to run instead of an inline code string"},
        {"namespace", false, "run_script: fresh (default; a new namespace per request) or "
                             "reuse (keep this port's namespace between requests)"},
    };
    return kFields;
}

const std::vector<ControlPortField>& control_port_response_fields()
{
    static const std::vector<ControlPortField> kFields = {
        {"protocol", false, "the wire protocol this response comes from"},
        {"op", false, "the request op this response answers"},
        {"context", false, "the execution context this run used"},
        {"ok", false, "it ran and judged yes"},
        {"refused", false, "it was refused: nothing was done"},
        {"exit_code", false, "the one exit-code mapping (0 judged yes / 1 judged no / 2 refused)"},
        {"status", false, "the status bits, reserved for deferred completion (see status fields)"},
        {"duration_ms", false, "how long this run took: on the window's thread, or on the wire "
                               "thread when a control-class request answered it"},
        {"text", false, "what this run printed: the operator's log lines, or the script's output"},
        {"traceback", false, "the Python traceback, when the script itself raised"},
        {"log", false, "the lines this run added, one array element each: an operator's own log lines,"
                       " or the **session account** lines a script's run appended (the account is what the"
                       " session records about itself: one line per action that really acted on it)"},
        {"outputs", false, "the products this run wrote: role / path / bytes / sha256"},
        {"state", false, "the session state read after the run (the same readings the window shows)"},
        {"window", false, "live window readings: geometry, poll counter, whether a modal is up"},
        {"refusal", false, "the one refusal line, verbatim; empty when the run was not refused"},
        {"queue", false, "the wire thread's own counters, so 'was the port still moving while the "
                         "window was busy' is a reading and not a sentence"},
        {"limits", false, "the three limits in force right now"},
        {"port", false, "the port number (also on the status bar, on stdout and in the port file)"},
        {"pid", false, "the process id of the window that owns this port (the same number the port "
                       "file and the startup line already report)"},
        {"address", false, "the address this port is bound to"},
        {"authentication", false, "always none: this port has no authentication at all"},
    };
    return kFields;
}

//   那条**按需**的只读 op（widgets）多出来的那一块：这个窗口**此刻**显示的是不是会话此刻
//   那份 —— 视口自己那份场景（帧号 / 身份 / 实例数 / 相机矩阵）与时间轴面板自己那一份
//   （帧号 / 活范围 / 滑块），外加"那一处收尾被跑过几次"。
//
//   它是**按需**的：只有问它的那条请求的答案里有这一块，别的答案里一格都不带（它们是读数，
//   不是信封的一格 —— 塞进每一条答案就是把"读一次"变成"每一条都在读"）。
const std::vector<ControlPortField>& control_port_widget_fields()
{
    static const std::vector<ControlPortField> kFields = {
        {"handovers", true, "how many times these widgets were handed the session's current appearance"},
        {"viewport", true, "the scene the viewport widget itself holds right now: frame / identity "
                           "(the batch's IDENTITY) / batch_sha256 (that batch's content digest, computed "
                           "here because this request named it) / instances / camera_matrix_sha256"},
        {"timeline", true, "the timeline panel's own readings: has_session / frame / start_frame / "
                           "end_frame / slider_value, plus the beat clock's own three numbers: interval_ms "
                           "(the nominal beat period in milliseconds, not how long one beat waited), "
                           "beat_count (how many beats that clock has walked since it was armed) and "
                           "schedule_lag_ms (how far behind its own schedule it is right now, never more "
                           "than one period)"},
    };
    return kFields;
}

//   另一条**按需**的只读 op（phases）多出来的那一块：会话开着的这段时间里，八个相位各被跑过
//   几次、一共花了多少毫秒。
//
//   形状与 widgets 那一块同族：它是**按需**的 —— 只有问它的那条请求的答案里有这一块，别的答案里
//   一格都不带。它进不了常规答案还有第二个理由：它是一份**累计**读数，塞进每条答案就是把"读一次"
//   变成"每一条都在读"，而读的人要的是两次读之间的差。
//
//   八个名字是稳定名（判据按名字取值，不按位置），两条读数都要：计数回答"同一份东西算了几遍"，
//   毫秒回答"时间去哪了"。
const std::vector<ControlPortField>& control_port_phase_fields()
{
    static const std::vector<ControlPortField> kFields = {
        //   这两格里都是**点名才算**的内容摘要：没点名时它们一次都不增长，不是顺手付的尾巴。
        {"edit_digest", true, "every edit-data digest of the whole scene (the source bytes, the vertices "
                              "and the motion keys it walks are all inside it), computed only when a "
                              "request names the digest"},
        {"motion_encode", true, "the write-back seam's whole-motion encode into VMD bytes together with "
                                "the sha256 of those bytes (both halves are one charge, computed only "
                                "when a request names the product)"},
        //   这一格里**没有内容摘要**：装配只拼身份（几格数），一个字节都不喂给 sha256。
        {"viewport_assembly", true, "the full-vertex assembly and the IDENTITY of the batch it produces, "
                                    "including the replay it triggers when the session is not standing on "
                                    "that frame yet (no content digest is computed here)"},
        //   重放那一格：摘要只属于**真的重放了**的那一条请求 —— 世界本来就站在那一帧上时那几格是
        //   缺席（不是上一帧的旧值）。
        {"evaluation_replay", true, "the evaluator replay that runs continuously to a frame, together "
                                    "with the digest of the frame that replay lands on. That digest "
                                    "exists only when this request really replays: a request that finds "
                                    "the world already standing on the frame computes no digest at all"},
        //   这一相是**每条命令的固定开销**：一次状态快照 + 组装那一行账。分家之后那一行落进
        //   会话账（真的动了会话的动作）或前端记录（其余），相名字与它的两笔账不变。
        {"state_and_log", true, "the session state snapshot and the accounting line a command composes"
                                " (the session's own account when the action really acted, the front-end"
                                " record otherwise)"},
        {"outline_and_live_range", true, "the outliner tree rebuild and the live-range recompute"},
        {"real_time_world_advance", true, "one beat of the resident advancement of the real-time preview: "
                                          "the world takes one more frame's worth of physics on the frame it "
                                          "already stands on, and this frame's result is recomputed. It is "
                                          "NOT a replay (the cursor does not move and the world is not "
                                          "rebuilt), so it has its own name. This beat computes NO content "
                                          "digest: the identity it advances is a few numbers"},
        //   常驻那一拍的后半段：交给窗口（视口控件收下这一批）与画出去（它触发的下一次 render）。两段各
        //   记一次调用（一拍两次），毫秒是两段之和；画出去那一段按它真的发生的位置记账。
        {"viewport_beat_present", true, "the present half of one beat of the resident real-time preview: the "
                                        "assembled batch is handed to the window's viewport widget, and that "
                                        "widget draws the batch in the event loop turn that follows. Both "
                                        "halves are charged here (two timed sections per beat, one total in "
                                        "milliseconds), and the drawing is measured where it really happens"
                                        " - not as an empty call that only asks for a repaint"},
    };
    return kFields;
}

const std::vector<ControlPortField>& control_port_status_fields()
{
    static const std::vector<ControlPortField> kFields = {
        {"state", true, "finished or running: an answer only goes out once its request has run, so "
                         "finished"},
        {"complete", true, "the result in this response is the whole result"},
        {"deferred", true, "reserved: true when the work continues after this response "
                           "(deferred completion is not implemented in this version)"},
    };
    return kFields;
}

const std::vector<ControlPortField>& control_port_limit_fields()
{
    static const std::vector<ControlPortField> kFields = {
        {"max_request_bytes", true, "a request larger than this is refused by name"},
        {"client_timeout_ms", true, "how long a connected client has to deliver its whole request"},
        {"send_timeout_ms", true, "how long a response has to go out before the connection is dropped"},
    };
    return kFields;
}

//   控制类回答**不带**的那几格：会话读数（只能在窗口线程上现取）与「窗口线程真的跑过东西」才有
//   的那几格。它们在这条路上是"没有"—— 不在响应里（不是 null，更不是上一次的旧值）。
const std::vector<ControlPortField>& control_port_control_absent_fields()
{
    static const std::vector<ControlPortField> kFields = {
        {"state", false, "the session state read now: a control-class answer never reads the "
                         "session, so it carries none of it (absent, not a stale copy)"},
        {"window", false, "the live window readings: same - nothing on the window's thread took part "
                          "in this answer"},
        {"log", false, "the session account lines a run appended: nothing ran, so there are none"},
        {"outputs", false, "the products a run wrote: nothing ran, so there are none"},
        {"traceback", false, "the traceback of a script this very request raised: a control-class "
                             "request runs no script"},
    };
    return kFields;
}

//   控制类回答**多出来**的那一块（control）：端口自己做了什么。它是**自证**的字据（端口自己的账，
//   不是会话读数）—— 判据按它判「杀掉了哪一条、谁的、跑了多久、清掉了几条」，不判措辞。
const std::vector<ControlPortField>& control_port_control_block_fields()
{
    static const std::vector<ControlPortField> kFields = {
        {"killed", false, "the request this kill killed: op / connection / peer / running_ms; null "
                          "when nothing was running (null is none, never the previous answer's value)"},
        {"cleared", false, "how many queued requests this kill answered itself with a named refusal "
                           "(nothing was done for them)"},
        {"abandoned", false, "how many requests nobody is waiting for right now: their caller closed "
                             "its half of the connection, so no one will read the answer (they are "
                             "running or still queued). A separate number from a response that could "
                             "not be written and one nobody collected"},
        {"running", false, "the request the window's thread is running right now: op / connection / "
                           "peer / running_ms; null when none is running (the same reading kill "
                           "names its victim from, not a second mechanism)"},
    };
    return kFields;
}

// ============================ 协议号与那几个常量 ============================

//   协议版本：这个号是这条线**读法**的名字。一个格子的意思变了就必须换号：旧号的意思不许被悄悄
//   改写，同一个名字因此永远只有一种读法，读旧号的人与读新号的人各读到自己那一份。
//   /3 那份读法：响应里 ok 那一格 = 「这条请求自己判定的答案是『是』」—— 它跑完了（退出码 0）而且
//   没被拒，两封信封对同一个结局报的都是这一个答案（这一条不变）。
//   /4 动的那一处：**status 是控制类请求** —— 它的答案由端口线程装配，因此一格会话读数都不带
//   （state / window / log / outputs / traceback），多出来的是那一块 control（此刻在跑的是哪一条
//   与 kill 杀掉了什么同形）。同一个 op 名在 /3 下读到的是一封带会话读数的普通答案，在 /4 下读到的是
//   控制类那一封 —— 这是这条线的语义动了一次，所以换号。
//   /5 动的那一处：run / run_script 的答案里 logs 那一格的意思变了 —— 它是**会话账的新行**，不再是
//   命令日志的新行（会话记下自己发生过什么，前端那一本账是另一份记录）；同一格里那些文本因此换了来源，
//   旧号下它读到的另一种东西不许被悄悄改写，所以换号。
//
//   新加的那条控制类请求（quit）**不动这个号**：加一条请求名对读旧号的客户端是**加法的**（它不用
//   它就看不见），而真正会改答案形状的那几件（会话读数少一格、多按需块、多"本宿主服务哪些请求"）
//   都还没落地 —— 那几件与这份号的说明、随包文档与 SKILL 的渲染源一起**一次**说清（升号只升一次）。
const char* control_port_protocol() { return "mmdm.control/5"; }
const char* control_port_preference_file_name() { return "control-port"; }
const char* control_port_published_file_name() { return "control-port.json"; }
const char* control_port_loopback_address() { return "127.0.0.1"; }

// ============================ 那三条限额与两个常量 ============================
//
//   取值照抄官方那条本机桥接（Blender MCP 的 addon.py：中心定时器每 0.05 s 抽一次命令队列、
//   每个客户端 socket 一个有限读超时 —— 那两个数在今天的官方源码里就是 0.05 与 1.0）。
//   请求大小上限与发送超时官方没有给值（它把整条 JSON 攒进 buffer，不设上限），这两条是**这里**
//   定的契约：报在 stdout 那一行、端口文件与每个响应里，判据因此能判「在用的是这一组数」。
constexpr std::size_t kMaxRequestBytes = 1024 * 1024;   // 1 MiB
constexpr int kClientTimeoutMs = 1000;                 // 客户端连上之后多久必须把请求发完
constexpr int kSendTimeoutMs = 10000;                    // 响应从排队到写完的上限
constexpr int kPollIntervalMs = 50;                     // 中心轮询的间隔（官方那个 0.05 s）
constexpr std::size_t kMaxClients = 32;                 // 同时挂着的连接数上限

std::size_t control_port_max_request_bytes() { return kMaxRequestBytes; }
int control_port_client_timeout_ms() { return kClientTimeoutMs; }
int control_port_send_timeout_ms() { return kSendTimeoutMs; }
int control_port_poll_interval_ms() { return kPollIntervalMs; }
std::size_t control_port_max_clients() { return kMaxClients; }

namespace {

std::string limits_json()
{
    std::string out = "{";
    out += "\"max_request_bytes\":" + json::integer(static_cast<long long>(kMaxRequestBytes));
    out += ",\"client_timeout_ms\":" + json::integer(kClientTimeoutMs);
    out += ",\"send_timeout_ms\":" + json::integer(kSendTimeoutMs);
    out += "}";
    return out;
}

}  // namespace

std::string control_port_limits_json() { return limits_json(); }

std::string control_port_limits_text()
{
    return "max_request_bytes=" + std::to_string(kMaxRequestBytes) +
           " client_timeout_ms=" + std::to_string(kClientTimeoutMs) +
           " send_timeout_ms=" + std::to_string(kSendTimeoutMs);
}

}  // namespace mmdm
