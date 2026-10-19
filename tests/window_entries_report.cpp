// 机读行：一行一件事实（这个前台自己的入口表），判据只读这些行，不读 src/ 下的文本
#include "gui/entries.h"

#include <cstdio>
#include <string>
#include <vector>

namespace {

std::string cell(const char* key, const std::string& value) { return std::string(key) + "=" + value; }

//  没有这一条时 const char* 会走 bool 那条重载（指针转 bool 是标准转换，比 std::string 更近）
std::string cell(const char* key, const char* value) { return cell(key, std::string(value)); }

std::string cell(const char* key, std::size_t value) { return cell(key, std::to_string(value)); }

std::string cell(const char* key, bool value) { return cell(key, std::string(value ? "1" : "0")); }

//  格数打在行尾、数的是它前面的格：读者拿它判这一行是不是它认得的那一行，而不是照位置硬读
void add_row(std::vector<std::string>& lines, const char* tag, const std::vector<std::string>& cells) {
    std::string line = tag;
    for (const std::string& one : cells) line += " " + one;
    line += " " + cell("cells", cells.size());
    lines.push_back(line);
}

}

int main() {
    std::vector<std::string> lines;
    for (const mmdm::gui::Entry& entry : mmdm::gui::entries()) {
        add_row(lines, "ENTRY",
                {cell("name", entry.name),
                 cell("visibility", entry.visibility == mmdm::gui::EntryVisibility::Internal ? "internal" : "visible"),
                 cell("params", entry.params.size())});
        for (const mmdm::gui::EntryParam& param : entry.params) {
            add_row(lines, "ENTRY_PARAM",
                    {cell("name", param.name), cell("entry", entry.name), cell("required", param.required),
                     cell("takes_value", param.takes_value), cell("repeatable", param.repeatable)});
        }
    }
    //  头一行先报这一次一共打了几行：读者拿它对账，短了一截的读数不会冒充完整的一份
    std::printf("INSTRUMENT version=1 lines=%zu cells=2\n", lines.size());
    for (const std::string& line : lines) std::printf("%s\n", line.c_str());
    return 0;
}
