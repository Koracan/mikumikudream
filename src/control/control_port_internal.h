#ifndef MMDM_CONTROL_CONTROL_PORT_INTERNAL_H
#define MMDM_CONTROL_CONTROL_PORT_INTERNAL_H

//   控制端口核心那一族的**内部**接口：跨文件用到的助手、请求信封与答案那几样结构，
//   以及服务本体 struct ControlPort::Impl 的声明（它的定义按族拆在 control_port.cpp /
//   control_port_wire.cpp / control_port_dispatch.cpp 三份里）。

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


namespace mmdm {

namespace control_port_detail {

struct JsonValue {
    enum class Kind { Null, Bool, Number, String, Array, Object };
    Kind kind = Kind::Null;
    bool boolean = false;
    double number = 0.0;
    std::string text;
    std::vector<JsonValue> items;
    std::vector<std::pair<std::string, JsonValue>> members;
};

class JsonReader {
public:
    explicit JsonReader(const std::string& source) : text_(source) {}

    bool parse(JsonValue* out, std::string* error)
    {
        skip_space();
        if (!value(out, 0)) {
            *error = problem_;
            return false;
        }
        skip_space();
        if (at_ != text_.size()) {
            *error = "there is text after the JSON value at byte " + std::to_string(at_);
            return false;
        }
        return true;
    }

private:
    static constexpr int kMaxDepth = 32;

    void skip_space()
    {
        while (at_ < text_.size()) {
            const char c = text_[at_];
            if (c != ' ' && c != '\t' && c != '\n' && c != '\r') break;
            ++at_;
        }
    }

    bool literal(const char* word)
    {
        const std::size_t size = std::char_traits<char>::length(word);
        if (text_.compare(at_, size, word) != 0) return false;
        at_ += size;
        return true;
    }

    static void append_utf8(std::string& out, std::uint32_t code)
    {
        if (code <= 0x7F) {
            out.push_back(static_cast<char>(code));
        } else if (code <= 0x7FF) {
            out.push_back(static_cast<char>(0xC0 | (code >> 6)));
            out.push_back(static_cast<char>(0x80 | (code & 0x3F)));
        } else {
            out.push_back(static_cast<char>(0xE0 | (code >> 12)));
            out.push_back(static_cast<char>(0x80 | ((code >> 6) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | (code & 0x3F)));
        }
    }

    bool hex4(std::uint32_t* out)
    {
        if (at_ + 4 > text_.size()) return false;
        std::uint32_t code = 0;
        for (int i = 0; i < 4; ++i) {
            const char c = text_[at_++];
            code <<= 4;
            if (c >= '0' && c <= '9') {
                code |= static_cast<std::uint32_t>(c - '0');
            } else if (c >= 'a' && c <= 'f') {
                code |= static_cast<std::uint32_t>(c - 'a' + 10);
            } else if (c >= 'A' && c <= 'F') {
                code |= static_cast<std::uint32_t>(c - 'A' + 10);
            } else {
                return false;
            }
        }
        *out = code;
        return true;
    }

    bool string_value(std::string* out)
    {
        if (at_ >= text_.size() || text_[at_] != '"') return false;
        ++at_;
        out->clear();
        while (at_ < text_.size()) {
            const char c = text_[at_++];
            if (c == '"') return true;
            if (c != '\\') {
                out->push_back(c);
                continue;
            }
            if (at_ >= text_.size()) return false;
            const char escape = text_[at_++];
            switch (escape) {
                case '"': out->push_back('"'); break;
                case '\\': out->push_back('\\'); break;
                case '/': out->push_back('/'); break;
                case 'b': out->push_back('\b'); break;
                case 'f': out->push_back('\f'); break;
                case 'n': out->push_back('\n'); break;
                case 'r': out->push_back('\r'); break;
                case 't': out->push_back('\t'); break;
                case 'u': {
                    std::uint32_t code = 0;
                    if (!hex4(&code)) return false;
                    if (code >= 0xD800 && code <= 0xDBFF && at_ + 1 < text_.size() &&
                        text_[at_] == '\\' && text_[at_ + 1] == 'u') {
                        at_ += 2;
                        std::uint32_t low = 0;
                        if (!hex4(&low)) return false;
                        if (low >= 0xDC00 && low <= 0xDFFF) {
                            code = 0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00);
                        } else {
                            append_utf8(*out, 0xFFFD);
                            code = low;
                        }
                    }
                    append_utf8(*out, code);
                    break;
                }
                default:
                    return false;
            }
        }
        return false;
    }

