// 路径的字符串运算（票 08 拥有 src/report/）。为什么不用 std::filesystem：
//
//   * compose 要做的事是「把 N 份上游 manifest 的条目，重写成相对**新 manifest 自己所在目录**的形式」。
//     这需要可控的规范化与相对化语义（'.' / '..' / 盘符 / UNC），而不是依赖具体实现的
//     weakly_canonical 在「文件还不存在」时的行为差异；
//   * 结果必须**确定**（同一输入两条路径 -> 同一字符串），也只处理正斜杠形式（plan §6.1 硬要求 6）；
//   * Windows 的盘符大小写、"D:" vs "d:" 这类差别由本文件的规则显式处理，而不是交给库里某个版本。
//
// 规则（写在这里，别处不要各写一套）：
//   * 一律正斜杠；反斜杠先统一成 '/'。
//   * root 前缀：'' 相对；'/' 根；'X:/' 或 'X:' 盘符；'//server/share' UNC。
//   * 规范化折叠 '.' 与 '..'（'..' 在 root 处或遇到另一个 '..' 时保留）。
//   * 相对化时若 root（盘符/UNC）不同，**退回绝对路径**：跨盘没有相对形式，硬凑会得到假路径。
#pragma once

#include <string>
#include <vector>

namespace mmdm {

struct SplitPath {
    std::string root;               // 见上；空串 = 相对路径
    std::vector<std::string> parts; // 已折叠 '.' 与 '..' 的普通分量
};

// 把正/反斜杠混写的路径拆成 root + 分量，顺带折叠 '.'/'..'。
SplitPath split_path(const std::string& path);

// root + 分量重新拼成正斜杠路径。
std::string join_path(const SplitPath& split);

// 规范化：反斜杠 -> '/'，折叠 '.'/'..'，去掉重复的 '/'（root 除外）。
std::string path_normalize(const std::string& path);

bool path_is_absolute(const std::string& path);

// base 是目录，path 可能是相对或绝对 -> 绝对值（规范化）。
std::string path_absolute(const std::string& base_dir, const std::string& path);

// 从 from_dir 看 to_path 的相对形式（正斜杠）。跨 root 时返回 to_path 的绝对形式。
std::string path_relative(const std::string& from_dir, const std::string& to_path);

// 目录部分（'a/b/c.txt' -> 'a/b'；'c.txt' -> '.'；'/c.txt' -> '/'）。
std::string path_parent(const std::string& path);

// 最后一段（'a/b/c.txt' -> 'c.txt'）。
std::string path_file_name(const std::string& path);

// 用 '/' 连接（a 为空则返回 b；b 为绝对路径时返回 b）。
std::string path_join_text(const std::string& a, const std::string& b);

}  // namespace mmdm
