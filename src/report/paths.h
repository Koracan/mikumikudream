#pragma once

#include <string>
#include <vector>

namespace mmdm {

struct SplitPath {
    std::string root;
    std::vector<std::string> parts;
};

SplitPath split_path(const std::string &path);

std::string join_path(const SplitPath &split);

std::string path_normalize(const std::string &path);

bool path_is_absolute(const std::string &path);

std::string path_absolute(const std::string &base_dir, const std::string &path);

std::string path_relative(const std::string &from_dir, const std::string &to_path);

std::string path_parent(const std::string &path);

std::string path_file_name(const std::string &path);

std::string path_join_text(const std::string &a, const std::string &b);

}
