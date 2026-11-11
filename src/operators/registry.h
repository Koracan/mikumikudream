#pragma once

#include "core/edit_data.h"
#include "core/edit_delta.h"
#include "core/__TO_REMOVE_operator_call.h"
#include "operators/operator_call.h"

#include <cstddef>
#include <cstdint>
#include <functional>
#include <type_traits>
#include <map>
#include <memory>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {

enum class ParamType {
    Text,
    Integer,
    Number,
    Switch,
    Integers,
    Numbers,
};

const char *param_type_name(ParamType type);

enum class NativeValueKind { Text, ReservedNone, WholeNumber, Number, Switch, NumberList, Other };

std::string param_native_problem(const std::string &operator_name, const std::string &param_name, ParamType type,
                                 NativeValueKind kind, const std::string &what);

std::string param_text_problem(const std::string &operator_name, const std::string &param_name, ParamType type,
                               const std::string &value);

std::string param_integer(const Params &params, const std::string &operator_name, const std::string &param_name,
                          int *out);
std::string param_number(const Params &params, const std::string &operator_name, const std::string &param_name,
                         double *out);
std::string param_text(const Params &params, const std::string &param_name);
//   这一格写没写：没写与写了一个空值不是一回事（写了空值也算点名，认不出就按名拒绝）。
bool param_named(const Params &params, const std::string &param_name);

std::string one_line(const std::string &text);

struct OperatorParam {
    OperatorParam(std::string param_name, bool param_required, std::string param_help, std::string param_values,
                  ParamType param_type, bool param_repeatable = false)
        : name(std::move(param_name)), required(param_required), help(std::move(param_help)),
          values(std::move(param_values)), type(param_type), repeatable(param_repeatable) {}

    std::string name;
    bool required = false;
    std::string help;
    std::string values;
    ParamType type;
    bool repeatable = false;
};

//  借条的出借方：一次调用从这里借一张借条（口只认这一格）。借出去的那一份只在这一次调用里成立。
class SessionLender {
  public:
    virtual ~SessionLender() = default;

    //  借条只能从会话借出来：借出那一方手上才有构造它的那一格，于是这一条一定带着会话。它借的是可写的那一份
    //  ——不写输入的调用由注册处只把只读的那一半交给实现，与这一格借出什么无关。
    virtual WritingContext &borrow_writing_context(const std::string &operator_name) = 0;

    //  这一份绑定写下的编辑数据落在哪儿：由持有会话的那一方给，借出的这一方不自己造一个。
    virtual LandTheEdit &the_landing_pad() = 0;

    //  借出去那一份 context 的前台名（"谁在问"那一格）。默认由借出的那一方自己定；控制台借外层
    //  那一份跑一段代码时临时改成"console"，跑完恢复 —— 只有那一段代码用得上这两格。
    virtual void set_the_borrowed_surface(const std::string &) {}
    virtual void restore_the_borrowed_surface() {}
};

enum class OperatorVisibility { Visible, Internal };

//  不限定作用域：别的翻译单元把它存进 int 那一格（那一半今天没有类型），而这一条要的是反方向不成立
//  —— int 变不回 ExitCode，于是前端的返回路径写不出一个手写的数字。
enum ExitCode : int {
    kExitJudgedYes = 0,
    kExitJudgedNo = 1,
    kExitRefused = 2,
    kExitNoEntry = 3,
};

//  报告里印的那一格：空集、只写视图、写编辑数据、两样都写、写编辑史。
std::string writes_text(const Writes &writes);

struct OperatorDeclaration {
    OperatorDeclaration(AnswerShape the_answer_shape, OperatorVisibility the_visibility, Writes the_writes)
        : answer_shape(the_answer_shape), visibility(the_visibility), writes(the_writes) {}

    AnswerShape answer_shape;
    OperatorVisibility visibility;
    Writes writes;
};

struct Operator {
    Operator(std::string op_name, OperatorDeclaration the_declaration)
        : name(std::move(op_name)), declaration(the_declaration) {}

