#pragma once

#include <string>
#include <vector>

namespace mmdm {

extern const char *const kDataDirEnv;
extern const char *const kDataModeEnv;
extern const char *const kPortableDataMode;
extern const char *const kUserDataMode;
extern const char *const kExplicitDataMode;

extern const char *const kDataSubdirs[4];

struct DataSubdir {
    std::string name;
    std::string path;
};

struct DataDirs {
    std::string root;
    std::string mode;
    std::string reason;
    bool forced = false;
    std::string notice;
    std::string error;
    std::vector<DataSubdir> subdirs;
};

DataDirs resolve_data_dirs();
DataDirs resolve_data_dirs_beside(const std::string &exe_dir);

//   用户自己装进来的那些发行版只有一个落点：数据根下的那一格。它是解释器唯一多出来的 import 根。
std::string packages_dir(const DataDirs &dirs);

bool ensure_data_dirs(const DataDirs &dirs, std::string *error);

std::vector<std::string> render_data_dirs(const DataDirs &dirs);

bool executable_dir_is_writable(std::string *why);

}
