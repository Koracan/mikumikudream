#include "gui_next/api_json.h"

#include "io/json_writer.h"
#include "operators_next/operator.h"
#include "operators_next/registry.h"

#include <string>
#include <vector>

#ifndef MMDM_VERSION
#define MMDM_VERSION "0.0.0-unknown"
#endif

namespace mmdm {
namespace gui {
namespace {

//   This document's shape, named by the string a reader keys on. It is not the product's schema: this front end
//   answers the operator table and the exit codes out of the layers it stands on, and the two sections that belong to
//   the port and to the Python host are not here because neither has a home in the new tree yet. The number says which
//   sections to expect, so a reader of the product's document cannot mistake this one for it.
const char kApiJsonSchema[] = "mmdm.api.next/1";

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

std::string the_params(const operators::Operator &op) {
    if (op.params.empty())
        return "[]";
    std::string out = "[\n";
    for (std::size_t i = 0; i < op.params.size(); ++i) {
        out += "        " + a_param(op.params[i]);
        out += (i + 1 == op.params.size()) ? "\n" : ",\n";
    }
    return out + "      ]";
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
        out += "      \"params\": " + the_params(*op);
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
    {"judged_yes", kJudgedYes, "Ran (judged yes)", "it ran and the judgement was yes"},
    {"judged_no", kJudgedNo, "Ran (judged no)",
     "it ran, and the judgement was no (a script that crashed on its own is this one too)"},
    {"refused", kRefused, "Ran (refused) | UnknownOperator | InvalidParams | FlagScopeRefused | ContextRefused",
     "it was refused: nothing was done"},
    {"no_entry", kNoSuchName, "the names this front end has", "this front end has no such name"},
};

void append_the_exit_codes(std::string &out) {
    out += "[\n";
    for (std::size_t i = 0; i < sizeof(kExitCodes) / sizeof(kExitCodes[0]); ++i) {
        const ExitCodeRow &row = kExitCodes[i];
        out += "    {\"name\": " + quoted(row.name);
        out += ", \"code\": " + json::integer(row.code);
        out += ", \"outcomes\": " + quoted(row.outcomes);
        out += ", \"meaning\": " + quoted(row.meaning) + "}";
        out += (i + 1 == sizeof(kExitCodes) / sizeof(kExitCodes[0])) ? "\n" : ",\n";
    }
    out += "  ]";
}

}

const char *the_api_json_schema() { return kApiJsonSchema; }

std::string the_api_json_text() {
    std::string out;
    out += "{\n";
    out += "  \"schema\": " + quoted(kApiJsonSchema) + ",\n";
    out += "  \"version\": " + quoted(MMDM_VERSION) + ",\n";
    out += "  \"exit_codes\": ";
    append_the_exit_codes(out);
    out += ",\n";
    out += "  \"operators\": ";
    append_the_operators(out);
    out += "\n}\n";
    return out;
}

}
}
