#pragma once

#include "io/data_sink_declaring.h"

#include <string>
#include <vector>

namespace mmdm {
namespace io {

//   One value of a declared shape, at any depth: its name when it is a key, the kind of value it holds, whether it may
//   also be null, the keys inside it when it holds an object, and its element when it holds a list.
struct DeclaredNode {
    std::string name;
    std::string type;
    bool nullable = false;
    std::vector<DeclaredNode> fields;
    std::vector<DeclaredNode> element;
};

//   A declared shape read as one tree: 'a.b' is a key of an object, 'a[]' is one element of a list and 'a[].b' is a key
//   of the object each element of that list carries; a path of '' is the root value itself.
DeclaredNode declared_shape(const std::vector<DeclaringSink::Written> &written);

//   The Python word one declared kind is spelled with, so the module, its stub and the answer's own help page take the
//   word from the declaration instead of keeping a table beside it.
std::string python_type_name(const std::string &declared);

//   A declared shape read as the flat Python expression a reader of an answer reads: the keys of an object between
//   braces, a list as list[...] and a nullable value with ' | None' after it.
std::string declared_python_expression(const DeclaredNode &root);

}
}
