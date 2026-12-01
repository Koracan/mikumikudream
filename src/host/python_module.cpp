#include "host/python_module.h"

#include "host/data_sink_python.h"

#include "host/python_script.h"
#include "host/python_script_internal.h"

#include <cstdio>
#include <exception>
#include <string>
#include <vector>

#include "core/text_builder.h"
#include "operators/door.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/scope.h"

#include <Python.h>

namespace mmdm {

namespace {

PyObject *g_flag_scope_error = nullptr;
PyObject *g_invalid_params_error = nullptr;
PyObject *g_unknown_operator_error = nullptr;
PyObject *g_context_refused_error = nullptr;

}

PyObject *g_refusal_types = nullptr;

namespace {

void raise_refusal(PyObject *type, const std::string &name, const operators::OperatorResult &result);

const char kModuleDoc[] = "mmdm: the session-side entry to MikuMikuDream operators.\n"
                          "\n"
                          "invoke_operator(name, **params) -> dict{'ok', 'data', 'error'}\n"
                          "  Runs one operator on the session this front end holds (a script run by\n"
                          "  'mmdm python' gets a session of its own). A parameter takes the real type its\n"
                          "  declaration names (--api-json reports it per parameter: text / integer /\n"
                          "  number / switch / integers / numbers / curves): a str for text, an int for\n"
                          "  integer, an int or a float for number, a bool for switch, a list or a tuple\n"
                          "  of numbers for integers / numbers, and a dict of channel name to four\n"
                          "  numbers for curves. None means the parameter is not given at all,\n"
                          "  and a value of any other kind is REFUSED by name (InvalidParamsError, rc=2)\n"
                          "  instead of being converted or str()ed into the parameter. Raises\n"
                          "  TypeError/KeyError for a bad call, RuntimeError when the operator reports\n"
                          "  failure; the RuntimeError carries the result dict in .result. REFUSALS (nothing\n"
                          "  was done) are subclasses carrying .exit_code == the CLI's rc for that same\n"
                          "  refusal, with str(exc) being the very [FAIL] line the front end writes and\n"
                          "  .result the same ok=false dict; uncaught, they also exit the script with that\n"
                          "  code:\n"
                          "    FlagScopeError          (RuntimeError) the operator does NOT accept this\n"
                          "                            flag combination (rc=2; core/flag_scope.h)\n"
                          "    InvalidParamsError   (KeyError)     validate_params refused the call\n"
                          "                            (unknown --param / missing required one; rc=2)\n"
                          "    UnknownOperatorError (KeyError)     no operator has that name (rc=2)\n"
                          "    ContextRefusedError  (RuntimeError) the call was refused before it ran:\n"
                          "                            the operator's own rule said no, or the layer it sits in\n"
                          "                            has already failed and is going to be rolled back (rc=2);\n"
                          "                            the run itself refusing is a plain RuntimeError (rc=1)\n"
                          "\n"
                          "scope() -> a context manager holding one operator door open\n"
                          "  invoke_operator reaches the session only inside a scope. A script opens one for\n"
                          "  as long as it runs; after it returned there is none, and a function called\n"
                          "  then - a timer's callback - needs one of its own. Scopes nest: one inside\n"
                          "  another joins the door already open and closes nothing of its own.\n"
                          "\n"
                          "command(function) -> a function that runs in a scope of its own\n"
                          "  The wrapped function reaches operators wherever it is called from, and a\n"
                          "  failure of it is said once by the front end this run has: a refusal in its\n"
                          "  own bare words, any other exception as 'failed: <headline>' with the\n"
                          "  traceback written to stderr. A function that returned, cancelled or not,\n"
                          "  says nothing, and no exception reaches the caller.\n";

const char kRefusalTypes[] = "class FlagScopeError(RuntimeError):\n"
                             "    \"\"\"The operator does NOT accept this flag combination.\"\"\"\n"
                             "\n"
                             "    exit_code = 2\n"
                             "\n"
                             "    def __str__(self):\n"
                             "        return str(self.args[0]) if self.args else ''\n"
                             "\n"
                             "\n"
                             "class ContextRefusedError(RuntimeError):\n"
                             "    \"\"\"This call was refused before it ran, and nothing was written.\n"
                             "\n"
                             "    Two sources say no this way: the operator's own rule, and a layer that\n"
                             "    has already failed and is going to be rolled back. Same exit_code (2)\n"
                             "    and the same bare text as the other refusals; a separate name because\n"
                             "    neither is a bad parameter and neither is an unknown name.\n"
                             "\n"
                             "    A call that ran and then answered ok=false is a plain RuntimeError\n"
                             "    with rc=1: nothing was done either way, but this class stays the answer\n"
                             "    to 'the call never happened'.\n"
                             "    \"\"\"\n"
                             "\n"
                             "    exit_code = 2\n"
                             "\n"
                             "    def __str__(self):\n"
                             "        return str(self.args[0]) if self.args else ''\n"
                             "\n"
                             "\n"
                             "class InvalidParamsError(KeyError):\n"
                             "    \"\"\"validate_params refused the call: an unknown parameter, a missing\n"
                             "    required one, or a value that is not the kind the parameter declares.\n"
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
                             "    \"\"\"No operator has that name. KeyError base = compatibility.\"\"\"\n"
                             "\n"
                             "    exit_code = 2\n"
                             "\n"
                             "    def __str__(self):\n"
                             "        return str(self.args[0]) if self.args else ''\n";

const char kCommandApi[] = "import functools as _functools\n"
                           "\n"
                           "\n"
                           "class _Scope:\n"
                           "    \"\"\"One command's door: opened where it is entered, closed where it is left.\"\"\"\n"
                           "\n"
                           "    __slots__ = (\"_held\",)\n"
                           "\n"
                           "    def __enter__(self):\n"
                           "        self._held = _open_a_scope()\n"
                           "\n"
                           "    def __exit__(self, kind, value, trace):\n"
                           "        held = self._held\n"
                           "        self._held = None\n"
                           "        _close_a_scope(held, kind is not None)\n"
                           "        return False\n"
                           "\n"
                           "\n"
                           "def scope():\n"
                           "    \"\"\"The operator door, held open for as long as this context manager is.\n"
                           "\n"
                           "    The calls made inside it land on the session this front end holds, exactly as a\n"
                           "    script's do, so a function called after the script returned - a timer's callback -\n"
                           "    reaches that session too. A scope inside a scope joins the door already open and\n"
                           "    closes nothing of its own.\n"
                           "    \"\"\"\n"
                           "    return _Scope()\n"
                           "\n"
                           "\n"
                           "def command(function):\n"
                           "    \"\"\"Run one function in a scope of its own, and say so once if it fails.\n"
                           "\n"
                           "    The failure is the front end's to show: a refusal in its own bare words, any other\n"
                           "    exception as 'failed: ' and its headline with the traceback on stderr. Nothing is\n"
                           "    said about a function that returned, and its caller never sees an exception.\n"
                           "    \"\"\"\n"
                           "    @_functools.wraps(function)\n"
                           "    def run(*args, **kwargs):\n"
                           "        try:\n"
                           "            with _Scope():\n"
                           "                return function(*args, **kwargs)\n"
                           "        except Exception as failure:\n"
                           "            _report_a_command_failure(failure)\n"
                           "            return None\n"
                           "    return run\n";

const char kFlagScopeErrorName[] = "FlagScopeError";
const char kInvalidParamsErrorName[] = "InvalidParamsError";
const char kUnknownOperatorErrorName[] = "UnknownOperatorError";
const char kContextRefusedErrorName[] = "ContextRefusedError";

std::string kind_name(PyObject *value) {
    if (value == Py_None)
        return "None";
    if (PyBool_Check(value))
        return "a bool";
    if (PyUnicode_Check(value))
        return "a str";
    if (PyLong_Check(value))
        return "an int";
    if (PyFloat_Check(value))
        return "a float";
    if (PyList_Check(value))
        return "a list";
    if (PyTuple_Check(value))
        return "a tuple";
    if (PyDict_Check(value))
        return "a dict";
    const char *name = Py_TYPE(value)->tp_name;
    return name == nullptr ? std::string("an object") : std::string("an object of type ") + name;
}

bool is_a_number_value(PyObject *item) {
    if (PyBool_Check(item))
        return false;
    return PyLong_Check(item) || PyFloat_Check(item);
}

//   A quaternion is the four numbers a key's rotation is written and read with, x,y,z,w in that order.
constexpr Py_ssize_t kAQuaternionCarries = 4;

//   One candidate as a caller spells it: a dict of bone name to the x,y,z,w quaternion a key on that bone carries. What
//   a bone carries is checked where the value is converted, so a rotation that is not four numbers is refused with a
//   sentence about those four numbers and not with "this is not a candidate".
bool is_a_pose_group(PyObject *item) { return PyDict_Check(item); }

//   One group as a caller spells it: a list of names. Whether each name is text is checked where the value is converted,
//   so a list holding a number is not "not a group list" but a group whose entry is the wrong kind.
bool is_a_group_of_names(PyObject *item) {
    if (!PyList_Check(item) && !PyTuple_Check(item))
        return false;
    const Py_ssize_t count = PySequence_Size(item);
    for (Py_ssize_t at = 0; at < count; ++at) {
        PyObject *name = PySequence_GetItem(item, at);
        if (name == nullptr) {
            PyErr_Clear();
            return false;
        }
        const bool text = PyUnicode_Check(name);
        Py_DECREF(name);
        if (!text)
            return false;
    }
    return true;
}

operators::NativeValueKind kind_of(PyObject *value) {
    if (value == Py_None)
        return operators::NativeValueKind::ReservedNone;
    if (PyBool_Check(value))
        return operators::NativeValueKind::Switch;
    if (PyUnicode_Check(value))
        return operators::NativeValueKind::Text;
    if (PyLong_Check(value))
        return operators::NativeValueKind::WholeNumber;
    if (PyFloat_Check(value))
        return operators::NativeValueKind::Number;
    if (PyList_Check(value) || PyTuple_Check(value)) {
        const Py_ssize_t count = PySequence_Size(value);
        if (count <= 0)
            return operators::NativeValueKind::NumberList;
        bool all_text = true;
        bool all_numbers = true;
        bool all_pose_groups = true;
        bool all_groups_of_names = true;
        for (Py_ssize_t at = 0; at < count; ++at) {
            PyObject *item = PySequence_GetItem(value, at);
            if (item == nullptr) {
                PyErr_Clear();
                return operators::NativeValueKind::Other;
            }
            all_text = all_text && PyUnicode_Check(item);
            all_numbers = all_numbers && is_a_number_value(item);
            all_pose_groups = all_pose_groups && is_a_pose_group(item);
            all_groups_of_names = all_groups_of_names && is_a_group_of_names(item);
            Py_DECREF(item);
        }
        if (all_text)
            return operators::NativeValueKind::TextList;
        if (all_numbers)
            return operators::NativeValueKind::NumberList;
        if (all_groups_of_names)
            return operators::NativeValueKind::TextGroups;
        return all_pose_groups ? operators::NativeValueKind::PoseMaps : operators::NativeValueKind::Other;
    }
    if (PyDict_Check(value))
        return operators::NativeValueKind::ChannelMap;
    return operators::NativeValueKind::Other;
}

void refuse_call(PyObject *type, const std::string &operator_name, const std::string &problem) {
    operators::OperatorResult refused;
    refused.refuse(problem);
    raise_refusal(type, operator_name, refused);
}

double a_number(PyObject *item) {
    const double number = PyFloat_Check(item) ? PyFloat_AsDouble(item) : static_cast<double>(PyLong_AsLongLong(item));
    return number;
}

//   One value, converted into the alternative its declaration names, once: no value is spelled into text here and no
//   text is parsed back, so a kind the declaration does not take is refused by name rather than converted.
bool a_parameter_of_call(const std::string &operator_name, const operators::Operator &op,
                         const operators::OperatorParam &spec, PyObject *value, operators::Params &out) {
    const operators::NativeValueKind kind = kind_of(value);
    const std::string what = kind == operators::NativeValueKind::NumberList && PySequence_Size(value) == 0
                                 ? TextBuilder().literal("an empty ").literal(kind_name(value)).take()
                                 : kind_name(value);
    //   An empty list is the empty candidate set as much as it is an empty number list, and it is the one value whose
    //   kind the declaration alone does not decide.
    const bool the_empty_candidate_set = spec.type == operators::ParamType::PoseGroups &&
                                         kind == operators::NativeValueKind::NumberList && PySequence_Size(value) == 0;
    const bool the_empty_group_list = spec.type == operators::ParamType::TextGroups &&
                                      kind == operators::NativeValueKind::NumberList && PySequence_Size(value) == 0;
    if (!the_empty_candidate_set && !the_empty_group_list) {
        if (const std::string problem = operators::native_kind_problem(operator_name, spec.name, spec.type, kind, what);
            !problem.empty()) {
            refuse_call(g_invalid_params_error, operator_name, problem);
            return false;
        }
    }
    switch (spec.type) {
    case operators::ParamType::Text: {
        Py_ssize_t size = 0;
        const char *body = PyUnicode_AsUTF8AndSize(value, &size);
        if (body == nullptr)
            return false;
        operators::put_param(out, op, spec.name, std::string_view(body, static_cast<std::size_t>(size)));
        return true;
    }
    case operators::ParamType::Texts: {
        const Py_ssize_t count = PySequence_Size(value);
        if (count > static_cast<Py_ssize_t>(operators::kTextsAtMost)) {
            refuse_call(g_invalid_params_error, operator_name,
                        TextBuilder()
                            .literal("operator '")
                            .literal(operator_name)
                            .literal("': refusing: --")
                            .literal(spec.name)
                            .literal(" carries at most ")
                            .integer(static_cast<long long>(operators::kTextsAtMost))
                            .literal(" entries (got ")
                            .integer(static_cast<long long>(count))
                            .literal("); nothing was done")
                            .take());
            return false;
        }
        operators::Texts texts;
        for (Py_ssize_t at = 0; at < count; ++at) {
            PyObject *item = PySequence_GetItem(value, at);
            if (item == nullptr)
                return false;
            Py_ssize_t size = 0;
            const char *body = PyUnicode_AsUTF8AndSize(item, &size);
            if (body == nullptr) {
                Py_DECREF(item);
                return false;
            }
            texts.value[static_cast<std::size_t>(at)] = std::string_view(body, static_cast<std::size_t>(size));
            texts.count = static_cast<std::uint8_t>(at + 1);
            Py_DECREF(item);
        }
        operators::put_param(out, op, spec.name, texts);
        return true;
    }
    case operators::ParamType::TextGroups: {
        const Py_ssize_t groups = PySequence_Size(value);
        if (groups > static_cast<Py_ssize_t>(operators::kGroupsAtMost)) {
            refuse_call(g_invalid_params_error, operator_name,
                        TextBuilder()
                            .literal("operator '")
                            .literal(operator_name)
                            .literal("': refusing: --")
                            .literal(spec.name)
                            .literal(" carries at most ")
                            .integer(static_cast<long long>(operators::kGroupsAtMost))
                            .literal(" groups (got ")
                            .integer(static_cast<long long>(groups))
                            .literal("); nothing was done")
                            .take());
            return false;
        }
        Py_ssize_t wanted_names = 0;
        for (Py_ssize_t group = 0; group < groups; ++group) {
            PyObject *one = PySequence_GetItem(value, group);
            if (one == nullptr) {
                PyErr_Clear();
                return false;
            }
            const Py_ssize_t count = PySequence_Size(one);
            Py_DECREF(one);
            if (count < 0)
                return false;
            wanted_names += count;
        }
        if (wanted_names > static_cast<Py_ssize_t>(operators::kGroupNamesAtMost)) {
            refuse_call(g_invalid_params_error, operator_name,
                        TextBuilder()
                            .literal("operator '")
                            .literal(operator_name)
                            .literal("': refusing: --")
                            .literal(spec.name)
                            .literal(" carries at most ")
                            .integer(static_cast<long long>(operators::kGroupNamesAtMost))
                            .literal(" names over all its groups (got ")
                            .integer(static_cast<long long>(wanted_names))
                            .literal("); nothing was done")
                            .take());
            return false;
        }
        operators::TextGroups held;
        std::size_t at_name = 0;
        for (Py_ssize_t group = 0; group < groups; ++group) {
            PyObject *one = PySequence_GetItem(value, group);
            if (one == nullptr) {
                PyErr_Clear();
                return false;
            }
            const Py_ssize_t count = PySequence_Size(one);
            if (count <= 0) {
                refuse_call(g_invalid_params_error, operator_name,
                            TextBuilder()
                                .literal("operator '")
                                .literal(operator_name)
                                .literal("': refusing: --")
                                .literal(spec.name)
                                .literal(" carries a group that names no bone (group ")
                                .integer(static_cast<long long>(group + 1))
                                .literal("); nothing was done")
                                .take());
                Py_DECREF(one);
                return false;
            }
            for (Py_ssize_t at = 0; at < count; ++at) {
                PyObject *name = PySequence_GetItem(one, at);
                if (name == nullptr) {
                    PyErr_Clear();
                    Py_DECREF(one);
                    return false;
                }
                Py_ssize_t size = 0;
                const char *body = PyUnicode_AsUTF8AndSize(name, &size);
                Py_DECREF(name);
                if (body == nullptr) {
                    Py_DECREF(one);
                    return false;
                }
                held.names[at_name] = std::string_view(body, static_cast<std::size_t>(size));
                at_name += 1;
            }
            held.ends[group] = static_cast<std::uint8_t>(at_name);
            held.groups = static_cast<std::uint8_t>(group + 1);
            Py_DECREF(one);
        }
        held.count = static_cast<std::uint8_t>(at_name);
        operators::put_param(out, op, spec.name, held);
        return true;
    }
    case operators::ParamType::Integer: {
        const long long whole = PyLong_AsLongLong(value);
        if (PyErr_Occurred() != nullptr)
            return false;
        operators::put_param(out, op, spec.name, whole);
        return true;
    }
    case operators::ParamType::Number: {
        const double number = a_number(value);
        if (PyErr_Occurred() != nullptr)
            return false;
        operators::put_param(out, op, spec.name, number);
        return true;
    }
    case operators::ParamType::Switch:
        operators::put_param(out, op, spec.name, value == Py_True);
        return true;
    case operators::ParamType::Integers:
    case operators::ParamType::Numbers: {
        const Py_ssize_t count = PySequence_Size(value);
        if ((spec.count != 0 && count != spec.count) || count > 4) {
            refuse_call(g_invalid_params_error, operator_name,
                        operators::numbers_problem(operator_name, spec.name, spec.count == 0 ? 4 : spec.count,
                                                   static_cast<std::uint8_t>(count)));
            return false;
        }
        operators::Numbers numbers;
        for (Py_ssize_t at = 0; at < count; ++at) {
            PyObject *item = PySequence_GetItem(value, at);
            if (item == nullptr)
                return false;
            const bool usable = is_a_number_value(item);
            const double number = usable ? a_number(item) : 0.0;
            Py_DECREF(item);
            if (!usable || PyErr_Occurred() != nullptr) {
                refuse_call(g_invalid_params_error, operator_name,
                            operators::native_kind_problem(operator_name, spec.name, spec.type,
                                                           operators::NativeValueKind::Other,
                                                           TextBuilder()
                                                               .literal("a ")
                                                               .literal(kind_name(value))
                                                               .literal(" that is not all numbers")
                                                               .take()));
                return false;
            }
            numbers.value[static_cast<std::size_t>(at)] = number;
            numbers.count = static_cast<std::uint8_t>(at + 1);
        }
        operators::put_param(out, op, spec.name, numbers);
        return true;
    }
    case operators::ParamType::ChannelCurves: {
        const std::vector<std::string> channels = operators::split_csv(spec.values);
        TextBuilder names;
        bool first_channel = true;
        for (const std::string &one : channels) {
            if (!first_channel)
                names.literal(", ");
            first_channel = false;
            names.literal(one);
        }
        operators::ChannelCurves curves;
        PyObject *channel_key = nullptr;
        PyObject *numbers = nullptr;
        Py_ssize_t budget = 0;
        while (PyDict_Next(value, &budget, &channel_key, &numbers)) {
            if (!PyUnicode_Check(channel_key)) {
                refuse_call(g_invalid_params_error, operator_name,
                            TextBuilder()
                                .literal("operator '")
                                .literal(operator_name)
                                .literal("': refusing: --")
                                .literal(spec.name)
                                .literal(" is a map whose channel names are str (got ")
                                .literal(kind_name(channel_key))
                                .literal("); nothing was done")
                                .take());
                return false;
            }
            Py_ssize_t name_size = 0;
            const char *body = PyUnicode_AsUTF8AndSize(channel_key, &name_size);
            if (body == nullptr)
                return false;
            const std::string channel(body, static_cast<std::size_t>(name_size));
            std::size_t slot = operators::kChannelCurvesAtMost;
            for (std::size_t candidate = 0; candidate < channels.size() && candidate < operators::kChannelCurvesAtMost;
                 ++candidate) {
                if (channels[candidate] == channel) {
                    slot = candidate;
                    break;
                }
            }
            if (slot >= operators::kChannelCurvesAtMost) {
                refuse_call(g_invalid_params_error, operator_name,
                            TextBuilder()
                                .literal("operator '")
                                .literal(operator_name)
                                .literal("': refusing: --")
                                .literal(spec.name)
                                .literal(" has no channel '")
                                .literal(channel)
                                .literal("' (its channels are ")
                                .literal(names.value())
                                .literal("); nothing was done")
                                .take());
                return false;
            }
            const bool a_sequence = PyList_Check(numbers) || PyTuple_Check(numbers);
            const Py_ssize_t count = a_sequence ? PySequence_Size(numbers) : -1;
            TextBuilder wanted;
            wanted.literal(" must be a list of ").integer(operators::kCurveNumbers).literal(" numbers (got ");
            if (count != static_cast<Py_ssize_t>(operators::kCurveNumbers)) {
                TextBuilder why;
                why.literal("operator '")
                    .literal(operator_name)
                    .literal("': refusing: --")
                    .literal(spec.name)
                    .literal(" channel '")
                    .literal(channel)
                    .literal("'")
                    .literal(wanted.value())
                    .literal(kind_name(numbers));
                if (a_sequence)
                    why.literal(" of ").integer(static_cast<long long>(count));
                why.literal("); nothing was done");
                refuse_call(g_invalid_params_error, operator_name, why.take());
                return false;
            }
            for (Py_ssize_t at = 0; at < count; ++at) {
                PyObject *item = PySequence_GetItem(numbers, at);
                if (item == nullptr)
                    return false;
                const bool usable = is_a_number_value(item);
                const double number = usable ? a_number(item) : 0.0;
                Py_DECREF(item);
                if (!usable || PyErr_Occurred() != nullptr) {
                    refuse_call(g_invalid_params_error, operator_name,
                                TextBuilder()
                                    .literal("operator '")
                                    .literal(operator_name)
                                    .literal("': refusing: --")
                                    .literal(spec.name)
                                    .literal(" channel '")
                                    .literal(channel)
                                    .literal("'")
                                    .literal(wanted.value())
                                    .literal("a ")
                                    .literal(kind_name(numbers))
                                    .literal(" that is not all numbers); nothing was done")
                                    .take());
                    return false;
                }
                curves.value[slot][static_cast<std::size_t>(at)] = number;
            }
            curves.given = static_cast<std::uint8_t>(curves.given | (1u << slot));
        }
        operators::put_param(out, op, spec.name, curves);
        return true;
    }
    case operators::ParamType::PoseGroups: {
        const Py_ssize_t groups = PySequence_Size(value);
        if (groups > static_cast<Py_ssize_t>(operators::kPoseGroupsAtMost)) {
            refuse_call(g_invalid_params_error, operator_name,
                        TextBuilder()
                            .literal("operator '")
                            .literal(operator_name)
                            .literal("': refusing: --")
                            .literal(spec.name)
                            .literal(" carries at most ")
                            .integer(static_cast<long long>(operators::kPoseGroupsAtMost))
                            .literal(" candidates (got ")
                            .integer(static_cast<long long>(groups))
                            .literal("); nothing was done")
                            .take());
            return false;
        }
        Py_ssize_t wanted_turns = 0;
        for (Py_ssize_t group = 0; group < groups; ++group) {
            PyObject *one = PySequence_GetItem(value, group);
            if (one == nullptr) {
                PyErr_Clear();
                return false;
            }
            const Py_ssize_t count = PyDict_Size(one);
            Py_DECREF(one);
            if (count < 0)
                return false;
            wanted_turns += count;
        }
        if (wanted_turns > static_cast<Py_ssize_t>(operators::kPoseTurnsAtMost)) {
            refuse_call(g_invalid_params_error, operator_name,
                        TextBuilder()
                            .literal("operator '")
                            .literal(operator_name)
                            .literal("': refusing: --")
                            .literal(spec.name)
                            .literal(" carries at most ")
                            .integer(static_cast<long long>(operators::kPoseTurnsAtMost))
                            .literal(" bone turns over all its candidates (got ")
                            .integer(static_cast<long long>(wanted_turns))
                            .literal("); nothing was done")
                            .take());
            return false;
        }
        operators::PoseGroups poses;
        std::size_t at_turn = 0;
        for (Py_ssize_t group = 0; group < groups; ++group) {
            PyObject *one = PySequence_GetItem(value, group);
            if (one == nullptr) {
                PyErr_Clear();
                return false;
            }
            PyObject *bone = nullptr;
            PyObject *rotation = nullptr;
            Py_ssize_t budget = 0;
            while (PyDict_Next(one, &budget, &bone, &rotation)) {
                if (!PyUnicode_Check(bone)) {
                    refuse_call(g_invalid_params_error, operator_name,
                                TextBuilder()
                                    .literal("operator '")
                                    .literal(operator_name)
                                    .literal("': refusing: --")
                                    .literal(spec.name)
                                    .literal(" carries a candidate whose bone name is not text (got ")
                                    .literal(kind_name(bone))
                                    .literal("); nothing was done")
                                    .take());
                    Py_DECREF(one);
                    return false;
                }
                Py_ssize_t name_size = 0;
                const char *body = PyUnicode_AsUTF8AndSize(bone, &name_size);
                if (body == nullptr) {
                    Py_DECREF(one);
                    return false;
                }
                const bool a_sequence = PyList_Check(rotation) || PyTuple_Check(rotation);
                const Py_ssize_t cells = a_sequence ? PySequence_Size(rotation) : -1;
                if (cells != kAQuaternionCarries) {
                    TextBuilder why;
                    why.literal("operator '")
                        .literal(operator_name)
                        .literal("': refusing: --")
                        .literal(spec.name)
                        .literal(" carries a bone whose rotation is not four numbers (got ")
                        .literal(kind_name(rotation));
                    if (a_sequence)
                        why.literal(" of ").integer(static_cast<long long>(cells));
                    why.literal("); nothing was done");
                    refuse_call(g_invalid_params_error, operator_name, why.take());
                    Py_DECREF(one);
                    return false;
                }
                double numbers[kAQuaternionCarries] = {0.0, 0.0, 0.0, 0.0};
                bool all_numbers = true;
                for (Py_ssize_t cell = 0; cell < kAQuaternionCarries; ++cell) {
                    PyObject *item = PySequence_GetItem(rotation, cell);
                    if (item == nullptr) {
                        PyErr_Clear();
                        all_numbers = false;
                        break;
                    }
                    const bool usable = is_a_number_value(item);
                    if (usable)
                        numbers[cell] = a_number(item);
                    Py_DECREF(item);
                    if (!usable || PyErr_Occurred() != nullptr) {
                        all_numbers = false;
                        break;
                    }
                }
                if (!all_numbers) {
                    refuse_call(g_invalid_params_error, operator_name,
                                TextBuilder()
                                    .literal("operator '")
                                    .literal(operator_name)
                                    .literal("': refusing: --")
                                    .literal(spec.name)
                                    .literal(" carries a bone whose rotation is not four numbers (got ")
                                    .literal(kind_name(rotation))
                                    .literal("); nothing was done")
                                    .take());
                    Py_DECREF(one);
                    return false;
                }
                operators::PoseTurn &written = poses.turns[at_turn];
                written.bone = std::string_view(body, static_cast<std::size_t>(name_size));
                written.x = numbers[0];
                written.y = numbers[1];
                written.z = numbers[2];
                written.w = numbers[3];
                at_turn += 1;
            }
            poses.ends[group] = static_cast<std::uint8_t>(at_turn);
            poses.groups = static_cast<std::uint8_t>(group + 1);
            Py_DECREF(one);
        }
        poses.count = static_cast<std::uint8_t>(at_turn);
        operators::put_param(out, op, spec.name, poses);
        return true;
    }
    }
    return true;
}

bool params_from_kwargs(const std::string &operator_name, PyObject *kwargs, operators::Params &out) {
    if (kwargs == nullptr)
        return true;
    const operators::Operator *op = operators::Registry::instance().find(operator_name);
    if (op == nullptr)
        return true;
    PyObject *key = nullptr;
    PyObject *value = nullptr;
    Py_ssize_t pos = 0;
    while (PyDict_Next(kwargs, &pos, &key, &value)) {
        if (!PyUnicode_Check(key)) {
            PyErr_SetString(PyExc_TypeError, "parameter names must be str");
            return false;
        }
        Py_ssize_t name_size = 0;
        const char *name = PyUnicode_AsUTF8AndSize(key, &name_size);
        if (name == nullptr)
            return false;
        const std::string_view given(name, static_cast<std::size_t>(name_size));
        const operators::OperatorParam *spec = nullptr;
        for (const operators::OperatorParam &param : op->params) {
            if (param.name == given) {
                spec = &param;
                break;
            }
        }
        if (spec == nullptr) {
            refuse_call(g_invalid_params_error, operator_name,
                        TextBuilder()
                            .literal("operator '")
                            .literal(operator_name)
                            .literal("' has no parameter --")
                            .literal(given)
                            .take());
            return false;
        }
        //   None is this call not naming the parameter at all: an optional one stays as it is, and a required one is
        //   refused by the door it always was.
        if (value == Py_None)
            continue;
        if (!a_parameter_of_call(operator_name, *op, *spec, value, out))
            return false;
    }
    return true;
}

PyObject *make_result_dict(const operators::OperatorResult &result, PyObject *written) {
    PyObject *dict = PyDict_New();
    if (dict == nullptr) {
        Py_XDECREF(written);
        return nullptr;
    }
    //   The answer is its three keys and nothing else: whether it judged yes, the object the call wrote while it ran,
    //   and why it is not ok. The object handed over is the one the sink built, so no text was made and no number was
    //   spelled and read back.
    PyObject *data = written != nullptr ? written : PyDict_New();
    const int placed_data = data == nullptr ? -1 : PyDict_SetItemString(dict, "data", data);
    Py_XDECREF(data);
    PyObject *error = PyUnicode_FromString(result.error.c_str());
    const int placed_error = error == nullptr ? -1 : PyDict_SetItemString(dict, "error", error);
    Py_XDECREF(error);
    if (placed_data != 0 || placed_error != 0 ||
        PyDict_SetItemString(dict, "ok", result.ok ? Py_True : Py_False) != 0) {
        Py_DECREF(dict);
        return nullptr;
    }
    return dict;
}

void raise_operator_failure(const std::string &name, const operators::OperatorResult &result) {
    const std::string message =
        TextBuilder().literal("operator '").literal(name).literal("' failed: ").literal(result.error).take();
    PyObject *dict = make_result_dict(result, nullptr);
    PyObject *exc = PyObject_CallFunction(PyExc_RuntimeError, "s", message.c_str());
    if (exc != nullptr && dict != nullptr) {
        if (PyObject_SetAttrString(exc, "result", dict) != 0)
            PyErr_Clear();
        PyErr_SetObject(PyExc_RuntimeError, exc);
    }
    Py_XDECREF(exc);
    Py_XDECREF(dict);
}

void raise_refusal(PyObject *type, const std::string &, const operators::OperatorResult &result) {
    const std::string line = result.error.empty() ? std::string("refusal") : result.error;
    PyObject *dict = make_result_dict(result, nullptr);
    PyObject *exc = PyObject_CallFunction(type, "s", line.c_str());
    if (exc != nullptr && dict != nullptr) {
        if (PyObject_SetAttrString(exc, "result", dict) != 0)
            PyErr_Clear();
        PyErr_SetObject(type, exc);
    }
    Py_XDECREF(exc);
    Py_XDECREF(dict);
}

//   A call that threw: no C++ exception may cross a CPython frame, so what it said becomes a Python exception here.
//   The layer it ran in was already doomed at the door, so this translation hands the failure on and decides nothing.
const char kGoingToBeRolledBack[] = "; the layer it ran in is going to be rolled back";

void raise_a_throw(const std::string &said) {
    TextBuilder what;
    what.literal("this call threw");
    if (!said.empty())
        what.literal(": ").literal(said);
    what.literal(kGoingToBeRolledBack);
    PyErr_SetString(PyExc_RuntimeError, what.take().c_str());
}

//   One call, made from inside a script: which session it lands on is the one the open scope stands on, so this side
//   names no session and cannot name a second one.
PyObject *py_invoke_operator(PyObject *, PyObject *args, PyObject *kwargs) {
    if (PyTuple_Size(args) != 1 || !PyUnicode_Check(PyTuple_GetItem(args, 0))) {
        PyErr_SetString(PyExc_TypeError, "invoke_operator(name, **params): name must be the only positional str");
        return nullptr;
    }
    const char *name = PyUnicode_AsUTF8(PyTuple_GetItem(args, 0));
    if (name == nullptr)
        return nullptr;

    operators::Params params;
    if (!params_from_kwargs(name, kwargs, params))
        return nullptr;

    operators::OperatorResult answer;
    host::PythonSink written;
    operators::CallStatus status = operators::CallStatus::Ran;
    try {
        status = operators::OperatorDoor::instance().call_in_script(name, params, answer, &written);
    } catch (const std::exception &thrown) {
        raise_a_throw(thrown.what());
        return nullptr;
    } catch (...) {
        raise_a_throw("");
        return nullptr;
    }
    switch (status) {
    case operators::CallStatus::UnknownOperator:
        raise_refusal(g_unknown_operator_error, name, answer);
        return nullptr;
    case operators::CallStatus::InvalidParams:
        raise_refusal(g_invalid_params_error, name, answer);
        return nullptr;
    case operators::CallStatus::FlagScopeRefused:
        raise_refusal(g_flag_scope_error, name, answer);
        return nullptr;
    case operators::CallStatus::ContextRefused:
        raise_refusal(g_context_refused_error, name, answer);
        return nullptr;
    case operators::CallStatus::Ran:
        break;
    }
    if (!answer.ok) {
        raise_operator_failure(name, answer);
        return nullptr;
    }
    PyObject *data = written.wrote() ? written.take() : nullptr;
    if (written.wrote() && data == nullptr)
        return nullptr;
    return make_result_dict(answer, data);
}

const char kACommandScope[] = "mmdm.command_scope";

void close_a_command_scope(PyObject *held) {
    void *scope = PyCapsule_GetPointer(held, kACommandScope);
    if (scope == nullptr) {
        PyErr_Clear();
        return;
    }
    delete static_cast<operators::Scope *>(scope);
}

//   One command's scope, held by the object this answers with: the scope closes when that object is let go, so nothing
//   on the Python side has to remember to close it. None is a scope this command joined, and letting go of it closes
//   nothing.
PyObject *py_open_a_scope(PyObject *, PyObject *) {
    CommandFront *front = the_command_front();
    if (front == nullptr) {
        PyErr_SetString(PyExc_RuntimeError,
                        "mmdm.scope(): this run has no front end, so nothing names the session a command's door would"
                        " open on; nothing was done");
        return nullptr;
    }
    std::unique_ptr<operators::Scope> scope = front->open_a_scope();
    if (scope == nullptr)
        Py_RETURN_NONE;
    operators::Scope *held = scope.release();
    PyObject *capsule = PyCapsule_New(held, kACommandScope, close_a_command_scope);
    if (capsule == nullptr)
        delete held;
    return capsule;
}

//   One command's layer, closed where the command left it: a command that raised is a layer that failed, and the
//   reason is the fact this side has rather than a sentence read back out of the failure. None is a command that joined
//   a layer somebody else opened, and a joiner has no verdict to write: the object it joined stands as it was.
PyObject *py_close_a_scope(PyObject *, PyObject *args) {
    PyObject *held = nullptr;
    int raised = 0;
    if (!PyArg_ParseTuple(args, "Op:_close_a_scope", &held, &raised))
        return nullptr;
    void *scope = held == Py_None ? nullptr : PyCapsule_GetPointer(held, kACommandScope);
    if (scope == nullptr) {
        PyErr_Clear();
        Py_RETURN_NONE;
    }
    if (raised != 0)
        static_cast<operators::Scope *>(scope)->it_failed("a command raised an exception and did not return");
    Py_RETURN_NONE;
}

PyObject *py_report_a_command_failure(PyObject *, PyObject *failure) {
    if (!PyExceptionInstance_Check(failure)) {
        PyErr_SetString(PyExc_TypeError, "_report_a_command_failure(failure): the argument must be an exception");
        return nullptr;
    }
    const CommandFailure said = failure_of_a_command(failure);
    if (!said.traceback.empty()) {
        std::fwrite(said.traceback.data(), 1, said.traceback.size(), stderr);
        std::fflush(stderr);
    }
    if (CommandFront *front = the_command_front()) {
        front->command_failed(said.line);
    } else {
        std::fprintf(stderr, "%s\n", said.line.c_str());
        std::fflush(stderr);
    }
    Py_RETURN_NONE;
}

PyMethodDef kMethods[] = {
    {"invoke_operator", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(py_invoke_operator)),
     METH_VARARGS | METH_KEYWORDS, "invoke_operator(name, **params) -> dict"},
    {"_open_a_scope", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(py_open_a_scope)), METH_NOARGS,
     "_open_a_scope() -> a scope held until the answer is let go"},
    {"_close_a_scope", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(py_close_a_scope)), METH_VARARGS,
     "_close_a_scope(held, raised) -> None: one command's layer, failed when the command raised"},
    {"_report_a_command_failure",
     reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(py_report_a_command_failure)), METH_O,
     "_report_a_command_failure(failure) -> None: one failed command, said where this front end says it"},
    {nullptr, nullptr, 0, nullptr},
};

