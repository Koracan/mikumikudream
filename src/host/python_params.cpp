#include "host/python_params.h"

#include "core/text_builder.h"
#include "operators/operator.h"
#include "operators/registry.h"

#include <string>
#include <string_view>
#include <vector>

#include <Python.h>

namespace mmdm {
namespace host {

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

double a_number(PyObject *item) {
    const double number = PyFloat_Check(item) ? PyFloat_AsDouble(item) : static_cast<double>(PyLong_AsLongLong(item));
    return number;
}

//   One value, converted into the alternative its declaration names, once: no value is spelled into text here and no
//   text is parsed back, so a kind the declaration does not take is refused by name rather than converted.
bool put_one_parameter(const std::string &operator_name, const operators::Operator &op,
                       const operators::OperatorParam &spec, PyObject *value, operators::Params &out,
                       const RefuseAParameter &refuse) {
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
            refuse(problem);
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
            refuse(TextBuilder()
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
            refuse(TextBuilder()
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
            refuse(TextBuilder()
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
                refuse(TextBuilder()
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
            refuse(operators::numbers_problem(operator_name, spec.name, spec.count == 0 ? 4 : spec.count,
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
                refuse(operators::native_kind_problem(
                    operator_name, spec.name, spec.type, operators::NativeValueKind::Other,
                    TextBuilder().literal("a ").literal(kind_name(value)).literal(" that is not all numbers").take()));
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
                refuse(TextBuilder()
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
                refuse(TextBuilder()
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
                refuse(why.take());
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
                    refuse(TextBuilder()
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
            refuse(TextBuilder()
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
            refuse(TextBuilder()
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
                    refuse(TextBuilder()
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
                    refuse(why.take());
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
                    refuse(TextBuilder()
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

bool params_from_kwargs(const std::string &operator_name, PyObject *kwargs, operators::Params &out,
                        const RefuseAParameter &refuse) {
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
            refuse(TextBuilder()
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
        if (!put_one_parameter(operator_name, *op, *spec, value, out, refuse))
            return false;
    }
    return true;
}
}
}
