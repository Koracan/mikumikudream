#include "cli/embedded_python.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ostream>
#include <string>
#include <vector>

#include "core/app_paths.h"
#include "core/switch.h"
#include "operators/interaction_context.h"   // 这一次调用借的那份上下文（算子层的借用接口）
#include "operators/registry.h"
#include "runtime/runtime_home.h"
#include "session/session_action_host.h"     // fold_line：一行账的折法只有那一处（本模块不另写一份）

#ifdef _WIN32
#include <windows.h>
#endif

#include <Python.h>


namespace mmdm {
namespace {

// 后两个的基类是 **KeyError**（不是 RuntimeError）—— 这是**兼容**：改前它们抛的就是
// KeyError，既有脚本的 except KeyError 不许被打破。但**名字才是契约**：用户脚本的 traceback 里
// 出现的是 mmdm.InvalidParamsError / mmdm.UnknownOperatorError（算子就是 API），
// 它们**不**同时继承 RuntimeError：那会让"参数写错了"被 except RuntimeError 顺手接住，是改前没有的
// exit_code 是**类属性**（不是 raise 时挂在实例上的标记）：判"未捕获的拒绝该给几"问的是**异常的
// 种类**，不是某次 raise 的记账。__str__ 只做一件事 —— 返回裸文本：KeyError 的默认 __str__ 是
// repr(args[0])（带引号），而拒绝文本必须与 CLI 的 [FAIL] 行**逐字节相同**。
PyObject* g_flag_scope_error = nullptr;
PyObject* g_invalid_params_error = nullptr;
PyObject* g_unknown_operator_error = nullptr;
PyObject* g_context_refused_error = nullptr;
PyObject* g_refusal_types = nullptr;   // (上面四个,) —— "这是不是拒绝"只问这一句

//   一次具名拒绝的那一份答案：唯一那个写法（OperatorResult::refuse）加唯一那一族拒绝类。
//   声明在这里，因为参数那一侧（它要先问"这个值收不下吗"）比它的定义早。
void raise_refusal(PyObject* type, const std::string& name, const OperatorResult& result);

//   一次执行所绑的会话。空 = 这个前端压根没有会话（命令行那个程序就是这样），于是每一条
//   命令都按缺会话具名拒绝，**算子的交互入口**也拿不到交互上下文（同一句具名拒绝）——
//   而不是「静默半成功」。
SessionAccess* g_session_access = nullptr;

//   界面层那一层的出口：**登记制**（见 register_ui_python_module）。没有人登记 = 这个前端没有那一层
//   —— import 那个新模块于是是那一次具名拒绝，机读出口里那一块整个缺席。
PythonModuleInit g_ui_module_init = nullptr;
const std::vector<PythonEntryDecl>* g_ui_module_entries = nullptr;
const std::vector<PythonRefusalDecl>* g_ui_module_refusals = nullptr;

const char kModuleDoc[] =
    "mmdm: headless access to MikuMikuDream operators.\n"
    "\n"
    "execute_operator(name, **params) -> dict{'operator', 'ok', 'log'}\n"
    "  Runs an operator with pure parameters (the same code path the CLI uses).\n"
    "  A parameter's value is taken as the type its declaration names (the same\n"
    "  declaration the CLI reads; --api-json reports it per parameter: text /\n"
    "  integer / number / switch / integers / numbers). A str is the canonical\n"
    "  spelling of that type, and a native value of a kind that type takes is\n"
    "  written out for it (a bool for a switch is on/off, a list of numbers for a\n"
    "  comma separated one); a value of any other kind is REFUSED by name\n"
    "  (InvalidParamsError, rc=2) instead of being str()ed into the parameter.\n"
    "  Raises TypeError/KeyError for a bad call, RuntimeError when the operator\n"
    "  reports failure; the RuntimeError carries the result dict in .result.\n"
    "  REFUSALS (nothing was done) are subclasses carrying .exit_code == the\n"
    "  CLI's rc for that same refusal, with str(exc) being the very [FAIL] line\n"
    "  the CLI prints and .result the same ok=false dict; uncaught, they also\n"
    "  exit the batch process with that code:\n"
    "    FlagScopeError          (RuntimeError) the operator does NOT accept this\n"
    "                            flag combination (rc=2; core/flag_scope.h)\n"
    "    InvalidParamsError   (KeyError)     validate_params refused the call\n"
    "                            (unknown --param / missing required one; rc=2)\n"
    "    UnknownOperatorError (KeyError)     no operator has that name (rc=2)\n"
    "    ContextRefusedError  (RuntimeError) the operator's own poll says this context\n"
    "                            cannot run it: no window / no session / no IK\n"
    "                            constraint graph (rc=2), or the run itself\n"
    "                            refused: it ran and its answer says nothing was done\n"
    "invoke_operator(name, **params) -> dict\n"
    "  Runs the INTERACTIVE entry of an operator on this front end's context:\n"
    "  the execution path is a parameter of the call (invoke here, execute\n"
    "  otherwise) and the operator's own poll is asked BEFORE anything runs. A\n"
    "  poll that says no comes back as ContextRefusedError (rc=2) with the\n"
    "  operator's one named reason, and nothing is executed. The same class and\n"
    "  the same code come back when the run itself refused: it ran, its own answer\n"
    "  says nothing was done, and str(exc) is that answer's one named line.\n";

//   * __str__ 是**槽** —— 找到的可调用要不要带 self 调由描述符规则决定；从 C 塞一个 PyCFunction
//     进 dict，槽会按"无 self"调它（实测：把 len 当 __str__ ⇒ "len() takes exactly one argument
//     (0 given)"），而 KeyError 的默认 __str__ 是 repr(args[0])（带引号），与"文本和 CLI 逐字节
//   * exit_code 是**类属性** —— 判"未捕获的拒绝该给几"问的是异常的种类（见 refusal_exit_code）。
const char kRefusalTypes[] =
    "class FlagScopeError(RuntimeError):\n"
    "    \"\"\"The operator does NOT accept this flag combination (ticket 06).\"\"\"\n"
    "\n"
    "    exit_code = 2\n"
    "\n"
    "    def __str__(self):\n"
    "        return str(self.args[0]) if self.args else ''\n"
    "\n"
    "\n"
    "class ContextRefusedError(RuntimeError):\n"
    "    \"\"\"The operator's own poll says this call cannot run in this context.\n"
    "\n"
    "    Same exit_code (2) and the same bare text as the other refusals; a\n"
    "    separate name because what is missing is the CONTEXT (no window / no\n"
    "    session / no IK constraint graph), not a flag.\n"
    "\n"
    "    The same class and the same code also carry the other way a call is\n"
    "    refused: it ran, and its own answer says nothing was done (the refusal\n"
    "    that answer carries is what str(exc) returns). One refusal, one code, one\n"
    "    name - where it was decided is not the caller's business.\n"
    "    \"\"\"\n"
    "\n"
    "    exit_code = 2\n"
    "\n"
    "    def __str__(self):\n"
    "        return str(self.args[0]) if self.args else ''\n"
    "\n"
    "\n"
    "class InvalidParamsError(KeyError):\n"
    "    \"\"\"validate_params refused the call (ticket 27): unknown --param, missing required,\n"
    "    or a value that is not the type the parameter declares.\n"
    "\n"
    "    The KeyError base is backwards compatibility; the name is the contract.\n"
    "    \"\"\"\n"
    "\n"
    "    exit_code = 2\n"
    "\n"
    "    def __str__(self):\n"
    "        return str(self.args[0]) if self.args else ''\n"
    "\n"
    "\n"
    "class UnknownOperatorError(KeyError):\n"
    "    \"\"\"No operator has that name (ticket 27). KeyError base = compatibility.\"\"\"\n"
    "\n"
    "    exit_code = 2\n"
    "\n"
    "    def __str__(self):\n"
    "        return str(self.args[0]) if self.args else ''\n";

// 四个拒绝类的名字：机器可读的出口（--api-json）与包里那份文档读的是它们，上面的 kRefusalTypes
// 是它们的**定义**（那段是喂给 Python 的源码，所以名字在那份字符串里）。两边会漂，所以判据按字节
// 对账这两处（tests/test_84_api_json_exit.py）：出口报了一个不存在的类名，或类定义改了名而这里没跟，
// 都会红。
const char kFlagScopeErrorName[] = "FlagScopeError";
const char kInvalidParamsErrorName[] = "InvalidParamsError";
const char kUnknownOperatorErrorName[] = "UnknownOperatorError";
const char kContextRefusedErrorName[] = "ContextRefusedError";

//   一个 Python 值自己的类名（只进那句具名拒绝：拒的人要说得出他手里是什么）。
std::string kind_name(PyObject* value) {
    if (value == Py_None) return "None";
    if (PyBool_Check(value)) return "a bool";
    if (PyUnicode_Check(value)) return "a str";
    if (PyLong_Check(value)) return "an int";
    if (PyFloat_Check(value)) return "a float";
    if (PyList_Check(value)) return "a list";
    if (PyTuple_Check(value)) return "a tuple";
    if (PyDict_Check(value)) return "a dict";
    const char* name = Py_TYPE(value)->tp_name;
    return name == nullptr ? std::string("an object") : std::string("an object of type ") + name;
}

//   上面那个类的名字 -> **规则**问的那一维（哪几种值能代表哪一个类型只有一处：算子层的
//   param_native_problem）。bool 排在 int 前面：PyBool_Check 为真时 PyLong_Check 也为真。
NativeValueKind kind_of(PyObject* value) {
    if (value == Py_None) return NativeValueKind::ReservedNone;
    if (PyBool_Check(value)) return NativeValueKind::Switch;
    if (PyUnicode_Check(value)) return NativeValueKind::Text;
    if (PyLong_Check(value)) return NativeValueKind::WholeNumber;
    if (PyFloat_Check(value)) return NativeValueKind::Number;
    if (PyList_Check(value) || PyTuple_Check(value)) return NativeValueKind::NumberList;
    return NativeValueKind::Other;
}

//   一个数写成**规范文本**：int 走 str（十进制），float 走 repr（最短往返写法，读回来还是同一个数）。
bool number_text(PyObject* value, std::string* out) {
    PyObject* text = PyFloat_Check(value) ? PyObject_Repr(value) : PyObject_Str(value);
    if (text == nullptr) return false;
    const char* body = PyUnicode_AsUTF8(text);
    Py_DECREF(text);
    if (body == nullptr) return false;
    *out = body;
    return true;
}

bool is_a_number_value(PyObject* item) {
    if (PyBool_Check(item)) return false;   // True 不是一个数：它是一句话（开关那两格里没有它）
    return PyLong_Check(item) || PyFloat_Check(item);
}

//   一个关键字参数值 -> 这个参数声明的类型那一段的**规范文本**。给不出就是一次具名拒绝
//   （problem 非空）：**不许**把一个任意对象 str() 进参数里 —— ['a'] 会变成一根骨名，读的人
//   看不出来那是被转过的。收得下的那几类由 param_native_problem 那一处规则说（声明的一部分）。
bool python_param_text(const std::string& operator_name, const OperatorParam& spec, PyObject* value,
                       std::string* out, std::string* problem) {
    const NativeValueKind kind = kind_of(value);
    //   空表不算"一串数"：它写不出任何一段规范文本，所以按"给不出"拒绝，而不是交出空串。
    if (kind == NativeValueKind::NumberList && PySequence_Size(value) == 0) {
        *problem = param_native_problem(operator_name, spec.name, spec.type, NativeValueKind::Other,
                                        "an empty " + kind_name(value));
        return false;
    }
    *problem = param_native_problem(operator_name, spec.name, spec.type, kind, kind_name(value));
    if (!problem->empty()) return false;
    switch (kind) {
        case NativeValueKind::ReservedNone:
            *out = "None";
            return true;
        case NativeValueKind::Text: {
            const char* body = PyUnicode_AsUTF8(value);
            if (body == nullptr) return false;
            *out = body;
            return true;
        }
        case NativeValueKind::Switch:
            //   布尔写成哪段文本由那个类型自己给（core/switch.h）：写回因此只有一处，前端不再抄第二份。
            *out = switch_canonical_text(PyObject_IsTrue(value) == 1 ? Switch::On : Switch::Off);
            return true;
        case NativeValueKind::WholeNumber:
        case NativeValueKind::Number:
            return number_text(value, out);
        case NativeValueKind::NumberList: {
            const Py_ssize_t count = PySequence_Size(value);
            std::string joined;
            for (Py_ssize_t i = 0; i < count; ++i) {
                PyObject* item = PySequence_GetItem(value, i);
                if (item == nullptr) return false;
                const bool usable = is_a_number_value(item);
                std::string text;
                const bool rendered = usable && number_text(item, &text);
                Py_DECREF(item);
                if (!rendered) {
                    //   表里有一个不是数：整份值都交不出规范文本（不挑着写一半）。
                    *problem = param_native_problem(operator_name, spec.name, spec.type,
                                                    NativeValueKind::Other,
                                                    "a " + kind_name(value) + " that is not all numbers");
                    return false;
                }
                if (i != 0) joined += ",";
                joined += text;
            }
            *out = joined;
            return true;
        }
        case NativeValueKind::Other:
            break;
    }
    *out = std::string();
    return false;
}

//   关键字参数 -> 参数表。**每个值按它声明的类型收**（见 python_param_text）：收不下就当场
//   具名拒绝（InvalidParamsError，rc=2，什么都没做），而不是把它 str() 成一个"差不多能用"的值。
//   参数名没声明的那一格不在这里判：那一跑的结论与命令行逐字相同（参数表校验点名那条名字）。
bool params_from_kwargs(const std::string& operator_name, PyObject* kwargs, Params& out) {
    if (kwargs == nullptr) return true;
    const Operator* op = Registry::instance().find(operator_name);
    PyObject* key = nullptr;
    PyObject* value = nullptr;
    Py_ssize_t pos = 0;
    while (PyDict_Next(kwargs, &pos, &key, &value)) {
        if (!PyUnicode_Check(key)) {
            PyErr_SetString(PyExc_TypeError, "parameter names must be str");
            return false;
        }
        const char* name = PyUnicode_AsUTF8(key);
        if (name == nullptr) return false;
        const OperatorParam* spec = nullptr;
        if (op != nullptr) {
            for (const OperatorParam& param : op->params) {
                if (param.name == name) {
                    spec = &param;
                    break;
                }
            }
        }
        if (spec == nullptr) {
            //   没有这一条声明（或者根本没有这个算子）：照旧把值原样交出去，让参数表校验点名它。
            PyObject* text = PyObject_Str(value);
            if (text == nullptr) return false;
            const char* body = PyUnicode_AsUTF8(text);
            if (body == nullptr) {
                Py_DECREF(text);
                return false;
            }
            out[name] = body;
            Py_DECREF(text);
            continue;
        }
        std::string body;
        std::string problem;
        if (!python_param_text(operator_name, *spec, value, &body, &problem)) {
            //   一次拒绝的答案**只有一个写法**（那个答案的那三格与人读的那一行同源），
            //   而 Python 面抛的是**既有的**那一族里"参数表校验没过"那一个类：同一个结论，
            //   同一个码（2），同一个类名。
            OperatorResult refused;
            refused.refuse(problem);
            raise_refusal(g_invalid_params_error, operator_name, refused);
            return false;
        }
        out[name] = body;
    }
    return true;
}

//   一段文本 -> 解析好的**一份对象**：全仓只有一处（会话状态那一份与算子的答案那一半各调它一次）。
//   解析不开时那句具名拒绝住在算子层（与缺窗口 / 缺会话那三句同一处，见 operators/registry.h）：
//   控制端口也问同一句，所以"不是一份 JSON 对象"在两个出口逐字相同。
PyObject* parse_one_json_object(const std::string& name, const std::string& text);

//   answer_ran：这一份 dict 是**算子真的跑过**的那条路（拒绝那三条路是 false）。答案的数据那一半
//   只在跑过的那条路上交出去：拒绝 = 什么都没做，那一格也就没有（它不属于"拒绝"这一份的形状）。
PyObject* make_result_dict(const std::string& name, const OperatorResult& result, bool answer_ran = false) {
    PyObject* dict = PyDict_New();
    if (dict == nullptr) return nullptr;
    PyObject* log = PyList_New(0);
    if (log == nullptr) {
        Py_DECREF(dict);
        return nullptr;
    }
    for (const auto& line : result.log) {
        PyObject* item = PyUnicode_FromString(line.c_str());
        if (item == nullptr || PyList_Append(log, item) != 0) {
            Py_XDECREF(item);
            Py_DECREF(log);
            Py_DECREF(dict);
            return nullptr;
        }
        Py_DECREF(item);
    }
    PyObject* py_name = PyUnicode_FromString(name.c_str());
    if (py_name == nullptr) {
        Py_DECREF(log);
        Py_DECREF(dict);
        return nullptr;
    }
    PyDict_SetItemString(dict, "operator", py_name);
    PyDict_SetItemString(dict, "ok", result.ok ? Py_True : Py_False);
    PyDict_SetItemString(dict, "log", log);
    Py_DECREF(py_name);
    Py_DECREF(log);
    //   数据那一半：**只有声明了它的算子**（注册表上那一份声明，不重名）而且这一跑真的跑过才带。
    //   交出去的是**解析好的对象**，不是那段文本 —— 那条数据那一半走的是**同一处**解析
    //   （parse_one_json_object），所以"这段不是一份 JSON 对象"在每个出口都是同一句具名拒绝。
    if (answer_ran) {
        const Operator* declaration = Registry::instance().find(name);
        if (declaration != nullptr && declaration->answer_carries_data) {
            PyObject* data = parse_one_json_object(name, result.data_json);
            if (data == nullptr) {
                Py_DECREF(dict);
                return nullptr;
            }
            PyDict_SetItemString(dict, "data", data);
            Py_DECREF(data);
        }
    }
    return dict;
}

void raise_operator_failure(const std::string& name, const OperatorResult& result) {
    std::string message = "operator '" + name + "' failed (" + std::to_string(result.log.size()) + " log lines)";
    PyObject* dict = make_result_dict(name, result);
    PyObject* exc = PyObject_CallFunction(PyExc_RuntimeError, "s", message.c_str());
    if (exc != nullptr && dict != nullptr) {
        if (PyObject_SetAttrString(exc, "result", dict) != 0) PyErr_Clear();
        PyErr_SetObject(PyExc_RuntimeError, exc);
    }
    Py_XDECREF(exc);
    Py_XDECREF(dict);
}

//              * str(exc)        == CLI 那行文本（逐字相同：两侧都取入口放进 result.log 的同一行）
//              * exc.result      == {'operator', 'ok': False, 'log': [那行]}（与 ok=false 的算子同一形状）
//              * exc.exit_code   == 2 == CLI 在这个状态下的 rc（**类属性**，见 kRefusalTypes）
//   * 捕获住之后：进程码由脚本自己决定（逃生口，刻意不干预）。
void raise_refusal(PyObject* type, const std::string& name, const OperatorResult& result) {
    const std::string line = result.log.empty() ? std::string("refusal") : result.log.front();
    PyObject* dict = make_result_dict(name, result);
    PyObject* exc = PyObject_CallFunction(type, "s", line.c_str());
    if (exc != nullptr && dict != nullptr) {
        if (PyObject_SetAttrString(exc, "result", dict) != 0) PyErr_Clear();
        PyErr_SetObject(type, exc);
    }
    Py_XDECREF(exc);
    Py_XDECREF(dict);
}

// 拒绝 —— 用户自己造的、恰好带 exit_code 属性的异常不算（否则"脚本自己崩了"又能伪装成拒绝）。
int refusal_exit_code(PyObject* exc) {
    if (exc == nullptr || g_refusal_types == nullptr) return 0;
    const int matches = PyObject_IsInstance(exc, g_refusal_types);
    if (matches <= 0) {
        if (matches < 0) PyErr_Clear();   // 判不出来 => 不是拒绝；别把错误状态留给后面
        return 0;
    }
    PyObject* code = PyObject_GetAttrString(exc, "exit_code");
    if (code == nullptr) {
        PyErr_Clear();
        return 0;
    }
    long value = 0;
    if (PyLong_Check(code)) value = PyLong_AsLong(code);
    if (PyErr_Occurred() != nullptr) PyErr_Clear();
    Py_DECREF(code);
    return value > 0 ? static_cast<int>(value) : 0;
}

// 必须与 CLI 同码结束（rc = 那个拒绝的码，而不是 Python 未捕获异常的通用码 1 —— 那会让"拒绝"与
// "脚本自己崩了"混成一类）。捕获住之后脚本自己决定退出码（rc 由脚本负责），这是刻意的逃生口。
// 判据必须是**最后那个未捕获异常的种类**（它的 exit_code 类属性），不能在 raise 时记一个标记就完事：
// 脚本 catch 住拒绝之后再崩在别处（ValueError）时，"标记法"会错报 2 —— 那正好是反向的同一类混淆。
// PyErr_Print 把未捕获异常记进 sys.last_exc）-> 问 sys.last_exc 一次。
int uncaught_refusal_exit_code() {
    if (PyObject* pending = PyErr_Occurred()) return refusal_exit_code(pending);
    PyObject* sys_module = PyImport_ImportModule("sys");
    if (sys_module == nullptr) {
        PyErr_Clear();
        return 0;
    }
    PyObject* last = PyObject_GetAttrString(sys_module, "last_exc");
    Py_DECREF(sys_module);
    if (last == nullptr) {
        PyErr_Clear();
        return 0;
    }
    const int code = refusal_exit_code(last);
    Py_DECREF(last);
    return code;
}

PyObject* run_operator_from_python(PyObject* args, PyObject* kwargs) {
    if (PyTuple_Size(args) != 1 || !PyUnicode_Check(PyTuple_GetItem(args, 0))) {
        PyErr_SetString(PyExc_TypeError, "execute_operator(name, **params): name must be the only positional str");
        return nullptr;
    }
    const char* name = PyUnicode_AsUTF8(PyTuple_GetItem(args, 0));
    if (name == nullptr) return nullptr;

    Params params;
    if (!params_from_kwargs(name, kwargs, params)) return nullptr;

    // 参数表校验与 flag 适用域都在 mmdm::run_operator() 里判 —— 所以"这个算子不接受这个 flag"
    // 不可能只在命令行上被拦下（改之前 dump_bones/physics_probe 从这里调用是**静默成功**的）。
    OperatorResult result;
    std::string problem;
    switch (const RunStatus status = run_operator(name, params, result, &problem); status) {
        case RunStatus::UnknownOperator:
            raise_refusal(g_unknown_operator_error, name, result);
            return nullptr;
        case RunStatus::InvalidParams:
            raise_refusal(g_invalid_params_error, name, result);
            return nullptr;
        case RunStatus::FlagScopeRefused:
            raise_refusal(g_flag_scope_error, name, result);
            return nullptr;
        case RunStatus::NoExecute:
            PyErr_Format(PyExc_RuntimeError, "operator '%s' has no headless execute()", name);
            return nullptr;
        case RunStatus::Ok:
            break;
    }
    //   跑过了那一档有两格，而它们的码不同（拒绝 = 2、判定否 = 1）：那一格就在**答案**里，
    //   所以这里问的是它，不是 ok。
    if (result.refused) {
        raise_refusal(g_context_refused_error, name, result);
        return nullptr;
    }
    if (!result.ok) {
        raise_operator_failure(name, result);
        return nullptr;
    }
    return make_result_dict(name, result, /*answer_ran=*/true);
}

PyObject* py_execute_operator(PyObject* /*self*/, PyObject* args, PyObject* kwargs) {
    return run_operator_from_python(args, kwargs);
}

// 交互入口 = 同一条注册表 API，只是把「用哪条执行路径」这一次调用的参数取成 invoke。
// 前端不自己判断「这个算子在这儿能不能用」：问算子自己的 poll，答否就是一次具名拒绝。
PyObject* py_invoke_operator(PyObject* /*self*/, PyObject* args, PyObject* kwargs) {
    if (PyTuple_Size(args) != 1 || !PyUnicode_Check(PyTuple_GetItem(args, 0))) {
        PyErr_SetString(PyExc_TypeError, "invoke_operator(name, **params): name must be the only positional str");
        return nullptr;
    }
    const char* name = PyUnicode_AsUTF8(PyTuple_GetItem(args, 0));
    if (name == nullptr) return nullptr;

    Params params;
    if (!params_from_kwargs(name, kwargs, params)) return nullptr;

    //   这一次调用借的那份上下文：**有会话绑定的前端**（窗口控制台 / 脚本入口）从那次绑定借一份
    //   —— 哪几格由 session/session_borrow.cpp 那一处说，控制端口的 invoke 路借的是同一个地方，所以
    //   一个算子在两条路上看到的是同一个答复。没有绑定的那一侧（命令行那个程序）传空指针，那是
    //   "这个前端没有窗口"这个答复，算子自己的 poll 照旧具名拒绝。
    //   「这一段脚本点了名没有」（端口那条收尾据此把窗口推给会话）在这里交给前端：判定"哪几条
    //   点名要外观"只有一处（gui/session_executor.cpp 的 names_the_appearance），而只有**脚本**
    //   那条路问它 —— 端口自己那条 run_operator 不算（那条路径默认什么都不算，也就不会把"点了名"
    //   漏给下一条脚本）。
    if (g_session_access != nullptr) g_session_access->the_script_named(name);

    InteractionContext borrowed;
    InteractionContext* context = nullptr;
    if (g_session_access != nullptr) {
        g_session_access->borrow_interaction_context(name, &borrowed);
        context = &borrowed;
    }
    OperatorResult result;
    std::string problem;
    switch (const CallStatus status = call_operator(name, params, result, ExecutionPath::Invoke, context, &problem);
           status) {
        case CallStatus::UnknownOperator:
            raise_refusal(g_unknown_operator_error, name, result);
            return nullptr;
        case CallStatus::InvalidParams:
            raise_refusal(g_invalid_params_error, name, result);
            return nullptr;
        case CallStatus::FlagScopeRefused:
            raise_refusal(g_flag_scope_error, name, result);
            return nullptr;
        case CallStatus::ContextRefused:
            raise_refusal(g_context_refused_error, name, result);
            return nullptr;
        case CallStatus::NoInvoke:
            PyErr_Format(PyExc_RuntimeError,
                         "operator '%s' has no interactive entry: this front end offers execute only for it", name);
            return nullptr;
        case CallStatus::NoExecute:
            PyErr_Format(PyExc_RuntimeError, "operator '%s' has no headless execute()", name);
            return nullptr;
        case CallStatus::Ran:
            break;
    }
    //   同上：跑过了那一档里"这一跑是拒绝"与"跑了但判定否"是两格（2 与 1），而那一格在答案里。
    if (result.refused) {
        raise_refusal(g_context_refused_error, name, result);
        return nullptr;
    }
    if (!result.ok) {
        raise_operator_failure(name, result);
        return nullptr;
    }
    return make_result_dict(name, result, /*answer_ran=*/true);
}

PyMethodDef kMethods[] = {
    {"execute_operator", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(py_execute_operator)),
     METH_VARARGS | METH_KEYWORDS, "execute_operator(name, **params) -> dict"},
    {"invoke_operator", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(py_invoke_operator)),
     METH_VARARGS | METH_KEYWORDS, "invoke_operator(name, **params) -> dict (interactive only)"},
    {nullptr, nullptr, 0, nullptr},
};

