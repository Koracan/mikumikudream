#include "host/python_ops_source.h"

#include "core/text_builder.h"
#include "io/data_sink_declaring.h"
#include "io/declared_shape.h"
#include "operators/operator.h"
#include "operators/registry.h"

#include <cstddef>
#include <string>
#include <string_view>
#include <vector>

namespace mmdm {
namespace {

const char kImports[] = "import typing as _typing\n\n";
const char kIndent[] = "    ";

std::string camel_of(std::string_view name) {
    std::string out;
    bool at_the_start_of_a_word = true;
    for (const char one : name) {
        if (one == '_' || one == '-') {
            at_the_start_of_a_word = true;
            continue;
        }
        const bool a_lowercase_letter = at_the_start_of_a_word && one >= 'a' && one <= 'z';
        out.push_back(a_lowercase_letter ? static_cast<char>(one - ('a' - 'A')) : one);
        at_the_start_of_a_word = false;
    }
    return out;
}

//   The spelling a declared parameter takes as a Python parameter: a name is an identifier there, so the hyphen a
//   declaration may carry in its own spelling cannot be one.
std::string python_param_name(const std::string &declared) {
    std::string out = declared;
    for (char &one : out) {
        if (one == '-')
            one = '_';
    }
    return out;
}

void write_shape(TextBuilder &out, const std::vector<io::DeclaredNode> &fields, const std::string &type_name);

//   What one key carries, in Python's words: a private type of its own when it carries an object, so a reader can see
//   the keys inside it.
std::string annotation_of(TextBuilder &out, const io::DeclaredNode &node, const std::string &type_name) {
    if (node.type == io::DeclaringSink::kObject) {
        write_shape(out, node.fields, type_name);
        return type_name;
    }
    if (node.type == io::DeclaringSink::kList) {
        if (node.fields.empty())
            return TextBuilder().literal("list[").literal(io::python_type_name(node.element)).literal("]").take();
        write_shape(out, node.fields, type_name);
        return TextBuilder().literal("list[").literal(type_name).literal("]").take();
    }
    return io::python_type_name(node.type);
}

void write_shape(TextBuilder &out, const std::vector<io::DeclaredNode> &fields, const std::string &type_name) {
    std::vector<std::string> annotations;
    annotations.reserve(fields.size());
    for (const io::DeclaredNode &field : fields)
        annotations.push_back(annotation_of(out, field, type_name + camel_of(field.name)));
    out.literal(type_name).literal(" = _typing.TypedDict('").literal(type_name).literal("', {");
    for (std::size_t i = 0; i < fields.size(); ++i) {
        if (i != 0)
            out.literal(", ");
        out.text(fields[i].name).literal(": ").literal(annotations[i]);
    }
    out.literal("})\n\n");
}

bool takes_a_closed_set(const operators::OperatorParam &param) {
    return param.type == operators::ParamType::Text && !operators::split_csv(param.values).empty();
}

std::string param_annotation(const operators::OperatorParam &param) {
    if (takes_a_closed_set(param)) {
        TextBuilder out;
        out.literal("_typing.Literal[");
        const std::vector<std::string> values = operators::split_csv(param.values);
        for (std::size_t i = 0; i < values.size(); ++i) {
            if (i != 0)
                out.literal(", ");
            out.text(values[i]);
        }
        out.literal("]");
        return out.take();
    }
    switch (param.type) {
    case operators::ParamType::Text:
        return "str";
    case operators::ParamType::Texts:
        return "list[str]";
    case operators::ParamType::TextGroups:
        return "list[list[str]]";
    case operators::ParamType::Integer:
        return "int";
    case operators::ParamType::Number:
        return "float";
    case operators::ParamType::Switch:
        return "bool";
    case operators::ParamType::Integers:
        return "list[int]";
    case operators::ParamType::Numbers:
        return "list[float]";
    case operators::ParamType::ChannelCurves:
        return "dict[str, list[float]]";
    case operators::ParamType::PoseGroups:
        return "list[dict[str, list[float]]]";
    }
    return "str";
}

//   What one call writes, in the one sentence its docstring ends on: the three cells a call may write are read off the
//   declaration, so a reader is told what this call touches without a second table saying it.
std::string writes_sentence(const operators::Writes &writes) {
    TextBuilder out;
    bool said = false;
    if (writes.edit_data) {
        out.literal("Edits the edit data");
        said = true;
    }
    if (writes.view) {
        out.literal(writes.edit_data ? " and moves the view" : "Moves the view");
        said = true;
    }
    if (writes.history)
        out.literal(said ? "; it writes the undo history" : "Writes the undo history");
    else if (!said)
        return "Reads.";
    out.literal(".");
    return out.take();
}

//   What help() answers: the sentence, one per parameter, what the call writes, and the answer's shape as the same flat
//   expression the answer class carries, so a reader of either gets the keys and their types.
std::string doc_of(const operators::Operator &op, const std::string &answer_text) {
    TextBuilder out;
    out.literal(op.summary);
    for (const operators::OperatorParam &param : op.params)
        out.literal("\n\n").literal(python_param_name(param.name)).literal(": ").literal(param.help);
    out.literal("\n\n").literal(writes_sentence(op.declaration.writes));
    out.literal("\n\nReturns: ").literal(answer_text);
    return out.take();
}

//   One definition: the parameters Python can take, the docstring a reader gets from help(), and the one call that
//   hands the values to the table in the order it declares them.
void write_definition(TextBuilder &out, const operators::Operator &op, const std::string &answer_type,
                      const std::string &answer_text, bool for_a_stub) {
    out.literal("def ").literal(op.name).literal("(");
    bool first = true;
    for (int pass = 0; pass < 2; ++pass) {
        for (const operators::OperatorParam &param : op.params) {
            if (param.required != (pass == 0))
                continue;
            if (!first)
                out.literal(", ");
            first = false;
            out.literal(python_param_name(param.name)).literal(": ").literal(param_annotation(param));
            if (!param.required)
                out.literal(" | None = None");
        }
    }
    out.literal(") -> ").literal(answer_type).literal(":\n");
    out.literal(kIndent).text(doc_of(op, answer_text)).literal("\n");
    if (for_a_stub) {
        out.literal(kIndent).literal("...\n\n");
        return;
    }
    out.literal(kIndent).literal("return _call('").literal(op.name).literal("', (");
    for (std::size_t i = 0; i < op.params.size(); ++i) {
        if (i != 0)
            out.literal(", ");
        out.literal(python_param_name(op.params[i].name));
    }
    if (!op.params.empty())
        out.literal(",");
    out.literal("))\n\n");
}

void write_operator(TextBuilder &out, const operators::Operator &op, bool for_a_stub) {
    const std::string answer_type = TextBuilder().literal("_").literal(camel_of(op.name)).literal("Answer").take();
    io::DeclaringSink sink;
    op.declares_data(sink);
    const std::vector<io::DeclaredNode> fields = io::declared_nodes(sink.written());
    const std::string answer_text = io::declared_python_expression(fields);
    write_shape(out, fields, answer_type);
    //   The stub carries the docstring alone: a stub declares types and assigns nothing.
    if (!for_a_stub)
        out.literal(answer_type).literal(".__doc__ = ").text(answer_text).literal("\n\n");
    write_definition(out, op, answer_type, answer_text, for_a_stub);
}

//   What dir() answers: the names the table registers, so the module reads as the table itself -- the internal half
//   stays here, under its underscore, and the answer types and _call stay out of the way of a reader browsing it.
void write_the_directory(TextBuilder &out) {
    out.literal("_dir_names = [");
    bool first = true;
    for (const std::string &name : operators::Registry::instance().names()) {
        if (!first)
            out.literal(", ");
        first = false;
        out.literal("'").literal(name).literal("'");
    }
    out.literal("]\n\n");
    out.literal("def __dir__():\n").literal(kIndent).literal("return list(_dir_names)\n\n");
}

}

std::string python_ops_source(bool for_a_stub) {
    TextBuilder out;
    out.literal(kImports);
    for (const std::string &name : operators::Registry::instance().names()) {
        const operators::Operator *op = operators::Registry::instance().find(name);
        if (op == nullptr)
            continue;
        write_operator(out, *op, for_a_stub);
    }
    //   The stub names types and nothing else, so it has no directory to answer for.
    if (!for_a_stub)
        write_the_directory(out);
    return out.take();
}

}
