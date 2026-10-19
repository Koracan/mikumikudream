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

//   /4 → /5：出口多了一块 control_port_interface（界面层那一半：哪几条请求、每条带哪一块），而
//   control_port.ops 那一把键底下的集合从"两半的并"变成"算子层那一半"（键名没变、行数少了，
//   界面层那两条搬到第二块里去了）—— 读 /4 的人会按旧读法把两块读成一块，所以换号。
//
//   /5 → /6：每条算子多一格 ways（这条算子在哪个前端有入口）、每条参数多一格 ways（这条参数在哪几条
//   路上会被履行），外加 python_module.entries 里 invoke_operator 那一句的说明跟着前置判定改了
//   （它从前说"算子自己那条轮询先被问"，而 06 之后那两段判定由安装期合成，"先问谁"不再是读者能
//   依赖的形状）。读 /5 的人手里没有这两格：一条算子在命令行上跑不跑得起来他只能从 requires_context
//   反推，而一条参数属于哪条路他一格都读不到。少报一格就是另一种承诺，所以换号。
//
//   /6 → /7：参数 ways 那一格的**值**变了（15 条参数），而且多了一种**空的**取值。那 15 条从前写的是
//   乐观的 both（两条路都收），而其中 15 条只有一条路履行它们 —— 交互那条路上的 --model/--motion/
//   --output/--bindings/--frames/--goal 由各自的规则按名拒（拒绝 = rc=2），无头那条路上的 --chain 同样，
//   而 motion_restore_record 的 --model/--motion/--output 哪条路都不履行（报 []）。读 /6 的人会把那三条
//   当成"两条路都收"，那正是这一次修掉的缺陷；格子里的值一换，他必须重新读一遍出口。信封与别的格子
//   一格没动（mmdm.control 因此**不涨**：某几条请求答案里的 exit_code 从 1 变成 2 落在"拒绝 = 2"
//   那一档 —— 它早就在退出码表里，不是这一版新造的形状）。
//
//   /7 → /8：参数对象少了一格。那条逐参数的 bool 说的是"这个参数收不收值"，而它只在一条参数上是 false
//   —— 值能不能省本来就由参数类型答（开关型光给名字就是它的 on），恒真的一格不是信息。读 /7 的人手里
//   有这一格、也能靠它在"这个参数不收值"上不做判断，所以少报一格就是另一种承诺。同一次算子面多了一个
//   名字（pick 成为算子）：加法本身不算换号的理由，但它与上面那一格一起出，读者一次就能读完。这次
//   重构的其余部分（删掉那条字符串门、界面层自己注册算子、会话操作成为库内私有）不改出口的形状 ——
//   信封与别的格子一格没动（mmdm.control 因此不涨：请求、字段、块与限额逐格相同）。
//
//   /8 → /9：算子面多了三个名字（move_camera / toggle_panel / set_language）。加法本身不算换号的理由
//   （前面那几条补记都这么写），而这一版还有第二件事：三个名字里有一个只住在界面层那一半（set_language
//   是一个没有窗口的前端根本没有的算子），于是同一个号底下的算子表在"有窗口的那一版"与"没有窗口的
//   那一版"相差三行 —— 读 /8 的人从一个前端的出口读到的名字集合，到了这一版要按"这一版有没有界面层"
//   再读一次。名字是兼容性承诺，所以算子面多出来的名字按约定带版本。
const char kApiJsonSchema[] = "mmdm.api/9";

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

//   「有哪几条路」那几位 -> 名字（顺序固定：execute 在前、invoke 在后）。
//
//   钉子那一位（kAsAPinOnTheSessionWay）报成 invoke：那根钉子是**在会话那条路上**被履行的那一种
//   方式（它要与会话自己的值一致），不是第三条路 —— 读者问的是"这个前端有没有这条入口"。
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

//   闭集那一格在声明表里是逗号分隔的一串（算子 edit_pose 就是）⇒ 出口把它渲染成数组：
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