PyModuleDef kModuleDef = {
    PyModuleDef_HEAD_INIT,
    "mmdm",
    kModuleDoc,
    -1,
    kMethods,
    nullptr,
    nullptr,
    nullptr,
    nullptr,
};

PyObject* PyInit_mmdm() {
    PyObject* module = PyModule_Create(&kModuleDef);
    if (module == nullptr) return nullptr;
    PyObject* module_dict = PyModule_GetDict(module);   // 借用引用（module 自己拥有它）
    PyObject* defined = PyRun_String(kRefusalTypes, Py_file_input, module_dict, module_dict);
    if (defined == nullptr) {
        Py_DECREF(module);
        return nullptr;
    }
    Py_DECREF(defined);
    g_flag_scope_error = PyObject_GetAttrString(module, "FlagScopeError");
    g_invalid_params_error = PyObject_GetAttrString(module, "InvalidParamsError");
    g_unknown_operator_error = PyObject_GetAttrString(module, "UnknownOperatorError");
    g_context_refused_error = PyObject_GetAttrString(module, "ContextRefusedError");
    if (g_flag_scope_error != nullptr && g_invalid_params_error != nullptr &&
        g_unknown_operator_error != nullptr && g_context_refused_error != nullptr) {
        g_refusal_types = PyTuple_Pack(4, g_flag_scope_error, g_invalid_params_error, g_unknown_operator_error,
                                       g_context_refused_error);
    }
    if (g_refusal_types == nullptr) {
        Py_XDECREF(g_flag_scope_error);
        Py_XDECREF(g_invalid_params_error);
        Py_XDECREF(g_unknown_operator_error);
        Py_XDECREF(g_context_refused_error);
        g_flag_scope_error = nullptr;
        g_invalid_params_error = nullptr;
        g_unknown_operator_error = nullptr;
        g_context_refused_error = nullptr;
        Py_DECREF(module);
        return nullptr;
    }
    return module;
}

