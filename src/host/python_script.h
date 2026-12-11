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

#include "operators/scope.h"
#include "runtime/runtime_home.h"

namespace mmdm {

//   The one module this version embeds, and the one name it answers for: which entries that module has, and which
//   refusals it raises, is this layer's table, because a script rides on a host here and the door it calls lands on
//   the session the scope it opened stands on.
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

struct ScriptReport;

//   One script file, or '-' for the bytes on the standard input: the rc is the exit code the run ends on, a failure
//   names '<stdin>' when the script came from there, and sys.argv[0] is the word the caller wrote. A caller that owns
//   the layer this run makes asks for the report, because the facts its verdict is read from are these; one with no
//   layer to answer for asks for none.
int run_python_script(const std::string &script_path, const std::vector<std::string> &script_args,
                      ScriptReport *report = nullptr);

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

    //  The console holds this line: it is not a whole statement yet, nothing ran, and the next line continues it.
    bool more = false;
};

//  Where one program module of this build stands: python_scripts/<group>/<module>.py beside the executable, so a caller
//  that must name the file (or judge that it is missing) names the one the module name resolves to. It is empty text
//  when this run cannot tell where the executable is.
std::string program_module_file(const std::string &module);

//  The one plugin root: plugins/ beside the program. It goes on the search path with the script tree, so a plugin is
//  the top-level package its directory is named after.
std::string program_plugin_directory();

//  One report's own text in the order a reader wants it: what it refused with, or what it printed and the traceback an
//  uncaught exception left behind. An empty answer says so instead of looking like a silent success.
std::string text_of_a_report(const ScriptReport &report);

//  Whether this run got as far as its own end. The four cells read here are the whole of that fact, so a front end asks
//  this and never the cells themselves: a run that never started, one that was refused, one that left a traceback and
//  one that was interrupted are all runs that did not finish. A refusal belongs in the list because a layer that landed
//  nothing rolls back onto the value it already had, and an empty rollback is cheaper than an exception to one rule.
bool the_run_completed(const ScriptReport &report);

//  Why a run did not finish, in the words the report already carries: what it was refused with, or the last line of the
//  traceback it left. This is the reason a front end hands its layer; nothing decides on the text.
std::string why_the_run_did_not_complete(const ScriptReport &report);

//  The last line of a traceback is the exception's own sentence: the one line a status line or a reason can carry,
//  where the traceback itself goes to stderr.
std::string the_last_line_of(const std::string &text);

//  One failed command, in the two places its reader looks: the line the front end shows and the traceback stderr gets.
//  The line is the word 'failed' and the headline; the traceback is everything the failure left behind.
struct CommandFailure {
    std::string line;
    std::string traceback;
};
CommandFailure failure_of_a_command(PyObject *failure);

//  The failure the interpreter is holding, read without consuming it: the headline the exception names itself with, the
//  traceback it left behind. It is put back exactly where it was, so the caller's own print and the rc it ends on stay
//  the ones they were.
void read_the_pending_failure(std::string *headline, std::string *traceback);

class ScriptInterpreter {
  public:
    ScriptInterpreter();
    ~ScriptInterpreter();
    ScriptInterpreter(const ScriptInterpreter &) = delete;
    ScriptInterpreter &operator=(const ScriptInterpreter &) = delete;

    bool ready() const;
    const std::string &problem() const;
    //  One line typed at the console: code.InteractiveConsole collects the lines of a block and runs the block once its
    //  last line has arrived, so the namespace and the half-typed block both outlive one call.
    ScriptReport push(const std::string &line);
    //  The indentation the console's half-typed block hands its next line: the one its last line stands at, four spaces
    //  deeper when that line opened a block. Empty when the console is holding no block.
    std::string pending_indent();
    //  One request gets one fresh namespace: none of the names the last one left are here (the console keeps them,
    //  because keeping them is what makes it a console).
    ScriptReport run_fresh(const std::string &code);
    //  One script file: one fresh namespace each time, and a traceback that points at that file on disk (name and line).
    ScriptReport run_file(const std::string &path);
    //  One program module by name: runpy runs it as __main__, so it gets a namespace of its own and calls its own main()
    //  on its last line the way the same file does when a caller runs it.
    ScriptReport run_module(const std::string &module);

  private:
    ScriptReport run_source(const std::string &code, const std::string &filename, bool program);
    bool the_interpreter_is_up(ScriptReport *report);
    bool the_namespace_is_up(ScriptReport *report);
    PyObject *interactive_console(std::string *problem);
    void drop_the_namespace();

    std::unique_ptr<PythonHost> host_;
    PyObject *globals_ = nullptr;
    PyObject *console_ = nullptr;
};

//  The front end a command stands on. A command can arrive when no scope is open - a timer's callback, after the
//  script that made it returned - so the scope it opens needs a session from somewhere other than a scope that is
//  still open. The window and a run with no window each answer that themselves, and a front end registers by
//  existing: this is the run's one front end from its construction to its destruction.
class CommandFront {
  public:
    CommandFront();
    virtual ~CommandFront();
    CommandFront(const CommandFront &) = delete;
    CommandFront &operator=(const CommandFront &) = delete;

    //  The scope one command opens: the same entry a script takes, so a command called from inside a script lands in
    //  the layer that script opened and does not open a second one.
    virtual std::unique_ptr<operators::Scope> open_a_scope() = 0;

    //  A layer nothing joins: the empty answer is a layer already open, and the caller holds nothing rather than
    //  somebody else's layer. A script that opens a step by hand asks this way.
    virtual std::unique_ptr<operators::Scope> open_a_new_scope() = 0;

    //  Where a command's failure is said: the line this front end shows, already in the words it shows it in.
    virtual void command_failed(const std::string &line) = 0;
};

//  The front end this run has; none before one is made.
CommandFront *the_command_front();

//  Whether the bytes this execution printed have already gone out to the real standard output: capture writes every
//  piece straight through, so "it is already there" is a fact, and a front end that replays report.text would print the
//  same output twice.

// interrupt_running_script does not take the GIL: PyErr_SetInterrupt only raises the flag (async-signal-safe), so a
// pure Python loop receives it; a piece blocked inside a C call does not.

void interrupt_running_script();

}
