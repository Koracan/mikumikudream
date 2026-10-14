#include "control/control_port.h"

#include "cli/embedded_python.h"      // ScriptInterpreter / SessionAccess / set_session_access
#include "control/control_port_declaration.h"   // 协议号 / 绑定地址 / 三条限额 / 两半的逐 op 声明表
#include "session/app_session.h"      // 宿主持有的那一份活会话（借来的指针）
#include "session/session_borrow.h"   // 借哪一份场景由算子自己的声明决定（读的人只拿只读视图）
#include "session/session_state_json.h"   // state 那一块**唯一**那份共享渲染（没有视图的宿主读它）
#include "session/timeline.h"         // TimelineSession：改编辑数据那条路要它那个撤销栈
#include "session/undo.h"             // EditGesture：改编辑数据的算子在**一个事务**里跑
#include "io/json_writer.h"
#include "operators/registry.h"

#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <fstream>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <utility>
#include <vector>

#ifdef _WIN32
#include <winsock2.h>
#include <ws2tcpip.h>
#else
#error "the control port is implemented for Windows only (the GUI target is built with vcvars64)"
#endif


// 请求信封的读法（协议里那条"读 JSON"的一半 + 声明里那几张表的事实）与答案的组装
// （状态位 / 队列读数 / 按需块 / 控制类与算子两种信封）。

#include "control/control_port_internal.h"