std::FILE* open_script(const std::string& path) {
#ifdef _WIN32
    const int wide_len = MultiByteToWideChar(CP_UTF8, 0, path.c_str(), -1, nullptr, 0);
    if (wide_len > 0) {
        std::vector<wchar_t> wide(static_cast<std::size_t>(wide_len));
        MultiByteToWideChar(CP_UTF8, 0, path.c_str(), -1, wide.data(), wide_len);
        std::FILE* fp = _wfopen(wide.data(), L"rb");
        if (fp != nullptr) return fp;
    }
#endif
    return std::fopen(path.c_str(), "rb");
}

bool pth_line(const std::string& raw, const std::string& base, std::vector<std::string>& entries,
              std::string& error) {
    std::string text = raw;
    while (!text.empty() && (text.back() == ' ' || text.back() == '\t')) text.pop_back();
    std::size_t first = 0;
    while (first < text.size() && (text[first] == ' ' || text[first] == '\t')) ++first;
    text = text.substr(first);
    if (text.empty() || text[0] == '#') return true;
    if (text.compare(0, 7, "import ") == 0) {
        error = "the python3XX._pth holds an import line this implementation does not support (the official "
                "embeddable package ships none): " + text;
        return false;
    }
    const bool absolute = (text.size() >= 2 && text[1] == ':') || text[0] == '/' || text[0] == '\\';
    entries.push_back(absolute ? text : base + "/" + text);
    return true;
}


