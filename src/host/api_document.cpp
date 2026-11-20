#include "host/api_document.h"

#include "host/control_port_declaration.h"
#include "host/python_module.h"
#include "host/python_script.h"
#include "io/data_sink_declaring.h"
#include "io/json_writer.h"
#include "mmdm_version.h"
#include "operators/answer.h"
#include "operators/operator.h"
#include "operators/registry.h"

#include <string>
#include <vector>

namespace mmdm {
namespace {

std::string quoted(const std::string &value) { return json::quote(value); }

std::string boolean(bool value) { return value ? "true" : "false"; }

std::string writes_json(const operators::Writes &writes) {
    std::string out = "[";
    if (writes.document)
        out += "\"document\"";
    if (writes.document && writes.view)
        out += ", ";
    if (writes.view)
        out += "\"view\"";
    if ((writes.document || writes.view) && writes.history)
        out += ", ";
    if (writes.history)
        out += "\"history\"";
    return out + "]";
}

std::vector<std::string> split_csv(const std::string &declared) {
    std::vector<std::string> values;
    std::string text = declared;
    while (!text.empty()) {
        const std::size_t comma = text.find(',');
        values.push_back(text.substr(0, comma));
        if (comma == std::string::npos)
            break;
        text = text.substr(comma + 1);
    }
    return values;
}

std::string string_array(const std::vector<std::string> &values) {
    std::string out = "[";
    for (std::size_t i = 0; i < values.size(); ++i) {
        if (i != 0)
            out += ", ";
        out += quoted(values[i]);
    }
    return out + "]";
}

std::string a_param(const operators::OperatorParam &param) {
    std::string out = "{\"name\": " + quoted(param.name);
    out += ", \"required\": " + boolean(param.required);
    out += ", \"help\": " + quoted(param.help);
    out += ", \"values\": " + string_array(split_csv(param.values));
    out += ", \"type\": " + quoted(operators::param_type_name(param.type)) + "}";
    return out;
}

void append_the_params(std::string &out, const operators::Operator &op) {
    if (op.params.empty()) {
        out += "[]";
        return;
    }
    out += "[\n";
    for (std::size_t i = 0; i < op.params.size(); ++i) {
        out += "        " + a_param(op.params[i]);
        out += (i + 1 == op.params.size()) ? "\n" : ",\n";
    }
    out += "      ]";
}

//   One field of a data cell, at any depth, as the one line a reader parses: the key it is written under, the kind
//   of value it carries, whether an answer may leave it out, its one sentence, and the fields inside it.
std::string a_field(const operators::DataField &field) {
    std::string out = "{\"name\": " + quoted(field.name);
    out += ", \"type\": " + quoted(operators::data_type_name(field.type));
    out += ", \"optional\": " + boolean(field.optional);
    out += ", \"help\": " + quoted(field.help);
    out += ", \"fields\": ";
    if (field.fields.empty()) {
        out += "[]";
    } else {
        out += "[";
        for (std::size_t i = 0; i < field.fields.size(); ++i) {
            if (i != 0)
                out += ", ";
            out += a_field(field.fields[i]);
        }
        out += "]";
    }
    return out + "}";
}

std::string data_cell(const operators::AnswerData &data) {
    std::string out = "{\"purpose\": " + quoted(data.purpose);
    out += ", \"shapeless\": " + quoted(data.shapeless);
    out += ", \"one_key_two_kinds\": " + quoted(data.one_key_two_kinds);
    out += ", \"fields\": ";
    if (data.fields.empty()) {
        out += "[]}";
        return out;
    }
    out += "[\n";
    for (std::size_t i = 0; i < data.fields.size(); ++i) {
        out += "        " + a_field(data.fields[i]);
        out += (i + 1 == data.fields.size()) ? "\n" : ",\n";
    }
    out += "      ]}";
    return out;
}

//   One key of a declared shape, at any depth: the name, the kind, and the fields inside it.
struct DeclaredNode {
    std::string name;
    std::string type;
    std::vector<DeclaredNode> fields;
};

//   A declared path read as the segments this document spells: 'a.b' is a key of an object, 'a[]' is one element of a
//   list (a step that names no key) and 'a[].b' is a key of the object each element of that list carries.
std::vector<std::string> segments_of_the_path(const std::string &path) {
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

void insert_the_declared_key(std::vector<DeclaredNode> &fields, const std::vector<std::string> &segments,
                             std::size_t at, const char *type) {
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
    insert_the_declared_key(node->fields, segments, at + 1, type);
}

std::string declared_node_json(const DeclaredNode &node) {
    std::string out = "{\"name\": " + quoted(node.name);
    out += ", \"type\": " + quoted(node.type);
    out += ", \"optional\": false, \"help\": \"\", \"fields\": [";
    for (std::size_t i = 0; i < node.fields.size(); ++i) {
        if (i != 0)
            out += ", ";
        out += declared_node_json(node.fields[i]);
    }
    out += "]}";
    return out;
}

//   The shape an operator declares by writing it into a declaring sink: the answer's own code runs once against that
//   sink and what it wrote is what this document publishes, so the two cannot drift apart.
std::string declared_cell(const operators::Operator &op) {
    io::DeclaringSink sink;
    op.declares_the_data(sink);
    std::vector<DeclaredNode> fields;
    for (const io::DeclaringSink::Written &written : sink.written())
        insert_the_declared_key(fields, segments_of_the_path(written.path), 0, written.type);
    std::string out = "{\"purpose\": " + quoted(op.summary);
    out += ", \"shapeless\": \"\", \"one_key_two_kinds\": \"\", \"fields\": [";
    for (std::size_t i = 0; i < fields.size(); ++i) {
        if (i != 0)
            out += ", ";
        out += declared_node_json(fields[i]);
    }
    out += "]}";
    return out;
}

void append_the_operators(std::string &out) {
    const operators::Registry &registry = operators::Registry::instance();
    const std::vector<std::string> names = registry.names();
    out += "[\n";
    for (std::size_t i = 0; i < names.size(); ++i) {
        const operators::Operator *op = registry.find(names[i]);
        if (op == nullptr)
            continue;
        out += "    {\n";
        out += "      \"name\": " + quoted(op->name) + ",\n";
        out += "      \"summary\": " + quoted(op->summary) + ",\n";
        out += "      \"visible\": " + boolean(op->declaration.visibility == operators::OperatorVisibility::Visible) +
               ",\n";
        out += "      \"writes\": " + writes_json(op->declaration.writes) + ",\n";
        out += "      \"data\": " + (op->declares_the_data ? declared_cell(*op) : data_cell(op->answer_data)) + ",\n";
        out += "      \"params\": ";
        append_the_params(out, *op);
        out += "\n    }";
        out += (i + 1 == names.size()) ? "\n" : ",\n";
    }
    out += "  ]";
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
    {"judged_no", operators::kJudgedNo, "Ran (judged no)",
     "it ran, and the judgement was no (a script that crashed on its own is this one too)"},
    {"refused", operators::kRefused,
     "Ran (refused) | UnknownOperator | InvalidParams | FlagScopeRefused | ContextRefused",
     "it was refused: nothing was done"},
    {"no_entry", operators::kNoSuchName, "the names this front end has", "this front end has no such name"},
};

void append_the_exit_codes(std::string &out) {
    const std::size_t count = sizeof(kExitCodes) / sizeof(kExitCodes[0]);
    out += "[\n";
    for (std::size_t i = 0; i < count; ++i) {
        const ExitCodeRow &row = kExitCodes[i];
        out += "    {\"name\": " + quoted(row.name);
        out += ", \"code\": " + json::integer(row.code);
        out += ", \"outcomes\": " + quoted(row.outcomes);
        out += ", \"meaning\": " + quoted(row.meaning) + "}";
        out += (i + 1 == count) ? "\n" : ",\n";
    }
    out += "  ]";
}

void append_the_python_module(std::string &out) {
    out += "{\n";
    out += "    \"name\": " + quoted(python_module_name()) + ",\n";
    out += "    \"entries\": [\n";
    const std::vector<PythonEntryDecl> &entries = python_module_entries();
    for (std::size_t i = 0; i < entries.size(); ++i) {
        out += "      {\"name\": " + quoted(entries[i].name);
        out += ", \"needs_context\": " + boolean(entries[i].needs_context);
        out += ", \"summary\": " + quoted(entries[i].summary) + "}";
        out += (i + 1 == entries.size()) ? "\n" : ",\n";
    }
    out += "    ],\n";
    out += "    \"refusals\": [\n";
    const std::vector<PythonRefusalDecl> &refusals = python_module_refusals();
    for (std::size_t i = 0; i < refusals.size(); ++i) {
        out += "      {\"exception\": " + quoted(refusals[i].exception_name);
        out += ", \"base_class\": " + quoted(refusals[i].base_class);
        out += ", \"status\": " + quoted(operators::call_status_name(refusals[i].status));
        out += ", \"exit_code\": " +
               json::integer(operators::exit_code_of(refusals[i].status, operators::OperatorResult())) + "}";
        out += (i + 1 == refusals.size()) ? "\n" : ",\n";
    }
    out += "    ]\n";
    out += "  }";
}

void append_the_rows(std::string &out, const std::vector<std::string> &rows, int indent) {
    if (rows.empty()) {
        out += "[]";
        return;
    }
    const std::string pad(static_cast<std::size_t>(indent), ' ');
    out += "[\n";
    for (std::size_t i = 0; i < rows.size(); ++i) {
        out += pad + rows[i];
        out += (i + 1 == rows.size()) ? "\n" : ",\n";
    }
    out += pad.substr(2) + "]";
}

std::string a_request(const ControlPortRequestDecl &request) {
    std::string out = "{\"type\": " + quoted(request.type);
    out += ", \"summary\": " + quoted(request.summary);
    out += ", \"required\": " + string_array(split_csv(request.required));
    out += ", \"optional\": " + string_array(split_csv(request.optional));
    out += ", \"skips_the_queue\": " + boolean(request.skips_the_queue);
    out += ", \"why\": " + quoted(request.why) + "}";
    return out;
}

std::string a_field(const ControlPortField &field) {
    std::string out = "{\"name\": " + quoted(field.name);
    out += ", \"required\": " + boolean(field.required);
    out += ", \"meaning\": " + quoted(field.meaning) + "}";
    return out;
}

void append_the_control_port(std::string &out) {
    out += "{\n";
    std::vector<std::string> requests;
    for (const ControlPortRequestDecl &request : control_port_requests())
        requests.push_back(a_request(request));
    out += "    \"requests\": ";
    append_the_rows(out, requests, 6);
    out += ",\n";
    std::vector<std::string> fields;
    for (const ControlPortField &field : control_port_response_fields())
        fields.push_back(a_field(field));
    out += "    \"response_fields\": ";
    append_the_rows(out, fields, 6);
    out += ",\n";
    out += "    \"limits\": " + control_port_limits_json() + ",\n";
    out += "    \"max_clients\": " + json::integer(static_cast<long long>(control_port_max_clients())) + ",\n";
    out += "    \"poll_interval_ms\": " + json::integer(control_port_poll_interval_ms()) + "\n";
    out += "  }";
}

}

std::string api_json_text(const std::string &version) {
    std::string out;
    out += "{\n";
    out += "  \"schema\": " + quoted(MMDM_API_SCHEMA) + ",\n";
    out += "  \"version\": " + quoted(version) + ",\n";
    out += "  \"exit_codes\": ";
    append_the_exit_codes(out);
    out += ",\n";
    out += "  \"python_module\": ";
    append_the_python_module(out);
    out += ",\n";
    out += "  \"operators\": ";
    append_the_operators(out);
    out += ",\n";
    out += "  \"control_port\": ";
    append_the_control_port(out);
    out += "\n}\n";
    return out;
}

}
