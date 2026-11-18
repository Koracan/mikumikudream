# 依赖行交给编译器自己的 /showIncludes（ninja 规则里 deps = msvc）；GCC 家族不在这里改，
# 它的 depfile 通道是 CMake 自己的 -MD / -MF。
# 必须经 CMAKE_PROJECT_INCLUDE 在 project() 最后一步注入：平台模块那时才跑完，
# 在 project() 之前设会被它覆盖回 depfile 通道，且 configure 不会提示。
# C 与 CXX 在顶层 project() 里第一次 enable；子目录里第一次 enable 的语言不经过这个钩子。

foreach(_mmdm_lang C CXX)
  if(NOT DEFINED CMAKE_${_mmdm_lang}_COMPILER_LOADED)
    continue()
  endif()
  # 只有 MSVC 前端要换：cl 与 clang-cl 认得 /showIncludes；GCC 家族保持 CMake 自己的 -MD / -MF。
  # 判据不能用 CMAKE_<LANG>_DEPFILE_FORMAT：clang-cl 的那个是空的，按它会连 clang-cl 一起跳过，
  # 而那条通道给 clang-cl 的 -clang:-MD 拼法 ccache 判成 unsupported_compiler_option，一条编译都不缓存。
  if(NOT CMAKE_${_mmdm_lang}_COMPILER_ID STREQUAL "MSVC"
     AND NOT CMAKE_${_mmdm_lang}_COMPILER_FRONTEND_VARIANT STREQUAL "MSVC")
    continue()
  endif()
  if(NOT DEFINED CMAKE_DEPFILE_FLAGS_${_mmdm_lang})
    message(FATAL_ERROR
      "dependency channel: CMAKE_DEPFILE_FLAGS_${_mmdm_lang} is not defined after project(), so "
      "this CMake no longer exposes the depfile flags this build description sets (CMake changed "
      "an undocumented variable); see cmake/mmdm_dep_channel.cmake")
  endif()
  set(CMAKE_${_mmdm_lang}_DEPFILE_FORMAT msvc)
  set(CMAKE_DEPFILE_FLAGS_${_mmdm_lang} /showIncludes)
  if(NOT CMAKE_${_mmdm_lang}_DEPFILE_FORMAT STREQUAL "msvc"
     OR NOT CMAKE_DEPFILE_FLAGS_${_mmdm_lang} MATCHES "/showIncludes")
    message(FATAL_ERROR
      "dependency channel: ${_mmdm_lang} would get format "
      "'${CMAKE_${_mmdm_lang}_DEPFILE_FORMAT}' with depfile flags "
      "'${CMAKE_DEPFILE_FLAGS_${_mmdm_lang}}', not deps = msvc with /showIncludes; the "
      "compile cache would silently stop replaying dependency lines and nothing would rebuild "
      "on a header edit. See cmake/mmdm_dep_channel.cmake")
  endif()
endforeach()
unset(_mmdm_lang)

# guard 查这个变量：cl 的平台模块本来就把通道设成 msvc，只看变量值分不出钩子有没有跑。
set(MMDM_DEP_CHANNEL_INJECTED ON)