//   参数那一格：每个参数一个对象（名字 / 必填 / 在哪几条路上被履行 / 一句说明 / 合法取值 / 收哪一类值）。
//   「收不收值」不是一格：每条参数都收一个值，收的是哪一类由 type 那一格答。
//   算子的参数与会话上那一族（同一张声明表长出来的算子）都经这一个渲染，于是「同形状」这件事是
//   **同一段代码**，不是两处各自摆成一样（摆成一样的第二处一定会漂）。
//
//   values 空数组 = 这个参数不是闭集。闭集的那一格才是「闭集带合法取值」，而且那些名字不是这里
//   抄的 —— 它们来自它唯一那一份出处。type 那一格也一样：名字问 param_type_name()（**那一份**
//   类型的名字，帮助读的也是它），出口不另起一套机器名。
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
        //   闭集那一列是**声明**里就带着的（算子自己写的那一串，取自取值唯一那一份符号）⇒
        //   出口报的就是它，不是出口自己拼的第二份名单。
        //   适用域那一格读的是**声明**里那一位集（安装期已经保证"含交互路的算子都写了"，没有交互路的
        //   算子被填成它自己那几条路）：出口不替任何参数推断它在哪条路上。
        rows.push_back(param_object(param.name, param.required, way_names(param.ways), param.help,
                                    split_csv(param.values.c_str()), param.type));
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
               boolean(op->declaration.visibility == OperatorVisibility::Visible) + ",\n";
        //   这条算子在哪个前端有入口：读的是声明里那一格（06 起必填），不是"函数指针空不空"。
        out += "      \"ways\": " + string_array(way_names(op->declaration.ways)) + ",\n";
        out += "      \"requires_context\": " + boolean(op->context_requirements != 0) + ",\n";
        out += "      \"context_requirements\": " +
               string_array(context_requirement_names(op->context_requirements)) + ",\n";
        out += "      \"writes_edit_data\": " + boolean(op->declaration.writes_edit_data) + ",\n";
        //   答案带不带数据那一半：读的是算子自己那一格声明（不另列名单）。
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

//   控制端口**算子层那一半**：协议号 / 逐 op 表 / 请求与响应的字段表 / 那几张块形状表 / 那几条
//   数。它**照搬** control/control_port_declaration.h 那一份声明（窗口那一侧读的也是它）—— 出口
//   自己一个名字、一个数字都不写，所以「加一条 op / 改一条限额」只改那一处，而这一块跟着动。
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

//   信封的块词汇里那一条：块的名字 + 它的形状报在哪张表里（两个名字都来自那一份词汇）。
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
    //   信封的块词汇（一份答案在固定那几格之外还可能带哪几块读数）：共享的那一半，两份出口里一样；
    //   "哪一条请求带哪一块"报在下面那一块里（interface 那一张表）。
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
    //   各块的形状：表名与它那几行都从上面那份词汇来（少一块、换个名都会在这一处同时变）。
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

//   控制端口**界面层那一半**：这一层加的那几条请求，每条一行（名字 / 一句英文接口文本 / 它收的
//   那几个请求字段 / 它的答案多出来的那一块的名字）。它与上面那一块一样照搬声明
//   （control/control_port_interface.h）—— 出口一个名字都不写。
//
//   这一块**整个缺席**在那些没有界面层的前端里（见 api_json_text）：缺席就是"没有这一层"，不是
//   一张空表。各块的形状报在算子层那一块里（上面那份块词汇说了每一块的形状住在哪个键下）—— 信封的
//   词汇是共享的那一半，而这里说的是"哪一条请求带哪一块"。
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
    out += "  \"operators\": ";
    append_operators(out);
    out += ",\n";
    out += "  \"control_port\": ";
    append_control_port(out);
    //   界面层那一半：**这个前端真的有它时才报**，与上面那一块 python_module_gui 同一条口径 ——
    //   没有它时整块缺席（缺席就是"没有这一层"，而不是"有这一层，里面什么都没有"）。
    if (const ControlPortInterfaceHalf* half = control_port_interface_half()) {
        out += ",\n  \"control_port_interface\": ";
        append_control_port_interface(out, *half);
    }
    out += "\n}\n";
    return out;
}

}  // namespace mmdm
