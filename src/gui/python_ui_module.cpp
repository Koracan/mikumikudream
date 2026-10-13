//   界面层那一层的 Python 出口（`mmdm_gui`）：这一层自己的入口住在这里，不在算子层那个模块里。
//
//   这是"两层各自有出口"的界面层那一半：算子层那些入口（execute_operator / invoke_operator）住在
//   算子层那一侧，而"问一句 / 要一个路径"这类**窗口自己的事**住在这里。于是算子层的出口不依赖窗口
//   那一层：没有窗口的前端里这个模块在 import 期就具名拒绝，而那一句判词住在算子层那一侧（它是
//   "这个前端没有这一层"唯一的那处出处）。
//
//   能力以**模块入口**的形式给出（不是往脚本命名空间里塞回调，也不是当参数传）：一条内置脚本
//   `import mmdm_gui` 之后就调它。答复由**驱动方**喂（那一条答案队列，与窗口点对话框那条路同一个
//   来源）—— 这一层自己不去点对话框，也不猜一个默认答案；没有答复就是一次具名拒绝（什么都没做）。
#include "cli/embedded_python.h"

#include <Python.h>

#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

//   mmdm.ContextRefusedError：**同一个类对象**，不是这里的第二份定义。于是两个出口给出的拒绝是
//   同一族（脚本 `except mmdm.ContextRefusedError` 接得住界面层这里的拒绝），而且那个名字全仓
//   仍然只写了一次。
PyObject* g_context_refused = nullptr;

const char kModuleDoc[] =
    "mmdm_gui: the window layer's own entries for the Python this front end is driving.\n"
    "\n"
    "ask_choice(question, options) -> str\n"
    "  Asks one question whose answers are the ones in options, and returns the answer. The\n"
    "  answer is fed by whatever drives this front end (the answer queue); when there is no\n"
    "  answer that is a named refusal and nothing was done - nothing is guessed or defaulted.\n"
    "ask_path(kind) -> str\n"
    "  Asks for one path the way the window's own file dialog does (kind names one of the\n"
    "  declared kinds of dialog); the answer comes from the same queue and is checked by the\n"
    "  same code the window's own dialogs go through.\n"
    "\n"
    "This module exists only where the window layer does: in a front end with no window layer\n"
    "the import itself fails by name (\"this front end has no window layer\").";

//   * 这一层**有**出口这件事由这一侧声明：登记之后算子层那一侧才说得出来这个前端有第二层。命令行
//     那个程序里没有人登记（它不链这一层）⇒ 那个前端里 `import mmdm_gui` 是那一次具名拒绝，
//     机读出口里那一块整个缺席。
//   * 登记的是**实现**（初始化函数与那两张声明表）：名字只有算子层那一处（没有那一层的前端照样要
//     说得出来它叫什么），所以这里不摆第二个名字字面量。
//   * 表里的那一行拒绝是从算子层那张表里**取**的（按状态），不是抄一个类名：两个出口给的拒绝族
//     因此不可能漂成两族。
const std::vector<PythonEntryDecl>& ui_entries()
{
    static const std::vector<PythonEntryDecl> table = {
        {"ask_choice", true,
         "ask the person one question out of a closed set of answers and wait for the answer"},
        {"ask_path", true, "ask the person for a path, the way the window's own file dialog does"},
    };
    return table;
}

const std::vector<PythonRefusalDecl>& ui_refusals()
{
    static const std::vector<PythonRefusalDecl> table = {
        mmdm::python_module_refusal(CallStatus::ContextRefused),
    };
    return table;
}

//   一段答复要原样打出来的那几行（谁在问、答复从哪来、取了第几个）：走**这一次执行的**标准输出
//   （执行器把 sys.stdout 换成"写穿 + 记账"的那一个），于是控制台面板、脚本入口与控制端口
//   都看得到同一份文本。
void write_report(const std::vector<std::string>& lines)
{
    if (lines.empty()) return;
    PyObject* stream = PySys_GetObject("stdout");   // 借用引用
    if (stream == nullptr || stream == Py_None) return;
    for (const std::string& line : lines) {
        PyObject* written = PyObject_CallMethod(stream, "write", "s", (line + "\n").c_str());
        if (written == nullptr) {
            PyErr_Clear();   // 报告打不出去不该把这一条答复变成别的东西
            return;
        }
        Py_DECREF(written);
    }
}

//   答复 -> 交回脚本的那一格：拒绝（什么都没做）抛那一族的拒绝类，答复是一个字符串。
PyObject* deliver(const mmdm::UiAskAnswer& answer)
{
    write_report(answer.report);
    if (answer.refused) {
        PyErr_SetString(g_context_refused, answer.refusal.c_str());
        return nullptr;
    }
    return PyUnicode_FromString(answer.answer.c_str());
}

//   这一次执行绑的那个前端（没有绑定 = 这一次执行没有窗口那一层可借）。这与"缺窗口"是**同一件事**，
//   所以句子问那唯一一份判词，不在这一侧另写一句。
PyObject* refuse_without_a_window_layer(const char* entry)
{
    PyErr_SetString(g_context_refused, mmdm::no_window_refusal(entry).c_str());
    return nullptr;
}

