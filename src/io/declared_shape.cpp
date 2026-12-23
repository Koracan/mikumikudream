#include "io/declared_shape.h"

#include "core/text_builder.h"
#include "io/data_sink_declaring.h"

#include <cstddef>
#include <string>
#include <string_view>
#include <vector>

namespace mmdm {
namespace io {
namespace {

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
