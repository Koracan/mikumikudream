#include "cli/api_json.h"

#include <string>
#include <vector>

#include "cli/embedded_python.h"
#include "control/control_port_declaration.h"
#include "control/control_port_interface.h"
#include "io/json_writer.h"
#include "operators/registry.h"

#ifndef MMDM_VERSION
#define MMDM_VERSION "0.0.0-unknown"
#endif

namespace mmdm {
namespace {

//   /8 → /9：算子面多了三个名字（move_camera / toggle_panel / set_language）。加法本身不算换号的理由
//   （前面那几条补记都这么写），而这一版还有第二件事：三个名字里有一个只住在界面层那一半（set_language
//   是一个没有窗口的前端根本没有的算子），于是同一个号底下的算子表在"有窗口的那一版"与"没有窗口的
//   那一版"相差三行 —— 读 /8 的人从一个前端的出口读到的名字集合，到了这一版要按"这一版有没有界面层"
//   再读一次。名字是兼容性承诺，所以算子面多出来的名字按约定带版本。
const char kApiJsonSchema[] = "mmdm.api/9";

std::string quoted(const std::string& value) { return json::quote(value); }

std::string boolean(bool value) { return value ? "true" : "false"; }

std::string integer(int value) { return json::integer(value); }

std::vector<std::string> context_requirement_names(unsigned requirements) {
    std::vector<std::string> names;
    if ((requirements & kNeedsWindow) != 0) names.push_back("window");
    if ((requirements & kNeedsSession) != 0) names.push_back("session");
    if ((requirements & kNeedsIkConstraintGraph) != 0) names.push_back("ik_constraint_graph");
    return names;
}

std::vector<std::string> way_names(Ways ways) {
    std::vector<std::string> names;
    if ((ways & kWayExecute) != 0) names.push_back("execute");
    if ((ways & (kWayInvoke | kAsAPinOnTheSessionWay)) != 0) names.push_back("invoke");
    return names;
}

std::string string_array(const std::vector<std::string>& values) {
    std::string out = "[";
    for (std::size_t i = 0; i < values.size(); ++i) {
        if (i != 0) out += ", ";
        out += quoted(values[i]);
    }
    return out + "]";
}

std::vector<std::string> split_csv(const char* declared) {
    std::vector<std::string> values;
    if (declared == nullptr) return values;
    std::string text = declared;
    while (!text.empty()) {
        const std::size_t comma = text.find(',');
        values.push_back(text.substr(0, comma));
        if (comma == std::string::npos) break;
        text = text.substr(comma + 1);
    }
    return values;
}

std::string param_object(const std::string& name, bool required,
                         const std::vector<std::string>& ways, const std::string& help,
                         const std::vector<std::string>& values, ParamType type) {
    std::string out = "{\"name\": " + quoted(name);
    out += ", \"required\": " + boolean(required);
    out += ", \"ways\": " + string_array(ways);
    out += ", \"help\": " + quoted(help);
    out += ", \"values\": " + string_array(values);
    out += ", \"type\": " + quoted(param_type_name(type)) + "}";
    return out;
}

void append_param_rows(std::string& out, const std::vector<std::string>& rows) {
    if (rows.empty()) {
        out += "[]";
        return;
    }
    out += "[\n";
    for (std::size_t i = 0; i < rows.size(); ++i) {
        out += "        " + rows[i];
        out += (i + 1 == rows.size()) ? "\n" : ",\n";
    }
    out += "      ]";
}

void append_params(std::string& out, const Operator& op) {
    std::vector<std::string> rows;
    rows.reserve(op.params.size());
    for (const OperatorParam& param : op.params) {
        rows.push_back(param_object(param.name, param.required, way_names(param.ways), param.help,
                                    split_csv(param.values.c_str()), param.type));
    }
    append_param_rows(out, rows);
}

void append_operators(std::string& out) {
    const Registry& registry = Registry::instance();
    const std::vector<std::string> names = registry.names();
    out += "[\n";
    for (std::size_t i = 0; i < names.size(); ++i) {
        const Operator* op = registry.find(names[i]);
        if (op == nullptr) continue;
        out += "    {\n";
        out += "      \"name\": " + quoted(op->name) + ",\n";
        out += "      \"summary\": " + quoted(op->summary) + ",\n";
        out += "      \"visible\": " +
               boolean(op->declaration.visibility == OperatorVisibility::Visible) + ",\n";
        out += "      \"ways\": " + string_array(way_names(op->declaration.ways)) + ",\n";
        out += "      \"requires_context\": " + boolean(op->context_requirements != 0) + ",\n";
        out += "      \"context_requirements\": " +
               string_array(context_requirement_names(op->context_requirements)) + ",\n";
        out += "      \"writes_edit_data\": " + boolean(op->declaration.writes_edit_data) + ",\n";
        out += "      \"answer_carries_data\": " + boolean(op->declaration.answer_carries_data) + ",\n";
        out += "      \"params\": ";
        append_params(out, *op);
        out += "\n    }";
        out += (i + 1 == names.size()) ? "\n" : ",\n";
    }
    out += "  ]";
}

void append_exit_codes(std::string& out) {
    out += "[\n";
    const std::vector<ExitCodeDecl>& rows = exit_code_decls();
    for (std::size_t i = 0; i < rows.size(); ++i) {
        out += "    {\"code\": " + integer(rows[i].code);
        out += ", \"outcomes\": " + quoted(rows[i].outcomes);
        out += ", \"meaning\": " + quoted(rows[i].meaning) + "}";
        out += (i + 1 == rows.size()) ? "\n" : ",\n";
    }
    out += "  ]";
}

void append_python_module(std::string& out, const std::string& name,
                          const std::vector<PythonEntryDecl>& entries,
                          const std::vector<PythonRefusalDecl>& refusals) {
    out += "{\n";
    out += "    \"name\": " + std::string(quoted(name)) + ",\n";
    out += "    \"entries\": [\n";
    for (std::size_t i = 0; i < entries.size(); ++i) {
        out += "      {\"name\": " + quoted(entries[i].name);
        out += ", \"needs_context\": " + boolean(entries[i].needs_context);
        out += ", \"summary\": " + quoted(entries[i].summary) + "}";
        out += (i + 1 == entries.size()) ? "\n" : ",\n";
    }
    out += "    ],\n";
    out += "    \"refusals\": [\n";
    for (std::size_t i = 0; i < refusals.size(); ++i) {
        OperatorResult answer;
        out += "      {\"exception\": " + quoted(refusals[i].exception_name);
        out += ", \"base_class\": " + quoted(refusals[i].base_class);
        out += ", \"status\": " + std::string(quoted(call_status_name(refusals[i].status)));
        out += ", \"exit_code\": " + integer(exit_code_for(refusals[i].status, answer)) + "}";
        out += (i + 1 == refusals.size()) ? "\n" : ",\n";
    }
    out += "    ]\n";
    out += "  }";
}

std::string op_object(const ControlPortOpDecl& op) {
    std::string out = "{\"op\": " + quoted(op.op);
    out += ", \"summary\": " + quoted(op.summary);
    out += ", \"takes\": " + string_array(split_csv(op.takes));
    out += ", \"control\": " + boolean(op.control);
    out += ", \"why\": " + quoted(op.why) + "}";
    return out;
}

std::string field_object(const ControlPortField& field) {
    std::string out = "{\"name\": " + quoted(field.name);
    out += ", \"required\": " + boolean(field.required);
    out += ", \"meaning\": " + quoted(field.meaning) + "}";
    return out;
}

void append_rows(std::string& out, const std::vector<std::string>& rows, int indent) {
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

void append_field_table(std::string& out, const std::vector<ControlPortField>& fields) {
    std::vector<std::string> rows;
    rows.reserve(fields.size());
    for (const ControlPortField& field : fields) rows.push_back(field_object(field));
    append_rows(out, rows, 6);
}

std::string block_object(const ControlPortBlockDecl& block) {
    return "{\"name\": " + quoted(block.block) + ", \"fields\": " + quoted(block.fields_key) + "}";
}

void append_control_port(std::string& out) {
    out += "{\n";
    out += "    \"protocol\": " + quoted(control_port_protocol()) + ",\n";
    out += "    \"ops\": ";
    std::vector<std::string> ops;
    for (const ControlPortOpDecl& op : control_port_shared_ops()) ops.push_back(op_object(op));
    append_rows(out, ops, 6);
    out += ",\n";
    out += "    \"blocks\": ";
    std::vector<std::string> blocks;
    for (const ControlPortBlockDecl& block : control_port_blocks()) {
        blocks.push_back(block_object(block));
    }
    append_rows(out, blocks, 6);
    out += ",\n";
    out += "    \"request_fields\": ";
    append_field_table(out, control_port_request_fields());
    out += ",\n";
    out += "    \"response_fields\": ";
    append_field_table(out, control_port_response_fields());
    out += ",\n";
    for (const ControlPortBlockDecl& block : control_port_blocks()) {
        out += "    \"" + std::string(block.fields_key) + "\": ";
        append_field_table(out, *block.fields);
        out += ",\n";
    }
    out += "    \"status_fields\": ";
    append_field_table(out, control_port_status_fields());
    out += ",\n";
    out += "    \"limit_fields\": ";
    append_field_table(out, control_port_limit_fields());
    out += ",\n";
    out += "    \"control_absent_fields\": ";
    append_field_table(out, control_port_control_absent_fields());
    out += ",\n";
    out += "    \"control_block_fields\": ";
    append_field_table(out, control_port_control_block_fields());
    out += ",\n";
    out += "    \"limits\": " + control_port_limits_json() + ",\n";
    out += "    \"max_clients\": " + integer(static_cast<int>(control_port_max_clients())) + ",\n";
    out += "    \"poll_interval_ms\": " + integer(control_port_poll_interval_ms()) + "\n";
    out += "  }";
}

std::string interface_op_object(const ControlPortInterfaceOpDecl& op) {
    std::string out = "{\"op\": " + quoted(op.op);
    out += ", \"summary\": " + quoted(op.summary);
    out += ", \"takes\": " + string_array(split_csv(op.takes));
    const char* block = op.block != nullptr && op.block->declared != nullptr
                            ? op.block->declared->block
                            : "";
    out += ", \"block\": " + quoted(block) + "}";
    return out;
}

void append_control_port_interface(std::string& out, const ControlPortInterfaceHalf& half) {
    out += "{\n";
    out += "    \"ops\": ";
    std::vector<std::string> ops;
    if (half.ops != nullptr) {
        for (const ControlPortInterfaceOpDecl& op : *half.ops) ops.push_back(interface_op_object(op));
    }
    append_rows(out, ops, 6);
    out += "\n  }";
}

}

const char* api_json_schema() { return kApiJsonSchema; }

std::string api_json_text() {
    std::string out;
    out += "{\n";
    out += "  \"schema\": " + std::string(quoted(kApiJsonSchema)) + ",\n";
    out += "  \"version\": " + std::string(quoted(MMDM_VERSION)) + ",\n";
    out += "  \"exit_codes\": ";
    append_exit_codes(out);
    out += ",\n";
    out += "  \"python_module\": ";
    append_python_module(out, python_module_name(), python_module_entries(), python_module_refusals());
    if (ui_python_module_present()) {
        out += ",\n  \"python_module_gui\": ";
        append_python_module(out, ui_python_module_name(), ui_python_module_entries(),
                             ui_python_module_refusals());
    }
    out += ",\n";
    out += "  \"operators\": ";
    append_operators(out);
    out += ",\n";
    out += "  \"control_port\": ";
    append_control_port(out);
    if (const ControlPortInterfaceHalf* half = control_port_interface_half()) {
        out += ",\n  \"control_port_interface\": ";
        append_control_port_interface(out, *half);
    }
    out += "\n}\n";
    return out;
}

}
