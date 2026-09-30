// 便携数据目录（票 05）。
//
// 问题：解压即用的包放在哪儿，数据就该跟着它走 —— 解到 U 盘，配置/工程/缓存都在 exe 旁边，
// 拔下来一切都在；但包也可能被放在**不可写**的地方（Program Files、只读介质）。那时不许崩，
// 数据改落用户目录（%LOCALAPPDATA%），而且要**说出来**落在哪。
//
// 规则（票 05）：
//   * 先探测 exe 所在目录**能不能写**（真的建一个临时文件再删掉，不是看属性位）；
//     可写 ⇒ 数据根 = exe 旁（config/ projects/ cache/ 都在它下面）；
//     不可写 ⇒ 数据根 = %LOCALAPPDATA%/MikuMikuDream，并给一条**可见**提示；
//   * 两条路都要有一条**会红的断言** —— 靠 $MMDM_DATA_MODE 强制某一条路（测试缝，也是用户的
//     逃生口），而不是靠"碰巧那台机器不可写"；
//   * 不可写时**不许崩**：拿不到可写根是"降级"，不是异常 —— 但降级必须被看见。
//
// 为什么与 CPython 的家目录（src/runtime/runtime_home.h）放在同一个模块：两者都是「运行期相对
// exe 决定自己要用哪些目录」，而且都必须**只此一份**（CLI 与 GUI 各写一份 = 本仓反复点名的坑）。
#pragma once

#include <string>
#include <vector>

namespace mmdm {

// 环境变量（名字只在这里定义一次）。
//: 数据根的**显式覆盖**（权威：指定了就不探测、也不回退）。
extern const char* const kDataDirEnv;
//: 强制走哪一条路：portable / user。空 = 按可写性自动判（默认行为）。
extern const char* const kDataModeEnv;
//: exe 旁那条路的模式名 / %LOCALAPPDATA% 那条路的模式名 / 显式覆盖那条路的名字。
extern const char* const kPortableDataMode;
extern const char* const kUserDataMode;
extern const char* const kExplicitDataMode;

//: 数据根下面的三个子目录（顺序 = 打印顺序）。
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

// 解析数据目录。纯函数（不抛、不打印、**不建目录**）。
DataDirs resolve_data_dirs();

// 真的把根与三个子目录建出来（幂等）。返回是否成功；失败时 *error 里是原因（不抛）。
bool ensure_data_dirs(const DataDirs& dirs, std::string* error);

// 渲染成**多行、稳定**的文本（CLI 的 --data-dir 与一切诊断共用这一处）。
std::vector<std::string> render_data_dirs(const DataDirs& dirs);

// exe 所在目录**能不能写**（真的建一个临时文件再删掉）。why 非空 = 不能写的原因。
bool executable_dir_is_writable(std::string* why);

}  // namespace mmdm