    bool value(JsonValue* out, int depth)
    {
        if (depth > kMaxDepth) {
            problem_ = "it nests deeper than " + std::to_string(kMaxDepth) + " levels";
            return false;
        }
        if (at_ >= text_.size()) {
            problem_ = "it ends before the value";
            return false;
        }
        const char c = text_[at_];
        if (c == '{') {
            ++at_;
            out->kind = JsonValue::Kind::Object;
            skip_space();
            if (at_ < text_.size() && text_[at_] == '}') {
                ++at_;
                return true;
            }
            for (;;) {
                skip_space();
                std::string key;
                if (!string_value(&key)) {
                    problem_ = "an object key at byte " + std::to_string(at_) +
                               " is not a quoted name";
                    return false;
                }
                skip_space();
                if (at_ >= text_.size() || text_[at_] != ':') {
                    problem_ = "the key '" + key + "' is not followed by ':'";
                    return false;
                }
                ++at_;
                skip_space();
                JsonValue member;
                if (!value(&member, depth + 1)) return false;
                out->members.emplace_back(key, std::move(member));
                skip_space();
                if (at_ < text_.size() && text_[at_] == ',') {
                    ++at_;
                    continue;
                }
                if (at_ < text_.size() && text_[at_] == '}') {
                    ++at_;
                    return true;
                }
                problem_ = "the object is not closed at byte " + std::to_string(at_);
                return false;
            }
        }
        if (c == '[') {
            ++at_;
            out->kind = JsonValue::Kind::Array;
            skip_space();
            if (at_ < text_.size() && text_[at_] == ']') {
                ++at_;
                return true;
            }
            for (;;) {
                skip_space();
                JsonValue item;
                if (!value(&item, depth + 1)) return false;
                out->items.push_back(std::move(item));
                skip_space();
                if (at_ < text_.size() && text_[at_] == ',') {
                    ++at_;
                    continue;
                }
                if (at_ < text_.size() && text_[at_] == ']') {
                    ++at_;
                    return true;
                }
                problem_ = "the array is not closed at byte " + std::to_string(at_);
                return false;
            }
        }
        if (c == '"') {
            out->kind = JsonValue::Kind::String;
            if (!string_value(&out->text)) {
                problem_ = "a string is not closed at byte " + std::to_string(at_);
                return false;
            }
            return true;
        }
        if (literal("true")) {
            out->kind = JsonValue::Kind::Bool;
            out->boolean = true;
            return true;
        }
        if (literal("false")) {
            out->kind = JsonValue::Kind::Bool;
            out->boolean = false;
            return true;
        }
        if (literal("null")) {
            out->kind = JsonValue::Kind::Null;
            return true;
        }
        if (c == '-' || (c >= '0' && c <= '9')) {
            std::size_t end = at_;
            if (text_[end] == '-') ++end;
            while (end < text_.size() && text_[end] >= '0' && text_[end] <= '9') ++end;
            if (end < text_.size() && text_[end] == '.') {
                ++end;
                while (end < text_.size() && text_[end] >= '0' && text_[end] <= '9') ++end;
            }
            if (end < text_.size() && (text_[end] == 'e' || text_[end] == 'E')) {
                ++end;
                if (end < text_.size() && (text_[end] == '+' || text_[end] == '-')) ++end;
                while (end < text_.size() && text_[end] >= '0' && text_[end] <= '9') ++end;
            }
            const std::string token = text_.substr(at_, end - at_);
            char* stop = nullptr;
            const double number = std::strtod(token.c_str(), &stop);
            if (stop == nullptr || *stop != '\0') {
                problem_ = "'" + token + "' is not a number";
                return false;
            }
            at_ = end;
            out->kind = JsonValue::Kind::Number;
            out->number = number;
            return true;
        }
        problem_ = "byte " + std::to_string(at_) + " is not the start of a JSON value";
        return false;
    }

