// 应用自身的位置：可执行文件所在目录、目录/文件的存在性探测、DLL 搜索目录登记。
//
// 为什么单独一个文件：运行期要**相对 exe** 找东西的地方不止一处 ——
//   * 嵌入的 CPython 运行时（<exe 旁>/python/，票 01）；
//   * 便携数据目录（<exe 旁> 可写就落这里，否则落 %LOCALAPPDATA%，票 05）。
// 两边都要「问进程自己的 exe 在哪」，而不是「问 cwd」或「问 argv[0] 拼出来的东西」：
// cwd 由调用者决定（双击 exe 时是 exe 目录，从别处调用时不是），argv[0] 不保证是绝对路径。
#pragma once

#include <string>

namespace mmdm {

// 进程可执行文件的**绝对**目录（UTF-8，无结尾分隔符）。拿不到时返回空串。
// Windows 走 GetModuleFileNameW 且拿到的是**完整**路径（截断则失败，不返回半截路径）。
std::string executable_dir();

// 目录存在（是目录，不是「同名文件恰好存在」）。
bool directory_exists(const std::string& path);
// 文件存在（是文件）。
bool file_exists(const std::string& path);

// 把 dir 加进**本进程**的 DLL 搜索路径（Windows 的 AddDllDirectory），返回是否加了。
// 用途：python3XX.dll / Qt 的插件住在 <exe 旁>/python/ 与 <exe 旁>/platforms/ 这类子目录里，
// 而加载器默认只看 exe 目录与系统目录 —— 第一次用到它们之前必须先把目录告诉加载器。
// 非 Windows 上是空操作（返回 false）：本仓库的打包只在 Windows 上。
bool add_process_dll_directory(const std::string& dir);

}  // namespace mmdm
