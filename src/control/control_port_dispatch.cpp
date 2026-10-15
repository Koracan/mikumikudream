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


// 控制类请求（status / quit / kill，不排队、直接答）与一次请求的派发
// （算子走注册表那一份，脚本走执行器那一份）。

#include "control/control_port_internal.h"

namespace mmdm {

using namespace mmdm::control_port_detail;


    // ================= 端口线程：控制类请求（不排队，直接答） =================


    //   status 的契约（**只有这一处定义它**）：报出这个端口是什么 —— 协议 / 三条限额 / 端口号 /
    //   pid / 地址 / 端口线程自己的计数，以及**本宿主服务哪些请求**（一列 op 名，取自派发用的那张
    //   同一处表）。它**什么都不跑**（逐 op 表里那一行的摘要自己就是这么写的），所以整段跑在端口
    //   线程上：宿主那条线程被卡住时这一条照样答得出来，而答案里一格会话读数都不带（这条线程取
    //   不到它们）。
PortOutcome ControlPort::Impl::do_status(const PendingRequest& item)
    {
        PortOutcome outcome;
        outcome.op = item.op;
        outcome.context = "execute";
        outcome.exit_code = mmdm::exit_code_judged(true);
        //   「这台宿主收哪几条」由这一处交出去（内容来自那一张组合表：与派发、与点名拒绝里那份
        //   名单是同一个函数）。
        outcome.serves = served_ops_json();
        outcome.text = "the control port on " + std::string(control_port_loopback_address()) +
                       " answered a status request on the wire thread without running anything";
        return outcome;
    }

    //   quit 的契约（**只有这一处定义它**）：这是"让宿主退"那一条。它由端口线程直接答（控制类：
    //   答案不带任何会话读数），退出码 0 —— 而**宿主接着就收摊**（宿主的退出循环等的是
    //   wait_for_a_named_quit，那一格要等这条答案真的写出去）。
    //
    //   "退"这件事的收尾就在这一处、也在**这条线程**上：清队列（每条排队的请求各回一句具名拒绝）、
    //   中断正在跑的那一条。为什么必须在这条线程上：宿主那条线程此刻可能正卡在一条不合作的长活里
    //   （这正是控制类请求存在的理由），等在它上面收尾等于让排队的那几条调用方一起挂住。它与 kill
    //   读的是**同一处**（clear_the_running_one_and_the_queue 那一个函数），所以两条路不会漂。
    //
    //   它**能不能让这一台走**由这一台宿主自己说：生死归那个窗口的那一台在这里答一句**具名拒绝**
    //   （能收掉它的是关那个窗口），而这一句与"这一台收哪几条"读的是同一处组合 —— 表里的话与两台
    //   的实况因此不会一强一弱。
PortOutcome ControlPort::Impl::do_quit(const PendingRequest& item, ControlFacts* facts)
    {
        //   这一台自己管自己的生死吗（见上面那一段）：不归端口就**什么都不做** —— 不清队列、不置
        //   那一格标志、更不说一句它做不到的话。
        if (const char* refusal = control_port_life_refusal(); refusal != nullptr) {
            PortOutcome refused;
            refused.op = item.op;
            refused.context = "execute";
            refused.refused = true;
            refused.exit_code = mmdm::exit_code_refused();
            refused.refusal = refusal;
            refused.text = refusal;
            return refused;
        }
        //   验收注入（判据的开关，不是产品行为）：$MMDM_CONTROL_PORT_QUIT_FAULT=answer-only ⇒ 这条
        //   quit 照旧答（同一封出口码 0 的答案），但**不点名要宿主退**。它给"它真的走了"那一条留一条
        //   会失败的路：没有它，那一条只看得到"答案收到了"（宿主走没走是另一件事，不在答案里）。
        //   这一档也**不清队列**：宿主没有要走，那条路就不该做走之前的收尾。
        const char* const injection = std::getenv("MMDM_CONTROL_PORT_QUIT_FAULT");
        const bool answer_only = injection != nullptr && std::string(injection) == "answer-only";
        PortOutcome outcome;
        outcome.op = item.op;
        outcome.context = "execute";
        outcome.exit_code = mmdm::exit_code_judged(true);
        if (answer_only) {
            outcome.text = "control_port: quit ran: this host was asked by name to go down, so this answer "
                           "goes out and then the host exits";
            return outcome;
        }
        {
            std::lock_guard<std::mutex> lock(mutex);
            //   谁点的名：只认第一条（第二条点名也是一封答案，走的是同一条路）。
            if (quit_sequence == 0) quit_sequence = item.sequence;
        }
        quit_requested.store(true);
        const ClearedWork work = clear_the_running_one_and_the_queue(
            "the host was asked by name to exit and cleared the queue before this request ran", facts);
        outcome.text =
            "control_port: quit ran: this host was asked by name to go down, so this answer goes out and "
            "then the host exits" +
            (work.cleared == 0
                 ? std::string(" (nothing was waiting in the queue)")
                 : (" (" + std::to_string(work.cleared) +
                    " request(s) that were waiting were refused by name: nothing was done for them)"));
        return outcome;
    }

