# 01 依赖行只由编译器给：把 C 与 CXX 的依赖通道定成 msvc（ninja 规则里就是 deps = msvc 加
# /showIncludes），本仓因此不需要改写编译器吐出来的依赖行。
#
# 落点是 CMAKE_PROJECT_INCLUDE：project() 的最后一步把它包含进来。那时平台模块
# （Platform/Windows-MSVC.cmake 给 cl，Platform/Windows-Clang.cmake 给 clang-cl）已经跑完，
# 而 ninja 生成器读的就是下面这两个变量；在 project() 之前 set 会被平台模块覆盖回 depfile 通道
# （deps 退回 gcc，configure 一句都不说）。
#
# 这两个变量在 CMake 4.3 里没有文档 —— 于是这里做两件事：先确认这个 CMake 在 project() 之后仍然
# 认得 depfile flags 那个名字，再把结果断言成 msvc 通道。断言之所以不是同义反复，靠的是前一件：
# 名字被改掉时它先响。
#
# 这套落点唯一的边界条件：一门语言必须在**顶层** project() 里第一次 enable。CMAKE_PROJECT_INCLUDE 只在
# 顶层 project() 的末尾被包含（按子项目名挂钩的是另一个变量 CMAKE_PROJECT_<name>_INCLUDE），而一门在
# 子目录自己的 project() 里第一次打开的语言，会在那个作用域里被平台模块写成 depfile 通道，没有钩子回来
# 改它：产物里只剩那一条规则是 deps = gcc，configure 一句都不说。C 因此在顶层 CMakeLists.txt 的
# project(... LANGUAGES C CXX) 里声明；新加一门语言时照做，不要留给子目录去第一次 enable。

foreach(_mmdm_lang C CXX)
  if(NOT DEFINED CMAKE_${_mmdm_lang}_COMPILER_LOADED)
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

# 只有这一段跑过才算注入过：cl 的平台模块本来就把那两个变量设成 msvc，所以"钩子没生效"与
# "钩子生效"的构建产物一模一样。证词留给 cmake/mmdm_dep_channel_guard.cmake 去查。
set(MMDM_DEP_CHANNEL_INJECTED ON)
