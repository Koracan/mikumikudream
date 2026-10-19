#pragma once

#include <string>

namespace mmdm {
namespace json {

std::string quote(const std::string& value);

// JSON 不允许 nan/inf：非有限值写 0 并在文本模式里警告。

std::string number(double value);
std::string number(float value);
std::string integer(long long value);

}
}
