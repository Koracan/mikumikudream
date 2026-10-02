#pragma once

#include <sal.h>   // _Printf_format_string_：编译器仍然在**调用点**检查格式串与实参是否对得上

#include <cstdarg>
#include <cstdio>
#include <string>
#include <vector>

namespace mmdm {

// 审计正文（警告 / 结论文本 / 日志行）的长短由内容决定，不由一个栈上的常量决定：
// 先问一次要写多少字节，不够就长到那么长。截断是**静默**的坏 —— 一条 700 字符的因果说明被砍掉
// 尾巴之后，读的人不会知道自己少了半句。vsnprintf 的返回值就是那个长度（不需要再猜一个上限）。
inline std::string format_text(_Printf_format_string_ const char* format, ...) {
    std::vector<char> buffer(256);
    for (;;) {
        va_list args;
        va_start(args, format);
        const int written = std::vsnprintf(buffer.data(), buffer.size(), format, args);
        va_end(args);
        if (written < 0) return std::string();   // 编码错误：没有任何东西可报，也不假装有一个
        if (static_cast<std::size_t>(written) < buffer.size()) {
            return std::string(buffer.data(), static_cast<std::size_t>(written));
        }
        buffer.resize(static_cast<std::size_t>(written) + 1);
    }
}

}  // namespace mmdm
