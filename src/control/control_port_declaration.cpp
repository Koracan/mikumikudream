#include "control/control_port_declaration.h"

#include "control/control_port_interface.h"   // 界面层那一半（哪几条请求、每条带哪一块）
#include "io/json_writer.h"   // 那三条限额的 JSON 形态（端口文件与 status 响应读的就是它）
#include "session/phase_ledger.h"   // 分相累计那一块的读数（会话那一侧的累计账，不链 Qt）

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

// ============================ 逐 op 表（两半） ============================
//
//   算子层那一半：线 / 队列 / 信封 / 会话读数 / 控制块，加上下面这几条 —— 每一个宿主都服务它们。
//   每行六格（前五格报在机读出口里，块那一格见下面分相累计那一条）。列在这里的顺序就是机读出口
//   报出来的顺序（界面层那一半那几条接在它们后面），也是那份生成的文档里各节的顺序。
//
//   takes 一格里写的是**请求字段**的名字（逗号分隔；空 = 一个都不收），与
//   ControlPortControlRequest::takes 是同一份文字：控制类那一张表就是从这张表里过滤出来的。
//   why 只有控制类的行有话说：非控制类留空串（它们本来就要排队等宿主那条线程）。
//
//   界面层那一半（哪几条请求、每条带哪一块、谁去读它）**不住在这里**：它住在
//   control_port_interface.h 那一份声明里，由每一个前端在编译期各组合一次 —— 没有界面层的那个
//   宿主上它是空的，于是那几条请求在下面那张组合表里连一行都没有。

//   分相累计那一块的读者：它读的是**会话那一侧的累计账**（session/phase_ledger.cpp 的
//   phase_totals_json），一个视图都不碰 —— 所以这一条读数不需要界面层，没有窗口的宿主上也答得出。
//   那八个相位里由窗口线程推进的那半格（"交给窗口并画出去"那一相）在那种宿主上读到的就是 0：那个
//   相位从来没跑过 —— 那是**诚实**的读数，不是"在但拒绝"，也不是把那一格从块里去掉。
std::string read_the_phases(HostView* view, const ControlPortHostReadings& readings)
{
    (void)view;
    (void)readings;
    return gui::phase_totals_json();
}

const ControlPortOpBlock kPhasesOnDemand = {&control_port_phases_block(), &read_the_phases};

const std::vector<ControlPortOpDecl>& control_port_shared_ops()
{
    static const std::vector<ControlPortOpDecl> kOps = {
        {"status",
         "answer with what this port is (protocol, limits, port number, pid, address, the requests "
         "this host serves) without running anything",
         "", true,
         "its own summary already says it runs nothing: the answer is the port's own account "
         "(protocol, limits, port number, pid, address, the requests this host serves, the wire "
         "thread's counters), so it is assembled on the wire thread and is still there to be read "
         "while the host's thread is stuck", nullptr},
        {"run_operator",
         "run one registry operator in this host's session, through the one operator call the "
         "command line uses",
         "operator,params,context", false, "", nullptr},
        {"run_script",
         "run Python code in this host's session, through the one executor the console and the "
         "command line's script entry share",
         "script,script_path,namespace,context", false, "", nullptr},
        //   分相累计：这一条**答一块读数**（它自己那一块），所以它是共享那一半里唯一的按需 op。
        //   它不跑任何东西（也不推控件）—— 那块读数由宿主那条线程在答案出口处现读，而读它的是
        //   上面那个不碰视图的读者。它与界面层那两条按需请求同族，只是**不需要界面层**：会话自己
        //   那份工作的账，没有窗口的宿主也读得到。
        {"phases",
         "answer with how long each phase of this session's work has taken so far (a call count and a "
         "total in milliseconds per phase: the edit data digest, the whole-motion encode, the viewport "
         "assembly, the evaluation replay, the state and log line, the outliner and the live range, the "
         "resident beat of the real-time preview and the half of that beat that reaches the window) "
         "without running anything",
         "", false, "", &kPhasesOnDemand},
        {"kill",
         "kill the request that is running and clear the queue that is waiting for the host's "
         "thread",
         "", true,
         "it has to answer while the host's thread is stuck: queued behind the very thing it is "
        "supposed to kill, it would be the same as not doing it at all", nullptr},
        //   宿主的生死住端口 —— 这是"让它退"那一条。一条**控制类**请求（答案不带会话读数）：它绕
        //   开队列，做的是"走之前那一步收尾"（清队列时每条排队的请求各回一句具名拒绝、中断正在跑的
        //   那一条），答案出去之后宿主收摊。谁发起它、父进程怎么有界等它，住在命令行那一侧
        //   （cli/session_host.cpp 的 --session start / stop）。
        //
        //   这一行说的是**两台宿主**上的实况（这张表是共享那一半，两台读的是同一行）：生死归自己
        //   的那一台照上面那句走；生死归眼前那个窗口的那一台**具名拒绝**（见 control_port_life_refusal()
        //   —— 那一句话由知道那个窗口存在的那一层给）。所以这一行**不说**"它一定退"，而是说清楚
        //   两种结局各自是什么。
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
         "said it would go down would be a lie", nullptr},
    };
    return kOps;
}

