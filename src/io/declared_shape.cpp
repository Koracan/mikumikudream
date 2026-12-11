#include "io/declared_shape.h"

#include "core/text_builder.h"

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

void write_flat_shape(TextBuilder &out, const std::vector<DeclaredNode> &fields);

void write_flat_type(TextBuilder &out, const DeclaredNode &node) {
    if (node.type == DeclaringSink::kObject && !node.fields.empty()) {
        write_flat_shape(out, node.fields);
        return;
    }
    if (node.type == DeclaringSink::kList && !node.fields.empty()) {
        out.literal("list[");
        write_flat_shape(out, node.fields);
        out.literal("]");
        return;
    }
    out.literal(python_type_name(node.type));
}

void write_flat_shape(TextBuilder &out, const std::vector<DeclaredNode> &fields) {
    out.literal("{");
    for (std::size_t i = 0; i < fields.size(); ++i) {
        if (i != 0)
            out.literal(", ");
        out.text(fields[i].name).literal(": ");
        write_flat_type(out, fields[i]);
    }
    out.literal("}");
}

}

std::vector<DeclaredNode> declared_nodes(const std::vector<DeclaringSink::Written> &written) {
    std::vector<DeclaredNode> fields;
    for (const DeclaringSink::Written &one : written)
        insert_declared_key(fields, segments_of_path(one.path), 0, one.type);
    return fields;
}

std::string python_type_name(const std::string &declared) {
    if (declared == DeclaringSink::kString)
        return "str";
    if (declared == DeclaringSink::kInteger)
        return "int";
    if (declared == DeclaringSink::kNumber)
        return "float";
    if (declared == DeclaringSink::kTruth)
        return "bool";
    if (declared == DeclaringSink::kNull)
        return "None";
    if (declared == DeclaringSink::kObject)
        return "dict";
    if (declared == DeclaringSink::kList)
        return "list";
    return "_typing.Any";
}

std::string declared_python_expression(const std::vector<DeclaredNode> &fields) {
    TextBuilder out;
    write_flat_shape(out, fields);
    return out.take();
}

}
}