    const std::string& text_;
    std::size_t at_ = 0;
    std::string problem_;
};

struct RequestName {
    std::string op;        // 空 = 认不出来（窗口线程会自己具名拒绝它）
    std::string summary;   // 一句人话：脚本的第一行 / 算子名 / 问状态
};

struct PortOutcome {
    bool refused = false;
    int exit_code = 0;
    std::string op;
    //   这条答案**多带的那一块**读数：名字由界面层那一半的声明给出（一条请求答一块），内容是
    //   宿主那条线程现读的一份 JSON 对象。空名字 = 这条答案不带按需块（绝大多数答案如此：那一块
    //   只属于点名问它的那条请求）。
    std::string on_demand_block;
    std::string block_json;
    //   **本宿主服务哪些请求**那一格（只有端口状态那条请求填它）：一列 op 名，取自派发用的那张
    //   同一处表。空 = 这条答案不带这一格（别的控制类回答与普通回答都不带）。
    std::string serves;
    //   算子答案的**数据那一半**（一份 JSON 值，原样嵌进信封，不是引号字符串）。空 = 这条答案不带
    //   它：只有**声明了**带数据的算子（Operator::answer_carries_data）跑出来的答案才带。
    std::string data;
    std::string context = "execute";
    std::string text;
    std::string traceback;
    std::vector<std::string> log;
    std::vector<mmdm::OperatorOutput> outputs;
    std::string refusal;
};

struct PortQueue {
    long long polls = 0;
    long long accepted = 0;
    long long received = 0;
    long long queued = 0;
    long long started = 0;
    long long answers = 0;
    //   控制类请求（kill）由端口线程**自己**答：它们没有进过队列，所以它们既不算 answers
    //   （那是窗口线程组装出来的），也不算 queued。这一格是「绕过队列」这件事的字据。
    long long control_answers = 0;
    //   被 kill 清掉的那些排队请求：每一条各回一句具名拒绝（什么都没做）。
    long long cleared = 0;
    long long delivered = 0;
    long long undelivered = 0;
    //   写不出去的那两条路各有多少条（dropped 里"写不出去"那一类的细分）。
    long long send_errors = 0;
    long long send_zero = 0;
    //   **累计**发现过几条「没人要的」请求 —— 调用方已经关掉它那一半（FIN 读得到），所以没有
    //   人会来读这个答案。它与 dropped（答案写不出去）与 undelivered（连接已经不在了、没人收）各是
    //   各的数：这一格说的是"谁还在等"，那两格说的是"答案去哪了"。
    long long abandoned = 0;
    long long depth = 0;
    long long waited_ms = 0;
    long long waited_polls = 0;
    bool modal_when_read = false;
};

struct RunningRequest {
    bool active = false;
    unsigned long long sequence = 0;
    std::string op;
    std::string summary;
    std::string peer;
    long long started_ms = 0;
    //   这条在跑的请求是不是已经没人要了（调用方走了）。窗口线程取件时从 PendingRequest 带
    //   过来，端口线程按 sequence 找得到它。
    bool abandoned = false;
};

struct ControlFacts {
    bool killed = false;
    std::string killed_op;                     // 杀掉的是哪一条请求（run_script / run_operator / …）
    unsigned long long killed_connection = 0;  // 谁的：那条连接（这个端口没有鉴权，身份就是它）
    std::string killed_peer;                   // 谁的：对端地址
    long long killed_running_ms = 0;           // 它已经跑了多久
    long long cleared = 0;                     // 清掉了几条排队的（每条各回一句具名拒绝）
    //   这一刻窗口线程还在跑的那一条（哪条请求、谁的、跑了多久）。它读的是**同一处** running
    //   （窗口线程取件时置、答完清；kill 也读它）—— 不是新机制，只是把已经在手里的那一格报出来。
    //   running.active 为假 ⇒ control.running 是 null。
    RunningRequest running;
    long long running_ms = 0;                  // 它已经跑了多久（快照那一刻算好的）
    //   **此刻**有几条请求的调用方已经走了（在跑的那条 + 还排着的那几条）。它是"此刻"的
    //   读数，与 queue.abandoned 那个累计数各是各的（kill 清掉它们之后这里回到零、那里不回落）。
    long long abandoned = 0;
};

//   一次「清空队列 + 中断正在跑的那条」的读数：做这件事的是端口线程（**那一处**实现），
//   调用方拿它拼自己那句话（kill 说"杀掉了什么"，退出说"这一台要走了，排队的那几条各回了一句"）。
struct ClearedWork {
    RunningRequest victim;      // 杀掉的那一条（active == false ⇒ 什么都没在跑）
    long long cleared = 0;      // 清掉了几条排队的（每一条都当场各回了一句具名拒绝）
    bool interrupted = false;   // 真的发出了那一次解释器中断（只在解释器里有一段 Python 在跑时才发）
    std::string victim_text;    // 那一条的人读描述（"哪条请求、谁的、跑了多久"一句话）
};

struct Client {
    SOCKET socket = INVALID_SOCKET;
    unsigned long long sequence = 0;   // 这条连接的那一条请求 / 答案的序号
    std::string peer;                  // 对端地址：这个端口没有鉴权，「谁的」就是这条连接
    std::string incoming;
    std::string request;
    bool overflow = false;    // 请求超了上限：还在收（客户端要能把请求发完才读得到答复），但不再攒
    bool saw_eof = false;
    //   对端的 FIN 已经被读到过（它关掉了写的那一半，不会再有人来读这个答案了）。它只影响
    //   读数，不影响这条连接怎么收尾 —— 答案照旧写出去（对端可能还在读）。
    bool abandoned = false;
    bool ready = false;       // 一条完整的请求已经在手里（超限那一条是"该答了"）
    long long ready_ms = 0;
    bool answer_pending = false;   // 已经交给窗口线程（执行或具名拒绝），不许再排一次
    //   那条拒绝的理由是「整条请求没送达」（客户端超时那一档）：它只是**停了下来**，随时可能接着写，
    //   所以这一条连接不按"回完即关"关，见写那一侧的注释与 drain_client()。名额用完（超限）那条
    //   拒绝走在同一种局面里，走的是同一条收尾路。
    bool refused_unfinished = false;
    bool draining = false;         // 发送那一半已经半关（FIN）：只剩把入站读干，读完就关
    bool answered = false;         // 答案已经交回这条连接（回完即关）
    bool dead = false;
    long long last_progress_ms = 0;
    std::string outgoing;
    std::size_t sent = 0;
    long long queued_ms = 0;
};

struct PendingRequest {
    unsigned long long sequence = 0;   // 哪一条连接在等这个答案
    std::string peer;                  // 从哪条连接来（kill 要点名「谁的」）
    std::string text;
    std::string refusal;
    std::string op;                    // 端口线程读请求时认出它是什么（kill 点名要用）
    std::string summary;               // 一句点名它在干什么的话（脚本第一行 / 算子名 / 问状态）
    long long read_ms = 0;             // 端口线程把它读完的那一刻
    long long read_polls = 0;          // 那一刻端口线程的 tick 计数
    long long started_ms = 0;          // 窗口线程把它取出来跑的那一刻（0 = 没跑过）
    long long started_polls = 0;
    //   这条请求的调用方已经走了（FIN 读得到）。它随这条请求**进队列**、也随它被取走去跑
    //   （见 answer_one_request），于是"此刻无主"这条读数在排队与在跑两种状态下都读得到。
    bool abandoned = false;
    bool modal_when_read = false;
};

struct FinishedAnswer {
    unsigned long long sequence = 0;
    std::string body;
};

struct PortCounters {
    long long polls = 0;        // 窗口线程取件流水的次数
    long long served = 0;       // 窗口线程组装过答案的请求数
    long long dropped = 0;      // 没有执行的连接数（超限 / 超时 / 写不出去）
    //   上面那个 dropped 是"写不出去"的**总数**，这两格说的是"是哪一种写不出去"：
    //   send() 报错（非 WSAEWOULDBLOCK，例如内存压力下的 WSAENOBUFS）与 send() 返回 0 字节。
    //   两条都各自 ++dropped，也各自 ++自己那一格 —— 于是总数与细分同时读得出来。
    long long send_errors = 0;
    long long send_zero = 0;
    long long accepted = 0;     // 接受的连接数（端口线程）
    long long received = 0;     // 从线上读完整了的请求数（端口线程）
    long long queued = 0;       // 放进队列等着执行的请求数（端口线程）
    long long polls_wire = 0;   // 端口线程的 tick 计数
    long long started = 0;      // 窗口线程开始跑的请求数
    long long answers = 0;      // 窗口线程组装出来的答案数（执行 + 不执行的具名拒绝）
    long long control_answers = 0;  // 端口线程自己答的控制类请求数（它们**没有**进过队列）
    long long cleared = 0;          // 被 kill 清掉、各回一句具名拒绝的排队请求数
    long long delivered = 0;    // 真的写到一条活着的连接上的答案数
    long long undelivered = 0;  // 连接已经不在了、没能写出去的答案数
    //   累计发现过几条请求的调用方已经走了（FIN）。与 dropped / undelivered 分开：那两格
    //   说的是答案去哪了，这一格说的是还有没有人在等。
    long long abandoned = 0;
};

PortOutcome needs_a_view_refusal(const std::string& op, const std::string& why);
PortOutcome refusal_outcome(const std::string& op, const std::string& context, const std::string& line);
RequestName name_of(const std::string& text);
bool control_request_takes(const std::string& op, const std::string& field);
bool declares_data_answer(const std::string& name);
bool declares_edit_writes(const std::string& name);
bool is_control_request(const RequestName& name, std::string* op);
bool is_one_json_object(const std::string& text);
const ControlPortOpBlock* declared_block_reader(const std::string& block);
const ControlPortOpDecl* declared_on_demand_op(const std::string& op);
const JsonValue* member_of(const JsonValue& object, const std::string& name);
long long now_ms();
std::string control_request_takes_text(const std::string& op);
std::string control_response_json(const PortOutcome& outcome, long long duration_ms, const PortQueue& queue, const ControlFacts& facts, int port);
std::string declared_op_names_text();
std::string peer_name(const sockaddr_in& peer);
std::string response_json(HostView* view, const mmdm::gui::AppSession* session, const PortOutcome& outcome, long long duration_ms, int port, const PortQueue& queue);
std::string served_ops_json();
std::string undeclared_field_refusal(const JsonValue& root);


// ============================ 服务本体 ============================

//   一次执行期间立着的「忙」旗标：跑完（或者抛出去）一定放下来 —— 于是"一次一条"永远不会
//   因为一条请求半路抛异常而永久卡住。
struct BusyFlag {
    bool* flag;
    explicit BusyFlag(bool* target) : flag(target) { *flag = true; }
    ~BusyFlag() { *flag = false; }
};

//   一段「解释器里**真的有一段 Python 在跑**」的旗标：进这一段置起来、出去放下（抛出去也放下）。
//   端口线程读它，只在它为真时才发那一次解释器中断。
struct ScriptRunningFlag {
    std::atomic<bool>* flag;
    explicit ScriptRunningFlag(std::atomic<bool>* target) : flag(target) { flag->store(true); }
    ~ScriptRunningFlag() { flag->store(false); }
};


}  // namespace control_port_detail

using namespace control_port_detail;   // 服务本体与它那几样结构在同一个内部名字空间里

struct ControlPort::Impl {
    // ================= 宿主那条线程那一侧（执行与响应组装） =================
    //   附着在宿主上的**视图**（界面层那一半）：窗口那几样读数、模态、"把会话画出去"、界面层那
    //   两条问法与前端口记录都问它。这个名字仍然叫 window（端口问的就是"那个窗口"这件事），但它
    //   的**类型**是 host.h 里那条不链 Qt 的声明 —— 这个 TU 里没有界面层的窗口类型，也没有一格
    //   Qt 头。
    HostView* window = nullptr;
    //   宿主持有的那一份活会话：核心**不持有**它（宿主持有），这里只借它读会话账、开编辑事务、
    //   以及在 kill 那一刻请它取消那条可协作取消的长活。
    mmdm::gui::AppSession* session = nullptr;
    //   脚本那条路借的那句会话访问：**宿主**给出它（与会话同一刻交进来），核心同样不持有它。
    //   它不是视图那一份 —— 没有视图的宿主上这一个指针照样非空，而"这一段 Python 看得见哪个
    //   会话"因此对两台宿主只有一个答案。
    mmdm::SessionAccess* session_access = nullptr;
    std::unique_ptr<mmdm::ScriptInterpreter> interpreter;   // namespace=reuse 的那一份命名空间
    bool busy = false;              // 一条请求正在这个线程上跑（含它泵起来的嵌套事件循环）
    std::atomic<bool> modal{false}; // 「此刻有没有模态」：窗口线程写，端口线程读
    //   解释器里此刻**真的有一段 Python 在跑**吗：窗口线程写，端口线程读。kill 只在它为真时发
    //   那一次解释器中断 —— 否则那一次中断会落在**下一条**执行上（一次没人按过的打断变成静默
    //   状态，正是本仓在别处反复拒绝的那种失败模式）。
    std::atomic<bool> script_running{false};
    //   可协作取消的长活那一个旗标的持有者（AppSession::request_export_cancel 是任何线程都可以
    //   置的）：端口线程拿到的是这个**指针**，不是窗口那一侧的那些对象 —— 端口线程不碰界面层。
    std::atomic<mmdm::gui::AppSession*> session_for_cancel{nullptr};
    //   验收注入：$MMDM_CONTROL_PORT_SEND_FAULT=error,zero ⇒ 头两次"能放"的 send() 各坏一次
    //   （error 那一枪报 WSAENOBUFS，zero 那一枪报 0 字节）。它是**判据的**开关，不是产品行为：
    //   填一次、之后只由端口线程读。放过的档位立刻从队头走人，所以同一台窗口随后还能正常服务。
    enum class SendFault { Error, Zero };
    std::vector<SendFault> send_faults;

