#include "io/declared_shape.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace io {
namespace {

//   A declared path read as the segments this tree spells: 'a.b' is a key of an object, 'a[]' is one element of a list
//   (a step that names no key) and 'a[].b' is a key of the object each element of that list carries.
std::vector<std::string> segments_of_path(const std::string &path) {
    std::vector<std::string> out;
    std::string segment;
    for (const char one : path) {
        if (one == ']') {
            out.push_back(std::string());
            continue;
        }
        if (one == '.' || one == '[') {
            if (!segment.empty()) {
                out.push_back(segment);
                segment.clear();
            }
            continue;
        }
        segment.push_back(one);
    }
    if (!segment.empty())
        out.push_back(segment);
    return out;
}

void insert_declared_key(std::vector<DeclaredNode> &fields, const std::vector<std::string> &segments, std::size_t at,
                         const char *type) {
    while (at < segments.size() && segments[at].empty())
        ++at;
    if (at >= segments.size())
        return;
    DeclaredNode *node = nullptr;
    for (DeclaredNode &one : fields) {
        if (one.name == segments[at])
            node = &one;
    }
    if (node == nullptr) {
        fields.push_back(DeclaredNode{segments[at], std::string(), std::string(), {}});
        node = &fields.back();
    }
    std::size_t next = at + 1;
    while (next < segments.size() && segments[next].empty())
        ++next;
    if (next >= segments.size()) {
        if (at + 1 < segments.size()) {
            if (node->element.empty())
                node->element = type;
        } else if (node->type.empty()) {
            node->type = type;
        }
        return;
    }
    insert_declared_key(node->fields, segments, next, type);
}

}

std::vector<DeclaredNode> declared_nodes(const std::vector<DeclaringSink::Written> &written) {
    std::vector<DeclaredNode> fields;
    for (const DeclaringSink::Written &one : written)
        insert_declared_key(fields, segments_of_path(one.path), 0, one.type);
    return fields;
}

}
}
