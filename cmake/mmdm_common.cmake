include_guard(GLOBAL)

# 每个 target 都显式声明 /MD，不依赖 cl 默认的 /MT；混链报 LNK2038。
function(mmdm_set_runtime_library target)
  if(MSVC)
    set_property(TARGET ${target} PROPERTY MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")
  endif()
endfunction()

# MSVC 链接器把构建时刻写进 PE 头；/Brepro 让同一批目标文件重链仍逐字节相同。
# 静态库与 UTILITY 没有链接步，不加。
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

# 自己 target 的公共设置：运行时库、可复现链接、UTF-8 源码。
# cl 默认按 GBK 解释源码里的中文常量，所以加 /utf-8。
function(mmdm_apply_common_settings target)
  mmdm_set_runtime_library(${target})
  mmdm_apply_deterministic_link(${target})
  if(MSVC)
    target_compile_options(${target} PRIVATE /utf-8)
  endif()
  # 进程的活动代码页由清单定成 UTF-8：命令行、argv 与内嵌解释器的 sys.argv 都按它解码，机器上原本是哪一页都不改变
  # 到达的字节。Linux 没有清单这一件，故只在 WIN32 下映进链接输入。
  if(WIN32 AND MSVC)
    get_target_property(_mmdm_kind ${target} TYPE)
    if(_mmdm_kind STREQUAL "EXECUTABLE")
      set(_mmdm_utf8_manifest "${CMAKE_SOURCE_DIR}/cmake/windows-utf8.manifest")
      target_link_options(${target} PRIVATE
        "/MANIFEST:EMBED"
        "/MANIFESTINPUT:${_mmdm_utf8_manifest}")
      set_property(TARGET ${target} APPEND PROPERTY LINK_DEPENDS "${_mmdm_utf8_manifest}")
    endif()
  endif()
  # clang 与 gcc 默认把 a*b+c 合成 FMA，与 cl 的 /fp:precise 算出不同字节；-Xclang 是 clang-cl 接受的形式。
  if(CMAKE_CXX_COMPILER_ID MATCHES "Clang")
    target_compile_options(${target} PRIVATE -Xclang -ffp-contract=off)
  elseif(CMAKE_CXX_COMPILER_ID STREQUAL "GNU")
    target_compile_options(${target} PRIVATE -ffp-contract=off)
  endif()
  # 一个闭集加一个取值，没答的 switch 必须编不过，而不能只是一句警告：闭集靠编译器守着，不靠记得改。
  if(CMAKE_CXX_COMPILER_ID MATCHES "Clang" OR CMAKE_CXX_COMPILER_ID STREQUAL "GNU")
    target_compile_options(${target} PRIVATE -Werror=switch)
  elseif(MSVC)
    target_compile_options(${target} PRIVATE /we4062)
  endif()
endfunction()

# /MD（MultiThreadedDLL）是 Qt 与 CPython 官方二进制用的 CRT；其它值在链接期报 LNK2038，configure 阶段就拦。
function(mmdm_assert_md_runtime_library)
  if(NOT MSVC)
    return()
  endif()
  if(NOT CMAKE_MSVC_RUNTIME_LIBRARY STREQUAL "MultiThreadedDLL")
    set(_mmdm_bad_runtime "${CMAKE_MSVC_RUNTIME_LIBRARY}")
    message(FATAL_ERROR "运行时库必须是 MultiThreadedDLL（/MD），现在是 '${_mmdm_bad_runtime}'：Qt 6 与嵌入的 CPython 都是 /MD，改成 /MT 或 /MDd 会在链接期报 LNK2038（或运行期混 CRT）。")
  endif()
endfunction()

include(mmdm_python)
mmdm_assert_python_pin()

# 便携包里的入口只能靠 $ORIGIN 找到自己那几个库（包内布局：lib/ 与 python/lib/）。
# 构建树里 CMake 默认把每个被链接的库目录写进 RPATH —— 那是**构建机的绝对路径**，而发布包一个
# 都不许有（判据 check_no_machine_paths 读的就是那串字节）。所以便携构建换成包里那一份 RPATH，
# 构建树里跑它要给 LD_LIBRARY_PATH（mise run pack 自己会做，见 tools/portable/pack_portable.run_library_dirs）。
if(MMDM_PORTABLE_BUILD AND NOT WIN32)
  set(CMAKE_BUILD_WITH_INSTALL_RPATH ON)
  set(CMAKE_INSTALL_RPATH "$ORIGIN:$ORIGIN/lib:$ORIGIN/python/lib")
  message(STATUS "[INFO] portable build: the RPATH is the package layout ($ORIGIN:$ORIGIN/lib:$ORIGIN/python/lib)")
endif()
