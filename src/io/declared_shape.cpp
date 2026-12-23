#include "io/declared_shape.h"

#include "core/text_builder.h"

#include <cstddef>
#include <string>
#include <string_view>
#include <vector>

namespace mmdm {
namespace io {
namespace {

struct PathStep {
    bool element = false;
    std::string key;
};

std::vector<PathStep> steps_of(const std::string &path) {
    std::vector<PathStep> out;
    std::size_t at = 0;
    while (at < path.size()) {
        if (path[at] == '.') {
            ++at;
            continue;
        }
        if (path[at] == '[' && at + 1 < path.size() && path[at + 1] == ']') {
            out.push_back(PathStep{true, std::string()});
            at += 2;
            continue;
        }
        const std::size_t begin = at;
        while (at < path.size() && path[at] != '.' && path[at] != '[')
            ++at;
        out.push_back(PathStep{false, path.substr(begin, at - begin)});
    }
    return out;
}

void apply_kind(DeclaredNode &node, const DeclaringSink::Written &one) {
    if (one.type.empty()) {
        node.nullable = true;
        return;
    }
    if (node.type.empty() || node.type == DeclaringSink::kNone) {
        node.type = one.type;
        node.nullable = node.nullable || one.nullable;
        return;
    }
    if (one.type == node.type) {
        node.nullable = node.nullable || one.nullable;
        return;
    }
    if (node.type == DeclaringSink::kNull) {
        node.type = one.type;
        node.nullable = true;
        return;
    }
    if (one.type == DeclaringSink::kNull) {
        node.nullable = true;
        return;
    }
    node.type = DeclaringSink::kAny;
    node.nullable = node.nullable || one.nullable;
}

DeclaredNode &field_named(DeclaredNode &node, const std::string &name) {
    if (node.type.empty() || node.type == DeclaringSink::kNone)
        node.type = DeclaringSink::kObject;
    else if (node.type == DeclaringSink::kNull) {
        node.type = DeclaringSink::kObject;
        node.nullable = true;
    }
    for (DeclaredNode &field : node.fields) {
        if (field.name == name)
            return field;
    }
    DeclaredNode field;
    field.name = name;
    node.fields.push_back(std::move(field));
    return node.fields.back();
}

DeclaredNode &element_of(DeclaredNode &node) {
    if (node.type.empty() || node.type == DeclaringSink::kNone)
        node.type = DeclaringSink::kList;
    else if (node.type == DeclaringSink::kNull) {
        node.type = DeclaringSink::kList;
        node.nullable = true;
    }
    if (node.element.empty())
        node.element.push_back(DeclaredNode{});
    return node.element[0];
}

void normalize(DeclaredNode &node) {
    if (node.type.empty())
        node.type = DeclaringSink::kAny;
    if (node.type == DeclaringSink::kList && node.element.empty()) {
        DeclaredNode any;
        any.type = DeclaringSink::kAny;
        node.element.push_back(std::move(any));
    }
    for (DeclaredNode &field : node.fields)
        normalize(field);
    for (DeclaredNode &element : node.element)
        normalize(element);
}

void write_expression(TextBuilder &out, const DeclaredNode &node) {
    if (node.type == DeclaringSink::kObject && !node.fields.empty()) {
        out.literal("{");
        for (std::size_t i = 0; i < node.fields.size(); ++i) {
            if (i != 0)
                out.literal(", ");
            out.literal(node.fields[i].name).literal(": ");
            write_expression(out, node.fields[i]);
        }
        out.literal("}");
    } else if (node.type == DeclaringSink::kList) {
        out.literal("list[");
        if (node.element.empty())
            out.literal("_typing.Any");
        else
            write_expression(out, node.element[0]);
        out.literal("]");
    } else {
        out.literal(python_type_name(node.type));
    }
    if (node.nullable && node.type != DeclaringSink::kNull && node.type != DeclaringSink::kNone &&
        node.type != DeclaringSink::kAny)
        out.literal(" | None");
}

}

DeclaredNode declared_shape(const std::vector<DeclaringSink::Written> &written) {
    DeclaredNode root;
    root.type = DeclaringSink::kNone;
    for (const DeclaringSink::Written &one : written) {
        const std::vector<PathStep> steps = steps_of(one.path);
        DeclaredNode *node = &root;
        for (const PathStep &step : steps)
            node = step.element ? &element_of(*node) : &field_named(*node, step.key);
        apply_kind(*node, one);
    }
    normalize(root);
    return root;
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
    if (declared == DeclaringSink::kNull || declared == DeclaringSink::kNone)
        return "None";
    if (declared == DeclaringSink::kObject)
        return "dict";
    if (declared == DeclaringSink::kList)
        return "list";
    return "_typing.Any";
}

std::string declared_python_expression(const DeclaredNode &root) {
    TextBuilder out;
    write_expression(out, root);
    return out.take();
}

}
}
