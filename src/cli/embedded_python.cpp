//   一次执行的执行器：**唯一那一份**（窗口里的控制台、控制端口、命令行上的脚本入口都走它），
//   以及「这一段代码看得见哪个会话」的那一格绑定。解释器自己的起停与那条脚本入口在
//   embedded_python_host.cpp，两个 Python 出口那一面在 embedded_python_module.cpp。
#include "cli/embedded_python.h"
#include "cli/embedded_python_internal.h"

#include <string>
#include <vector>

#include "operators/interaction_context.h"   // InteractionContext：这一次借来的那一份上下文
#include "operators/registry.h"                // one_line：一行账的折法只有那一处（本模块不另写一份）

#include <Python.h>


namespace mmdm {

//   一次执行所绑的会话。空 = 这个前端压根没有会话（命令行那个程序就是这样），于是每一条
//   命令都按缺会话具名拒绝，**算子的交互入口**也拿不到交互上下文（同一句具名拒绝）——
//   而不是「静默半成功」。
SessionAccess* g_session_access = nullptr;

//   绑它的入口与读它的那一处：绑定只有这一个入口（前端各自那一份经它交给这一次执行）。
//   一次 invoke 算子的**唯一**那条路：上下文只有一处摆（session/session_borrow.cpp 那条借条，
//   这个前端自己那一份访问交出来），跑只有一处（call_operator）。带界面的那一份实现把窗口自己的
//   两件杂务加在这一句的两侧（跑之前 / 跑完），于是四条前端上"跑一条算子"是同一条路。
//   access 为空（这一台没装会话访问）= 空指针：那是"这个前端没有窗口"这个答复，算子自己的上下文
//   规则据此具名拒绝。
mmdm::CallStatus run_the_operator_here(SessionAccess* access, const std::string& operator_name,
                                       const mmdm::Params& params, mmdm::OperatorResult& out,
                                       std::string* problem) {
    //   没装会话访问 = 这个前端没有窗口：交的是**空指针**那个答复（框架那三句具名理由读的就是它），
    //   而不是一份空上下文 —— 两者说的不是同一句话，混淆它们会让"缺窗口"与"缺会话"长成一句。
    InteractionContext context;
    InteractionContext* borrowed = access == nullptr ? nullptr : &context;
    if (access != nullptr) access->borrow_interaction_context(operator_name, &context);
    return call_operator(operator_name, params, out, Way::Invoke, borrowed, problem);
}

mmdm::CallStatus SessionAccess::run_the_operator(const std::string& operator_name,
                                                const mmdm::Params& params,
                                                mmdm::OperatorResult& out, std::string* problem) {
    return run_the_operator_here(this, operator_name, params, out, problem);
}

void set_session_access(SessionAccess* access) { g_session_access = access; }
void clear_session_access() { g_session_access = nullptr; }
SessionAccess* bound_session_access() { return g_session_access; }

namespace {

//   这一段代码回显出来的东西（裸表达式的 repr）。它是控制台面板与命令行**同一份**文本：
//   两个前端走的是同一个执行器，所以两处看到的逐字相同。
std::string g_display_output;

}  // namespace

// ---- 这一次执行的标准输出：**写穿 + 记账** ----
//
//   一次执行把 sys.stdout 换成一个只做一件事的对象：写进来的字节**照样到那一个真的标准输出上**
//   （脚本入口 / 命令行必须继续在控制台上看得到 print 的结果），同时逐字节记进结论那一格文本
//   （控制台面板、控制端口的 run_script 响应、包装程序那一格读的都是这一格）。
//
//   为什么必须写穿而不是只记账：命令行脚本入口那条既有判据逐字钉着进程的 stdout（READ / SCRUB /
//   SELECT / KEYPOSE / UNDO 那几行必须出现在上面），只记账就等于把 print 从用户眼前拿走。
//
//   sys.stdout 为 None（无控制台的进程）时**只记账、不转发** —— 那不是一条特例分支，只是「这一
//   次没有那一个真的标准输出」这个事实的读法。
namespace {

//   记账的那一格就是 g_display_output：印出来的与裸表达式回显出来的按**真的发生的先后**落进同
//   一串文本（回显在代码跑完之后追加，print 在跑的过程里追加）。
PyObject* g_script_stdout_sink = nullptr;    // 这一次执行要写穿到哪（None = 没有那一个真的标准输出）
PyObject* g_script_stdout_capture = nullptr; // 换上去的那一个（sys.stdout 也拿着它）
bool g_script_stdout_installed = false;

//   字符串那一半：Unicode 直接取 UTF-8，别的一律走 str()（print 已经做完 str，这条只是兜底）。
PyObject* append_value_as_utf8(PyObject* value, std::string* out)
{
    PyObject* unicode = PyUnicode_Check(value) ? Py_NewRef(value) : PyObject_Str(value);
    if (unicode == nullptr) return nullptr;
    Py_ssize_t size = 0;
    const char* body = PyUnicode_AsUTF8AndSize(unicode, &size);
    if (body == nullptr) {
        Py_DECREF(unicode);
        return nullptr;
    }
    out->append(body, static_cast<std::size_t>(size));
    return unicode;
}

//   write(s) -> int：记账一个字节都不丢；转发的失败**不许**改变记账（那一个真的标准输出是别人
//   的，它坏掉是它的事，脚本印出来的东西仍然要进结论那一格）。
PyObject* script_stdout_write(PyObject*, PyObject* args)
{
    PyObject* value = nullptr;
    if (!PyArg_ParseTuple(args, "O:write", &value)) return nullptr;
    std::string piece;
    bool counted = true;
    PyObject* holder = append_value_as_utf8(value, &piece);
    if (holder == nullptr) {
        PyErr_Clear();
        if (PyBytes_Check(value)) {   // 二进制写（sys.stdout.buffer 那条路的替身）
            char* bytes = nullptr;
            Py_ssize_t size = 0;
            if (PyBytes_AsStringAndSize(value, &bytes, &size) == 0 && bytes != nullptr) {
                piece.assign(bytes, static_cast<std::size_t>(size));
            } else {
                PyErr_Clear();
                counted = false;
            }
        } else {
            counted = false;   // 连 str() 都不行的东西：不记账，但也不抛（print 不该因此炸）
        }
    } else {
        Py_DECREF(holder);
    }
    if (counted) g_display_output += piece;
    if (g_script_stdout_sink != nullptr && g_script_stdout_sink != Py_None) {
        PyObject* forwarded = PyObject_CallMethod(g_script_stdout_sink, "write", "O", value);
        if (forwarded == nullptr) {
            PyErr_Clear();   // 记账已经落了；那一个真的标准输出不收就不收
        } else {
            Py_DECREF(forwarded);
            //   顺手把它冲出去：进程被别的东西收掉（窗口被关、被 terminate）时块缓冲里那一段不会
            //   凭空出现，而「字节真的到了那一个标准输出上」必须是可以当场读到的。
            PyObject* flushed = PyObject_CallMethod(g_script_stdout_sink, "flush", nullptr);
            if (flushed == nullptr) {
                PyErr_Clear();
            } else {
                Py_DECREF(flushed);
            }
        }
    }
    return PyLong_FromSsize_t(static_cast<Py_ssize_t>(counted ? piece.size() : 0));
}

PyObject* script_stdout_flush(PyObject*, PyObject*)
{
    if (g_script_stdout_sink != nullptr && g_script_stdout_sink != Py_None) {
        PyObject* flushed = PyObject_CallMethod(g_script_stdout_sink, "flush", nullptr);
        if (flushed == nullptr) {
            PyErr_Clear();
        } else {
            Py_DECREF(flushed);
        }
    }
    Py_RETURN_NONE;
}

//   换上去的那一个对象：一个**空壳**，只有 write / flush 两个方法。要写穿到哪不挂在实例上
//   （那个类型没开实例字典），而是住在进程里那**一格** g_script_stdout_sink 上 —— 而一次执行只
//   有一个这一段在跑（执行是串起来的），所以那一格就是「这一次执行」的那一格。
PyObject* make_script_stdout_capture()
{
    static PyMethodDef methods[] = {
        {"write", script_stdout_write, METH_VARARGS,
         "write(text) -> int: the text goes into the verdict and on to the real standard output"},
        {"flush", script_stdout_flush, METH_NOARGS,
         "flush() -> None: flush the real standard output this one writes through to"},
        {nullptr, nullptr, 0, nullptr},
    };
    PyType_Slot slots[] = {
        {Py_tp_doc, const_cast<char*>("what this execution's print() goes to: the same bytes reach the real "
                                      "standard output and the verdict text")},
        {Py_tp_methods, methods},
        {0, nullptr},
    };
    static PyType_Spec spec = {
        //   名字里**不带点**：带点的名字会让 PyType_FromSpec 去 sys.modules 找那个模块，而 mmdm
        //   是 builtin（没有 __path__）⇒ 造类型会失败。这个类型不挂在任何模块上。
        "_ScriptStdout",
        sizeof(PyObject),
        0,
        Py_TPFLAGS_DEFAULT,
        slots,
    };
    static PyObject* type = nullptr;   // 进程里一份，与解释器同寿（它就是「那个类型」）
    if (type == nullptr) {
        type = PyType_FromSpec(&spec);
        if (type == nullptr) return nullptr;
    }
    return PyObject_CallNoArgs(type);
}

//   装上。返回 false = 这一次没能装（那就不装，但**不回头**去动 sys.stdout）。
bool install_script_stdout_capture()
{
    if (g_script_stdout_installed) return false;   // 上一次没恢复干净：不动，免得套两层
    PyObject* original = PySys_GetObject("stdout");   // 借用引用
    PyObject* real = (original == nullptr || original == Py_None) ? Py_None : original;
    PyObject* capture = make_script_stdout_capture();
    if (capture == nullptr) {
        PyErr_Clear();
        return false;
    }
    if (PySys_SetObject("stdout", capture) != 0) {
        PyErr_Clear();
        Py_DECREF(capture);
        return false;
    }
    //   sys.stdout 那一格拿着引用，这里自己也拿一份（恢复那一步要用它那个对象）。
    Py_INCREF(capture);
    Py_INCREF(real);
    g_script_stdout_sink = real;
    g_script_stdout_capture = capture;
    g_script_stdout_installed = true;
    return true;
}

//   恢复：这一段执行结束之后 sys.stdout 必须还是原来那一个（下一段代码不许还挂在这一份上）。
void restore_script_stdout_capture()
{
    if (!g_script_stdout_installed) return;
    PyObject* original = g_script_stdout_sink == nullptr ? Py_None : g_script_stdout_sink;
    if (PySys_SetObject("stdout", original) != 0) PyErr_Clear();
    Py_XDECREF(g_script_stdout_sink);
    Py_XDECREF(g_script_stdout_capture);
    g_script_stdout_sink = nullptr;
    g_script_stdout_capture = nullptr;
    g_script_stdout_installed = false;
}

//   RAII：run() 有几条 return（起不来 / 拿不到命名空间 / 编译不了 / 跑完 / 崩了），恢复不许漏一条。
class ScriptStdoutCapture {
public:
    ScriptStdoutCapture() : installed_(install_script_stdout_capture()) {}
    ~ScriptStdoutCapture() { restore_script_stdout_capture(); }
    ScriptStdoutCapture(const ScriptStdoutCapture&) = delete;
    ScriptStdoutCapture& operator=(const ScriptStdoutCapture&) = delete;