    std::string name;
    std::string summary;
    std::vector<OperatorParam> params;

    OperatorDeclaration declaration;

    std::function<std::string(const Params &)> rules_of_the_call;
    //  这一次调用的前置拒绝：它在实现之前跑，读到的就是这一次调用读得到的那一份，写不到任何输入。
    //  它是一条独立的结局（ContextRefused），不是实现自己开口说的一句拒绝。
    std::function<std::string(const Params &, const ReadingContext &)> refuses;

    //  一条实现，收的是哪一种上下文由它自己的签名说：写了一句都不写的那一条收只读的那一份，那个类型里
    //  没有一条通往可写输入的路径，于是"在一次不写输入的调用里写输入"在赋这一格的时候就编译不过。
    //  收可写那一份的那一条由写门唯一落地。
    template <typename Implementation> void set_the_implementation(Implementation the_implementation) {
        if constexpr (std::is_invocable_v<Implementation &, const Params &, WritingContext &>) {
            //  会写的那一条：它自己说它要可写的那一份，于是它拿到的是整张借条。
            implementation_ = std::move(the_implementation);
        } else {
            //  不写的那一条：注册处把只读的那一半递过去，它手上没有一条通往可写输入的路。
            implementation_ = [run = std::move(the_implementation)](const Params &params, WritingContext &context) {
                return run(params, context.read);
            };
        }
    }

    bool has_an_invoke_answer() const { return static_cast<bool>(implementation_); }

  private:
    //  执行它的只有口：声明谁都能写，能调用的只有这一处。
    friend class OperatorDoor;

    std::function<OperatorResult(const Params &, WritingContext &)> implementation_;
};

class Registry {
  public:
    static Registry &instance();

    bool add(const Operator &op);
    const Operator *find(const std::string &name) const;
    std::vector<std::string> names() const;

  private:
    std::map<std::string, Operator> ops_;
};

bool add_operator(const Operator &op);

std::string validate_params(const Operator &op, const Params &params);

std::string not_one_json_object_refusal(const std::string &what);

ExitCode exit_code_judged(bool judged_ok);
ExitCode exit_code_refused();
ExitCode exit_code_no_entry();

ExitCode exit_code_for(CallStatus status, const OperatorResult &answer);

int exit_status(ExitCode code);

const char *call_status_name(CallStatus status);
const std::vector<CallStatus> &call_status_values();

struct ExitCodeDecl {
    std::string name;
    int code;
    std::string outcomes;
    std::string meaning;
};
const std::vector<ExitCodeDecl> &exit_code_decls();

struct RefusalDecl {
    std::string outcome;
    int exit_code;
};
const std::vector<RefusalDecl> &refusal_decls();

//  一次调用的副本：判词落定之后才有，只读。判词就是 answer 里那一份（拒绝的那一句，或者答案自己写下的那一行），
//  这里不另抄一份。
struct OperatorCallEvent {
    std::string name;
    Params params;
    //  这一次调用声明的可写面：空集就是一份输入都不写。
    Writes writes;
    int depth = 0;
    CallStatus status = CallStatus::Ran;
    OperatorResult answer;
    double elapsed_ms = 0.0;
    long long session_generation_before = 0;
    long long session_generation_after = 0;
};

//  一次最外层作用域收尾的副本。
struct OperatorScopeReport {
    long long calls = 0;
    int deepest = 0;
    //  这一层作用域里最后一条声明写编辑数据的调用叫什么：收尾那一次检查点压出来的那一格就是它的名字。
    std::string last_write;
    //  这一层最外层作用域是一次调用（不是一段脚本）。
    bool it_was_one_call = false;
};

//  监听者只在口上读，不能否决。注册与注销跟着它自己的作用域走（构造里来、析构里走），同一个线程里，
//  口不加锁；回调里再进口是合法的，那一次调用也照常说给它听。口按注册的先后说：先注册的先听见。
class OperatorCallListener {
  public:
    virtual ~OperatorCallListener() = default;
    virtual void note_the_call(const OperatorCallEvent &the_call) = 0;
    virtual void note_the_scope_closed(const OperatorScopeReport &the_scope) {}
};

