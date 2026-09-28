// 文本编码转换：PMX 的字符串是 UTF-16LE 或 UTF-8；VMD 的骨骼名/形态名/IK 名是 CP932。
//
// windows.h 只能待在 .cpp 里，所以这里只有声明；写出仍然是纯字节。
#pragma once

#include <cstddef>
#include <string>

namespace mmdm {
namespace io {

class ByteSink;

// UTF-8 → UTF-16LE，不含 BOM。PMX setting.encoding == 0 时用。
std::string utf8_to_utf16le(const std::string& utf8);

// UTF-8 → UTF-16（宽字符）。Windows 上的文件路径要走它，否则非 ASCII 路径会按 ACP 解释。
std::wstring utf8_to_wide(const std::string& utf8);

// UTF-8 → 目标 ANSI 码页字节（默认 932 = CP932/Shift_JIS，MMD 的 VMD 文本字段就是它）。
// 码页里没有的字符写成 '?'（Windows 默认行为），结果仍然确定。
std::string utf8_to_ansi(const std::string& utf8, unsigned int code_page = 932);

// UTF-16LE → UTF-8（解析 PMX 字符串用）。
std::string utf16le_to_utf8(const std::string& raw);

// 目标 ANSI 码页字节（默认 932）→ UTF-8（解析 VMD 的骨名用）。
std::string ansi_to_utf8(const std::string& raw, unsigned int code_page = 932);

// CP932 的**字符边界**截断：返回 limit 字节以内最长的完整字符前缀的字节数。
// CP932 的双字节字符前导字节是 0x81..0x9F / 0xE0..0xFC，其余是单字节字符（含半角片假名）。
// 绝不返回会把一个双字节字符切成两半的长度 —— 半个汉字是非法 CP932，读侧会警告。
std::size_t cp932_prefix_bytes(const std::string& cp932, std::size_t limit);

// 定长文本字段（VMD 的 15 字节骨名/形态名、20 字节 IK 名）：
// 先转 CP932 字节，再按**字符边界**截断到 limit 以内（丢掉那个放不下的完整字符），
// 最后用 0 补齐到 field_size。绝不写未初始化字节，也绝不写非法 CP932。
void put_fixed_text(ByteSink& out, const std::string& utf8, std::size_t limit, std::size_t field_size);

}  // namespace io
}  // namespace mmdm
