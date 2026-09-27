// 独立的字节级校验器（票 02）。
//
// 它**不经过写侧代码**：从字节流按 PMX/VMD 规范自己解析出文件级结构体，再与生成时的 spec
// 逐字段比对。之所以存在：票 03 之前没有生产读取路径，这是「能被读回」的替代证据
// （票 03 落地后会用生产读路径再验一次）。
//
// 三种用法：
//   - parse_*：只按字节解析（畸变文件必须在这里报出原因，不许崩、不许静默）；
//   - compare_*：与生成时的 spec 逐字段比对；
//   - validate_*：索引范围等语义检查（例如刚体指向不存在的骨骼）。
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

// 逐字段比对；返回 false 表示有差异，差异内容进 problems。
bool compare_pmx(const io::PmxFile& got, const io::PmxFile& spec, std::vector<std::string>& problems);
bool compare_vmd(const io::VmdFile& got, const io::VmdFile& spec, std::vector<std::string>& problems);

// 语义检查（索引范围、必需名字非空…）。返回 false 表示有问题。
bool validate_pmx(const io::PmxFile& model, std::vector<std::string>& problems);
bool validate_vmd(const io::VmdFile& motion, std::vector<std::string>& problems);

}  // namespace fixtures
}  // namespace mmdm
