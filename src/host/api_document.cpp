#include "host/api_document.h"

#include "host/control_port_declaration.h"
#include "host/python_module.h"
#include "host/python_script.h"
#include "io/data_sink_declaring.h"
#include "io/text_builder.h"
#include "mmdm_version.h"
#include "operators/answer.h"
#include "operators/operator.h"
#include "operators/registry.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace {

void write_writes(io::TextBuilder &out, const operators::Writes &writes) {
    out.literal("[");
    if (writes.document)
        out.literal("\"document\"");
    if (writes.document && writes.view)
        out.literal(", ");
    if (writes.view)
        out.literal("\"view\"");
    if ((writes.document || writes.view) && writes.history)
        out.literal(", ");
    if (writes.history)
        out.literal("\"history\"");
    out.literal("]");
}

void write_text_array(io::TextBuilder &out, const std::vector<std::string> &values) {
    out.literal("[");
    for (std::size_t i = 0; i < values.size(); ++i) {
        if (i != 0)
            out.literal(", ");
        out.text(values[i]);
    }
    out.literal("]");
}

void write_param(io::TextBuilder &out, const operators::OperatorParam &param) {
    out.literal("{\"name\": ").text(param.name);
    out.literal(", \"required\": ").truth(param.required);
    out.literal(", \"help\": ").text(param.help);
    out.literal(", \"values\": ");
    write_text_array(out, operators::split_csv(param.values));
    out.literal(", \"type\": ").text(operators::param_type_name(param.type));
    out.literal("}");
}

void write_params(io::TextBuilder &out, const operators::Operator &op) {
    if (op.params.empty()) {
        out.literal("[]");
        return;
    }
    out.literal("[\n");
    for (std::size_t i = 0; i < op.params.size(); ++i) {
        out.literal("        ");
        write_param(out, op.params[i]);
        out.literal((i + 1 == op.params.size()) ? "\n" : ",\n");
    }
    out.literal("      ]");
}

//   One key of a declared shape, at any depth: the name, the kind, and the fields inside it.
struct DeclaredNode {
    std::string name;
    std::string type;
    std::vector<DeclaredNode> fields;
};

//   A declared path read as the segments this document spells: 'a.b' is a key of an object, 'a[]' is one element of a
//   list (a step that names no key) and 'a[].b' is a key of the object each element of that list carries.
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
        fields.push_back(DeclaredNode{segments[at], std::string(), {}});
        node = &fields.back();
    }
    if (at + 1 >= segments.size()) {
        if (node->type.empty())
            node->type = type;
        return;
    }
    insert_declared_key(node->fields, segments, at + 1, type);
}

void write_declared_node(io::TextBuilder &out, const DeclaredNode &node) {
    out.literal("{\"name\": ").text(node.name);
    out.literal(", \"type\": ").text(node.type);
    out.literal(", \"optional\": false, \"help\": \"\", \"fields\": [");
    for (std::size_t i = 0; i < node.fields.size(); ++i) {
        if (i != 0)
            out.literal(", ");
        write_declared_node(out, node.fields[i]);
    }
    out.literal("]}");
}

//   The shape an operator declares by writing it into a declaring sink: the answer's own code runs once against that
//   sink and what it wrote is what this document publishes, so the two cannot drift apart.
void write_declared_cell(io::TextBuilder &out, const operators::Operator &op) {
    io::DeclaringSink sink;
    op.declares_data(sink);
    std::vector<DeclaredNode> fields;
    for (const io::DeclaringSink::Written &written : sink.written())
        insert_declared_key(fields, segments_of_path(written.path), 0, written.type);
    out.literal("{\"purpose\": ").text(op.summary);
    out.literal(", \"shapeless\": \"\", \"one_key_two_kinds\": \"\", \"fields\": [");
    for (std::size_t i = 0; i < fields.size(); ++i) {
        if (i != 0)
            out.literal(", ");
        write_declared_node(out, fields[i]);
    }
    out.literal("]}");
}

void write_operators(io::TextBuilder &out) {
    const operators::Registry &registry = operators::Registry::instance();
    const std::vector<std::string> names = registry.names();
    out.literal("[\n");
    for (std::size_t i = 0; i < names.size(); ++i) {
        const operators::Operator *op = registry.find(names[i]);
        if (op == nullptr)
            continue;
        out.literal("    {\n");
        out.literal("      \"name\": ").text(op->name).literal(",\n");
        out.literal("      \"summary\": ").text(op->summary).literal(",\n");
        out.literal("      \"visible\": ")
            .truth(op->declaration.visibility == operators::OperatorVisibility::Visible)
            .literal(",\n");
        out.literal("      \"writes\": ");
        write_writes(out, op->declaration.writes);
        out.literal(",\n");
        out.literal("      \"data\": ");
        write_declared_cell(out, *op);
        out.literal(",\n");
        out.literal("      \"params\": ");
        write_params(out, *op);
        out.literal("\n    }");
        out.literal((i + 1 == names.size()) ? "\n" : ",\n");
    }
    out.literal("  ]");
}

//   The four codes this front end answers with, in the order of the enumeration. The wording is the front end's own:
//   what a caller may conclude from each number, not what the code inside does to reach it.
struct ExitCodeRow {
    const char *name;
    int code;
    const char *outcomes;
    const char *meaning;
};