//   * 相对路径按 ._pth 文件自己所在目录解析（这就是为什么 "." 表示 home 自己）；
// 不认识的形状**不改写**："import ..." 那类行 CPython 会当成 importlib 的 import 处理，
// 本仓库不带，于是这里点名拒绝 —— 静默跳过就是"标准库悄悄少了东西"。
bool read_pth(const std::string& path, std::vector<std::string>& entries, std::string& error) {
    std::FILE* fp = open_script(path);
    if (fp == nullptr) {
        error = "cannot read python3XX._pth: " + path;
        return false;
    }
    const std::string base = path.substr(0, path.find_last_of('/'));
    std::string line;
    int c = 0;
    while ((c = std::fgetc(fp)) != EOF) {
        if (c == '\n') {
            if (!pth_line(line, base, entries, error)) { std::fclose(fp); return false; }
            line.clear();
            continue;
        }
        if (c != '\r') line.push_back(static_cast<char>(c));
    }
    if (!line.empty() && !pth_line(line, base, entries, error)) { std::fclose(fp); return false; }
    std::fclose(fp);
    return true;
}

std::string u8(const std::vector<std::string>& lines) {
    std::string out;
    for (const std::string& line : lines) {
        out += line;
        out += "\n";
    }
    return out;
}

// 官方包的命名规则是 python<major><minor>（主版本与次版本直接相连，中间那个点去掉）。
// 这个 "3" 少写过一次：文件名会变成 python14._pth ⇒ ._pth 找不到 ⇒ sys.path 为空 ⇒
// 初始化死在 Failed to import encodings —— 与一份"运行时不存在"长得一模一样。
std::string pth_file_for(const std::string& home, const std::string& abi) {
    if (home.empty()) return std::string();
    const std::size_t dot = abi.find('.');
    if (dot == std::string::npos || dot + 1 >= abi.size()) return std::string();
    std::string out = home;
    out += static_cast<char>(47);   // "/" 写成字符码，避开字面量里意外的转义
    out += "python";
    out += abi.substr(0, dot);
    out += abi.substr(dot + 1);
    out += "._pth";
    return out;
}

