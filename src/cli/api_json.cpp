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

//   /10 → /11：每个算子多一格 a_reading（这一次调用是"读"还是"做"）。少报一格就是另一种承诺：
//   读 /10 的人会把"没写"读成"这条不是读数"，于是一条读数被要求落账、或者一条动作一行都不落却看不出。
//   /11 → /12：界面的这一批同时加了名字与格 —— 6 条可见算子名（row_model / select_row / select_key /
//   delete_key / step_frame / build_ik_graph）、edit_pose 多一格 phase、render_display 多一格取值 bones。
//   名字与格都是这一版对外报出来的东西，读 /11 的人手里这三样一格都没有。
//   /12 → /13：编辑手感这一批改了一格键名（gesture_bone → gesture_bones，候选从一根骨变成一组）、改了一格
//   取值与它的缺省（time_display 的 filter：selected / with_keys / all，缺省从 with_keys 变成 selected），
//   另加了几格读数与两条 Internal 名字。读 /12 的人会把"候选握着谁"读成整数、把 filter 的缺省读成"有键的"。
//   /13 → /14：反馈这一批说"选中的是一组"这件事在三处视图里都读得到（结构视图与时间视图各多五格、上传账多
//   两格），状态行多一格 candidate_poses（也就多一格会话读数），而拾取那条算子不再收 --radius（判的是画出来
//   的那个标记的图形）。读 /13 的人少五格、也还以为拾取收一个半径参数。
//   /14 → /15：骨骼叠加层改成一根骨一个标记（MMD 那套：圆 / 方 + 圈内实心 + 朝子骨的方向线），读数
//   多报标记的半径、描边、内部实心、三族颜色、实心块数、方向线条数与弦高比例；拾取那一条不再投影世界
//   轮廓，改判投影后的圆心加像素半径，它的 dump 升到 /3 且不再报 selected_bone 那一格。读 /14 的人少
//   这几格、也还会按旧的两圈形状去读。
//   /15 → /16：骨骼叠加层离开 cpu 渲染器、改由 GPU 单独一套画法（一根骨一个标记的三层、朝子骨的两条成锥的
//   骨线、屏幕空间恒定大小、四族颜色）。于是上传账少了它那七格（重建几次、多少顶点、按哪个上限量、画了几根、
//   滤掉几根、标成选中几根、主选中是哪一根），那几格改成装配那一行散文；render_display 与 render_frame 的
//   bones 说明换成新的形状；--device cpu 的 --bones on 从此是一次具名拒绝。读 /15 的人少七格、也还会以为
//   那七格随每条渲染帧都有。
//   /16 → /17: the pool can hold several models. This batch adds four operators around the pool
//   (delete_model / move_model / set_key_curve and an append that also opened a session) and the cells
//   that name a model (model_identity / model_index / model_order, the two current-model cells absent
//   when the scene holds none); the project file is written as version 3. A reader of /16 has none of
//   those operators and cannot tell which model is the one being edited.
//   /17 -> /18: the session holds no model. open_model is gone - a session is opened by its own entry and
//   a model is appended by a call of its own, which no longer creates the session - two doors for the
//   scene's camera track join (open_camera / export_camera), every operator that acts on one model names
//   it by identity (#3, left out = the current model), and evidence's answer carries the six cells of the
//   product it names. A reader of /17 calls an operator that is no longer there, and cannot name the model
//   a call is about.
//   /18 -> /19: one door for a model. The append that also opened a session is gone, so a project with no
//   model gains its first one through add_model and that model is the current one; the window's File row
//   composes 'open a session when there is none' plus that append in one built-in script. A reader of /18
//   calls an operator that is no longer there.
const char kApiJsonSchema[] = "mmdm.api/19";

std::string quoted(const std::string &value) { return json::quote(value); }

std::string boolean(bool value) { return value ? "true" : "false"; }

std::string integer(int value) { return json::integer(value); }

std::vector<std::string> context_requirement_names(unsigned requirements) {
    std::vector<std::string> names;
    if ((requirements & kNeedsWindow) != 0)
        names.push_back("window");
    if ((requirements & kNeedsSession) != 0)
        names.push_back("session");
    if ((requirements & kNeedsIkConstraintGraph) != 0)
        names.push_back("ik_constraint_graph");
    return names;
}