    //   「杀掉正在跑的那条 + 清空队列」—— **退出**与 kill 是同一类语义，所以只有这一处实现。
    //   它报出杀掉了什么（哪条请求、谁的、跑了多久）、清掉了几条排队的，把每一条排队请求的具名拒绝
    //   按各自的连接**当场**送出去（端口线程直接交答案，见 deliver_on_wire），并请那一侧中断正在
    //   跑的那条。整段都在端口线程上：宿主那条线程被卡住时，这一条照样做得了。
ClearedWork ControlPort::Impl::clear_the_running_one_and_the_queue(const std::string& why,
                                                                  ControlFacts* facts)
    {
        ClearedWork work;
        std::deque<PendingRequest> cleared;
        {
            std::lock_guard<std::mutex> lock(mutex);
            work.victim = running;
            running = RunningRequest();   // 杀掉之后就没有"正在跑"的那一条了
            cleared.swap(queue);          // 清空队列：后面排着的活不会立刻接管同一块画面
            counters.cleared += static_cast<long long>(cleared.size());
        }
        work.cleared = static_cast<long long>(cleared.size());
        facts->killed = work.victim.active;
        facts->killed_op = work.victim.op;
        facts->killed_connection = work.victim.sequence;
        facts->killed_peer = work.victim.peer;
        facts->killed_running_ms = work.victim.active ? now_ms() - work.victim.started_ms : 0;
        facts->cleared = work.cleared;
        work.victim_text =
            "the " + (work.victim.op.empty() ? std::string("unnamed") : work.victim.op) + " request" +
            (work.victim.summary.empty() ? std::string() : " (" + work.victim.summary + ")") +
            " from connection " + std::to_string(work.victim.sequence) + " (" + work.victim.peer +
            "), which had been running for " + std::to_string(facts->killed_running_ms) + " ms";

        //   它覆盖**两端**：失控的脚本（发一次解释器中断）与可协作取消的长活（置那个取消旗标，
        //   而那个旗标是任何线程都可以置的）。没有活的时候**什么都不做**。
        work.interrupted = work.victim.active && script_running.load();
        if (work.victim.active) {
            mmdm::gui::AppSession* session = session_for_cancel.load();
            if (session != nullptr) session->request_export_cancel();
            //   只在解释器里**真的有一段 Python 在跑**的时候发那一次中断：否则它会落在**下一条**
            //   执行上（一次没人按过的打断变成静默状态）。
            if (work.interrupted) mmdm::interrupt_running_script();
        }

        //   每一条排队的请求各回一句**具名**拒绝：它什么都没做，而且说得出是谁把它清掉的。
        for (const PendingRequest& queued : cleared) {
            PortOutcome refused;
            refused.op = queued.op;
            refused.context = "execute";
            refused.refused = true;
            refused.exit_code = mmdm::exit_code_refused();
            refused.refusal = "control_port: refusing: " + why + "; nothing was done (it was waiting "
                              "behind " + work.victim_text + ")";
            refused.text = refused.refusal;
            const PortQueue readings = killed_wait_readings(queued);
            const std::string body =
                control_response_json(refused, now_ms() - queued.read_ms, readings, *facts, port) +
                std::string(1, '\0');
            deliver_on_wire(queued.sequence, body);
        }
        return work;
    }