namespace {

//   两半接起来的那一张：算子层那一半原样，后面接上界面层那一半（它每行四格，这里补上「不是
//   控制类」—— 那一层答的每一条都要宿主那条线程现读一份活读数；"带哪一块"那一格两半都照搬）。
//   没有界面层就没有后面那几行：那几条请求既不在这一张表里，也不在别的表里。
std::vector<ControlPortOpDecl> composed_ops()
{
    std::vector<ControlPortOpDecl> ops = control_port_shared_ops();
    const ControlPortInterfaceHalf* half = control_port_interface_half();
    if (half != nullptr && half->ops != nullptr) {
        for (const ControlPortInterfaceOpDecl& row : *half->ops) {
            ops.push_back(ControlPortOpDecl{row.op, row.summary, row.takes, false, "", row.block});
        }
    }
    return ops;
}

}  // namespace

//   **本宿主服务哪些请求**：两半的组合。只算一次（同一个前端里两半都不变），于是这个顺序与内容
//   在两条线程上稳定，而「报出来的那一格」与「派发用的那一张」不可能漂成两份 —— 端口状态、点名
//   拒绝里那份名单、机读出口读的都是这一处。
const std::vector<ControlPortOpDecl>& control_port_ops()
{
    static const std::vector<ControlPortOpDecl> kOps = composed_ops();
    return kOps;
}

//   这一台宿主的生死归谁：读的是**同一个组合**（control_port_interface_half()）—— 界面层那一半
//   声明"窗口那一台"时交出那一句话，没有界面层的那一台交的是"没有这一层"，于是这里答"归它自己"。
//   它排在 composed_ops 之后、用的也是同一处来源，所以"这台宿主收哪几条"与"这台宿主能不能自己停"
//   不会各说各的。
const char* control_port_life_refusal()
{
    const ControlPortInterfaceHalf* half = control_port_interface_half();
    if (half == nullptr || half->life == nullptr || half->life->the_host_owns_it) return nullptr;
    return half->life->refusal;
}

//   控制类那一张表：逐 op 表里 control == true 的那几行原样搬过来（连字符串指针都是同一份）——
//   「哪几条在控制类里、它们收什么、为什么」只有一个答案。界面层那一半那几条都不是控制类，
//   所以这一张表在两台宿主上逐行相同。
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
        {"duration_ms", false, "how long this run took: on the host's thread, or on the wire "
                               "thread when a control-class request answered it"},
        {"text", false, "what this run printed: the operator's log lines, or the script's output"},
        {"traceback", false, "the Python traceback, when the script itself raised"},
        {"log", false, "the lines this run added, one array element each: an operator's own log lines,"
                       " or the **session account** lines a script's run appended (the account is what the"
                       " session records about itself: one line per action that really acted on it)"},
        {"outputs", false, "the products this run wrote: role / path / bytes / sha256"},
        {"state", false, "the session state read after the run (the session's own readings: a front end with a window displays these)"},
        //   这一格只有**端口状态**那条请求带：它是端口自己的账（这台宿主服务哪些请求），不是会话
        //   读数，也不是按需的一块 —— 派发用的就是那一张表（同一处来源）。
        {"ops", false, "the requests this host serves, by name, in the order this port declares them:"
                       " the same table the dispatch uses, so a name in it is a name this host answers."
                       " Only the status answer carries this cell"},
        {"refusal", false, "the one refusal line, verbatim; empty when the run was not refused"},
        {"queue", false, "the wire thread's own counters, so 'was the port still moving while the "
                         "host's thread was busy' is a reading and not a sentence"},
        {"limits", false, "the three limits in force right now"},
        {"port", false, "the port number (also on the startup line of stdout and in the port file; a "
                       "host with a window shows it on the status bar as well)"},
        {"pid", false, "the process id of the process that holds this port (the host: the window when "
                       "the window is the host, the background process otherwise; the same number the "
                       "port file and the startup line already report)"},
        {"address", false, "the address this port is bound to"},
        {"authentication", false, "always none: this port has no authentication at all"},
    };
    return kFields;
}