// ============================================================================
// 缺什么就报什么：这几句话是**那个**前端要交出去的具名拒绝
// ============================================================================

//   一个会话蕴含一个窗口（窗口持有会话）。所以「缺窗口」「缺会话」这两句拒绝都问注册表那
//   **唯一**的一份实现（operators/registry.cpp 的 missing_context_reason）⇒ 同一件拒绝在
//   命令行、在控制台、在端口上是**逐字相同**的那一句，而不是每个前端各写一遍（前端一写就漂）。
std::string no_session_refusal_impl(const std::string& what)
{
    return missing_context_reason(kNeedsSession, what);
}

std::string no_window_refusal_impl(const std::string& what)
{
    return missing_context_reason(kNeedsWindow, what);
}

}  // namespace

std::string no_session_refusal(const std::string& what) { return no_session_refusal_impl(what); }

std::string no_window_refusal(const std::string& what) { return no_window_refusal_impl(what); }

namespace {

//   「一段文本 -> 解析好的一份对象」**只有这一处**实现：算子答案的数据那一半调它。解析用的是
//   **运行期那个解释器自己的 json.loads**（标准库在运行期里），C++ 这边不手搓第二个 JSON 解析器
//   —— 两份解析器迟早会漂，而漂掉的那一份给出的对象没人判得出来。
//
//   解析不了**、或解析得回来但那不是一份对象**（数组 / 数字 / 字符串 / null）= **具名拒绝**（与缺窗口 /
//   缺会话同一条路：ContextRefusedError、exit_code 2）。那串字节是同一个可执行文件自己拼的，拼坏了是
//   bug，**不退回一段文本** —— 退回文本（或退回一份数组）会让调用方在下标访问那一行才炸
//   （"string indices must be integers"），而那时离原因已经很远了。
PyObject* parse_one_json_object(const std::string& name, const std::string& text)
{
    PyObject* json_module = PyImport_ImportModule("json");
    if (json_module == nullptr) {
        PyErr_Clear();
        PyErr_SetString(g_context_refused_error, not_one_json_object_refusal(name).c_str());
        return nullptr;
    }
    PyObject* parsed = PyObject_CallMethod(json_module, "loads", "s#", text.c_str(),
                                          static_cast<Py_ssize_t>(text.size()));
    Py_DECREF(json_module);
    if (parsed == nullptr) {
        PyErr_Clear();   // 解析器自己的异常不交给调用方：那句拒绝的措辞只写在这一份里
        PyErr_SetString(g_context_refused_error, not_one_json_object_refusal(name).c_str());
        return nullptr;
    }
    //   解析得回来**但不是一份对象**（数组 / 数字 / 字符串 / null）走同一条路：那句话说的是
    //   "is not one JSON object"，所以"解析得开"不算过关 —— 会话状态按定义就是一份对象，
    //   交一份数组给调用方，他一样要等到自己那一行下标访问才炸。
    if (!PyDict_Check(parsed)) {
        Py_DECREF(parsed);
        PyErr_SetString(g_context_refused_error, not_one_json_object_refusal(name).c_str());
        return nullptr;
    }
    return parsed;
}

}  // namespace

