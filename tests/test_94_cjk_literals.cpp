// 机读行：一行一件事实，每行带名字与格数；判据只读这些行，不读 src/ 下的文本。
// 这里报的那张表**不是**产品的事实，是构建从 src/ 扫出来的事实（cmake/mmdm_cjk_literals.cmake）：
// 扫描器（tools/check_cjk_literals.py）只出表，判据在 tests/test_94_cjk_literals.py。
#include "cjk_literal_table.h"

#include <cstdio>
#include <string>
#include <vector>

namespace {

std::string cell(const char* key, const std::string& value) { return std::string(key) + "=" + value; }

//  没有这一条时 const char* 会走 bool 那条重载（指针转 bool 是标准转换，比 std::string 更近）：名字会打成 name=1
std::string cell(const char* key, const char* value) { return cell(key, std::string(value)); }

std::string cell(const char* key, std::size_t value) { return cell(key, std::to_string(value)); }

std::string cell(const char* key, unsigned value) { return cell(key, std::to_string(value)); }

//  一行是空格分隔的 key=value，而一条中文正文里就带空格：这两格按行形转义，读者按同一份表还原
std::string escaped(const char* text) {
    std::string out;
    for (const char* at = (text ? text : ""); *at != '\0'; ++at) {
        switch (*at) {
        case '\\': out += "\\\\"; break;
        case ' ': out += "\\s"; break;
        case '\t': out += "\\t"; break;
        case '\r': out += "\\r"; break;
        case '\n': out += "\\n"; break;
        default: out += *at; break;
        }
    }
    return out;
}

//  格数打在行尾、数的是它前面的格：读者拿它判这一行是不是它认得的那一行，而不是照位置硬读
void add_row(std::vector<std::string>& lines, const char* tag, const std::vector<std::string>& cells) {
    std::string line = tag;
    for (const std::string& one : cells) line += " " + one;
    line += " " + cell("cells", cells.size());
    lines.push_back(line);
}

std::vector<std::string> literal_table_rows() {
    std::vector<std::string> lines;
    add_row(lines, "CJK_SCAN",
            {cell("files", mmdm::kCjkScannedFileCount), cell("literals", mmdm::kCjkLiteralRowCount)});
    for (std::size_t index = 0; index < mmdm::kCjkLiteralRowCount; ++index) {
        const mmdm::CjkLiteralRow& row = mmdm::kCjkLiteralRows[index];
        add_row(lines, "CJK_LITERAL",
                {cell("path", escaped(row.path)), cell("line", row.line), cell("body", escaped(row.body))});
    }
    return lines;
}

}

int main() {
    const std::vector<std::string> lines = literal_table_rows();

    //  头一行先报这一次一共打了几行：读者拿它对账，短了一截的读数不会冒充完整的一份
    std::printf("INSTRUMENT version=1 lines=%zu cells=2\n", lines.size());
    for (const std::string& line : lines) std::printf("%s\n", line.c_str());
    return 0;
}
