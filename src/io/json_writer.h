// 极小的 JSON 写出工具（票 03）。不引第三方依赖（ADR-0002 只加了 protobuf-c 这一条，且我们连它都关了）。
//
// 为什么自己写：inspect --format json 的输出要被票 08 的报告消费，必须**永远是合法 JSON**。
// 输入来自资产文件（骨名可能是任意字节），所以转义函数会校验 UTF-8：非法字节替换成 U+FFFD，
// 绝不把坏字节直接吐进 JSON（畸变输入不能让我们产出无法解析的报告）。
#pragma once

#include <string>

namespace mmdm {
namespace json {

// 字符串字面量（含引号）。非法 UTF-8 序列替换成 U+FFFD。
std::string quote(const std::string& value);

// 浮点：JSON 里不允许 nan/inf；非有限值一律写 0 并在文本模式里另行警告（这里只保证合法）。
std::string number(double value);
std::string number(float value);
std::string integer(long long value);

}  // namespace json
}  // namespace mmdm