PyObject* py_ask_choice(PyObject* /*self*/, PyObject* args)
{
    PyObject* question = nullptr;
    PyObject* options = nullptr;
    if (!PyArg_UnpackTuple(args, "ask_choice", 2, 2, &question, &options)) return nullptr;
    if (!PyUnicode_Check(question)) {
        PyErr_SetString(PyExc_TypeError, "ask_choice(question, options): question must be a str");
        return nullptr;
    }
    const char* asked = PyUnicode_AsUTF8(question);
    if (asked == nullptr) return nullptr;
    std::vector<std::string> answers;
    PyObject* iterator = PyObject_GetIter(options);
    if (iterator == nullptr) {
        PyErr_Clear();
        PyErr_SetString(PyExc_TypeError,
                        "ask_choice(question, options): options must be a sequence of str");
        return nullptr;
    }
    while (PyObject* item = PyIter_Next(iterator)) {
        if (!PyUnicode_Check(item)) {
            Py_DECREF(item);
            Py_DECREF(iterator);
            PyErr_SetString(PyExc_TypeError,
                            "ask_choice(question, options): every answer in options must be a str");
            return nullptr;
        }
        const char* body = PyUnicode_AsUTF8(item);
        if (body == nullptr) {
            Py_DECREF(item);
            Py_DECREF(iterator);
            return nullptr;
        }
        answers.push_back(body);
        Py_DECREF(item);
    }
    Py_DECREF(iterator);
    if (PyErr_Occurred() != nullptr) return nullptr;
    if (answers.empty()) {
        //   一个答案都不收的问题没有答案可给：这不是"随便挑一个"，是一条说清了的拒绝。
        PyErr_SetString(PyExc_ValueError,
                        "ask_choice(question, options): options is empty, so this question cannot be "
                        "answered; name the answers it takes");
        return nullptr;
    }
    SessionBinding* binding = bound_session_binding();
    if (binding == nullptr) return refuse_without_a_window_layer("mmdm_gui.ask_choice");
    return deliver(binding->ask_choice(asked, answers));
}

PyObject* py_ask_path(PyObject* /*self*/, PyObject* args)
{
    PyObject* kind = nullptr;
    if (!PyArg_UnpackTuple(args, "ask_path", 1, 1, &kind)) return nullptr;
    if (!PyUnicode_Check(kind)) {
        PyErr_SetString(PyExc_TypeError, "ask_path(kind): kind must be a str");
        return nullptr;
    }
    const char* named = PyUnicode_AsUTF8(kind);
    if (named == nullptr) return nullptr;
    SessionBinding* binding = bound_session_binding();
    if (binding == nullptr) return refuse_without_a_window_layer("mmdm_gui.ask_path");
    return deliver(binding->ask_path(named));
}

PyMethodDef kMethods[] = {
    {"ask_choice", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(py_ask_choice)),
     METH_VARARGS, "ask_choice(question, options) -> str: ask one question and return the answer"},
    {"ask_path", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(py_ask_path)),
     METH_VARARGS, "ask_path(kind) -> str: ask for one path of that kind of file dialog"},
    {nullptr, nullptr, 0, nullptr},
};

PyModuleDef kModuleDef = {
    PyModuleDef_HEAD_INIT,
    mmdm::ui_python_module_name(),   // 名字只有算子层那一处（没有窗口的前端也要说得出来它叫什么）
    kModuleDoc,
    -1,
    kMethods,
    nullptr,
    nullptr,
    nullptr,
    nullptr,
};

}  // namespace

//   这个出口**依赖算子层**：拒绝那一族的类住在那一边（名字与判词都只有一处），这里拿到的是同一个
//   类对象，并把它也挂在自己身上 —— 于是 mmdm_gui.ContextRefusedError is mmdm.ContextRefusedError，
//   脚本接一个 except 就能接住两个出口给的同一种拒绝。
PyObject* PyInit_mmdm_gui()
{
    PyObject* operators = PyImport_ImportModule(mmdm::python_module_name());
    if (operators == nullptr) return nullptr;
    const std::string refused_name = mmdm::python_module_refusal(CallStatus::ContextRefused).exception_name;
    PyObject* refused = PyObject_GetAttrString(operators, refused_name.c_str());
    Py_DECREF(operators);
    if (refused == nullptr) return nullptr;
    PyObject* module = PyModule_Create(&kModuleDef);
    if (module == nullptr) {
        Py_DECREF(refused);
        return nullptr;
    }
    g_context_refused = refused;   // 这一份由模块持有（下面交给它），进程里一直活着
    if (PyModule_AddObject(module, refused_name.c_str(), refused) != 0) {
        Py_DECREF(refused);
        Py_DECREF(module);
        g_context_refused = nullptr;
        return nullptr;
    }
    return module;
}

namespace {

//   这一层有出口这件事在**静态初始化**期登记：机读出口在窗口那个程序里只读注册表与这两张表
//   （它不建窗口、也不起解释器），所以登记不能挂在"窗口建起来"那一刻上。
struct RegisterUiPythonModule {
    RegisterUiPythonModule()
    {
        mmdm::register_ui_python_module(&PyInit_mmdm_gui, ui_entries(), ui_refusals());
    }
};

RegisterUiPythonModule g_registration;

}  // namespace

}  // namespace gui
}  // namespace mmdm
