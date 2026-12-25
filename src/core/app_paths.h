#pragma once

#include <string>

namespace mmdm {

#ifdef _WIN32
std::wstring utf8_to_wide(const std::string &text);
std::string wide_to_utf8(const std::wstring &wide);
#endif

std::string executable_path();
std::string executable_dir();

bool directory_exists(const std::string &path);
bool file_exists(const std::string &path);

bool add_process_dll_directory(const std::string &dir);

}
