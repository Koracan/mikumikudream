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

//   闭集那一格在声明表里是逗号分隔的一串（会话命令的 edit_pose 就是）⇒ 出口把它渲染成数组：
//   消费者读到的「合法取值」与那条命令自己读的是同一串名字。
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

//   参数那一格：**两张表同一个形状** —— 每个参数一个对象（名字 / 必填 / 收不收值 / 一句说明 /
//   合法取值）。算子那张与会话命令那张都经这一个渲染，于是「同形状」这件事是**同一段代码**，
//   不是两处各自摆成一样（摆成一样的第二处一定会漂）。
//
//   values 空数组 = 这个参数不是闭集（算子那些今天都不是：它们的取值由算子自己判）。闭集的那一
//   格才是「闭集带合法取值」，而且那些名字不是这里抄的 —— 它们来自它唯一那一份出处。
std::string param_object(const std::string& name, bool required, bool takes_value,
                         const std::string& help, const std::vector<std::string>& values) {
    std::string out = "{\"name\": " + quoted(name);
    out += ", \"required\": " + boolean(required);
    out += ", \"takes_value\": " + boolean(takes_value);
    out += ", \"help\": " + quoted(help);
    out += ", \"values\": " + string_array(values) + "}";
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
        rows.push_back(param_object(param.name, param.required, param.takes_value, param.help, {}));
    }
    append_param_rows(out, rows);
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
//
//   参数那一格与算子那张**同一个形状**（见 param_object / append_param_rows）：每个参数一个对象，
//   带一句说明；闭集那一格带合法取值（edit_pose 的 component 就是那七个姿态分量名，名字来自
//   eval/pose_components.h 那一份唯一声明，这里不抄）。会话命令的参数都是位置参数 ⇒ 必填、都收值
//   （个数与名字由声明表定，判据在 session_executor.cpp），所以那两位今天恒为 true。
void append_session(std::string& out) {
    const std::vector<SessionCommandDecl>& commands = session_command_decls();
    out += "[\n";
    for (std::size_t i = 0; i < commands.size(); ++i) {
        out += "    {\n";
        out += "      \"name\": " + quoted(commands[i].name) + ",\n";
        out += "      \"params\": ";
        std::vector<std::string> rows;
        rows.reserve(commands[i].params.size());
        for (const SessionParamDecl& param : commands[i].params) {
            rows.push_back(param_object(param.name, true, true,
                                        param.help == nullptr ? std::string() : param.help,
                                        split_csv(param.values)));
        }
        append_param_rows(out, rows);
        out += ",\n";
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
