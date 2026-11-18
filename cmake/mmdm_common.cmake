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
  # clang 与 gcc 默认把 a*b+c 合成 FMA，与 cl 的 /fp:precise 算出不同字节；-Xclang 是 clang-cl 接受的形式。
  if(CMAKE_CXX_COMPILER_ID MATCHES "Clang")
    target_compile_options(${target} PRIVATE -Xclang -ffp-contract=off)
  elseif(CMAKE_CXX_COMPILER_ID STREQUAL "GNU")
    target_compile_options(${target} PRIVATE -ffp-contract=off)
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
