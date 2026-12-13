#include "host/python_script_result.h"

#include "core/text_builder.h"

#include <cmath>
#include <string_view>

#include <Python.h>

namespace mmdm {

bool PortResult::preset(PyObject *globals) {
    PyObject *empty = PyDict_New();
    if (empty == nullptr)
        return false;
    const int stored = PyDict_SetItemString(globals, "result", empty);
    Py_DECREF(empty);
    return stored == 0;
}

namespace {

const std::size_t kResultDepthLimit = 128;

std::string type_of(PyObject *value) {
    const char *name = value == nullptr ? nullptr : Py_TYPE(value)->tp_name;
    return name == nullptr ? std::string("a value of no named type") : std::string(name);
}

std::string a_keyed_path(const std::string &path, const std::string &key) {
    return TextBuilder().literal(path).literal("[").text(key).literal("]").take();
}

std::string an_indexed_path(const std::string &path, Py_ssize_t index) {
    return TextBuilder().literal(path).literal("[").integer(index).literal("]").take();
}

bool write_json(PyObject *value, const std::string &path, std::size_t depth, TextBuilder &out, std::string *problem) {
    if (depth > kResultDepthLimit) {
        *problem = TextBuilder()
                       .literal("the value at ")
                       .literal(path)
                       .literal(" nests deeper than ")
                       .integer(static_cast<long long>(kResultDepthLimit))
                       .literal(" levels (or it refers to itself), so it has no JSON text")
                       .take();
        return false;
    }
    if (value == Py_None) {
        out.literal("null");
        return true;
    }
    if (PyBool_Check(value)) {
        out.literal(value == Py_True ? "true" : "false");
        return true;
    }
    if (PyUnicode_Check(value)) {
        Py_ssize_t size = 0;
        const char *body = PyUnicode_AsUTF8AndSize(value, &size);
        if (body == nullptr) {
            PyErr_Clear();
            *problem = TextBuilder().literal("the str at ").literal(path).literal(" cannot be read as UTF-8").take();
            return false;
        }
        out.text(std::string_view(body, static_cast<std::size_t>(size)));
        return true;
    }
    if (PyLong_Check(value)) {
        PyObject *text = PyObject_Str(value);
        const char *body = text == nullptr ? nullptr : PyUnicode_AsUTF8(text);
        if (body == nullptr) {
            PyErr_Clear();
            Py_XDECREF(text);
            *problem = TextBuilder().literal("the int at ").literal(path).literal(" cannot be written out").take();
            return false;
        }
        out.literal(body);
        Py_DECREF(text);
        return true;
    }
    if (PyFloat_Check(value)) {
        const double number = PyFloat_AsDouble(value);
        if (PyErr_Occurred() != nullptr) {
            PyErr_Clear();
            *problem = TextBuilder().literal("the float at ").literal(path).literal(" cannot be read").take();
            return false;
        }
        if (!std::isfinite(number)) {
            *problem = TextBuilder()
                           .literal("the float at ")
                           .literal(path)
                           .literal(" is not finite, and JSON carries no NaN or Infinity")
                           .take();
            return false;
        }
        out.number(number);
        return true;
    }
    if (PyList_Check(value) || PyTuple_Check(value)) {
        const Py_ssize_t count = PySequence_Size(value);
        if (count < 0) {
            PyErr_Clear();
            *problem =
                TextBuilder().literal("the sequence at ").literal(path).literal(" has no readable length").take();
            return false;
        }
        out.literal("[");
        for (Py_ssize_t i = 0; i < count; ++i) {
            PyObject *item = PySequence_GetItem(value, i);
            if (item == nullptr) {
                PyErr_Clear();
                *problem = TextBuilder()
                               .literal("the item at ")
                               .literal(an_indexed_path(path, i))
                               .literal(" cannot be read")
                               .take();
                return false;
            }
            if (i != 0)
                out.literal(",");
            const bool written = write_json(item, an_indexed_path(path, i), depth + 1, out, problem);
            Py_DECREF(item);
            if (!written)
                return false;
        }
        out.literal("]");
        return true;
    }
    if (PyDict_Check(value)) {
        out.literal("{");
        PyObject *key = nullptr;
        PyObject *item = nullptr;
        Py_ssize_t position = 0;
        bool first = true;
        while (PyDict_Next(value, &position, &key, &item)) {
            if (!PyUnicode_Check(key)) {
                *problem = TextBuilder()
                               .literal("an object at ")
                               .literal(path)
                               .literal(" has a key of type ")
                               .literal(type_of(key))
                               .literal(", and JSON object keys are strings")
                               .take();
                return false;
            }
            Py_ssize_t size = 0;
            const char *body = PyUnicode_AsUTF8AndSize(key, &size);
            if (body == nullptr) {
                PyErr_Clear();
                *problem = TextBuilder()
                               .literal("the object at ")
                               .literal(path)
                               .literal(" has a key that cannot be read as UTF-8")
                               .take();
                return false;
            }
            const std::string name(body, static_cast<std::size_t>(size));
            if (!first)
                out.literal(",");
            first = false;
            out.text(name);
            out.literal(":");
            if (!write_json(item, a_keyed_path(path, name), depth + 1, out, problem))
                return false;
        }
        out.literal("}");
        return true;
    }
    *problem = TextBuilder()
                   .literal("the value at ")
                   .literal(path)
                   .literal(" is of type ")
                   .literal(type_of(value))
                   .literal(", which has no JSON text")
                   .take();
    return false;
}

}

void PortResult::collect(PyObject *globals) {
    PyObject *value = PyDict_GetItemString(globals, "result");
    if (value == nullptr) {
        PyErr_Clear();
        return;
    }
    TextBuilder text;
    if (write_json(value, "result", 0, text, &problem))
        json = text.take();
    else
        PyErr_Clear();
}

}
