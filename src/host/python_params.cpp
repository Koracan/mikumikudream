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

namespace {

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

bool a_sequence(PyObject *value) { return PyList_Check(value) || PyTuple_Check(value); }

//   The items of a list or a tuple read out of what the object stores: a subclass that overrides an item read is not
//   consulted, and nothing is referenced or released on the way out.
Py_ssize_t length_of(PyObject *value) { return PyList_Check(value) ? PyList_GET_SIZE(value) : PyTuple_GET_SIZE(value); }

PyObject *entry_of(PyObject *value, Py_ssize_t at) {
    return PyList_Check(value) ? PyList_GET_ITEM(value, at) : PyTuple_GET_ITEM(value, at);
}

bool is_a_number_value(PyObject *item) {
    if (PyBool_Check(item))
        return false;
    return PyLong_Check(item) || PyFloat_Check(item);
}

//   A quaternion is the four numbers a key's rotation is written and read with, x,y,z,w in that order.
constexpr Py_ssize_t kAQuaternionCarries = 4;

double a_number(PyObject *item) {
    return PyFloat_Check(item) ? PyFloat_AsDouble(item) : static_cast<double>(PyLong_AsLongLong(item));
}

std::string expectation_of(const operators::OperatorParam &spec) {
    switch (spec.type) {
    case operators::ParamType::Text:
        return "text";
    case operators::ParamType::Texts:
        return "a list of text";
    case operators::ParamType::TextGroups:
        return "a list of groups, a group a list of names";
    case operators::ParamType::Integer:
        return "an integer";
    case operators::ParamType::Number:
        return "a number";
    case operators::ParamType::Switch:
        return "a bool";
    case operators::ParamType::Integers:
    case operators::ParamType::Numbers:
        if (spec.count == 0)
            return "a list of numbers";
        return TextBuilder().literal("a list of ").integer(spec.count).literal(" numbers").take();
    case operators::ParamType::ChannelCurves:
        return "a map of channel name to four numbers";
    case operators::ParamType::PoseGroups:
        return "a list of candidates, a candidate a dict of bone name to the x,y,z,w quaternion a key on it carries";
    }
    return "text";
}

void refuse_as_a_type_error(const std::string &problem) { PyErr_SetString(PyExc_TypeError, problem.c_str()); }

std::string not_the_declared_type(const std::string &operator_name, const operators::OperatorParam &spec,
                                  const std::string &what) {
    return TextBuilder()
        .literal("operator '")
        .literal(operator_name)
        .literal("': refusing: ")
        .literal(spec.name)
        .literal(" must be ")
        .literal(expectation_of(spec))
        .literal(" (got ")
        .literal(what)
        .literal("); nothing was done")
        .take();
}

std::string holding(const char *what, const std::string &got) {
    return TextBuilder().literal(what).literal(" holding ").literal(got).take();
}

std::string more_than_it_carries(const std::string &operator_name, const operators::OperatorParam &spec,
                                 const char *unit, long long most, long long got) {
    return TextBuilder()
        .literal("operator '")
        .literal(operator_name)
        .literal("': refusing: ")
        .literal(spec.name)
        .literal(" carries at most ")
        .integer(most)
        .literal(" ")
        .literal(unit)
        .literal(" (got ")
        .integer(got)
        .literal("); nothing was done")
        .take();
}

std::string a_list_of_the_declared_length(const std::string &operator_name, const operators::OperatorParam &spec,
                                          long long wanted, long long got) {
    return TextBuilder()
        .literal("operator '")
        .literal(operator_name)
        .literal("': refusing: ")
        .literal(spec.name)
        .literal(" must be a list of ")
        .integer(wanted)
        .literal(" numbers (got a list of ")
        .integer(got)
        .literal("); nothing was done")
        .take();
}

}

