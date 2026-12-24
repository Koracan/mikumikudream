module;

#include <cstddef>
#include <string>

export module mmdm.text_encoding;

import mmdm.byte_sink;

export namespace mmdm {
namespace io {

std::string utf8_to_utf16le(const std::string &utf8);

std::string utf8_to_ansi(const std::string &utf8, unsigned int code_page = 932);

std::string utf16le_to_utf8(const std::string &raw);

std::string ansi_to_utf8(const std::string &raw, unsigned int code_page = 932);

// 绝不返回把双字节字符切成两半的长度：半个汉字是非法 CP932，读侧会警告。

std::size_t cp932_prefix_bytes(const std::string &cp932, std::size_t limit);

void put_fixed_text(ByteSink &out, const std::string &utf8, std::size_t limit, std::size_t field_size);

}
}
