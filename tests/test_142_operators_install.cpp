// 机读行：一行一件事实，每行带名字与格数；判据只读这些行，不读 src/ 下的文本
#include "operators/registry.h"
#include "registration/registration.h"

#include <cstdio>
#include <string>
#include <vector>

namespace {

const char* ways_of(bool the_headless_way, bool the_interactive_way) {
    if (the_headless_way && the_interactive_way) return "execute,invoke";
    if (the_headless_way) return "execute";
    if (the_interactive_way) return "invoke";
    return "none";
}

std::string cell(const char* key, const std::string& value) { return std::string(key) + "=" + value; }

//  没有这一条时 const char* 会走 bool 那条重载（指针转 bool 是标准转换，比 std::string 更近）：名字会打成 name=1
std::string cell(const char* key, const char* value) { return cell(key, std::string(value)); }

std::string cell(const char* key, std::size_t value) { return cell(key, std::to_string(value)); }

std::string cell(const char* key, unsigned value) { return cell(key, std::to_string(value)); }

std::string cell(const char* key, bool value) { return cell(key, std::string(value ? "1" : "0")); }

//  格数打在行尾、数的是它前面的格：读者拿它判这一行是不是它认得的那一行，而不是照位置硬读
void add_row(std::vector<std::string>& lines, const char* tag, const std::vector<std::string>& cells) {
    std::string line = tag;
    for (const std::string& one : cells) line += " " + one;
    line += " " + cell("cells", cells.size());
    lines.push_back(line);
}

std::vector<std::string> operator_rows(const mmdm::Registry& registry) {
    std::vector<std::string> lines;
    for (const std::string& name : registry.names()) {
        const mmdm::Operator* op = registry.find(name);
        if (op == nullptr) continue;
        std::vector<std::string> cells = {
            cell("name", name),
            cell("ways", ways_of(op->execute != nullptr, op->invoke != nullptr)),
            cell("context", static_cast<unsigned>(op->context_requirements)),
            cell("visibility", op->declaration.visibility == mmdm::OperatorVisibility::Internal ? "internal"
                                                                                               : "visible"),
            cell("writes_edit_data", op->declaration.writes_edit_data),
            cell("answer_carries_data", op->declaration.answer_carries_data),
            cell("params", op->params.size()),
        };
        add_row(lines, "OPERATOR", cells);
        for (const mmdm::OperatorParam& param : op->params) {
            add_row(lines, "PARAM", {cell("name", param.name), cell("operator", name),
                                     cell("required", param.required),
                                     cell("type", mmdm::param_type_name(param.type))});
        }
    }
    return lines;
}

std::vector<std::string> table_rows() {
    std::vector<std::string> lines;
    for (const mmdm::OperatorModule& module : mmdm::operator_modules()) {
        const std::vector<mmdm::Operator> declaration_list = module.operators();
        add_row(lines, "MODULE", {cell("name", module.module), cell("declarations", declaration_list.size())});
        for (const mmdm::Operator& declaration : declaration_list) {
            add_row(lines, "DECLARATION",
                    {cell("name", declaration.name), cell("module", module.module),
                     cell("ways", ways_of(declaration.execute != nullptr, declaration.invoke != nullptr))});
        }
    }
    return lines;
}

}

int main() {
    std::vector<std::string> lines;
    for (const std::string& problem : mmdm::install_the_operators()) {
        lines.push_back("PROBLEM " + mmdm::one_line(problem));
    }
    const std::vector<std::string> table = table_rows();
    lines.insert(lines.end(), table.begin(), table.end());
    const std::vector<std::string> installed = operator_rows(mmdm::Registry::instance());
    lines.insert(lines.end(), installed.begin(), installed.end());

    //  头一行先报这一次一共打了几行：读者拿它对账，短了一截的读数不会冒充完整的一份
    std::printf("INSTRUMENT version=1 lines=%zu cells=2\n", lines.size());
    for (const std::string& line : lines) std::printf("%s\n", line.c_str());
    return 0;
}
