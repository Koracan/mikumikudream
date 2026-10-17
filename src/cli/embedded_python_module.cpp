//   `mmdm` 与 `mmdm_gui` 这两个 Python 出口的**那一面**：模块自己的定义（那份文档、那一族拒绝类、
//   两个可调用）与那两张声明表（机读出口与包里那份文档读的就是它们），以及界面层那一层的名字
//   与登记 —— 没有那一层的前端里 import 那一步是一次具名拒绝。一次执行的执行器在
//   embedded_python.cpp，解释器起停在 embedded_python_host.cpp。
#include "cli/embedded_python.h"
#include "cli/embedded_python_internal.h"

#include <string>
#include <vector>

#include "core/switch.h"
#include "operators/interaction_context.h"   // 这一次调用借的那份上下文（算子层的借用接口）
#include "operators/registry.h"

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

}  // namespace

//   上面那四个类组成的元组。它住在这个具名名字空间里（原来是同一个编译单元的匿名名字空间）：
//   未捕获异常的分类那一份读的是**同一格**，所以它要跨文件可见 —— 定义仍然只有这一处。
PyObject* g_refusal_types = nullptr;   // (上面四个,) —— "这是不是拒绝"只问这一句

namespace {

//   一次具名拒绝的那一份答案：唯一那个写法（OperatorResult::refuse）加唯一那一族拒绝类。
//   声明在这里，因为参数那一侧（它要先问"这个值收不下吗"）比它的定义早。
void raise_refusal(PyObject* type, const std::string& name, const OperatorResult& result);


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
        const Operator* the_operator = Registry::instance().find(name);
        if (the_operator != nullptr && the_operator->declaration.answer_carries_data) {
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

PyObject* run_operator_from_python(PyObject* args, PyObject* kwargs) {
    if (PyTuple_Size(args) != 1 || !PyUnicode_Check(PyTuple_GetItem(args, 0))) {
        PyErr_SetString(PyExc_TypeError, "execute_operator(name, **params): name must be the only positional str");
        return nullptr;
    }
    const char* name = PyUnicode_AsUTF8(PyTuple_GetItem(args, 0));
    if (name == nullptr) return nullptr;

    Params params;
    if (!params_from_kwargs(name, kwargs, params)) return nullptr;

    // 参数表校验与 flag 适用域都在 mmdm::call_operator() 里判 —— 所以"这个算子不接受这个 flag"
    // 不可能只在命令行上被拦下（改之前 dump_bones/physics_probe 从这里调用是**静默成功**的）。
    // 状态那七格逐个处理（与命令行那一处同一个枚举、同样**没有 default**）：漏一格就是把一句具名
    // 拒绝静默换成另一档。
    OperatorResult result;
    std::string problem;
    switch (const CallStatus status = call_operator(name, params, result, Way::Execute, nullptr, &problem);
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
        //   无头这条路上到不了（gate 只在交互那条路上问上下文的规则）：到了也是一次拒绝，与交互那个
        //   出口同一个类（"这个上下文里不能跑"）。
        case CallStatus::ContextRefused:
            raise_refusal(g_context_refused_error, name, result);
            return nullptr;
        case CallStatus::NoExecute:
            PyErr_Format(PyExc_RuntimeError, "operator '%s' has no headless execute()", name);
            return nullptr;
        //   同上，无头这条路上到不了：它说的是"这条算子没有交互那条入口"。
        case CallStatus::NoInvoke:
            PyErr_Format(PyExc_RuntimeError,
                         "operator '%s' has no interactive entry: this front end offers execute only for it", name);
            return nullptr;
        case CallStatus::Ran:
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
// 前端不自己判断「这个算子在这儿能不能用」：问算子自己那一条上下文规则，答否就是一次具名拒绝。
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
    //   "这个前端没有窗口"这个答复，算子自己的上下文规则照旧具名拒绝。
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
    switch (const CallStatus status = call_operator(name, params, result, Way::Invoke, context, &problem);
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

}  // namespace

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

// ---- 模块表面：机器可读的出口与包里那份文档都读这两张表 ----

const char* python_module_name() { return "mmdm"; }

const std::vector<PythonEntryDecl>& python_module_entries() {
    static const std::vector<PythonEntryDecl> table = {
        // 名字与 kMethods 里那两行逐字相同（那两行才是「模块里真的有这两个可调用」的定义）。
        {"execute_operator", false,
         "run one operator with pure parameters (the same entry the command line uses)"},
        {"invoke_operator", true,
         "run one operator's interactive entry on the host's session; which parameters this way honours"
         " and whether the context is enough are both settled before anything runs"},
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
