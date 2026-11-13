#pragma once

#include "host_next/python_script.h"
#include "session/app_session.h"
#include "session/session_state_json.h"
#include "operators/registry.h"

#include <functional>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {

namespace host {
class AppSessionHost;
}

namespace gui {

class MainWindow;
class WindowSessionLender;

mmdm::ScriptReport run_builtin_script(const std::string &file_under_the_data_root, mmdm::host::AppSessionHost &host,
                                      WindowSessionLender &binding);

session::AppOutcome run_menu_action(mmdm::host::AppSessionHost &host, WindowSessionLender &binding,
                                    const session::AppAction &row);

struct AskedFile {
    std::string path;
    std::string source;
    bool from_queue = false;
    std::vector<std::string> notes;
};

session::AppOutcome run_the_operator_call(mmdm::host::AppSessionHost &host, WindowSessionLender &binding,
                                          const std::string &name, const mmdm::Params &params,
                                          const std::string &action, const AskedFile *asked = nullptr,
                                          mmdm::CallStatus *status = nullptr);

session::AppOutcome fold_the_answer(const std::string &command, const std::string &action, mmdm::CallStatus status,
                                    const mmdm::OperatorResult &result, const std::string &problem);

bool the_row_is_checkable(const session::AppAction &row);
//  勾选那一格读的是这一行点名的那一格开关：三格在会话状态里，显示开关那四格在显示开关那条读数里。
bool the_row_is_checked(const session::AppState &state, const SwitchCells &display, const session::AppAction &row);
bool the_row_can_act(const session::AppState &state, const session::AppAction &row);
bool the_landing_is_there(const session::AppAction &row);

class WindowSessionLender final : public mmdm::SessionLender {
  public:
    WindowSessionLender(mmdm::host::AppSessionHost &host, std::string surface);

    mmdm::WritingContext &borrow_writing_context(const std::string &operator_name) override;
    //  这一份绑定写下的编辑数据落在宿主那一份会话手里：给的就是它，不在这里另造一个。
    mmdm::LandTheEdit &the_landing_pad() override;
    //  控制台借这一份 access 跑一段代码时，那段代码的前台名仍旧是"console"（跑的是控制台这个前台），
    //  跑完恢复成这一份本来的名字。
    void set_the_borrowed_surface(const std::string &surface) override;
    void restore_the_borrowed_surface() override;
    //  这一段跑在哪一张前台上问：宿主借借条时把这一格落到借条上（"谁在问"那一格）。
    const std::string &the_surface() const { return borrowed_surface_; }

    mmdm::ScriptInterpreter &script_interpreter();

  private:
    mmdm::host::AppSessionHost &host_;
    std::string surface_;
    std::string borrowed_surface_;
    std::unique_ptr<mmdm::ScriptInterpreter> scripts_;
};

bool has_a_real_window();

//  这一跑的那一扇窗口（一跑只有一扇）：界面层在窗口造出来时设、拆掉时清，别处只读这一格。
MainWindow *the_window_of_this_call();
void note_the_window(MainWindow &window);
void forget_the_window(MainWindow &window);

session::HostFacts session_host_facts();

std::string not_implemented_text(const session::AppAction &action);

}
}