//   活控件读数那一块的形状：这个窗口**此刻**显示的是不是会话此刻那份 —— 视口自己那份场景
//   （帧号 / 身份 / 实例数 / 相机矩阵）与时间轴面板自己那一份（帧号 / 活范围 / 滑块），外加
//   "那一处收尾被跑过几次"。
//
//   它是**一块形状**（信封的词汇，两条宿主上同一份），而"哪一条请求带它、谁去读它"住在界面层
//   那一半（control_port_interface.h）。它按**需**：只有点名要它的那条请求的答案里有这一块，
//   别的答案里一格都不带（它是读数，不是信封的一格 —— 塞进每一条答案就是把"读一次"变成"每一条
//   都在读"）。
const std::vector<ControlPortField>& control_port_widget_fields()
{
    static const std::vector<ControlPortField> kFields = {
        {"handovers", true, "how many times a request that named the appearance handed these widgets the "
                            "session's current appearance"},
        {"geometry_handovers", true, "how many times the batch was handed over again because the viewport "
                                     "widget's own pixel pair had moved (the same session state assembled "
                                     "for another width/height ratio; these are not naming requests)"},
        {"viewport", true, "the scene the viewport widget itself holds right now: frame / identity "
                           "(the batch's IDENTITY) / batch_sha256 (that batch's content digest, computed "
                           "here because this request named it) / instances / camera_matrix_sha256 / "
                           "pixel_width and pixel_height (the widget's own pixel pair right now) / "
                           "batch_width and batch_height (the pair that batch was assembled for: the two "
                           "pairs are equal exactly when the batch matches its own pixels)"},
        {"timeline", true, "the timeline panel's own readings: has_session / frame / start_frame / "
                           "end_frame / slider_value, plus the beat clock's own three numbers: interval_ms "
                           "(the nominal beat period in milliseconds, not how long one beat waited), "
                           "beat_count (how many beats that clock has walked since it was armed) and "
                           "schedule_lag_ms (how far behind its own schedule it is right now, never more "
                           "than one period)"},
    };
    return kFields;
}

//   分相累计那一块的形状：会话开着的这段时间里，八个相位各被跑过几次、一共花了多少毫秒。
//
//   形状与 widgets 那一块同族（同一份共享的词汇）：它是**按需**的 —— 只有点名要它的那条请求的
//   答案里有这一块，别的答案里一格都不带。它进不了常规答案还有第二个理由：它是一份**累计**读数，
//   塞进每条答案就是把"读一次"变成"每一条都在读"，而读的人要的是两次读之间的差。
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


