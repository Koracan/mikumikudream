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

session::AppOutcome run_menu_action(session::AppSession &session, WindowSessionAccess &binding,
                                    const session::AppAction &row);

struct AskedFile {
    std::string path;
    std::string source;
    bool from_queue = false;
    std::vector<std::string> notes;
};

session::AppOutcome run_the_operator_call(session::AppSession &session, WindowSessionAccess &binding,
                                          const std::string &name, const mmdm::Params &params,
                                          const std::string &action, const AskedFile *asked = nullptr,
                                          mmdm::CallStatus *status = nullptr);

session::AppOutcome fold_the_answer(session::AppSession &session, const std::string &command, const std::string &action,
                                    mmdm::CallStatus status, const mmdm::OperatorResult &result,
                                    const std::string &problem);

//   What a View menu row asks for: the session's own cell, turned around. The row names the cell and the
//   operator only ever says the target, so this is the one place the turn lives.
std::string the_switched_panel(const session::AppSession &session, const std::string &panel);
std::string the_switched_physics(session::AppSession &session);

bool the_row_is_checkable(const session::AppAction &row);
//  勾选那一格读的是这一行点名的那一格开关：三格在会话状态里，显示开关那四格在显示开关那条读数里。
bool the_row_is_checked(const session::AppState &state, const SwitchCells &display, const session::AppAction &row);
//  右键菜单那一处还拿着会话（它那一半仍读结构视图的行）：它读的是同两份答案，判断只有上面那一处。
bool the_row_is_checked(session::AppSession &session, const session::AppAction &row);
bool the_row_can_act(const session::AppState &state, const session::AppAction &row);
bool the_landing_is_there(const session::AppAction &row);

class WindowSessionAccess final : public mmdm::SessionAccess {
  public:
    WindowSessionAccess(session::AppSession &session, session::FileDialogAnswers &answers, MainWindow *window,
                        bool real_window, std::string surface);

    mmdm::InteractionContext &borrow_interaction_context(const std::string &operator_name) override;
    //  控制台借这一份 access 跑一段代码时，那段代码的前台名仍旧是"console"（跑的是控制台这个前台），
    //  跑完恢复成这一份本来的名字。
    void set_the_borrowed_surface(const std::string &surface) override;
    void restore_the_borrowed_surface() override;
    //  这一份 access 借的是哪一份会话：一段脚本的最外层作用域要落在它上面（口只认会话）。
    mmdm::Session &the_session() { return session_; }

    mmdm::UiAskAnswer ask_choice(const std::string &question, const std::vector<std::string> &options) override;
    session::FileDialogAnswers &file_dialog_answers() { return answers_; }

    MainWindow *the_window() const { return real_window_ ? window_ : nullptr; }
    session::AppOutcome note(const std::string &code, const mmdm::ScriptReport &report);

    mmdm::ScriptInterpreter &script_interpreter();

  private:
    MainWindow *window_ = nullptr;
    bool real_window_ = false;
    session::AppSession &session_;
    session::FileDialogAnswers &answers_;
    std::string surface_;
    session::SessionBorrow borrow_;
    std::unique_ptr<mmdm::ScriptInterpreter> scripts_;
};

bool has_a_real_window();

//  这一次调用是哪一张前台在问：口记着借条交出的那个名字，界面层从那一格认。
//  只在一条调用跑着的时候成立，而且还要这一跑真有一扇窗口。
MainWindow *the_window_of_this_call();
void note_the_window(MainWindow &window);
void forget_the_window(MainWindow &window);

session::HostFacts session_host_facts();

std::string not_implemented_text(const session::AppAction &action);

}
}