    bool installed() const { return installed_; }

private:
    bool installed_ = false;
};

}  // namespace

namespace {

//   未捕获异常的分类：**一次** fetch 就把三样都拿到（错误指示器必须先清掉，否则后面
//   import traceback 会在「已经有错」的状态下失败，于是 traceback 变空 —— 那正是「报错不带
//   traceback」这个缺陷）。
//     * exit_code = 0：不是拒绝（脚本自己崩了）
//     * exit_code > 0：一次**拒绝**（那几个类的 exit_code 是**类属性**，问的是种类不是标记）
//     * headline   = str(exc)，拒绝时**逐字**就是命令行打印的那一行
//     * text       = traceback.format_exception 的全文
int classify_pending(std::string* headline, std::string* text)
{
    if (PyErr_Occurred() == nullptr) return 0;
    PyObject* type = nullptr;
    PyObject* value = nullptr;
    PyObject* trace = nullptr;
    PyErr_Fetch(&type, &value, &trace);
    PyErr_NormalizeException(&type, &value, &trace);
    if (headline != nullptr) {
        headline->clear();
        if (value != nullptr) {
            PyObject* shown = PyObject_Str(value);
            if (shown != nullptr) {
                const char* body = PyUnicode_AsUTF8(shown);
                if (body != nullptr) *headline = body;
                Py_DECREF(shown);
            } else {
                PyErr_Clear();
            }
        }
    }
    int code = 0;
    if (value != nullptr && g_refusal_types != nullptr) {
        const int matches = PyObject_IsInstance(value, g_refusal_types);
        if (matches > 0) {
            PyObject* attr = PyObject_GetAttrString(value, "exit_code");
            if (attr != nullptr && PyLong_Check(attr)) {
                const long number = PyLong_AsLong(attr);
                if (number > 0 && PyErr_Occurred() == nullptr) code = static_cast<int>(number);
            }
            Py_XDECREF(attr);
            PyErr_Clear();
        } else {
            PyErr_Clear();
        }
    }
    PyObject* module = PyImport_ImportModule("traceback");
    if (module == nullptr) {
        PyErr_Clear();
    } else {
        PyObject* formatter = PyObject_GetAttrString(module, "format_exception");
        Py_DECREF(module);
        if (formatter == nullptr) {
            PyErr_Clear();
        } else {
            PyObject* lines = PyObject_CallFunctionObjArgs(
                formatter, type == nullptr ? Py_None : type, value == nullptr ? Py_None : value,
                trace == nullptr ? Py_None : trace, nullptr);
            Py_DECREF(formatter);
            if (lines == nullptr) {
                PyErr_Clear();
            } else {
                const Py_ssize_t count = PySequence_Size(lines);
                for (Py_ssize_t i = 0; i < count; ++i) {
                    PyObject* item = PySequence_GetItem(lines, i);
                    if (item == nullptr) {
                        PyErr_Clear();
                        continue;
                    }
                    const char* body = PyUnicode_AsUTF8(item);
                    if (body != nullptr && text != nullptr) text->append(body);
                    Py_DECREF(item);
                }
                Py_DECREF(lines);
            }
        }
    }
    Py_XDECREF(type);
    Py_XDECREF(value);
    Py_XDECREF(trace);
    PyErr_Clear();
    return code;
}


}  // namespace

ScriptInterpreter::ScriptInterpreter() = default;

ScriptInterpreter::~ScriptInterpreter()
{
    clear_session_access();
    //   命名空间属于解释器：必须先 DECREF 它，再停解释器。
    if (globals_ != nullptr) Py_DECREF(globals_);
    globals_ = nullptr;
    host_.reset();
}

bool ScriptInterpreter::ready() const { return host_ != nullptr && host_->ok(); }

const std::string& ScriptInterpreter::problem() const
{
    static const std::string kNone;
    if (host_ == nullptr || host_->ok()) return kNone;
    return host_->problem();
}

ScriptReport ScriptInterpreter::run(const std::string& code)
{
    ScriptReport report;
    if (host_ == nullptr) host_ = std::make_unique<PythonHost>();
    if (!host_->ok()) {
        //   解释器起不来 = 拒绝：一个字节都没跑（什么都没做）。
        report.refused = true;
        report.exit_code = exit_code_refused();
        report.refusal = host_->problem();
        report.text = host_->problem();
        return report;
    }
    if (globals_ == nullptr) {
        globals_ = host_->fresh_globals();
        if (globals_ == nullptr) {
            report.refused = true;
            report.exit_code = exit_code_refused();
            report.refusal = "this front end cannot get a namespace from the embedded interpreter";
            report.text = report.refusal;
            return report;
        }
    }
    report.ready = true;
    //   一次执行**起步之前**的清场（用户代码一个字都还没跑）：上一次留在解释器里的那一次中断在
    //   这里落掉 —— 它只可能来自一次晚了半步的打断（kill 发出的那一刻与上一条请求结束的那一刻
    //   撞在一起），而**一次没人按过的打断不许落在这一条执行上**（与「每一次导出起步时清一次
    //   取消旗标」是同一条纪律）。到了这一步还挂着的解释器级异常都不是这条执行的，一律清掉：
    //   留着一个挂着的异常比解掉一次没人按过的中断更难查。
    if (PyErr_CheckSignals() != 0) PyErr_Clear();
    SessionAccess* access = g_session_access;
    std::vector<std::string> before;
    if (access != nullptr) before = access->session_account();
    //   这一次回显的东西**只有它自己的**：上一次执行回显过的不许流进来（那是 REPL 的屏幕，
    //   不是这一次的结论）。
    g_display_output.clear();

    //   这一段执行把标准输出换成「**写穿 + 记账**」的那一个（就在这一个大括号里装着，出括号
    //   必恢复）：print 的字节照样到那一个真的标准输出上，同时进 g_display_output —— 也就是
    //   结论那一格。所以控制台面板、控制端口的 run_script 响应、包装程序那一格都读得到 print。
    //   装在这里（而不是函数开头）是因为上面那几条 return 是**拒绝**：什么都没跑 ⇒ 标准输出
    //   一个字节都不该被动过。
    {
        const ScriptStdoutCapture capture;
        (void)capture;

        //   REPL 语义的第一半：先按**一个表达式**编译（拿得到值就回显它的 repr）；
        //   语法不成（赋值 / 多行块 / 复合语句）就退回 exec 那一路。两次都语法错 ⇒ 报 SyntaxError。
        PyObject* compiled = Py_CompileString(code.c_str(), "<console>", Py_eval_input);
        bool expression = compiled != nullptr;
        if (!expression) {
            if (!PyErr_ExceptionMatches(PyExc_SyntaxError)) {
                report.problem = "the embedded interpreter cannot compile this line";
                report.refused = true;
                report.exit_code = exit_code_refused();
                report.refusal = report.problem;
                report.text = report.problem;
                PyErr_Clear();
                return report;
            }
            PyErr_Clear();
            compiled = Py_CompileString(code.c_str(), "<console>", Py_file_input);
        }
        PyObject* object = compiled == nullptr ? nullptr : PyEval_EvalCode(compiled, globals_, globals_);
        Py_XDECREF(compiled);
        //   回显追加在代码跑完之后 ⇒ 印出来的与回显出来的先后就是它们**真的发生**的先后
        //   （print 在跑的过程里落进同一串，回显在此刻追在它后面）。
        if (object != nullptr && expression && object != Py_None) {
            PyObject* shown = PyObject_Repr(object);
            if (shown != nullptr) {
                const char* body = PyUnicode_AsUTF8(shown);
                if (body != nullptr) g_display_output += std::string(body) + "\n";
                Py_DECREF(shown);
            } else {
                PyErr_Clear();
            }
        }
        if (object == nullptr) {
            //   traceback 是在这一段执行里格式化出来的，所以它自己往标准输出写的那点东西也不该
            //   混进结论（标准错误另有格子：traceback 那一格）。
            const bool watch = g_script_stdout_installed;
            if (watch) restore_script_stdout_capture();
            std::string headline;
            const int refusal_code = classify_pending(&headline, &report.traceback);
            if (watch) install_script_stdout_capture();
            report.ran = true;
            //   收成一条规则，**没有分支**：这一格是「这一段**印出来**的东西」。崩掉的与拒绝的
            //   都走这一条 —— 具名拒绝句在 refusal 那一格、traceback 在 traceback 那一格；印出来
            //   的东西（崩之前印的那些也在里面）就留在这一格里，谁都不往这一格塞第三样。
            report.text = g_display_output;
            if (refusal_code > 0) {
                report.refused = true;
                report.exit_code = refusal_code;
                report.refusal = headline;   // 与命令行打印的那一行逐字相同
            } else {
                report.exit_code = exit_code_judged(false);   // 脚本自己崩了：跑了，判定否
            }
        } else {
            Py_DECREF(object);
            report.ran = true;
            report.exit_code = exit_code_judged(true);
            report.text = g_display_output;
        }
    }
    ++executions_;

    if (access != nullptr) {
        const std::vector<std::string> after = access->session_account();
        report.account_before = before.size();
        report.account_after = after.size();
        for (std::size_t i = before.size(); i < after.size(); ++i) report.account_lines.push_back(after[i]);
    }
    return report;
}

//   一次执行在**前端记录**里留下的那一行：那一段结论怎么挑只有这一处（拒绝句 / 印出来的东西，
//   崩了就把 traceback 追在后面 / (no output)），"判过吗"读的也是那唯一一份退出码映射。
mmdm::ScriptRecordLine script_record_line(const std::string& code, const ScriptReport& report)
{
    ScriptRecordLine line;
    line.code = mmdm::one_line(code);
    std::string verdict;
    if (report.refused) {
        verdict = report.refusal;
    } else {
        verdict = report.text;
        if (!report.traceback.empty()) {
            if (!verdict.empty() && verdict[verdict.size() - 1] != '\n') verdict += "\n";
            verdict += report.traceback;
        }
    }
    if (verdict.empty()) verdict = "(no output)";
    line.verdict = mmdm::one_line(verdict);
    //   「判过吗」按那唯一一份状态到退出码的映射：跑完了且退出码是 0 才算判过。脚本自己崩了（rc=1）
    //   也是「跑了」，但**判定否** ⇒ 那一行是 [FAIL]；拒绝（rc=2）同样是 [FAIL]。
    line.judged_yes = report.ran && report.exit_code == exit_code_judged(true);
    return line;
}

// ============================ 打断正在跑的那一段 Python ============================

void interrupt_running_script()
{
    //   这里**不拿 GIL**：PyErr_SetInterrupt() 只置一次中断标志（CPython「模拟一次信号到达」
    //   的那条路，它是 async-signal-safe 的），所以窗口线程卡在一段纯 Python 循环里时，端口线程
    //   照样能把这一次中断发出去。等 GIL 的话，卡在一段**持有 GIL 的 C 调用**里的那一次会把端口
    //   线程也一起卡住 —— 而那正是端口最需要还能答话的时候。
    //
    //   它的边界：中断落在**纯 Python 字节码处**，阻塞在 C 调用里的一段
    //   收不到它；调用方只在解释器里真的有一段 Python 在跑的时候调它。
    PyErr_SetInterrupt();
}

}  // namespace mmdm
