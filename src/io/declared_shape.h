#pragma once

#include "io/data_sink_declaring.h"

#include <string>
#include <vector>

namespace mmdm {
namespace io {

//   One key of a declared shape, at any depth: its name, the kind of value it holds, the kind of one element when it
//   holds a list, and the keys inside it when it holds an object (a list whose elements are objects carries their keys
//   here).
struct DeclaredNode {
    std::string name;
    std::string type;
    std::string element;
    std::vector<DeclaredNode> fields;
};

//   A declared shape read as its tree of keys: 'a.b' is a key of an object, 'a[]' is one element of a list and 'a[].b'
//   is a key of the object each element of that list carries.
std::vector<DeclaredNode> declared_nodes(const std::vector<DeclaringSink::Written> &written);

//   The Python word one declared kind is spelled with, so the module, its stub and the answer's own help page take the
//   word from the declaration instead of keeping a table beside it.
std::string python_type_name(const std::string &declared);

//   A declared shape read as the flat Python expression a reader of an answer reads: the keys of an object between
//   braces, a list of objects as list[...], and a list of anything else as list.
std::string declared_python_expression(const std::vector<DeclaredNode> &fields);

}
}
