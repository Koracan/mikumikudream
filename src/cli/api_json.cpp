#include "cli/api_json.h"

#include <string>
#include <vector>

#include "cli/embedded_python.h"
#include "control/control_port_declaration.h"
#include "io/json_writer.h"
#include "operators/registry.h"

#ifndef MMDM_VERSION
#define MMDM_VERSION "0.0.0-unknown"
#endif

namespace mmdm {
namespace {

const char kApiJsonSchema[] = "mmdm.api/2";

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
        //   闭集那一列是**声明**里就带着的（算子自己写的那一串，取自取值唯一那一份符号）⇒
        //   出口报的就是它，不是出口自己拼的第二份名单。
        rows.push_back(param_object(param.name, param.required, param.takes_value, param.help,
                                    split_csv(param.values.c_str())));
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
        //   答案带不带数据那一半：读的是算子自己那一格声明（不另列名单）。
        out += "      \"answer_carries_data\": " + boolean(op->answer_carries_data) + ",\n";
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

//   一个 Python 出口那一块：名字 / 入口 / 拒绝。**两层各自的那一块由这一段渲染**（不是两段摆成
//   一样），所以"同一个形状"是同一份代码，不是两处各自长得像。
//
//   refusals 那几行是**声明**（名字与状态），不是算子层那几个类的第二份定义：按状态取名字与基类的
//   读者问 python_module_refusal()，它读的是声明表那唯一一处。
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
        //   这一码问的是**那一份**映射（状态 + 答案两样）。这几行对应的状态都不是"跑过了"
        //   （跑过了那一格由答案说：同一个类还可以由"跑过了但什么都没做"那一次交回来），
        //   所以这里递一份空答案 —— 这些状态一个字节都不读它。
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

//   会话命令那一族（mmdm.session.*）：脚本与外部驱动方真正用来驱动会话的那些名字。
//   渲染自算子层那一份声明表（operators/session_family.h 的 session_rows()）⇒「那一族真的有这些」
//   与「出口报这些」只有一个答案。
//
//   参数那一格与算子那张**同一个形状**（见 param_object / append_param_rows）：每个参数一个对象，
//   带一句说明；闭集那一格带合法取值（edit_pose 的 component 就是那七个姿态分量名，名字来自
//   eval/pose_components.h 那一份唯一声明，这里不抄）。会话命令的参数都收一个值（个数与名字由
//   声明表定，判据在 session_executor.cpp），而"必填"那一格照抄声明里那一格：一个名字两条路的那
//   一行里它是**并集**表 —— 只有"两条路都真的需要"的那几个是必填，命令行那条路自己的要求（例如
//   --model）由它自己的实现具名拒绝。闭集那一格报的是**这一条路**收的那几个取值（两条路不同的
//   那一格在声明里也只有一处：参数的 session_values）。
void append_session(std::string& out) {
    const std::vector<SessionRowDecl>& commands = session_rows();
    out += "[\n";
    for (std::size_t i = 0; i < commands.size(); ++i) {
        out += "    {\n";
        out += "      \"name\": " + quoted(commands[i].name) + ",\n";
        out += "      \"params\": ";
        std::vector<std::string> rows;
        rows.reserve(commands[i].params.size());
        for (const SessionRowParam& param : commands[i].params) {
            const std::string& values =
                param.session_values.empty() ? param.values : param.session_values;
            rows.push_back(param_object(param.name, param.required, true, param.help,
                                        split_csv(values.c_str())));
        }
        append_param_rows(out, rows);
        out += ",\n";
        out += "      \"summary\": " + quoted(commands[i].doc) + "\n";
        out += "    }";
        out += (i + 1 == commands.size()) ? "\n" : ",\n";
    }
    out += "  ]";
}
//   控制端口那一块：协议号 / 逐 op 表 / 请求与响应的字段表 / 五张块表 / 那几条数。它**照搬**
//   control/control_port_declaration.h 那一份声明（窗口那一侧读的也是它）—— 出口自己一个名字、
//   一个数字都不写，所以「加一个 op / 改一条限额」只改那一处，而这一块跟着动。
//
//   一条 op 的五格：op 名 / 一句英文接口文本 / 它收的那几个**请求字段** / 是不是控制类 / 为什么
//   必须由端口线程直接答（非控制类留空串）。takes 那一格是声明里那串逗号分隔的名字渲染成的
//   数组：空数组 = 这条 op 一个字段都不收（与线上那几条控制类请求的 takes 是同一句话）。
std::string op_object(const ControlPortOpDecl& op) {
    std::string out = "{\"op\": " + quoted(op.op);
    out += ", \"summary\": " + quoted(op.summary);
    out += ", \"takes\": " + string_array(split_csv(op.takes));
    out += ", \"control\": " + boolean(op.control);
    out += ", \"why\": " + quoted(op.why) + "}";
    return out;
}

//   一份字段的声明（请求字段 / 响应字段 / 各块字段同一个形状）：名字 / 必填 / 它在说什么。
std::string field_object(const ControlPortField& field) {
    std::string out = "{\"name\": " + quoted(field.name);
    out += ", \"required\": " + boolean(field.required);
    out += ", \"meaning\": " + quoted(field.meaning) + "}";
    return out;
}

//   一张表的行：每行一个对象；indent 是行首缩进（收尾那个方括号少两格）。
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

void append_control_port(std::string& out) {
    out += "{\n";
    out += "    \"protocol\": " + quoted(control_port_protocol()) + ",\n";
    out += "    \"ops\": ";
    std::vector<std::string> ops;
    for (const ControlPortOpDecl& op : control_port_ops()) ops.push_back(op_object(op));
    append_rows(out, ops, 6);
    out += ",\n";
    out += "    \"request_fields\": ";
    append_field_table(out, control_port_request_fields());
    out += ",\n";
    out += "    \"response_fields\": ";
    append_field_table(out, control_port_response_fields());
    out += ",\n";
    out += "    \"widget_fields\": ";
    append_field_table(out, control_port_widget_fields());
    out += ",\n";
    out += "    \"phase_fields\": ";
    append_field_table(out, control_port_phase_fields());
    out += ",\n";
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
    append_python_module(out, python_module_name(), python_module_entries(), python_module_refusals());
    //   界面层那一层的出口：**这个前端真的有它时才报**。没有它时那一块整个缺席 —— 缺席就是"没有"
    //   这一层，而不是"有这一层，里面什么都没有"（一张空表会把两件事说成一件）。
    if (ui_python_module_present()) {
        out += ",\n  \"python_module_gui\": ";
        append_python_module(out, ui_python_module_name(), ui_python_module_entries(),
                             ui_python_module_refusals());
    }
    out += ",\n";
    out += "  \"session\": ";
    append_session(out);
    out += ",\n";
    out += "  \"operators\": ";
    append_operators(out);
    out += ",\n";
    out += "  \"control_port\": ";
    append_control_port(out);
    out += "\n}\n";
    return out;
}

}  // namespace mmdm
