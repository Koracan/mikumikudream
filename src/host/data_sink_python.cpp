#include "host/data_sink_python.h"

namespace mmdm {
namespace host {

PythonSink::~PythonSink() { release(); }

void PythonSink::release() {
    Py_CLEAR(pending_key_);
    containers_.clear();
    Py_CLEAR(root_);
}

void PythonSink::set_failed(const char *why) {
    if (failed_)
        return;
    failed_ = true;
    PyErr_SetString(PyExc_RuntimeError, why);
}

PyObject *PythonSink::take() {
    containers_.clear();
    Py_CLEAR(pending_key_);
    if (failed_) {
        Py_CLEAR(root_);
        return nullptr;
    }
    PyObject *root = root_;
    root_ = nullptr;
    if (root == nullptr)
        return Py_NewRef(Py_None);
    return root;
}

bool PythonSink::put(PyObject *value) {
    if (value == nullptr) {
        failed_ = true;
        return false;
    }
    if (failed_) {
        Py_DECREF(value);
        return false;
    }
    if (containers_.empty()) {
        if (root_ != nullptr) {
            Py_DECREF(value);
            set_failed("an answer is one value, and this call wrote another at the top level");
            return false;
        }
        root_ = value;
        return true;
    }
    PyObject *top = containers_.back();
    if (pending_key_ != nullptr) {
        if (!PyDict_Check(top)) {
            Py_CLEAR(pending_key_);
            Py_DECREF(value);
            set_failed("a key can only name a member of an object");
            return false;
        }
    } else if (!PyList_Check(top)) {
        Py_DECREF(value);
        set_failed("a value in an object needs a key");
        return false;
    }
    const int written = pending_key_ != nullptr ? PyDict_SetItem(top, pending_key_, value) : PyList_Append(top, value);
    Py_CLEAR(pending_key_);
    if (written != 0) {
        failed_ = true;
        Py_DECREF(value);
        return false;
    }
    Py_DECREF(value);
    return true;
}

void PythonSink::open(PyObject *container) {
    if (put(container))
        containers_.push_back(container);
}

void PythonSink::close(bool array) {
    if (failed_ || containers_.empty())
        return;
    PyObject *top = containers_.back();
    if (array ? !PyList_Check(top) : !PyDict_Check(top)) {
        set_failed(array ? "an array closed where an object was open" : "an object closed where an array was open");
        return;
    }
    containers_.pop_back();
}

void PythonSink::key(std::string_view name) {
    note_written();
    if (failed_)
        return;
    if (containers_.empty()) {
        if (root_ != nullptr) {
            set_failed("a key can only name a member of an object");
            return;
        }
        PyObject *root = PyDict_New();
        if (root == nullptr) {
            failed_ = true;
            return;
        }
        root_ = root;
        containers_.push_back(root);
    }
    PyObject *top = containers_.back();
    if (!PyDict_Check(top)) {
        set_failed("a key can only name a member of an object");
        return;
    }
    PyObject *key = PyUnicode_FromStringAndSize(name.data(), static_cast<Py_ssize_t>(name.size()));
    if (key == nullptr) {
        failed_ = true;
        return;
    }
    Py_CLEAR(pending_key_);
    pending_key_ = key;
}

void PythonSink::text(std::string_view value) {
    note_written();
    if (failed_)
        return;
    put(PyUnicode_FromStringAndSize(value.data(), static_cast<Py_ssize_t>(value.size())));
}

void PythonSink::integer(long long value) {
    note_written();
    if (failed_)
        return;
    put(PyLong_FromLongLong(value));
}

void PythonSink::number(double value) {
    note_written();
    if (failed_)
        return;
    put(PyFloat_FromDouble(value));
}

void PythonSink::truth(bool value) {
    note_written();
    if (failed_)
        return;
    put(Py_NewRef(value ? Py_True : Py_False));
}

void PythonSink::null() {
    note_written();
    if (failed_)
        return;
    put(Py_NewRef(Py_None));
}

void PythonSink::begin_object() {
    note_written();
    if (failed_)
        return;
    open(PyDict_New());
}

void PythonSink::end_object() { close(false); }

void PythonSink::begin_array() {
    note_written();
    if (failed_)
        return;
    open(PyList_New(0));
}

void PythonSink::end_array() { close(true); }

}
}
