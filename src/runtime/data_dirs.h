#pragma once

#include <string>
#include <vector>

namespace mmdm {

extern const char *const kDataDirEnv;
extern const char *const kDataModeEnv;
extern const char *const kPortableDataMode;
extern const char *const kUserDataMode;
extern const char *const kExplicitDataMode;

extern const char *const kDataSubdirs[3];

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

bool ensure_data_dirs(const DataDirs &dirs, std::string *error);

std::vector<std::string> render_data_dirs(const DataDirs &dirs);

bool executable_dir_is_writable(std::string *why);

}
