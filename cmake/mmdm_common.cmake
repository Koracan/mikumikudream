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

# 票 16：链接可复现。**exe 的字节是链接期确定的** —— 同一份源码、同一批目标文件，
# 再链一次必须产出逐字节相同的 exe。
#
# 为什么这不是"顺手加个 flag"：包的判据是「重打一次逐位相同」，而打包前一定会先跑一遍构建。
# MSVC 链接器默认把构建时刻写进 PE 头，于是只要 ninja 真的决定重新链接一次（删过 exe、
# 换过配置、增量状态不同），同一份源码就打出**不同的 exe**、不同的包，而"两次打包相同"
# 因为两次之间 ninja 恰好是 no-op 仍然是绿的 —— 一条只在什么都没发生时才成立的判据。
# /Brepro 就是关掉那一份非确定性的官方开关。
#
# 覆盖范围（有意为之，不是"忘了"）：
#   * 我们自己的**有链接步的** target（mmdm / mmdm_gui / mmdm_io_selftest / 两个 *_test）：加。
#   * STATIC_LIBRARY：不加。它们没有链接步（产物由 lib.exe 归档），/Brepro 是链接器开关，对归档器
#     无意义。实测（Ninja 生成器 + MSVC）：把 target_link_options 挂到静态库上，CMake **静默丢掉**
#     它 —— 那条边的 LINK_FLAGS 仍然只有 /machine:x64，构建也不报错（只有一条 /Brepro 的命令行，
#     没有一句警告）。写了等于没写、而且没人会发现 ⇒ 显式不加，并把为什么写在这里。
#   * vendored（Bullet / Alembic / Imath / nanoem）：**不覆盖**。它们是上游的 CMakeLists，
#     本来就没调 mmdm_apply_common_settings（third_party/bullet-2.76/CMakeLists.txt 只调
#     mmdm_set_runtime_library），而且本仓库里它们全是静态库 ⇒ 一次 link.exe 都不产生。
#     换句话说：我们自己 exe 的链接就是本构建里 100% 的 link.exe 调用，没有漏网的第三方链接步。
function(mmdm_apply_deterministic_link target)
  if(NOT MSVC)
    return()
  endif()
  get_target_property(_mmdm_kind ${target} TYPE)
  if(NOT _mmdm_kind)
    message(FATAL_ERROR "mmdm_apply_deterministic_link(${target})：这个 target 不存在")
  endif()
  if(_mmdm_kind STREQUAL "STATIC_LIBRARY" OR _mmdm_kind STREQUAL "UTILITY")
    return()
  endif()
  target_link_options(${target} PRIVATE /Brepro)
endfunction()

# 我们自己的 target 的公共设置：运行时库 + UTF-8 源码 + 可复现链接。
# 源码/日志用 UTF-8 无 BOM，不加 /utf-8 时 cl 会按 GBK 解释中文常量（plan §9.4）。
function(mmdm_apply_common_settings target)
  mmdm_set_runtime_library(${target})
  mmdm_apply_deterministic_link(${target})
  if(MSVC)
    target_compile_options(${target} PRIVATE /utf-8)
  endif()
  #   票 04：FMA 收缩关掉。MSVC 的 /fp:precise 不会把 a*b+c 合成一条 FMA，clang 默认会 ——
  #   同一份源码因此算出不同的浮点字节，而本仓的契约是「同一份源码产出逐字节相同的资产」：
  #   assets/fixtures 里有 31 份被记账的字节就靠它，关掉之后逐字节回到 cl 打出来的那些。
  #   拼法必须是 -Xclang：clang-cl 不认裸的 -ffp-contract=off，而 -clang: 前缀会让 ccache 把
  #   整条命令行判成 unsupported_compiler_option、静默不缓存（实测）。
  if(CMAKE_CXX_COMPILER_ID MATCHES "Clang")
    target_compile_options(${target} PRIVATE -Xclang -ffp-contract=off)
  endif()
endfunction()

# 各模块目录在 add_library(mmdm_<name> ...) 之后调用，登记给 CLI 链接（plan §2）。
function(mmdm_register_module name)
  set_property(GLOBAL APPEND PROPERTY MMDM_MODULE_LIBS mmdm_${name})
endfunction()

# 票 12：运行时库必须是 /MD（MultiThreadedDLL）。这条**不是**「设了就算」—— 顶层设完立刻调它，
# 于是「有人把它改成 MultiThreaded（/MT）或 MultiThreadedDebugDLL（/MDd）」会当场 configure 失败，
# 而不是留到链接期报一屏 LNK2038。
# 为什么这几种混不得：Qt 官方 win64_msvc2022_64 的二进制是 Release /MD；我们嵌入的 CPython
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