bool put_one_parameter(const std::string &operator_name, const operators::Operator &op,
                       const operators::OperatorParam &spec, PyObject *value, operators::Params &out) {
    switch (spec.type) {
    case operators::ParamType::Text: {
        if (!PyUnicode_Check(value)) {
            refuse_as_a_type_error(not_the_declared_type(operator_name, spec, kind_name(value)));
            return false;
        }
        Py_ssize_t size = 0;
        const char *body = PyUnicode_AsUTF8AndSize(value, &size);
        if (body == nullptr)
            return false;
        operators::put_param(out, op, spec.name, std::string_view(body, static_cast<std::size_t>(size)));
        return true;
    }
    case operators::ParamType::Texts: {
        if (!a_sequence(value)) {
            refuse_as_a_type_error(not_the_declared_type(operator_name, spec, kind_name(value)));
            return false;
        }
        const Py_ssize_t count = length_of(value);
        if (count > static_cast<Py_ssize_t>(operators::kTextsAtMost)) {
            refuse_as_a_type_error(more_than_it_carries(operator_name, spec, "entries",
                                                        static_cast<long long>(operators::kTextsAtMost), count));
            return false;
        }
        operators::Texts texts;
        for (Py_ssize_t at = 0; at < count; ++at) {
            PyObject *item = entry_of(value, at);
            if (!PyUnicode_Check(item)) {
                refuse_as_a_type_error(not_the_declared_type(operator_name, spec, holding("a list", kind_name(item))));
                return false;
            }
            Py_ssize_t size = 0;
            const char *body = PyUnicode_AsUTF8AndSize(item, &size);
            if (body == nullptr)
                return false;
            texts.value[static_cast<std::size_t>(at)] = std::string_view(body, static_cast<std::size_t>(size));
            texts.count = static_cast<std::uint8_t>(at + 1);
        }
        operators::put_param(out, op, spec.name, texts);
        return true;
    }
    case operators::ParamType::TextGroups: {
        if (!a_sequence(value)) {
            refuse_as_a_type_error(not_the_declared_type(operator_name, spec, kind_name(value)));
            return false;
        }
        const Py_ssize_t groups = length_of(value);
        if (groups > static_cast<Py_ssize_t>(operators::kGroupsAtMost)) {
            refuse_as_a_type_error(more_than_it_carries(operator_name, spec, "groups",
                                                        static_cast<long long>(operators::kGroupsAtMost), groups));
            return false;
        }
        operators::TextGroups held;
        std::size_t at_name = 0;
        for (Py_ssize_t group = 0; group < groups; ++group) {
            PyObject *one = entry_of(value, group);
            if (!a_sequence(one)) {
                refuse_as_a_type_error(not_the_declared_type(operator_name, spec, holding("a list", kind_name(one))));
                return false;
            }
            const Py_ssize_t count = length_of(one);
            if (count == 0) {
                refuse_as_a_type_error(TextBuilder()
                                           .literal("operator '")
                                           .literal(operator_name)
                                           .literal("': refusing: ")
                                           .literal(spec.name)
                                           .literal(" carries a group that names no bone (group ")
                                           .integer(static_cast<long long>(group + 1))
                                           .literal("); nothing was done")
                                           .take());
                return false;
            }
            const std::size_t over_all_groups = at_name + static_cast<std::size_t>(count);
            if (over_all_groups > operators::kGroupNamesAtMost) {
                refuse_as_a_type_error(more_than_it_carries(operator_name, spec, "names over all its groups",
                                                            static_cast<long long>(operators::kGroupNamesAtMost),
                                                            static_cast<long long>(over_all_groups)));
                return false;
            }
            for (Py_ssize_t at = 0; at < count; ++at) {
                PyObject *name = entry_of(one, at);
                if (!PyUnicode_Check(name)) {
                    refuse_as_a_type_error(
                        not_the_declared_type(operator_name, spec, holding("a group", kind_name(name))));
                    return false;
                }
                Py_ssize_t size = 0;
                const char *body = PyUnicode_AsUTF8AndSize(name, &size);
                if (body == nullptr)
                    return false;
                held.names[at_name] = std::string_view(body, static_cast<std::size_t>(size));
                at_name += 1;
            }
            held.ends[group] = static_cast<std::uint8_t>(at_name);
            held.groups = static_cast<std::uint8_t>(group + 1);
        }
        held.count = static_cast<std::uint8_t>(at_name);
        operators::put_param(out, op, spec.name, held);
        return true;
    }
    case operators::ParamType::Integer: {
        if (!PyLong_Check(value) || PyBool_Check(value)) {
            refuse_as_a_type_error(not_the_declared_type(operator_name, spec, kind_name(value)));
            return false;
        }
        const long long whole = PyLong_AsLongLong(value);
        if (PyErr_Occurred() != nullptr)
            return false;
        operators::put_param(out, op, spec.name, whole);
        return true;
    }
    case operators::ParamType::Number: {
        if (!is_a_number_value(value)) {
            refuse_as_a_type_error(not_the_declared_type(operator_name, spec, kind_name(value)));
            return false;
        }
        const double number = a_number(value);
        if (PyErr_Occurred() != nullptr)
            return false;
        operators::put_param(out, op, spec.name, number);
        return true;
    }
    case operators::ParamType::Switch:
        if (!PyBool_Check(value)) {
            refuse_as_a_type_error(not_the_declared_type(operator_name, spec, kind_name(value)));
            return false;
        }
        operators::put_param(out, op, spec.name, value == Py_True);
        return true;
    case operators::ParamType::Integers:
    case operators::ParamType::Numbers: {
        if (!a_sequence(value)) {
            refuse_as_a_type_error(not_the_declared_type(operator_name, spec, kind_name(value)));
            return false;
        }
        const Py_ssize_t count = length_of(value);
        if ((spec.count != 0 && count != spec.count) || count > 4) {
            refuse_as_a_type_error(
                a_list_of_the_declared_length(operator_name, spec, spec.count == 0 ? 4 : spec.count, count));
            return false;
        }
        operators::Numbers numbers;
        for (Py_ssize_t at = 0; at < count; ++at) {
            PyObject *item = entry_of(value, at);
            if (!is_a_number_value(item)) {
                refuse_as_a_type_error(not_the_declared_type(operator_name, spec, holding("a list", kind_name(item))));
                return false;
            }
            numbers.value[static_cast<std::size_t>(at)] = a_number(item);
            numbers.count = static_cast<std::uint8_t>(at + 1);
            if (PyErr_Occurred() != nullptr)
                return false;
        }
        operators::put_param(out, op, spec.name, numbers);
        return true;
    }
    case operators::ParamType::ChannelCurves: {
        if (!PyDict_Check(value)) {
            refuse_as_a_type_error(not_the_declared_type(operator_name, spec, kind_name(value)));
            return false;
        }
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
                refuse_as_a_type_error(TextBuilder()
                                           .literal("operator '")
                                           .literal(operator_name)
                                           .literal("': refusing: ")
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
                refuse_as_a_type_error(TextBuilder()
                                           .literal("operator '")
                                           .literal(operator_name)
                                           .literal("': refusing: ")
                                           .literal(spec.name)
                                           .literal(" has no channel '")
                                           .literal(channel)
                                           .literal("' (its channels are ")
                                           .literal(names.value())
                                           .literal("); nothing was done")
                                           .take());
                return false;
            }
            const bool a_run = a_sequence(numbers);
            const Py_ssize_t count = a_run ? length_of(numbers) : -1;
            TextBuilder wanted;
            wanted.literal(" must be a list of ").integer(operators::kCurveNumbers).literal(" numbers (got ");
            if (count != static_cast<Py_ssize_t>(operators::kCurveNumbers)) {
                TextBuilder why;
                why.literal("operator '")
                    .literal(operator_name)
                    .literal("': refusing: ")
                    .literal(spec.name)
                    .literal(" channel '")
                    .literal(channel)
                    .literal("'")
                    .literal(wanted.value())
                    .literal(kind_name(numbers));
                if (a_run)
                    why.literal(" of ").integer(static_cast<long long>(count));
                why.literal("); nothing was done");
                refuse_as_a_type_error(why.take());
                return false;
            }
            for (Py_ssize_t at = 0; at < count; ++at) {
                PyObject *item = entry_of(numbers, at);
                if (!is_a_number_value(item)) {
                    refuse_as_a_type_error(TextBuilder()
                                               .literal("operator '")
                                               .literal(operator_name)
                                               .literal("': refusing: ")
                                               .literal(spec.name)
                                               .literal(" channel '")
                                               .literal(channel)
                                               .literal("'")
                                               .literal(wanted.value())
                                               .literal(holding("a list", kind_name(item)))
                                               .literal("); nothing was done")
                                               .take());
                    return false;
                }
                curves.value[slot][static_cast<std::size_t>(at)] = a_number(item);
                if (PyErr_Occurred() != nullptr)
                    return false;
            }
            curves.given = static_cast<std::uint8_t>(curves.given | (1u << slot));
        }
        operators::put_param(out, op, spec.name, curves);
        return true;
    }
    case operators::ParamType::PoseGroups: {
        if (!a_sequence(value)) {
            refuse_as_a_type_error(not_the_declared_type(operator_name, spec, kind_name(value)));
            return false;
        }
        const Py_ssize_t groups = length_of(value);
        if (groups > static_cast<Py_ssize_t>(operators::kPoseGroupsAtMost)) {
            refuse_as_a_type_error(more_than_it_carries(operator_name, spec, "candidates",
                                                        static_cast<long long>(operators::kPoseGroupsAtMost), groups));
            return false;
        }
        operators::PoseGroups poses;
        std::size_t at_turn = 0;
        for (Py_ssize_t group = 0; group < groups; ++group) {
            PyObject *one = entry_of(value, group);
            if (!PyDict_Check(one)) {
                refuse_as_a_type_error(not_the_declared_type(operator_name, spec, holding("a list", kind_name(one))));
                return false;
            }
            const std::size_t over_all_candidates = at_turn + static_cast<std::size_t>(PyDict_GET_SIZE(one));
            if (over_all_candidates > operators::kPoseTurnsAtMost) {
                refuse_as_a_type_error(more_than_it_carries(operator_name, spec, "bone turns over all its candidates",
                                                            static_cast<long long>(operators::kPoseTurnsAtMost),
                                                            static_cast<long long>(over_all_candidates)));
                return false;
            }
            PyObject *bone = nullptr;
            PyObject *rotation = nullptr;
            Py_ssize_t budget = 0;
            while (PyDict_Next(one, &budget, &bone, &rotation)) {
                if (!PyUnicode_Check(bone)) {
                    refuse_as_a_type_error(TextBuilder()
                                               .literal("operator '")
                                               .literal(operator_name)
                                               .literal("': refusing: ")
                                               .literal(spec.name)
                                               .literal(" carries a candidate whose bone name is not text (got ")
                                               .literal(kind_name(bone))
                                               .literal("); nothing was done")
                                               .take());
                    return false;
                }
                Py_ssize_t name_size = 0;
                const char *body = PyUnicode_AsUTF8AndSize(bone, &name_size);
                if (body == nullptr)
                    return false;
                const bool a_run = a_sequence(rotation);
                const Py_ssize_t cells = a_run ? length_of(rotation) : -1;
                if (cells != kAQuaternionCarries) {
                    TextBuilder why;
                    why.literal("operator '")
                        .literal(operator_name)
                        .literal("': refusing: ")
                        .literal(spec.name)
                        .literal(" carries a bone whose rotation is not four numbers (got ")
                        .literal(kind_name(rotation));
                    if (a_run)
                        why.literal(" of ").integer(static_cast<long long>(cells));
                    why.literal("); nothing was done");
                    refuse_as_a_type_error(why.take());
                    return false;
                }
                double numbers[kAQuaternionCarries] = {0.0, 0.0, 0.0, 0.0};
                for (Py_ssize_t cell = 0; cell < kAQuaternionCarries; ++cell) {
                    PyObject *item = entry_of(rotation, cell);
                    if (!is_a_number_value(item)) {
                        refuse_as_a_type_error(TextBuilder()
                                                   .literal("operator '")
                                                   .literal(operator_name)
                                                   .literal("': refusing: ")
                                                   .literal(spec.name)
                                                   .literal(" carries a bone whose rotation is not four numbers"
                                                            " (got ")
                                                   .literal(kind_name(rotation))
                                                   .literal("); nothing was done")
                                                   .take());
                        return false;
                    }
                    numbers[cell] = a_number(item);
                    if (PyErr_Occurred() != nullptr)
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
        }
        poses.count = static_cast<std::uint8_t>(at_turn);
        operators::put_param(out, op, spec.name, poses);
        return true;
    }
    }
    return true;
}

}
}
