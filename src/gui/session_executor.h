#pragma once

#include "cli/embedded_python.h"
#include "session/app_session.h"
#include "session/session_borrow.h"
#include "session/session_state_json.h"
#include "operators/registry.h"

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

extern const char* const kSaveProjectScriptName;

const std::vector<BuiltinScriptDecl>& builtin_scripts();
const BuiltinScriptDecl* find_builtin_script(const std::string& name);

mmdm::ScriptReport run_builtin_script(const std::string& name, WindowSessionAccess& binding);

AppOutcome run_menu_action(AppSession& session, WindowSessionAccess& binding, const AppAction& row);

struct AskedFile {
    std::string path;
    std::string source;
    bool from_queue = false;
    std::vector<std::string> notes;
};

AppOutcome run_the_operator_call(AppSession& session, WindowSessionAccess& binding,
                                 const std::string& name, const mmdm::Params& params,
                                 const std::string& action, const AskedFile* asked = nullptr,
                                 mmdm::CallStatus* status = nullptr);

AppOutcome fold_the_answer(AppSession& session, const std::string& command, const std::string& action,
                          mmdm::CallStatus status, const mmdm::OperatorResult& result,
                          const std::string& problem);

bool the_row_is_checkable(const AppAction& row);
bool the_row_is_checked(AppSession& session, const AppAction& row);
bool the_landing_is_there(const AppAction& row);

bool names_the_appearance(const std::string& name);

class WindowSessionAccess final : public mmdm::SessionAccess, public mmdm::HostMarker {
public:
    WindowSessionAccess(AppSession* session, MainWindow* window, bool real_window, std::string surface);

    std::vector<std::string> session_account() const override;
    void the_script_named(const std::string& operator_name) override;
    void borrow_interaction_context(const std::string& operator_name,
                                    mmdm::InteractionContext* context) override;
    mmdm::CallStatus run_the_operator(const std::string& operator_name, const mmdm::Params& params,
                                      mmdm::OperatorResult& out, std::string* problem) override;

    mmdm::UiAskAnswer ask_choice(const std::string& question,
                                 const std::vector<std::string>& options) override;
    mmdm::UiAskAnswer ask_path(const std::string& kind) override;

    MainWindow* the_window() const { return real_window_ ? window_ : nullptr; }
    mmdm::HostMarker* as_a_host_marker() {
        return real_window_ ? static_cast<mmdm::HostMarker*>(this) : nullptr;
    }
    void the_naming_is_paid() { named_the_appearance_ = false; }
    bool take_the_naming();

    AppOutcome note(const std::string& code, const mmdm::ScriptReport& report);

    mmdm::ScriptInterpreter& script_interpreter();

private:
    MainWindow* window_ = nullptr;
    bool real_window_ = false;
    AppSession* session_ = nullptr;
    std::string surface_;
    SessionBorrow borrow_;
    bool named_the_appearance_ = false;
    std::unique_ptr<mmdm::ScriptInterpreter> scripts_;
};

bool has_a_real_window();

HostFacts session_host_facts();

std::string not_implemented_text(const AppAction& action);

}
}
