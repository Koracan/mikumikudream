#pragma once

struct PyConfig;
typedef struct PyConfig PyConfig;
struct _object;
typedef struct _object PyObject;

#include <memory>
#include <ostream>
#include <string>
#include <utility>
#include <vector>

#include "operators/door.h"
#include "runtime/runtime_home.h"

namespace mmdm {

//   The one module this version embeds, and the one name it answers for: which entries that module has, and which
//   refusals it raises, is this layer's table, because a script rides on a host here and the door it calls is the one
//   its scope opened on that host.
const char *python_module_name();

//   One gesture, one syntax, in both front ends: 'python <script.py|-> [-- args...]'. The words after the first are
//   the script's own, and the '--' is how a caller says so — an argument that comes before it is refused by name instead
//   of being taken for a second path. '-' is the whole script on the standard input, read by run_python_script; it is a
//   path like any other here, so one parse answers both. The parsing is here because the two front ends must refuse the
//   same line.
struct ScriptArguments {
    std::string script;
    std::vector<std::string> script_args;
    std::string problem;
};
ScriptArguments script_this_line_names(const std::vector<std::string> &args);

//   One script file, or '-' for the bytes on the standard input: the rc is the exit code the run ends on, a failure
//   names '<stdin>' when the script came from there, and sys.argv[0] is the word the caller wrote.
int run_python_script(const std::string &script_path, const std::vector<std::string> &script_args);

std::string prepare_python_config(PyConfig *config, const PythonRuntime &runtime);

int print_python_info(std::ostream &out, std::ostream &err);

class PythonHost {
  public:
    PythonHost();
    ~PythonHost();
    PythonHost(const PythonHost &) = delete;
    PythonHost &operator=(const PythonHost &) = delete;

    bool ok() const { return problem_.empty(); }
    const std::string &problem() const { return problem_; }
    PyObject *main_module() const { return main_module_; }
    PyObject *fresh_globals() const;

  private:
    std::string problem_;
    PyObject *main_module_ = nullptr;
};

std::string no_window_refusal(const std::string &what);

struct ScriptReport {
    bool ready = false;
    std::string problem;
    bool ran = false;
    bool refused = false;
    int exit_code = 0;
    std::string text;
    std::string traceback;
    std::string refusal;

    //  text is the text this execution wrote to stdout; these three are the other facts in the same namespace: every
    //  byte written to stderr (the traceback of an uncaught exception follows it), the JSON text of the namespace's
    //  result cell (an empty object to start with, empty when it has no JSON text), and which key and which type made
    //  it have none.
    std::string stderr_text;
    std::string result_json = "{}";
    std::string result_problem;

    //  This one ended on an interrupt: the host received one while it ran and it stopped on an uncaught exception.
    bool interrupted = false;
};

//  One report's own text in the order a reader wants it: what it refused with, or what it printed and the traceback an
//  uncaught exception left behind. An empty answer says so instead of looking like a silent success.
std::string text_of_a_report(const ScriptReport &report);

//  One failed command, in the two places its reader looks: the line the front end shows and the traceback stderr gets.
//  A refusal keeps its own bare text and leaves no traceback; any other failure is the word 'failed' and its headline.
struct CommandFailure {
    std::string line;
    std::string traceback;
};
CommandFailure failure_of_a_command(PyObject *failure);

struct ScriptRecordLine {
    std::string code;
    std::string verdict;
    bool judged_yes = false;
};
ScriptRecordLine script_record_line(const std::string &code, const ScriptReport &report);

class ScriptInterpreter {
  public:
    ScriptInterpreter();
    ~ScriptInterpreter();
    ScriptInterpreter(const ScriptInterpreter &) = delete;
    ScriptInterpreter &operator=(const ScriptInterpreter &) = delete;

    bool ready() const;
    const std::string &problem() const;
    ScriptReport run(const std::string &code);
    //  One request gets one fresh namespace: none of the names the last one left are here (run keeps them, because the
    //  older answer wanted that cell).
    ScriptReport run_fresh(const std::string &code);
    //  One script file: one fresh namespace each time, and a traceback that points at that file on disk (name and line).
    ScriptReport run_file(const std::string &path);
    long long executions() const { return executions_; }

  private:
    ScriptReport run_source(const std::string &code, const std::string &filename, bool program);

    std::unique_ptr<PythonHost> host_;
    PyObject *globals_ = nullptr;
    long long executions_ = 0;
};

//  The front end a command stands on. A command can arrive when no script is running - a timer's callback, after the
//  script that made it returned - so the door it opens needs a session from somewhere other than a scope that is still
//  open. The window and a run with no window each answer that themselves, and a front end registers by existing: this is
//  the run's one front end from its construction to its destruction.
class CommandFront {
  public:
    CommandFront();
    virtual ~CommandFront();
    CommandFront(const CommandFront &) = delete;
    CommandFront &operator=(const CommandFront &) = delete;

    //  The scope one command opens: the same door a script opens, so a command called from inside a script lands on the
    //  session that script named and does not open a second.
    virtual std::unique_ptr<operators::OperatorDoor::ScriptScope> open_a_command_scope() = 0;

    //  Where a command's failure is said: the line this front end shows, already in the words it shows it in.
    virtual void command_failed(const std::string &line) = 0;
};

//  The front end this run has; none before one is made.
CommandFront *the_command_front();

//  Whether the bytes this execution printed have already gone out to the real standard output: capture writes every
//  piece straight through, so "it is already there" is a fact, and a front end that replays report.text would print the
//  same output twice.

bool script_stdout_was_forwarded();

// interrupt_running_script does not take the GIL: PyErr_SetInterrupt only raises the flag (async-signal-safe), so a
// pure Python loop receives it; a piece blocked inside a C call does not.

void interrupt_running_script();

}
