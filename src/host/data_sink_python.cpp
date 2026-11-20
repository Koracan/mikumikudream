#include "host/data_sink_python.h"

namespace mmdm {
namespace host {

PythonSink::~PythonSink() { release(); }

void PythonSink::release() {
    Py_CLEAR(pending_key_);
    for (PyObject *one : containers_)
        Py_XDECREF(one);
    containers_.clear();
    root_ = nullptr;
}

PyObject *PythonSink::take() {
    if (failed_ || root_ == nullptr) {
        release();
        return nullptr;
    }
    PyObject *root = Py_NewRef(root_);
    release();
    return root;
}

void PythonSink::put(PyObject *value) {
    if (value == nullptr) {
        failed_ = true;
        return;
    }
    if (failed_ || containers_.empty()) {
        Py_DECREF(value);
        if (!failed_) {
            failed_ = true;
            PyErr_SetString(PyExc_RuntimeError,
                            "an answer's data is one object, and this call wrote a value outside one");
        }
        return;
    }
    PyObject *top = containers_.back();
    const int written = pending_key_ != nullptr ? PyDict_SetItem(top, pending_key_, value) : PyList_Append(top, value);
    Py_CLEAR(pending_key_);
    Py_DECREF(value);
    if (written != 0)
        failed_ = true;
}

void PythonSink::open(PyObject *container) {
    if (container == nullptr) {
        failed_ = true;
        return;
    }
    if (containers_.empty()) {
        Py_DECREF(container);
        failed_ = true;
        PyErr_SetString(PyExc_RuntimeError,
                        "an answer's data is one object, and this call opened another one beside it");
        return;
    }
    Py_INCREF(container);
    put(container);
    if (failed_) {
        Py_DECREF(container);
        return;
    }
    containers_.push_back(container);
}

void PythonSink::close() {
    if (containers_.size() < 2)
        return;
    Py_DECREF(containers_.back());
    containers_.pop_back();
}

void PythonSink::key(std::string_view name) {
    note_written();
    if (failed_)
        return;
    if (containers_.empty()) {
        root_ = PyDict_New();
        if (root_ == nullptr) {
            failed_ = true;
            return;
        }
        containers_.push_back(root_);
    }
    Py_CLEAR(pending_key_);
    pending_key_ = PyUnicode_FromStringAndSize(name.data(), static_cast<Py_ssize_t>(name.size()));
    if (pending_key_ == nullptr)
        failed_ = true;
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

void PythonSink::end_object() { close(); }

void PythonSink::begin_array() {
    note_written();
    if (failed_)
        return;
    open(PyList_New(0));
}

void PythonSink::end_array() { close(); }

}
}
