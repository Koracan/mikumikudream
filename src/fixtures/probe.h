// 它**不经过写侧代码**：从字节流按 PMX/VMD 规范自己解析出文件级结构体，再与生成时的 spec
#pragma once

#include "io/pmx_file.h"
#include "io/vmd_file.h"

#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace fixtures {

bool read_file_bytes(const std::string& path, std::vector<std::uint8_t>& out, std::string* err);

// 解析失败返回 false 并在 err 里写明「第几字节、什么字段、为什么」。
bool parse_pmx(const std::vector<std::uint8_t>& bytes, io::PmxFile& out, std::string* err);
bool parse_vmd(const std::vector<std::uint8_t>& bytes, io::VmdFile& out, std::string* err);

bool compare_pmx(const io::PmxFile& got, const io::PmxFile& spec, std::vector<std::string>& problems);
bool compare_vmd(const io::VmdFile& got, const io::VmdFile& spec, std::vector<std::string>& problems);

bool validate_pmx(const io::PmxFile& model, std::vector<std::string>& problems);
bool validate_vmd(const io::VmdFile& motion, std::vector<std::string>& problems);

}  // namespace fixtures
}  // namespace mmdm
