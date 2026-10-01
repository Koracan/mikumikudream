//     weakly_canonical 在「文件还不存在」时的行为差异；
//   * 结果必须**确定**（同一输入两条路径 -> 同一字符串），也只处理正斜杠形式（plan §6.1 硬要求 6）；
//   * 相对化时若 root（盘符/UNC）不同，**退回绝对路径**：跨盘没有相对形式，硬凑会得到假路径。
#pragma once

#include <string>
#include <vector>

namespace mmdm {

struct SplitPath {
    std::string root;               // 见上；空串 = 相对路径
    std::vector<std::string> parts; // 已折叠 '.' 与 '..' 的普通分量
};

SplitPath split_path(const std::string& path);

std::string join_path(const SplitPath& split);

std::string path_normalize(const std::string& path);

bool path_is_absolute(const std::string& path);

std::string path_absolute(const std::string& base_dir, const std::string& path);

std::string path_relative(const std::string& from_dir, const std::string& to_path);

std::string path_parent(const std::string& path);

std::string path_file_name(const std::string& path);

std::string path_join_text(const std::string& a, const std::string& b);

}  // namespace mmdm