namespace {

//   两个出口都登记进 inittab：算子层那一个永远在；界面层那一个在**这个前端有它的时候**是真的，
//   否则是那一次具名拒绝（import 当场失败，说的不是"这个名字不存在"）。两处起停（脚本入口那条路
//   与窗口那个长活解释器）共用这一份 ⇒ "这个前端有没有第二层"只有一个答案。
std::string register_python_modules()
{
    if (PyImport_AppendInittab(python_module_name(), PyInit_mmdm) != 0) {
        return "cannot register the embedded '" + std::string(python_module_name()) + "' module";
    }
    if (PyImport_AppendInittab(ui_python_module_name(), ui_python_module_init()) != 0) {
        return "cannot register the embedded '" + std::string(ui_python_module_name()) + "' module";
    }
    return std::string();
}

}  // namespace

int run_python_script(const std::string& script_path, const std::vector<std::string>& script_args) {
    const PythonRuntime runtime = resolve_python_runtime();
    if (!runtime.error.empty()) {
        std::fprintf(stderr, "%s\n", runtime.error.c_str());
        return exit_code_refused();   // 拒绝 = 2，问那一份定义（不再写字面量）
    }
    // python3XX.dll 住在 <exe 旁>/python/ 里，而加载器不会去那里找它：
    // 第一次用到 CPython **之前**必须先把那个目录登记给加载器（exe 链接了 /DELAYLOAD 就是为了这一刻）。
    register_python_runtime_dll_dir(runtime);
    // 回退是**可见**的：静默沿用构建机路径正是要消灭的失败模式。
    if (!runtime.fallback_note.empty()) {
        std::fprintf(stderr, "[WARN] %s\n", runtime.fallback_note.c_str());
    }

    std::FILE* fp = open_script(script_path);
    if (fp == nullptr) {
        std::fprintf(stderr, "[FAIL] cannot open python script: %s\n", script_path.c_str());
        return exit_code_refused();
    }

    std::vector<std::string> argv_strings;
    argv_strings.push_back(script_path);
    argv_strings.insert(argv_strings.end(), script_args.begin(), script_args.end());
    std::vector<char*> argv;
    argv.reserve(argv_strings.size());
    for (auto& s : argv_strings) argv.push_back(const_cast<char*>(s.c_str()));

    PyConfig config;
    PyConfig_InitPythonConfig(&config);
    config.parse_argv = 0;  // sys.argv 自己给，别让 CPython 去解析命令行
    if (const std::string problem = prepare_python_config(&config, runtime); !problem.empty()) {
        std::fprintf(stderr, "[FAIL] %s\n", problem.c_str());
        std::fclose(fp);
        PyConfig_Clear(&config);
        return exit_code_refused();
    }
    PyStatus status = PyConfig_SetBytesArgv(&config, static_cast<int>(argv.size()), argv.data());
    if (PyStatus_Exception(status)) {
        std::fclose(fp);
        PyConfig_Clear(&config);
        Py_ExitStatusException(status);
    }

    if (const std::string register_problem = register_python_modules(); !register_problem.empty()) {
        std::fprintf(stderr, "[FAIL] %s\n", register_problem.c_str());
        std::fclose(fp);
        PyConfig_Clear(&config);
        return exit_code_refused();
    }

    status = Py_InitializeFromConfig(&config);
    PyConfig_Clear(&config);
    if (PyStatus_Exception(status)) {
        std::fclose(fp);
        Py_ExitStatusException(status);  // 打印原因并以非 0 结束
    }

    std::printf("[INFO] embedded CPython %s (home=%s)\n", Py_GetVersion(), runtime.home.c_str());
    std::fflush(stdout);

    int rc = PyRun_SimpleFileExFlags(fp, script_path.c_str(), 0, nullptr);
    std::fclose(fp);
    if (rc == -1) {
        const int refusal = uncaught_refusal_exit_code();
        if (PyErr_Occurred() != nullptr) PyErr_Print();   // 与 PyRun_SimpleFileExFlags 同一处理
        rc = refusal > 0 ? refusal : 1;
    }
    if (rc != 0) std::fprintf(stderr, "[FAIL] python script failed: %s (exit %d)\n", script_path.c_str(), rc);

    if (Py_FinalizeEx() < 0 && rc == 0) rc = 1;
    return rc;
}


