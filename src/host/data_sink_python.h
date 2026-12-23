#pragma once

#include "io/data_sink.h"

#include <Python.h>

#include <string_view>
#include <vector>

namespace mmdm {
namespace host {

//   The sink a script's answer is built in: the object a call answers with is made here, one PyObject at a time, so the
//   answer never exists as JSON text and no number is ever spelled into digits for the interpreter to read back. A
//   call that writes nothing answers None, a root scalar or list is that Python value, and keys form an object.
class PythonSink : public io::DataSink {
  public:
    PythonSink() = default;
    ~PythonSink() override;
    PythonSink(const PythonSink &) = delete;
    PythonSink &operator=(const PythonSink &) = delete;

    //   The root object this call built, as a new reference: None when nothing was written; nullptr when building it
    //   failed, in which case a Python error is already set.
    PyObject *take();

    void key(std::string_view name) override;
    void text(std::string_view value) override;
    void integer(long long value) override;
    void number(double value) override;
    void truth(bool value) override;
    void null() override;
    void begin_object() override;
    void end_object() override;
    void begin_array() override;
    void end_array() override;

  private:
    void set_failed(const char *why);
    bool put(PyObject *value);
    void open(PyObject *container);
    void close(bool array);
    void release();

    std::vector<PyObject *> containers_;
    PyObject *root_ = nullptr;
    PyObject *pending_key_ = nullptr;
    bool failed_ = false;
};

}
}
