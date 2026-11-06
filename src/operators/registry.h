#pragma once

#include <cstddef>
#include <cstdint>
#include <functional>
#include <map>
#include <memory>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {

namespace session {
struct AppState;
struct AppMorphWeight;
struct AppCameraFraming;
struct AppPose;
struct AppProperties;
struct AppStatus;
struct AppExportProgressReport;
struct AppTimeline;
struct AppAppearance;
struct AppDigest;
struct AppGizmoReading;
struct AppOutcome;
struct RowModel;
}

using Params = std::map<std::string, std::string>;

enum class LogLevel { Info, Ok, Warn, Fail };

std::string log_line(LogLevel level, const std::string &text);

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

struct OperatorOutput {
    std::string role;
    std::string path;
    long long bytes = 0;
    std::string sha256;
};

//  一条算子的答案形状：None = 这条答案没有数据那一半；Text = 那一半是这一条自己写下的文本；
//  其余的是那个类型的答案本身，文本只是它的一个读者。声明与答案读的是同一格。

enum class AnswerShape {
    None,
    Text,
    State,
    RowModel,
    Switches,
    Handles,
    Timeline,
    Properties,
    Status,
    Appearance,
    Digest,
    ExportProgress,
};

//  一条读数答的那几格开关：一格是写它的算子收的那个名字，值只分开关。读者按名字取，取不到就是这一份答案
//  没有答那一格（不是答了"关"）。
struct SwitchCells {
    struct Cell {
        std::string name;
        bool on = false;
    };
    std::vector<Cell> cells;

    bool the_cell(const std::string &name, bool *on) const;
};

//  一条读数交回的答案本身：一个形状，与那个形状的类型（Text 的答案仍然只有 data_json 那一份文本）。
//  文本那一半按需生成：控件只读类型，口只在按名调用那一条路上读文本，于是没有人读的那一份不必存在。
class OperatorAnswer {
  public:
    OperatorAnswer() = default;

    static OperatorAnswer of_state(std::shared_ptr<const session::AppState> state, std::function<std::string()> text) {
        return OperatorAnswer(AnswerShape::State, std::move(state), nullptr, nullptr, nullptr, nullptr, nullptr,
                              nullptr, nullptr, nullptr, nullptr, std::move(text));
    }
    static OperatorAnswer of_row_model(std::shared_ptr<const session::RowModel> rows,
                                       std::function<std::string()> text) {
        return OperatorAnswer(AnswerShape::RowModel, nullptr, std::move(rows), nullptr, nullptr, nullptr, nullptr,
                              nullptr, nullptr, nullptr, nullptr, std::move(text));
    }
    static OperatorAnswer of_switches(std::shared_ptr<const SwitchCells> switches, std::function<std::string()> text) {
        return OperatorAnswer(AnswerShape::Switches, nullptr, nullptr, std::move(switches), nullptr, nullptr, nullptr,
                              nullptr, nullptr, nullptr, nullptr, std::move(text));
    }
    static OperatorAnswer of_handles(std::shared_ptr<const session::AppGizmoReading> handles,
                                     std::function<std::string()> text) {
        return OperatorAnswer(AnswerShape::Handles, nullptr, nullptr, nullptr, std::move(handles), nullptr, nullptr,
                              nullptr, nullptr, nullptr, nullptr, std::move(text));
    }
    static OperatorAnswer of_timeline(std::shared_ptr<const session::AppTimeline> timeline,
                                      std::function<std::string()> text) {
        return OperatorAnswer(AnswerShape::Timeline, nullptr, nullptr, nullptr, nullptr, std::move(timeline), nullptr,
                              nullptr, nullptr, nullptr, nullptr, std::move(text));
    }
    static OperatorAnswer of_properties(std::shared_ptr<const session::AppProperties> properties,
                                        std::function<std::string()> text) {
        return OperatorAnswer(AnswerShape::Properties, nullptr, nullptr, nullptr, nullptr, nullptr,
                              std::move(properties), nullptr, nullptr, nullptr, nullptr, std::move(text));
    }
    static OperatorAnswer of_status(std::shared_ptr<const session::AppStatus> status,
                                    std::function<std::string()> text) {
        return OperatorAnswer(AnswerShape::Status, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr,
                              std::move(status), nullptr, nullptr, nullptr, std::move(text));
    }
    static OperatorAnswer of_appearance(std::shared_ptr<const session::AppAppearance> appearance,
                                        std::function<std::string()> text) {
        return OperatorAnswer(AnswerShape::Appearance, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr,
                              std::move(appearance), nullptr, nullptr, std::move(text));
    }
    static OperatorAnswer of_digest(std::shared_ptr<const session::AppDigest> digest,
                                    std::function<std::string()> text) {
        return OperatorAnswer(AnswerShape::Digest, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr,
                              nullptr, std::move(digest), nullptr, std::move(text));
    }
    static OperatorAnswer of_export_progress(std::shared_ptr<const session::AppExportProgressReport> progress,
                                             std::function<std::string()> text) {
        return OperatorAnswer(AnswerShape::ExportProgress, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr,
                              nullptr, nullptr, nullptr, std::move(progress), std::move(text));
    }

