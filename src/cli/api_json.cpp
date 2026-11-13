#include "cli/api_json.h"

#include <string>
#include <vector>

#include "cli/python_module.h"
#include "host_next/control_port_declaration.h"
#include "host_next/python_script.h"
#include "io/json_writer.h"
#include "operators/registry.h"

#ifndef MMDM_VERSION
#define MMDM_VERSION "0.0.0-unknown"
#endif

namespace mmdm {
namespace {

//   这个号认的是这一份出口的形状。一次导出由三块组成：exit_codes（四个身份名，各带一个号、它收哪些结局
//   与一句人话）；python_module（模块名、入口表与拒绝表 —— 一条入口报它要不要借条与一句摘要，一条拒绝
//   报它带哪个异常名、哪个状态与哪个号）；operators（每条算子报名字、一句摘要、visible、writes
//   与参数表，每条参数报名字、required、help、values 与 type）；control_port（协议号、
//   两条请求、答案那五格与三条限额）。随包只有一个内嵌模块，所以这里只有一块模块块。
//   一条名字只有一种来源，所以这里没有「它属于哪一半」那一格；这一次调用写哪几份输入只由 writes 一格说
//   （一组名字：document、view 与 history 各一份，空数组就是一份都不写）。
//   这个号也认机读答案的键：状态那一份不再答"算了几份"那一格（它说的是派生存储，不是会话），所以从 /25
//   换成 /26 —— 拿旧号读新答案的人会少一格，不该让他自己猜。
const char kApiJsonSchema[] = "mmdm.api/26";

std::string quoted(const std::string &value) { return json::quote(value); }

std::string boolean(bool value) { return value ? "true" : "false"; }

//  可写面那一格：它写的那几份输入的名字，按声明里那三个格子的先后。空数组就是一份都不写。
std::string writes_json(const Writes &writes) {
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

std::string integer(int value) { return json::integer(value); }

std::string string_array(const std::vector<std::string> &values) {
    std::string out = "[";
    for (std::size_t i = 0; i < values.size(); ++i) {
        if (i != 0)
            out += ", ";
        out += quoted(values[i]);
    }
    return out + "]";
}

std::vector<std::string> split_csv(const char *declared) {
    std::vector<std::string> values;
    if (declared == nullptr)
        return values;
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

std::string param_object(const std::string &name, bool required, const std::string &help,
                         const std::vector<std::string> &values, ParamType type) {
    std::string out = "{\"name\": " + quoted(name);
    out += ", \"required\": " + boolean(required);
    out += ", \"help\": " + quoted(help);
    out += ", \"values\": " + string_array(values);
    out += ", \"type\": " + quoted(param_type_name(type)) + "}";
    return out;
}

void append_param_rows(std::string &out, const std::vector<std::string> &rows) {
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

void append_params(std::string &out, const Operator &op) {
    std::vector<std::string> rows;
    rows.reserve(op.params.size());
    for (const OperatorParam &param : op.params) {
        rows.push_back(
            param_object(param.name, param.required, param.help, split_csv(param.values.c_str()), param.type));
    }
    append_param_rows(out, rows);
}

void append_operators(std::string &out) {
    const Registry &registry = Registry::instance();
    const std::vector<std::string> names = registry.names();
    out += "[\n";
    for (std::size_t i = 0; i < names.size(); ++i) {
        const Operator *op = registry.find(names[i]);
        if (op == nullptr)
            continue;
        out += "    {\n";
        out += "      \"name\": " + quoted(op->name) + ",\n";
        out += "      \"summary\": " + quoted(op->summary) + ",\n";
        out += "      \"visible\": " + boolean(op->declaration.visibility == OperatorVisibility::Visible) + ",\n";
        out += "      \"writes\": " + writes_json(op->declaration.writes) + ",\n";
        out += "      \"params\": ";
        append_params(out, *op);
        out += "\n    }";
        out += (i + 1 == names.size()) ? "\n" : ",\n";
    }
    out += "  ]";
}

void append_exit_codes(std::string &out) {
    out += "[\n";
    const std::vector<ExitCodeDecl> &rows = exit_code_decls();
    for (std::size_t i = 0; i < rows.size(); ++i) {
        out += "    {\"name\": " + quoted(rows[i].name);
        out += ", \"code\": " + integer(rows[i].code);
        out += ", \"outcomes\": " + quoted(rows[i].outcomes);
        out += ", \"meaning\": " + quoted(rows[i].meaning) + "}";
        out += (i + 1 == rows.size()) ? "\n" : ",\n";
    }
    out += "  ]";
}

void append_python_module(std::string &out, const std::string &name, const std::vector<PythonEntryDecl> &entries,
                          const std::vector<PythonRefusalDecl> &refusals) {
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

std::string request_object(const ControlPortRequestDecl &request) {
    std::string out = "{\"type\": " + quoted(request.type);
    out += ", \"summary\": " + quoted(request.summary);
    out += ", \"required\": " + string_array(split_csv(request.required));
    out += ", \"optional\": " + string_array(split_csv(request.optional));
    out += ", \"skips_the_queue\": " + boolean(request.skips_the_queue);
    out += ", \"why\": " + quoted(request.why) + "}";
    return out;
}

std::string field_object(const ControlPortField &field) {
    std::string out = "{\"name\": " + quoted(field.name);
    out += ", \"required\": " + boolean(field.required);
    out += ", \"meaning\": " + quoted(field.meaning) + "}";
    return out;
}

void append_rows(std::string &out, const std::vector<std::string> &rows, int indent) {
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

void append_field_table(std::string &out, const std::vector<ControlPortField> &fields) {
    std::vector<std::string> rows;
    rows.reserve(fields.size());
    for (const ControlPortField &field : fields)
        rows.push_back(field_object(field));
    append_rows(out, rows, 6);
}

void append_control_port(std::string &out) {
    out += "{\n";
    out += "    \"protocol\": " + quoted(control_port_protocol()) + ",\n";
    out += "    \"requests\": ";
    std::vector<std::string> requests;
    for (const ControlPortRequestDecl &request : control_port_requests())
        requests.push_back(request_object(request));
    append_rows(out, requests, 6);
    out += ",\n";
    out += "    \"response_fields\": ";
    append_field_table(out, control_port_response_fields());
    out += ",\n";
    out += "    \"limits\": " + control_port_limits_json() + ",\n";
    out += "    \"max_clients\": " + integer(static_cast<int>(control_port_max_clients())) + ",\n";
    out += "    \"poll_interval_ms\": " + integer(control_port_poll_interval_ms()) + "\n";
    out += "  }";
}

}

const char *api_json_schema() { return kApiJsonSchema; }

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
    out += ",\n";
    out += "  \"operators\": ";
    append_operators(out);
    out += ",\n";
    out += "  \"control_port\": ";
    append_control_port(out);
    out += "\n}\n";
    return out;
}

}