    // ================= 两条线程的交界 =================
    mutable std::mutex mutex;
    std::condition_variable wakeup;      // 端口线程的起床号：停，或者有答案要写出去
    std::condition_variable started_cv;  // start() 在这里等端口线程把监听做完
    std::thread thread;
    bool stop_requested = false;
    bool startup_ready = false;          // 端口线程报到了（成或败都算报到了）
    std::string startup_problem;         // 起不来时那一整句具名拒绝
    std::deque<PendingRequest> queue;      // 端口线程 -> 窗口线程：等着执行的
    std::deque<PendingRequest> refusals;   // 端口线程 -> 窗口线程：只答不执行的
    std::deque<FinishedAnswer> finished;   // 窗口线程 -> 端口线程
    RunningRequest running;                // 窗口线程取件时置、答完清；端口线程读（kill 靠它点名）
    //   一条具名的 quit（控制类请求）之后的两格：
    //     * quit_requested：有人点名要这台宿主退（端口线程置，宿主那条线程读）；
    //     * quit_answered：那封答案**真的写出去**了（或者那条连接已经不在了）—— 宿主那条线程等的
    //       是这一格，因为"回完即关"在收摊那一刻就是"答案还没写完就关"；半截答案不算答完。
    //   quit_sequence 是那条连接（0 = 还没有人点名 quit）：这一格只认它，别的请求不受影响。
    std::atomic<bool> quit_requested{false};
    bool quit_answered = false;
    unsigned long long quit_sequence = 0;
    std::condition_variable quit_cv;       // 宿主那条线程的起床号：那封 quit 答案写完了
    PortCounters counters;
    unsigned long long next_sequence = 1;  // 只由端口线程动