    AnswerShape shape() const { return shape_; }
    //  取法：形状对不上就是空的，调用方按"拿不到"拒绝，不必再解析文本。
    const session::AppState *state() const { return state_.get(); }
    const session::RowModel *row_model() const { return rows_.get(); }
    const SwitchCells *switches() const { return switches_.get(); }
    const session::AppGizmoReading *handles() const { return handles_.get(); }
    const session::AppTimeline *timeline() const { return timeline_.get(); }
    const session::AppProperties *properties() const { return properties_.get(); }
    const session::AppStatus *status() const { return status_.get(); }
    const session::AppAppearance *appearance() const { return appearance_.get(); }
    const session::AppDigest *digest() const { return digest_.get(); }
    const session::AppExportProgressReport *export_progress() const { return export_progress_.get(); }
    //  这条答案的文本读者：谁要文本谁读它，口不替别人写。第一次读它才生成那一份，之后读的是同一份。
    //  没有类型时是空的。
    const std::string &text() const {
        if (!text_written_) {
            if (text_)
                text_body_ = text_();
            text_written_ = true;
        }
        return text_body_;
    }
    bool typed() const { return shape_ != AnswerShape::None; }

  private:
    OperatorAnswer(AnswerShape the_shape, std::shared_ptr<const session::AppState> state,
                   std::shared_ptr<const session::RowModel> rows, std::shared_ptr<const SwitchCells> switches,
                   std::shared_ptr<const session::AppGizmoReading> handles,
                   std::shared_ptr<const session::AppTimeline> timeline,
                   std::shared_ptr<const session::AppProperties> properties,
                   std::shared_ptr<const session::AppStatus> status,
                   std::shared_ptr<const session::AppAppearance> appearance,
                   std::shared_ptr<const session::AppDigest> digest,
                   std::shared_ptr<const session::AppExportProgressReport> export_progress,
                   std::function<std::string()> text)
        : shape_(the_shape), state_(std::move(state)), rows_(std::move(rows)), switches_(std::move(switches)),
          handles_(std::move(handles)), timeline_(std::move(timeline)), properties_(std::move(properties)),
          status_(std::move(status)), appearance_(std::move(appearance)), digest_(std::move(digest)),
          export_progress_(std::move(export_progress)), text_(std::move(text)) {}

    AnswerShape shape_ = AnswerShape::None;
    std::shared_ptr<const session::AppState> state_;
    std::shared_ptr<const session::RowModel> rows_;
    std::shared_ptr<const SwitchCells> switches_;
    std::shared_ptr<const session::AppGizmoReading> handles_;
    std::shared_ptr<const session::AppTimeline> timeline_;
    std::shared_ptr<const session::AppProperties> properties_;
    std::shared_ptr<const session::AppStatus> status_;
    std::shared_ptr<const session::AppAppearance> appearance_;
    std::shared_ptr<const session::AppDigest> digest_;
    std::shared_ptr<const session::AppExportProgressReport> export_progress_;
    std::function<std::string()> text_;
    mutable std::string text_body_;
    mutable bool text_written_ = false;
};

struct OperatorResult {
    bool ok = true;
    std::vector<std::string> log;
    std::vector<OperatorOutput> outputs;
    bool changed_edit_data = false;
    //  答案那一格；文本那一格（data_json）是它交出来的那一份，没有类型的答案仍然是这一条自己写下的文本。
    OperatorAnswer answer;
    std::string data_json;
    bool refused = false;
    std::string refusal;
    //  这一次调用在会话上留下的那几格（自己写下的话、点过的路径、挪过的相机、写回的那一笔）：造答案的那一处
    //  把会话动作交出来的那一份挂在这里，读者不必再回去翻会话。没有记录的动作（纯读数）这里是空的。
    std::shared_ptr<const session::AppOutcome> record;

    void refuse(const std::string &why);
};

struct ReadingContext;
struct InteractionContext;
struct BoneSelection;
struct Session;
class OperatorDoor;

//  借条的出借方：一次调用从这里借一张借条（口只认这一格）。借出去的那一份只在这一次调用里成立。
class SessionAccess {
  public:
    virtual ~SessionAccess() = default;

    //  借条只能从会话借出来：借出那一方手上才有构造它的那一格，于是这一条一定带着会话。
    virtual InteractionContext &borrow_interaction_context(const std::string &operator_name) = 0;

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

enum class CallStatus {
    Ran,
    UnknownOperator,
    InvalidParams,
    FlagScopeRefused,
    ContextRefused,
};

struct OperatorDeclaration {
    OperatorDeclaration(AnswerShape the_answer_shape, OperatorVisibility the_visibility)
        : answer_shape(the_answer_shape), visibility(the_visibility) {}