    //   kill 的契约（**只有这一处定义它**，别处不重复）：杀掉**正在跑的那一条** +
    //   **清空队列**（每一条排队的请求各回一句具名拒绝：什么都没做）+ **点名它杀掉了什么**
    //   （哪条请求、谁的、跑了多久）。退出码：杀掉了 = 0；什么都没在跑 = 1（跑了，但判定否）；
    //   被拒 = 2。它**绕过队列**（排在被它要杀的那条活后面等于没做），所以整段跑在端口线程上。
    //
    //   清队列与中断那两件事不在这一份里：它们住在 clear_the_running_one_and_the_queue 那**一处**
    //   （退出那条路读的也是它）—— kill 这一边说的只是"这一条请求的答案长什么样"。
PortOutcome ControlPort::Impl::do_kill(const PendingRequest& item, ControlFacts* facts)
    {
        const ClearedWork work = clear_the_running_one_and_the_queue(
            "a kill cleared the queue before this request ran", facts);
        PortOutcome outcome;
        outcome.op = item.op;
        outcome.context = "execute";
        if (!work.victim.active) {
            outcome.exit_code = mmdm::exit_code_judged(false);
            outcome.text =
                "control_port: kill ran and the verdict is no: nothing was running on the window's "
                "thread, so there was nothing to kill" +
                (work.cleared == 0
                     ? std::string(" and nothing was waiting in the queue")
                     : " (the " + std::to_string(work.cleared) +
                           " request(s) waiting in the queue were refused by name: nothing was done for "
                           "them)");
            return outcome;
        }
        outcome.exit_code = mmdm::exit_code_judged(true);
        outcome.text =
            "control_port: kill killed " + work.victim_text + ": " +
            (work.interrupted
                 ? std::string("a single interpreter interrupt was raised for it")
                 : std::string("it was not running Python, so no interpreter interrupt was raised")) +
            ", and a cancellable long task was asked to cancel itself. " +
            (work.cleared == 0
                 ? std::string("Nothing was waiting in the queue.")
                 : std::to_string(work.cleared) +
                       " request(s) that were waiting behind it were refused by name (nothing was done "
                       "for them); the queue is empty now.");
        return outcome;
    }

    //   兜住一条控制类请求：解析 → 声明检查 → 该拒的拒、该杀的杀。**整段都在端口线程上**，
    //   所以窗口线程被卡住时这一条照样有答案。
void ControlPort::Impl::answer_control_request(const std::string& text, const PendingRequest& item)
    {
        const long long began = now_ms();
        PortOutcome outcome;
        outcome.op = item.op;
        outcome.context = "execute";
        ControlFacts facts;
        JsonValue root;
        std::string problem;
        JsonReader reader(text);
        std::string undeclared;
        std::string extra;
        if (!reader.parse(&root, &problem) || root.kind != JsonValue::Kind::Object) {
            outcome = refusal_outcome(item.op, "execute",
                                      "control_port: refusing: the request is not one JSON object (" +
                                          problem + "); nothing was done");
        } else {
            undeclared = undeclared_field_refusal(root);
            if (undeclared.empty()) {
                for (const auto& pair : root.members) {
                    if (pair.first == "op") continue;
                    if (control_request_takes(item.op, pair.first)) continue;
                    if (extra.empty()) extra = pair.first;
                }
            }
            if (!undeclared.empty()) {
                outcome = refusal_outcome(item.op, "execute", undeclared);
            } else if (!extra.empty()) {
                outcome = refusal_outcome(
                    item.op, "execute",
                    "control_port: refusing: the request '" + item.op + "' takes " +
                        control_request_takes_text(item.op) + ", so '" + extra +
                        "' is not its argument (it would be silently ignored, so it is refused); "
                        "nothing was done");
            } else if (item.op == "status") {
                outcome = do_status(item);
            } else if (item.op == "quit") {
                outcome = do_quit(item, &facts);
            } else {
                outcome = do_kill(item, &facts);
            }
        }
        //   这一刻窗口线程还在跑的那一条（若还有）：与 kill 读的是**同一处** running，不是新机制。
        //   它取在**处理之后**，所以一条 kill 的答案里那一格自然是 null —— 它刚刚把 running 清掉了。
        {
            std::lock_guard<std::mutex> lock(mutex);
            facts.running = running;
            facts.running_ms = running.active ? now_ms() - running.started_ms : 0;
            //   **此刻**无主的请求数 = 在跑的那条（若它已经无主）+ 还排着的那几条。问的是
            //   "谁还在等"，所以它与 queue.abandoned 那个累计数不是一回事（见 ControlFacts）。
            long long unowned = running.active && running.abandoned ? 1 : 0;
            for (const PendingRequest& waiting : queue) {
                if (waiting.abandoned) ++unowned;
            }
            facts.abandoned = unowned;
        }
        const PortQueue readings = wire_readings();
        const std::string body =
            control_response_json(outcome, now_ms() - began, readings, facts, port) + std::string(1, '\0');
        {
            std::lock_guard<std::mutex> lock(mutex);
            ++counters.control_answers;
        }
        deliver_on_wire(item.sequence, body);
    }

