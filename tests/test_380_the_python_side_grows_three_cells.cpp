#include "cli/embedded_python.h"
#include "core/log_line.h"
#include "io/json_writer.h"
#include "no_session_lender.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"

#include <cstdio>
#include <string>

namespace {

const char kInterruptOperator[] = "interrupt_this_run";

mmdm::OperatorResult this_run_was_asked_to_stop() {
    mmdm::OperatorResult result;
    result.log.push_back(mmdm::log_line(mmdm::LogLevel::Ok, std::string(kInterruptOperator) + ": ran"));
    return result;
}

//  这一支器械要的是「宿主在执行这一条的时候被打断」这个现场：它由脚本自己叫出来，于是打断这件事
//  与这一次执行在同一条线程上、同一个时刻，判据不必去等一个墙钟。

mmdm::Operator the_interrupt_instrument() {
    mmdm::Operator op{kInterruptOperator,
                      {mmdm::AnswerShape::None, mmdm::OperatorVisibility::Internal, mmdm::kWritesNothing}};
    op.summary = "acceptance instrument: asks the host to interrupt the run that calls it";
    op.set_the_implementation([](const mmdm::Params &, mmdm::ReadingContext &) -> mmdm::OperatorResult {
        mmdm::interrupt_running_script();
        return this_run_was_asked_to_stop();
    });
    return op;
}

std::string flag(bool value) { return value ? std::string("true") : std::string("false"); }

//  一段脚本跑完自报的那几格原样打出来：判词在判据那一侧，这里只当读数。

void say_the_report(const std::string &name, const mmdm::ScriptReport &report) {
    std::string line = "CASE " + name + " {";
    line += "\"ready\":" + flag(report.ready);
    line += ",\"ran\":" + flag(report.ran);
    line += ",\"refused\":" + flag(report.refused);
    line += ",\"exit_code\":" + mmdm::json::integer(report.exit_code);
    line += ",\"text\":" + mmdm::json::quote(report.text);
    line += ",\"stderr\":" + mmdm::json::quote(report.stderr_text);
    line += ",\"result\":" + mmdm::json::quote(report.result_json);
    line += ",\"result_problem\":" + mmdm::json::quote(report.result_problem);
    line += ",\"traceback\":" + mmdm::json::quote(report.traceback);
    line += ",\"interrupted\":" + flag(report.interrupted);
    line += "}";
    std::printf("%s\n", line.c_str());
}

const char kValues[] = "result['answer'] = 42\n"
                       "result['text'] = 'h\\u00e9llo\\n'\n"
                       "result['nested'] = {'flag': True, 'nothing': None, 'big': 2 ** 70}\n"
                       "result['items'] = [1, -0.5, False]\n";

const char kBare[] = "result\n";

const char kCrashAfterAValue[] = "result['ok'] = 1\nraise ValueError('after a value')\n";

const char kNotJson[] = "result['outer'] = [{'inner': {1, 2}}]\n";

const char kStderrText[] = "import sys\nsys.stderr.write('ERR-ONE\\n')\nprint('OUT-ONE')\n";

const char kStderrAndTraceback[] = "import sys\nsys.stderr.write('ERR-BEFORE\\n')\nraise ValueError('boom')\n";

const char kFreshFirst[] = "leaked = 5\nresult['a'] = 1\nprint('ONE')\n";

const char kFreshSecond[] = "print('TWO', 'leaked' in globals(), result)\n";

const char kInterrupted[] =
    "import mmdm\nprint('BEFORE')\nmmdm.invoke_operator('interrupt_this_run')\nprint('AFTER')\n";

const char kPlain[] = "print('PLAIN')\n";

}

int main() {
    if (!mmdm::add_operator(the_interrupt_instrument())) {
        std::printf("[FAIL] this criterion's own operator is not in the registry\n");
        return 1;
    }
    {
        mmdm::ScriptInterpreter interpreter;
        say_the_report("result-values", interpreter.run(kValues));
    }
    {
        mmdm::ScriptInterpreter interpreter;
        say_the_report("result-bare", interpreter.run(kBare));
    }
    {
        mmdm::ScriptInterpreter interpreter;
        say_the_report("result-crash", interpreter.run(kCrashAfterAValue));
    }
    {
        mmdm::ScriptInterpreter interpreter;
        say_the_report("result-not-json", interpreter.run(kNotJson));
    }
    {
        mmdm::ScriptInterpreter interpreter;
        say_the_report("stderr-text", interpreter.run(kStderrText));
    }
    {
        mmdm::ScriptInterpreter interpreter;
        say_the_report("stderr-traceback", interpreter.run(kStderrAndTraceback));
    }
    {
        mmdm::ScriptInterpreter interpreter;
        say_the_report("fresh-first", interpreter.run_fresh(kFreshFirst));
        say_the_report("fresh-second", interpreter.run_fresh(kFreshSecond));
    }
    {
        static mmdm_test::NoSessionLender access;
        const mmdm::OperatorDoor::ScriptAccess the_access(access);
        mmdm::ScriptInterpreter interpreter;
        say_the_report("interrupted-run", interpreter.run(kInterrupted));
    }
    {
        mmdm::ScriptInterpreter interpreter;
        say_the_report("plain-run", interpreter.run(kPlain));
    }
    std::printf("CASES 10\n");
    std::fflush(stdout);
    return 0;
}
