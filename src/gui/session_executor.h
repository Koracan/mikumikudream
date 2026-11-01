#pragma once

#include "cli/embedded_python.h"
#include "session/app_session.h"
#include "session/session_borrow.h"
#include "session/session_state_json.h"
#include "operators/registry.h"

#include <functional>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {

class MainWindow;
class WindowSessionAccess;

struct BuiltinScriptDecl {
    std::string name;
    OperatorVisibility visibility = OperatorVisibility::Visible;
    std::string doc;
    std::string source;
};

extern const char *const kSaveProjectScriptName;
extern const char *const kAddModelScriptName;

const std::vector<BuiltinScriptDecl> &builtin_scripts();
const BuiltinScriptDecl *find_builtin_script(const std::string &name);

mmdm::ScriptReport run_builtin_script(const std::string &name, WindowSessionAccess &binding);

AppOutcome run_menu_action(AppSession &session, WindowSessionAccess &binding, const AppAction &row);

struct AskedFile {
    std::string path;
    std::string source;
    bool from_queue = false;
    std::vector<std::string> notes;
};

AppOutcome run_the_operator_call(AppSession &session, WindowSessionAccess &binding, const std::string &name,
                                 const mmdm::Params &params, const std::string &action,
                                 const AskedFile *asked = nullptr, mmdm::CallStatus *status = nullptr);

AppOutcome fold_the_answer(AppSession &session, const std::string &command, const std::string &action,
                           mmdm::CallStatus status, const mmdm::OperatorResult &result, const std::string &problem);

bool the_row_is_checkable(const AppAction &row);
bool the_row_is_checked(AppSession &session, const AppAction &row);
bool the_landing_is_there(const AppAction &row);

//  一次最外层调用的观测（探针是它唯一的读者）：这一格交出的是窗口那一处调用点自己量的东西 —— 算子名与参数
//  （输入怎么写的，用来拼那一步的标签）、判词之后的答案、这一次调用落的会话账 / 前台记录行数（以及调用之前的
//  行数，好让读的人与"调用前后各数一次"用同一份算术）、耗时。
struct WindowCallObservation {
    std::string operator_name;
    mmdm::Params params;
    mmdm::CallStatus status = mmdm::CallStatus::Ran;
    mmdm::OperatorResult result;
    std::string problem;
    std::size_t account_before = 0;
    std::size_t record_before = 0;
    //  这一次调用之前的两份记录的世代号（携带证据 / 写回）：读的人照 run_the_operator_call 的规矩只抄变了的那一份。
    long long carried_generation_before = 0;
    std::size_t write_back_generation_before = 0;
    long long account_lines = 0;
    long long record_lines = 0;
    long long op_ms = 0;
    //  这一次最外层调用把不把内层那条命令的答案交出来（点一行 / 按一个菜单项 / 按一个键那几族都是这样收尾的）：读的人据此读内层那一份。
    bool the_inner_answer_landed = false;
};

using WindowCallObserver = std::function<void(const WindowCallObservation &)>;
//  最外层调用**开始**的那一拍（观察口是同一次调用的收尾）：要量"这一次调用期间"的读数（进度那几格里
//  的事件时刻）得有一个与它同源的零点，而收尾那一拍已经晚了一步。
using WindowCallPrepare = std::function<void(const std::string &operator_name)>;

class WindowSessionAccess final : public mmdm::SessionAccess, public mmdm::HostMarker {
  public:
    WindowSessionAccess(AppSession *session, MainWindow *window, bool real_window, std::string surface);

    std::vector<std::string> session_account() const override;
    void borrow_interaction_context(const std::string &operator_name, mmdm::InteractionContext *context) override;
    //  控制台借这一份 access 跑一段代码时，那段代码的前台名仍旧是"console"（跑的是控制台这个前台），
    //  跑完恢复成这一份本来的名字。
    void set_the_borrowed_surface(const std::string &surface) override;
    void restore_the_borrowed_surface() override;
    mmdm::CallStatus run_the_operator(const std::string &operator_name, const mmdm::Params &params,
                                      mmdm::OperatorResult &out, std::string *problem) override;
    //  一次最外层作用域（一条算子调用、一段脚本）的开始与结束。深度记账在 begin 里；"最外层"只在 end 那一处
    //  判一次（深度回到零、而且这一次真的做了事 → 窗口跟上一次），所以一条算子与一段脚本走同一处决定。
    unsigned begin_a_scope(bool it_is_a_call) override;
    void end_a_scope(unsigned the_depth_it_took, bool it_did_something) override;
    void begin_an_edit_gesture(const std::string &operator_name) override;
    void end_an_edit_gesture() override;

    mmdm::UiAskAnswer ask_choice(const std::string &question, const std::vector<std::string> &options) override;
    mmdm::UiAskAnswer ask_path(const std::string &kind) override;

    MainWindow *the_window() const { return real_window_ ? window_ : nullptr; }
    //  这一场调用动的那扇窗口本身：与平台插件是不是 offscreen 无关（窗口探针就是 headless 点行、按键、
    //  跑控制台的，活控件读数读的也是这棵树而不是像素）。"有没有真的窗口"是另一个问题，文件对话框、
    //  RHI 与真上传账都问 has_a_real_window()。
    MainWindow *the_window_object() const { return window_; }
    //  宿主标记说的是"哪一张前台在问"，不是"那张前台有没有真窗口"：于是 headless 那一次调用也带得动
    //  窗口自己的东西，"要真的窗口"由用到它那几位自己问 has_a_real_window()。
    mmdm::HostMarker *as_a_host_marker() { return static_cast<mmdm::HostMarker *>(this); }
    //  上一次 run_the_operator 的答案是不是"一次调用一行账"那条判词给的：界面层那八条算子要分清
    //  "内层那条命令自己拒了"（答案是内层那一份）与"这一整次调用违规被拒"（答案不是内层那一份）。
    bool the_answer_was_the_one_line_verdict() const { return the_answer_was_the_verdict_; }

    AppOutcome note(const std::string &code, const mmdm::ScriptReport &report);

    mmdm::ScriptInterpreter &script_interpreter();

    //  观察口只有一个，接在"最外层、判词与同步缝之后"：所以读的人看到的是这一整次调用最终交出去的答案，
    //  而控件已经跟上。它不许改答案（回调拿的是副本）。
    void set_call_observer(WindowCallObserver observer);
    //  同一次调用的开始那一拍：只有最外层会响，与观察口同一个"最外层"判定。
    void set_call_prepare(WindowCallPrepare prepare);

  private:
    MainWindow *window_ = nullptr;
    bool real_window_ = false;
    AppSession *session_ = nullptr;
    std::string surface_;
    SessionBorrow borrow_;
    unsigned calls_in_flight_ = 0;
    bool the_answer_was_the_verdict_ = false;
    long long lines_landed_by_the_calls_it_made_ = 0;
    WindowCallObserver call_observer_;
    WindowCallPrepare call_prepare_;
    std::unique_ptr<mmdm::ScriptInterpreter> scripts_;
    std::unique_ptr<mmdm::gui::EditGesture> gesture_;
};

bool has_a_real_window();

HostFacts session_host_facts();

std::string not_implemented_text(const AppAction &action);

}
}