namespace mmdm {

using namespace mmdm::control_port_detail;

namespace control_port_detail {

std::string trim(const std::string& text)
{
    std::size_t begin = 0;
    std::size_t end = text.size();
    while (begin < end && (text[begin] == ' ' || text[begin] == '\t' || text[begin] == '\r' ||
                           text[begin] == '\n')) {
        ++begin;
    }
    while (end > begin && (text[end - 1] == ' ' || text[end - 1] == '\t' || text[end - 1] == '\r' ||
                           text[end - 1] == '\n')) {
        --end;
    }
    return text.substr(begin, end - begin);
}

std::string declared_field_names(const std::vector<ControlPortField>& fields)
{
    std::string out;
    for (const ControlPortField& field : fields) {
        if (!out.empty()) out += ", ";
        out += field.name;
    }
    return out;
}

//   逐 op 表里那几条请求的名字，按声明顺序拼一串：点名拒绝说"它收哪几条"时读的就是它。
//   这份名单**从那张表生成**（加一条 op 只改那一处），所以核心里不再手抄第二份。
std::string declared_op_names_text()
{
    std::string out;
    for (const ControlPortOpDecl& op : control_port_ops()) {
        if (!out.empty()) out += " / ";
        out += op.op;
    }
    return out;
}

long long now_ms()
{
    using namespace std::chrono;
    return duration_cast<milliseconds>(steady_clock::now().time_since_epoch()).count();
}

//   响应里那个 pid 与端口文件、启动那一行报的是同一个数（同一个进程，同一个 GetCurrentProcessId()）。
long long process_id()
{
    return static_cast<long long>(GetCurrentProcessId());
}

//   这个算子自己声明它改不改编辑数据：问的是注册表那**唯一**一份声明（mmdm --api-json 报的就是
//   它），所以这里不另建名单 —— 事务开不开、要不要重算，跟着声明走。
bool declares_edit_writes(const std::string& name)
{
    const mmdm::Operator* declaration = mmdm::Registry::instance().find(name);
    return declaration != nullptr && declaration->writes_edit_data;
}

//   同一条规矩的另一半：这条算子的答案带不带**数据那一半**。问的是同一份注册表声明
//   （--api-json 报的也是它），所以这里不另建名单 —— 端口不该自己知道"哪些算子带数据"。
bool declares_data_answer(const std::string& name)
{
    const mmdm::Operator* declaration = mmdm::Registry::instance().find(name);
    return declaration != nullptr && declaration->answer_carries_data;
}

//   「谁的」= 对端地址：这个端口**没有鉴权**，所以一条请求的身份只能是它那条连接（序号 + 地址）。
//   kill 点名它杀掉的那一条时要说出这一格。
std::string peer_name(const sockaddr_in& peer)
{
    char host[64] = {0};
    if (::inet_ntop(AF_INET, &peer.sin_addr, host, sizeof(host)) == nullptr) {
        std::snprintf(host, sizeof(host), "(unreadable address)");
    }
    return std::string(host) + ":" + std::to_string(ntohs(peer.sin_port));
}

// ============================ 请求的 JSON ============================
//
//   这一族协议要**读** JSON，而仓里只有写的那一半（io/json_writer.h）：所以读的那一半住在这里，
//   只实现「一个 JSON 值」这一种形状。读不出来 / 不是对象 ⇒ **点名拒绝**（不猜、不静默）。



const JsonValue* member_of(const JsonValue& object, const std::string& name)
{
    for (const auto& pair : object.members) {
        if (pair.first == name) return &pair.second;
    }
    return nullptr;
}

//   「这段文本是**一份 JSON 对象**吗」：问的是端口**自己那个**解析器（读请求用的那一个）——
//   前端不为这件事再引一个解析器（两份解析器迟早会漂）。它只判形状，不解释内容。
bool is_one_json_object(const std::string& text)
{
    JsonValue value;
    std::string problem;
    JsonReader reader(text);
    return reader.parse(&value, &problem) && value.kind == JsonValue::Kind::Object;
}

std::string string_array_json(const std::vector<std::string>& lines)
{
    std::string out = "[";
    for (std::size_t i = 0; i < lines.size(); ++i) {
        if (i != 0) out += ",";
        out += json::quote(lines[i]);
    }
    out += "]";
    return out;
}

// ============================ 请求的点名与分类 ============================
//
//   端口线程在把一条请求交给窗口线程**之前**先把它认出来（它是哪条 op、在干什么），这样
//   kill 才说得出它杀掉了哪一条（"哪条请求、谁的、跑了多久"里的前两格）。

std::string first_line_of(const std::string& text, std::size_t limit)
{
    std::size_t begin = 0;
    for (;;) {
        const std::size_t end = text.find('\n', begin);
        const std::string line =
            trim(text.substr(begin, end == std::string::npos ? std::string::npos : end - begin));
        if (!line.empty()) {
            return line.size() > limit ? line.substr(0, limit) + "..." : line;
        }
        if (end == std::string::npos) return std::string();
        begin = end + 1;
    }
}

//   请求字段的声明检查：**两条路共用**（窗口线程那条与端口线程那条 —— 同一份表、同一句点名）。
//   空 = 每个字段都认得；非空 = 那一句具名拒绝。
std::string undeclared_field_refusal(const JsonValue& root)
{
    for (const auto& pair : root.members) {
        bool declared = false;
        for (const ControlPortField& field : control_port_request_fields()) {
            declared = declared || field.name == pair.first;
        }
        if (declared) continue;
        //   拼错的字段**点名拒绝**（本仓既有不变量：静默忽略一个不认识的名字，
        //   会让人以为它生效了）
        return "control_port: refusing: the request has no field named '" + pair.first +
               "' (it declares: " + declared_field_names(control_port_request_fields()) +
               "); an undeclared field would be silently ignored, so it is refused; nothing was done";
    }
    return std::string();
}


RequestName name_of(const std::string& text)
{
    RequestName name;
    JsonValue root;
    std::string problem;
    JsonReader reader(text);
    if (!reader.parse(&root, &problem) || root.kind != JsonValue::Kind::Object) return name;
    const JsonValue* op = member_of(root, "op");
    if (op == nullptr || op->kind != JsonValue::Kind::String) return name;
    name.op = op->text;
    if (name.op == "run_script") {
        const JsonValue* code = member_of(root, "script");
        const JsonValue* path = member_of(root, "script_path");
        if (code != nullptr && code->kind == JsonValue::Kind::String) {
            name.summary = "run_script: " + first_line_of(code->text, 60);
        } else if (path != nullptr && path->kind == JsonValue::Kind::String) {
            name.summary = "run_script: " + path->text;
        } else {
            name.summary = "run_script";
        }
    } else if (name.op == "run_operator") {
        const JsonValue* which = member_of(root, "operator");
        name.summary = which != nullptr && which->kind == JsonValue::Kind::String
                           ? "run_operator: " + which->text
                           : std::string("run_operator");
    } else {
        name.summary = name.op;
    }
    return name;
}

//   这一条是不是**控制类**请求（答案不依赖窗口线程）：是 ⇒ 报出它在声明表里的那个名字。
bool is_control_request(const RequestName& name, std::string* op)
{
    if (name.op.empty()) return false;
    for (const ControlPortControlRequest& request : control_port_control_requests()) {
        if (name.op == request.op) {
            *op = name.op;
            return true;
        }
    }
    return false;
}

//   这一条控制类请求收哪些字段（声明表写的那一串，逗号分隔；空 = 一个都不收）。
bool control_request_takes(const std::string& op, const std::string& field)
{
    for (const ControlPortControlRequest& request : control_port_control_requests()) {
        if (op != request.op) continue;
        const std::string list = request.takes;
        std::size_t begin = 0;
        for (;;) {
            const std::size_t comma = list.find(',', begin);
            const std::string token =
                trim(list.substr(begin, comma == std::string::npos ? std::string::npos : comma - begin));
            if (!token.empty() && token == field) return true;
            if (comma == std::string::npos) return false;
            begin = comma + 1;
        }
    }
    return false;
}

std::string control_request_takes_text(const std::string& op)
{
    for (const ControlPortControlRequest& request : control_port_control_requests()) {
        if (op != request.op) continue;
        const std::string takes = request.takes;
        return takes.empty() ? std::string("no argument at all") : ("these fields: " + takes);
    }
    return "no argument at all";
}

// ============================ 响应 ============================


//   ok 那一格的**唯一**实现：这条请求自己判定的答案是「是」—— 它跑完了（退出码 0）而且没被拒。
//   两封信封都只调这一处，「同一个结局在两封信封上给出同一个答案」因此是**结构上**成立的：改这一格
//   的意思，两条路一起动，不会留下第二份还按旧读法解的副本。
bool outcome_judged_yes(const PortOutcome& outcome)
{
    return outcome.exit_code == 0 && !outcome.refused;
}

//   上面那个判定在 JSON 里的那一格：true / false 只有这一处生成得出来。
const char* ok_json(const PortOutcome& outcome) { return outcome_judged_yes(outcome) ? "true" : "false"; }

std::string status_bits_json()
{
    //   状态位为「延迟完成」留位：每个答案都在它那条请求跑完之后才组装，所以恒为 finished / true /
    //   false。三格都在声明表 control_port_status_fields() 里；去掉任何一格，那条判据就会红。
    std::string out = "{";
    out += json::quote("state") + ":\"finished\",";
    out += json::quote("complete") + ":true,";
    out += json::quote("deferred") + ":false";
    out += "}";
    return out;
}

//   端口线程自己的那一份计数（响应里 queue 那一格）。判据靠它看"窗口线程被一条长活占住的时候
//   端口还在不在动"，而不是靠实现自报的一句话：accept 了几条、从线上读完了几条、放进队列几条、
//   窗口线程开跑几条 / 答出几条、真的写到连接上几条、已经没有连接可写的几条、这一刻还排着几条，
//   以及**这一条**从被读进来到被答出去等了多久（毫秒与端口线程的 tick 两个读数）。

std::string queue_json(const PortQueue& queue)
{
    std::string out = "{";
    out += json::quote("polls") + ":" + json::integer(queue.polls);
    out += "," + json::quote("accepted") + ":" + json::integer(queue.accepted);
    out += "," + json::quote("received") + ":" + json::integer(queue.received);
    out += "," + json::quote("queued") + ":" + json::integer(queue.queued);
    out += "," + json::quote("started") + ":" + json::integer(queue.started);
    out += "," + json::quote("answers") + ":" + json::integer(queue.answers);
    out += "," + json::quote("control_answers") + ":" + json::integer(queue.control_answers);
    out += "," + json::quote("cleared") + ":" + json::integer(queue.cleared);
    out += "," + json::quote("delivered") + ":" + json::integer(queue.delivered);
    out += "," + json::quote("undelivered") + ":" + json::integer(queue.undelivered);
    out += "," + json::quote("send_errors") + ":" + json::integer(queue.send_errors);
    out += "," + json::quote("send_zero") + ":" + json::integer(queue.send_zero);
    out += "," + json::quote("abandoned") + ":" + json::integer(queue.abandoned);
    out += "," + json::quote("depth") + ":" + json::integer(queue.depth);
    out += "," + json::quote("waited_ms") + ":" + json::integer(queue.waited_ms);
    out += "," + json::quote("waited_polls") + ":" + json::integer(queue.waited_polls);
    out += "," + json::quote("modal_when_read") + ":" +
           std::string(queue.modal_when_read ? "true" : "false");
    out += "}";
    return out;
}

//   答案里「state」那一块：接了视图的宿主问**视图**（界面层那一份实现），没有视图的宿主（命令行
//   那一跑起的后台宿主）由**核心**用同一份共享渲染现读。
//
//   渲染只有那一处实现（session/session_state_json.h）：这里交进去的就是这条路的那个名字
//   （surface 说的是"哪条前端在问"）。会话状态那一份里没有"有没有窗口"这一格 —— 它是**宿主**的事实，
//   编译进这份渲染里的那几个 flags 一个都不是它。**不许**在 cli 那一侧再拼第二份渲染，也不给会话
//   状态多长一格"没有窗口"。
std::string state_block_json(HostView* view, const mmdm::gui::AppSession* session)
{
    if (view != nullptr) return view->session_state_json();
    //   谁都没交会话（端口可以不装会话）：这一格是"没有"（空对象），不是上一封的旧值。
    if (session == nullptr) return "{}";
    return mmdm::gui::session_state_json(*session, std::string(kControlPortSurface), nullptr, nullptr,
                                         nullptr);
}

//   「本宿主服务哪些请求」那一格的内容：**同一处来源** —— 派发用的那张表（control_port_ops()，
//   两半的组合）逐条报出来。所以"报出来的那一格"与"真的收哪几条"不可能漂成两份：它们是同一个
//   函数的两处读。
std::string served_ops_json()
{
    std::string out = "[";
    bool first = true;
    for (const ControlPortOpDecl& op : control_port_ops()) {
        if (!first) out += ",";
        first = false;
        out += json::quote(op.op);
    }
    out += "]";
    return out;
}

//   这一条请求**答一块读数**吗（组合表里那一行说它带哪一块）-> 那一行。
//
//   核心不认得任何一条名字，也不认得那些块的名字：它读的是**组合表的声明**（"这一条点名要一块
//   读数"）。两半的行都在这张表里 —— 共享那一半的分相累计与界面层那两条（窗口读数 / 活控件读数）
//   因此走的是同一条路，而一台宿主上它们各在不在，是那张表本来就说的事。
const ControlPortOpDecl* declared_on_demand_op(const std::string& op)
{
    for (const ControlPortOpDecl& row : control_port_ops()) {
        if (op == row.op && row.block != nullptr && row.block->declared != nullptr) return &row;
    }
    return nullptr;
}

//   一块按需读数由谁去读（块名 -> 读者），同样问的是**这一台宿主**的那张组合表。
const ControlPortOpBlock* declared_block_reader(const std::string& block)
{
    for (const ControlPortOpDecl& row : control_port_ops()) {
        if (row.block != nullptr && row.block->declared != nullptr &&
            block == row.block->declared->block) {
            return row.block;
        }
    }
    return nullptr;
}

//   一封**普通**答案：信封的固定几格 + 活会话读数那一块 + 这条答案自己按需多带的那几块。那一
//   块按需读数已经在这条路上现读过（见 finish），所以这里只需要把名字与内容放进去。
std::string response_json(HostView* view, const mmdm::gui::AppSession* session, const PortOutcome& outcome,
                          long long duration_ms, int port, const PortQueue& queue)
{
    std::string out = "{";
    out += json::quote("protocol") + ":" + json::quote(control_port_protocol());
    out += "," + json::quote("op") + ":" + json::quote(outcome.op);
    out += "," + json::quote("context") + ":" + json::quote(outcome.context);
    out += "," + json::quote("ok") + ":" + ok_json(outcome);
    out += "," + json::quote("refused") + ":" + std::string(outcome.refused ? "true" : "false");
    out += "," + json::quote("exit_code") + ":" + json::integer(outcome.exit_code);
    out += "," + json::quote("status") + ":" + status_bits_json();
    out += "," + json::quote("duration_ms") + ":" + json::integer(duration_ms);
    out += "," + json::quote("text") + ":" + json::quote(outcome.text);
    out += "," + json::quote("traceback") + ":" + json::quote(outcome.traceback);
    out += "," + json::quote("log") + ":" + string_array_json(outcome.log);
    out += "," + json::quote("outputs") + ":[";
    for (std::size_t i = 0; i < outcome.outputs.size(); ++i) {
        if (i != 0) out += ",";
        out += "{" + json::quote("role") + ":" + json::quote(outcome.outputs[i].role);
        out += "," + json::quote("path") + ":" + json::quote(outcome.outputs[i].path);
        out += "," + json::quote("bytes") + ":" + json::integer(outcome.outputs[i].bytes);
        out += "," + json::quote("sha256") + ":" + json::quote(outcome.outputs[i].sha256) + "}";
    }
    out += "]";
    //   会话读数那一块与窗口那一块都**只在宿主那条线程（窗口那一跑就是窗口线程）上取得到**：
    //   这里问的是**视图**（界面层那一份实现），核心不认得它们怎么来的。
    out += "," + json::quote("state") + ":" + state_block_json(view, session);
    //   会话读数那一块**只在宿主那条线程（窗口那一跑就是窗口线程）上取得到**：这里问的是**视图**
    //   （界面层那一份实现），核心不认得它怎么来的。窗口那几格曾经也在这里（每一封普通答案都带
    //   一份活窗口读数）—— 它现在是一块**按需**的读数：名字由界面层那一半的声明给出，只有点名问
    //   它的那条请求才带那一块，别的答案里一格都不带（读它要读一次活控件，所以它按需）。
    if (!outcome.block_json.empty()) {
        out += "," + json::quote(outcome.on_demand_block) + ":" + outcome.block_json;
    }
    //   另一格按需的：声明了带数据的算子跑出来的答案才带它（见 PortOutcome::data）。别的答案里
    //   一格都不带 —— 它跟着"这一次调用真的跑过、而且那条算子声明带它"一起给，不是信封的固定一格。
    if (!outcome.data.empty()) {
        out += "," + json::quote("data") + ":" + outcome.data;
    }
    out += "," + json::quote("refusal") + ":" + json::quote(outcome.refusal);
    out += "," + json::quote("queue") + ":" + queue_json(queue);
    out += "," + json::quote("limits") + ":" + control_port_limits_json();
    out += "," + json::quote("port") + ":" + json::integer(port);
    out += "," + json::quote("pid") + ":" + json::integer(process_id());
    out += "," + json::quote("address") + ":" + json::quote(control_port_loopback_address());
    out += "," + json::quote("authentication") + ":" + json::quote("none");
    out += "}";
    return out;
}

PortOutcome refusal_outcome(const std::string& op, const std::string& context, const std::string& line)
{
    PortOutcome outcome;
    outcome.op = op;
    outcome.context = context;
    outcome.refused = true;
    outcome.exit_code = mmdm::exit_code_refused();
    outcome.refusal = line;
    outcome.text = line;
    return outcome;
}

//   一条**要读活会话那一侧的会话访问**的请求（跑脚本），落在**没有界面层**的宿主上（命令行那一
//   跑起的后台宿主）的结局：**具名拒绝**，什么都没做。
//
//   为什么不是空值、也不是沉默的默认：调用方要能收到"这条请求这里没有"，不必去分辨"是不是空值"，
//   也不必猜这一版有没有它。它为什么还在表里：跑脚本那一半（解释器与那句会话访问）是**共享**的
//   一半，只是没有界面层的宿主这一版不装它（把一段脚本绑到一个会话上要的那一层，这一版只有界面
//   层有）—— 所以它是"在表里、但这一台给一句具名拒绝"，而界面层那几条**根本不在表里**（见下面
//   declared_interface_op 那一处的说明）。
PortOutcome needs_a_view_refusal(const std::string& op, const std::string& why)
{
    return refusal_outcome(op, "execute",
                           "control_port: refusing: op '" + op + "' needs " + why +
                               ", which this version only builds for a host with an interface layer; "
                               "this host has none (it holds a session and this port, and no window); "
                               "nothing was done");
}

// ============================ 控制类回答（端口线程上装配） ============================

//   窗口线程**此刻在跑哪一条**：kill 要点名它杀掉了什么，控制类回答要报出此刻在跑的是哪一条
//   （哪条请求、谁的、跑了多久）。串行队列至多一条在跑，所以这里只有一个位置 —— 不需要 job id。

//   那一块自证的字据（响应里 control 那一格）：端口自己做了什么 / 此刻在做什么。killed 与
//   running.active 为 false ⇒ 那一格是 **null** ——「没有」就是没有，不是上一次的旧值。

//   控制类回答的装配：与 response_json 同一份信封，去掉的正是那几格会话读数（state / window /
//   log / outputs / traceback）—— 它们在这条路上是"没有"，而且这条线程**取不到**它们，所以
//   「不许是上一次的旧值」是结构上成立的，不是靠纪律守出来的。
//
//   ok 那一格不由这里解释：它由两封信封共用的那一个判定给出（见 outcome_judged_yes），这一族
//   因此没有第二种读法。
std::string control_response_json(const PortOutcome& outcome, long long duration_ms, const PortQueue& queue,
                                  const ControlFacts& facts, int port)
{
    std::string out = "{";
    out += json::quote("protocol") + ":" + json::quote(control_port_protocol());
    out += "," + json::quote("op") + ":" + json::quote(outcome.op);
    out += "," + json::quote("context") + ":" + json::quote(outcome.context);
    out += "," + json::quote("ok") + ":" + ok_json(outcome);
    out += "," + json::quote("refused") + ":" + std::string(outcome.refused ? "true" : "false");
    out += "," + json::quote("exit_code") + ":" + json::integer(outcome.exit_code);
    out += "," + json::quote("status") + ":" + status_bits_json();
    //   **本宿主服务哪些请求**：只有端口状态那条请求填了它（它是端口的自证：这一台收哪几条），
    //   别的控制类回答与普通回答都不带这一格。内容与派发用的是同一处（见 served_ops_json）。
    if (!outcome.serves.empty()) {
        out += "," + json::quote("ops") + ":" + outcome.serves;
    }
    out += "," + json::quote("duration_ms") + ":" + json::integer(duration_ms);
    out += "," + json::quote("text") + ":" + json::quote(outcome.text);
    out += "," + json::quote("refusal") + ":" + json::quote(outcome.refusal);
    out += "," + json::quote("control") + ":{" + json::quote("killed") + ":";
    if (facts.killed) {
        out += "{" + json::quote("op") + ":" + json::quote(facts.killed_op);
        out += "," + json::quote("connection") + ":" +
               json::integer(static_cast<long long>(facts.killed_connection));
        out += "," + json::quote("peer") + ":" + json::quote(facts.killed_peer);
        out += "," + json::quote("running_ms") + ":" + json::integer(facts.killed_running_ms);
        out += "}";
    } else {
        out += "null";
    }
    out += "," + json::quote("cleared") + ":" + json::integer(facts.cleared);
    out += "," + json::quote("abandoned") + ":" + json::integer(facts.abandoned);
    out += "," + json::quote("running") + ":";
    if (facts.running.active) {
        out += "{" + json::quote("op") + ":" + json::quote(facts.running.op);
        out += "," + json::quote("connection") + ":" +
               json::integer(static_cast<long long>(facts.running.sequence));
        out += "," + json::quote("peer") + ":" + json::quote(facts.running.peer);
        out += "," + json::quote("running_ms") + ":" + json::integer(facts.running_ms);
        out += "}";
    } else {
        out += "null";
    }
    out += "}";
    out += "," + json::quote("queue") + ":" + queue_json(queue);
    out += "," + json::quote("limits") + ":" + control_port_limits_json();
    out += "," + json::quote("port") + ":" + json::integer(port);
    out += "," + json::quote("pid") + ":" + json::integer(process_id());
    out += "," + json::quote("address") + ":" + json::quote(control_port_loopback_address());
    out += "," + json::quote("authentication") + ":" + json::quote("none");
    out += "}";
    return out;
}

// ============================ 线那一侧：连接 / 排队中的请求 / 交回去的答案 ============================
//
//   这三样就是两条线程之间**全部**的接口：窗口线程只看见 PendingRequest（值）与它要交回的
//   FinishedAnswer（值）。连接对象、socket、部分发送的缓冲只属于端口线程 —— 窗口线程手里永远
//   没有 Client&，所以"重入那一帧把一个响应写到一条已经失效的连接上"在构造上不存在：答案按序号
//   交回去，端口线程找不到那条连接就记一次 undelivered（看得见，不静默丢）。


//   端口线程 -> 窗口线程的一条：要执行的请求文本，或者线那一层已经判定好的具名拒绝
//   （后者**什么都不执行**，只把那一句答出去）。

//   窗口线程 -> 端口线程的一条：组装好的响应（JSON + NUL）。

//   两边的计数（都在同一把锁下写读）。窗口线程报 event_polls / served / dropped 那三格，
//   端口线程报 queue 那一格 —— 两套计数**分开**，因为"窗口线程还在不在动"与"端口还在不在动"
//   是两件事，混成一个数就判不出"忙的时候端口仍然在动"。


}  // namespace control_port_detail

}  // namespace mmdm
