#pragma once

#include <string>

namespace mmdm {

std::string executable_path();
std::string executable_dir();

bool directory_exists(const std::string &path);
bool file_exists(const std::string &path);

bool add_process_dll_directory(const std::string &dir);

}