PyModuleDef kModuleDef = {
    PyModuleDef_HEAD_INIT, "mmdm", kModuleDoc, -1, kMethods, nullptr, nullptr, nullptr, nullptr,
};

}

PyObject *PyInit_mmdm() {
    PyObject *module = PyModule_Create(&kModuleDef);
    if (module == nullptr)
        return nullptr;
    //  This module is the program's library as well as its one entry: the same name carries the modules under
    //  python_scripts/mmdm, so it is a package from the moment it exists.
    give_mmdm_its_path(module);
    PyObject *module_dict = PyModule_GetDict(module);
    const char *const sources[] = {kRefusalTypes, kCommandApi};
    for (const char *source : sources) {
        PyObject *defined = PyRun_String(source, Py_file_input, module_dict, module_dict);
        if (defined == nullptr) {
            Py_DECREF(module);
            return nullptr;
        }
        Py_DECREF(defined);
    }
    g_flag_scope_error = PyObject_GetAttrString(module, "FlagScopeError");
    g_invalid_params_error = PyObject_GetAttrString(module, "InvalidParamsError");
    g_unknown_operator_error = PyObject_GetAttrString(module, "UnknownOperatorError");
    g_context_refused_error = PyObject_GetAttrString(module, "ContextRefusedError");
    if (g_flag_scope_error != nullptr && g_invalid_params_error != nullptr && g_unknown_operator_error != nullptr &&
        g_context_refused_error != nullptr) {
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

//  This version embeds one module: asking the person is done by that module's own calls and not by a second module, so
//  this name is absent in every front end rather than missing in one run.
}

}

namespace mmdm {

const std::vector<PythonEntryDecl> &python_module_entries() {
    static const std::vector<PythonEntryDecl> table = {
        {"invoke_operator", true,
         "run one operator on the session this front end holds; a script run by 'mmdm python' gets a session of its"
         " own"},
        {"scope", true,
         "hold one operator door open for as long as a block runs, so a function called after the script returned"
         " can still call an operator"},
        {"command", true, "run one function in a scope of its own and report its failure once"},
    };
    return table;
}

const std::vector<PythonRefusalDecl> &python_module_refusals() {
    static const std::vector<PythonRefusalDecl> table = {
        {"UnknownOperatorError", "KeyError", operators::CallStatus::UnknownOperator},
        {"InvalidParamsError", "KeyError", operators::CallStatus::InvalidParams},
        {"FlagScopeError", "RuntimeError", operators::CallStatus::FlagScopeRefused},
        {"ContextRefusedError", "RuntimeError", operators::CallStatus::ContextRefused},
    };
    return table;
}

}

namespace mmdm {

const char *python_module_name() { return "mmdm"; }

}