//   窗口读数那一块的形状：宽的高的（活窗口此刻的几何）、宿主那条线程自己的取件计数（它走了几轮、
//   组装过几条答案、因为超限或超时丢掉过几条），此刻有没有模态挡着，以及状态栏那两格此刻真的
//   印着什么（活控件读数，不是缓存的一份）。
//
//   它与上面两块同族：**一块形状**（共享的词汇）+ 一条**按需**的请求。它不再出现在每一封普通
//   答案里 —— 那样每答一条都要去读一次活控件，而读它是**点名**才付的钱。
const std::vector<ControlPortField>& control_port_window_fields()
{
    static const std::vector<ControlPortField> kFields = {
        {"width", true, "the window's width right now"},
        {"height", true, "the window's height right now"},
        {"event_polls", true, "how many turns of the host thread's own pick-up loop have run: it keeps "
                               "ticking while the port is idle, so a stuck thread is visible here"},
        {"served", true, "how many requests that thread has assembled an answer for"},
        {"dropped", true, "how many connections were dropped without executing (too many clients, a "
                           "request over the limit, a client that never finished sending, or an answer "
                           "that could not be written)"},
        {"modal", true, "whether a modal dialog is up right now, read off the live widget tree"},
        {"statusbar", true, "what the status bar holds right now (the live widget reading)"},
        {"statusbar_port", true, "what the status bar holds right now about this port: one of the three "
                                  "places the port number is reported"},
    };
    return kFields;
}

// ---- 信封的块词汇（上面那三张形状表各一条）----
//
//   名字只写在这一处：界面层那一半那几条请求引用的是下面这三条里的哪一条（所以"一条请求答哪一块"
//   与"那一块叫什么、什么形状"不会两处各说一遍）。
const ControlPortBlockDecl kWidgetsBlock = {"widgets", "widget_fields",
                                          &control_port_widget_fields()};
const ControlPortBlockDecl kPhasesBlock = {"phases", "phase_fields", &control_port_phase_fields()};
const ControlPortBlockDecl kWindowBlock = {"window", "window_fields", &control_port_window_fields()};

const ControlPortBlockDecl& control_port_widgets_block() { return kWidgetsBlock; }
const ControlPortBlockDecl& control_port_phases_block() { return kPhasesBlock; }
const ControlPortBlockDecl& control_port_window_block() { return kWindowBlock; }

const std::vector<ControlPortBlockDecl>& control_port_blocks()
{
    static const std::vector<ControlPortBlockDecl> kBlocks = {kWidgetsBlock, kPhasesBlock, kWindowBlock};
    return kBlocks;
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

//   控制类回答**不带**的那几格：会话读数（只能在宿主那条线程上现取）与「宿主那条线程真的跑过
//   东西」才有的那几格。它们在这条路上是"没有"—— 不在响应里（不是 null，更不是上一次的旧值）。
//   窗口读数那一块在**每一封**答案里都没有（它是一块按需的读数，只有点名问它的那条请求才带），
//   所以一条控制类回答里若出现它，只可能是把上一次的旧值贴了进来。
const std::vector<ControlPortField>& control_port_control_absent_fields()
{
    static const std::vector<ControlPortField> kFields = {
        {"state", false, "the session state read now: a control-class answer never reads the "
                         "session, so it carries none of it (absent, not a stale copy)"},
        {"window", false, "the live window readings: nothing on the host's thread took part in this "
                          "answer, and these readings are an on-demand block of a request of their own "
                          "(absent, not a stale copy)"},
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
        {"running", false, "the request the host's thread is running right now: op / connection / "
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
//   /6 动的那几处（落地时一次说清，都写在上面那几张表里，一处来源）：**会话状态少一格**（从前那一格
//   说的是"这个宿主有没有窗口"，它属于宿主、不属于会话）；**普通答案不再带 window 那一块**，窗口读数
//   与活控件读数一样成了**按需**的一块（只有点名问它的那条请求才带，另起一条 op，与 widgets / phases
//   同族）；**端口状态多一格**说清这台宿主服务哪些请求；请求那一侧多了一条**控制类**（"让宿主退"），
//   而"哪几条请求在这台宿主上"从此由两半的组合说了算 —— **一台宿主服务哪些请求由它自己那一侧声明**
//   （算子层那一半 + 界面层那一半，编译期组合：没有界面层的宿主上那几条连表里的一行都没有）。
//   前两件改的正是同一批名字底下的读法：读 /5 的人会去 state 里找那一格、会以为普通答案是带着窗口读数
//   的；旧号的意思不许被悄悄改写，所以换号。（加一条请求名本身是加法的，读旧号的人不用它就看不见它 ——
//   换号的理由是上面那两处形状，不是这一条。）
const char* control_port_protocol() { return "mmdm.control/6"; }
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