void set_session_access(SessionAccess* access) { g_session_access = access; }
void clear_session_access() { g_session_access = nullptr; }
SessionAccess* bound_session_access() { return g_session_access; }

namespace {

//   解释器是**进程里一份**：控制台要一个长活的命名空间，命令行脚本入口要一次性的。
//   起停都走这一个引用计数，于是「起一次」只有一份实现（同一份 sys.path 口径），而嵌套
//   持有（脚本入口那一层与执行器那一层各持一个）不会互相 Finalize。
int g_python_users = 0;
PyObject* g_main_module = nullptr;

}  // namespace

PythonHost::PythonHost()
{
    if (g_python_users > 0) {   // 已经在跑：只加一次引用
        ++g_python_users;
        main_module_ = g_main_module;
        return;
    }
    const PythonRuntime runtime = resolve_python_runtime();
    if (!runtime.error.empty()) {
        std::fprintf(stderr, "%s\n", runtime.error.c_str());
        problem_ = runtime.error;
        return;
    }
    // python3XX.dll 住在 <exe 旁>/python/ 里，而加载器不会去那里找它：
    // 第一次用到 CPython **之前**必须先把那个目录登记给加载器。
    register_python_runtime_dll_dir(runtime);
    // 回退是**可见**的：静默沿用构建机路径正是要消灭的失败模式。
    if (!runtime.fallback_note.empty()) {
        std::fprintf(stderr, "[WARN] %s\n", runtime.fallback_note.c_str());
    }

    PyConfig config;
    PyConfig_InitPythonConfig(&config);
    config.parse_argv = 0;   // sys.argv 自己给，别让 CPython 去解析命令行
    const std::string config_problem = prepare_python_config(&config, runtime);
    if (!config_problem.empty()) {
        std::fprintf(stderr, "[FAIL] %s\n", config_problem.c_str());
        PyConfig_Clear(&config);
        problem_ = config_problem;
        return;
    }
    if (const std::string why = register_python_modules(); !why.empty()) {
        std::fprintf(stderr, "[FAIL] %s\n", why.c_str());
        PyConfig_Clear(&config);
        problem_ = why;
        return;
    }
    const PyStatus status = Py_InitializeFromConfig(&config);
    PyConfig_Clear(&config);
    if (PyStatus_Exception(status)) {
        Py_ExitStatusException(status);   // 打印原因并以非 0 结束
        problem_ = status.err_msg != nullptr ? std::string(status.err_msg)
                                             : std::string("cannot initialize the embedded interpreter");
        return;
    }
    std::printf("[INFO] embedded CPython %s (home=%s)\n", Py_GetVersion(), runtime.home.c_str());
    std::fflush(stdout);
    g_main_module = PyImport_AddModule("__main__");   // 借用引用
    main_module_ = g_main_module;
    ++g_python_users;
}

PythonHost::~PythonHost()
{
    if (!problem_.empty() || g_python_users == 0) return;   // 没起来就没什么可停的
    --g_python_users;
    if (g_python_users > 0) return;
    g_main_module = nullptr;
    if (Py_FinalizeEx() < 0) {
        std::fprintf(stderr, "[WARN] the embedded interpreter did not finalize cleanly\n");
    }
}

PyObject* PythonHost::fresh_globals() const
{
    if (main_module_ == nullptr) return nullptr;
    PyObject* dict = PyDict_New();
    if (dict == nullptr) return nullptr;
    //   __builtins__ 必须真的塞进去：这份命名空间不是 __main__.__dict__，不会自动有它。
    PyObject* builtins = PyEval_GetBuiltins();
    if (builtins != nullptr && PyDict_SetItemString(dict, "__builtins__", builtins) != 0) {
        Py_DECREF(dict);
        return nullptr;
    }
    return dict;
}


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
    line.code = mmdm::gui::fold_line(code);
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
    line.verdict = mmdm::gui::fold_line(verdict);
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