const ExitCodeRow kExitCodes[] = {
    {"judged_yes", operators::kJudgedYes, "Ran (judged yes)", "it ran and the judgement was yes"},
    {"judged_no", operators::kJudgedNo, "Ran (ok=false)",
     "it ran, and its answer is ok=false: the operator answered no, or the call failed (a script that"
     " crashed on its own is this one too)"},
    {"never_ran", operators::kRefused, "UnknownOperator | InvalidParams | FlagScopeRefused | ContextRefused",
     "the call never ran: this front end refused it before anything was executed, so nothing was done"},
    {"no_entry", operators::kNoSuchName, "the names this front end has", "this front end has no such name"},
};

void write_exit_codes(io::TextBuilder &out) {
    const std::size_t count = sizeof(kExitCodes) / sizeof(kExitCodes[0]);
    out.literal("[\n");
    for (std::size_t i = 0; i < count; ++i) {
        const ExitCodeRow &row = kExitCodes[i];
        out.literal("    {\"name\": ").text(row.name);
        out.literal(", \"code\": ").integer(row.code);
        out.literal(", \"outcomes\": ").text(row.outcomes);
        out.literal(", \"meaning\": ").text(row.meaning);
        out.literal("}");
        out.literal((i + 1 == count) ? "\n" : ",\n");
    }
    out.literal("  ]");
}

void write_python_module(io::TextBuilder &out) {
    out.literal("{\n");
    out.literal("    \"name\": ").text(python_module_name()).literal(",\n");
    out.literal("    \"entries\": [\n");
    const std::vector<PythonEntryDecl> &entries = python_module_entries();
    for (std::size_t i = 0; i < entries.size(); ++i) {
        out.literal("      {\"name\": ").text(entries[i].name);
        out.literal(", \"needs_context\": ").truth(entries[i].needs_context);
        out.literal(", \"summary\": ").text(entries[i].summary).literal("}");
        out.literal((i + 1 == entries.size()) ? "\n" : ",\n");
    }
    out.literal("    ],\n");
    out.literal("    \"refusals\": [\n");
    const std::vector<PythonRefusalDecl> &refusals = python_module_refusals();
    for (std::size_t i = 0; i < refusals.size(); ++i) {
        out.literal("      {\"exception\": ").text(refusals[i].exception_name);
        out.literal(", \"base_class\": ").text(refusals[i].base_class);
        out.literal(", \"status\": ").text(operators::call_status_name(refusals[i].status));
        out.literal(", \"exit_code\": ")
            .integer(operators::exit_code_of(refusals[i].status, operators::OperatorResult()))
            .literal("}");
        out.literal((i + 1 == refusals.size()) ? "\n" : ",\n");
    }
    out.literal("    ]\n");
    out.literal("  }");
}

void write_request(io::TextBuilder &out, const ControlPortRequestDecl &request) {
    out.literal("{\"type\": ").text(request.type);
    out.literal(", \"summary\": ").text(request.summary);
    out.literal(", \"required\": ");
    write_text_array(out, operators::split_csv(request.required));
    out.literal(", \"optional\": ");
    write_text_array(out, operators::split_csv(request.optional));
    out.literal(", \"skips_the_queue\": ").truth(request.skips_queue);
    out.literal(", \"why\": ").text(request.why);
    out.literal("}");
}

void write_field(io::TextBuilder &out, const ControlPortField &field) {
    out.literal("{\"name\": ").text(field.name);
    out.literal(", \"required\": ").truth(field.required);
    out.literal(", \"meaning\": ").text(field.meaning);
    out.literal("}");
}

template <class Row, class One> void write_rows(io::TextBuilder &out, const std::vector<Row> &rows, One one) {
    if (rows.empty()) {
        out.literal("[]");
        return;
    }
    out.literal("[\n");
    for (std::size_t i = 0; i < rows.size(); ++i) {
        out.literal("      ");
        one(out, rows[i]);
        out.literal((i + 1 == rows.size()) ? "\n" : ",\n");
    }
    out.literal("    ]");
}

void write_control_port(io::TextBuilder &out) {
    out.literal("{\n");
    out.literal("    \"requests\": ");
    write_rows(out, control_port_requests(), write_request);
    out.literal(",\n");
    out.literal("    \"response_fields\": ");
    write_rows(out, control_port_response_fields(), write_field);
    out.literal(",\n");
    out.literal("    \"limits\": ");
    write_control_port_limits(out);
    out.literal(",\n");
    out.literal("    \"max_clients\": ").integer(static_cast<long long>(control_port_max_clients())).literal(",\n");
    out.literal("    \"poll_interval_ms\": ").integer(control_port_poll_interval_ms()).literal("\n");
    out.literal("  }");
}

}

std::string api_json_text(const std::string &version) {
    io::TextBuilder out;
    out.literal("{\n");
    out.literal("  \"schema\": ").text(MMDM_API_SCHEMA).literal(",\n");
    out.literal("  \"version\": ").text(version).literal(",\n");
    out.literal("  \"exit_codes\": ");
    write_exit_codes(out);
    out.literal(",\n");
    out.literal("  \"python_module\": ");
    write_python_module(out);
    out.literal(",\n");
    out.literal("  \"operators\": ");
    write_operators(out);
    out.literal(",\n");
    out.literal("  \"control_port\": ");
    write_control_port(out);
    out.literal("\n}\n");
    return out.take();
}

}