//  口：执行算子实现的唯一地方，也是"一次调用正开着"这件事的唯一出处。
class OperatorDoor {
  public:
    //  这一段跑在哪一份绑定上：这一段里按名字调的那几条从这里拿借条。口不认识这一份是什么，只保证这一段里
    //  拿得到；一段跑里可以再套一段（控制台那一段跑在别人那一层里），放掉时回到外面那一份。
    class ScriptAccess {
      public:
        explicit ScriptAccess(SessionLender &lender);
        ~ScriptAccess();
        ScriptAccess(const ScriptAccess &) = delete;
        ScriptAccess &operator=(const ScriptAccess &) = delete;
    };

    //  一段脚本也是一个最外层作用域（与一次调用同一格）：构造里开、析构里收，跑完仍旧收敛一次。
    //  开它的地方只认识借条源，不认识会话：这一段跑在哪一份上由借条源说。
    class ScriptScope : public ScriptAccess {
      public:
        explicit ScriptScope(SessionLender &lender);
        ~ScriptScope();
        ScriptScope(const ScriptScope &) = delete;
        ScriptScope &operator=(const ScriptScope &) = delete;
    };

    static OperatorDoor &instance();

    //  这两格只回答"表收了没有 / 放掉没有"：同一个监听者来第二次、或者一个回调正跑着的时候来，都是 false，
    //  表一个字节不动（回调里改这张表就是"在监听者里再进监听者"那条路）。
    bool listen(OperatorCallListener &listener);
    bool stop_listening(OperatorCallListener &listener);

    int depth() const { return depth_; }
    //  这一次调用是谁在问：最近一层说得出的那条调用在借条上写的名字；没有作用域开着时是空的。
    const std::string &the_surface_of_this_call() const;
    //  这一段脚本跑在哪一份绑定上：这一段里叫名字的那一处从这里拿借条。
    SessionLender *the_lender_of_this_script() const;
    //  这一次最外层作用域的号：会话记下它那两份记录属于哪一次调用时读的就是这一格（0 = 没有作用域开着）。
    long long the_scope_of_this_call() const { return depth_ > 0 ? the_scope_number_ : 0; }

    //  一次调用只有一条路：借了会话的那一条（借条只能从会话借出来，于是它一定在）。
    CallStatus call(const std::string &name, const Params &params, OperatorResult &out, WritingContext &context,
                    LandTheEdit &landing, std::string *problem = nullptr);

  private:
    OperatorDoor() = default;
    OperatorDoor(const OperatorDoor &) = delete;
    OperatorDoor &operator=(const OperatorDoor &) = delete;

    CallStatus run_the_call(const std::string &name, const Params &params, OperatorResult &out, WritingContext &context,
                            LandTheEdit &landing, const Operator *&the_operator);
    void open_the_scope(const std::string &surface, bool it_is_a_call);
    void shut_the_scope(bool tell_the_listeners);
    void say_the_call(const OperatorCallEvent &the_call);
    void say_the_scope_closed(const OperatorScopeReport &the_scope);

    std::vector<OperatorCallListener *> listeners_;
    int depth_ = 0;
    long long the_scope_number_ = 0;
    //  这一层最外层作用域开在口的那一层（作用域自己那几条调用的深度由它算出来）。
    int the_depth_of_the_scope_ = 0;
    //  每一层作用域各自记下借条上写的名字（一段脚本那一层没有借条，是空的）。
    std::vector<std::string> surfaces_;
    //  这一段跑在哪一份绑定上，按开着的先后摞起来：最里面那一段是这一段脚本。
    std::vector<SessionLender *> lenders_;
    //  说给监听者的事情正跑到第几层（监听者里再进口的那一次摞在它上面）。
    int a_listener_is_running_ = 0;
    OperatorScopeReport the_scope_;
};

}