// 关键是它**不加载 CPython**（可以在"连不上运行时"的机器上跑，判据才有得判）。
// <home>/python3XX._pth 那几行给。实测在 embeddable 前缀上设 config.home 会**绕过** ._pth
// （CPython 转而去找 <home>/Lib、<home>/../Lib 那套 stock 布局）=> sys.path 是空的，
// 初始化直接死在 Failed to import encodings module。
//   ① 先设 config.home（于是 sys.prefix 指向我们那一份运行时）；
//   ② 调一次 PyConfig_Read()（Py_Main 也这么做；它把内部状态准备好）；
//   ③ 再按官方语义读 <home>/python3XX._pth，把里面的路径**追加**到 module_search_paths；
//   ④ 最后才 Py_InitializeFromConfig()。
//   * 只设 home               => sys.path = []，Failed to import encodings module；
//   * home + Read + 追加      => sys.path = [<home>/python314.zip, <home>]，JSON 可用，rc=0。
// 为什么自己读 ._pth 而不 shell 出去问 python.exe：包里那个 python.exe 是**可选**的
// 而判据只依赖盘上的文件；自己读也让用了哪几行可点名。
std::string prepare_python_config(PyConfig* config, const PythonRuntime& runtime) {
    if (config == nullptr) return "prepare_python_config: config is a null pointer";
    if (runtime.home.empty()) return "prepare_python_config: no runtime home was selected";

    if (PyStatus status = PyConfig_SetBytesString(config, &config->home, runtime.home.c_str());
        PyStatus_Exception(status)) {
        return std::string("cannot set config.home: ") + (status.err_msg ? status.err_msg : "(no message)");
    }

    // CPython 走的是另一条初始化分支（实测报 error reading frozen getpath.py）。
    PyStatus read_status = PyConfig_Read(config);
    if (PyStatus_Exception(read_status)) {
        return std::string("PyConfig_Read failed: ") +
               (read_status.err_msg ? read_status.err_msg : "(no message)");
    }

    // 判据是**按 ABI 算出来的那个文件名在不在**，而不是「随便有个 ._pth 就算」：
    // embeddable 包里它就叫 python3XX._pth，而「XX 与 exe 编出来的 ABI 不一致」正是失败模式之一。
    const std::string pth = pth_file_for(runtime.home, runtime.version);
    if (pth.empty()) {
        return "the selected runtime's ABI cannot be read, so the ._pth name cannot be computed: " + runtime.home;
    }
    if (!file_exists(pth)) return std::string();   // stock 布局本来就没有它
    std::vector<std::string> entries;
    std::string error;
    if (!read_pth(pth, entries, error)) return error;
    if (entries.empty()) {
        return "python3XX._pth holds no path at all: " + pth +
               " (the standard library will not be found; that is a broken runtime, not something a fallback can repair)";
    }
    for (const std::string& entry : entries) {
        wchar_t* wide = Py_DecodeLocale(entry.c_str(), nullptr);
        if (wide == nullptr) return "Py_DecodeLocale cannot decode this path: " + entry;
        if (PyStatus status = PyWideStringList_Append(&config->module_search_paths, wide);
            PyStatus_Exception(status)) {
            PyMem_RawFree(wide);
            return std::string("cannot append to module_search_paths: ") + entry + ": " +
                   (status.err_msg ? status.err_msg : "(no message)");
        }
    }
    config->module_search_paths_set = 1;
    return std::string();
}
int print_python_info(std::ostream& out, std::ostream& err) {
    const PythonRuntime runtime = resolve_python_runtime();
    for (const std::string& line : render_python_runtime(runtime)) out << line << "\n";
    if (!runtime.error.empty()) {
        err << runtime.error << "\n";
        return exit_code_refused();   // 「跑不起来这份运行时」是拒绝：什么都没做（不是字面量 2）
    }
    return exit_code_judged(true);
}

// ---- 模块表面：机器可读的出口与包里那份文档都读这两张表 ----

const char* python_module_name() { return "mmdm"; }

const std::vector<PythonEntryDecl>& python_module_entries() {
    static const std::vector<PythonEntryDecl> table = {
        // 名字与 kMethods 里那两行逐字相同（那两行才是「模块里真的有这两个可调用」的定义）。
        {"execute_operator", false,
         "run one operator with pure parameters (the same entry the command line uses)"},
        {"invoke_operator", true,
         "run one operator's interactive entry on the host's session; the operator's own poll is asked first"},
    };
    return table;
}

const std::vector<PythonRefusalDecl>& python_module_refusals() {
    static const std::vector<PythonRefusalDecl> table = {
        {kUnknownOperatorErrorName, "KeyError", CallStatus::UnknownOperator},
        {kInvalidParamsErrorName, "KeyError", CallStatus::InvalidParams},
        {kFlagScopeErrorName, "RuntimeError", CallStatus::FlagScopeRefused},
        {kContextRefusedErrorName, "RuntimeError", CallStatus::ContextRefused},
    };
    return table;
}

const PythonRefusalDecl& python_module_refusal(CallStatus status) {
    for (const PythonRefusalDecl& row : python_module_refusals()) {
        if (row.status == status) return row;
    }
    //   表里没有这一行时给的是**一行空名字**，不是一个猜出来的名字：读的人按"名字为空"当场判得出来
    //   （机读出口上那一行于是没有类名），"两个出口给了两个拒绝族"那件事瞒不住。
    static const PythonRefusalDecl kNone{"", "", CallStatus::Ran};
    return kNone;
}

// ---- 界面层那一层的出口（`mmdm_gui`）：名字在这里，实现在界面层那一侧 ----

namespace {

//   没有窗口层的前端里 `mmdm_gui` 的**那一次拒绝**：import 当场失败，并说清这个前端没有那一层。
//   它刻意不是 CPython 那句 "No module named ..." —— 那句话把"名字打错"与"这一版没有这一层"说成
//   同一件事，而这两件事必须分得开。
//   那句话本身（以及"这一版把界面层拼进的是链它的那个前端"这个事实）只有**一处**出处：算子层那一句
//   具名理由。这里只报"是谁在拒绝"，而那个名字同样只有一处（模块名那一处）—— 前端不再自己拼一份。
PyObject* absent_ui_python_module_init()
{
    const std::string sentence = missing_interface_layer_reason(ui_python_module_name());
    PyErr_SetString(PyExc_ImportError, sentence.c_str());
    return nullptr;
}

}  // namespace

const char* ui_python_module_name() { return "mmdm_gui"; }

void register_ui_python_module(PythonModuleInit init, const std::vector<PythonEntryDecl>& entries,
                               const std::vector<PythonRefusalDecl>& refusals)
{
    g_ui_module_init = init;
    g_ui_module_entries = &entries;
    g_ui_module_refusals = &refusals;
}

bool ui_python_module_present() { return g_ui_module_init != nullptr; }

PythonModuleInit ui_python_module_init()
{
    return g_ui_module_init != nullptr ? g_ui_module_init : absent_ui_python_module_init;
}

const std::vector<PythonEntryDecl>& ui_python_module_entries()
{
    static const std::vector<PythonEntryDecl> kNone;
    return g_ui_module_entries != nullptr ? *g_ui_module_entries : kNone;
}

const std::vector<PythonRefusalDecl>& ui_python_module_refusals()
{
    static const std::vector<PythonRefusalDecl> kNone;
    return g_ui_module_refusals != nullptr ? *g_ui_module_refusals : kNone;
}

}  // namespace mmdm