    // ---- 一次请求的派发：算子走注册表那一份，脚本走执行器那一份 ----
PortOutcome ControlPort::Impl::run_request(const std::string& text)
    {
        PortOutcome outcome;
        outcome.op = "status";
        JsonValue root;
        std::string problem;
        JsonReader reader(text);
        if (!reader.parse(&root, &problem)) {
            return refusal_outcome("", "execute",
                                   "control_port: refusing: the request is not one JSON value (" +
                                       problem + "); nothing was done");
        }
        if (root.kind != JsonValue::Kind::Object) {
            return refusal_outcome("", "execute",
                                   "control_port: refusing: the request is not a JSON object; "
                                   "nothing was done");
        }
        //   字段的声明检查只有**一处**（端口线程那条控制类请求的路也问它）：同一份表、同一句点名。
        const std::string undeclared = undeclared_field_refusal(root);
        if (!undeclared.empty()) return refusal_outcome("", "execute", undeclared);

        const JsonValue* op = member_of(root, "op");
        if (op == nullptr || op->kind != JsonValue::Kind::String) {
            return refusal_outcome("", "execute",
                                   "control_port: refusing: the request has no 'op' field naming what "
                                   "it wants (one of: " + declared_op_names_text() +
                                       "); nothing was done");
        }
        const std::string name = op->text;
        outcome.op = name;
        //   **界面层那一半**的那几条（窗口读数 / 活控件读数 / 分相累计 ……）：有没有它们由这一台
        //   宿主组合进来的那一半说了算。核心不认得这些名字，也不认得那些块的名字 —— 它只从声明里
        //   读到一个事实："这一条点名要一块读数"。那一块由宿主那条线程在答案出口处现读（见 finish：
        //   读它的是声明里那只手，所以这里读到的就是此刻真的在被画、真的挂着的那些东西）。
        //
        //   它们什么都不跑 ⇒ 也不推控件（推它的是下面那两条跑过东西的）。
        if (const ControlPortOpDecl* block_op = declared_on_demand_op(name)) {
            outcome.on_demand_block = block_op->block->declared->block;
            outcome.text = std::string(block_op->summary) +
                           " (this answer carries that block: this request ran nothing)";
            return outcome;
        }
        if (name == "run_operator") return run_operator(root);
        //   跑脚本那一半是**共享**的一半（解释器、那句会话访问、这条派发），所以**每一台**宿主都
        //   真的跑它：这一段 Python 看见的是**这一台自己那份会话**（宿主的会话访问），跑在宿主那条
        //   线程上、由串行队列一次一条地取。这一台没有界面层时，区别**不在**这条请求上：脚本点到
        //   界面层那些能力（进口那个出口、问一句 / 要一个路径、要宿主能力的那两行）各按**那一条
        //   能力**具名拒绝并且什么都没做 —— 见 run_script 那条收尾与 host_session_access.h。
        if (name == "run_script") return run_script(root);
        return refusal_outcome(name, outcome.context,
                               "control_port: refusing: no request op named '" + name +
                                   "' (it declares: " + declared_op_names_text() +
                                   "); nothing was done");
    }

bool ControlPort::Impl::context_of(const JsonValue& root, std::string* context, std::string* problem)
    {
        *context = "execute";
        const JsonValue* value = member_of(root, "context");
        if (value == nullptr) return true;
        if (value->kind != JsonValue::Kind::String) {
            *problem = "control_port: refusing: 'context' is not a string (execute or invoke); "
                       "nothing was done";
            return false;
        }
        if (value->text == "execute" || value->text == "invoke") {
            *context = value->text;
            return true;
        }
        *problem = "control_port: refusing: no execution context named '" + value->text +
                   "' (it declares: execute / invoke); nothing was done";
        return false;
    }