    AnswerShape answer_shape;
    OperatorVisibility visibility;
};

struct Operator {
    Operator(std::string op_name, OperatorDeclaration the_declaration)
        : name(std::move(op_name)), declaration(the_declaration) {}

    std::string name;
    std::string summary;
    std::vector<OperatorParam> params;

    OperatorDeclaration declaration;

    std::function<std::string(const Params &)> rules_of_the_call;
    std::function<std::string(const Params &, const InteractionContext &)> rules_of_the_context;

    //  一条算子的两半各收一份不同形状的借条：只读的那一半收得到只读视图，改会话的那一半才收得到
    //  可写场景与撤销栈。两半的函数类型不同，所以"只读算子里写场景"在赋这一格的时候就编译不过。
    //  这一格没有缺省值：一条算子带着哪一半，它就是哪一种。
    void set_reads(std::function<OperatorResult(const Params &, ReadingContext &)> the_reading_half) {
        reads_ = std::move(the_reading_half);
    }
    void set_does(std::function<OperatorResult(const Params &, InteractionContext &)> the_writing_half) {
        does_ = std::move(the_writing_half);
    }

    bool readonly() const { return !does_; }
    bool has_an_invoke_answer() const { return reads_ || does_; }
    bool has_a_reading_half() const { return static_cast<bool>(reads_); }
    bool has_a_writing_half() const { return static_cast<bool>(does_); }

  private:
    //  执行这两半的只有口：声明谁都能写，能调用的只有这一处。
    friend class OperatorDoor;

    std::function<OperatorResult(const Params &, ReadingContext &)> reads_;
    std::function<OperatorResult(const Params &, InteractionContext &)> does_;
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

std::string missing_interface_layer_reason(const std::string &what);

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
    bool readonly = true;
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
    //  这一层最外层作用域是一次调用（不是一段脚本）。
    bool it_was_one_call = false;
    //  这一段里跑过一条带着写那一半的算子。
    bool a_writing_half_ran = false;
    //  这一段里有人自报改过编辑数据。
    bool session_written = false;
    long long session_generation_before = 0;
    long long session_generation_after = 0;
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
        explicit ScriptAccess(SessionAccess &access);
        ~ScriptAccess();
        ScriptAccess(const ScriptAccess &) = delete;
        ScriptAccess &operator=(const ScriptAccess &) = delete;
    };

    //  一段脚本也是一个最外层作用域（与一次调用同一格）：构造里开、析构里收，跑完仍旧收敛一次。
    class ScriptScope : public ScriptAccess {
      public:
        ScriptScope(Session &session, SessionAccess &access);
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
    bool session_written() const { return the_scope_.session_written; }
    //  这一次调用是谁在问：最近一层说得出的那条调用在借条上写的名字；没有作用域开着时是空的。
    const std::string &the_surface_of_this_call() const;
    //  这一段脚本跑在哪一份绑定上：这一段里叫名字的那一处从这里拿借条。
    SessionAccess *the_access_of_this_script() const;
    //  这一次最外层作用域的号：会话记下它那两份记录属于哪一次调用时读的就是这一格（0 = 没有作用域开着）。
    long long the_scope_of_this_call() const { return depth_ > 0 ? the_scope_number_ : 0; }

    //  这一次调用的那一份已经被取走了：口不认识那一份是什么，只保证一次调用恰好一份。没有作用域开着时
    //  它读作"没被取走" —— 常驻拍与变尺寸那两条路每次都要装一张新的，它们不属于任何一次调用。
    bool the_one_of_this_call_is_taken() const { return depth_ > 0 && the_one_is_taken_; }
    void note_the_one_of_this_call_is_taken();

    //  一次调用只有一条路：借了会话的那一条（借条只能从会话借出来，于是它一定在）。
    CallStatus call(const std::string &name, const Params &params, OperatorResult &out, InteractionContext &context,
                    std::string *problem = nullptr);

  private:
    OperatorDoor() = default;
    OperatorDoor(const OperatorDoor &) = delete;
    OperatorDoor &operator=(const OperatorDoor &) = delete;

    CallStatus run_the_call(const std::string &name, const Params &params, OperatorResult &out,
                            InteractionContext &context, const Operator *&the_operator);
    void open_the_scope(Session &session, const std::string &surface, bool it_is_a_call);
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
    std::vector<SessionAccess *> accesses_;
    Session *the_session_of_this_scope_ = nullptr;
    //  说给监听者的事情正跑到第几层（监听者里再进口的那一次摞在它上面）。
    int a_listener_is_running_ = 0;
    OperatorScopeReport the_scope_;
    bool the_one_is_taken_ = false;
};

InteractionContext context_copy_at_frame(const InteractionContext &base, std::int32_t frame);
InteractionContext context_copy_with_selection(const InteractionContext &base, const BoneSelection &selection);

}
