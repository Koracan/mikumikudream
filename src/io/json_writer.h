// 绝不把坏字节直接吐进 JSON（畸变输入不能让我们产出无法解析的报告）。
#pragma once

#include <string>

namespace mmdm {
namespace json {

std::string quote(const std::string& value);

// 浮点：JSON 里不允许 nan/inf；非有限值一律写 0 并在文本模式里另行警告（这里只保证合法）。
std::string number(double value);
std::string number(float value);
std::string integer(long long value);

}  // namespace json
}  // namespace mmdm