    //   交互上下文：那个会话的一次**便宜借用视图**。摆它的只有**一处**（那条借条）——
    //   窗口控制台 / 脚本入口那条 Python 出口借的是同一个地方，所以一个算子在两条路上看到的
    //   是同一个答复（会话与场景、选择、时间轴游标、事务、摘要的宿主视图、以及会话动作那个宿主）。
    //   没有会话时它就是一个**答复**（那几格都空 ⇒ 算子自己的 poll 点名缺什么），不是没填的字段。
    //   借**哪一份**场景问的是算子自己的声明（写的人拿可变引用、读的人只有只读视图）：这一处不
    //   自己抄一份"哪些算子只读"的名单，也不对读的请求记那笔"数据可能变了"。
    //
    //   借**哪一份**：**宿主**给出的那句会话访问（use_the_session_access；两台宿主都有这一份），
    //   它借的就是**会话自己那条借条** —— 摆在上下文里的每一格仍然只有一处代码
    //   （session/session_borrow.cpp），"这一台有没有界面层"与"这一台有没有上下文"因此是两件事
    //   （只碰会话的那些动作正是靠它才在没有界面层的宿主上照样跑得起来）。核心不认识那一份的实现，
    //   也不自己填任何一格。
mmdm::InteractionContext ControlPort::Impl::borrow_context(const std::string& operator_name)
    {
        mmdm::InteractionContext context;
        //   空 = 这一条端口没装会话访问（同一个进程里那两种组合都不至于如此）：那几格都空，算子
        //   自己的 poll 据此具名拒绝，而不是在这里补一个看起来成功的上下文。
        if (session_access != nullptr) {
            session_access->borrow_interaction_context(operator_name, &context);
        }
        return context;
    }

PortOutcome ControlPort::Impl::run_operator(const JsonValue& root)
    {
        PortOutcome outcome;
        outcome.op = "run_operator";
        std::string problem;
        if (!context_of(root, &outcome.context, &problem)) {
            return refusal_outcome("run_operator", "execute", problem);
        }
        const JsonValue* name = member_of(root, "operator");
        if (name == nullptr || name->kind != JsonValue::Kind::String) {
            return refusal_outcome("run_operator", outcome.context,
                                   "control_port: refusing: a run_operator request has no 'operator' "
                                   "field naming the operator to run; nothing was done");
        }
        mmdm::Params params;
        const JsonValue* table = member_of(root, "params");
        if (table != nullptr) {
            if (table->kind != JsonValue::Kind::Object) {
                return refusal_outcome("run_operator", outcome.context,
                                       "control_port: refusing: 'params' is not an object of "
                                       "parameter names and values; nothing was done");
            }
            for (const auto& pair : table->members) {
                if (pair.second.kind != JsonValue::Kind::String &&
                    pair.second.kind != JsonValue::Kind::Number &&
                    pair.second.kind != JsonValue::Kind::Bool) {
                    return refusal_outcome("run_operator", outcome.context,
                                           "control_port: refusing: the parameter '" + pair.first +
                                               "' is not a string, a number or a boolean; nothing "
                                               "was done");
                }
                std::string value;
                if (pair.second.kind == JsonValue::Kind::Number) {
                    char buffer[64];
                    std::snprintf(buffer, sizeof(buffer), "%.17g", pair.second.number);
                    value = buffer;
                } else if (pair.second.kind == JsonValue::Kind::Bool) {
                    value = pair.second.boolean ? "true" : "false";
                } else {
                    value = pair.second.text;
                }
                params[pair.first] = value;
            }
        }

        mmdm::InteractionContext borrowed;
        mmdm::InteractionContext* context = nullptr;
        if (outcome.context == "invoke") {
            borrowed = borrow_context(name->text);
            context = &borrowed;
        }
        mmdm::OperatorResult result;
        std::string why;
        //   改编辑数据的算子必须在**一个事务**里跑：撤销栈只在 begin_gesture/end_gesture 之间收
        //   delta，事务外的 delta 会被记成 dangling 并在下一次 begin 时丢掉 —— 于是"agent 的每一步
        //   都进同一条撤销栈"这句话在端口这条路上就是假的。窗口那几条编辑路各自开一个（GizmoSession
        //   在 seam 之前开），这里开的是同一个东西：一条请求 = 一步撤销。
        //   要不要开跟着**声明**走（declares_edit_writes），所以不写数据的算子一条历史都不会多。
        const bool writes_edits = context != nullptr && declares_edit_writes(name->text);
        mmdm::gui::TimelineSession* edit_timeline =
            writes_edits ? session->timeline_session() : nullptr;
        std::unique_ptr<mmdm::gui::EditGesture> gesture;
        if (edit_timeline != nullptr) {
            //   同一个栈：borrow_context() 填进 context.journal 的就是它的 EditJournal 那一面
            //   （journal 只收 delta，开事务要的是 EditStack）。
            gesture.reset(new mmdm::gui::EditGesture(edit_timeline->undo_stack(), "control-port: " + name->text));
        }
        //   算子**只有一份**：命令行走的就是这个 call_operator()，所以「同一个参数组合在两个前端
        //   得到同一句点名、同一个退出码、同样的产物字节」是结构上成立的，不是两处对齐出来的。
        const mmdm::CallStatus status =
            mmdm::call_operator(name->text, params, result,
                                outcome.context == "invoke" ? mmdm::ExecutionPath::Invoke
                                                            : mmdm::ExecutionPath::Execute,
                                context, &why);
        //   改过编辑数据之后要把会话重新求值一次（与窗口那几条编辑路同一步）：活范围重算 + 帧缓存
        //   与世界作废 + 站在活范围里的那一帧重跑。不重算的话，同一帧读出来还是编辑前的字节（视图、
        //   dump 与烘焙读的都是它）—— 编辑"看得见"这件事是这一条请求的一部分。
        std::string refresh_note;
        if (writes_edits && status == mmdm::CallStatus::Ran) {
            refresh_note = session->refresh_after_edit();
        }
        //   这一条**不推窗口**：它答的是这次算子跑出来的产物，不是"窗口里画的那一份"—— 算子名
        //   不是一条会话上的动作的名字，所以这一次执行里没有谁**点名**要外观。收尾那一处只有一份
        //   （视图那一处的收尾，见 host.h 的 HostView）：点了名的那条请求（run_script，见下）走它。
        outcome.log = result.log;
        outcome.outputs = result.outputs;
        //   答案的数据那一半：**声明**说带才带（问的是注册表上那一份），而值就在**这次调用**的结果里
        //   —— call_operator() 是整份赋值（out = op->execute(...)），上一次的旧值没有留下的路。
        //   取值那一格用的是算子报出来的原样文本（raw 嵌进信封，不是引号字符串）。
        const bool carries_data = status == mmdm::CallStatus::Ran && declares_data_answer(name->text);
        //   取到了先判它是不是**一份 JSON 对象**（空串也算不是）：不是就**不许**嵌进信封 ——
        //   嵌进去的信封读不回来，而失败会落在离原因很远的地方（读的人要到"解析这封答案"那一行才
        //   知道）。按这条路既有的具名拒绝结束这条答案：exit_code 2、refused、text 就是那一句
        //   （那句话只有一处实现，与 Python 出口那一条逐字相同）。算子**跑过了**（它可能已经改了
        //   会话），所以这一条拒绝照样带着它那一行日志与产物 —— 拒绝说的是这一格交不出去。
        if (carries_data && !is_one_json_object(result.data_json)) {
            outcome.refused = true;
            outcome.exit_code = mmdm::exit_code_refused();
            outcome.refusal =
                mmdm::not_one_json_object_refusal("control_port: the operator '" + name->text + "'");
            outcome.text = outcome.refusal;
            return outcome;
        }
        outcome.data = carries_data ? result.data_json : std::string();
        //   这一跑报几问的是**那一份**映射：状态 + **答案**两样（判定否与拒绝都让 ok 为 false，
        //   而它们是 1 与 2 两档）。「被拒」这一位是从那个码读出来的，所以它不可能与码漂开。
        outcome.exit_code = mmdm::exit_code_for(status, result);
        outcome.refused = outcome.exit_code == mmdm::exit_code_refused();
        std::string text;
        for (const std::string& line : result.log) {
            if (!text.empty()) text += "\n";
            text += line;
        }
        //   收尾那一步失败要说出来（它是**收尾**，不是拒绝：编辑已经落进会话里了）。
        if (!refresh_note.empty()) {
            if (!text.empty()) text += "\n";
            text += "[WARN] control_port: the session could not be re-evaluated after this edit:" + refresh_note;
        }
        outcome.text = text;
        if (outcome.refused) {
            //   被拒有两条路，理由各在自己那一处：跑之前被拦下的那种在 why 里（gate 交出来的
            //   那一句），"跑过了但什么都没做"那一次在**答案**里（实现自己交回来的那一句）。
            //   两条都逐字就是那一句具名拒绝 —— 这里不替它编一句。
            const std::string named = result.refused ? result.refusal : why;
            outcome.refusal =
                named.empty() ? ("control_port: the operator '" + name->text + "' refused the call (" +
                                 std::string(mmdm::call_status_name(status)) +
                                 "); nothing was done")
                              : named;
            outcome.text = outcome.refusal;
        }
        return outcome;
    }

PortOutcome ControlPort::Impl::run_script(const JsonValue& root)
    {
        PortOutcome outcome;
        outcome.op = "run_script";
        std::string problem;
        if (!context_of(root, &outcome.context, &problem)) {
            return refusal_outcome("run_script", "execute", problem);
        }

        const JsonValue* inline_code = member_of(root, "script");
        const JsonValue* file = member_of(root, "script_path");
        if (inline_code != nullptr && file != nullptr) {
            return refusal_outcome("run_script", outcome.context,
                                   "control_port: refusing: a run_script request names both 'script' "
                                   "and 'script_path' (they are two forms of the same thing, and "
                                   "silently picking one of them would be guessing); nothing was "
                                   "done");
        }
        std::string code;
        if (inline_code != nullptr) {
            if (inline_code->kind != JsonValue::Kind::String) {
                return refusal_outcome("run_script", outcome.context,
                                       "control_port: refusing: 'script' is not a string of code; "
                                       "nothing was done");
            }
            code = inline_code->text;
        } else if (file != nullptr) {
            if (file->kind != JsonValue::Kind::String) {
                return refusal_outcome("run_script", outcome.context,
                                       "control_port: refusing: 'script_path' is not a string; "
                                       "nothing was done");
            }
            std::ifstream input(file->text.c_str(), std::ios::binary);
            if (!input.good()) {
                return refusal_outcome("run_script", outcome.context,
                                       "control_port: refusing: cannot open the script '" +
                                           file->text + "'; nothing was done");
            }
            std::getline(input, code, '\0');
        } else {
            return refusal_outcome("run_script", outcome.context,
                                   "control_port: refusing: a run_script request has neither 'script' "
                                   "nor 'script_path' (inline code or a file path); nothing was done");
        }

        bool reuse = false;
        const JsonValue* space = member_of(root, "namespace");
        if (space != nullptr) {
            if (space->kind != JsonValue::Kind::String ||
                (space->text != "fresh" && space->text != "reuse")) {
                const std::string named =
                    space->kind == JsonValue::Kind::String ? space->text : std::string("(not a string)");
                return refusal_outcome("run_script", outcome.context,
                                       "control_port: refusing: no namespace named '" + named +
                                           "' (it declares: fresh / reuse); nothing was done");
            }
            reuse = space->text == "reuse";
        }

        //   执行器**只有一份**（cli/embedded_python.cpp 的 ScriptInterpreter）：控制台、命令行上的
        //   脚本入口与这个端口都调它。会话由**这一次**的绑定给出，绑与解都在执行之内完成。
        std::unique_ptr<mmdm::ScriptInterpreter> fresh;
        if (reuse) {
            if (interpreter == nullptr) interpreter.reset(new mmdm::ScriptInterpreter());
        } else {
            fresh.reset(new mmdm::ScriptInterpreter());
        }
        mmdm::ScriptInterpreter& runner = reuse ? *interpreter : *fresh;
        //   这一次执行绑的那句会话访问**由宿主给**（不是从视图取）：两台宿主上"这一段 Python
        //   看得见哪个会话"因此是同一个答案。这一条路里界面层那一侧只剩下一处收尾（"把会话现在
        //   显示出来"那一推）—— 前端记录那一行不归它（见下面那条收尾）。
        set_session_access(session_access);
        //   「解释器里此刻真的有一段 Python 在跑」：端口线程的 kill 只在它为真时才发那一次
        //   解释器中断（否则那一次中断会落在**下一条**执行上）。它盖住 run() 的整段。
        const ScriptRunningFlag script_running_here(&script_running);
        const mmdm::ScriptReport report = runner.run(code);
        clear_session_access();
        //   「这一段执行做了什么」在**会话自己的前端记录**上留**恰好一行**：那一列住在会话上，而
        //   两台宿主手里是同一份会话（这一份端口借的就是它）—— 所以那一行由**这一侧**写，不是
        //   "有视图的那台才写"；挑那一段与"判过吗"只有一处实现（执行器那一侧那一份），窗口里那条
        //   控制台读的也是它。于是"这条请求做了什么"在任何一台宿主上都不会丢。
        if (session != nullptr) {
            const mmdm::ScriptRecordLine line = mmdm::script_record_line(code, report);
            session->note_console(line.code, line.verdict, line.judged_yes);
        }
        //   界面层那一侧的那一推：这一次执行里**有人点名要了外观**（脚本跑了那条动作）⇒ 窗口
        //   跟着会话走：它要画，所以它要那一批字节。别的一律不推（跑过东西而没人点名的那几条
        //   也算：这一条路径**默认什么都不算**）。读走即清：下一条请求重新算"这一次点了名没有"。
        //   没有视图的宿主上这一半有它自己的形状：没有窗口可显示 ⇒ 没有可读走的那一位，也没有
        //   要推给谁的东西（这一段请求做过什么已经在上面那一行与会话账里了）。所以它只在有视图时走。
        if (window != nullptr) {
            const bool named = window->take_the_naming();
            if (report.ran && named) window->show_the_session_now();
        }
        outcome.text = report.text;
        outcome.traceback = report.traceback;
        //   这一格是**这一次执行新增的会话账行**（前后各读一次会话账，取那一段）—— 落成会话账的
        //   只有"真的动了会话的动作"，所以脚本没跑动作时它是空的（不是整份账，也不是上一次的）。
        outcome.log = report.account_lines;
        outcome.exit_code = report.exit_code;
        if (report.refused || !report.ran) {
            outcome.refused = report.refused;
            outcome.refusal = report.refused ? report.refusal : report.problem;
            if (outcome.refusal.empty()) {
                outcome.refusal =
                    "control_port: the script did not run (" + report.problem + "); nothing was done";
            }
        }
        return outcome;
    }

}  // namespace mmdm
