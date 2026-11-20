#pragma once

#include <Python.h>

#include <cstddef>
#include <string>

namespace mmdm {
namespace host {

//   One JSON text as the objects a caller reads, built here and not through json.loads: this front end produced the text
//   itself, so the grammar this accepts is the one it writes. nullptr with *err set is a text this layer could not have
//   written (a bug on this side, never a caller error).
PyObject *json_to_python(const char *text, std::size_t size, std::string *err);

}
}
