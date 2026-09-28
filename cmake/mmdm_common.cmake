# 票 01 拥有的公共构建设置。
#
# 任何 target（包括 vendored Bullet）都必须显式声明运行时库，不依赖编译器默认值：
# cl 的默认值是 /MT，而 tools/build.bat 下的其它产物用 /MD，混链会报 LNK2038。
include_guard(GLOBAL)

# 显式设置 MSVC 运行时库（/MD）。Bullet 也走这条。
function(mmdm_set_runtime_library target)
  if(MSVC)
    set_property(TARGET ${target} PROPERTY MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")
  endif()
endfunction()

# 我们自己的 target 的公共设置：运行时库 + UTF-8 源码。
# 源码/日志用 UTF-8 无 BOM，不加 /utf-8 时 cl 会按 GBK 解释中文常量（plan §9.4）。
function(mmdm_apply_common_settings target)
  mmdm_set_runtime_library(${target})
  if(MSVC)
    target_compile_options(${target} PRIVATE /utf-8)
  endif()
endfunction()

# 各模块目录在 add_library(mmdm_<name> ...) 之后调用，登记给 CLI 链接（plan §2）。
function(mmdm_register_module name)
  set_property(GLOBAL APPEND PROPERTY MMDM_MODULE_LIBS mmdm_${name})
endfunction()

# 票 12：运行时库必须是 /MD（MultiThreadedDLL）。这条**不是**「设了就算」—— 顶层设完立刻调它，
# 于是「有人把它改成 MultiThreaded（/MT）或 MultiThreadedDebugDLL（/MDd）」会当场 configure 失败，
# 而不是留到链接期报一屏 LNK2038。
# 为什么这几种混不得：Qt 官方 win64_msvc2022_64 的二进制是 Release /MD；我们嵌入的 CPython 3.14
# 只有 release 导入库（python314.lib）；cl 自己的默认值是 /MT。Debug 配置同样成立 —— 这里的判据
# 是变量值（与配置无关），而 /MDd 用的是 ucrtbased，与 Qt/CPython 的 ucrt 不是同一套。
function(mmdm_assert_md_runtime_library)
  if(NOT MSVC)
    return()
  endif()
  if(NOT CMAKE_MSVC_RUNTIME_LIBRARY STREQUAL "MultiThreadedDLL")
    set(_mmdm_bad_runtime "${CMAKE_MSVC_RUNTIME_LIBRARY}")
    message(FATAL_ERROR "运行时库必须是 MultiThreadedDLL（/MD），现在是 '${_mmdm_bad_runtime}'：Qt 6 的官方二进制与嵌入的 CPython 都是 /MD，改成 /MT 或 /MDd 会在链接期报 LNK2038（或运行期混 CRT）。见 docs/build/qt-gui.md")
  endif()
endfunction()
# 票 02：嵌入的 CPython 的 pin 校验。**在 configure 阶段**跑（顶层 include 本文件时就执行）：
# 详由与「为什么接入在这里」见 cmake/mmdm_python.cmake。
include(mmdm_python)
mmdm_assert_python_pin()
