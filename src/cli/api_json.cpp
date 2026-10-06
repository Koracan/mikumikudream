#include "cli/api_json.h"

#include <string>
#include <vector>

#include "cli/embedded_python.h"
#include "io/json_writer.h"
#include "operators/registry.h"

#ifndef MMDM_VERSION
#define MMDM_VERSION "0.0.0-unknown"
#endif

namespace mmdm {
namespace {

const char kApiJsonSchema[] = "mmdm.api/1";

std::string quoted(const std::string& value) { return json::quote(value); }

std::string boolean(bool value) { return value ? "true" : "false"; }

std::string integer(int value) { return json::integer(value); }

// 「需要交互上下文的哪几样」那几位 -> 名字（顺序固定：窗口 / 会话 / 约束图）。
std::vector<std::string> context_requirement_names(unsigned requirements) {
    std::vector<std::string> names;
    if ((requirements & kNeedsWindow) != 0) names.push_back("window");
    if ((requirements & kNeedsSession) != 0) names.push_back("session");
    if ((requirements & kNeedsIkConstraintGraph) != 0) names.push_back("ik_constraint_graph");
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

//   会话命令声明表里「收哪几个参数」是一格逗号分隔的文本 ⇒ 出口把它渲染成一个**名字**数组：
//   消费者拿这份数组就能真的把一次调用拼出来，而不是只知道「收两个」。
std::vector<std::string> param_names(const char* declared) {
    std::vector<std::string> names;
    if (declared == nullptr) return names;
    std::string text = declared;
    while (!text.empty()) {
        const std::size_t comma = text.find(',');
        names.push_back(text.substr(0, comma));
        if (comma == std::string::npos) break;
        text = text.substr(comma + 1);
    }
    return names;
}

void append_params(std::string& out, const Operator& op) {
    if (op.params.empty()) {
        out += "[]";
        return;
    }
    out += "[\n";
    for (std::size_t i = 0; i < op.params.size(); ++i) {
        const OperatorParam& param = op.params[i];
        out += "        {\"name\": " + quoted(param.name);
        out += ", \"required\": " + boolean(param.required);
        out += ", \"takes_value\": " + boolean(param.takes_value);
        out += ", \"help\": " + quoted(param.help) + "}";
        out += (i + 1 == op.params.size()) ? "\n" : ",\n";
    }
    out += "      ]";
}

void append_operators(std::string& out) {
    const Registry& registry = Registry::instance();
    const std::vector<std::string> names = registry.names();   // 已排序
    out += "[\n";
    for (std::size_t i = 0; i < names.size(); ++i) {
        const Operator* op = registry.find(names[i]);
        if (op == nullptr) continue;   // 名字与注册表同步取的，理论上到不了；到不了也不许崩
        out += "    {\n";
        out += "      \"name\": " + quoted(op->name) + ",\n";
        out += "      \"summary\": " + quoted(op->summary) + ",\n";
        out += "      \"visible\": " +
               boolean(op->visibility == OperatorVisibility::Visible) + ",\n";
        out += "      \"requires_context\": " + boolean(op->context_requirements != 0) + ",\n";
        out += "      \"context_requirements\": " +
               string_array(context_requirement_names(op->context_requirements)) + ",\n";
        out += "      \"writes_edit_data\": " + boolean(op->writes_edit_data) + ",\n";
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

void append_python_module(std::string& out) {
    out += "{\n";
    out += "    \"name\": " + std::string(quoted(python_module_name())) + ",\n";
    out += "    \"entries\": [\n";
    const std::vector<PythonEntryDecl>& entries = python_module_entries();
    for (std::size_t i = 0; i < entries.size(); ++i) {
        out += "      {\"name\": " + quoted(entries[i].name);
        out += ", \"needs_context\": " + boolean(entries[i].needs_context);
        out += ", \"summary\": " + quoted(entries[i].summary) + "}";
        out += (i + 1 == entries.size()) ? "\n" : ",\n";
    }
    out += "    ],\n";
    out += "    \"refusals\": [\n";
    const std::vector<PythonRefusalDecl>& refusals = python_module_refusals();
    for (std::size_t i = 0; i < refusals.size(); ++i) {
        out += "      {\"exception\": " + quoted(refusals[i].exception_name);
        out += ", \"base_class\": " + quoted(refusals[i].base_class);
        out += ", \"status\": " + std::string(quoted(call_status_name(refusals[i].status)));
        out += ", \"exit_code\": " + integer(exit_code_for(refusals[i].status, false)) + "}";
        out += (i + 1 == refusals.size()) ? "\n" : ",\n";
    }
    out += "    ]\n";
    out += "  }";
}

//   会话命令那一族（mmdm.session.*）：脚本与外部驱动方真正用来驱动会话的那些名字。
//   渲染自 session_command_decls() 那一份声明表 ⇒「模块里真的有这些」与「出口报这些」只有一个答案。
void append_session(std::string& out) {
    const std::vector<SessionCommandDecl>& commands = session_command_decls();
    out += "[\n";
    for (std::size_t i = 0; i < commands.size(); ++i) {
        out += "    {\n";
        out += "      \"name\": " + quoted(commands[i].name) + ",\n";
        out += "      \"params\": " + string_array(param_names(commands[i].params)) + ",\n";
        out += "      \"summary\": " + quoted(commands[i].doc) + "\n";
        out += "    }";
        out += (i + 1 == commands.size()) ? "\n" : ",\n";
    }
    out += "  ]";
}

}  // namespace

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
    append_python_module(out);
    out += ",\n";
    out += "  \"session\": ";
    append_session(out);
    out += ",\n";
    out += "  \"operators\": ";
    append_operators(out);
    out += "\n}\n";
    return out;
}

}  // namespace mmdm
