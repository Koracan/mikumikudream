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

}
}