std::vector<std::string> way_names(Ways ways) {
    std::vector<std::string> names;
    if ((ways & kWayExecute) != 0)
        names.push_back("execute");
    if ((ways & (kWayInvoke | kAsAPinOnTheSessionWay)) != 0)
        names.push_back("invoke");
    return names;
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

std::string param_object(const std::string &name, bool required, const std::vector<std::string> &ways,
                         const std::string &help, const std::vector<std::string> &values, ParamType type) {
    std::string out = "{\"name\": " + quoted(name);
    out += ", \"required\": " + boolean(required);
    out += ", \"ways\": " + string_array(ways);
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
        rows.push_back(param_object(param.name, param.required, way_names(param.ways), param.help,
                                    split_csv(param.values.c_str()), param.type));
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
        out += "      \"ways\": " + string_array(way_names(op->declaration.ways)) + ",\n";
        out += "      \"requires_context\": " + boolean(op->context_requirements != 0) + ",\n";
        out += "      \"context_requirements\": " + string_array(context_requirement_names(op->context_requirements)) +
               ",\n";
        out += "      \"writes_edit_data\": " + boolean(op->declaration.writes_edit_data) + ",\n";
        out += "      \"answer_carries_data\": " + boolean(op->declaration.answer_carries_data) + ",\n";
        out += "      \"a_reading\": " + boolean(op->declaration.a_reading) + ",\n";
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

std::string op_object(const ControlPortOpDecl &op) {
    std::string out = "{\"op\": " + quoted(op.op);
    out += ", \"summary\": " + quoted(op.summary);
    out += ", \"takes\": " + string_array(split_csv(op.takes));
    out += ", \"control\": " + boolean(op.control);
    out += ", \"why\": " + quoted(op.why) + "}";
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

std::string block_object(const ControlPortBlockDecl &block) {
    return "{\"name\": " + quoted(block.block) + ", \"fields\": " + quoted(block.fields_key) + "}";
}

void append_control_port(std::string &out) {
    out += "{\n";
    out += "    \"protocol\": " + quoted(control_port_protocol()) + ",\n";
    out += "    \"ops\": ";
    std::vector<std::string> ops;
    for (const ControlPortOpDecl &op : control_port_shared_ops())
        ops.push_back(op_object(op));
    append_rows(out, ops, 6);
    out += ",\n";
    out += "    \"blocks\": ";
    std::vector<std::string> blocks;
    for (const ControlPortBlockDecl &block : control_port_blocks()) {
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
    for (const ControlPortBlockDecl &block : control_port_blocks()) {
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

std::string interface_op_object(const ControlPortInterfaceOpDecl &op) {
    std::string out = "{\"op\": " + quoted(op.op);
    out += ", \"summary\": " + quoted(op.summary);
    out += ", \"takes\": " + string_array(split_csv(op.takes));
    const char *block = op.block != nullptr && op.block->declared != nullptr ? op.block->declared->block : "";
    out += ", \"block\": " + quoted(block) + "}";
    return out;
}

void append_control_port_interface(std::string &out, const ControlPortInterfaceHalf &half) {
    out += "{\n";
    out += "    \"ops\": ";
    std::vector<std::string> ops;
    if (half.ops != nullptr) {
        for (const ControlPortInterfaceOpDecl &op : *half.ops)
            ops.push_back(interface_op_object(op));
    }
    append_rows(out, ops, 6);
    out += "\n  }";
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
    if (ui_python_module_present()) {
        out += ",\n  \"python_module_gui\": ";
        append_python_module(out, ui_python_module_name(), ui_python_module_entries(), ui_python_module_refusals());
    }
    out += ",\n";
    out += "  \"operators\": ";
    append_operators(out);
    out += ",\n";
    out += "  \"control_port\": ";
    append_control_port(out);
    if (const ControlPortInterfaceHalf *half = control_port_interface_half()) {
        out += ",\n  \"control_port_interface\": ";
        append_control_port_interface(out, *half);
    }
    out += "\n}\n";
    return out;
}

}