    // ================= 端口线程那一侧 =================
    SOCKET listener = INVALID_SOCKET;
    bool winsock_ready = false;
    std::vector<Client> clients;
    int wanted_port = 0;
    bool listening = false;
    int port = 0;
    std::string address;

    ~Impl() { stop_thread(); }

    void set_non_blocking(SOCKET socket);
    void stop_thread();
    PortQueue readings_of(const PendingRequest& item) const;
    PortQueue wire_readings() const;
    PortQueue killed_wait_readings(const PendingRequest& queued) const;
    void finish(const PendingRequest& item, const PortOutcome& outcome, long long duration_ms);
    void answer_wire_refusals();
    void answer_one_request();
    void drain_once();
    std::string cannot_listen_message(int port_number, const std::string& why) const;
    void publish_startup_failure(const std::string& message);
    bool open_listener();
    void close_all();
    void wire_loop();
    void wire_tick();
    void accept_new();
    void read_clients();
    void read_client(Client& client);
    void drain_client(Client& client);
    void hand_requests_over();
    void notice_abandoned_requests();
    void mark_abandoned(unsigned long long sequence);
    void timeout_clients();
    void collect_answers();
    bool take_injected_send(int* result);
    void write_clients();
    void apply_send_timeout();
    void reap_dead();
    //   此刻还有没有**已经组装好、还没写完**的答案（收摊之前那一遍等的是它；只有端口线程问它）。
    bool nothing_is_going_out() const;
    void mark_the_quit_answer_as_out(unsigned long long sequence);
    void deliver_on_wire(unsigned long long sequence, const std::string& body);
    PortOutcome do_status(const PendingRequest& item);
    //   「清空队列 + 中断正在跑的那条」只有这一处实现：**退出**（quit）与 kill 是同一类语义
    //   （绕开队列、每条排队的请求各回一句具名拒绝、正在跑的那条被中断），所以两条路读的是
    //   同一个函数，不写第二份。why 是那句拒绝里的**原因半句**（谁把它清掉的），由调用方给。
    ClearedWork clear_the_running_one_and_the_queue(const std::string& why, ControlFacts* facts);
    //   quit 也是控制类那一封：它自己多带一块 control（此刻在跑的是哪一条 / 清掉了几条），
    //   与 kill 读的是同一处事实。
    PortOutcome do_quit(const PendingRequest& item, ControlFacts* facts);
    PortOutcome do_kill(const PendingRequest& item, ControlFacts* facts);
    void answer_control_request(const std::string& text, const PendingRequest& item);
    PortOutcome run_request(const std::string& text);
    bool context_of(const JsonValue& root, std::string* context, std::string* problem);
    mmdm::InteractionContext borrow_context(const std::string& operator_name);
    PortOutcome run_operator(const JsonValue& root);
    PortOutcome run_script(const JsonValue& root);
};

}  // namespace mmdm

#endif
