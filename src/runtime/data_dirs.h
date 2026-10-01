//   * 先探测 exe 所在目录**能不能写**（真的建一个临时文件再删掉，不是看属性位）；
//     逃生口），而不是靠"碰巧那台机器不可写"；
//   * 不可写时**不许崩**：拿不到可写根是"降级"，不是异常 —— 但降级必须被看见。
#pragma once

#include <string>
#include <vector>

namespace mmdm {

extern const char* const kDataDirEnv;
extern const char* const kDataModeEnv;
extern const char* const kPortableDataMode;
extern const char* const kUserDataMode;
extern const char* const kExplicitDataMode;

extern const char* const kDataSubdirs[3];   // config / projects / cache

struct DataSubdir {
    std::string name;   // "config" / "projects" / "cache"
    std::string path;   // 绝对路径（根拿不到时是空串）
};

struct DataDirs {
    std::string root;      // 数据根（绝对路径）；空 = 一个都没拿到
    std::string mode;      // kPortableDataMode / kUserDataMode / kExplicitDataMode
    std::string reason;    // 为什么是这个 mode（人话，含探测结果）
    bool forced = false;   // 是不是被 $MMDM_DATA_MODE / $MMDM_DATA_DIR 指定的
    std::string notice;    // 非空 = 要打给用户看的那一条（回退 / 强制走用户目录时）
    std::string error;     // 非空 = 拿不到可写的数据根（调用方据此判红；**不是**异常）
    std::vector<DataSubdir> subdirs;   // config / projects / cache
};

DataDirs resolve_data_dirs();

bool ensure_data_dirs(const DataDirs& dirs, std::string* error);

std::vector<std::string> render_data_dirs(const DataDirs& dirs);

bool executable_dir_is_writable(std::string* why);

}  // namespace mmdm
